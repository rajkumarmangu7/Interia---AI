# Interia AI – Postman API Testing Guide

This guide covers complete backend testing using **Postman exclusively**.

> **Swagger UI (`/docs`), ReDoc (`/redoc`), and `/openapi.json` are intentionally disabled** and return HTTP `404`.

---

## 1. Files Included in `C:\Interia\postman\`

| File | Purpose |
|---|---|
| `Interia_AI_Backend.postman_collection.json` | Complete Postman v2.1.0 collection (9 folders, 46 requests covering all 22 implemented REST endpoints + negative/validation/auth/ownership checks) |
| `Interia_AI_Local.postman_environment.json` | Local environment (`Interia AI – Local Environment`) with `base_url` and auto-populated runtime variables |
| `POSTMAN_TESTING_GUIDE.md` | This testing guide |

---

## 2. Import Into Postman

1. Open **Postman** (desktop app).
2. Click **Import** (top-left).
3. Drag and drop both JSON files from `C:\Interia\postman\`:
   - `Interia_AI_Backend.postman_collection.json`
   - `Interia_AI_Local.postman_environment.json`
4. Confirm both items appear:
   - Collection: **Interia AI – Backend API Testing**
   - Environment: **Interia AI – Local Environment**

---

## 3. Select and Configure the Environment

1. In the top-right environment dropdown, select **Interia AI – Local Environment**.
2. Open the environment and verify variables:

| Variable | Default | Notes |
|---|---|---|
| `base_url` | `http://127.0.0.1:8000` | Matches local Uvicorn server |
| `access_token` | *(empty)* | Auto-filled after Register/Login |
| `user_id` | *(empty)* | Auto-filled after Register/Login |
| `uploaded_image_id` | *(empty)* | Auto-filled after Upload Room Image |
| `design_id` | *(empty)* | Auto-filled after Create Design |
| `uploaded_image_path` | *(empty)* | Auto-filled after Upload Room Image |
| `generated_image_path` | *(empty)* | Auto-filled after Generate Image (when provider configured) |
| `test_full_name` | `Postman Tester` | Used by Register request |
| `test_email` | `postman.test@example.com` | Used by Register/Login requests |
| `test_password` | *(empty)* | **Enter your own test password locally** (min 8 chars, 1 uppercase, 1 lowercase, 1 digit). Never commit real passwords. |
| `second_user_token` | *(empty)* | Optional: paste a JWT from a second account to run the `403` cross-user ownership tests |

---

## 4. Start the FastAPI Backend

Ensure MongoDB (`MongoDB` Windows service) is running, then open PowerShell:

```powershell
cd C:\Interia\backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

Keep this terminal open while executing Postman requests.

---

## 5. How JWT Authentication Works

1. Send **2. Authentication → Register User** (first time) or **Login User**.
2. On success (`201` on register, `200` on login), the Postman test script automatically extracts `access_token` and saves it to:
   - Collection variable `access_token`
   - Environment variable `access_token`
   - Environment variable `user_id`
3. Every protected request uses **Bearer Token** auth (`Authorization: Bearer {{access_token}}`).
4. **Logout** (`POST /api/auth/logout`) inserts the token's `jti` into MongoDB's TTL-indexed `revoked_tokens` collection. Any subsequent request using that token returns `401 TOKEN_REVOKED`.

---

## 6. Recommended End-to-End Testing Workflow

Execute requests in this exact order:

1. **1. Health Check**
   - `GET /` (`200`, no `docs` field)
   - `GET /health` (`200`, `database: "connected"`)
   - `GET /docs`, `GET /redoc`, `GET /openapi.json` (all `404` — confirms docs disabled)
2. **2. Authentication** (skip Logout for now!)
   - `POST /api/auth/register` (`201`, captures `access_token` & `user_id`)
   - `POST /api/auth/login` (`200`, refreshes `access_token`)
   - `GET /api/auth/me` (`200`)
   - Optional negative tests: Duplicate Email (`409`), Invalid Registration (`422`), Invalid Login (`401`), Missing Token (`401`), Invalid Token (`401`)
3. **3. User Management**
   - `GET /api/users/me` (`200`)
   - `PUT /api/users/me` (`200`)
   - Unauthorized check (`401`)
4. **4. Image Upload**
   - Open `POST /api/uploads/room-image` → **Body** → **form-data** → `file` row → click **Select Files** and choose a local `.jpg`, `.jpeg`, `.png`, or `.webp` room photo (≤ 10 MB).
   - **Do NOT add a manual `Content-Type` header** — Postman generates the multipart boundary automatically.
   - Send (`201`, captures `uploaded_image_id` & `uploaded_image_path`).
   - Run `GET /api/uploads` (`200`) and `GET /api/uploads/{{uploaded_image_id}}` (`200`).
   - Optional negative tests: Missing File (`422`), Unsupported File (`.txt`/`.pdf` → `400`), Oversized > 10 MB (`413`), Unauthorized (`401`), Cross-User Ownership (`403` with `second_user_token`).
5. **5. Room Analysis (Groq Vision)**
   - `POST /api/analysis/room` (`200` if `GROQ_API_KEY` set; `503 GROQ_API_KEY_MISSING` if unset)
   - Negative tests: Invalid ID (`400`), Non-existent ID (`404`)
6. **6. Design Recommendations (Groq LLM)**
   - `POST /api/design/recommendations` (`200` if `GROQ_API_KEY` set; `503 GROQ_API_KEY_MISSING` if unset)
   - Negative test: Missing required fields (`422`)
7. **7. Similarity Search – CLIP + FAISS**
   - Add interior reference photos to `C:\Interia\backend\reference_images\` (optional metadata in `metadata.json`).
   - `POST /api/similarity/reindex` (`200` — computes real CLIP embeddings & persists FAISS index; model downloads automatically on first call, no API key required).
   - `POST /api/similarity/search` (`200` — returns cosine-ranked matches, or `total_indexed: 0` with empty `results` if no reference images are present).
   - Negative test: Invalid ID (`400`).
8. **8. AI Image Generation (Cloudflare Workers AI – Free Tier)**
   - `GET /api/design/generate-image/status` (`200` — shows provider & required env vars without secrets).
   - `POST /api/design/generate-image` (`201` if configured & within free quota; `503 IMAGE_GEN_NOT_CONFIGURED` if unset; `429 CLOUDFLARE_FREE_LIMIT_EXCEEDED` if the 10,000 Neurons/day free limit is exhausted). **Stability AI and deprecated SD v1.5 models are removed; Groq is never used for image generation.**
   - Negative test: Invalid `strength` (`422`).
9. **9. Design Management**
   - `POST /api/designs` (`201`, captures `design_id`)
   - `GET /api/designs` (`200`)
   - `GET /api/designs/{{design_id}}` (`200`)
   - `PUT /api/designs/{{design_id}}` (`200`)
   - Negative tests: Invalid ID (`400`), Unauthorized (`401`), Cross-User Ownership (`403` with `second_user_token`)
   - `DELETE /api/designs/{{design_id}}` (`204 No Content`)
   - Get Design After Deletion (`404 DESIGN_NOT_FOUND`)
10. **Finish – Logout**
    - Return to **2. Authentication → Logout** (`200`)
    - Run **Negative – Revoked Token After Logout** (`401 TOKEN_REVOKED`)

---

## 7. Running with Postman Collection Runner

To run multiple requests automatically:
1. Click the collection name → **Run**.
2. **Uncheck** these manual/late-stage requests before a full automated run:
   - `Logout` and `Negative – Revoked Token After Logout` (run these last so Folders 3–9 keep a valid token!)
   - `Upload Room Image` (unless you've attached a local file in Postman)
   - `Negative – Unsupported File Type` and `Negative – Oversized File` (require selecting test files)
   - `Negative – Cross-User ...` (`403` tests require `second_user_token`)
   - `Negative – Duplicate Email Registration` (only passes if the user is already registered)
3. Ensure **Interia AI – Local Environment** is selected and `test_password` is filled in.
4. Click **Run Interia AI – Backend API Testing**.

---

## 8. Testing External AI Integrations

| Integration | Env Variable(s) Required in `backend\.env` | Behavior When Missing |
|---|---|---|
| Groq Vision (`POST /api/analysis/room`) | `GROQ_API_KEY` | Returns `503` with `GROQ_API_KEY_MISSING` (no fake data) |
| Groq LLM (`POST /api/design/recommendations`) | `GROQ_API_KEY` | Returns `503` with `GROQ_API_KEY_MISSING` (no fake data) |
| CLIP + FAISS (`POST /api/similarity/*`) | None (downloads public `openai/clip-vit-base-patch32` on first use) | Empty `reference_images/` returns `total_indexed: 0` with `results: []` |
| Cloudflare Workers AI (`IMAGE_GEN_PROVIDER=cloudflare`) | `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | Returns `503` with `IMAGE_GEN_NOT_CONFIGURED` when unset; hard-stops with `429 CLOUDFLARE_FREE_LIMIT_EXCEEDED` when 10,000 Neurons/day free limit is reached (no paid fallback, no Stability AI, no deprecated SD v1.5) |

Restart Uvicorn after editing `backend\.env`.

---

## 9. Common HTTP Error Codes

All errors follow:

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable description."
  }
}
```

| Status | Common Meaning |
|---|---|
| `400` | Invalid ObjectId (`INVALID_ID`), unsupported file extension/MIME, corrupt image, MIME mismatch |
| `401` | Missing token (`MISSING_TOKEN`), invalid/expired token, wrong login (`INVALID_CREDENTIALS`), revoked token (`TOKEN_REVOKED`) |
| `403` | Accessing another user's uploaded image (`FORBIDDEN_IMAGE`) or design (`FORBIDDEN_DESIGN`) |
| `404` | Resource not found (`IMAGE_NOT_FOUND`, `DESIGN_NOT_FOUND`), or disabled docs (`/docs`, `/redoc`, `/openapi.json`) |
| `409` | Duplicate email on registration (`EMAIL_ALREADY_REGISTERED`) |
| `413` | File exceeds `MAX_UPLOAD_SIZE_MB` (`FILE_TOO_LARGE`) |
| `422` | Pydantic request validation error (`VALIDATION_ERROR`) |
| `502` | External AI provider returned an error or invalid JSON |
| `503` | Missing AI API credentials or MongoDB unreachable |

---

## 10. Troubleshooting

- **`ECONNREFUSED 127.0.0.1:8000`:** Start Uvicorn in `C:\Interia\backend`.
- **`database: "disconnected"` in `/health`:** Run `Get-Service MongoDB` and start the service if stopped (`Start-Service MongoDB`).
- **Multipart upload returns `422` or `400`:** Ensure you selected a file under Body → `form-data` → key `file` (type **File**), and remove any manual `Content-Type` header.
- **`401 TOKEN_REVOKED` during testing:** Run **Login User** again to obtain a fresh JWT after running Logout.
- **First `/api/similarity/reindex` is slow:** Hugging Face downloads `openai/clip-vit-base-patch32` once and caches it locally.
- **Swagger/ReDoc 404 is expected:** Documentation endpoints are disabled by design. Use Postman exclusively.
