# Interia – Frontend (React + Vite + Tailwind CSS)

Minimalist architectural web client for the **Interia** Smart Interior Design Assistant, modeled after the design system in `Sample_UI_Template/` and connected to all FastAPI endpoints in `../backend`.

## Quick Start

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

The Vite dev server runs at `http://localhost:5173` and proxies `/api`, `/health`, and `/media` to `http://localhost:8000` (or uses `VITE_API_BASE_URL`).

## Production Build

```powershell
npm run build
```

## Connected Backend Endpoints

- **Health & Diagnostics:** `GET /`, `GET /health`, `GET /api/design/generate-image/status`
- **Auth & Profile:** `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout`, `GET /api/users/me`, `PUT /api/users/me`
- **Room Uploads:** `POST /api/uploads/room-image`, `GET /api/uploads`, `GET /api/uploads/{image_id}`
- **Groq Vision Analysis:** `POST /api/analysis/room`
- **Groq LLM Recommendations:** `POST /api/design/recommendations`
- **CLIP + FAISS Similarity:** `POST /api/similarity/search`, `POST /api/similarity/reindex`
- **Cloudflare Workers AI Img2Img:** `POST /api/design/generate-image`
- **Saved Projects CRUD:** `POST /api/designs`, `GET /api/designs`, `GET /api/designs/{design_id}`, `PUT /api/designs/{design_id}`, `DELETE /api/designs/{design_id}`
