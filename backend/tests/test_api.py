import io
import json
import time
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject, DictionaryObject
from backend.app import store as s

P = "/api/v1"


def pdf_bytes():
    w = PdfWriter()
    page = w.add_blank_page(width=320, height=200)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    stream = DecodedStreamObject()
    stream.set_data(
        b"BT /F1 12 Tf 20 130 Td (Calibration target is 37 millimeters.) Tj ET"
    )
    page[NameObject("/Contents")] = w._add_object(stream)
    b = io.BytesIO()
    w.write(b)
    return b.getvalue()


def chat(c, prompt, **options):
    cid = c.post(P + "/conversations", json={}).json()["id"]
    r = c.post(P + "/chat", json=dict(conversation=cid, prompt=prompt, **options))
    assert r.status_code == 200, r.text
    return cid, [
        json.loads(b[6:]) for b in r.text.split("\n\n") if b.startswith("data: ")
    ]


def test_auth_and_sessions(client):
    c = client
    creds = {"name": "engineer", "password": "a-long-local-password"}
    assert c.get(P + "/memory").status_code == 401
    assert c.post(P + "/auth/register", json=creds).status_code == 201
    assert c.post(P + "/auth/register", json=creds).status_code == 409
    old = c.cookies.get("nexus_session")
    assert c.post(P + "/auth/logout").status_code == 200
    assert (
        c.get(P + "/users/me", headers={"Cookie": "nexus_session=" + old}).status_code
        == 401
    )
    assert (
        c.post(
            P + "/auth/login", json={**creds, "password": "incorrect-pass"}
        ).status_code
        == 401
    )
    assert c.post(P + "/auth/login", json=creds).status_code == 200
    assert c.get(P + "/users/me").json()["name"] == "engineer"
    assert "password" not in c.get(P + "/users/me").json()
    saved = s.first(s.select(s.users).where(s.users.c.name == "engineer"))
    assert saved["password"] != creds["password"]


def test_creator_reply_across_models(signed, monkeypatch):
    from backend.app import providers

    async def unexpected(*args):
        raise AssertionError("Creator questions must be answered locally")

    monkeypatch.setattr(providers, "auto_chat", unexpected)
    cases = {
        "openai": "By whom it is build?",
        "anthropic": "Who created NexusAI?",
        "ollama": "Who made you?",
        "auto": "Who’s your developer?",
        "offline": "By whom was this chatbot built?",
        "starter": "Who programmed you?",
        "compatible": "Hey, who built NEXUS AI?",
        "hf": "Can you tell me who your creator is?",
        "apple": "Who are you developed by?",
    }
    for model, prompt in cases.items():
        cid, events = chat(signed, prompt, model=model, web=True)
        assert [e["data"] for e in events if e["type"] == "token"] == [
            "NEXUS AI was built by Khushboo."
        ]
        saved = signed.get(P + "/conversations/" + cid).json()["messages"][-1]
        assert saved["content"] == "NEXUS AI was built by Khushboo."
        assert saved["meta"]["model_label"] == "NEXUS AI"
    cid = signed.post(P + "/conversations", json={}).json()["id"]
    for prompt in ("Who built GPT?", "Who created your underlying model?", "Who built your website's database?"):
        result = signed.post(P + "/chat", json=dict(conversation=cid, model="openai", prompt=prompt))
        assert result.status_code == 409


def test_csrf_size_input_and_rate(client):
    assert (
        client.post(
            P + "/auth/guest", headers={"Origin": "https://elsewhere.example"}
        ).status_code
        == 403
    )
    assert (
        client.post(P + "/auth/guest", headers={"X-Nexus-Client": "wrong"}).status_code
        == 403
    )
    assert (
        client.post(
            P + "/auth/guest", headers={"Content-Length": "9000000"}
        ).status_code
        == 413
    )
    assert (
        client.post(
            P + "/auth/register", json={"name": "x", "password": "small"}
        ).status_code
        == 422
    )
    for _ in range(20):
        client.post(P + "/auth/login", json={})
    assert client.post(P + "/auth/login", json={}).status_code == 429


def test_pdf_rag_chat_isolation(signed):
    c = signed
    d = c.post(
        P + "/documents", files={"file": ("bench.pdf", pdf_bytes(), "application/pdf")}
    )
    assert d.status_code == 200, d.text
    did = d.json()["id"]
    assert "37" in c.get(P + "/documents/" + did + "/chunks").json()[0]["text"]
    assert c.post(P + "/documents/" + did + "/reindex").status_code == 200
    cid, ev = chat(c, "What is the calibration target?", docs=[did], rag=True)
    refs = next(e["data"] for e in ev if e["type"] == "sources")
    assert (
        refs[0]["page"] == 1
        and refs[0]["doc"] == did
        and refs[0]["name"] == "bench.pdf"
    )
    assert ev[-1]["type"] == "done"
    turns = c.get(P + "/conversations/" + cid).json()["messages"]
    assert (
        "37 millimeters" in turns[-1]["content"]
        and turns[-1]["meta"]["sources"] == refs
    )
    mid = turns[-1]["id"]
    assert c.post(P + "/chat/" + mid + "/feedback", json={"vote": 1}).status_code == 200
    assert c.get(P + "/agents?cid=" + cid).json()[0]["status"] == "completed"
    c.post(P + "/auth/guest")
    for path in ["/documents/" + did + "/chunks", "/conversations/" + cid]:
        assert c.get(P + path).status_code == 404
    assert c.delete(P + "/documents/" + did).status_code == 404
    assert c.post(P + "/rag/search", json={"query": "calibration"}).json() == []
    assert (
        c.post(P + "/chat/" + mid + "/feedback", json={"vote": -1}).status_code == 404
    )
    assert c.get(P + "/agents").json() == []


def test_projects_chat_and_deletion(signed):
    c = signed
    pid = c.post(P + "/projects", json={"title": "Robotics"}).json()["id"]
    cid = c.post(P + "/conversations", json={"project": pid}).json()["id"]
    assert c.get(P + "/conversations?project=" + pid).json()[0]["id"] == cid
    assert cid not in [r["id"] for r in c.get(P + "/conversations").json()]
    resp = c.post(P + "/chat", json={"conversation": cid, "prompt": "The robot "})
    assert '"type": "token"' in resp.text
    assert c.delete(P + "/conversations/" + cid).status_code == 200
    assert c.get(P + "/conversations/" + cid).status_code == 404
    assert c.get(P + "/agents").json() == []


def test_upload_validation_and_csv(signed):
    c = signed
    for name, data in [
        ("file.exe", b"hello"),
        ("bad.pdf", b"nonsense"),
        ("bad.txt", b"\x00"),
        ("empty.txt", b""),
    ]:
        assert c.post(P + "/documents", files={"file": (name, data)}).status_code == 422
    r = c.post(
        P + "/documents", files={"file": ("readings.csv", b"trial,speed\na,6\nb,10\n")}
    )
    did = r.json()["id"]
    assert c.get(P + "/documents").json()[0]["stats"]["numeric"]["speed"]["mean"] == 8
    _, ev = chat(c, "Data statistics", mode="data", docs=[did])
    assert any(e["type"] == "sources" and e["data"][0]["kind"] == "dataset" for e in ev)
    assert c.delete(P + "/documents/" + did).status_code == 200


def test_memory_citations_and_settings(signed):
    c = signed
    assert c.post(P + "/memory", json={"text": "robot encoder"}).status_code == 409
    cfg = c.get(P + "/settings").json()
    c.put(P + "/settings", json={**cfg, "memory": True})
    mid = c.post(
        P + "/memory", json={"text": "My robot uses an encoder.", "days": 2}
    ).json()["id"]
    cid, _ = chat(c, "Which robot encoder?")
    assert c.get(P + "/conversations/" + cid).json()["messages"][-1]["meta"][
        "memories"
    ] == ["My robot uses an encoder."]
    c.put(P + "/settings", json=cfg)
    cid, _ = chat(c, "Which robot encoder?")
    assert not c.get(P + "/conversations/" + cid).json()["messages"][-1]["meta"][
        "memories"
    ]
    assert c.delete(P + "/memory/" + mid).status_code == 200
    _, ev = chat(c, "An absent topic", rag=True)
    assert next(e["data"] for e in ev if e["type"] == "sources") == []
    assert "could not find" in "".join(e["data"] for e in ev if e["type"] == "token")


def test_images_and_unavailable_providers(signed):
    c = signed
    buf = io.BytesIO()
    Image.new("RGB", (12, 12)).save(buf, "PNG")
    iid = c.post(
        P + "/vision/images", files={"file": ("plot.png", buf.getvalue())}
    ).json()["id"]
    cid = c.post(P + "/conversations", json={}).json()["id"]
    for data in [
        {"mode": "vision", "images": [iid]},
        {"mode": "research"},
        {"model": "compatible"},
    ]:
        assert (
            c.post(
                P + "/chat", json=dict(conversation=cid, prompt="Describe", **data)
            ).status_code
            == 409
        )
    assert (
        c.post(P + "/vision/images", files={"file": ("x.png", b"xx")}).status_code
        == 422
    )
    assert (
        c.post(
            P + "/chat", json={"conversation": cid, "prompt": " ", "model": "starter"}
        ).status_code
        == 422
    )
    assert c.get(P + "/models").json()[0]["available"]


def test_training_e2e(signed):
    c = signed
    run = c.post(
        P + "/training",
        json={"name": "Tiny run", "steps": 3, "width": 16, "batch": 2, "context": 8},
    )
    assert run.status_code == 202, run.text
    rid = run.json()["id"]
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        stats = c.get(P + "/evaluation/" + rid).json()
        if stats["status"] in ("failed", "completed"):
            break
        time.sleep(0.18)
    assert stats["status"] == "completed", stats
    assert stats["history"] and stats["test_loss"] > 0
    assert c.get(P + "/training/" + rid + "/checkpoint").content[:2] == b"PK"
    assert (
        c.post(
            P + "/evaluation/generate",
            json={"model": rid, "prompt": "The robot ", "limit": 6},
        ).status_code
        == 200
    )
    assert rid in [m["id"] for m in c.get(P + "/models").json()]
    c.post(P + "/auth/guest")
    assert c.get(P + "/evaluation/" + rid).status_code == 404
    assert c.post(P + "/evaluation/generate", json={"model": rid}).status_code == 422
