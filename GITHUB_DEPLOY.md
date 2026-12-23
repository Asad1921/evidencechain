# GitHub Pages Deployment Guide

## What deploys automatically
Every push to `main` triggers the **Deploy frontend to GitHub Pages** workflow.
The frontend is built with Vite and published to `https://<your-username>.github.io/EvidenceChain/`.

---

## One-time setup (do this once, then everything is automatic)

### 1. Push the code to GitHub

If you don't have a GitHub repo yet:

1. Go to https://github.com/new
2. Name it **EvidenceChain**, set it to Public, don't add a README (we already have one)
3. Click **Create repository**

Then push from your machine (open a terminal in the EvidenceChain folder):

```powershell
git init
git add .
git commit -m "Initial commit — EvidenceChain with Supabase + modern UI"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/EvidenceChain.git
git push -u origin main
```

Replace `YOUR_USERNAME` with your GitHub username.

---

### 2. Enable GitHub Pages

1. Go to your repo on GitHub
2. **Settings** → **Pages** (left sidebar)
3. Under **Source** → select **GitHub Actions**
4. Save

---

### 3. Add Secrets (Supabase keys go here — NOT in code)

1. **Settings** → **Secrets and variables** → **Actions** → **New repository secret**

Add these three secrets:

| Secret name | Value |
|---|---|
| `VITE_SUPABASE_URL` | `https://catordbinqnqhgfjeuay.supabase.co` |
| `VITE_SUPABASE_PUBLISHABLE_KEY` | `sb_publishable_4xoB_dXsrdQ349iRj7tesw_AnZlOlK4` |
| `VITE_API_BASE_URL` | `/api/v1` (or your backend URL if you deploy it) |

---

### 4. If your repo name is NOT "EvidenceChain"

Open `.github/workflows/deploy.yml` and change this line:

```yaml
VITE_BASE_PATH: /EvidenceChain/
```

to match your actual repo name:

```yaml
VITE_BASE_PATH: /your-actual-repo-name/
```

---

## After that — fully automatic

Every time you push to `main`:
1. GitHub Actions installs dependencies
2. Builds the Vite app with your Supabase keys injected
3. Deploys to GitHub Pages

Your live URL will be:
```
https://asad1921.github.io/evidencechain/
```

---

## Supabase: add your GitHub Pages URL as allowed origin

In Supabase dashboard → **Authentication** → **URL Configuration**:

- **Site URL**: `https://YOUR_USERNAME.github.io/EvidenceChain`
- **Redirect URLs**: add `https://YOUR_USERNAME.github.io/EvidenceChain/**`

This is required for email confirmation links and OAuth redirects to work.
