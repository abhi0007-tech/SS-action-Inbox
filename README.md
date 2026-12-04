# Screenshot Action Inbox

Turn screenshots into an inbox of tasks you can review, edit, and complete.

Built with **React, FastAPI, SQLAlchemy, SQLite, Tesseract OCR, and Groq**.

[![Checks](https://github.com/abhi0007-tech/SS-action-Inbox/actions/workflows/ci.yml/badge.svg)](https://github.com/abhi0007-tech/SS-action-Inbox/actions/workflows/ci.yml)

[Get started](docs/DEVELOPMENT.md) · [Architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Deployment](deploy/render/README.md) · [Contributing](CONTRIBUTING.md)

## Why this project

Screenshots often hold things to do: a request in a chat, a bill to pay, or meeting follow-ups. This app extracts clear unfinished actions and keeps each task linked to its source screenshot so you can check the context.

For example, **“Please pay the INR 850 electricity bill by Friday”** becomes one editable payment task with the amount and deadline. A completed payment receipt produces no task unless it includes a separate request.

## What you can do

- Register and sign in to a private inbox.
- Drop a PNG or JPEG into the app, or use the bundled synthetic sample.
- Follow processing status and retry a failed capture.
- Edit task titles and details, mark tasks complete, and filter the inbox.
- Open the source screenshot on demand.

## Run with Docker

Install Docker Desktop and start its Linux container engine. From a clone of this repository:

```powershell
Copy-Item backend/.env.example backend/.env
# Set GROQ_API_KEY in backend/.env before starting.
docker compose up -d --build
```

Open [localhost:8080](http://127.0.0.1:8080), create an account, and choose **Try sample screenshot**. Docker includes Tesseract and its English language data. Stop a separately running local backend first: this setup shares the SQLite files in `backend/data`.

The sample runs the real OCR and Groq pipeline and needs a valid Groq key. See [development setup](docs/DEVELOPMENT.md) for the two-terminal Python/React workflow and troubleshooting.

## How it works

```mermaid
flowchart LR
    A[PNG or JPEG] --> B[FastAPI upload validation]
    B --> C[Local Tesseract OCR]
    C -->|Extracted text only| D[Groq task extraction]
    D --> E[Pydantic validation]
    E --> F[SQLite tasks and status]
    F --> G[React task inbox]
```

Image bytes stay on the app server; up to 30,000 characters of OCR text are sent to Groq. Uploads are limited to 10 MB and 25 megapixels. A response is validated before tasks and the completed status are committed together.

[Architecture and tradeoffs](docs/ARCHITECTURE.md) explains ownership checks, processing states, sessions, and failure recovery.

## Explore the code

| Location | Responsibility |
| --- | --- |
| `frontend/src/main.jsx` | Sign-in, uploads, polling, and task editing |
| `backend/app/main.py` | Upload validation, screenshot and task API |
| `backend/app/auth.py` | Password hashing, sessions, request protection |
| `backend/app/processing.py` | OCR, extraction prompt, JSON validation, errors |
| `backend/app/models.py` | Accounts, sessions, screenshots, and tasks |
| `backend/tests/` | API, ownership, persistence, and extraction checks |
| `deploy/` | Container and hosting guides |

## Checks

```powershell
# From backend, after installing requirements-dev.txt:
.venv/Scripts/python.exe -m pytest -q

# From frontend, after npm ci:
npm.cmd run build
```

The automated API suite uses temporary SQLite databases and mocked OCR/Groq responses. Five optional prompt checks call Groq only when explicitly enabled. [Testing details](docs/DEVELOPMENT.md#verification) explain both paths.

## Current boundaries

This is a single-process MVP. Background jobs run inside the API process; interrupted captures are marked failed after restart and can be retried. Extraction quality depends on the screenshot and OCR, and a capture can correctly produce zero tasks.

SQLite and uploads need persistent storage for durable accounts and tasks. Temporary hosting storage can lose both. Deleting a task keeps its source image. Password reset, email verification, automatic image retention, a durable worker queue, and managed database/object storage are future work.

See the [roadmap](docs/ROADMAP.md) for the next engineering steps. Hosting instructions describe deployment options; this repository does not currently advertise a verified public demo URL.
