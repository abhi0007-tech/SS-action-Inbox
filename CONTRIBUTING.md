# Contributing

Thanks for taking a look. Start with the [development guide](docs/DEVELOPMENT.md) and [architecture](docs/ARCHITECTURE.md).

## Propose a change

For a bug, include the expected behavior, actual behavior, reproduction steps, environment, and relevant sanitized logs. Use synthetic screenshots and omit passwords, API keys, session cookies, and personal data.

For a feature, explain the user problem and a concrete example. The [roadmap](docs/ROADMAP.md) lists known gaps.

## Make a focused pull request

1. Create a branch from `main`.
2. Keep the change focused and explain non-obvious decisions in comments.
3. Run the backend suite and frontend build. Add regression coverage when behavior changes.
4. Update the relevant guide if setup, API behavior, or storage changes.
5. Describe the problem, resulting behavior, validation, and known limitations in the pull request.

Do not commit `.env`, uploaded images, databases, virtual environments, or generated build output. The sample screenshot is synthetic.

## Commit messages

Use an imperative subject that explains the change:

- `docs: explain screenshot processing and storage tradeoffs`
- `fix: reject retries while a capture is already pending`
- `test: cover access to another user's source image`
- `ci: verify backend tests and frontend build`

Use the body to explain why a change is needed and what was checked. Group related changes into one commit; preserve existing history.
