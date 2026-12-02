import asyncio
import io
import json
import socket
import httpx
import pytest
from docx import Document
from openpyxl import Workbook
from backend.app import providers as p, web, workflows as wf


@pytest.mark.parametrize(
    "mode,fields,route",
    [
        ("auto", {}, "conversation"),
        ("auto", {"rag": True}, "documents"),
        ("auto", {"web": True}, "research"),
        ("code", {}, "code"),
        ("data", {}, "data"),
        ("auto", {"images": [b"img"]}, "vision"),
    ],
)
def test_routing(mode, fields, route):
    assert wf.route(dict(query="help", mode=mode, **fields)) == route


@pytest.mark.parametrize("extension", ["docx", "xlsx"])
def test_office_upload(signed, extension):
    buf = io.BytesIO()
    if extension == "docx":
        d = Document()
        d.add_paragraph("The blue actuator passed calibration.")
        d.save(buf)
    else:
        w = Workbook()
        w.active.append(["sensor", "score"])
        w.active.append(["blue", 7])
        w.save(buf)
    r = signed.post(
        "/api/v1/documents", files={"file": ("trial." + extension, buf.getvalue())}
    )
    assert r.status_code == 200, r.text
    assert (
        "blue"
        in signed.get("/api/v1/documents/" + r.json()["id"] + "/chunks").json()[0][
            "text"
        ]
    )


def test_mock_external_transports(monkeypatch):
    real = httpx.AsyncClient
    requests = []

    def handler(req):
        requests.append(req)
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "demo"}]})
        if req.url.path == "/api/chat":
            return httpx.Response(
                200,
                text='{"message":{"content":"a"},"done":false}\n{"message":{"content":"b"},"done":true}\n',
            )
        if req.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "instruct"}]})
        if req.url.path == "/v1/chat/completions":
            return httpx.Response(
                200,
                text='data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n',
            )
        if req.url.host == "api.search.brave.com":
            return httpx.Response(
                200,
                json={
                    "web": {
                        "results": [
                            {
                                "title": "Manual",
                                "url": "https://example.org/manual",
                                "description": "Motor settings",
                            }
                        ]
                    }
                },
            )
        return httpx.Response(404)

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(handler), **kw),
    )
    monkeypatch.setenv("COMPAT_URL", "https://api.example.org/v1")
    monkeypatch.setenv("COMPAT_MODEL", "instruct")
    monkeypatch.setenv("BRAVE_SEARCH_KEY", "test")
    monkeypatch.setenv("VISION_MODEL", "demo")

    async def check():
        ollama = p.Ollama("demo")
        remote = p.Compatible("test-key")
        assert (await ollama.health_check())[0] and (await remote.health_check())[0]
        assert await ollama.generate([{"role": "user", "content": "hello"}]) == "ab"
        assert await remote.generate([{"role": "user", "content": "hello"}]) == "ok"
        assert requests[-1].headers["Authorization"] == "Bearer test-key"
        assert await p.vision("describe", [b"image"]) == "ab"
        assert json.loads(requests[-1].content)["messages"][0]["images"] == ["aW1hZ2U="]
        assert (await web.search("motor"))[0]["url"] == "https://example.org/manual"

    asyncio.run(check())


def test_web_address_policy(monkeypatch):
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("127.0.0.1", 443))]
    )
    for url in [
        "https://localhost/",
        "https://example.org/",
        "file:///etc/example",
        "https://ok.example:8080/",
        "https://x:y@example.org/",
    ]:
        with pytest.raises(ValueError):
            web.checked(url)


def test_robots_disallow(monkeypatch):
    calls = []

    def read(url):
        calls.append(url)
        return 200, "text/plain", "User-agent: *\nDisallow: /private"

    monkeypatch.setattr(web, "read_url", read)
    assert web.fetch_page("https://example.org/private") == ""
    assert calls == ["https://example.org/robots.txt"]


def test_graph_allows_untrusted_text_as_data_only(monkeypatch):
    monkeypatch.setattr(web, "search", None)
    visited = []

    async def walk():
        state = wf.State(query="review my code", mode="auto", memory=False)
        async for n in wf.run(state):
            visited.append(n)

    asyncio.run(walk())
    assert visited == ["router", "code", "critic", "verification"]


def test_local_ocr_reads_image():
    from PIL import Image, ImageDraw, ImageFont

    if not p.ocr_available():
        pytest.skip("Local Tesseract is optional")
    image = Image.new("RGB", (800, 130), "white")
    ImageDraw.Draw(image).text(
        (30, 25), "NEXUS SENSOR 123", font=ImageFont.load_default(size=48), fill="black"
    )
    data = io.BytesIO()
    image.save(data, format="PNG")
    assert "123" in p.transcribe_images([data.getvalue()])


def test_instruction_critic_and_coding_agent():
    class Instruction(p.Provider):
        def __init__(self):
            self.calls = []

        async def stream(self, messages, **opts):
            self.calls.append(messages)
            yield (
                "Example function"
                if len(self.calls) == 1
                else "Check the argument type."
            )

    async def check():
        adapter = Instruction()
        state = wf.State(
            query="Explain a Python function",
            mode="code",
            adapter=adapter,
            owner="test",
            memory=False,
            refs=[],
        )
        async for _ in wf.run(state):
            pass
        out = "".join([part async for part in wf.synthesize(state, adapter, [])])
        assert state["draft"] and state["review"] and len(adapter.calls) == 3 and out

    asyncio.run(check())


def test_default_chat_answers_and_follows_up(signed, monkeypatch):
    from backend.app import providers

    async def offline_choice(choices):
        return "offline", choices["offline"]

    monkeypatch.setattr(providers, "auto_chat", offline_choice)
    cid = signed.post("/api/v1/conversations", json={}).json()["id"]

    def ask(q):
        response = signed.post("/api/v1/chat", json={"conversation": cid, "prompt": q})
        assert response.status_code == 200
        return "".join(
            item["data"]
            for line in response.text.splitlines()
            if line.startswith("data: ")
            and (item := json.loads(line[6:]))["type"] == "token"
        )

    assert "learns patterns" in ask("What is machine learning?")
    assert "spam filter" in ask("Give me an example")
    assert "42" in ask("What is 6 times 7?")
    assert "outside my offline reference" in ask("Write a new detective story.")
    assert (
        signed.post(
            "/api/v1/chat",
            json={"conversation": cid, "prompt": "hello", "model": "starter"},
        ).status_code
        == 409
    )


def test_auto_chat_forwards_question_and_history(signed, monkeypatch):
    from backend.app import providers

    calls = []

    async def check(self):
        return True, "installed"

    async def stream(self, messages, **opts):
        calls.append(messages)
        yield "adapter response"

    monkeypatch.setattr(providers.Ollama, "health_check", check)
    monkeypatch.setattr(providers.Ollama, "stream", stream)
    cid = signed.post("/api/v1/conversations", json={}).json()["id"]
    for q in ["Why do leaves fall?", "Explain that more simply."]:
        r = signed.post("/api/v1/chat", json={"conversation": cid, "prompt": q})
        assert '"model": "ollama"' in r.text
        assert calls[-1][-1] == {"role": "user", "content": q}
    assert {"role": "assistant", "content": "adapter response"} in calls[-1]


@pytest.mark.parametrize(
    "service,model,host",
    [
        ("openai", "gpt-example", "api.openai.com"),
        ("anthropic", "claude-example", "api.anthropic.com"),
    ],
)
def test_official_hosted_chat(signed, monkeypatch, service, model, host):
    import httpx

    calls = []
    original = httpx.AsyncClient

    def handle(req):
        calls.append(req)
        assert req.url.host == host
        if req.method == "GET":
            return httpx.Response(200, json={"id": model})
        body = json.loads(req.content)
        assert body["stream"] and body["model"] == model
        if service == "openai":
            assert (
                req.headers["authorization"] == "Bearer test-only"
                and body["store"] is False
            )
            assert body["input"][-1]["content"] == "What is a Kalman filter?"
            frames = [
                {"type": "response.output_text.delta", "delta": "An estimator."},
                {
                    "type": "response.completed",
                    "response": {"model": model + "-snapshot"},
                },
            ]
        else:
            assert (
                req.headers["x-api-key"] == "test-only"
                and body["messages"][-1]["content"] == "What is a Kalman filter?"
            )
            frames = [
                {"type": "message_start", "message": {"model": model + "-snapshot"}},
                {
                    "type": "content_block_delta",
                    "delta": {"type": "text_delta", "text": "An estimator."},
                },
                {"type": "message_stop"},
            ]
        return httpx.Response(
            200, text="".join("data: " + json.dumps(f) + "\n\n" for f in frames)
        )

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kw: original(transport=httpx.MockTransport(handle), **kw),
    )
    p = "/api/v1"
    url = p + "/models/connection/" + service
    assert signed.put(url, json={"model": model, "key": "test-only"}).status_code == 200
    assert len(calls) == 1
    cid = signed.post(p + "/conversations", json={}).json()["id"]
    turn = {"conversation": cid, "model": service, "prompt": "What is a Kalman filter?"}
    assert signed.post(p + "/chat", json=turn).status_code == 409
    assert len(calls) == 1
    answer = signed.post(p + "/chat", json={**turn, "remote_consent": True})
    assert "An estimator." in answer.text and "test-only" not in answer.text
    old = signed.get(p + "/conversations/" + cid).json()["messages"][-1]
    assert old["meta"]["model_label"].endswith(model + "-snapshot") and len(calls) == 2
    assert signed.delete(url).status_code == 200
    assert (
        signed.post(p + "/chat", json={**turn, "remote_consent": True}).status_code
        == 409
    )
