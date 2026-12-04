"""Verify a public demo URL with one synthetic payment request."""
import argparse
import io
import subprocess
import time

import httpx
from PIL import Image, ImageDraw, ImageFont

parser = argparse.ArgumentParser()
parser.add_argument("url", help="Current public trycloudflare HTTPS URL")
args = parser.parse_args()
image = Image.new("RGB", (1350, 180), "white")
font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 36)
ImageDraw.Draw(image).text((30, 50), "Please pay the INR 850 electricity bill by Friday.", fill="black", font=font)
buffer = io.BytesIO()
image.save(buffer, "PNG")
capture_id = None
finished = False
try:
    with httpx.Client(base_url=args.url.rstrip("/"), timeout=25) as client:
        page = client.get("/")
        assert page.status_code == 200 and '<div id="root"></div>' in page.text
        response = client.post("/api/screenshots", files={
            "file": ("public-demo-verification.png", buffer.getvalue(), "image/png")
        })
        response.raise_for_status()
        capture_id = response.json()["id"]
        print("Public upload:", response.status_code, response.json()["status"], flush=True)
        for _ in range(90):
            status = client.get(f"/api/screenshots/{capture_id}").json()
            if status["status"] != "pending":
                finished = True
                break
            time.sleep(1)
        assert finished and status["status"] == "completed", status.get("error")
        tasks = [task for task in client.get("/api/tasks").json() if task["screenshot_id"] == capture_id]
        assert len(tasks) == 1, tasks
        task_id = tasks[0]["id"]
        edit = client.patch(f"/api/tasks/{task_id}", json={"completed": True})
        assert edit.status_code == 200 and edit.json()["completed"]
        original = client.get(f"/api/screenshots/{capture_id}/image")
        assert original.status_code == 200 and original.content == buffer.getvalue()
        assert client.delete(f"/api/tasks/{task_id}").status_code == 204
        print("Public HTTPS -> Kubernetes -> OCR -> Groq -> SQLite: passed; one payment task", flush=True)
finally:
    if capture_id and finished:
        cleanup = """
import sys
from sqlalchemy import select
from app.config import UPLOAD_DIR
from app.database import SessionLocal
from app.models import Screenshot,Task
with SessionLocal() as session:
    for task in session.scalars(select(Task).where(Task.screenshot_id == sys.argv[1])):
        session.delete(task)
    session.flush()
    capture = session.get(Screenshot, sys.argv[1])
    if capture:
        path = UPLOAD_DIR / capture.storage_name
        session.delete(capture)
        session.commit()
        path.unlink(missing_ok=True)
print('Disposable public verification data removed')
"""
        subprocess.run([
            "kubectl", "--context", "docker-desktop", "-n", "screenshot-demo",
            "exec", "-i", "deployment/backend", "--", "python", "-", capture_id,
        ], input=cleanup, text=True, check=True)
