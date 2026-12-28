# Contributing

## Set up

```bash
uv sync
uv run pre-commit install
```

## Before every commit

```bash
uv run pytest -q
uv run ruff check && uv run ruff format --check
uv run mypy
```

The pre-commit hooks run everything except the tests. GitHub Actions runs all of it.

## Rules

1. **Free only.** Model calls go through `GuardedTransport`. New models go in
   `config/models.yaml` with a daily cap below the free limit.
2. **Secrets come from environment variables.** Never put one in a file, log or error message.
   Credential files stay outside the repo.
3. **No private data in the repo:** cases, packs, source documents, reviews or run results. The
   exceptions are listed in `tools/check_private_files.py`.
4. **No behaviour change without a test.** Moves and behaviour changes go in separate commits.
5. **Don't change a golden hash by accident.** See `tests/core/test_golden_hashes.py`.
6. **Products never import each other.** Shared code goes in `trellis_core`.
7. **Security tests are defensive:** only against targets in this repo or with written permission.
8. **Ask before adding a dependency.** Heavy ones become optional extras.

Read [docs/architecture.md](docs/architecture.md) before adding a module.
