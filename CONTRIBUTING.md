# Contributing

Thanks for taking a look. HYDRA is a small project with two strong constraints:
free tiers come first, and the code must stay readable.

## Before you start

- Open an issue for anything larger than a bug fix, so the approach is agreed.
- Keep changes focused. One concern per pull request.
- Never commit `.env`, `secrets/`, dumps, backups, certificates or API keys.
- Paid cloud models are allowed only as an explicit opt-in: never in the default
  route, never in `hydra-auto`, never as a fallback.

## Development setup

### Backend

```bash
cd api
python3.12 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest
```

For a full local stack:

```bash
cp .env.example .env
# fill the generated values, or run scripts/deploy.sh on Linux
docker compose up -d --build
```

### Android

```bash
cd android
./gradlew test
./gradlew assembleDebug
```

### Web

The PWA and dashboard are plain HTML, CSS and JavaScript. No build step. Serve
them through nginx or any static server and reload the browser.

## Tests

- `api/tests/` holds unit and API tests. Run `pytest` from `api/`.
- Android unit tests run with `./gradlew test`.
- Live end-to-end checks are manual: pair a client, send a prompt, confirm the
  reply, check `/health` on the host.

A change that touches routing or the pricing policy needs a test that proves a
paid or unknown provider cannot be reached by the default route.

## Commit style

Use a short imperative subject, optionally with a scope:

```text
fix(hub): keep the last host snapshot on failure
feat(api): add device revocation
docs: clarify TLS pinning
```

## Pull request checklist

- [ ] Tests pass.
- [ ] No secrets or personal data in the diff.
- [ ] Documentation updated when behaviour changes.
- [ ] The change does not put a paid or unknown-price path into the default route.
- [ ] Screenshots attached for user-interface changes.

## License

By contributing, you agree that your contribution is licensed under the MIT
license used by this project.
