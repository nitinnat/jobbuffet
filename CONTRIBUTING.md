# Contributing

Thanks for helping. Bug reports, fixes and features are welcome; for anything large, open an issue first so we can agree on the shape.

## Development setup

Everything runs in Docker; nothing needs installing on the host.

```sh
git clone https://github.com/nitinnat/jobbuffet.git
cd jobbuffet
cp .env.example .env
scripts/init-data.sh          # a data folder outside the checkout, default ../job-hunt-data
scripts/install-hooks.sh      # pre-commit and pre-push checks, see below
docker compose up -d --build
```

The server is Python standard library (`backend/server.py` and one module per feature) and the UI is React with Tailwind, built by Vite (`web/`). The code is mounted read-only into the container and the server restarts itself when a Python file changes; rebuild the image after changing `web/` or dependencies. Use `DEMO=1 docker compose up -d` to work against the fictional demo data.

- `backend/` contains the HTTP server, feature modules, and the fictional demo persona.
- `web/` contains the React frontend.
- `docs/data.md` describes the database and how a module moves onto it.
- `tests/` contains the Python suite and its fakes.
- `defaults/` and `examples/` contain shipped configuration and examples.
- `scripts/` contains development and release utilities.

## Tests

`scripts/check.sh` runs everything CI runs, on your own computer. Run it before you open a pull request.

Unit tests run in the image with the network off; LLM and Jev providers are faked, and fixtures use the fictional persona in `backend/fixtures/persona/`.

```sh
docker build -t jh --build-arg CODEX=0 .
docker run --rm --network none -v "$PWD":/app -w /app -e PYTHONPATH=/app/backend jh python -m unittest discover -s tests
docker build --target web -t jh-web .      # the web build on its own
docker run --rm --network none -v "$PWD":/app:ro -e PYTHONPATH=/app/backend jh python /app/tests/feeds.py > /tmp/feeds.json
docker run --rm --network none -v "$PWD":/app:ro -v /tmp/feeds.json:/feeds.json:ro -e FEEDS=/feeds.json jh-web node --test /app/web/src/search.test.js /app/web/src/editor/changes.test.js
```

If you change `judge.py`, `llm.py`, `discover.first_scan`, `scored.py`, `store.py`, `db.py`, `pipeline.py` or a writer that holds `store.lock`, update its TLA+ spec in `specs/` and run `scripts/tla.sh`.

New tests use synthetic data only.

## Keeping personal data out

This app handles résumés, contacts and immigration details, so the repository has guardrails:

- **Hooks:** `scripts/install-hooks.sh` installs pre-commit and pre-push hooks that run gitleaks and an identifier denylist (both in Docker) over what you commit or push and print only `path:line`. Build your own denylist from your data folder with `scripts/pii.sh denylist`; it stays in `DATA_DIR` and never enters git.
- **Data stays in `DATA_DIR`.** The root `.gitignore` is an allowlist, so a new data file in the checkout is ignored rather than tracked.
- **Screenshots, issues and PR text use the demo data only** (`DEMO=1`). Never post a screenshot, log or description built from your own résumé, leads, contacts or settings.

## Pull requests

- Branch from `main` (`feature/...` or `fix/...`) and keep each PR to one change.
- Describe it in a short paragraph plus concise bullets, and list the tests you ran.
- A visible change includes before and after screenshots from the demo at 1440 px wide (and 375 px when layout changes).
- Match the surrounding code: concise, no comments that restate the code, no defensive clutter.

## License

By contributing you agree that your contributions are licensed under the Apache License 2.0 (see [LICENSE](LICENSE)). The [NOTICE](NOTICE) file credits the project's authors; keep it intact in redistributions as the license requires.
