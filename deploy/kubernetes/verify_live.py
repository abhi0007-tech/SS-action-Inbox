"""Verify the Kubernetes app with a disposable image and one real Groq call."""
import io
import sqlite3
import subprocess
import time
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).resolve().parents[2]
image = Image.new("RGB", (1200, 180), "white")
font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 36)
ImageDraw.Draw(image).text((30, 50), "Please email the project update to Priya.", fill="black", font=font)
buffer = io.BytesIO()
image.save(buffer, "PNG")
screenshot_id = None
terminal = False

try:
    with httpx.Client(base_url="http://127.0.0.1:8080", timeout=15) as client:
        assert client.get("/").status_code == 200
        captures = client.get("/api/screenshots")
        captures.raise_for_status()
        with sqlite3.connect(root / "backend/data/inbox.db") as database:
            saved = database.execute("SELECT id,storage_name FROM screenshots").fetchall()
        assert {item["id"] for item in captures.json()} == {row[0] for row in saved}
        for capture_id, storage_name in saved:
            response = client.get(f"/api/screenshots/{capture_id}/image")
            assert response.status_code == 200
            assert response.content == (root / "backend/data/uploads" / storage_name).read_bytes()
        print("Migrated screenshot records and image bytes verified:", len(saved))

        upload = client.post("/api/screenshots", files={
            "file": ("kubernetes-verification.png", buffer.getvalue(), "image/png")
        })
        upload.raise_for_status()
        screenshot_id = upload.json()["id"]
        print("Upload:", upload.status_code, upload.json()["status"])
        for _ in range(100):
            status = client.get(f"/api/screenshots/{screenshot_id}").json()
            if status["status"] != "pending":
                terminal = True
                break
            time.sleep(1)
        assert terminal, "Processing timed out"
        assert status["status"] == "completed", status.get("error")
        tasks = [task for task in client.get("/api/tasks").json()
                 if task["screenshot_id"] == screenshot_id]
        assert len(tasks) == 1, "Expected one task from the explicit request"
        print("Kubernetes Tesseract + Groq + SQLite: completed; one task")
        task_id = tasks[0]["id"]
        edit = client.patch(f"/api/tasks/{task_id}", json={"title": "Kubernetes verification", "completed": True})
        assert edit.status_code == 200 and edit.json()["completed"]
        source = client.get(f"/api/screenshots/{screenshot_id}/image")
        assert source.status_code == 200 and source.content == buffer.getvalue()
        assert client.delete(f"/api/tasks/{task_id}").status_code == 204
        print("Task edit/complete/delete and on-demand source retrieval: passed")
finally:
    if screenshot_id and terminal:
        # Remove only the disposable capture created by this verification run.
        cleanup = """
import sys
from sqlalchemy import select
from app.config import UPLOAD_DIR
from app.database import SessionLocal
from app.models import Screenshot, Task
with SessionLocal() as session:
    for task in session.scalars(select(Task).where(Task.screenshot_id == sys.argv[1])):
        session.delete(task)
    session.flush()
    screenshot = session.get(Screenshot, sys.argv[1])
    if screenshot:
        path = UPLOAD_DIR / screenshot.storage_name
        session.delete(screenshot)
        session.commit()
        path.unlink(missing_ok=True)
print('Disposable verification data removed')
"""
        subprocess.run([
            "kubectl", "--context", "docker-desktop", "-n", "screenshot-inbox",
            "exec", "-i", "deployment/backend", "--", "python", "-", screenshot_id,
        ], input=cleanup, text=True, check=True)
