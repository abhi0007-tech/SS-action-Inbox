import time

from sqlalchemy import create_engine, inspect, select, text

from app import auth, main, processing
from app.migration import migrate_ownership
from app.models import LoginSession, User
from app.schemas import Extraction
from test_flow import raw_client, png_bytes


def register(client, username="alice"):
    return client.post("/api/auth/register", json={"username": username, "password": "correct-long-password"})


def test_accounts_sessions_passwords_and_logout(raw_client):
    client = raw_client
    assert client.get("/api/auth/me").status_code == 401
    response = register(client, "Alice")
    assert response.status_code == 201
    assert response.json()["username"] == "alice"
    assert set(response.json()) == {"id", "username"}
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Path=/api" in cookie
    old_cookie = client.cookies.get(auth.COOKIE)
    with main.SessionLocal() as db:
        user = db.scalar(select(User))
        assert user.password_hash.startswith("$argon2id$")
        assert "correct-long-password" not in user.password_hash
        assert db.get(LoginSession, auth.token_digest(old_cookie)) is not None
    assert client.get("/api/auth/me").json()["username"] == "alice"
    assert register(client, "ALICE").status_code == 409
    assert client.post("/api/auth/logout").status_code == 204
    client.cookies.set(auth.COOKIE, old_cookie)
    assert client.get("/api/auth/me").status_code == 401
    client.cookies.clear()
    for username in ("alice", "unknown"):
        assert client.post("/api/auth/login", json={"username": username, "password": "incorrect-password"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "ALICE", "password": "correct-long-password"}).status_code == 200
    assert client.cookies.get(auth.COOKIE) != old_cookie
    with main.SessionLocal() as db:
        db.scalar(select(LoginSession)).expires_at = int(time.time()) - 1
        db.commit()
    assert client.get("/api/auth/me").status_code == 401


def test_two_users_cannot_access_each_others_data(raw_client, monkeypatch):
    client = raw_client
    monkeypatch.setattr(processing.pytesseract, "image_to_string", lambda *a, **kw: "Email update")
    monkeypatch.setattr(processing, "extract_tasks", lambda _: Extraction.model_validate({"tasks": [{"title": "Email update"}]}))
    register(client)
    alice_cookie = client.cookies.get(auth.COOKIE)
    shot = client.post("/api/screenshots", files={"file": ("a.png", png_bytes(), "image/png")}).json()
    task = client.get("/api/tasks").json()[0]
    assert client.get(f'/api/screenshots/{shot["id"]}/image').status_code == 200
    client.cookies.clear()
    register(client, "bob")
    assert client.get("/api/tasks").json() == []
    assert client.get("/api/screenshots").json() == []
    for suffix in ("", "/image"):
        assert client.get(f'/api/screenshots/{shot["id"]}{suffix}').status_code == 404
    assert client.post(f'/api/screenshots/{shot["id"]}/retry').status_code == 404
    assert client.patch(f'/api/tasks/{task["id"]}', json={"completed": True}).status_code == 404
    assert client.delete(f'/api/tasks/{task["id"]}').status_code == 404
    # Supplying an owner in a task payload cannot transfer ownership.
    assert client.patch(f'/api/tasks/{task["id"]}', json={"owner_id": 2}).status_code == 422
    client.cookies.clear()
    for path in ("/api/tasks", "/api/screenshots", f'/api/screenshots/{shot["id"]}', f'/api/screenshots/{shot["id"]}/image'):
        assert client.get(path).status_code == 401
    assert client.post("/api/screenshots", files={"file": ("a.png", png_bytes(), "image/png")}).status_code == 401
    assert client.patch(f'/api/tasks/{task["id"]}', json={"completed": True}).status_code == 401
    assert client.delete(f'/api/tasks/{task["id"]}').status_code == 401
    client.cookies.set(auth.COOKIE, alice_cookie)
    assert len(client.get("/api/tasks").json()) == 1


def test_validation_csrf_and_throttle(raw_client):
    client = raw_client
    assert client.post("/api/auth/register", json={"username": "aa", "password": "short"}).status_code == 422
    assert client.post("/api/auth/register", json={"username": "has spaces", "password": "correct-long-password"}).status_code == 422
    client.headers.pop("X-Inbox-Request")
    assert register(client).status_code == 403
    assert client.post("/api/auth/logout").status_code == 403
    assert client.post("/api/screenshots", files={"file": ("a.png", png_bytes(), "image/png")}).status_code == 403
    preflight = client.options("/api/auth/login", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "X-Inbox-Request"})
    assert "access-control-allow-origin" not in preflight.headers
    client.headers["X-Inbox-Request"] = "1"
    auth.attempts.clear()
    for _ in range(20):
        assert client.post("/api/auth/login", json={"username": "nobody", "password": "incorrect-password"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "nobody", "password": "incorrect-password"}).status_code == 429


def test_secure_cookie_setting(raw_client, monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "true")
    assert "Secure" in register(raw_client).headers["set-cookie"]


def test_legacy_schema_migration_preserves_unowned_records(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'legacy.db').as_posix()}")
    with engine.begin() as db:
        db.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        db.execute(text("CREATE TABLE screenshots (id TEXT PRIMARY KEY, filename TEXT)"))
        db.execute(text("INSERT INTO screenshots VALUES ('legacy', 'private.png')"))
    migrate_ownership(engine)
    migrate_ownership(engine)
    with engine.connect() as db:
        assert db.execute(text("SELECT filename, owner_id FROM screenshots")).one() == ("private.png", None)
        assert "owner_id" in {c["name"] for c in inspect(db).get_columns("screenshots")}
    engine.dispose()
