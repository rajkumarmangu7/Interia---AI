# Interia AI – Render (Backend) & Vercel (Frontend) Deployment Guide

This guide deploys:
- **Backend (`backend/`)** → **Render** (FastAPI + MongoDB Atlas `interia_ai` + Groq + Gemini + Cloudflare Workers AI FLUX.2)
- **Frontend (`frontend/`)** → **Vercel** (React + Vite + Tailwind CSS, 7 languages)

---

## Pre-Deployment Checklist

1. **Commit & push your latest code to GitHub** (`main` branch):
   ```powershell
   cd C:\Interia
   git status
   git add .
   git commit -m "Add deployment configs for Render and Vercel"
   git push origin main
   ```
   > Never commit `backend/.env` or `frontend/.env` (both are already ignored by `.gitignore`).

2. **MongoDB Atlas Network Access**:
   - Open MongoDB Atlas → **Network Access** → **Add IP Address** → **Allow Access from Anywhere (`0.0.0.0/0`)** so Render's dynamic IPs can reach your `interia_ai` database.

---

## Step 1: Deploy Backend on Render

### Option A: One-Click Blueprint (`render.yaml`)
1. Go to [Render Dashboard](https://dashboard.render.com/) → **New +** → **Blueprint**.
2. Connect your GitHub repo: `rajkumarmangu7/Interia---AI`.
3. Render automatically reads `render.yaml` (`rootDir: backend`, `requirements.render.txt`, `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, health check `/health`).
4. Fill in the secret/host environment variables when prompted:

| Env Var | Value |
|---|---|
| `MONGODB_URI` | Your MongoDB Atlas connection string |
| `GROQ_API_KEY` | Your Groq API key |
| `GEMINI_API_KEY` | Your Gemini API key *(strongly recommended — automatic fallback when Groq Vision hits 429 rate limits)* |
| `CLOUDFLARE_ACCOUNT_ID` | Your Cloudflare Account ID |
| `CLOUDFLARE_API_TOKEN` | Your Cloudflare Workers AI API token |
| `CORS_ORIGINS` | Your Vercel URL once created, e.g. `https://interia-ai.vercel.app` *(comma-separated, no trailing slash)* |
| `PUBLIC_BASE_URL` | Your Render URL, e.g. `https://interia-api.onrender.com` *(no trailing slash)* |

*(All other vars — including auto-generated `JWT_SECRET_KEY`, `MONGODB_DB_NAME=interia_ai`, and model names — are pre-filled by `render.yaml`.)*

5. Click **Apply** and wait for the build to finish.
6. Verify your live backend:
   - `https://<your-render-service>.onrender.com/health`
   - Should return `"status": "healthy"`, `"database": "connected"`, `"groq_configured": true`, `"image_gen_configured": true`.
   - Swagger `/docs`, `/redoc`, and `/openapi.json` remain disabled (`404`).

### Option B: Manual Web Service
- **Root Directory:** `backend`
- **Runtime:** `Python 3` (reads `backend/.python-version` → `3.12.8`)
- **Build Command:** `pip install -r requirements.render.txt`
- **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Health Check Path:** `/health`

---

## Step 2: Deploy Frontend on Vercel

1. Go to [Vercel Dashboard](https://vercel.com/new) → **Import Git Repository** → select `rajkumarmangu7/Interia---AI`.
2. Configure project settings:
   - **Framework Preset:** `Vite`
   - **Root Directory:** `frontend`
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
3. Add Environment Variable:
   - **Name:** `VITE_API_BASE_URL`
   - **Value:** `https://<your-render-service>.onrender.com` *(no trailing slash!)*
4. Click **Deploy**.
   - `frontend/vercel.json` is already included so refreshing routes like `/studio`, `/projects/:id`, `/gallery`, `/process`, `/auth`, or `/profile` never returns 404.

---

## Step 3: Connect CORS (Final 1-Minute Step)

After Vercel gives you your live URL (e.g., `https://interia-ai.vercel.app`):
1. Go back to **Render → your `interia-api` service → Environment**.
2. Set:
   - `CORS_ORIGINS=https://interia-ai.vercel.app` *(or comma-separated with localhost if needed: `https://interia-ai.vercel.app,http://localhost:5173`)*
   - `PUBLIC_BASE_URL=https://<your-render-service>.onrender.com`
3. Save — Render restarts automatically and the full app works end-to-end.

---

## Important Render Free Tier Limits (Honest Notes)

- **512 MB RAM Limit:** `requirements.render.txt` excludes `torch`/`transformers` (live CLIP model) and `crawl4ai`/Playwright so Render Free builds quickly and stays well under 512 MB RAM without OOM crashes.
  - ✅ **Fully working on Free Tier:** Auth/JWT, MongoDB Atlas, room uploads, Groq Vision, Groq LLM, deterministic INR budget estimator (reads the 40 validated `Bengaluru` published prices already cached in Atlas `interia_ai.pricing_research`), Cloudflare FLUX.2 redesign, saved designs, and all 7 UI languages.
  - ⚠️ **Needs ≥ 2 GB RAM (paid Render plan) to run live:** Live CLIP embedding (`/api/similarity/search`, `/reindex`) and live Crawl4AI headless browser scraping. To run both on Render, switch `buildCommand` to `pip install -r requirements.txt` and upgrade the instance plan.
- **Ephemeral Disk:** Render Free wipes local disk on redeploy/sleep, so uploaded/generated files under `uploads/` don't survive redeploys (MongoDB Atlas metadata stays intact). For permanent media storage later, add Cloudflare R2 / Cloudinary / GridFS.
- **Cold Start:** Render Free sleeps after 15 min of inactivity; the first request after sleep takes ~30–60 seconds to wake up.
