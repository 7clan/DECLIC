from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import kumo_studio


def client():
    app = FastAPI()
    kumo_studio.install(app, lambda: {"id": "owner"})
    return TestClient(app)


def test_disabled_and_document_ownership(monkeypatch):
    monkeypatch.delenv("DECLIC_ENABLE_KUMO", raising=False)
    with client() as c:
        assert c.get("/api/studio/kumo/status").json()["enabled"] is False
        assert c.post("/api/studio/kumo/lesson", json={"document_id": "doc"}).status_code == 403
        monkeypatch.setenv("DECLIC_ENABLE_KUMO", "1")
        calls = []
        def missing(sql, params):
            calls.append((sql, params))
            return None
        monkeypatch.setattr(kumo_studio, "one", missing)
        assert c.post("/api/studio/kumo/lesson", json={"document_id": "doc"}).status_code == 404
        assert calls[0][1] == ("doc", "owner")


def test_local_compiler_receives_owned_data(monkeypatch):
    monkeypatch.setenv("DECLIC_ENABLE_KUMO", "1")
    monkeypatch.setenv("DECLIC_KUMO_GGUF", "local.gguf")
    monkeypatch.setattr(kumo_studio, "one", lambda sql, params: {"data": b"pdf"})
    monkeypatch.setattr(kumo_studio, "make_lesson",
                        lambda data, page, lang, model, use: {"received": [data.decode(), page, lang, model, use]})
    with client() as c:
        response = c.post("/api/studio/kumo/lesson",
                          json={"document_id": "doc", "page": 2, "lang": "en", "use_kumo": False})
        assert response.status_code == 200
        assert response.json()["received"] == ["pdf", 2, "en", None, False]
        assert c.post("/api/studio/kumo/lesson", json={"document_id": "doc", "page": -1}).status_code == 422
