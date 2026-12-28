"""Prometheus metrics registry and helpers for Interia AI monitoring.

Covers:
1. API Requests          -> interia_http_requests_total
2. Response Time         -> interia_http_request_duration_seconds
3. Error Rate            -> derived from interia_http_requests_total (4xx/5xx ratio)
4. CPU Usage             -> interia_cpu_percent (+ process_cpu_seconds_total on Linux)
5. Memory Usage          -> interia_memory_bytes (+ process_resident_memory_bytes on Linux)
6. RAG / Retrieval       -> interia_retrieval_duration_seconds,
                            interia_retrieval_requests_total,
                            interia_retrieval_top_score,
                            interia_retrieval_results_count,
                            interia_retrieval_indexed_items
7. LLM API Usage         -> interia_llm_requests_total,
                            interia_llm_tokens_total,
                            interia_llm_duration_seconds,
                            interia_llm_cost_usd_total
"""

import os
from typing import Dict, Optional, Tuple

from prometheus_client import Counter, Gauge, Histogram

try:
    import psutil

    _PROCESS: Optional["psutil.Process"] = psutil.Process(os.getpid())
    # Prime cpu_percent so the first real scrape returns a meaningful reading.
    _PROCESS.cpu_percent(interval=None)
except Exception:  # pragma: no cover - optional fallback if psutil unavailable
    _PROCESS = None


# ---------------------------------------------------------------------------
# HTTP / API Metrics (Requests, Response Time, Error Rate)
# ---------------------------------------------------------------------------
HTTP_REQUESTS_TOTAL = Counter(
    "interia_http_requests_total",
    "Total HTTP API requests handled by Interia backend.",
    ["method", "path", "status"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "interia_http_request_duration_seconds",
    "HTTP API request duration in seconds.",
    ["method", "path"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0),
)

HTTP_REQUESTS_IN_PROGRESS = Gauge(
    "interia_http_requests_in_progress",
    "Number of HTTP API requests currently in progress.",
)

ACTIVE_USERS = Gauge(
    "interia_active_users",
    "Real-time active browser sessions seen within the last 45 seconds.",
)


# ---------------------------------------------------------------------------
# Process Resource Metrics (CPU & Memory — cross-platform Windows + Linux)
# ---------------------------------------------------------------------------
PROCESS_CPU_PERCENT = Gauge(
    "interia_cpu_percent",
    "Backend process CPU utilization percentage.",
)

PROCESS_MEMORY_BYTES = Gauge(
    "interia_memory_bytes",
    "Backend process resident set size (RSS) memory in bytes.",
)


# ---------------------------------------------------------------------------
# RAG / Retrieval Metrics (CLIP + FAISS Similarity Search)
# ---------------------------------------------------------------------------
RETRIEVAL_REQUESTS_TOTAL = Counter(
    "interia_retrieval_requests_total",
    "Total CLIP+FAISS similarity retrieval requests.",
    ["status"],  # hit | empty | error
)

RETRIEVAL_DURATION_SECONDS = Histogram(
    "interia_retrieval_duration_seconds",
    "CLIP+FAISS retrieval latency in seconds.",
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

RETRIEVAL_TOP_SCORE = Gauge(
    "interia_retrieval_top_score",
    "Top cosine similarity score returned by the most recent FAISS search.",
)

RETRIEVAL_TOP_SCORE_HISTOGRAM = Histogram(
    "interia_retrieval_top_score_distribution",
    "Distribution of top cosine similarity scores across FAISS searches.",
    buckets=(0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)

RETRIEVAL_RESULTS_COUNT = Histogram(
    "interia_retrieval_results_count",
    "Number of reference matches returned per FAISS search.",
    buckets=(0, 1, 2, 3, 5, 10, 20),
)

RETRIEVAL_INDEXED_ITEMS = Gauge(
    "interia_retrieval_indexed_items",
    "Total number of reference images currently indexed in FAISS.",
)


# ---------------------------------------------------------------------------
# LLM API Usage Metrics (Groq LLM, Groq Vision, Gemini)
# ---------------------------------------------------------------------------
LLM_REQUESTS_TOTAL = Counter(
    "interia_llm_requests_total",
    "Total LLM/Vision API calls.",
    ["provider", "model", "operation", "status"],
)

LLM_DURATION_SECONDS = Histogram(
    "interia_llm_duration_seconds",
    "LLM/Vision API call latency in seconds.",
    ["provider", "model", "operation"],
    buckets=(0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 20.0, 30.0, 60.0),
)

LLM_TOKENS_TOTAL = Counter(
    "interia_llm_tokens_total",
    "Total LLM/Vision tokens consumed.",
    ["provider", "model", "operation", "token_type"],  # prompt | completion
)

LLM_COST_USD_TOTAL = Counter(
    "interia_llm_cost_usd_total",
    "Estimated LLM/Vision API cost in USD based on configured per-1M-token rates.",
    ["provider", "model", "operation"],
)

# Indicative USD pricing per 1M tokens: (input_per_1m, output_per_1m).
# Update these rates if your provider changes pricing or you move off free tier.
MODEL_PRICING_USD_PER_1M: Dict[str, Tuple[float, float]] = {
    "openai/gpt-oss-120b": (0.15, 0.60),
    "qwen/qwen3.8-27b": (0.20, 0.60),
    "gemini-3.5-flash-lite": (0.075, 0.30),
}


def update_process_metrics() -> None:
    """Refresh cross-platform CPU and RSS memory gauges before each scrape."""
    if _PROCESS is None:
        return
    try:
        PROCESS_CPU_PERCENT.set(round(_PROCESS.cpu_percent(interval=None), 2))
        PROCESS_MEMORY_BYTES.set(float(_PROCESS.memory_info().rss))
    except Exception:
        pass


def estimate_llm_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Estimate USD cost for a single LLM call using indicative per-1M-token rates."""
    in_rate, out_rate = MODEL_PRICING_USD_PER_1M.get(model, (0.0, 0.0))
    return ((prompt_tokens * in_rate) + (completion_tokens * out_rate)) / 1_000_000.0


def record_llm_usage(
    provider: str,
    model: str,
    operation: str,
    status: str,
    duration_seconds: float,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
) -> None:
    """Record count, latency, token usage, and estimated cost for an LLM/Vision call."""
    LLM_REQUESTS_TOTAL.labels(
        provider=provider,
        model=model,
        operation=operation,
        status=status,
    ).inc()
    LLM_DURATION_SECONDS.labels(
        provider=provider,
        model=model,
        operation=operation,
    ).observe(max(0.0, duration_seconds))

    prompt_count = max(0, int(prompt_tokens or 0))
    completion_count = max(0, int(completion_tokens or 0))
    if prompt_count:
        LLM_TOKENS_TOTAL.labels(
            provider=provider,
            model=model,
            operation=operation,
            token_type="prompt",
        ).inc(prompt_count)
    if completion_count:
        LLM_TOKENS_TOTAL.labels(
            provider=provider,
            model=model,
            operation=operation,
            token_type="completion",
        ).inc(completion_count)

    cost = estimate_llm_cost_usd(model, prompt_count, completion_count)
    if cost > 0:
        LLM_COST_USD_TOTAL.labels(
            provider=provider,
            model=model,
            operation=operation,
        ).inc(cost)


def record_retrieval_metrics(
    duration_seconds: float,
    status: str,
    result_count: int = 0,
    top_score: Optional[float] = None,
    total_indexed: Optional[int] = None,
) -> None:
    """Record latency, match count, and similarity quality for a FAISS retrieval."""
    RETRIEVAL_REQUESTS_TOTAL.labels(status=status).inc()
    RETRIEVAL_DURATION_SECONDS.observe(max(0.0, duration_seconds))
    RETRIEVAL_RESULTS_COUNT.observe(max(0, int(result_count)))
    if total_indexed is not None:
        RETRIEVAL_INDEXED_ITEMS.set(max(0, int(total_indexed)))
    if top_score is not None:
        clamped = max(0.0, min(1.0, float(top_score)))
        RETRIEVAL_TOP_SCORE.set(clamped)
        RETRIEVAL_TOP_SCORE_HISTOGRAM.observe(clamped)
    elif status == "empty":
        RETRIEVAL_TOP_SCORE.set(0.0)
