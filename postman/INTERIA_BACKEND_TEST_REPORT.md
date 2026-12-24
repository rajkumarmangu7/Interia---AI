# Interia AI – Automated Backend Test Report

**Date:** 2026-12-23  
**Backend URL:** `http://127.0.0.1:8000` (FastAPI / Uvicorn, running live)  
**Database:** Local MongoDB 9.0.4 (`interia_ai`)  
**Runner:** Newman via `npx --yes newman` (not installed globally) + `pytest`  
**Swagger / ReDoc / OpenAPI:** Disabled (`404 Not Found`)

> **Security Note:** No passwords, JWT tokens, hashes, or API keys are included in this report. Only temporary test accounts and temporary media files were used and cleaned up afterward.

---

## 1. Executive Summary

| Suite | Executed | Passed | Failed | Duration |
|---|---:|---:|---:|---|
| **Newman Phase 1** (Health, Docs-Disabled, Auth, Users, Uploads, AI, Similarity, Image Gen, Designs + Negative/403) | 45 requests / 82 assertions | 45 / 82 | 0 | 8s |
| **Newman Phase 2** (Delete Design, 404 Post-Delete, Logout User 1, Revoked 401, Logout User 2) | 5 requests / 9 assertions | 5 / 9 | 0 | 715ms |
| **Newman Combined Total** | **50 requests / 91 assertions** | **50 / 91** | **0** | **8.7s** |
| **Backend `pytest` Suite** | 28 tests | 28 | 0 | 15.48s |

---

## 2. Issues Found & Fixed During Testing

1. **Reserved `.local` TLD rejected by `email-validator`:**
   - The initial Postman environment default `test_email` used `@interia.local`. On the first live Newman run, `POST /api/auth/register` properly returned `422 VALIDATION_ERROR` (`"The part after the @-sign is a special-use or reserved name that cannot be used with email."`).
   - **Fix:** Updated `test_email` in `C:\Interia\postman\Interia_AI_Local.postman_environment.json` and `C:\Interia\postman\POSTMAN_TESTING_GUIDE.md` to `postman.test@example.com` (RFC 2606 test domain). No backend code changes were needed.
2. **Node.js/npm certificate trust (`UNABLE_TO_VERIFY_LEAF_SIGNATURE`):**
   - `npx --yes newman` needed `NODE_OPTIONS=--use-system-ca` to trust the Windows system root CA store when fetching Newman from npm.
3. **Newman CLI flag:**
   - Used `--color off` instead of `--no-color`.

---

## 3. Live Newman Execution Results (50 Requests, 91/91 Assertions Passed)

| # | Phase | Method | Path | Status | Time | Assertions | Test Name |
|---:|---|---|---|---:|---:|---:|---|
| 1 | 1 | `GET` | `/` | 200 | 53ms | 2/2 | Root Status (no `docs` field) |
| 2 | 1 | `GET` | `/health` | 200 | 35ms | 3/3 | Health Check (`database: "connected"`) |
| 3 | 1 | `GET` | `/docs` | 404 | 28ms | 1/1 | Verify Swagger Disabled |
| 4 | 1 | `GET` | `/redoc` | 404 | 24ms | 1/1 | Verify ReDoc Disabled |
| 5 | 1 | `GET` | `/openapi.json` | 404 | 31ms | 1/1 | Verify OpenAPI JSON Disabled |
| 6 | 1 | `POST` | `/api/auth/register` | 201 | 588ms | 2/2 | Register Temp User 1 (JWT captured) |
| 7 | 1 | `POST` | `/api/auth/register` | 201 | 492ms | 1/1 | Register Temp User 2 (for 403 ownership) |
| 8 | 1 | `POST` | `/api/auth/login` | 200 | 519ms | 2/2 | Login Temp User 1 (JWT refreshed) |
| 9 | 1 | `GET` | `/api/auth/me` | 200 | 47ms | 2/2 | Get Current Authenticated User |
| 10 | 1 | `POST` | `/api/auth/register` | 409 | 31ms | 2/2 | Negative – Duplicate Email |
| 11 | 1 | `POST` | `/api/auth/register` | 422 | 47ms | 2/2 | Negative – Invalid Registration Data |
| 12 | 1 | `POST` | `/api/auth/login` | 401 | 489ms | 2/2 | Negative – Invalid Login Credentials |
| 13 | 1 | `GET` | `/api/auth/me` | 401 | 28ms | 2/2 | Negative – Missing Auth Token |
| 14 | 1 | `GET` | `/api/auth/me` | 401 | 27ms | 2/2 | Negative – Invalid Token |
| 15 | 1 | `GET` | `/api/users/me` | 200 | 42ms | 2/2 | Get My Profile |
| 16 | 1 | `PUT` | `/api/users/me` | 200 | 44ms | 2/2 | Update My Profile |
| 17 | 1 | `GET` | `/api/users/me` | 401 | 21ms | 1/1 | Negative – Unauthorized Profile Access |
| 18 | 1 | `POST` | `/api/uploads/room-image` | 201 | 184ms | 2/2 | Upload Room Image – PNG |
| 19 | 1 | `POST` | `/api/uploads/room-image` | 201 | 51ms | 2/2 | Upload Room Image – JPEG |
| 20 | 1 | `POST` | `/api/uploads/room-image` | 201 | 206ms | 2/2 | Upload Room Image – WEBP |
| 21 | 1 | `GET` | `/api/uploads` | 200 | 45ms | 2/2 | List My Uploaded Images |
| 22 | 1 | `GET` | `/api/uploads/{image_id}` | 200 | 33ms | 2/2 | Get Uploaded Image Metadata |
| 23 | 1 | `POST` | `/api/uploads/room-image` | 422 | 41ms | 1/1 | Negative – Missing File Upload |
| 24 | 1 | `POST` | `/api/uploads/room-image` | 400 | 48ms | 2/2 | Negative – Unsupported File Type (`.txt`) |
| 25 | 1 | `POST` | `/api/uploads/room-image` | 413 | 304ms | 2/2 | Negative – Oversized File (>10 MB) |
| 26 | 1 | `POST` | `/api/uploads/room-image` | 401 | 30ms | 1/1 | Negative – Unauthorized Upload |
| 27 | 1 | `GET` | `/api/uploads/{image_id}` | 403 | 43ms | 2/2 | Negative – Cross-User Image Ownership |
| 28 | 1 | `POST` | `/api/analysis/room` | 503 | 44ms | 2/2 | Room Analysis (`GROQ_API_KEY_MISSING`) |
| 29 | 1 | `POST` | `/api/analysis/room` | 400 | 29ms | 2/2 | Negative – Invalid Image ID Format |
| 30 | 1 | `POST` | `/api/analysis/room` | 404 | 25ms | 2/2 | Negative – Non-existent Image ID |
| 31 | 1 | `POST` | `/api/design/recommendations` | 503 | 55ms | 2/2 | Recommendations (`GROQ_API_KEY_MISSING`) |
| 32 | 1 | `POST` | `/api/design/recommendations` | 422 | 32ms | 2/2 | Negative – Missing Required Fields |
| 33 | 1 | `POST` | `/api/similarity/reindex` | 200 | 65ms | 2/2 | Rebuild Reference Index (empty dir handled) |
| 34 | 1 | `POST` | `/api/similarity/search` | 200 | 64ms | 3/3 | Similarity Search (`total_indexed: 0`) |
| 35 | 1 | `POST` | `/api/similarity/search` | 400 | 42ms | 1/1 | Negative – Invalid Image ID |
| 36 | 1 | `GET` | `/api/design/generate-image/status` | 200 | 36ms | 2/2 | Image Gen Provider Status (safe fields) |
| 37 | 1 | `POST` | `/api/design/generate-image` | 503 | 59ms | 2/2 | Generate Image (`IMAGE_GEN_NOT_CONFIGURED`) |
| 38 | 1 | `POST` | `/api/design/generate-image` | 422 | 83ms | 1/1 | Negative – Invalid Strength Parameter |
| 39 | 1 | `POST` | `/api/designs` | 201 | 42ms | 2/2 | Create / Save Design |
| 40 | 1 | `GET` | `/api/designs` | 200 | 31ms | 2/2 | Get All My Designs |
| 41 | 1 | `GET` | `/api/designs/{design_id}` | 200 | 31ms | 2/2 | Get Design By ID |
| 42 | 1 | `PUT` | `/api/designs/{design_id}` | 200 | 52ms | 2/2 | Update Design |
| 43 | 1 | `GET` | `/api/designs/not-a-valid-object-id` | 400 | 35ms | 2/2 | Negative – Invalid Design ID Format |
| 44 | 1 | `GET` | `/api/designs` | 401 | 27ms | 1/1 | Negative – Unauthorized Design Access |
| 45 | 1 | `GET` | `/api/designs/{design_id}` | 403 | 33ms | 2/2 | Negative – Cross-User Design Ownership |
| 46 | 2 | `DELETE` | `/api/designs/{design_id}` | 204 | 59ms | 1/1 | Delete Design |
| 47 | 2 | `GET` | `/api/designs/{design_id}` | 404 | 45ms | 2/2 | Negative – Get Design After Deletion |
| 48 | 2 | `POST` | `/api/auth/logout` | 200 | 48ms | 2/2 | Logout Temp User 1 (JWT revoked) |
| 49 | 2 | `GET` | `/api/auth/me` | 401 | 31ms | 2/2 | Negative – Revoked Token After Logout |
| 50 | 2 | `POST` | `/api/auth/logout` | 200 | 70ms | 2/2 | Logout Temp User 2 (cleanup) |

---

## 4. Direct MongoDB Persistence & Security Verification (`interia_ai`)

### Mid-Run Check (After Phase 1, Before Delete & Logout)
- `users`: 2 temporary user documents confirmed in MongoDB
  - Passwords stored as bcrypt hashes (`$2b$` prefix, never plaintext)
  - `verify_password(...)` returned `True` for both accounts
  - User 1 profile update (`full_name: "Postman Tester Updated"`) persisted in MongoDB
- `uploaded_images`: 3 metadata records confirmed (`image/jpeg`, `image/png`, `image/webp`)
  - All 3 corresponding physical image files verified on disk in `C:\Interia\backend\uploads\`
- `designs`: 1 design document confirmed with updated `project_name` (`"Postman Living Room Redesign v2"`) and `notes`
- `revoked_tokens`: 0 records prior to logout

### Post-Run Check (After Phase 2 Delete & Logout)
- `designs`: 0 records remaining for Temp User 1 (deletion confirmed)
- `revoked_tokens`: 2 revocation records persisted (`jti`, `revoked_at`, and TTL `expires_at` confirmed for both temp users)
- Subsequent `GET /api/auth/me` with revoked token returned `401 TOKEN_REVOKED`

---

## 5. Clear Distinction: Live vs Mocked vs Credential-Blocked Tests

| Feature / Endpoint | Live Server Result | `pytest` Result | Notes |
|---|---|---|---|
| **Health, Docs Disabled, Auth, Users, Uploads, Designs, MongoDB** | **Live PASSED** (against running FastAPI + MongoDB `interia_ai`) | **Live MongoDB PASSED** (isolated temp DBs) | Full end-to-end verified |
| **Groq Vision (`POST /api/analysis/room`)** | **Blocked by missing `GROQ_API_KEY`** → returned `503 GROQ_API_KEY_MISSING` (no fake data) | Mocked success + invalid JSON + missing-key `503` PASSED | Live AI call **not executed** |
| **Groq LLM (`POST /api/design/recommendations`)** | **Blocked by missing `GROQ_API_KEY`** → returned `503 GROQ_API_KEY_MISSING` (no fake data) | Mocked success + validation + missing-key `503` PASSED | Live AI call **not executed** |
| **CLIP + FAISS (`POST /api/similarity/reindex`, `/search`)** | **Live empty-library path PASSED** (`total_indexed: 0`, `results: []`) | Real FAISS index with deterministic mock embedder PASSED | No reference images in `backend/reference_images/`; **live CLIP model inference was not executed** |
| **Image-to-Image (`POST /api/design/generate-image`)** | **Blocked by missing `STABILITY_API_KEY`** → returned `503 IMAGE_GEN_NOT_CONFIGURED` (no fake images) | Mocked Stability AI save + missing-key `503` PASSED | Live image generation **not executed** (Groq is never used for image generation) |

---

## 6. `pytest` Verification Summary

Command: `C:\Interia\backend\.venv\Scripts\pytest.exe -v`  
Result: **`28 passed in 15.48s`** (0 failures, 0 warnings).

---

## 7. Cleanup Confirmation

Removed only records and files created during this testing session:
- `users`: 2 deleted → **0 remaining**
- `uploaded_images`: 3 deleted (3 disk files removed from `backend/uploads/`) → **0 remaining**
- `designs`: 0 remaining (already deleted in Phase 2)
- `revoked_tokens`: 2 deleted → **0 remaining**
- Empty `backend/faiss_index/manifest.json` removed
- Temporary scratch media & runner directory deleted
