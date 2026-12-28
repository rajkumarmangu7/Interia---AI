# Interia AI – Grafana & Prometheus Monitoring

This folder configures Prometheus + Grafana to monitor all 7 required Gen AI parameters for the Interia AI FastAPI backend.

## Monitored Parameters

| Parameter | Prometheus Metric(s) | Source in Code |
| :--- | :--- | :--- |
| **API Requests** | `interia_http_requests_total` | `backend/app/main.py` HTTP middleware |
| **Response Time** | `interia_http_request_duration_seconds` | `backend/app/main.py` HTTP middleware |
| **Error Rate** | 4xx/5xx ratio of `interia_http_requests_total` | `backend/app/main.py` HTTP middleware |
| **CPU Usage** | `interia_cpu_percent` (+ `process_cpu_seconds_total` on Linux) | `backend/app/utils/metrics.py` (`psutil`) |
| **Memory Usage** | `interia_memory_bytes` (+ `process_resident_memory_bytes` on Linux) | `backend/app/utils/metrics.py` (`psutil`) |
| **RAG Performance** | `interia_retrieval_duration_seconds`, `interia_retrieval_top_score`, `interia_retrieval_requests_total`, `interia_retrieval_results_count`, `interia_retrieval_indexed_items` | `backend/app/services/faiss_service.py` |
| **LLM API Usage** | `interia_llm_requests_total`, `interia_llm_tokens_total`, `interia_llm_duration_seconds`, `interia_llm_cost_usd_total` | `groq_llm_service.py`, `groq_vision_service.py`, `gemini_pricing_service.py` |

> **Note:** Indicative USD per-1M-token pricing is configured in `MODEL_PRICING_USD_PER_1M` inside `backend/app/utils/metrics.py`. Adjust rates if your provider pricing changes.

---

## Option 1: Run Locally with Docker (Recommended for Demo)

1. **Install updated backend dependencies and start FastAPI:**
   ```powershell
   cd C:\Interia\backend
   .\.venv\Scripts\pip install -r requirements.txt
   .\.venv\Scripts\uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
   Verify metrics are exposed at `http://localhost:8000/metrics`.

2. **Start Prometheus + Grafana:**
   ```powershell
   cd C:\Interia\monitoring
   docker compose up -d
   ```

3. **Open the tools:**
   - **Prometheus:** `http://localhost:9090` (check **Status → Targets** shows `interia-backend` as `UP`)
   - **Grafana:** `http://localhost:3000` (login: `admin` / `admin`)
   - The **Interia AI – Gen AI Monitoring Dashboard** is auto-provisioned under **Dashboards → Interia AI**.

4. **Generate sample traffic** using `postman/Interia_AI_Backend.postman_collection.json` (include a few invalid requests so Error Rate shows data, plus room analysis, recommendations, and similarity search).

---

## Option 2: Run Without Docker (Windows Binaries or Grafana Cloud)

- **Windows binaries:** Download Prometheus and Grafana for Windows. In `monitoring/prometheus.yml`, change `host.docker.internal:8000` to `localhost:8000`, run Prometheus with `--config.file=prometheus.yml`, open Grafana (`localhost:3000`), add Prometheus (`http://localhost:9090`) as a data source with UID `prometheus`, and import `monitoring/grafana/dashboards/interia-ai-monitoring.json`.
- **Render production backend:** Set `METRICS_AUTH_TOKEN` in Render environment variables so `/metrics` requires `Authorization: Bearer <token>`. Use `monitoring/prometheus.render.yml` as a template for Prometheus or Grafana Cloud scraping. Note that Render Free Tier sleeps after ~15 minutes of inactivity, which causes temporary scrape gaps and cold-start latency spikes.
