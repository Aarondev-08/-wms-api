# AGENTS.md

Instructions for AI coding agents (Claude Code, Codex, Cursor, etc.) working on this project. Put a copy at the root of **both** repos. For Claude Code, add a `CLAUDE.md` containing the single line `@AGENTS.md` so it loads this file.

## Project in one paragraph

A warehouse management take-home: a 5×5 grid (A1 = transfer point, 24 storage locations, one pallet each). Roles: ADMIN, AUDITOR (read-only + dashboard), TECHNICIAN (load/unload). Two repos: `wms-api` (Django 5.2 + DRF, SQLite locally, Postgres hosted) and `wms-ui` (React 19 + TS + Vite 8 + MUI 9 + TanStack Query, Playwright e2e). The spec is `DESIGN.md`, structure is `ARCHITECTURE.md`, security rules are `SECURITY.md`. **Read the relevant one before changing behaviour.**

## The prime directive: keep it simple

The author has to explain every line in an interview **without AI**. So:

- Prefer the boring, obvious solution. No clever abstractions, generic base classes, custom hooks factories or metaprogramming.
- **Don't add a dependency** without asking. The approved list is in ARCHITECTURE.md §1. No Redux, Zustand, Axios, react-hook-form, Zod, Celery, Channels, Docker.
- Small files, clear names, early returns. Comment *why*, not *what*.
- If a change makes the code harder to explain, stop and propose it first.

## Commands

### API (`wms-api`)
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate --noinput
python manage.py seed_demo                          # needs EVAL_* env vars (see .env.example)
python manage.py runserver 127.0.0.1:8000 --noreload
python manage.py test                               # backend tests
```

### UI (`wms-ui`)
```bash
npm install
npm start                                           # honours HOST, PORT, VITE_API_BASE_URL
npx playwright install chromium
npm test                                            # Playwright; API + UI must already be running
npm run typecheck && npm run lint             # tsc -b + oxlint
```

## Hard rules

1. **Permissions live on the backend.** Every new view declares `permission_classes` explicitly and gets a test asserting 403 for each denied role. UI role checks are cosmetic.
2. **Business rules live in `warehouse/services.py`.** Views validate, call a service and serialize. Nothing else.
3. **Never weaken the DB constraints** (partial unique on location, pallet_number, barcode where `status='IN_STOCK'`). They are the last line of defence against races.
4. **Never commit secrets.** No real passwords, tokens or `DATABASE_URL` in code, docs, `evaluation.json`, fixtures or test logs. Credentials come from `EVAL_*` env vars only.
5. **Playwright config:** Chromium only, no `webServer` block, `reporter: [['list'], ['json', { outputFile: process.env.PLAYWRIGHT_JSON_OUTPUT_FILE ?? 'test-results/results.json' }]]`, `baseURL` from `UI_BASE_URL ?? BASE_URL`, `workers: 1`, `trace: 'off'`.
6. **Tests own their data.** Create pallets with unique numbers (`E2E-${Date.now()}`), find free cells via the API, and unload in `afterEach`. Never depend on a specific seeded layout, and never reset the DB.
7. **Seed must stay idempotent.** `seed_demo` uses `update_or_create` for users and only creates sample pallets when the table is empty.
8. **Docs follow code.** If you change an endpoint, rule, validation limit or permission, update `DESIGN.md` / `ARCHITECTURE.md` / `SECURITY.md` in the same change. The docs are graded for accuracy.
9. **Don't fabricate test results.** Only record results from a real run.

## Conventions

- **API errors:** 400 `{"field": ["msg"]}` for validation, 409 `{"detail": "msg"}` for business conflicts, 403/401 as DRF defaults.
- **Location codes:** always uppercase strings like `"B2"`. Use `warehouse/layout.py`, never hard-code the list.
- **Timestamps:** UTC, ISO 8601 in JSON.
- **Test selectors:** `data-testid` in kebab-case (`cell-B2`, `load-button`, `load-submit`, `unload-confirm`). Cells also carry `data-state="free|occupied|transfer"`. Prefer `getByRole`/`getByLabel` where natural, and `data-testid` for grid cells.
- **TypeScript:** `strict: true`, no `any`. API response types go in `src/types.ts`.
- **React:** function components, TanStack Query for all server data, no `useEffect` fetching.
- **Python:** type hints on service functions. `ruff`-clean if ruff is installed.

## Definition of done for any change

- [ ] Backend: `python manage.py test` passes
- [ ] UI: `npm run typecheck` passes, `npm test` passes against locally running servers
- [ ] Permission tests exist for any new endpoint
- [ ] Docs updated if behaviour changed
- [ ] No secrets in the diff
- [ ] Works on a 375 px wide viewport
