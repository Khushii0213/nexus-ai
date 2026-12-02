import os
import tempfile
from pathlib import Path
import pytest

temp = tempfile.TemporaryDirectory(prefix="nexus-tests-")
os.environ["NEXUS_DATA"] = temp.name
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(temp.name) / "test.db")
os.environ["ALLOW_GUEST"] = "1"
for key in (
    "BRAVE_SEARCH_KEY",
    "FETCH_PAGES",
    "COMPAT_MODEL",
    "COMPAT_URL",
    "EMBEDDING_MODEL_DIR",
    "VISION_MODEL",
    "HF_MODEL_DIR",
):
    os.environ.pop(key, None)
from fastapi.testclient import TestClient
from backend.app.main import app, buckets


@pytest.fixture
def client():
    buckets.clear()
    with TestClient(app, headers={"X-Nexus-Client": "workspace"}) as c:
        yield c


@pytest.fixture
def signed(client):
    assert client.post("/api/v1/auth/guest").status_code == 201
    return client
