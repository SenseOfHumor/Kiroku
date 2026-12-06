import uuid

from fastapi.testclient import TestClient

import kiroku.app as module
from kiroku.app import app

client = TestClient(app)


def test_origin_and_host_boundary():
    assert (
        client.get("/api/status", headers={"host": "evil.example"}).status_code == 403
    )
    assert (
        client.post(
            "/api/model/download", headers={"origin": "https://evil.example"}
        ).status_code
        == 403
    )
    assert client.get("/api/status").status_code == 200


def test_documents_and_validation():
    id = str(uuid.uuid4())
    assert (
        client.put(
            "/api/documents/" + id, json={"title": "Notes", "markdown": "# Hello"}
        ).status_code
        == 200
    )
    assert client.get("/api/documents/" + id).json()["markdown"] == "# Hello"
    assert any(d["id"] == id for d in client.get("/api/documents").json())
    assert client.delete("/api/documents/" + id).status_code == 204
    assert client.get("/api/documents/" + id).status_code == 404
    assert client.put("/api/documents/../../bad", json={}).status_code in (
        404,
        405,
        422,
    )
    assert (
        client.put(
            "/api/documents/" + id, json={"title": "", "markdown": ""}
        ).status_code
        == 422
    )


def test_missing_model_upload_is_actionable(monkeypatch):
    monkeypatch.setattr(module, "model_location", lambda: None)
    r = client.post("/api/jobs", files={"file": ("sample.wav", b"audio")})
    assert r.status_code == 409 and "model" in r.json()["detail"]


def test_empty_oversize_and_queue_full(monkeypatch):
    monkeypatch.setattr(module, "model_location", lambda: "/model")
    monkeypatch.setattr(module.shutil, "which", lambda _: "/ffmpeg")
    assert (
        client.post("/api/jobs", files={"file": ("empty.wav", b"")}).status_code == 422
    )
    monkeypatch.setattr(module, "MAX_UPLOAD", 3)
    assert (
        client.post("/api/jobs", files={"file": ("large.wav", b"1234")}).status_code
        == 413
    )
    assert not list(module.uploads.glob("*.media"))
    for _ in range(4):
        assert module.jobs.slots.acquire(blocking=False)
    try:
        assert (
            client.post("/api/jobs", files={"file": ("sample.wav", b"12")}).status_code
            == 429
        )
    finally:
        for _ in range(4):
            module.jobs.slots.release()
