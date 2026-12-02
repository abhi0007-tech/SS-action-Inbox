# Local Kubernetes deployment

These manifests describe the older versioned SQLite images. Before deploying the current PostgreSQL backend, configure a reachable PostgreSQL server and inject its `DATABASE_URL` through a Kubernetes Secret; `/app/data` now holds images only. The local-development localhost database URL is not reachable from a Pod. Existing SQLite backup/restore steps below apply only to the older images.

The app uses the `docker-desktop` context and `screenshot-inbox` namespace. Both images are pulled from Docker Hub:

- `abhiizuku/screenshot-action-inbox-backend:backend-v0.1.0`
- `abhiizuku/screenshot-action-inbox-backend:frontend-v0.1.1`

## Open the deployed app

Make sure Docker Desktop and its Kubernetes cluster are running. From PowerShell:

```powershell
Set-Location 'D:\SS Action Inbox'
kubectl --context docker-desktop -n screenshot-inbox get pods
kubectl --context docker-desktop -n screenshot-inbox port-forward service/frontend 8080:80 --address 127.0.0.1
```

Keep the forwarding terminal open, then visit <http://127.0.0.1:8080>. If an agent already started the port-forward, use that URL directly. Ctrl+C stops forwarding without stopping the app in the cluster. Run the forwarding command again after Docker Desktop or the frontend Pod restarts.

## What is deployed

- One backend Deployment with `Recreate` updates, preserving the app's single-process SQLite/BackgroundTasks model.
- One frontend Deployment serving the built React app with Nginx.
- Internal `backend` and `frontend` Services. Nginx routes `/api` to `backend:8000`.
- The `inbox-data` PVC mounted at `/app/data`, holding SQLite and screenshots.
- The `groq-config` Secret containing the key read from `backend/.env`. No key is committed in the YAML files.
- Startup, readiness, and liveness probes, plus CPU and memory requests/limits.

Docker Desktop's default local storage provisioner places this volume on one cluster node. It survives Pod replacement on that node; it is not cloud storage or a backup. Deleting the PVC, namespace, or resetting the cluster can remove this data.

## Initial deployment to a fresh local cluster

From the project root, with backend Python dependencies already installed:

```powershell
kubectl --context docker-desktop apply -f deploy/kubernetes/namespace.yaml
kubectl --context docker-desktop apply -f deploy/kubernetes/storage.yaml
.\backend\.venv\Scripts\python.exe deploy/kubernetes/create_groq_secret.py
kubectl --context docker-desktop apply -f deploy/kubernetes/app.yaml
kubectl --context docker-desktop -n screenshot-inbox rollout status deployment/backend
kubectl --context docker-desktop -n screenshot-inbox rollout status deployment/frontend
```

This creates a fresh database if the volume is empty. The source Docker Hub repository was successfully pulled without a registry Secret on this local cluster. If its visibility changes to private, configure an `imagePullSecret` in this namespace and reference it in both Pod templates and the data-loader Pod.

The namespace, storage, and app manifests are applied separately on purpose. `data-loader.yaml` is a temporary migration tool; it is not a regular application workload. Do not apply the entire directory to perform an ordinary deployment.

## Existing data migration performed on November 24, 2026

The Compose containers were stopped after processing finished. `snapshot_data.py` made a consistent SQLite backup and archived the uploaded images in the ignored `backend/.k8s-state/` directory. A temporary data-loader Pod restored the archive into the empty PVC, and that Pod was then removed before the backend started. The original `backend/data` remains intact as a pre-migration copy; new Kubernetes changes are stored in the PVC, not back in that local folder.

Both existing screenshot records and their exact source-image bytes were verified after migration. A disposable PNG completed the full Nginx → upload → Tesseract → Groq → SQLite flow. Task editing, completion, deletion, and source-image retrieval passed. Temporary test data was removed.

For another migration, stop all source writers, use `snapshot_data.py`, mount the target PVC with `data-loader.yaml`, and restore only into an empty volume. Do not overwrite a populated target. On Windows, `kubectl cp` needs a relative source path to avoid interpreting the drive letter as a Pod separator.

## Inspect and update

```powershell
kubectl --context docker-desktop -n screenshot-inbox get pods,pvc,services
kubectl --context docker-desktop -n screenshot-inbox logs deployment/backend --tail=50

# After changing the Groq key in backend/.env:
.\backend\.venv\Scripts\python.exe deploy/kubernetes/create_groq_secret.py
kubectl --context docker-desktop -n screenshot-inbox rollout restart deployment/backend
```

To update application code, build and push new version tags, update `app.yaml`, then apply that file again. Do not scale the backend beyond one replica with the current SQLite/in-process job design.

The Windows live verifier can be run with forwarding active; it uses real Groq requests and removes its disposable capture:

```powershell
.\backend\.venv\Scripts\python.exe deploy/kubernetes/verify_live.py
```

Its migration check compares Kubernetes screenshots to the pre-migration local database, so run it before adding further real captures to Kubernetes.

## Stop or return to Compose

```powershell
# Stop application Pods while retaining the PVC and Secret.
kubectl --context docker-desktop -n screenshot-inbox scale deployment/backend deployment/frontend --replicas=0

# Resume them later.
kubectl --context docker-desktop -n screenshot-inbox scale deployment/backend deployment/frontend --replicas=1
```

The Compose app uses the separate pre-migration `backend/data` copy. It remains stopped to keep one active app. Returning to it without migrating newer Kubernetes data back would show the older data.
