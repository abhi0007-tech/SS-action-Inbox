# Development guide

[Project overview](../README.md) · [Architecture](ARCHITECTURE.md)

## Docker

With Docker Desktop running its Linux container engine:

```powershell
Copy-Item backend/.env.example backend/.env
# Edit backend/.env and set GROQ_API_KEY.
docker compose up -d --build
```

Open [localhost:8080](http://127.0.0.1:8080). Tesseract and English OCR data are in the backend image. Compose overrides a Windows Tesseract path for Linux.

SQLite and uploads live in the `backend/data` bind mount. Stop any standalone backend before starting Compose, since they share that directory.

```powershell
docker compose ps
docker compose logs -f backend
docker compose down
```

Stopping containers retains the bind-mounted files. After changing backend/.env, recreate the services with `docker compose up -d --force-recreate backend frontend`.

## Python and React

Prerequisites: Python 3.11+, Node.js 20.19+ or 22+, and Tesseract OCR with English language data. Run these commands from the repository root in PowerShell:

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements-dev.txt
Copy-Item backend/.env.example backend/.env
```

Set the following in `backend/.env`. Preserve an existing private file rather than copying over it:

```dotenv
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
# Optional when Tesseract is already on PATH:
TESSERACT_CMD=C:/Program Files/Tesseract-OCR/tesseract.exe
```

For a new Windows installation, use the options in [Tesseract's installation guide](https://tesseract-ocr.github.io/tessdoc/Installation.html). The executable is not committed to this repository.

Terminal 1, from the root:

```powershell
Set-Location backend
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Terminal 2, from the root:

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open [localhost:5173](http://127.0.0.1:5173). Vite proxies `/api` to the backend. API docs are at [localhost:8000/docs](http://127.0.0.1:8000/docs). Keep both terminals open and restart the backend after environment changes.

On macOS/Linux use `backend/.venv/bin/python`, shell-native directory/copy commands, and `npm`.

## Try the workflow

1. Register a username with a password of at least 12 characters.
2. Choose **Try sample screenshot**, or upload a PNG/JPEG containing explicit unfinished actions.
3. Wait for processing to finish. Review the extracted tasks against the source image.
4. Edit a task, mark it complete, switch filters, and refresh to check persistence.
5. Sign out and back in. Existing tasks remain while storage is retained.

The sample is bundled synthetic data, but its processing uses real Tesseract and Groq. No tasks are prefilled.

## Verification

From `backend`:

```powershell
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
.venv/Scripts/python.exe -m pytest -q
```

The suite isolates SQLite and image storage in temporary directories. It covers authentication, account isolation, CSRF protection, validation, processing failures/retries, task editing/deletion, source-image access, restart behavior, and legacy ownership migration. OCR and Groq are mocked for deterministic checks.

From `frontend`:

```powershell
npm.cmd ci
npm.cmd run build
```

GitHub Actions runs the backend suite and frontend build on pushes to main and on pull requests. Check the actual workflow result before treating the badge as evidence of a passing run.

Five optional extraction checks make real Groq requests. From `backend`, with a valid key:

```powershell
$env:RUN_LIVE_GROQ_TESTS='1'
.venv/Scripts/python.exe -m pytest -q tests/test_live_extraction.py
Remove-Item Env:RUN_LIVE_GROQ_TESTS
```

For a running combined server, `python scripts/verify_render.py` exercises a signed-in sample upload through real OCR/Groq. It creates a disposable verification account and removes its extracted tasks; review the script before pointing it at a shared deployment.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Tesseract not found | Install it or set TESSERACT_CMD, then restart the backend |
| Provider access rejected | Check GROQ_API_KEY and model access in backend/.env |
| Provider timeout or rate limit | Check connectivity/quota and retry the failed capture |
| No tasks extracted | Confirm the screenshot contains clear unfinished actions and readable text |
| Tasks disappear after hosting restart | Check persistence for both SQLite and uploads |
| Missing source image | Restore its storage or upload the screenshot again |
| Pytest cannot reuse its temporary directory | Pass a new writable path with `--basetemp=../.publish/test-run-unique` |

## Deployment

[Render](../deploy/render/README.md) packages React and FastAPI into one image. [Kubernetes](../deploy/kubernetes/README.md) and the [separate public demo](../deploy/public-demo/README.md) describe additional setups. Run a single backend process and preserve database/image storage for durable data.
