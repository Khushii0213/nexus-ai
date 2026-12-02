"""Session-scoped connections to the official OpenAI and Anthropic inference APIs."""

import json
import logging
import re
import time
import httpx

SERVICES = {
    "openai": ("OpenAI GPT", "https://api.openai.com/v1", "gpt-6.2-sol"),
    "anthropic": (
        "Anthropic Claude",
        "https://api.anthropic.com/v1",
        "claude-sonnet-5-5",
    ),
}
_sessions = {}


class HostedError(Exception):
    """A user-facing error with no provider payload or credential in its text."""


def generation_error(event):
    response = event.get("response") or event
    error = response.get("error") or event
    reason = (response.get("incomplete_details") or {}).get("reason")
    code = reason or error.get("code") or error.get("type")
    descriptions = {
        "insufficient_quota": "OpenAI reported insufficient API quota. Check the API project's billing and limits.",
        "rate_limit_exceeded": "OpenAI reported a rate limit. Wait a moment before sending another message.",
        "max_output_tokens": "The answer reached the model's output limit. Try asking for a shorter answer.",
        "content_filter": "The provider stopped the answer during content filtering.",
        "server_error": "The provider reported a server error. Try again in a moment.",
        "invalid_prompt": "The provider rejected the prompt. Try a new conversation with a shorter question.",
        "context_length_exceeded": "The conversation exceeded the model's context limit. Start a new chat.",
        "model_not_found": "The provider could not find the selected model for this API project.",
    }
    detail = descriptions.get(code)
    if detail is None:
        detail = "The provider ended the reply before completion."
        if isinstance(code, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,63}", code):
            detail += f" Provider code: {code}."
    logging.getLogger("nexus").warning("Hosted generation: %s", detail)
    return HostedError(detail)


def completed_text(response):
    for item in response.get("output", []):
        if item.get("type") == "message":
            for part in item.get("content", []):
                if part.get("type") == "output_text" and part.get("text"):
                    yield part["text"]
                elif part.get("type") == "refusal" and part.get("refusal"):
                    yield part["refusal"]


def credentials(session):
    now = time.monotonic()
    for sid, (expires, _) in list(_sessions.items()):
        if expires <= now:
            _sessions.pop(sid, None)
    return _sessions.get(session, (0, {}))[1]


def remember(session, service, model, key):
    items = credentials(session).copy()
    items[service] = (model, key)
    _sessions[session] = (time.monotonic() + 8 * 3600, items)


def forget(session, service=None):
    if service is None:
        _sessions.pop(session, None)
    else:
        credentials(session).pop(service, None)


def status_error(code):
    if code in (401, 403):
        return "The provider rejected this key or denied access to the selected model."
    if code == 404:
        return "That model ID is unavailable to this API account."
    if code in (402, 429):
        return "The provider reported a billing, quota or rate limit. Check the API account."
    return (
        "The provider could not complete the request. Check model access and try again."
    )


class Hosted:
    location = "remote"
    family = "Hosted instruction model"
    context = None

    def __init__(self, service, connection=None):
        self.service = service
        self.label, self.base, default = SERVICES[service]
        self.model, self.key = connection or (default, None)
        self.name = f"{self.label} · {self.model}" if self.key else self.label
        self.reported_model = None

    def headers(self):
        if self.service == "openai":
            return {"Authorization": "Bearer " + self.key}
        return {"x-api-key": self.key, "anthropic-version": "2023-06-01"}

    async def verify(self):
        async with httpx.AsyncClient(timeout=12, trust_env=False) as client:
            res = await client.get(
                self.base + "/models/" + self.model, headers=self.headers()
            )
            if res.status_code != 200:
                raise HostedError(status_error(res.status_code))
            if not res.json().get("id"):
                raise HostedError("The provider did not confirm model access.")

    async def health_check(self):
        return bool(
            self.key
        ), "Verified API connection" if self.key else "Connect an API key in Models."

    async def model_info(self):
        ok, detail = await self.health_check()
        return dict(
            name=self.name,
            type=self.family,
            location=self.location,
            context=None,
            available=ok,
            detail=detail,
            model_id=self.model,
        )

    async def stream(self, messages, **opts):
        claude = self.service == "anthropic"
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        history = [m for m in messages if m["role"] != "system"]
        if claude:
            endpoint = "/messages"
            payload = dict(
                model=self.model,
                system=system,
                messages=history,
                max_tokens=opts.get("limit", 4096),
                stream=True,
            )
        else:
            endpoint = "/responses"
            payload = dict(
                model=self.model,
                instructions=system,
                input=history,
                max_output_tokens=opts.get("limit", 8192),
                stream=True,
                store=False,
            )
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(180, connect=10), trust_env=False
        ) as client:
            async with client.stream(
                "POST", self.base + endpoint, headers=self.headers(), json=payload
            ) as res:
                if res.status_code != 200:
                    raise HostedError(status_error(res.status_code))
                if not claude and "application/json" in res.headers.get("content-type", ""):
                    response = json.loads(await res.aread())
                    if response.get("status") != "completed":
                        raise generation_error(response)
                    self.reported_model = response.get("model")
                    for part in completed_text(response):
                        yield part
                    return
                emitted = False
                async for line in res.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data or data == "[DONE]":
                        continue
                    event = json.loads(data)
                    kind = event.get("type")
                    if kind in (
                        "message_start",
                        "response.created",
                        "response.completed",
                    ):
                        info = event.get("message") or event.get("response") or {}
                        self.reported_model = info.get("model") or self.reported_model
                    if kind in ("response.output_text.delta", "response.refusal.delta"):
                        emitted = emitted or bool(event["delta"])
                        yield event["delta"]
                    elif (
                        kind == "content_block_delta"
                        and event["delta"].get("type") == "text_delta"
                    ):
                        yield event["delta"]["text"]
                    elif kind in ("response.failed", "response.incomplete", "error"):
                        raise generation_error(event)
                    if kind == "response.completed" and not emitted:
                        for part in completed_text(info):
                            yield part
                    if kind in ("response.completed", "message_stop"):
                        return
        detail = "The provider connection closed before the answer finished."
        logging.getLogger("nexus").warning("Hosted generation: %s", detail)
        raise HostedError(detail)
