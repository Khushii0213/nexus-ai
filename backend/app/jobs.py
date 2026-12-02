"""Single-worker training queue; each run owns its corpus and atomic checkpoint."""

import json
import os
import subprocess
import sys
import threading
from . import model, store as s

lock = threading.Lock()
workers = {}


def folder(identifier):
    return s.DATA / "training" / identifier


def metrics(path):
    f = path / "metrics.json"
    return (
        json.loads(f.read_text()) if f.exists() else {"status": "queued", "history": []}
    )


def launch(owner, name, text, cfg, resume_id=None):
    model.split_records(text, cfg.seed)
    with lock:
        for key in list(workers):
            if workers[key].poll() is not None:
                del workers[key]
        if workers:
            raise ValueError("A training run is active. Try again when it finishes.")
        rid = resume_id or s.add(
            s.runs, owner=owner, name=name, config=model.asdict(cfg)
        )
        path = folder(rid)
        path.mkdir(parents=True, exist_ok=True)
        corpus = path / "corpus.txt"
        if not resume_id:
            corpus.write_text(text)
        (path / "cancel").unlink(missing_ok=True)
        args = [
            sys.executable,
            "-m",
            "backend.app.model",
            "--corpus",
            str(corpus),
            "--out",
            str(path),
            "--config",
            json.dumps(model.asdict(cfg)),
        ]
        if resume_id:
            args.append("--resume")
        model.write_json(path / "metrics.json", {"status": "queued", "history": []})
        try:
            with (path / "worker.log").open("ab") as log:
                workers[rid] = subprocess.Popen(
                    args,
                    cwd=s.ROOT,
                    stdout=log,
                    stderr=log,
                    env={
                        **os.environ,
                        "OMP_NUM_THREADS": "2",
                        "NEXUS_WORKER_PARENT": str(os.getpid()),
                    },
                )
        except OSError:
            model.write_json(
                path / "metrics.json",
                {"status": "failed", "error": "Worker could not start."},
            )
            raise
        return rid


def stop():
    with lock:
        for rid, proc in workers.items():
            if proc.poll() is None:
                (folder(rid) / "cancel").touch()
        for proc in workers.values():
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait()
        workers.clear()
