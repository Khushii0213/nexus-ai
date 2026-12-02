"""Versioned relational storage shared by PostgreSQL and the local SQLite profile."""

import hashlib
import os
import secrets
import time
import uuid
from pathlib import Path
from sqlalchemy import (
    JSON,
    Column,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    event,
    insert,
    select,
)
from sqlalchemy.pool import StaticPool

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.getenv("NEXUS_DATA", ROOT / "data")).resolve()
DATA.mkdir(parents=True, exist_ok=True)
STARTER = ROOT / "model-lab/checkpoints/starter"
URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA / 'nexus.db'}")
engine = create_engine(
    URL,
    pool_pre_ping=True,
    **(
        {
            "connect_args": {"check_same_thread": False},
            **({"poolclass": StaticPool} if URL.endswith(":memory:") else {}),
        }
        if URL.startswith("sqlite")
        else {}
    ),
)
if URL.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def configure(db, _):
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=10000")


meta = MetaData()


def ident():
    return Column("id", String(64), primary_key=True, default=lambda: str(uuid.uuid4()))


def parent(name, target):
    return Column(
        name,
        String(64),
        ForeignKey(target + ".id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )


def owner():
    return parent("owner", "users")


def created():
    return Column("created", Float, default=time.time, nullable=False, index=True)


def val(name, typ=Text, **kw):
    return Column(name, typ, nullable=False, **kw)


versions = Table("schema_versions", meta, val("version", Integer, primary_key=True))
users = Table(
    "users",
    meta,
    ident(),
    val("name", String(64), unique=True),
    val("password"),
    created(),
)
sessions = Table(
    "sessions",
    meta,
    val("id", String(64), primary_key=True),
    owner(),
    val("expires", Float, index=True),
)
prefs = Table(
    "user_preferences",
    meta,
    Column(
        "owner",
        String(64),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    val("data", JSON),
)
projects = Table("projects", meta, ident(), owner(), val("title"), created())
chats = Table(
    "conversations",
    meta,
    ident(),
    owner(),
    Column(
        "project", String(64), ForeignKey("projects.id", ondelete="CASCADE"), index=True
    ),
    val("title"),
    created(),
)
messages = Table(
    "messages",
    meta,
    ident(),
    parent("chat", "conversations"),
    val("role"),
    val("content"),
    val("meta", JSON, default=dict),
    created(),
)
feedback = Table(
    "feedback",
    meta,
    Column(
        "message",
        String(64),
        ForeignKey("messages.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    owner(),
    val("vote", Integer),
)
memories = Table(
    "memories",
    meta,
    ident(),
    owner(),
    val("text"),
    val("expires", Float),
    val("vector", JSON),
    created(),
)
docs = Table(
    "documents",
    meta,
    ident(),
    owner(),
    Column(
        "project", String(64), ForeignKey("projects.id", ondelete="CASCADE"), index=True
    ),
    val("name"),
    val("size", Integer),
    val("kind"),
    val("stats", JSON),
    created(),
)
chunks = Table(
    "document_chunks",
    meta,
    ident(),
    parent("doc", "documents"),
    val("page", Integer),
    val("ordinal", Integer),
    val("text"),
    val("vector", JSON),
)
runs = Table(
    "training_runs", meta, ident(), owner(), val("name"), val("config", JSON), created()
)
agents = Table(
    "agent_runs",
    meta,
    ident(),
    parent("chat", "conversations"),
    val("status"),
    val("model"),
    created(),
)
events = Table(
    "agent_events",
    meta,
    ident(),
    parent("run", "agent_runs"),
    val("agent"),
    val("summary"),
    val("duration_ms", Float),
    created(),
)


def migrate():
    with engine.begin() as db:
        if URL.startswith("postgresql"):
            db.exec_driver_sql("SELECT pg_advisory_xact_lock(746251)")
        versions.create(db, checkfirst=True)
        version = db.scalar(
            select(versions.c.version).order_by(versions.c.version.desc()).limit(1)
        )
        if version is None:
            meta.create_all(db)
            db.execute(insert(versions).values(version=1))
        elif version != 1:
            raise RuntimeError("Unsupported database schema revision")


def hash_token(s):
    return hashlib.sha256(s.encode()).hexdigest()


def password_hash(value, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(
        value.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=3, maxmem=96 * 1024**2
    )
    return salt + "." + digest.hex()


def add(table, **fields):
    with engine.begin() as db:
        return db.execute(insert(table).values(**fields)).inserted_primary_key[0]


def rows(query):
    with engine.connect() as db:
        return [dict(r) for r in db.execute(query).mappings()]


def first(query):
    found = rows(query.limit(1))
    return found[0] if found else None


def change(query):
    with engine.begin() as db:
        return db.execute(query).rowcount


if __name__ == "__main__":
    migrate()
