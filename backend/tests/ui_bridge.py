"""Line-oriented HTTP test transport used exclusively by the offline UI integration suite."""

import json
import os
import sys
import tempfile

with tempfile.TemporaryDirectory(prefix="nexus-dom-") as path:
    os.environ["NEXUS_DATA"] = path
    os.environ["DATABASE_URL"] = "sqlite:///" + path + "/db.sqlite"
    os.environ["ALLOW_GUEST"] = "1"
    from fastapi.testclient import TestClient
    from backend.app.main import app

    with TestClient(app) as client:
        for line in sys.stdin:
            req = json.loads(line)
            try:
                kwargs = {"headers": req["headers"]}
                if req.get("body") is not None:
                    kwargs["content"] = req["body"].encode()
                r = client.request(req["method"], req["url"], **kwargs)
                reply = {
                    "status": r.status_code,
                    "body": r.text,
                    "type": r.headers.get("content-type"),
                }
            except Exception as e:
                reply = {"status": 500, "body": json.dumps({"detail": str(e)})}
            print(json.dumps({"id": req["id"], **reply}), flush=True)
