# Contributing

Thanks for taking a look. HYDRA is a small project with a strong constraint:
the runtime inference budget must stay at zero and the code must stay readable.

## Before you start

- Open an issue for anything larger than a bug fix, so the approach is agreed.
- Keep changes focused. One concern per pull request.
- Never commit `.env`, `secrets/`, dumps, backups, certificates or API keys.
- Do not add a dependency that can route to a paid model.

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

A change that touches routing or the zero-cost policy needs a test that proves
a paid or unknown provider is rejected.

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
- [ ] The change does not introduce a paid or unknown-price path.
- [ ] Screenshots attached for user-interface changes.

## License

By contributing, you agree that your contribution is licensed under the MIT
license used by this project.
