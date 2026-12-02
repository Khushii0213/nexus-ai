"""Bounded extraction and tenant-scoped hybrid retrieval."""

import csv
import hashlib
import io
import math
import os
import json
import subprocess
import sys
import re
import zipfile
from collections import Counter
from functools import lru_cache
from pathlib import Path
from sqlalchemy import select
from . import store as s

MAX_FILE = 5 * 1024 * 1024
STOP = set(
    "the a an of what was is are in for how much does and to me show tell my document says about from who at do".split()
)


def words(text):
    return [w for w in re.findall(r"[^\W_]+", text.casefold()) if w not in STOP]


@lru_cache(maxsize=1)
def encoder():
    path = os.getenv("EMBEDDING_MODEL_DIR")
    if path:
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(path, local_files_only=True)
    return None


def embed(text):
    if encoder():
        return encoder().encode(text, normalize_embeddings=True).tolist()
    v = [0.0] * 256
    for token in words(text):
        i = int.from_bytes(
            hashlib.blake2s(token.encode(), digest_size=4).digest(), "little"
        ) % len(v)
        v[i] += 1
    norm = math.sqrt(sum(x * x for x in v)) or 1
    return [round(x / norm, 6) for x in v]


def similarity(a, b):
    return sum(x * y for x, y in zip(a, b)) if len(a) == len(b) else 0


def archive_check(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        entries = z.infolist()
        if (
            len(entries) > 2048
            or sum(f.file_size for f in entries) > 20 * 1024**2
            or any(f.flag_bits & 1 for f in entries)
        ):
            raise ValueError("Compressed document exceeds extraction limits.")


def tabular(rows):
    rows = list(rows)
    if len(rows) > 10001 or any(len(row) > 128 for row in rows):
        raise ValueError("Use up to 10,000 data rows and 128 columns.")
    if not rows:
        return [], {}
    names, *data = rows
    fields = {}
    for i, key in enumerate(names):
        numbers = []
        for row in data:
            try:
                v = float(row[i])
                if math.isfinite(v):
                    numbers.append(v)
            except (IndexError, ValueError, TypeError):
                pass
        if numbers:
            fields[str(key)[:100]] = dict(
                count=len(numbers),
                min=min(numbers),
                max=max(numbers),
                mean=sum(v / len(numbers) for v in numbers),
            )
    lines = [" | ".join(f"{k}={v}" for k, v in zip(names, row)) for row in data]
    return [(1, "\n".join(lines))], dict(
        rows=len(data), columns=len(names), numeric=fields
    )


def extract(name, data):
    ext = Path(name).suffix.lower()
    if not data or len(data) > MAX_FILE:
        raise ValueError("File must be between 1 byte and 5 MiB.")
    buf = io.BytesIO(data)
    stats = {}
    if ext in (".txt", ".md", ".csv"):
        text = data.decode("utf-8-sig")
        if "\x00" in text:
            raise ValueError("Expected a UTF-8 text file.")
        pages = [(1, text)]
        if ext == ".csv":
            pages, stats = tabular(csv.reader(io.StringIO(text)))
    elif ext == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF header.")
        try:
            import pymupdf
        except ImportError:
            from pypdf import PdfReader

            reader = PdfReader(buf)
            if reader.is_encrypted or len(reader.pages) > 200:
                raise ValueError("Use an unencrypted PDF with up to 200 pages.")
            pages = [
                (i + 1, p.extract_text() or "") for i, p in enumerate(reader.pages)
            ]
        else:
            with pymupdf.open(stream=data, filetype="pdf") as reader:
                if reader.needs_pass or len(reader) > 200:
                    raise ValueError("Use an unencrypted PDF with up to 200 pages.")
                pages = [(i + 1, p.get_text()) for i, p in enumerate(reader)]
    elif ext == ".docx":
        archive_check(data)
        from docx import Document

        d = Document(buf)
        pages = [
            (
                1,
                "\n".join(
                    [p.text for p in d.paragraphs]
                    + [
                        " | ".join(c.text for c in row.cells)
                        for t in d.tables
                        for row in t.rows
                    ]
                ),
            )
        ]
    elif ext == ".xlsx":
        archive_check(data)
        from openpyxl import load_workbook

        book = load_workbook(buf, read_only=True, data_only=True)
        pages = []
        stats = {"sheets": {}}
        try:
            for i, sheet in enumerate(book.worksheets):
                if (
                    i >= 20
                    or (sheet.max_row or 0) > 10001
                    or (sheet.max_column or 0) > 128
                ):
                    raise ValueError("Spreadsheet exceeds worksheet limits.")
                page, st = tabular(sheet.values)
                pages.extend((i + 1, t) for _, t in page)
                stats["sheets"][sheet.title] = st
        finally:
            book.close()
    else:
        raise ValueError("Supported documents are PDF, DOCX, TXT, MD, CSV and XLSX.")
    if sum(len(t) for _, t in pages) > 1_000_000:
        raise ValueError("Extracted text exceeds one million characters.")
    return pages, stats


def chunkify(pages):
    output = []
    for page, text in pages:
        clean = " ".join(text.split())
        for i in range(0, len(clean), 750):
            section = clean[i : i + 900]
            if section:
                output.append(
                    dict(
                        page=page,
                        ordinal=len(output) + 1,
                        text=section,
                        vector=embed(section),
                    )
                )
    if not output:
        raise ValueError("No readable text. Scanned PDFs need OCR first.")
    return output


def ingest(owner, project, name, data):
    if not data or len(data) > MAX_FILE:
        raise ValueError("File must be between 1 byte and 5 MiB.")
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "backend.app.parser_worker", name],
            input=data,
            capture_output=True,
            cwd=s.ROOT,
            timeout=18,
            env={
                k: v
                for k, v in os.environ.items()
                if k
                in ("PATH", "PYTHONPATH", "LANG", "TMPDIR", "NEXUS_DATA", "SYSTEMROOT")
            },
        )
        result = json.loads(proc.stdout)
    except (subprocess.TimeoutExpired, ValueError):
        raise ValueError(
            "Document exceeds parser limits or could not be opened."
        ) from None
    if "error" in result:
        raise ValueError(result["error"])
    pages, stats = result["pages"], result["stats"]
    parts = chunkify(pages)
    with s.engine.begin() as db:
        identifier = db.execute(
            s.docs.insert().values(
                owner=owner,
                project=project,
                name=name,
                size=len(data),
                kind=Path(name).suffix[1:],
                stats=stats,
            )
        ).inserted_primary_key[0]
        db.execute(s.chunks.insert(), [dict(doc=identifier, **p) for p in parts])
    return identifier


def retrieve(owner, query, project=None, ids=None, limit=4):
    d, c = s.docs, s.chunks
    stmt = (
        select(
            c.c.id,
            c.c.doc,
            c.c.text,
            c.c.ordinal,
            c.c.page,
            c.c.vector,
            d.c.name,
            d.c.stats,
        )
        .join(d, c.c.doc == d.c.id)
        .where(d.c.owner == owner, d.c.project == project)
    )
    if ids:
        stmt = stmt.where(d.c.id.in_(ids))
    items = s.rows(stmt)
    tokens = set(words(query))
    counts = Counter(
        w for row in items for w in tokens.intersection(words(row["text"]))
    )
    qv = embed(query)
    cosine_by_id = {}
    if items:
        try:
            import faiss
            import numpy as np

            matching = [row for row in items if len(row["vector"]) == len(qv)]
            if matching:
                index = faiss.IndexFlatIP(len(qv))
                index.add(
                    np.asarray([row["vector"] for row in matching], dtype="float32")
                )
                scores, indices = index.search(
                    np.asarray([qv], dtype="float32"), len(matching)
                )
                cosine_by_id = {
                    matching[i]["id"]: float(v) for i, v in zip(indices[0], scores[0])
                }
        except ImportError:
            pass
    for row in items:
        terms = set(words(row["text"]))
        lexical = sum(
            math.log(1 + (len(items) + 1) / (counts[w] + 1)) for w in tokens & terms
        )
        vector = row.pop("vector")
        cosine = (
            cosine_by_id[row["id"]]
            if row["id"] in cosine_by_id
            else similarity(qv, vector)
        )
        row["score"] = (
            lexical + 0.5 * max(0, cosine)
            if lexical or (encoder() and cosine > 0.4)
            else 0
        )
    return sorted((r for r in items if r["score"] > 0), key=lambda r: -r["score"])[
        :limit
    ]
