# Screenshot Action Inbox

React + FastAPI application that turns PNG/JPEG screenshots into editable tasks. PostgreSQL stores accounts, sessions, screenshot metadata, and tasks through SQLAlchemy/psycopg. Uploaded images remain local files in `backend/data/uploads`. Tesseract/pytesseract performs OCR; only extracted text (up to 30,000 characters) goes to Groq.

## Accounts and private inboxes

Create an account with a username (3-40 letters, numbers, dots, underscores, or hyphens) and a password of at least 12 characters. Each account sees only its own screenshots and tasks. The backend checks ownership for lists, status, retry, images, edits, and deletion.

Passwords use Argon2id. Seven-day sessions use random HttpOnly, SameSite cookies; only token hashes are stored in the database. HTTPS hosting must use Secure cookies (`COOKIE_SECURE=true`, automatic on Render). API writes require `X-Inbox-Request: 1`; the frontend supplies it. Authentication is limited to 20 attempts per client IP per five minutes in this single-process MVP. Email verification and password reset are not implemented.

Logging out revokes the session without deleting tasks. Accounts and tasks survive application restarts when PostgreSQL storage is retained. Image durability is separate: cloud hosting still needs persistent image storage.

## Windows PowerShell: local development

Prerequisites: Python 3.11+, Node.js 20.19+ or 22+, Docker Desktop with Linux containers, and Tesseract with English language data. Docker runs only PostgreSQL in this setup; React and FastAPI run in two terminals.

One-time setup, from the project root:

```powershell
Set-Location 'D:\SS Action Inbox'
docker compose -f compose.postgres.yaml up -d --wait
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
if (-not (Test-Path backend/.env)) { Copy-Item backend/.env.example backend/.env }
notepad backend/.env
```

Set these backend-only values:

```dotenv
DATABASE_URL=postgresql+psycopg://inbox:inbox-local-dev@127.0.0.1:5433/inbox
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
TESSERACT_CMD=C:/Program Files/Tesseract-OCR/tesseract.exe
```

The bundled PostgreSQL credentials are for loopback-only local development. Use provider credentials and SSL settings for hosting. `postgres://` and `postgresql://` URLs are accepted and normalized to psycopg. Tables are created on startup; the PostgreSQL server must already exist. The application has no SQLite fallback.

This checkout's Tesseract executable may instead be `backend/tools/tesseract/tesseract.exe`; keep its existing absolute path in the private `.env`. For a new installation, follow [Tesseract's installation guide](https://tesseract-ocr.github.io/tessdoc/Installation.html). Restart the backend after changing `.env`.

Terminal 1:

```powershell
Set-Location 'D:\SS Action Inbox\backend'
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Terminal 2:

```powershell
Set-Location 'D:\SS Action Inbox\frontend'
npm ci
npm run dev
```

Open <http://localhost:5173>. Vite proxies `/api` to FastAPI. **Try sample screenshot** uses the real upload, OCR, and extraction pipeline.

The database volume survives restart and `docker compose -f compose.postgres.yaml down`. Do not use `down -v` to stop it if you want to retain data. Keep Docker running while using local PostgreSQL.

## Existing SQLite data

The original `backend/data/inbox.db` is not deleted or automatically imported. Stop the old backend, start an empty PostgreSQL database, set `DATABASE_URL`, and run before creating new accounts:

```powershell
backend/.venv/Scripts/python.exe scripts/migrate_sqlite_to_postgres.py
```

The importer copies accounts, password hashes, sessions, screenshot records, and tasks in a transaction, preserving IDs and resetting PostgreSQL sequences. SQLite is opened read-only; a destination containing app data is refused. Use `--source 'path/to/inbox.db'` for another file. Images stay in place: preserve/copy the original uploads directory when moving hosts. Old records without an owner remain hidden from all accounts.

## Docker alternatives

Separate frontend/backend containers plus PostgreSQL:

```powershell
docker compose up -d --build
```

Open <http://127.0.0.1:8080>. PostgreSQL uses a persistent named volume; screenshots use `backend/data`. The database is internal to the Compose network. Tesseract is installed in the backend image.

Combined React/FastAPI image plus a separate PostgreSQL container:

```powershell
docker compose -f compose.render.yaml up -d --build
```

Open <http://127.0.0.1:10000>. The app has temporary image storage and a 512 MB / 0.1 CPU limit; PostgreSQL has its own persistent volume. Each Compose setup has a separate database. Switching setups does not transfer data automatically.

## Render deployment

The root Dockerfile still serves React and FastAPI/Tesseract from one web-service image. PostgreSQL is separate, selected with **`DATABASE_URL`**. Set this in Render before deploying this version; the localhost URL above will not work there. No cloud database or storage provider has been provisioned by this change.

See [the Render guide](deploy/render/README.md). App restarts will not erase an external PostgreSQL database, but locally saved screenshots remain ephemeral. Cloud image storage is a later step. The existing Kubernetes guides describe older SQLite images; a new backend deployment needs a reachable PostgreSQL server and `DATABASE_URL`.

## Verification

Fast tests use isolated SQLite fixtures. Run the same API suite against real PostgreSQL with temporary schemas:

```powershell
Set-Location 'D:\SS Action Inbox\backend'
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
$env:TEST_DATABASE_URL='postgresql+psycopg://inbox:inbox-local-dev@127.0.0.1:5433/inbox'
.venv/Scripts/python.exe -m pytest -q
Remove-Item Env:TEST_DATABASE_URL
```

Tests only remove their own random `inbox_test_...` schemas. They cover authentication, ownership, task CRUD, uploads, failures/retries, session/restart persistence, provider URL normalization, and SQLite import/ID sequences. OCR/Groq are mocked in deterministic tests; the five opt-in live prompt tests are separate.

Verified December 2, 2026: 24 tests passed against PostgreSQL 17 (five optional live prompt tests skipped). A real signed-in sample upload produced two tasks through Tesseract/Groq; editing, source-image access, completion, logout/login persistence, and deletion passed. Existing local SQLite records were imported without modifying the source. Record counts were unchanged after a database container restart.

For a live combined server, run `python scripts/verify_render.py` to check a signed-in sample upload through real OCR/Groq. It creates a disposable verification account and deletes its extracted tasks. Use `--url` for another server.

## Processing behavior

Uploads accept verified PNG/JPEG files up to 10 MB and 25 megapixels. FastAPI returns `202 pending`; `BackgroundTasks` performs OCR, validates Groq JSON, and commits tasks or marks the capture failed. React polls status, refreshes tasks, and fetches images only when opened. Deleting a task preserves its source image.

Run one backend process: background work is not a durable queue. Restarting marks interrupted captures failed for retry. Extraction depends on OCR quality and may produce no tasks. API keys and database passwords belong only in backend environment variables; private `.env` files, databases, and uploads are excluded from source packages/images.
