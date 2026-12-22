# Contributing to MaziwaLog

Thanks for helping. This document covers what you need installed, how to run
the thing locally, the commands that matter, and what a pull request should
look like.

## Prerequisites

| Tool | Version | Why |
|------|---------|-----|
| Python | **3.13** (Render pins `PYTHON_VERSION=3.13.4`) | Matches production; CI runs `3.13`. |
| Node | **22** | Matches the CI frontend job. |
| A MySQL-compatible database | MySQL 8.4 (as in CI) or TiDB Cloud | **There is no SQLite fallback.** |

The database point is worth repeating: `settings.py` refuses to boot when
`TIDB_HOST` is missing, precisely so nothing ever quietly writes to a
throwaway local file. `manage.py test` needs a real MySQL reachable with the
connection details from `backend/.env`, and tests must be run with
`--settings=maziwalog.settings_test` (it keeps `DEBUG=false` - so the real
security settings stay in force - while relaxing SSL redirect and switching to
the fast password hasher).

For a plain local MySQL, also export `DB_SSL=false`; production TiDB always
connects over TLS, but a local server has no certificate to present.

Optional, if you want a copy of production data or a shared cache table: a
TiDB Cloud account. Nothing else is required.

## Setup

### Backend

```bash
make install    # creates backend/venv, installs Python deps, runs `npm ci`
```

Or by hand:

```bash
cd backend
cp .env.example .env          # then fill in TIDB_* and a real SECRET_KEY
python -m venv venv && source venv/bin/activate
pip install -r requirements-dev.txt   # requirements.txt + ruff + coverage
python manage.py migrate
python manage.py runserver    # http://127.0.0.1:8000
```

`requirements-dev.txt` pulls in `requirements.txt`, so production installs
(`render.yaml` uses `requirements.txt` alone) and dev installs stay one set of
pinned versions. Lint and coverage config live in `backend/pyproject.toml`.

`.env` is git-ignored and never read in production - Render supplies those
values as environment variables. `load_dotenv` does not overwrite exported
variables, so anything you export in your shell still wins.

Leave `EMAIL_HOST` empty in `.env` and password-reset mail prints to the
console instead of being lost to a broken SMTP handshake.

### Frontend

```bash
cd frontend
cp .env.example .env          # points at http://127.0.0.1:8000
npm ci
npm run dev                   # http://localhost:5173
```

With `FRONTEND_ORIGIN=http://localhost:5173`, the Django root redirects to the
Vite dev server, so you get hot reload while the API stays on Django.

## The commands that matter

The repository root has a `Makefile`; these are the targets to reach for:

| Command | What it does |
|---------|--------------|
| `make install` | Install backend and frontend dependencies. |
| `make test` | Full suite: backend and frontend. |
| `make test-backend` | Django tests against MySQL with `--settings=maziwalog.settings_test`. |
| `make test-frontend` | Frontend unit tests. |
| `make lint` | `ruff check backend` plus `npm run lint` (oxlint) on the frontend. |
| `make build` | Production Vite build into `backend/spa/` - the artifact Render's `test -f spa/index.html` guard checks. |
| `make run-backend` | Django dev server. |
| `make run-frontend` | Vite dev server. |
| `make migrate` | Apply migrations. |
| `make check` | Django system checks, the same ones CI and the Render build run. |

If you prefer the raw commands, CI is the source of truth:

```bash
# backend
cd backend && python manage.py test myapp --settings=maziwalog.settings_test --verbosity=2
cd backend && python manage.py check --deploy

# frontend
cd frontend && npm run lint && npm run test:ci && npm run build
```

Coverage for the backend suite: `coverage run manage.py test myapp
--settings=maziwalog.settings_test && coverage report` (config in
`backend/pyproject.toml`).

The frontend build must land at `backend/spa/index.html` - Render's build
guards on exactly that file, and CI verifies it after `npm run build`.

## Code style

- **`.editorconfig`** is the baseline: UTF-8, LF, final newline, no trailing
  whitespace, 4-space indent (2 for JS/JSON/YAML), 88 columns for Python, 100
  for JS/JSX. Markdown keeps trailing whitespace (two spaces = hard break).
- **Backend** lints with Ruff - `make lint-backend` runs `ruff check backend`,
  configured in `backend/pyproject.toml`: `line-length = 88`, target `py313`,
  `E501` ignored (long strings, SQL fragments and `##` comments stay intact
  rather than being wrapped), plus isort with `myapp`/`maziwalog` as
  first-party. Format to 88 columns yourself; the linter will not fight you
  over it.
- **Frontend** uses oxlint: `npm run lint` (or `make lint`). No ESLint config
  is in play.
- **`##` block comments explaining *why*** are the house style in backend
  Python. A comment that restates the code is noise; a comment that records
  the bug or constraint the code is dodging (why a query uses `month_bounds`
  instead of `__year`, why a push is never retried) earns its place. Frontend
  code uses the same `##` marker inside `//` comments where the reasoning is
  non-obvious.
- Decimal for every money amount and litre volume. Never float.

## Pull requests

- **Tests for behaviour changes.** A fix that reproduces without one belongs
  with a regression test in `backend/myapp/tests/`. Pure refactors should leave
  the suite green untouched.
- **No secrets, ever.** Not in code, not in `.env`, not in a test fixture, not
  in a screenshot. If you add an environment variable, add it to
  `backend/.env.example` with a placeholder and, when production needs it, to
  `render.yaml` `envVars`.
- **Keep `render.yaml` and `settings.py` in sync.** Renaming or adding a
  setting that reads an env var means updating the blueprint in the same PR:
  the deploy bakes those values into the build and the runtime.
- **Domain changes come with their model/migration.** `makemigrations --check
  --dry-run` runs in CI; a missing migration fails the build.
- **Update the docs when behaviour changes**: `docs/runbook.md` for ops-facing
  changes (env vars, deploy, payment flow), `docs/architecture.md` for
  request-flow or data-model changes.
- Keep PRs focused. One concern per PR is far easier to review and to revert.

## Commit messages

Imperative mood, sentence case, concise - a short summary line, no
conventional-commit prefixes. The existing history sets the pattern:

```
Redirect /admin to Django admin
Email user after password reset
Build SPA into backend so deploys include it
Use Daraja sandbox until go-live credentials
```

Add a body when the *why* is not obvious from the diff; that is what the
`##` comment style in the code is for, and commits deserve the same.
