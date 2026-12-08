# Run FinLens on your device

Tested on Linux. The Windows steps were followed on a real Windows PC; macOS is untested.

## What you need (one time)
| Item | Version | Where |
|---|---|---|
| Python | 3.11 or newer | python.org (Windows: tick "Add Python to PATH") |
| Node.js | 20 or newer | nodejs.org |

## First-time setup
Open a terminal in the `finlens` folder (the one containing `README.md`). On Windows, click the folder's address bar,
type `powershell` and press Enter. Run the lines one at a time.

### Windows (PowerShell)
```powershell
py -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
cd frontend
npm.cmd ci
npm.cmd run build
cd ..
copy .env.example backend\.env
cd backend
.venv\Scripts\python -m app.cli init-db
.venv\Scripts\python -m app.cli create-user --email you@example.com --name "Your Name" --role admin
.venv\Scripts\python -m app.cli seed-sample
```

### Mac / Linux
```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements-dev.txt
(cd frontend && npm ci && npm run build)
cp .env.example backend/.env
cd backend
.venv/bin/python -m app.cli init-db
.venv/bin/python -m app.cli create-user --email you@example.com --name "Your Name" --role admin
.venv/bin/python -m app.cli seed-sample
```

- `create-user` asks for a password of 10+ characters (it may not show as you type).
- `seed-sample` adds 8 fictional companies. Skip it for an empty app.

## Start the website (every time)
Windows:
```powershell
cd backend
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```
Mac / Linux:
```bash
cd backend
.venv/bin/uvicorn app.main:app --port 8000
```
Wait for `Uvicorn running on http://127.0.0.1:8000`, then open **http://127.0.0.1:8000** and sign in.
Keep the terminal open while using the app. **Ctrl+C** stops it.

## Your data
- Everything is stored in `backend/finlens.db`. It survives stopping and restarting.
- Back up: stop the app, then copy `finlens.db` somewhere safe.
- You lose it if you delete that file or the folder, or run a freshly unzipped copy.
- If the folder is in OneDrive, the database may sync to the cloud. Move it elsewhere for confidential data.

## Add companies and data
1. **Add Company**: name, type, country, currency, year-end, reporting preference.
2. **Financial Statements**: enter a year by hand, or **Import file** with a CSV/XLSX (template: `sample_data/finlens_template.csv`).
3. Import flow: upload, check the column mapping, **Preview and validate**, **Confirm import**.
4. **Financial Analysis**: ratios, trends, comparisons, valuation, risk indicators. Select any value for its formula trace.
5. **Reports**: on-screen report, print, or PDF.

## Let another person open it (optional)
Not enabled by default; the app only answers on your own computer.
1. Create their login: **Settings > Add user**, role **viewer** for read-only.
2. Add the address they will use to `backend/.env`, then restart the app:
   ```text
   COOKIE_SECURE=true
   ALLOWED_HOSTS=localhost,127.0.0.1,your-address-without-https
   ```
3. Share it through a tool such as Tailscale (private) or a Cloudflare Quick Tunnel
   (`cloudflared tunnel --url http://localhost:8000 --allowed-mail their@email.com`, link changes each time).
- Your computer must stay on, online and running the app.
- Everyone who signs in sees every company.
- Not security-audited: use only public or fictional data this way.

## Troubleshooting
| Problem | Fix |
|---|---|
| Page does not load | The app is not running; start it again |
| "Invalid host header" | Add the address to `ALLOWED_HOSTS` in `backend/.env`, restart |
| Cannot sign in | Check email and password. You can change your own password under Settings. There is no password reset by email and no reset screen for other users. If you are locked out of every admin account, create a new admin with `.venv\Scripts\python -m app.cli create-user --email you@example.com --name You --role admin` |
| Chrome will not open a Tailscale address | Turn off Secure DNS in Chrome settings |
| Port 8000 busy | Use `--port 8001` and open that port |
| Tests (optional) | `cd backend`, then `.venv\Scripts\python -m pytest -q tests` (Windows) |
