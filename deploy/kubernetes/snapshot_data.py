"""Make a private migration archive. Stop the source backend before running."""
import sqlite3
import tarfile
from datetime import datetime, timezone
from pathlib import Path

root = Path(__file__).resolve().parents[2]
data = root / "backend" / "data"
state = root / "backend" / ".k8s-state" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
state.mkdir(parents=True, exist_ok=False)
database = data / "inbox.db"
if not database.is_file():
    raise SystemExit("No local database found to migrate.")

with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as source:
    with sqlite3.connect(state / "inbox.db") as destination:
        source.backup(destination)
    print("Screenshots:", source.execute("SELECT count(*) FROM screenshots").fetchone()[0])
    print("Tasks:", source.execute("SELECT count(*) FROM tasks").fetchone()[0])

archive = state / "migration.tar"
with tarfile.open(archive, "w") as output:
    output.add(state / "inbox.db", arcname="inbox.db")
    if (data / "uploads").is_dir():
        output.add(data / "uploads", arcname="uploads")
print("Private migration archive:", archive)
