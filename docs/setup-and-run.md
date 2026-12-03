# BABLOO — Setup & Run Guide (Phase 0 & Phase 1)

## 1. Verified Local Prerequisites
- **Python 3.12.10** (`py -3.12`) — isolated from global **Python 3.14**.
- **Node.js v24.19.0** & **npm 11.17.0**.
- **Android SDK & ADB** (`%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe`, Version 37.0.1).
- **Optional:** Ollama (`http://127.0.0.1:11434`) for local LLM inference. Backend starts and operates normally without Ollama running.
- **Git:** Not currently installed in PATH (system installer requires UAC elevation). Install Git for Windows, then run:
  ```powershell
  git init
  git add .
  git commit -m "chore: initialize BABLOO Phase 0 and Phase 1"
  ```

## 2. Backend Setup (Python 3.12 Virtual Environment)
```powershell
cd c:\Users\ADMIN\Downloads\BABLOO
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\pip.exe install -e "backend[dev]"
```

Copy `.env.example` to `.env` and set strong random secrets for `BABLOO_JWT_SECRET` and `BABLOO_VAULT_MASTER_KEY`:
```powershell
Copy-Item .env.example .env
```

## 3. Run Automated Tests
```powershell
cd c:\Users\ADMIN\Downloads\BABLOO\backend
.\.venv\Scripts\pytest.exe -v
```

## 4. Run the FastAPI Backend
```powershell
cd c:\Users\ADMIN\Downloads\BABLOO\backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```

Verify health endpoint:
```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
```

## 5. Database Migrations (SQLite → PostgreSQL)
Alembic is configured in `backend/alembic.ini` and `backend/migrations/env.py` using async SQLAlchemy 2.0:
```powershell
cd c:\Users\ADMIN\Downloads\BABLOO\backend
.\.venv\Scripts\alembic.exe revision --autogenerate -m "initial_schema"
.\.venv\Scripts\alembic.exe upgrade head
```
To switch to PostgreSQL in Phase 4/5, install `pip install -e ".[postgres]"` and update `BABLOO_DATABASE_URL` in `.env`.
