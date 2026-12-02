"""Server-controlled inference endpoints. A browser can select only a registered model."""

import asyncio
import base64
import json
import os
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path
import httpx
from starlette.concurrency import iterate_in_threadpool
from . import apple_chat, knowledge, model, store


class Provider:
    name = "Model"
    family = "language model"
    location = "local"
    context = None

    async def generate(self, messages, **opts):
        return "".join([part async for part in self.stream(messages, **opts)])

    def embed(self, text):
        return knowledge.embed(text)

    async def model_info(self):
        available, detail = await self.health_check()
        return dict(
            name=self.name,
            type=self.family,
            location=self.location,
            context=self.context,
            available=available,
            detail=detail,
        )


@lru_cache(maxsize=4)
def cached_checkpoint(path, modified):
    return model.load(path)


class Custom(Provider):
    family = "Educational decoder"

    def __init__(self, path, name="Nexus Mini"):
        self.path = Path(path)
        self.name = name
        if self.path.exists():
            stats = self.path.parent / "metrics.json"
            if stats.exists():
                self.context = (
                    json.loads(stats.read_text()).get("config", {}).get("context")
                )

    async def health_check(self):
        return self.path.is_file(), "CPU · trained text completion"

    async def stream(self, messages, **opts):
        net, tok = await asyncio.to_thread(
            cached_checkpoint, self.path, self.path.stat().st_mtime_ns
        )
        async for part in iterate_in_threadpool(
            model.generate(net, tok, messages[-1]["content"], **opts)
        ):
            yield part


class Ollama(Provider):
    def __init__(self, name):
        self.name = name
        self.base = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")

    async def health_check(self):
        try:
            async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
                r = await client.get(self.base + "/api/tags")
                r.raise_for_status()
                active = any(m["name"] == self.name for m in r.json()["models"])
                return active, "Ollama · " + (
                    "installed" if active else "pull this model on the host"
                )
        except (ValueError, KeyError, httpx.HTTPError):
            return False, "Start Ollama and install this model."

    async def stream(self, messages, **opts):
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(90, connect=4), trust_env=False
        ) as client:
            async with client.stream(
                "POST",
                self.base + "/api/chat",
                json={
                    "model": self.name,
                    "messages": messages,
                    "stream": True,
                    "options": {"num_predict": opts.get("limit", 512)},
                },
            ) as r:
                r.raise_for_status()
                async for line in r.aiter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    if data.get("error"):
                        raise ValueError("Ollama reported a generation error.")
                    part = data.get("message", {}).get("content")
                    if part:
                        yield part
                    if data.get("done"):
                        break


class Compatible(Provider):
    location = "remote"

    def __init__(self, key=None):
        self.name = os.getenv("COMPAT_MODEL", "Compatible endpoint")
        self.base = os.getenv("COMPAT_URL", "").rstrip("/")
        self.key = key or os.getenv("COMPAT_KEY", "")

    async def health_check(self):
        if not self.base.startswith("https://") or not os.getenv("COMPAT_MODEL"):
            return False, "Set COMPAT_URL and COMPAT_MODEL on the server."
        try:
            async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
                r = await client.get(self.base + "/models", headers=self.headers())
                r.raise_for_status()
                return any(
                    m["id"] == self.name for m in r.json()["data"]
                ), "HTTPS inference endpoint"
        except (httpx.HTTPError, ValueError, KeyError):
            return False, "Check the endpoint, model name and API key."

    def headers(self):
        return {"Authorization": "Bearer " + self.key} if self.key else {}

    async def stream(self, messages, **opts):
        if not self.base.startswith("https://"):
            raise ValueError("Configure an HTTPS compatible endpoint.")
        async with httpx.AsyncClient(timeout=90, trust_env=False) as client:
            async with client.stream(
                "POST",
                self.base + "/chat/completions",
                json={
                    "model": self.name,
                    "messages": messages,
                    "max_tokens": opts.get("limit", 512),
                    "stream": True,
                },
                headers=self.headers(),
            ) as r:
                r.raise_for_status()
                async for line in r.aiter_lines():
                    if line.startswith("data:") and (data := line[5:].strip()):
                        if data == "[DONE]":
                            break
                        part = json.loads(data)["choices"][0]["delta"].get("content")
                        if part:
                            yield part


@lru_cache(maxsize=1)
def hf_load(path):
    from transformers import AutoModelForCausalLM, AutoTokenizer

    return (
        AutoModelForCausalLM.from_pretrained(
            path, local_files_only=True, use_safetensors=True
        ).eval(),
        AutoTokenizer.from_pretrained(path, local_files_only=True),
    )


class HuggingFace(Provider):
    name = "Hugging Face"

    async def health_check(self):
        import importlib.util

        path = os.getenv("HF_MODEL_DIR", "")
        available = bool(
            path
            and (Path(path) / "config.json").is_file()
            and any(Path(path).glob("*.safetensors"))
            and importlib.util.find_spec("transformers")
        )
        return (
            available,
            "Local safetensors directory"
            if available
            else "Set HF_MODEL_DIR to an installed causal model.",
        )

    async def stream(self, messages, **opts):
        import torch

        net, tok = await asyncio.to_thread(hf_load, os.environ["HF_MODEL_DIR"])
        prompt = (
            tok.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )
            if tok.chat_template
            else "\n".join(m["role"] + ": " + m["content"] for m in messages)
            + "\nassistant: "
        )
        ids = tok(prompt, return_tensors="pt", truncation=True, max_length=2048)

        def tokens():
            with torch.inference_mode():
                past = None
                current = ids.input_ids
                generated = []
                last = ""
                for _ in range(opts.get("limit", 256)):
                    out = net(input_ids=current, past_key_values=past, use_cache=True)
                    current = out.logits[:, -1].argmax(-1, keepdim=True)
                    if current.item() == tok.eos_token_id:
                        break
                    generated.append(current.item())
                    decoded = tok.decode(
                        generated,
                        skip_special_tokens=True,
                        clean_up_tokenization_spaces=False,
                    )
                    if not decoded.endswith("�"):
                        yield decoded[len(last) :]
                        last = decoded
                    past = out.past_key_values

        async for piece in iterate_in_threadpool(tokens()):
            yield piece


class AppleChat(Provider):
    name = "Apple Intelligence"
    family = "On-device instruction model"

    async def health_check(self):
        return await apple_chat.available()

    async def stream(self, messages, **opts):
        async for delta in apple_chat.stream(messages):
            yield delta


class Offline(Provider):
    name = "Offline reference"
    family = "Reference, arithmetic and document answers"

    async def health_check(self):
        return True, "Built-in explanations, arithmetic and uploaded passages."


async def auto_chat(choices):
    # Remote providers always require explicit selection and consent.
    for identifier in ("ollama", "apple", "hf"):
        adapter = choices[identifier]
        if (await adapter.health_check())[0]:
            return identifier, adapter
    return "offline", choices["offline"]


def catalog(owner, key=None):
    adapters = {
        "offline": Offline(),
        "apple": AppleChat(),
        "starter": Custom(store.STARTER / "checkpoint.pt"),
        "ollama": Ollama(os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")),
        "hf": HuggingFace(),
        "compatible": Compatible(key),
    }
    for row in store.rows(store.select(store.runs).where(store.runs.c.owner == owner)):
        folder = store.DATA / "training" / row["id"]
        metrics = folder / "metrics.json"
        if (
            metrics.exists()
            and json.loads(metrics.read_text()).get("status") == "completed"
        ):
            adapters[row["id"]] = Custom(folder / "checkpoint.pt", row["name"])
    return adapters


async def vision(question, images):
    name = os.getenv("VISION_MODEL")
    if not name:
        raise ValueError("Set VISION_MODEL to an installed Ollama vision model.")
    return await Ollama(name).generate(
        [
            {
                "role": "user",
                "content": question,
                "images": [base64.b64encode(b).decode() for b in images],
            }
        ]
    )


def ocr_available():
    return bool(shutil.which("tesseract"))


def transcribe_images(images):
    binary = shutil.which("tesseract")
    if not binary:
        raise ValueError("Install Tesseract to enable local OCR.")
    sections = []
    for i, image in enumerate(images, 1):
        result = subprocess.run(
            [binary, "stdin", "stdout", "-l", "eng"],
            input=image,
            capture_output=True,
            timeout=20,
            env={**os.environ, "OMP_THREAD_LIMIT": "1"},
        )
        if result.returncode:
            raise ValueError("Local OCR could not process the image.")
        text = result.stdout.decode("utf8", "replace").strip()
        sections.append(f"Image {i}\n\n" + (text[:10000] or "No readable text found."))
    return "Local OCR transcript\n\n" + "\n\n".join(sections)
