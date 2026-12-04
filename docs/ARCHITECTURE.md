# Architecture

[Project overview](../README.md) · [API reference](API.md)

## Request and processing flow

1. The browser sends a signed-in multipart upload with `X-Inbox-Request: 1`.
2. FastAPI checks the declared media type, byte limit, decoded format, dimensions, and image integrity. It saves the image under a UUID filename and commits a pending screenshot record.
3. A FastAPI background task opens its own database session. A semaphore permits one OCR/extraction pipeline at a time to bound memory usage.
4. Tesseract reads the image locally. Groq receives the extraction rules and at most 30,000 characters of OCR text.
5. Pydantic validates the whole extraction response. Tasks and the screenshot's completed status commit together. On failure, the transaction rolls back before a failed status and readable error are saved.
6. React polls pending captures. It refreshes tasks before removing finished capture IDs from the polling effect, avoiding a lost update during effect cleanup.

```mermaid
stateDiagram-v2
    [*] --> pending: Valid upload
    pending --> completed: Valid extraction, including zero tasks
    pending --> failed: OCR, provider, or validation error
    pending --> failed: Backend restarted
    failed --> pending: Explicit retry with source image
```

The retry endpoint conditionally updates only a failed capture. Concurrent retry requests cannot both schedule a new job for the same failed record.

## Data model

| Entity | Main data | Relationship |
| --- | --- | --- |
| User | Normalized username, Argon2id password hash | Owns screenshots and sessions |
| LoginSession | SHA-256 digest of random token, expiry | Belongs to a user |
| Screenshot | UUID, owner, original/stored names, media type, status/error | Has tasks; image lives on disk |
| Task | Title, description, completion, timestamp | References its source screenshot |

Ownership follows `Task → Screenshot → User`. Lists, reads, retries, image access, edits, and deletes check the authenticated owner on the server. Unauthorized object access returns 404. Legacy captures without an owner remain hidden.

SQLite stores metadata in `backend/data/inbox.db`; image files live in `backend/data/uploads`, unless `APP_DATA_DIR` overrides the data directory. WAL mode improves overlap between reads and writes, but does not turn SQLite or the background task runner into a distributed system.

## Authentication and privacy

Passwords use Argon2id. Random session tokens are delivered in HttpOnly, SameSite cookies with a seven-day lifetime; only token digests are stored. Logout revokes the session. HTTPS deployments must use Secure cookies.

Write requests require a custom header, including login and multipart uploads. Browser requests from disallowed origins cannot pass the required CORS preflight. The frontend sends the header centrally.

Authentication is limited to 20 attempts per client IP per five minutes using process-local state. Password hashing is serialized to bound memory use. Missing usernames are checked against a dummy password hash to reduce account-existence timing differences.

Screenshots may contain sensitive information. Images stay on the server, while extracted text is sent to Groq. The extraction prompt treats screenshot content as untrusted input; model output still needs user review.

## Deliberate MVP tradeoffs

- One backend process keeps startup recovery and process-local throttling/processing consistent.
- Polling is sufficient for the current workflow and avoids a separate event delivery service.
- Images load on demand rather than as automatic thumbnails.
- Durable hosting must preserve both SQLite files and uploads.
- Deleting a task leaves its capture and image available; automated retention is not implemented.

A multi-worker deployment needs a durable job queue, shared rate limiting, and a database/storage design that supports multiple processes. See the [roadmap](ROADMAP.md).
