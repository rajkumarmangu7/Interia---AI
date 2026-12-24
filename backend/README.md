# Interia – Smart Interior Design Assistant (Backend API)

Modular FastAPI backend providing authentication, room image uploads, Groq Vision room analysis, Groq LLM interior design recommendations, Hugging Face CLIP + FAISS visual similarity search, separate image-to-image room redesign generation, and MongoDB-backed design project management.

> **Phase Scope:** Backend only. The React + Vite + Tailwind CSS frontend will be built in the next phase and connected to this API.

---

## Architecture

```text
backend/
├── app/
│   ├── main.py                      # FastAPI app factory, CORS, exception handlers, media mounts
│   ├── config/
│   │   └── settings.py              # Pydantic Settings loaded from .env
│   ├── database/
│   │   └── mongodb.py               # PyMongo connection manager and indexes
│   ├── models/                      # MongoDB document builders & serializers
│   │   ├── user_model.py
│   │   ├── image_model.py
│   │   └── design_model.py
│   ├── schemas/                     # Pydantic request/response validation schemas
│   │   ├── auth_schema.py
│   │   ├── user_schema.py
│   │   ├── upload_schema.py
│   │   ├── analysis_schema.py
│   │   ├── recommendation_schema.py
│   │   ├── similarity_schema.py
│   │   ├── image_generation_schema.py
│   │   └── design_schema.py
│   ├── routes/                      # REST API route controllers
│   │   ├── auth.py
│   │   ├── users.py
│   │   ├── uploads.py
│   │   ├── room_analysis.py
│   │   ├── recommendations.py
│   │   ├── similarity.py
│   │   ├── image_generation.py
│   │   └── designs.py
│   ├── services/                    # Business logic & external AI integrations
│   │   ├── auth_service.py
│   │   ├── groq_vision_service.py
│   │   ├── groq_llm_service.py
│   │   ├── clip_service.py
│   │   ├── faiss_service.py
│   │   ├── image_generation_service.py
│   │   └── design_service.py
│   └── utils/                       # Shared utilities
│       ├── security.py              # bcrypt password hashing & PyJWT tokens
│       ├── file_handler.py          # Extension, MIME, Pillow integrity, safe storage
│       ├── exceptions.py            # Domain exceptions mapped to HTTP codes
│       └── logger.py                # Structured logging setup
├── tests/                           # Pytest + FastAPI TestClient test suite
├── uploads/                         # User-uploaded room images
│   └── generated/                   # AI-generated redesigned room images
├── reference_images/                # Interior reference image library + metadata.json
├── faiss_index/                     # Persisted FAISS index & manifest
├── requirements.txt
├── .env.example
├── .gitignore
├── pytest.ini
└── README.md
```

---

## Technology Stack

- **Web Framework:** Python 3.13, FastAPI, Uvicorn, Pydantic v2
- **Database:** MongoDB, PyMongo (`users`, `designs`, `uploaded_images`, `revoked_tokens`)
- **Authentication:** JWT (`PyJWT`) + `bcrypt` password hashing + MongoDB TTL token revocation for logout
- **Vision Analysis:** Groq Vision API (`meta-llama/llama-4-scout-17b-16e-instruct` default)
- **Recommendations:** Groq LLM API (`llama-3.3-70b-versatile` default)
- **Visual Similarity:** Hugging Face CLIP (`openai/clip-vit-base-patch32`) + FAISS (`IndexFlatIP` cosine similarity)
- **Image-to-Image Generation:** Free-tier Cloudflare Workers AI (`@cf/black-forest-labs/flux-2-klein-4b`, 10,000 Neurons/day free allowance, hard-stops on quota exhaustion with NO paid fallback; **Groq is NOT used for image generation**, Stability AI and deprecated SD v1.5 models removed)
- **Testing:** `pytest` + FastAPI `TestClient`

---

## Installation & Setup

### 1. Create and Activate Virtual Environment

From `c:\Interia\backend`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

On macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install Dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Configure MongoDB

Ensure MongoDB is running locally on `mongodb://localhost:27017` (or set a MongoDB Atlas connection string in `.env`).

On Windows, verify the service is running:

```powershell
Get-Service MongoDB
```

Indexes are created automatically on startup:
- `users.email` (unique)
- `uploaded_images.(user_id, created_at)`
- `designs.(user_id, updated_at)`
- `revoked_tokens.jti` (unique) and `revoked_tokens.expires_at` (TTL)

### 4. Configure Environment Variables

Copy `.env.example` to `.env` and fill in your credentials:

```powershell
Copy-Item .env.example .env
```

Required / important variables:

| Variable | Description | Default |
|---|---|---|
| `MONGODB_URI` | MongoDB connection string | `mongodb://localhost:27017` |
| `MONGODB_DB_NAME` | Database name | `interia_db` |
| `JWT_SECRET_KEY` | Strong random secret (32+ chars) | *(must change in prod)* |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | Token lifetime in minutes | `1440` |
| `CORS_ORIGINS` | Comma-separated frontend origins | `http://localhost:5173,...` |
| `MAX_UPLOAD_SIZE_MB` | Max image upload size in MB | `10` |
| `PUBLIC_BASE_URL` | Base URL for returned `/media/*` links | `http://localhost:8000` |
| `GROQ_API_KEY` | Required for Groq Vision & Groq LLM | *(empty)* |
| `GROQ_VISION_MODEL` | Groq multimodal model ID | `meta-llama/llama-4-scout-17b-16e-instruct` |
| `GROQ_LLM_MODEL` | Groq text model ID | `llama-3.3-70b-versatile` |
| `CLIP_MODEL_NAME` | Hugging Face CLIP model ID | `openai/clip-vit-base-patch32` |
| `CLIP_DEVICE` | `auto`, `cpu`, or `cuda` | `auto` |
| `IMAGE_GEN_PROVIDER` | Must be `cloudflare` (Stability AI & paid fallbacks removed) | `cloudflare` |
| `CLOUDFLARE_ACCOUNT_ID` | Cloudflare account ID (Workers Free plan) | *(empty)* |
| `CLOUDFLARE_API_TOKEN` | Cloudflare API token with Workers AI permission | *(empty)* |
| `CLOUDFLARE_IMG2IMG_MODEL` | Verified free-tier img2img model | `@cf/black-forest-labs/flux-2-klein-4b` |
| `CLOUDFLARE_OUTPUT_WIDTH` | Output width (rounded to multiple of 64, max 1024) | `768` |
| `CLOUDFLARE_OUTPUT_HEIGHT` | Output height (rounded to multiple of 64, max 1024) | `768` |

---

## Running the FastAPI Server

From `c:\Interia\backend`:

```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

Interactive OpenAPI documentation:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- Health Check: http://localhost:8000/health

---

## Reference Image Library (CLIP + FAISS)

To enable visual similarity results:

1. Place interior design reference photos (`.jpg`, `.jpeg`, `.png`, `.webp`) inside `backend/reference_images/`.
2. Optionally add rich metadata entries in `backend/reference_images/metadata.json` keyed by filename:
   ```json
   {
     "items": {
       "nordic_living_01.jpg": {
         "id": "nordic-01",
         "title": "Minimal Nordic Living Room",
         "style": "Scandinavian",
         "room_type": "living room",
         "colors": ["warm white", "oak", "sage"],
         "tags": ["minimalist", "bright", "linen"],
         "description": "Airy Scandinavian living room with natural oak flooring."
       }
     }
   }
   ```
3. Call `POST /api/similarity/reindex` (authenticated) to compute CLIP embeddings and persist the FAISS index to `backend/faiss_index/`.
4. Call `POST /api/similarity/search` with an uploaded `image_id` to retrieve cosine-ranked matches.

---

## API Endpoint Reference

All protected endpoints require `Authorization: Bearer <access_token>`.

### Health
| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/` | Public | Service info |
| `GET` | `/health` | Public | MongoDB and provider configuration status |

### Authentication & Users
| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/auth/register` | Public | Register user (bcrypt + JWT) |
| `POST` | `/api/auth/login` | Public | Login user and issue JWT |
| `GET` | `/api/auth/me` | Bearer | Get current authenticated user |
| `POST` | `/api/auth/logout` | Bearer | Revoke current JWT token |
| `GET` | `/api/users/me` | Bearer | Get current user profile |
| `PUT` | `/api/users/me` | Bearer | Update current user profile |

### Uploads
| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/uploads/room-image` | Bearer | Upload JPG/JPEG/PNG/WEBP room photo |
| `GET` | `/api/uploads` | Bearer | List current user's uploaded images |
| `GET` | `/api/uploads/{image_id}` | Bearer | Get metadata for user-owned image |

### AI Analysis & Recommendations (Groq)
| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/analysis/room` | Bearer | Analyze room photo with Groq Vision |
| `POST` | `/api/design/recommendations` | Bearer | Generate structured design plan with Groq LLM |

### Similarity Search (CLIP + FAISS)
| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/similarity/search` | Bearer | Search similar reference images |
| `POST` | `/api/similarity/reindex` | Bearer | Rebuild FAISS index from `reference_images/` |

### Image-to-Image Generation (Separate Provider)
| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/api/design/generate-image/status` | Bearer | Check provider readiness & required env vars |
| `POST` | `/api/design/generate-image` | Bearer | Generate redesigned room photo (503 if unconfigured) |

### Design Management (User-Scoped CRUD)
| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/designs` | Bearer | Save a design project |
| `GET` | `/api/designs` | Bearer | List all designs belonging to current user |
| `GET` | `/api/designs/{design_id}` | Bearer | Get specific user-owned design |
| `PUT` | `/api/designs/{design_id}` | Bearer | Update user-owned design |
| `DELETE` | `/api/designs/{design_id}` | Bearer | Delete user-owned design |

---

## Error Format

All errors return a consistent JSON structure without leaking API keys or internal stack traces:

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable description."
  }
}
```

---

## Running Tests

From `c:\Interia\backend`:

```powershell
.\.venv\Scripts\pytest.exe
```

### What Tests Cover
- **Real local MongoDB:** connectivity ping, collection index creation, user registration/login, bcrypt hashing, JWT auth, logout token revocation, image upload metadata persistence, and user-isolated design CRUD.
- **Mocked external AI services:** Groq Vision analysis & error handling, Groq LLM recommendations & validation, FAISS ranking & filtering (with deterministic mock embedder), and Cloudflare Workers AI FLUX.2 image-to-image response saving, free-limit `429`/`4006` hard-stop, deprecated `410`/`5028`, and auth error handling.
- **Unconfigured provider behavior:** verifies `503 Service Unavailable` when `GROQ_API_KEY` or image-generation credentials are unset (no fake AI outputs or fake generated images).

---

## Required AI API Credentials

1. **Groq API** (for Vision & LLM): create a key at https://console.groq.com/keys and set `GROQ_API_KEY`.
2. **Image-to-Image Provider (Cloudflare Workers AI — Free Tier; Groq does not generate images):**
   - Set `IMAGE_GEN_PROVIDER=cloudflare`, `CLOUDFLARE_ACCOUNT_ID`, and `CLOUDFLARE_API_TOKEN` (Workers AI Read & Edit permission).
   - Default model: `@cf/black-forest-labs/flux-2-klein-4b` (10,000 Neurons/day free allowance, resets 00:00 UTC). No Stability AI or paid fallback.
3. **Hugging Face CLIP:** `openai/clip-vit-base-patch32` downloads publicly on first use (no API key required).
