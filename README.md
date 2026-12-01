# wms-api — Warehouse Management System API

Django + Django REST Framework API for a 5×5 warehouse (A1 = transfer point, 24 storage locations). The UI lives in the [wms-ui repository](https://github.com/Aarondev-08/-wms-ui). The project overview, design and security docs are kept there: `README.md`, `DESIGN.md`, `ARCHITECTURE.md`, `SECURITY.md`.

- **Supported Python: 3.12** (Django 5.2 LTS, DRF 3.18)
- **Database:** SQLite locally (path from `SQLITE_PATH`), PostgreSQL when `DATABASE_URL` is set (hosted on Neon)

## Setup

### Windows (Command Prompt)
```cmd
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env          REM then put your own disposable passwords in .env
python manage.py migrate --noinput
python manage.py seed_demo
python manage.py runserver 127.0.0.1:8000 --noreload
```

### macOS / Linux
```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then put your own disposable passwords in .env
python manage.py migrate --noinput
python manage.py seed_demo
python manage.py runserver 127.0.0.1:8000 --noreload
```

Check it: `GET http://127.0.0.1:8000/health/` returns `{"status": "ok"}` without logging in.

`.env` is optional and git-ignored. Real environment variables always override it, so the evaluator's values win.

## `seed_demo`

```bash
python manage.py seed_demo
```

- Reads `EVAL_ADMIN_USERNAME/PASSWORD`, `EVAL_AUDITOR_USERNAME/PASSWORD` and `EVAL_TECHNICIAN_USERNAME/PASSWORD`. If any is missing it exits non-zero and lists the missing **names** (never values).
- Creates or updates the three demo users (`update_or_create` by username): sets the role, sets the password from env, and re-activates them.
- Creates shuttle `SH-01` if it doesn't exist.
- **Only when the pallet table is empty**, creates reproducible sample history (`random.Random(2026)`): 22 pallet records over the past 7 days, 10 of them still in stock.
- Safe to run repeatedly: no duplicate users, and existing pallets are never touched. There's no destructive reset command.

## `evaluation.json`

```json
{
  "env": {
    "DJANGO_ALLOWED_HOSTS": "127.0.0.1,localhost",
    "CORS_ALLOWED_ORIGINS": "{ui_url}",
    "LOGIN_THROTTLE_RATE": "200/min"
  },
  "setup_commands": ["python manage.py seed_demo"],
  "ready_path": "/health/"
}
```

`LOGIN_THROTTLE_RATE` is raised for the local evaluation server only, because the Playwright suite logs in about 30 times in under a minute. The default (and hosted) limit is 10/min per IP. The file contains no secrets.

## Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `SQLITE_PATH` | `./db.sqlite3` | SQLite file, used when `DATABASE_URL` is unset |
| `DATABASE_URL` | unset | PostgreSQL URL (hosted). Takes priority over SQLite. |
| `DJANGO_ENV` | `development` | `production` turns on HTTPS redirect, HSTS and the secure proxy header, and makes `DJANGO_SECRET_KEY` mandatory |
| `DJANGO_SECRET_KEY` | dev-only key | **Required** in production |
| `DJANGO_DEBUG` | `0` | `1` for Django debug pages |
| `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost` | Comma-separated. Render's own hostname is added automatically. |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173` | Comma-separated UI origins. Outside production any `localhost`/`127.0.0.1` port is also allowed. |
| `LOGIN_THROTTLE_RATE` | `10/min` | Login attempts per IP |
| `EVAL_*_USERNAME`, `EVAL_*_PASSWORD` | — | Demo accounts for `seed_demo` |

## Tests

```bash
python manage.py test
```

44 tests: every endpoint × every role (401/403/allowed), load/unload rules and conflicts (409), the database constraint catching a simulated race, the history calculation, user-admin safeguards, token revocation and seed idempotency.

Last run (29 Nov 2026, Windows 11, Python 3.12.10): **44 passed, 0 failed.**

## Local vs hosted

| | Local / evaluation | Hosted (Render + Neon) |
| --- | --- | --- |
| Database | SQLite at `SQLITE_PATH` | Neon PostgreSQL via `DATABASE_URL` |
| HTTPS | No | Yes (`DJANGO_ENV=production`: SSL redirect, HSTS, secure proxy header) |
| Server | `runserver` | `gunicorn config.wsgi` |
| Cold start | None | Free web service sleeps after 15 min idle; the first request takes about a minute |
| Demo passwords | From the evaluator's `EVAL_*` env vars | Render env vars, never committed |
| Behaviour | Same code. Partial unique indexes and conditional updates work the same on both databases. | |

### Render settings
- Build: `pip install -r requirements.txt && python manage.py migrate --noinput && python manage.py seed_demo`
- Start: `gunicorn config.wsgi`
- Env: `PYTHON_VERSION=3.12.x`, `DJANGO_ENV=production`, `DJANGO_SECRET_KEY`, `DATABASE_URL`, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS=https://<ui>.onrender.com`, and the six `EVAL_*` values (three different hosted passwords)

## Layout

```
config/      settings (env-driven), urls (no Django admin)
accounts/    custom User with role, permission classes, login/logout/me, user admin
warehouse/   layout.py (the fixed grid), models (Pallet, Shuttle), services.py (all business rules),
             serializers, thin views, management/commands/seed_demo.py
```
