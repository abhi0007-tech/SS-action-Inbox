import os

import pytest
from sqlalchemy import create_engine, select, text

from app import main
from app.database import postgres_url
from app.import_sqlite import import_sqlite
from app.models import Task, User
from test_flow import raw_client


def test_provider_connection_urls():
    for prefix in ("postgres", "postgresql", "postgresql+psycopg"):
        url = postgres_url(f"{prefix}://user:password@host:5432/db?sslmode=require")
        assert url.drivername == "postgresql+psycopg"
        assert url.query["sslmode"] == "require"
    with pytest.raises(ValueError, match="PostgreSQL"):
        postgres_url("sqlite:///inbox.db")


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="Needs TEST_DATABASE_URL for PostgreSQL")
def test_sqlite_import_preserves_data_sequences_and_refuses_overwrite(raw_client, tmp_path):
    source_path = tmp_path / "legacy.db"
    source = create_engine(f"sqlite:///{source_path.as_posix()}")
    # An actual pre-auth SQLite schema, including SQLite datetime/boolean types.
    with source.begin() as db:
        db.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR(40), password_hash TEXT)"))
        db.execute(text("CREATE TABLE screenshots (id VARCHAR(36) PRIMARY KEY, filename VARCHAR(255), storage_name VARCHAR(50), media_type VARCHAR(20), status VARCHAR(20), error TEXT, created_at DATETIME)"))
        db.execute(text("CREATE TABLE tasks (id INTEGER PRIMARY KEY, screenshot_id VARCHAR(36), title VARCHAR(300), description TEXT, completed BOOLEAN, created_at DATETIME)"))
        db.execute(text("INSERT INTO users VALUES (12, 'old-user', 'preserved-hash')"))
        db.execute(text("INSERT INTO screenshots VALUES ('old-shot', 'old.png', 'old.png', 'image/png', 'completed', NULL, '2026-12-01 12:00:00')"))
        db.execute(text("INSERT INTO tasks VALUES (31, 'old-shot', 'Keep this task', 'Details', 1, '2026-12-01 12:00:00')"))
    source.dispose()
    before = source_path.read_bytes()
    counts = import_sqlite(source_path, main.engine)
    assert counts["users"] == counts["screenshots"] == counts["tasks"] == 1
    assert source_path.read_bytes() == before
    with main.SessionLocal() as db:
        assert db.get(User, 12).password_hash == "preserved-hash"
        assert db.get(Task, 31).completed is True
        new_user = User(username="new-user", password_hash="test-hash")
        new_task = Task(screenshot_id="old-shot", title="Next task")
        db.add_all([new_user, new_task])
        db.commit()
        assert new_user.id > 12 and new_task.id > 31
    assert raw_client.post("/api/auth/register", json={"username": "alice", "password": "a-long-test-password"}).status_code == 201
    assert raw_client.get("/api/tasks").json() == []  # Legacy records remain unowned.
    with pytest.raises(ValueError, match="empty database"):
        import_sqlite(source_path, main.engine)
    with main.SessionLocal() as db:
        assert len(db.scalars(select(Task)).all()) == 2
