"""A small, causal word-piece language model. All training starts from random weights."""

import argparse
import hashlib
import json
import math
import os
import random
import re
import time
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path

import torch
from torch import nn
from torch.nn import functional as F


@dataclass
class Config:
    context: int = 48
    width: int = 48
    heads: int = 4
    layers: int = 2
    batch: int = 16
    steps: int = 360
    seed: int = 42
    lr: float = 0.002
    device: str = "cpu"
    patience: int = 0


def pieces(text):
    return re.findall(r"\w+|[^\w\s]|\s+", text)


class Tokenizer:
    def __init__(self, vocabulary):
        self.vocabulary = vocabulary
        self.index = {word: i for i, word in enumerate(vocabulary)}

    @classmethod
    def fit(cls, records):
        return cls(
            ["<unknown>", "<start>", "<end>"]
            + sorted({p for row in records for p in pieces(row)})
        )

    def encode(self, text):
        return [self.index.get(p, 0) for p in pieces(text)]

    def decode(self, ids):
        return "".join(self.vocabulary[i] if i else "�" for i in ids if i not in (1, 2))


class Block(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        self.attention = nn.MultiheadAttention(cfg.width, cfg.heads, batch_first=True)
        self.norm1 = nn.LayerNorm(cfg.width)
        self.norm2 = nn.LayerNorm(cfg.width)
        self.feedforward = nn.Sequential(
            nn.Linear(cfg.width, cfg.width * 4),
            nn.GELU(),
            nn.Linear(cfg.width * 4, cfg.width),
        )

    def forward(self, x, mask):
        normalized = self.norm1(x)
        x = (
            x
            + self.attention(
                normalized, normalized, normalized, attn_mask=mask, need_weights=False
            )[0]
        )
        return x + self.feedforward(self.norm2(x))


class Decoder(nn.Module):
    def __init__(self, cfg, size):
        super().__init__()
        self.cfg = cfg
        self.tokens = nn.Embedding(size, cfg.width)
        self.positions = nn.Embedding(cfg.context, cfg.width)
        self.blocks = nn.ModuleList(Block(cfg) for _ in range(cfg.layers))
        self.norm = nn.LayerNorm(cfg.width)
        self.output = nn.Linear(cfg.width, size)
        self.register_buffer(
            "mask",
            torch.ones(cfg.context, cfg.context, dtype=torch.bool).triu(1),
            persistent=False,
        )

    def forward(self, ids):
        length = ids.shape[1]
        x = self.tokens(ids) + self.positions(torch.arange(length, device=ids.device))
        for layer in self.blocks:
            x = layer(x, self.mask[:length, :length])
        return self.output(self.norm(x))


def split_records(text, seed):
    rows = sorted(
        {
            unicodedata.normalize("NFKC", " ".join(row.split()))
            for row in text.splitlines()
        }
        - {""}
    )
    if len(rows) < 12:
        raise ValueError(
            "Use at least 12 distinct nonempty lines, one complete record per line."
        )
    random.Random(seed).shuffle(rows)
    n = max(1, len(rows) // 10)
    return rows[2 * n :], rows[:n], rows[n : 2 * n]


def sequence(rows, tokenizer):
    return torch.tensor(
        [token for row in rows for token in [1, *tokenizer.encode(row), 2]]
    )


@torch.no_grad()
def evaluate(model, data):
    total, count = 0.0, 0
    for i in range(0, len(data) - 1, model.cfg.context):
        window = data[i : i + model.cfg.context + 1]
        device = next(model.parameters()).device
        window = window.to(device)
        logits = model(window[:-1][None])[0]
        total += F.cross_entropy(logits, window[1:], reduction="sum").item()
        count += len(window) - 1
    return total / count


@torch.inference_mode()
def generate(
    model,
    tokenizer,
    prompt,
    limit=64,
    temperature=0.75,
    top_k=12,
    top_p=0.94,
    repetition=1.05,
):
    ids = [1, *tokenizer.encode(prompt)]
    for _ in range(limit):
        scores = model(
            torch.tensor(
                [ids[-model.cfg.context :]], device=next(model.parameters()).device
            )
        )[0, -1].clone()
        scores[:2] = -torch.inf
        previous = list(set(ids[-24:]) - {0, 1})
        scores[previous] = torch.where(
            scores[previous] > 0,
            scores[previous] / repetition,
            scores[previous] * repetition,
        )
        values, index = (scores / max(0.05, temperature)).topk(
            min(max(1, top_k), len(scores))
        )
        probs = values.softmax(0)
        probs[(probs.cumsum(0) - probs) >= top_p] = 0
        token = index[torch.multinomial(probs, 1)].item()
        if token == 2:
            break
        ids.append(token)
        yield tokenizer.decode([token])


def write_json(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2))
    os.replace(tmp, path)


def load(path):
    state = torch.load(path, map_location="cpu", weights_only=True)
    tokenizer = Tokenizer(state["vocab"])
    model = Decoder(Config(**state["config"]), len(tokenizer.vocabulary))
    model.load_state_dict(state["model"])
    return model.eval(), tokenizer


def train(corpus, out, cfg, resume=False):
    if cfg.width % cfg.heads or not (
        8 <= cfg.context <= 256
        and 1 <= cfg.steps <= 5000
        and 1 <= cfg.batch <= 64
        and 8 <= cfg.width <= 256
        and 1 <= cfg.layers <= 6
    ):
        raise ValueError("Unsupported model dimensions or training budget.")
    out.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(2)
    torch.manual_seed(cfg.seed)
    raw = corpus.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    groups = split_records(raw.decode("utf8"), cfg.seed)
    tok = Tokenizer.fit(groups[0])
    if len(tok.vocabulary) > 16000:
        raise ValueError("Reduce vocabulary below 16,000 pieces for this CPU profile.")
    train_ids, valid, test = [sequence(rows, tok) for rows in groups]
    ctx = min(cfg.context, len(train_ids) - 1)
    if cfg.device not in ("cpu", "mps", "cuda"):
        raise ValueError("Select cpu, mps or cuda.")
    device = torch.device(cfg.device)
    model = Decoder(cfg, len(tok.vocabulary)).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=cfg.lr)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=cfg.steps)
    path = out / "checkpoint.pt"
    stats = dict(
        status="running",
        config=asdict(cfg),
        device=cfg.device,
        torch_version=str(torch.__version__),
        corpus_sha256=digest,
        records=list(map(len, groups)),
        vocabulary=len(tok.vocabulary),
        parameters=sum(p.numel() for p in model.parameters()),
        step=0,
        tokens=0,
        duration_s=0,
        history=[],
    )
    if resume:
        saved = torch.load(path, map_location="cpu", weights_only=True)
        if (
            asdict(Config(**saved["config"])) != asdict(cfg)
            or saved["stats"]["corpus_sha256"] != digest
        ):
            raise ValueError("Resume requires the same corpus and configuration.")
        stats = saved["stats"]
        model.load_state_dict(saved["model"])
        opt.load_state_dict(saved["optimizer"])
        sched.load_state_dict(saved["scheduler"])
        torch.set_rng_state(saved["rng"])
    started = time.monotonic()
    elapsed = stats["duration_s"]
    write_json(out / "tokenizer.json", tok.vocabulary)
    stats["status"] = "running"
    for step in range(stats["step"] + 1, cfg.steps + 1):
        if (out / "cancel").exists() or (
            os.getenv("NEXUS_WORKER_PARENT")
            and os.getppid() != int(os.environ["NEXUS_WORKER_PARENT"])
        ):
            stats["status"] = "cancelled"
            break
        start = torch.randint(len(train_ids) - ctx, (cfg.batch, 1))
        window = train_ids[start + torch.arange(ctx + 1)].to(device)
        logits = model(window[:, :-1])
        loss = F.cross_entropy(logits.flatten(0, 1), window[:, 1:].flatten())
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        sched.step()
        if (
            step == 1
            or step % max(1, min(25, cfg.steps // 8)) == 0
            or step == cfg.steps
        ):
            stats.update(
                step=step,
                tokens=step * cfg.batch * ctx,
                duration_s=elapsed + time.monotonic() - started,
            )
            stats["history"].append(
                dict(step=step, train=loss.item(), validation=evaluate(model, valid))
            )
            tmp = path.with_suffix(".tmp")
            torch.save(
                dict(
                    config=asdict(cfg),
                    vocab=tok.vocabulary,
                    model=model.state_dict(),
                    optimizer=opt.state_dict(),
                    scheduler=sched.state_dict(),
                    rng=torch.get_rng_state(),
                    stats=stats,
                ),
                tmp,
            )
            os.replace(tmp, path)
            write_json(out / "metrics.json", stats)
            history = stats["history"]
            if cfg.patience > 0 and len(history) > cfg.patience:
                previous = min(h["validation"] for h in history[: -cfg.patience])
                recent = min(h["validation"] for h in history[-cfg.patience :])
                if recent >= previous:
                    stats["stopped_early"] = True
                    break
    if stats["status"] != "cancelled":
        loss = evaluate(model, test)
        stats.update(
            status="completed",
            test_loss=loss,
            perplexity=math.exp(loss),
            sample="".join(generate(model, tok, "The robot ", limit=48)),
        )
    write_json(out / "metrics.json", stats)
    return stats


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--corpus", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--config", type=json.loads, default={})
    p.add_argument("--resume", action="store_true")
    a = p.parse_args()
    try:
        print(json.dumps(train(a.corpus, a.out, Config(**a.config), a.resume)))
    except Exception as e:
        a.out.mkdir(parents=True, exist_ok=True)
        write_json(a.out / "metrics.json", {"status": "failed", "error": str(e)[:200]})
        raise
