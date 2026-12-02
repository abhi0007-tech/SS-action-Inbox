# Public Kubernetes demo

The current source requires a PostgreSQL server and a server-side `DATABASE_URL`. These manifests still reference the older versioned images. Configure the database secret before upgrading; the screenshot PVC alone cannot supply PostgreSQL. Images still need their own persistent storage.

This is a separate shared demo in namespace `screenshot-demo`. The personal app in `screenshot-inbox` keeps its original database and uploaded screenshots. The demo has its own PVC and starts with an empty database.

Public link verified on November 25, 2026: <https://popularity-duration-viewed-soviet.trycloudflare.com>. This address is temporary; check the current tunnel logs if it stops working. A real synthetic PNG upload through this URL completed OCR and Groq extraction and produced exactly one payment task. Completion, source retrieval, and deletion passed; the test data was removed.

Traffic follows this path:

```text
Visitor HTTPS URL
  -> Cloudflare Quick Tunnel
  -> cloudflared Pod in Kubernetes
  -> frontend Service / Nginx Docker container
  -> backend Service / FastAPI Docker container
  -> local Tesseract, Groq text extraction, SQLite on the demo PVC
```

The original versioned Kubernetes images used a shared inbox. Rebuild and deploy both frontend and backend from the current authentication-enabled source before using private accounts; old images do not gain authentication automatically. Use sample images only. The demo uses the configured Groq key; processing requests have a shared rate limit of three per minute with two burst slots. GET polling is unaffected. Infrastructure labels, provider names, and the demo banner are omitted from the interface.

To repeat the live verification from Windows (one real Groq request, with disposable sample data):

```powershell
.\backend\.venv\Scripts\python.exe deploy/public-demo/verify_live.py https://YOUR-CURRENT-LINK.trycloudflare.com
```

## Read the public link

```powershell
kubectl --context docker-desktop -n screenshot-demo logs deployment/public-tunnel --tail=50
```

Look for the generated `https://...trycloudflare.com` URL. It can be opened from other computers and phones without a hosting account.

This is a temporary demonstration link, not always-on cloud hosting. Keep this computer connected to the internet with Docker Desktop and Kubernetes running. The URL may change when the tunnel Pod restarts and has no uptime guarantee. It does not require a local `kubectl port-forward`.

## Stop public access

```powershell
kubectl --context docker-desktop -n screenshot-demo scale deployment/public-tunnel --replicas=0
```

The personal inbox remains running locally. Resume public demo access with `--replicas=1`, then read the new URL from the tunnel logs.

## Recreate on a fresh local cluster

From the repository root, with backend Python dependencies installed:

```powershell
kubectl --context docker-desktop apply -f deploy/public-demo/namespace.yaml
.\backend\.venv\Scripts\python.exe deploy/kubernetes/create_groq_secret.py --namespace screenshot-demo
kubectl kustomize deploy/public-demo --load-restrictor LoadRestrictionsNone | kubectl --context docker-desktop apply -f -
kubectl --context docker-desktop -n screenshot-demo rollout status deployment/backend
kubectl --context docker-desktop -n screenshot-demo rollout status deployment/frontend
kubectl --context docker-desktop apply -f deploy/public-demo/tunnel.yaml
```

The shared base app manifests are reused through Kustomize. Only the demo frontend receives the rate-limit configuration. Personal data is never copied into the demo by these commands.

For a stable link that remains online when this computer is off, move this Kubernetes workload to an always-on server or managed cluster and configure a permanent hostname and HTTPS. The current source includes authentication and data isolation; deployments must use rebuilt images to enable them.
