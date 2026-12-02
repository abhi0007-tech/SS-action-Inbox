# Render free deployment

This deployment serves the built React interface and FastAPI API from **one Docker container and one public HTTPS URL**. Tesseract and the synthetic sample screenshot are bundled in the image. A visitor can click **Try sample screenshot** to exercise the same PNG upload, local OCR, Groq extraction, validation, and SQLite storage used for ordinary screenshots. No tasks are prefilled or mocked in that flow.

This is a cloud-hosted portfolio demo: after it is deployed on Render, the laptop and Docker Desktop can be off. The existing local Kubernetes and Cloudflare deployments remain separate alternatives; Render does not run that local cluster.

## Deploy from GitHub

Repository: <https://github.com/abhi0007-tech/SS-action-Inbox>. [Open the Render Blueprint setup](https://render.com/deploy?repo=https://github.com/abhi0007-tech/SS-action-Inbox) while signed in, then enter `GROQ_API_KEY` when prompted.

1. Put this project in its own GitHub repository. Include the root `Dockerfile`, `.dockerignore`, `render.yaml`, `backend/app`, `backend/samples/sample-tasks.png`, and frontend sources/lockfile. Do **not** upload `backend/.env`, local databases, screenshot uploads, virtual environments, or `backend/.k8s-state` backups.
2. Create or sign in to a free account at <https://dashboard.render.com/>. Connect the GitHub account and grant Render access to this project repository.
3. Choose **New → Blueprint** and select that repository. The root `render.yaml` selects **one free Docker web service** with `/api/health` as its health check; it does not create paid disks or databases.
4. When prompted for `GROQ_API_KEY`, enter the key directly in Render's environment settings. Never put it in GitHub or a frontend variable. `GROQ_MODEL` defaults to `openai/gpt-oss-120b`.
5. Deploy and wait until Render reports **Live**. Open the exact `https://...onrender.com` URL supplied by Render.
6. Create an account or sign in. Click **Try sample screenshot**, wait for the two requested actions to appear, complete or edit one task, then open **View screenshot**. Try a normal PNG/JPEG upload as well.

If using **New → Web Service** instead of a Blueprint, choose the GitHub repository, **Docker** runtime, root Dockerfile path `./Dockerfile`, root build context `.`, **Free** instance, and health check `/api/health`. Add the Groq key under Environment. The start command is already in the Dockerfile and honors Render's `PORT` environment variable.

## Free-plan behavior

- Render spins a free service down after 15 minutes without inbound traffic. The next visit starts it again, normally taking about one minute.
- Local filesystem changes are ephemeral. SQLite tasks and uploaded screenshots can disappear on spin-down, restart, or redeploy. This deployment intentionally treats them as temporary demo data.
- The bundled sample image and app code are in the image and remain available after a fresh start. Clicking the sample button creates new tasks again through the real pipeline.
- A free web service cannot attach a persistent disk. Keep the SQLite design for this portfolio demo; use paid persistent storage or a separate durable database/object store if long-term user data is needed.
- Each account has a private inbox, protected by server-side ownership checks. Accounts and sessions are also stored in temporary SQLite and disappear on filesystem resets. There is no password reset or email verification in this MVP. Groq has its own availability and rate limits.
- OCR jobs are serialized and OpenMP is limited to one thread to reduce memory pressure. Render still provides a small CPU/RAM allowance, so processing can take longer than on a laptop.

Official references: [Docker deployment](https://render.com/docs/docker), [free service limits](https://render.com/docs/free), [Blueprint environment secrets](https://render.com/docs/blueprint-spec#prompting-for-secret-values).

## Verify the combined container locally

The local `.env` can keep its Windows Tesseract path: this Compose file overrides it for the Linux container. It uses a separate temporary database, without copying personal screenshots into the image.

```powershell
Set-Location 'D:\SS Action Inbox'
docker compose -f compose.render.yaml up -d --build
```

Open <http://127.0.0.1:10000>. This local test caps the container at 512 MB RAM and 0.1 CPU, matching the currently documented free instance resources. It does not publish a public URL by itself.

```powershell
docker compose -f compose.render.yaml logs -f app
python scripts/verify_render.py
docker compose -f compose.render.yaml down
```

The bundled sample can also be fetched from `/api/sample-screenshot`. Fetching it does not create tasks; the sample button then submits it through the existing `/api/screenshots` upload endpoint. Source images are requested only when the visitor opens them.

Verified on December 1, 2026: the combined image served React and the API under a 512 MB / 0.1 CPU local limit. The actual Tesseract/Groq pipeline extracted exactly two tasks from the sample. Source-image retrieval, editing, completion, and deletion passed. The backend suite passed 17 tests, with five opt-in live extraction tests skipped. This is local verification; a Render public URL still requires deployment in the account.

## Record the application demo

Authentication verification on December 2, 2026: 22 backend tests passed (five optional live prompt tests skipped), React built successfully, and an authenticated upload through the combined local server passed using real Tesseract and Groq. The synthetic sample produced two tasks; source image access, edit, complete, delete, and logout passed. Two-user isolation, expired/revoked sessions, CSRF protection, and legacy schema migration are covered by the automated tests.

Record a real 30–60 second session after the app is serving:

1. Sign in, show the inbox, and choose **Try sample screenshot**.
2. Show the processing status changing to ready and the two extracted tasks appearing.
3. Edit a task title and mark a task complete.
4. Open **View screenshot** to show the actual input image.

Save a real recording as `docs/demo.mp4`, commit it (or upload it to GitHub and link it), and add the video link near the top of the main README. The documentation must not claim a video or live Render URL exists before the actual recording/deployment is available.
