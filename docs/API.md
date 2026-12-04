# API reference

[Project overview](../README.md) · [Architecture](ARCHITECTURE.md)

Interactive OpenAPI documentation is available at `/docs` on a running backend.

All write requests require `X-Inbox-Request: 1`. Register/login establish an `inbox_session` cookie; protected endpoints require it. Browser clients should use the same origin as the API or the documented Vite proxy.

| Method | Endpoint | Authentication | Purpose |
| --- | --- | --- | --- |
| GET | `/api/health` | Public | Service health |
| GET | `/api/sample-screenshot` | Public | Download the bundled synthetic image |
| POST | `/api/auth/register` | Public | Create an account and session; 201 |
| POST | `/api/auth/login` | Public | Start a session |
| GET | `/api/auth/me` | Required | Current user ID and username |
| POST | `/api/auth/logout` | Cookie if present | Revoke current session; 204 |
| POST | `/api/screenshots` | Required | Multipart `file`; returns pending capture; 202 |
| GET | `/api/screenshots` | Required | Current user's captures and status/errors |
| GET | `/api/screenshots/{id}` | Required | Poll one owned capture |
| POST | `/api/screenshots/{id}/retry` | Required | Retry a failed capture; 202 |
| GET | `/api/screenshots/{id}/image` | Required | Read an owned source image |
| GET | `/api/tasks` | Required | Current user's tasks |
| PATCH | `/api/tasks/{id}` | Required | Edit title, description, or completion |
| DELETE | `/api/tasks/{id}` | Required | Delete one task; 204 |

## Payloads

Register and login accept:

```json
{"username": "example-user", "password": "a-long-example-password"}
```

Usernames allow 3–40 letters, numbers, dots, underscores, and hyphens and are normalized to lowercase. Passwords must be 12–128 characters.

A task update accepts any subset of these fields:

```json
{"title": "Email project update", "description": "Send before Friday", "completed": true}
```

Titles must be nonempty and at most 300 characters; descriptions allow up to 5,000. Null values and unknown fields are rejected.

## Processing and errors

A 202 response means the capture was accepted; poll until `status` is `completed` or `failed`. Completion may produce zero tasks. Failed captures include a readable `error`.

| Status | Typical cause |
| --- | --- |
| 400 | Invalid image contents |
| 401 | Missing, expired, or revoked session; invalid login |
| 403 | Missing request protection header |
| 404 | Resource unavailable or owned by another account |
| 409 | Duplicate username or capture not eligible for retry |
| 413 | Image exceeds the byte or pixel limit |
| 415 | Unsupported declared or decoded image format |
| 422 | Invalid request fields |
| 429 | Authentication attempt limit reached |

Errors use FastAPI's `detail` field. API responses disable caching. Source-image requests return image bytes rather than JSON.
