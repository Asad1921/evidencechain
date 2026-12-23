# Supabase Setup Guide

## 1. Create a Supabase project

1. Go to [supabase.com](https://supabase.com) → **New project**
2. Name it `EvidenceChain`, choose your region, set a database password

## 2. Get your API keys

Dashboard → **Project Settings** → **API**

| Variable | Where to find it |
|---|---|
| `VITE_SUPABASE_URL` | "Project URL" (e.g. `https://xxxx.supabase.co`) |
| `VITE_SUPABASE_ANON_KEY` | "Project API keys" → `anon public` key |

## 3. Configure the frontend

Edit `frontend/.env` (already created) and replace the placeholders:

```env
VITE_SUPABASE_URL=https://your-project-id.supabase.co
VITE_SUPABASE_ANON_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6...
VITE_API_BASE_URL=/api/v1
```

## 4. Enable Email auth in Supabase

Dashboard → **Authentication** → **Providers** → **Email** → turn on "Enable Email provider"

Optionally enable **Google / GitHub OAuth** under the same Providers tab (the UI's `loginWithProvider` function supports any Supabase-supported provider).

## 5. Install frontend dependencies

```powershell
cd EvidenceChain\frontend
npm install
npm run dev
```

## 6. (Optional) Sync Supabase users to FastAPI backend

If you want Supabase-signed-in users to also appear in the FastAPI database, add this endpoint to `backend/routers/auth.py`:

```python
from jose import jwt as jose_jwt   # or use supabase-py

@router.post("/login-supabase", response_model=TokenResponse)
def login_supabase(payload: dict, db: Session = Depends(get_db)):
    # Verify supabase_token against your Supabase JWT secret
    # Then look up or auto-create the user, issue a backend JWT
    ...
```

The frontend `AuthContext` already calls this endpoint and silently falls back if it isn't implemented — no breakage.

## Architecture summary

```
Browser
  │
  ├── Supabase Auth SDK  ──→  supabase.co  (session persistence, OAuth, email confirm)
  │
  └── FastAPI backend  ──→  /api/v1/auth/login  (JWT, RBAC, audit log)
         │
         └── PostgreSQL / SQLite  (evidence, cases, audit chain)
```

The two layers are **independent** — the app works without Supabase keys set (falls back to username/password-only FastAPI auth), and also works without the backend Supabase exchange endpoint.
