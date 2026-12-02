"""Check the combined server using its bundled sample and real OCR/extraction."""
import argparse
import http.cookiejar
import json
import secrets
import time
import urllib.error
import urllib.request
from uuid import uuid4


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--url", default="http://localhost:10000")
args = parser.parse_args()
base = args.url.rstrip("/")
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def request(path, method="GET", data=None, content_type=None):
    headers = {"X-Inbox-Request": "1"}
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    with opener.open(req, timeout=60) as response:
        body = response.read()
        if response.headers.get_content_type() == "application/json":
            return json.loads(body)
        return body


assert b'<div id="root">' in request("/")
assert request("/api/health") == {"status": "ok"}
credentials = {
    "username": "verify-" + uuid4().hex[:16], "password": secrets.token_urlsafe(24)
}
request("/api/auth/register", "POST", json.dumps(credentials).encode(), "application/json")
try:
    request("/api/unknown")
    raise AssertionError("Unknown API route returned success")
except urllib.error.HTTPError as error:
    assert error.code == 404

sample = request("/api/sample-screenshot")
assert sample.startswith(b"\x89PNG")
boundary = "sample-" + uuid4().hex
body = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
        'filename="sample-tasks.png"\r\nContent-Type: image/png\r\n\r\n').encode()
body += sample + f"\r\n--{boundary}--\r\n".encode()
capture = request("/api/screenshots", "POST", body, f"multipart/form-data; boundary={boundary}")
capture_id = capture["id"]
print(f"Uploaded sample: {capture_id}", flush=True)
deadline = time.monotonic() + 180
while time.monotonic() < deadline:
    capture = request(f"/api/screenshots/{capture_id}")
    if capture["status"] != "pending":
        break
    time.sleep(2)
assert capture["status"] == "completed", capture
tasks = [task for task in request("/api/tasks") if task["screenshot_id"] == capture_id]
assert len(tasks) == 2, tasks
print("Extracted tasks: " + json.dumps([task["title"] for task in tasks]), flush=True)
assert request(f"/api/screenshots/{capture_id}/image") == sample
task_id = tasks[0]["id"]
updated = request(f"/api/tasks/{task_id}", "PATCH",
                  json.dumps({"title": "Verified sample task", "completed": True}).encode(),
                  "application/json")
assert updated["completed"] and updated["title"] == "Verified sample task"
request("/api/auth/logout", "POST", b"")
try:
    request("/api/tasks")
    raise AssertionError("Signed-out inbox access succeeded")
except urllib.error.HTTPError as error:
    assert error.code == 401
request("/api/auth/login", "POST", json.dumps(credentials).encode(), "application/json")
restored = [task for task in request("/api/tasks") if task["screenshot_id"] == capture_id]
assert {task["id"] for task in restored} == {task["id"] for task in tasks}
assert any(task["title"] == "Verified sample task" and task["completed"] for task in restored)
for task in tasks:
    request(f'/api/tasks/{task["id"]}', "DELETE")
assert not any(task["screenshot_id"] == capture_id for task in request("/api/tasks"))
print("PASS: React, health, sample upload, OCR, extraction, source image, edit, complete, logout/login persistence, delete.")
request("/api/auth/logout", "POST", b"")
