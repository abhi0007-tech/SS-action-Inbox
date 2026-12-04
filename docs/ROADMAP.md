# Roadmap

These are planned improvements, not shipped features.

| Priority | Improvement | Reason |
| --- | --- | --- |
| Next | Durable database and a documented migration path | Preserve accounts and tasks independently of ephemeral app storage |
| Next | Persistent or object storage for images | Keep source screenshots available after restarts and redeploys |
| Next | Retention and capture deletion controls | Give users control over stored images and metadata |
| Later | Durable worker queue and recovery | Support reliable processing beyond one API process |
| Later | Shared rate limiting | Support multiple workers consistently |
| Later | Password reset and email verification | Improve account recovery and lifecycle |
| Later | OCR/extraction evaluation on synthetic examples | Measure false tasks, missed actions, and grouping quality |
| Later | Frontend interaction tests | Cover polling, session expiry, retry, and editing in the browser |

The active GitHub release uses SQLite. Database upgrades in a development workspace should ship with their matching code, tests, deployment configuration, and migration documentation.

[Back to project](../README.md)
