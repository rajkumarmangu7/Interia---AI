# Interia AI – Smart Interior Design Assistant

[![Live App](https://img.shields.io/badge/Live%20App-Vercel-000000?style=for-the-badge&logo=vercel)](https://interia-ai.vercel.app)
[![Backend API](https://img.shields.io/badge/Backend%20API-Render-46E3B7?style=for-the-badge&logo=render&logoColor=000000)](https://interia-api-kiqx.onrender.com/health)

## Live Links

| Service | URL |
|---|---|
| **Live Web App (Frontend – Vercel)** | https://interia-ai.vercel.app |
| **Live Backend API (Render)** | https://interia-api-kiqx.onrender.com |
| **API Health Check** | https://interia-api-kiqx.onrender.com/health |

> Note: The backend runs on Render's free tier, so the first request after ~15 minutes of inactivity may take 30–60 seconds to wake up. Swagger/ReDoc/OpenAPI endpoints are intentionally disabled in production.

## Key Features

- **Authentication & Portfolio:** Register, login, profile updates, JWT bearer auth with bcrypt password hashing, logout token revocation, and per-user saved design projects in MongoDB Atlas (`interia_ai`).
- **Room Photo Management:** Upload JPG/JPEG/PNG/WEBP room photographs with MIME/size/Pillow validation, preview active canvas, and delete uploaded images safely.
- **Groq Vision Room Audit (`qwen/qwen3.8-27b`):** Detects furniture, flooring, walls, doors, windows, lighting, decorations, observed palette, and improvement areas.
- **Groq LLM Design Plan (`openai/gpt-oss-120b`):** Generates structured recommendations tailored to manual room dimensions (`ft` / `m`), INR budget, style, and colours.
- **Deterministic INR Budget Estimator:** Item-wise breakdown with inline expandable rows (specification, quantity × unit price, verification badge, and published Indian online source URLs when available via Crawl4AI/`pricing_research`).
- **CLIP + FAISS Similarity Search:** Visual matching over interior reference images using `openai/clip-vit-base-patch32` and cosine-ranked FAISS search.
- **Exact-Room Redesign (Cloudflare Workers AI FLUX.2):** Image-to-image redesign preserving room structure while applying selected style and budget constraints, with side-by-side and before/after slider comparisons.
- **Multilingual UI (7 Languages):** English, हिन्दी (Hindi), తెలుగు (Telugu), தமிழ் (Tamil), ಕನ್ನಡ (Kannada), മലയാളം (Malayalam), and मराठी (Marathi).

## Tech Stack

- **Frontend (`frontend/`):** React.js, Vite, JavaScript, React Router, Tailwind CSS, Lucide React (deployed on **Vercel**)
- **Backend (`backend/`):** Python, FastAPI, MongoDB Atlas (`PyMongo`), JWT, bcrypt, Report-free REST API (deployed on **Render**)
- **AI / ML:** Groq Vision API, Groq LLM API, Hugging Face CLIP, FAISS, Cloudflare Workers AI (`@cf/black-forest-labs/flux-2-klein-4b`), optional Gemini + Crawl4AI price research

## Documentation

- Backend setup, environment variables, and API tests: [`backend/README.md`](backend/README.md)
- Render & Vercel deployment guide: [`DEPLOYMENT.md`](DEPLOYMENT.md)
- Postman collection & test guide: [`postman/POSTMAN_TESTING_GUIDE.md`](postman/POSTMAN_TESTING_GUIDE.md)
