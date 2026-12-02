from . import hosted
from .context import history_for
import asyncio
import io
import json
from html import escape
import logging
import os
import re
import secrets
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import httpx
import torch
from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import (
    FileResponse,
    JSONResponse,
    StreamingResponse,
    HTMLResponse,
)
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool
from . import (
    jobs,
    knowledge as kb,
    model,
    providers,
    schemas as sch,
    store as s,
    web,
    workflows as wf,
)

log = logging.getLogger("nexus")
logging.basicConfig(level=logging.INFO, format="%(message)s")
DUMMY = s.password_hash(secrets.token_urlsafe(16))


def audit(action, **fields):
    log.info(json.dumps(dict(action=action, **fields)))


def fail(status, detail):
    raise HTTPException(status, detail)


def owned(table, owner, identifier):
    item = s.first(
        select(table).where(table.c.owner == owner, table.c.id == identifier)
    )
    if not item:
        fail(404, "Item not found.")
    return item


def user(request: Request):
    token = request.cookies.get("nexus_session", "")
    item = s.first(
        select(s.sessions.c.owner).where(
            s.sessions.c.id == s.hash_token(token), s.sessions.c.expires > time.time()
        )
    )
    if not item:
        fail(401, "Sign in to your workspace.")
    return item["owner"]


User = Annotated[str, Depends(user)]


def prefrow(owner):
    return s.first(select(s.prefs).where(s.prefs.c.owner == owner))["data"]


def preferences(owner):
    config = sch.Preferences(
        **{k: v for k, v in prefrow(owner).items() if k in sch.Preferences.model_fields}
    ).model_dump()
    if config["model"] not in {
        "auto",
        "ollama",
        "apple",
        "hf",
        "offline",
        "compatible",
        "openai",
        "anthropic",
    }:
        config["model"] = "auto"
    return config


def key_cipher():
    key = os.getenv("NEXUS_KEY_ENCRYPTION")
    if not key:
        return None
    from cryptography.fernet import Fernet

    return Fernet(key)


def provider_key(owner):
    sealed = prefrow(owner).get("sealed_key")
    if sealed and (cipher := key_cipher()):
        return cipher.decrypt(sealed.encode()).decode()
    return None


def issue(uid, response):
    token = secrets.token_urlsafe(32)
    s.add(
        s.sessions, id=s.hash_token(token), owner=uid, expires=time.time() + 7 * 86400
    )
    response.set_cookie(
        "nexus_session",
        token,
        httponly=True,
        secure=os.getenv("COOKIE_SECURE") == "1",
        samesite="strict",
        max_age=604800,
        path="/",
    )


@asynccontextmanager
async def lifespan(app):
    s.migrate()
    torch.set_num_threads(2)
    s.change(delete(s.sessions).where(s.sessions.c.expires <= time.time()))
    s.change(delete(s.memories).where(s.memories.c.expires <= time.time()))
    # Single API worker owns all streaming runs and local training workers.
    s.change(
        update(s.agents)
        .where(s.agents.c.status == "running")
        .values(status="interrupted")
    )
    for path in (s.DATA / "training").glob("*/metrics.json"):
        stats = jobs.metrics(path.parent)
        if stats.get("status") in ("queued", "running"):
            stats["status"] = "interrupted"
            model.write_json(path, stats)
    for image in (s.DATA / "images").glob("*/*.jpg"):
        if time.time() - image.stat().st_mtime > 86400:
            image.unlink(missing_ok=True)
    yield
    jobs.stop()


app = FastAPI(
    title="Nexus AI", version="1.0.0", lifespan=lifespan, docs_url=None, redoc_url=None
)
api = APIRouter(prefix="/api/v1")
buckets = defaultdict(deque)
busy = set()
gen_slots = asyncio.Semaphore(4)


@app.middleware("http")
async def boundary(request, call_next):
    start = time.monotonic()
    rid = uuid.uuid4().hex
    path = request.url.path
    if path.startswith("/api/"):
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            if request.headers.get("x-nexus-client") != "workspace":
                return JSONResponse(
                    {"detail": "Missing same-origin client header."}, 403
                )
            origin = request.headers.get("origin")
            if (
                origin
                and origin.rstrip("/") != str(request.base_url).rstrip("/")
                and origin not in os.getenv("TRUSTED_ORIGINS", "").split(",")
            ):
                return JSONResponse({"detail": "Origin rejected."}, 403)
            try:
                size = int(
                    request.headers.get(
                        "content-length",
                        "-1" if "transfer-encoding" in request.headers else "0",
                    )
                )
            except ValueError:
                size = -1
            if size < 0 or size > 6 * 1024 * 1024:
                return JSONResponse(
                    {"detail": "Send a bounded request up to 6 MiB."}, 413
                )
        ip = request.client.host if request.client else "local"
        key = (
            ip,
            "auth"
            if path.startswith("/api/v1/auth/") and request.method == "POST"
            else "api",
        )
        now = time.monotonic()
        if len(buckets) > 2048:
            for k in list(buckets):
                if not buckets[k] or buckets[k][-1] < now - 60:
                    del buckets[k]
        q = buckets[key]
        while q and q[0] < now - 60:
            q.popleft()
        if len(q) >= (20 if key[1] == "auth" else 360):
            return JSONResponse(
                {"detail": "Rate limit reached. Retry in a minute."},
                429,
                headers={"Retry-After": "60"},
            )
        q.append(now)
    response = await call_next(request)
    response.headers.update(
        {
            "X-Request-ID": rid,
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY",
        }
    )
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    audit(
        "request",
        request_id=rid,
        method=request.method,
        status=response.status_code,
        ms=round((time.monotonic() - start) * 1000, 1),
    )
    return response


@app.exception_handler(Exception)
async def unexpected(request, exc):
    audit("error", type=type(exc).__name__)
    return JSONResponse(
        {"detail": "The server could not complete this operation."}, 500
    )


@api.get("/health")
def health():
    with s.engine.connect() as db:
        db.exec_driver_sql("SELECT 1")
    return dict(
        status="online",
        chat_mode="question-answering",
        hosted_chat=True,
        creator_question_pattern=wf.CREATOR_QUESTION,
        database=s.engine.dialect.name,
        orchestrator="LangGraph" if wf.GRAPH else "Local conditional graph",
        device="CPU",
        torch=str(torch.__version__),
        accelerator="CUDA"
        if torch.cuda.is_available()
        else "MPS"
        if torch.backends.mps.is_available()
        else None,
        search=bool(os.getenv("BRAVE_SEARCH_KEY")),
        vision=bool(os.getenv("VISION_MODEL")),
        ocr=providers.ocr_available(),
        keys=bool(os.getenv("NEXUS_KEY_ENCRYPTION")),
        embedding="Sentence Transformer"
        if os.getenv("EMBEDDING_MODEL_DIR")
        else "Hashed lexical vectors",
        recommendation="CPU · width 48 · context 48 · batch 16",
    )


def register_account(name, hashed, response):
    try:
        with s.engine.begin() as db:
            uid = db.execute(
                insert(s.users).values(name=name, password=hashed)
            ).inserted_primary_key[0]
            db.execute(
                insert(s.prefs).values(owner=uid, data=sch.Preferences().model_dump())
            )
    except IntegrityError:
        fail(409, "That username is taken.")
    issue(uid, response)
    audit("account.created", user=uid)
    return dict(id=uid, name=name)


@api.post("/auth/register", status_code=201)
def register(body: sch.Login, response: Response):
    return register_account(body.name.lower(), s.password_hash(body.password), response)


@api.post("/auth/guest", status_code=201)
def guest(response: Response):
    if os.getenv("ALLOW_GUEST", "1") != "1":
        fail(403, "Guest access is disabled. Create an account or sign in.")
    return register_account("guest-" + uuid.uuid4().hex[:12], DUMMY, response)


@api.post("/auth/login")
def login(body: sch.Login, response: Response):
    row = s.first(select(s.users).where(s.users.c.name == body.name.lower()))
    hashed = row["password"] if row else DUMMY
    valid = secrets.compare_digest(
        s.password_hash(body.password, hashed.split(".")[0]), hashed
    )
    if not row or not valid:
        fail(401, "Username or password is incorrect.")
    issue(row["id"], response)
    audit("session.created", user=row["id"])
    return dict(id=row["id"], name=row["name"])


@api.post("/auth/logout")
def logout(request: Request, response: Response, owner: User):
    s.change(
        delete(s.sessions).where(
            s.sessions.c.id == s.hash_token(request.cookies["nexus_session"])
        )
    )
    hosted.forget(s.hash_token(request.cookies["nexus_session"]))
    response.delete_cookie("nexus_session")
    return {"ok": True}


@api.get("/users/me")
def me(owner: User):
    return s.first(select(s.users.c.id, s.users.c.name).where(s.users.c.id == owner))


@api.get("/settings")
def settings(owner: User):
    return preferences(owner)


@api.put("/settings")
def save_settings(body: sch.Preferences, owner: User):
    data = prefrow(owner) | body.model_dump()
    s.change(update(s.prefs).where(s.prefs.c.owner == owner).values(data=data))
    return preferences(owner)


@api.put("/settings/key")
def save_key(body: sch.Secret, owner: User):
    cipher = key_cipher()
    if not cipher:
        fail(409, "Set NEXUS_KEY_ENCRYPTION on the server before storing a key.")
    data = prefrow(owner)
    data["sealed_key"] = (
        cipher.encrypt(body.key.encode()).decode() if body.key else None
    )
    s.change(update(s.prefs).where(s.prefs.c.owner == owner).values(data=data))
    audit("provider_key.updated", user=owner)
    return {"ok": True}


def session_catalog(owner, request):
    session = s.hash_token(request.cookies["nexus_session"])
    connections = hosted.credentials(session)
    return providers.catalog(owner, provider_key(owner)) | {
        service: hosted.Hosted(service, connections.get(service))
        for service in hosted.SERVICES
    }


@api.put("/models/connection/{service}")
async def connect_hosted(
    service: str, body: sch.HostedConnection, request: Request, owner: User
):
    if service not in hosted.SERVICES:
        fail(404, "Unknown provider.")
    key = body.key.get_secret_value().strip()
    if not key.isascii() or not key.isprintable() or not key or len(key) > 1024:
        fail(422, "Enter a valid API key.")
    adapter = hosted.Hosted(service, (body.model, key))
    try:
        await adapter.verify()
    except hosted.HostedError as exc:
        fail(409, str(exc))
    except (httpx.HTTPError, ValueError):
        fail(502, "Could not reach the provider to verify model access.")
    hosted.remember(
        s.hash_token(request.cookies["nexus_session"]), service, body.model, key
    )
    return {"ok": True, "model": body.model}


@api.delete("/models/connection/{service}")
def disconnect_hosted(service: str, request: Request, owner: User):
    if service not in hosted.SERVICES:
        fail(404, "Unknown provider.")
    hosted.forget(s.hash_token(request.cookies["nexus_session"]), service)
    return {"ok": True}


@api.get("/models")
async def models(owner: User, request: Request):
    choices = session_catalog(owner, request)
    info = await asyncio.gather(*(p.model_info() for p in choices.values()))
    items = [
        dict(id=k, provider=type(choices[k]).__name__, **v)
        for k, v in zip(choices, info)
    ]
    default = next(
        (
            item
            for key in ("ollama", "apple", "hf", "offline")
            for item in items
            if item["id"] == key and item["available"]
        ),
        None,
    )
    return [
        dict(
            id="auto",
            provider="Automatic",
            name="Auto chat",
            type="Question answering",
            available=True,
            context=None,
            location="local",
            detail="Currently using " + default["name"],
            active=default["id"],
        ),
        *items,
    ]


@api.post("/projects")
def new_project(body: sch.Title, owner: User):
    return dict(id=s.add(s.projects, owner=owner, title=body.title))


@api.get("/projects")
def projects(owner: User):
    return s.rows(
        select(s.projects)
        .where(s.projects.c.owner == owner)
        .order_by(s.projects.c.created.desc())
    )


@api.post("/conversations")
def create_chat(body: sch.Conversation, owner: User):
    if body.project:
        owned(s.projects, owner, body.project)
    return dict(
        id=s.add(s.chats, owner=owner, project=body.project, title="New conversation")
    )


@api.get("/conversations")
def conversations(
    owner: User,
    project: str | None = None,
    q: str = "",
    offset: int = Query(0, ge=0),
    limit: int = Query(60, ge=1, le=200),
):
    query = select(s.chats).where(
        s.chats.c.owner == owner, s.chats.c.project == project
    )
    if q:
        query = query.where(s.chats.c.title.icontains(q[:100], autoescape=True))
    return s.rows(query.order_by(s.chats.c.created.desc()).offset(offset).limit(limit))


@api.get("/conversations/{cid}")
def history(cid: str, owner: User):
    chat = owned(s.chats, owner, cid)
    return dict(
        **chat,
        messages=s.rows(
            select(s.messages)
            .where(s.messages.c.chat == cid)
            .order_by(s.messages.c.created)
        ),
    )


@api.delete("/conversations/{cid}")
def remove_chat(cid: str, owner: User):
    owned(s.chats, owner, cid)
    if cid in busy:
        fail(409, "Stop generation before deleting the chat.")
    s.change(delete(s.chats).where(s.chats.c.id == cid, s.chats.c.owner == owner))
    return {"ok": True}


@api.post("/chat/{mid}/feedback")
def vote(mid: str, body: sch.Vote, owner: User):
    if not s.first(
        select(s.messages.c.id)
        .join(s.chats)
        .where(
            s.messages.c.id == mid,
            s.chats.c.owner == owner,
            s.messages.c.role == "assistant",
        )
    ):
        fail(404, "Message not found.")
    if s.engine.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as upsert
    else:
        from sqlalchemy.dialects.sqlite import insert as upsert
    stmt = upsert(s.feedback).values(message=mid, owner=owner, vote=body.vote)
    s.change(
        stmt.on_conflict_do_update(
            index_elements=[s.feedback.c.message], set_={"vote": body.vote}
        )
    )
    return {"ok": True}


@api.post("/memory")
def add_memory(body: sch.Note, owner: User):
    if not preferences(owner)["memory"]:
        fail(409, "Enable memory in Settings first.")
    return dict(
        id=s.add(
            s.memories,
            owner=owner,
            text=body.text,
            expires=time.time() + body.days * 86400,
            vector=kb.embed(body.text),
        )
    )


@api.get("/memory")
def memory(owner: User):
    return s.rows(
        select(s.memories.c.id, s.memories.c.text, s.memories.c.expires).where(
            s.memories.c.owner == owner, s.memories.c.expires > time.time()
        )
    )


@api.delete("/memory/{mid}")
def forget(mid: str, owner: User):
    owned(s.memories, owner, mid)
    s.change(
        delete(s.memories).where(s.memories.c.owner == owner, s.memories.c.id == mid)
    )
    return {"ok": True}


@api.post("/rag/search")
def retrieve(body: sch.Search, owner: User):
    return kb.retrieve(owner, body.query, body.project)


@api.get("/documents")
def documents(owner: User, project: str | None = None):
    return s.rows(
        select(s.docs)
        .where(s.docs.c.owner == owner, s.docs.c.project == project)
        .order_by(s.docs.c.created.desc())
    )


@api.get("/documents/{did}/chunks")
def inspect(did: str, owner: User, offset: int = Query(0, ge=0)):
    owned(s.docs, owner, did)
    return s.rows(
        select(s.chunks.c.id, s.chunks.c.text, s.chunks.c.page, s.chunks.c.ordinal)
        .where(s.chunks.c.doc == did)
        .order_by(s.chunks.c.ordinal)
        .offset(offset)
        .limit(100)
    )


@api.post("/documents")
async def upload(owner: User, file: UploadFile = File(...), project: str | None = None):
    if project:
        owned(s.projects, owner, project)
    data = await file.read(kb.MAX_FILE + 1)
    name = Path(file.filename or "").name[:180]
    try:
        did = await run_in_threadpool(kb.ingest, owner, project, name, data)
    except ImportError:
        fail(503, "Install the parser dependency for this format.")
    except (ValueError, UnicodeError) as e:
        fail(422, str(e)[:160])
    except Exception:
        fail(422, "The document could not be decoded.")
    audit("document.ingested", user=owner, document=did)
    return dict(id=did, name=name)


@api.post("/documents/{did}/reindex")
def reindex(did: str, owner: User):
    owned(s.docs, owner, did)
    with s.engine.begin() as db:
        for row in db.execute(select(s.chunks).where(s.chunks.c.doc == did)).mappings():
            db.execute(
                update(s.chunks)
                .where(s.chunks.c.id == row["id"])
                .values(vector=kb.embed(row["text"]))
            )
    return {"ok": True}


@api.delete("/documents/{did}")
def remove_document(did: str, owner: User):
    owned(s.docs, owner, did)
    s.change(delete(s.docs).where(s.docs.c.id == did, s.docs.c.owner == owner))
    return {"ok": True}


@api.post("/vision/images")
async def add_image(owner: User, file: UploadFile = File(...)):
    data = await file.read(kb.MAX_FILE + 1)
    if len(data) > kb.MAX_FILE:
        fail(413, "Image exceeds 5 MiB.")
    try:
        with Image.open(io.BytesIO(data)) as img:
            if (
                img.format not in ("JPEG", "PNG", "WEBP")
                or img.width * img.height > 12_000_000
            ):
                fail(422, "Use JPEG, PNG or WebP up to 12 megapixels.")
            img = ImageOps.exif_transpose(img).convert("RGB")
            img.thumbnail((1600, 1600))
            identifier = str(uuid.uuid4())
            directory = s.DATA / "images" / owner
            directory.mkdir(parents=True, exist_ok=True)
            img.save(directory / (identifier + ".jpg"), quality=85)
    except (OSError, Image.DecompressionBombError):
        fail(422, "Invalid image.")
    return dict(id=identifier, name=Path(file.filename or "Image").name)


@api.delete("/vision/images/{iid}")
def delete_image(iid: str, owner: User):
    images_for(owner, [iid])
    (s.DATA / "images" / owner / (iid + ".jpg")).unlink(missing_ok=True)
    return {"ok": True}


@api.get("/voice")
def voice():
    return {"recognition": "browser", "synthesis": "browser", "consent_required": True}


@api.post("/search")
async def search(body: sch.Search, owner: User):
    try:
        return await web.search(body.query)
    except ValueError as e:
        fail(409, str(e))
    except httpx.HTTPError:
        fail(502, "Search provider unavailable.")


@api.get("/agents")
def traces(owner: User, cid: str | None = None):
    query = select(s.agents).join(s.chats).where(s.chats.c.owner == owner)
    if cid:
        query = query.where(s.agents.c.chat == cid)
    results = s.rows(query.order_by(s.agents.c.created.desc()).limit(30))
    for run in results:
        run["events"] = s.rows(
            select(s.events)
            .where(s.events.c.run == run["id"])
            .order_by(s.events.c.created)
        )
    return results


def images_for(owner, ids):
    result = []
    for identifier in ids:
        if not re.fullmatch(r"[a-f0-9-]{36}", identifier):
            fail(404, "Image not found.")
        path = s.DATA / "images" / owner / (identifier + ".jpg")
        if not path.is_file() or time.time() - path.stat().st_mtime > 86400:
            path.unlink(missing_ok=True)
            fail(404, "Image expired or not found.")
        result.append(path.read_bytes())
    return result


def event(kind, data):
    return (
        "data: " + json.dumps({"type": kind, "data": data}, ensure_ascii=False) + "\n\n"
    )


@api.post("/chat")
@api.post("/code", include_in_schema=True)
async def chat(body: sch.Ask, request: Request, owner: User):
    chat = owned(s.chats, owner, body.conversation)
    cfg = preferences(owner)
    if request.url.path.endswith("/code"):
        body.mode = "code"
    choices = session_catalog(owner, request)
    creator_question = bool(re.fullmatch(wf.CREATOR_QUESTION, body.prompt, re.I))
    if creator_question and (body.model == "auto" or body.model in choices):
        model_id, adapter = "offline", choices["offline"]
    elif body.model == "auto":
        model_id, adapter = await providers.auto_chat(choices)
    else:
        model_id = body.model
        adapter = choices.get(model_id)
    if isinstance(adapter, providers.Custom):
        fail(
            409,
            "This checkpoint is available in Model Lab. Choose Auto chat to ask questions.",
        )
    if not adapter:
        fail(404, "Model not found.")
    if adapter.location == "remote" and not body.remote_consent:
        fail(
            409,
            "Confirm sharing this turn, history and selected evidence with the remote model.",
        )
    available, detail = await adapter.health_check()
    if not available:
        fail(409, detail)
    for did in body.docs:
        if owned(s.docs, owner, did)["project"] != chat["project"]:
            fail(404, "Document not found in this project.")
    state = wf.State(
        query=body.prompt,
        creator_question=creator_question,
        mode=body.mode,
        owner=owner,
        project=chat["project"],
        doc_ids=body.docs,
        images=images_for(owner, body.images),
        memory=cfg["memory"],
        rag=body.rag,
        web=body.web,
        refs=[],
    )
    if wf.route(state) == "research" and not os.getenv("BRAVE_SEARCH_KEY"):
        fail(409, "Configure BRAVE_SEARCH_KEY to use research.")
    if not creator_question and body.mode == "ocr" and not providers.ocr_available():
        fail(409, "Install Tesseract to use local OCR.")
    if wf.route(state) == "vision" and not body.images:
        fail(422, "Attach an image first.")
    if (
        wf.route(state) == "vision"
        and body.mode != "ocr"
        and not os.getenv("VISION_MODEL")
    ):
        fail(409, "Configure VISION_MODEL to use vision.")
    cid = chat["id"]
    if cid in busy:
        fail(409, "A response is already streaming in this conversation.")
    if gen_slots.locked():
        fail(429, "All model slots are busy.")
    busy.add(cid)

    async def stream():
        run_id = None
        answer = ""
        status = "failed"
        refs = []
        total_start = time.monotonic()
        try:
            async with gen_slots:
                old = history_for(cid)
                with s.engine.begin() as db:
                    db.execute(
                        insert(s.messages).values(
                            chat=cid, role="user", content=body.prompt
                        )
                    )
                    if not old:
                        db.execute(
                            update(s.chats)
                            .where(s.chats.c.id == cid)
                            .values(title=body.prompt.strip()[:65])
                        )
                    run_id = db.execute(
                        insert(s.agents).values(
                            chat=cid, status="running", model=model_id
                        )
                    ).inserted_primary_key[0]
                state.update(adapter=adapter, history=old)
                start = time.monotonic()
                async for node in wf.run(state):
                    ms = round((time.monotonic() - start) * 1000, 2)
                    note = wf.summary(node, state)
                    s.add(
                        s.events,
                        run=run_id,
                        agent=wf.LABELS[node],
                        summary=note,
                        duration_ms=ms,
                    )
                    yield event(
                        "activity", dict(agent=wf.LABELS[node], summary=note, ms=ms)
                    )
                    start = time.monotonic()
                refs = state.get("refs", [])
                state["instruction"] = (
                    state.get("instruction", "")
                    + f" Reply in {cfg['language']} with a {cfg['style'].lower()} style."
                )
                yield event("sources", refs)
                yield event(
                    "activity", dict(agent="Synthesis", summary="Generating response")
                )
                async for part in wf.synthesize(state, adapter, old):
                    answer += part
                    yield event("token", part)
                ms = round((time.monotonic() - start) * 1000, 2)
                s.add(
                    s.events,
                    run=run_id,
                    agent="Synthesis",
                    summary="Response completed",
                    duration_ms=ms,
                )
                status = "completed"
                label = "NEXUS AI" if creator_question else None
                if isinstance(adapter, hosted.Hosted):
                    label = (
                        f"{adapter.label} · {adapter.reported_model or adapter.model}"
                        if not state.get("findings")
                        else "Source check"
                        if state.get("route") != "vision"
                        else "Vision service"
                    )
                mid = s.add(
                    s.messages,
                    chat=cid,
                    role="assistant",
                    content=answer,
                    meta=dict(
                        sources=refs,
                        run=run_id,
                        model=model_id,
                        model_label=label,
                        duration_ms=round((time.monotonic() - total_start) * 1000, 2),
                        memories=state["memories"],
                    ),
                )
                yield event(
                    "done", dict(id=mid, run=run_id, model=model_id, model_label=label)
                )
        except (asyncio.CancelledError, GeneratorExit):
            status = "cancelled"
            if run_id and answer:
                s.add(
                    s.messages,
                    chat=cid,
                    role="assistant",
                    content=answer,
                    meta=dict(status=status, sources=refs, run=run_id),
                )
            raise
        except Exception as exc:
            audit("generation.failed", error=type(exc).__name__, run=run_id)
            yield event(
                "error",
                str(exc)
                if isinstance(exc, hosted.HostedError)
                else "Generation failed. Check model availability and source configuration.",
            )
        finally:
            busy.discard(cid)
            if run_id:
                s.change(
                    update(s.agents)
                    .where(s.agents.c.id == run_id)
                    .values(status=status)
                )

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )


@api.get("/training")
def training(owner: User):
    rows = s.rows(
        select(s.runs).where(s.runs.c.owner == owner).order_by(s.runs.c.created.desc())
    )
    return [dict(id="starter", name="Robotics starter", **jobs.metrics(s.STARTER))] + [
        dict(id=r["id"], name=r["name"], **jobs.metrics(jobs.folder(r["id"])))
        for r in rows
    ]


@api.post("/training", status_code=202)
def train(body: sch.Training, owner: User):
    text = (
        body.corpus
        if body.corpus is not None
        else (s.ROOT / "model-lab/datasets/robotics.txt").read_text()
    )
    cfg = model.Config(**body.model_dump(exclude={"name", "corpus"}))
    if (
        cfg.device == "cuda"
        and not torch.cuda.is_available()
        or cfg.device == "mps"
        and not torch.backends.mps.is_available()
    ):
        fail(409, "Selected accelerator is unavailable.")
    try:
        rid = jobs.launch(owner, body.name, text, cfg)
    except ValueError as e:
        fail(409, str(e))
    audit("training.started", user=owner, run=rid)
    return {"id": rid}


@api.post("/training/{rid}/cancel")
def cancel(rid: str, owner: User):
    owned(s.runs, owner, rid)
    if jobs.metrics(jobs.folder(rid)).get("status") not in ("running", "queued"):
        fail(409, "Run is no longer active.")
    (jobs.folder(rid) / "cancel").touch()
    return {"ok": True}


@api.post("/training/{rid}/resume")
def resume(rid: str, owner: User):
    row = owned(s.runs, owner, rid)
    path = jobs.folder(rid)
    if (
        jobs.metrics(path).get("status") not in ("interrupted", "cancelled", "failed")
        or not (path / "checkpoint.pt").exists()
    ):
        fail(409, "No resumable checkpoint.")
    try:
        return {
            "id": jobs.launch(
                owner,
                row["name"],
                (path / "corpus.txt").read_text(),
                model.Config(**row["config"]),
                rid,
            )
        }
    except ValueError as e:
        fail(409, str(e))


@api.get("/training/{rid}/checkpoint")
def checkpoint(rid: str, owner: User):
    if rid != "starter":
        owned(s.runs, owner, rid)
    path = (s.STARTER if rid == "starter" else jobs.folder(rid)) / "checkpoint.pt"
    if not path.exists():
        fail(404, "Checkpoint not available.")
    return FileResponse(path, filename="nexus-" + rid + ".pt")


@api.get("/evaluation/{rid}")
def evaluation(rid: str, owner: User):
    if rid != "starter":
        owned(s.runs, owner, rid)
    return jobs.metrics(s.STARTER if rid == "starter" else jobs.folder(rid))


@api.post("/evaluation/generate")
async def generate(body: sch.Generate, owner: User):
    provider = providers.catalog(owner).get(body.model)
    if not isinstance(provider, providers.Custom):
        fail(422, "Select a completed custom checkpoint.")
    async with gen_slots:
        out = await provider.generate(
            [{"role": "user", "content": body.prompt}],
            **body.model_dump(exclude={"model", "prompt"}),
        )
    return {"completion": out}


@app.get("/docs", response_class=HTMLResponse, include_in_schema=False)
def api_reference():
    spec = app.openapi()
    items = []
    for path, methods in spec["paths"].items():
        for method, action in methods.items():
            schema = action.get("requestBody", {}).get("content", {})
            items.append(
                "<details><summary><code>"
                + escape(method.upper() + " " + path)
                + "</code></summary><p>"
                + escape(action.get("summary", ""))
                + "</p><pre>"
                + escape(json.dumps(schema, indent=2))
                + "</pre></details>"
            )
    return (
        "<!doctype html><meta charset=utf-8><title>Nexus API reference</title><main style='max-width:900px;margin:3rem auto;font:16px system-ui;line-height:1.7'><h1>Nexus API reference</h1><p>Session cookie authentication. Send X-Nexus-Client: workspace on writes.</p><p><a href='/openapi.json'>OpenAPI schemas</a></p>"
        + "".join(items)
        + "</main>"
    )


app.include_router(api)
dist = s.ROOT / "frontend/dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="workspace")
