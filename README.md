# Screenshot Action Inbox

A React + FastAPI app that turns PNG/JPEG screenshots into editable tasks. SQLite stores metadata and tasks; images are saved beside the database. OCR runs through Tesseract/pytesseract. Only extracted text (up to 30,000 characters) goes to Groq, never image bytes.

## Accounts and private inboxes

Create an account with a username (3-40 letters, numbers, dots, underscores, or hyphens) and a password of at least 12 characters. Sign-in and sign-out are available in the interface. Each account sees only its own screenshots and tasks. Status, retry, image, edit, and delete endpoints enforce ownership on the server.

Passwords use Argon2id hashes. Random seven-day sessions are stored as token hashes in SQLite and sent through HttpOnly, SameSite cookies. HTTPS deployments use Secure cookies (`COOKIE_SECURE=true`; enabled automatically on Render). API writes require `X-Inbox-Request: 1` for CSRF protection; the frontend supplies it. Authentication endpoints allow 20 attempts per client IP per five minutes in this single-process MVP.

Existing SQLite databases are upgraded automatically on startup. Existing unowned screenshots/tasks are preserved but hidden from all accounts; they are never assigned to the first person who registers. There is currently no email verification or password-reset flow.

After updating an existing local checkout, install the new password-hashing dependency with `backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt`, then restart the backend. For containers, rebuild the image. On Render, deploy the latest GitHub commit.

**Render Free still uses temporary SQLite storage:** accounts, sessions, tasks, and uploaded images are lost when the filesystem is reset. Durable accounts require persistent storage. Authentication provides isolation while the data exists; it does not change storage durability.

## Render portfolio deployment

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/abhi0007-tech/SS-action-Inbox)

The root `Dockerfile` builds React and packages it with FastAPI, Tesseract, and a bundled synthetic screenshot. FastAPI serves the interface and API from one URL. **Try sample screenshot** runs the real upload → OCR → extraction → task flow without requiring a personal image.

Use [the Render deployment guide](deploy/render/README.md) and root `render.yaml` to deploy one **Free** Docker web service from GitHub. Once hosted there, the laptop can be off. Render's free service sleeps after 15 idle minutes and loses local SQLite/uploads on spin-down or restart; the bundled sample remains available. No permanent storage or always-on uptime is promised for this free demo. A live URL will be added after deployment succeeds.

Local preview of the same single-container build:

```powershell
docker compose -f compose.render.yaml up -d --build
```

Open <http://127.0.0.1:10000>. The existing two-terminal, Compose, and Kubernetes setups below remain available.

## Docker setup

For a public link that still uses this Kubernetes/Docker stack, see [the separate demo](deploy/public-demo/README.md). The temporary tunnel depends on this computer staying online; it does not expose the personal inbox.

The app is also deployed to local Kubernetes. See [the Kubernetes guide](deploy/kubernetes/README.md) for access, persistent storage, secrets, and update commands.

Install Docker Desktop with the Linux container engine running. Keep your Groq settings in `backend/.env`; the existing file is reused and never copied into either image. For a fresh checkout, copy `backend/.env.example` to `backend/.env` and set `GROQ_API_KEY`.

Stop a separately running local backend before starting Compose, because both use the same SQLite database. From PowerShell:

```powershell
Set-Location 'D:\SS Action Inbox'
docker compose up -d --build
```

Open <http://127.0.0.1:8080>. The frontend is built and served by Nginx, which proxies `/api` to FastAPI. The backend image includes Tesseract and English OCR data. Compose overrides the Windows Tesseract path with `/usr/bin/tesseract` inside the Linux container.

SQLite and uploaded images remain in `backend/data` through a bind mount and survive container replacement. Images and secrets are excluded from build contexts. Only frontend port 8080 is published, bound to this computer's loopback address. The backend runs as one process for `BackgroundTasks` and SQLite. Allow Docker Desktop outbound network access for image builds and Groq extraction.

```powershell
docker compose ps
docker compose logs -f backend
# Stop the app; files in backend/data are retained.
docker compose down
```

After changing `backend/.env`, run `docker compose up -d --force-recreate backend frontend` to reload settings. These images are built locally; no registry publication is configured.

Docker verification on November 23, 2026: both images built successfully, and a real PNG upload through Nginx completed using containerized Tesseract and Groq. Task editing/completion/deletion and source-image retrieval passed; the disposable verification capture was removed.

## Windows PowerShell setup

This checkout already has Tesseract 5.5.3 with English data installed at `backend/tools/tesseract/tesseract.exe`. Its absolute path is configured in the private `backend/.env`. The binary folder is ignored by Git. If you move the project, update `TESSERACT_CMD` to the new absolute path.

For this configured checkout, start the backend directly:

```powershell
Set-Location 'D:\SS Action Inbox\backend'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Then follow Terminal 2 below to start React. The remaining installation steps are for a fresh setup.

Prerequisites: Python 3.11+, Node.js 20.19+ (or Node 22+), and Tesseract OCR with English language data. Install a Windows Tesseract build using the options linked from [Tesseract's installation guide](https://tesseract-ocr.github.io/tessdoc/Installation.html). A typical executable path is `C:\Program Files\Tesseract-OCR\tesseract.exe`.

### Terminal 1 — backend

```powershell
Set-Location 'D:\SS Action Inbox\backend'
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Set these values in **backend/.env** (do not put the key in the frontend):

```dotenv
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
TESSERACT_CMD=C:/Program Files/Tesseract-OCR/tesseract.exe
```

`TESSERACT_CMD` is optional if Tesseract is on PATH. `GROQ_MODEL` defaults to `openai/gpt-oss-120b`. Get a key from the [Groq console](https://console.groq.com/keys). Keep `.env` private; it is ignored by Git. Restart the backend after changing settings.

```powershell
& 'C:\Program Files\Tesseract-OCR\tesseract.exe' --version
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

No virtual environment activation or PowerShell execution policy changes are required. API documentation: <http://127.0.0.1:8000/docs>.

### Terminal 2 — frontend

```powershell
Set-Location 'D:\SS Action Inbox\frontend'
npm.cmd install
npm.cmd run dev
```

Open <http://127.0.0.1:5173>. Vite proxies `/api` to FastAPI, so these two processes are all that is needed. Keep both terminals open. Press Ctrl+C to stop each process.

## Try the full flow

1. Capture a PNG or JPEG containing clear actions, for example “Email the project update to Priya” and “Book the Friday review meeting.”
2. Choose or drop the image into the inbox. A successful upload returns HTTP 202 with its screenshot ID and `pending` status.
3. FastAPI `BackgroundTasks` runs local OCR, asks Groq for task JSON, validates the complete response with Pydantic, and commits tasks and `completed` status together. Errors set `failed` and a readable error message; blank OCR completes with no tasks.
4. React polls pending screenshots, refreshes the inbox when processing finishes, and shows any processing error beside the capture. Use **Retry processing** to process a failed capture again without uploading another copy.
5. Edit a task, check it off, change filters, and delete it. Refresh the browser to verify persistence. “View screenshot” fetches the source image on demand; there are no automatic image thumbnails or image preloads.

Validation: PNG/JPEG content is decoded and verified, with a 10 MB upload limit and a 25-megapixel image limit. Stored filenames use UUIDs. SQLAlchemy handles database operations. Invalid task JSON cannot create partial tasks. The app creates its database and storage directory automatically.

Task extraction favors clear, unfinished actions. One payment request becomes one task with its amount and deadline in the details. Completed payments and receipts do not create tasks unless they contain a separate explicit request. UI buttons and generic payment steps are ignored; independent requests remain separate tasks.

## Automated verification

Live verification on November 23, 2026 passed using real Tesseract OCR and Groq (`openai/gpt-oss-120b`): PNG upload returned `202 pending`, processing reached `completed`, two tasks were stored in an isolated SQLite database, and task editing/completion/deletion plus source-image retrieval succeeded. Temporary verification data was removed.

```powershell
Set-Location 'D:\SS Action Inbox\backend'
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
Set-Location '..\frontend'
npm.cmd run build
```

The tests use isolated SQLite databases and temporary image storage. They verify upload-to-task processing, PNG/JPEG validation, failure handling, persistence, task edits/completion/deletion, source retrieval, and the text-only Groq request contract. OCR and Groq are substituted in these deterministic tests; live provider verification needs a working Tesseract installation and your Groq key.

Optional live extraction checks make five real Groq requests to verify payment grouping, completed receipts, pending transfers, and independent actions:

```powershell
# Run from backend with the virtual environment dependencies installed.
$env:RUN_LIVE_GROQ_TESTS = '1'
.\.venv\Scripts\python.exe -m pytest -q tests/test_live_extraction.py
Remove-Item Env:RUN_LIVE_GROQ_TESTS
```

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/screenshots` | Multipart `file`; returns ID, metadata, pending status |
| GET | `/api/screenshots` | Capture metadata, including processing status/errors |
| GET | `/api/screenshots/{id}` | Poll one capture |
| POST | `/api/screenshots/{id}/retry` | Retry a failed capture using its saved image |
| GET | `/api/screenshots/{id}/image` | Source image on demand |
| GET | `/api/tasks` | All tasks |
| PATCH | `/api/tasks/{id}` | Update title, description, completed |
| DELETE | `/api/tasks/{id}` | Delete a task |

## Local MVP boundaries

Run one backend process. `BackgroundTasks` is in-process work, not a durable queue: backend restarts mark leftover pending captures failed, and those captures can be retried. Authentication and ownership checks protect user data. Automated retention is not implemented; use HTTPS for public access and persistent storage for durable accounts. Deleting a task preserves its source screenshot. Groq extraction depends on OCR quality and may return zero tasks. The frontend build is available for verification; the documented two-terminal setup uses Vite's development proxy. When the backend is launched by an agent in a restricted sandbox, allow outbound network access for Groq; otherwise start the documented backend command from your own PowerShell terminal.
