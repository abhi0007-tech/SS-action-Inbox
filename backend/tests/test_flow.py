import io
import os
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app import auth, main, processing
from app.database import get_db, make_engine
from app.schemas import Extraction


def png_bytes():
    output = io.BytesIO()
    Image.new("RGB", (500, 150), "white").save(output, "PNG")
    return output.getvalue()


@pytest.fixture
def raw_client(tmp_path, monkeypatch):
    test_url = os.getenv("TEST_DATABASE_URL")
    admin = None
    schema = None
    if test_url:
        admin = make_engine(test_url)
        schema = "inbox_test_" + uuid4().hex
        with admin.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        engine = make_engine(test_url)
        from sqlalchemy import event

        @event.listens_for(engine, "connect")
        def test_schema(connection, _):
            with connection.cursor() as cursor:
                cursor.execute(f'SET search_path TO "{schema}"')
            connection.commit()
    else:
        engine = create_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
                               connect_args={"check_same_thread": False})
    sessions = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(main, "SessionLocal", sessions)
    monkeypatch.setattr(processing, "SessionLocal", sessions)
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(processing, "UPLOAD_DIR", tmp_path)
    monkeypatch.setenv("COOKIE_SECURE", "false")
    auth.attempts.clear()

    def database():
        with sessions() as session:
            yield session

    main.app.dependency_overrides[get_db] = database
    try:
        with TestClient(main.app, headers={"X-Inbox-Request": "1"}) as test_client:
            yield test_client
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()
        if admin is not None:
            # Only the random schema created above is removed, never app data.
            assert schema.startswith("inbox_test_") and len(schema) == 43
            with admin.begin() as connection:
                connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            admin.dispose()


@pytest.fixture
def client(raw_client):
    assert raw_client.post("/api/auth/register", json={
        "username": "test-user", "password": "a-long-test-password"
    }).status_code == 201
    return raw_client


def upload(client):
    return client.post("/api/screenshots", files={"file": ("capture.png", png_bytes(), "image/png")})


def test_upload_through_task_crud_and_lazy_image(client, monkeypatch):
    monkeypatch.setattr(processing.pytesseract, "image_to_string", lambda *a, **kw: "Email the project update.")
    sent = []

    def extract(text):
        sent.append(text)
        return Extraction.model_validate({"tasks": [{"title": "Email project update", "description": "Send to the team"}]})

    monkeypatch.setattr(processing, "extract_tasks", extract)
    response = upload(client)
    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    screenshot_id = response.json()["id"]
    assert sent == ["Email the project update."]
    assert client.get(f"/api/screenshots/{screenshot_id}").json()["status"] == "completed"
    assert "storage_name" not in client.get("/api/screenshots").json()[0]
    tasks = client.get("/api/tasks").json()
    assert len(tasks) == 1
    task_id = tasks[0]["id"]
    assert tasks[0]["screenshot_id"] == screenshot_id
    edited = client.patch(f"/api/tasks/{task_id}", json={"title": "Send weekly update", "description": "Friday", "completed": True})
    assert edited.status_code == 200
    assert edited.json()["completed"] is True
    assert client.get("/api/tasks").json()[0]["title"] == "Send weekly update"
    assert client.patch(f"/api/tasks/{task_id}", json={"title": "  "}).status_code == 422
    assert client.patch(f"/api/tasks/{task_id}", json={"completed": None}).status_code == 422
    image = client.get(f"/api/screenshots/{screenshot_id}/image")
    assert image.headers["content-type"] == "image/png"
    assert image.content == png_bytes()
    assert client.delete(f"/api/tasks/{task_id}").status_code == 204
    assert client.get("/api/tasks").json() == []


def test_invalid_groq_response_fails_without_partial_tasks(client, monkeypatch):
    monkeypatch.setattr(processing.pytesseract, "image_to_string", lambda *a, **kw: "Something actionable")

    def invalid(text):
        return Extraction.model_validate_json('{"tasks":[{"title":"Valid"},{"title":""}]}')

    monkeypatch.setattr(processing, "extract_tasks", invalid)
    screenshot_id = upload(client).json()["id"]
    status = client.get(f"/api/screenshots/{screenshot_id}").json()
    assert status["status"] == "failed"
    assert status["error"]
    assert client.get("/api/tasks").json() == []


def test_blank_ocr_completes_without_calling_groq(client, monkeypatch):
    monkeypatch.setattr(processing.pytesseract, "image_to_string", lambda *a, **kw: " \n")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    screenshot_id = upload(client).json()["id"]
    assert client.get(f"/api/screenshots/{screenshot_id}").json()["status"] == "completed"
    assert client.get("/api/tasks").json() == []


def test_missing_key_fails_with_actionable_error(client, monkeypatch):
    monkeypatch.setattr(processing.pytesseract, "image_to_string", lambda *a, **kw: "Email update")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    screenshot_id = upload(client).json()["id"]
    status = client.get(f"/api/screenshots/{screenshot_id}").json()
    assert status["status"] == "failed"
    assert "GROQ_API_KEY" in status["error"]


@pytest.mark.parametrize("filename,content,mime,expected", [
    ("test.txt", b"text", "text/plain", 415),
    ("fake.png", b"not an image", "image/png", 400),
    ("empty.png", b"", "image/png", 400),
    ("huge.png", b"x" * (main.MAX_UPLOAD_BYTES + 1), "image/png", 413),
])
def test_upload_validation(client, filename, content, mime, expected):
    response = client.post("/api/screenshots", files={"file": (filename, content, mime)})
    assert response.status_code == expected
    assert client.get("/api/screenshots").json() == []


def test_jpeg_upload_and_restart_persistence(client, monkeypatch):
    monkeypatch.setattr(processing.pytesseract, "image_to_string", lambda *a, **kw: "")
    output = io.BytesIO()
    Image.new("RGB", (100, 100), "white").save(output, "JPEG")
    response = client.post("/api/screenshots", files={"file": ("photo.jpg", output.getvalue(), "image/jpeg")})
    assert response.status_code == 202
    screenshot_id = response.json()["id"]
    # A fresh application lifespan uses the same SQLite file.
    with TestClient(main.app) as restarted:
        restarted.cookies.update(client.cookies)
        assert restarted.get(f"/api/screenshots/{screenshot_id}").json()["status"] == "completed"
        assert restarted.get(f"/api/screenshots/{screenshot_id}/image").headers["content-type"] == "image/jpeg"


def test_groq_receives_only_text_and_json_is_validated(monkeypatch):
    calls = []

    class FakeGroq:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def create(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                content='{"tasks":[{"title":"Send update","description":"Today"}]}'
            ))])

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(processing, "Groq", FakeGroq)
    assert processing.extract_tasks("Email update today").tasks[0].title == "Send update"
    assert calls[0]["messages"][1] == {"role": "user", "content": "Email update today"}
    assert calls[0]["response_format"] == {"type": "json_object"}


def test_not_found(client):
    assert client.get("/api/screenshots/missing").status_code == 404
    assert client.get("/api/screenshots/missing/image").status_code == 404
    assert client.patch("/api/tasks/999", json={"completed": True}).status_code == 404
    assert client.delete("/api/tasks/999").status_code == 404


def test_interrupted_pending_capture_is_failed_on_restart(client, monkeypatch):
    monkeypatch.setattr(main, "process_screenshot", lambda screenshot_id: None)
    screenshot_id = upload(client).json()["id"]
    assert client.get(f"/api/screenshots/{screenshot_id}").json()["status"] == "pending"
    with TestClient(main.app) as restarted:
        restarted.cookies.update(client.cookies)
        status = restarted.get(f"/api/screenshots/{screenshot_id}").json()
        assert status["status"] == "failed"
        assert "restart" in status["error"]


def test_missing_tesseract_is_reported(client, monkeypatch):
    def missing(*args, **kwargs):
        raise processing.pytesseract.TesseractNotFoundError()

    monkeypatch.setattr(processing.pytesseract, "image_to_string", missing)
    screenshot_id = upload(client).json()["id"]
    status = client.get(f"/api/screenshots/{screenshot_id}").json()
    assert status["status"] == "failed"
    assert "TESSERACT_CMD" in status["error"]


def test_network_failure_can_be_retried_without_reupload_or_duplicates(client, monkeypatch):
    import httpx
    from groq import APIConnectionError

    monkeypatch.setattr(processing.pytesseract, "image_to_string", lambda *a, **kw: "Email update")

    def disconnected(text):
        raise APIConnectionError(request=httpx.Request("POST", "https://api.groq.com"))

    monkeypatch.setattr(processing, "extract_tasks", disconnected)
    screenshot_id = upload(client).json()["id"]
    status = client.get(f"/api/screenshots/{screenshot_id}").json()
    assert status["status"] == "failed"
    assert "cannot connect to Groq" in status["error"]
    monkeypatch.setattr(processing, "extract_tasks", lambda text: Extraction.model_validate(
        {"tasks": [{"title": "Email update"}]}
    ))
    retry = client.post(f"/api/screenshots/{screenshot_id}/retry")
    assert retry.status_code == 202
    assert retry.json()["status"] == "pending"
    assert client.get(f"/api/screenshots/{screenshot_id}").json()["status"] == "completed"
    assert len(client.get("/api/tasks").json()) == 1
    assert len(client.get("/api/screenshots").json()) == 1
    assert client.post(f"/api/screenshots/{screenshot_id}/retry").status_code == 409
    assert client.post("/api/screenshots/missing/retry").status_code == 404


def test_sample_uses_the_existing_upload_and_processing_flow(client, monkeypatch):
    sample = client.get("/api/sample-screenshot")
    assert sample.status_code == 200
    assert sample.headers["content-type"] == "image/png"
    with Image.open(io.BytesIO(sample.content)) as image:
        assert image.format == "PNG"
        assert image.width > 500
    monkeypatch.setattr(processing.pytesseract, "image_to_string", lambda *a, **kw: "Email the project update")
    monkeypatch.setattr(processing, "extract_tasks", lambda text: Extraction.model_validate(
        {"tasks": [{"title": "Email the project update"}]}
    ))
    response = client.post("/api/screenshots", files={
        "file": ("sample-screenshot.png", sample.content, "image/png")
    })
    assert response.status_code == 202
    capture_id = response.json()["id"]
    assert client.get(f"/api/screenshots/{capture_id}").json()["status"] == "completed"
    assert client.get("/api/tasks").json()[0]["screenshot_id"] == capture_id


def test_health_and_missing_sample(client, monkeypatch, tmp_path):
    assert client.get("/api/health").json() == {"status": "ok"}
    monkeypatch.setattr(main, "SAMPLE_IMAGE_PATH", tmp_path / "missing.png")
    assert client.get("/api/sample-screenshot").status_code == 404


def test_react_serving_preserves_api_errors_and_asset_paths(tmp_path):
    from fastapi import FastAPI
    from app.frontend import SPAStaticFiles

    index = "<!doctype html><html><body>React app</body></html>"
    (tmp_path / "index.html").write_text(index, encoding="utf-8")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log('app');", encoding="utf-8")
    site = FastAPI()

    @site.get("/api/health")
    def site_health():
        return {"status": "ok"}

    site.mount("/", SPAStaticFiles(directory=tmp_path, html=True))
    with TestClient(site) as browser:
        assert browser.get("/").text == index
        assert browser.get("/inbox/open").text == index
        assert browser.get("/assets/app.js").status_code == 200
        assert browser.get("/api/health").json() == {"status": "ok"}
        assert browser.get("/api/unknown").status_code == 404
        assert browser.get("/api/unknown").json() == {"detail": "Not Found"}
        assert browser.get("/assets/missing.js").status_code == 404
        assert browser.get("/.env").status_code == 404
