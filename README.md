# FinLens: financial analysis platform (V1)

Records multi-year financial statements, calculates traceable ratios, shows trends and rule-based warnings, and
produces company reports. Decision support only: no scores, no buy/sell recommendations.
All bundled sample companies and figures are **fictional**.

## Requirements
- Python 3.11 or newer (tested on 3.13)
- Node.js 20 or newer (tested on 22), only needed to build the interface

## Install and run (macOS / Linux)
Tested on Linux; macOS uses the same commands but has not been tested.

From the `finlens` folder:

```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements-dev.txt
(cd frontend && npm ci && npm run build)
cp .env.example backend/.env

cd backend
.venv/bin/python -m app.cli init-db
.venv/bin/python -m app.cli create-user --email you@example.com --name "Your Name" --role admin
.venv/bin/python -m app.cli seed-sample        # optional: 8 fictional companies
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. There is no default account; `create-user` prompts for a password (10+ characters).

### Windows (PowerShell, not tested)
Use `py -m venv backend\.venv` and replace `.venv/bin/python` with `.venv\Scripts\python`,
`.venv/bin/pip` with `.venv\Scripts\pip`, and `.venv/bin/uvicorn` with `.venv\Scripts\uvicorn`.
Run the two frontend commands separately: `cd frontend; npm ci; npm run build`.

### Development mode
`make dev-api` in one terminal and `make dev-web` in another, then open <http://localhost:5173>.

## Tests
```bash
cd backend && .venv/bin/python -m pytest -q tests     # engine, API, security, import, samples
cd frontend && npm run typecheck
make test-report                                       # rewrites docs/TEST_REPORT.md
```

Browser walkthrough (optional). Use a **throwaway database**, because it creates and deletes data:
```bash
pip install playwright && playwright install chromium   # in a separate environment
cd backend
export DATABASE_URL=sqlite:////tmp/finlens-e2e.db
.venv/bin/python -m app.cli init-db && .venv/bin/python -m app.cli seed-sample
FINLENS_PASSWORD='demo-password-123' .venv/bin/python -m app.cli create-user --email admin@example.test --name Demo --role admin
.venv/bin/uvicorn app.main:app --port 8000 &
mkdir -p /tmp/shots && python ../e2e/walkthrough.py http://127.0.0.1:8000 admin@example.test demo-password-123 /tmp/shots
```

## Using it
1. **Add Company**: type, currency, year-end, reporting preference.
2. **Financial Statements**: enter a year (tabs for each statement) or import CSV/XLSX; add market data separately.
3. **Financial Analysis**: select any value to see formula, inputs, sources and warnings.
4. **Reports**: print, or download the PDF.

Roles: *viewer* (read), *analyst* (edit data), *admin* (also manages users). Every signed-in user sees every company.

## Deploying beyond your own computer
Not hardened or tested for production. At minimum: serve behind an HTTPS reverse proxy with a request-size limit,
set `COOKIE_SECURE=true` and `ALLOWED_HOSTS`, run one server process (login throttling is in memory),
restrict access to the database file, encrypt the disk and schedule backups (`sqlite3 finlens.db ".backup copy.db"`).

## Documentation
| File | Content |
|---|---|
| [docs/STATUS.md](docs/STATUS.md) | Features completed and not completed, verification done |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Methodology decisions awaiting your approval |
| [docs/LIMITATIONS.md](docs/LIMITATIONS.md) | Known limitations |
| [docs/FORMULAS.md](docs/FORMULAS.md) | Formula IDs, definitions, edge cases |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Stack, modules, database, engine interfaces |
| [docs/IMPORT_FORMAT.md](docs/IMPORT_FORMAT.md) | CSV / XLSX format |
| [docs/TEST_REPORT.md](docs/TEST_REPORT.md) | Input, expected, actual, pass/fail per formula case |
| [docs/schema.sql](docs/schema.sql) | Database schema (migrations in `backend/alembic`) |
