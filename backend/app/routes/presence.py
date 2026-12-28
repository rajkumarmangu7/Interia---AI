"""Lightweight real-time active user presence endpoints (heartbeat + leave).

Tracks anonymous browser tab sessions in memory with a short TTL (45s), updates the
`interia_active_users` Prometheus gauge for Grafana, and returns the exact live count
to display in the frontend. Runs with zero DB overhead on Render's single uvicorn worker.
"""

import threading
import time
from typing import Dict

from fastapi import APIRouter, Response, status
from pydantic import BaseModel, Field

from app.utils.metrics import ACTIVE_USERS

router = APIRouter(prefix="/presence", tags=["Monitoring"])

ACTIVE_USER_TTL_SECONDS = 45.0
MAX_TRACKED_SESSIONS = 10_000

_lock = threading.Lock()
_active_sessions: Dict[str, float] = {}


class PresencePayload(BaseModel):
    client_id: str = Field(..., min_length=8, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")


def _prune_expired_locked(now: float) -> None:
    cutoff = now - ACTIVE_USER_TTL_SECONDS
    expired = [cid for cid, seen_at in _active_sessions.items() if seen_at < cutoff]
    for cid in expired:
        del _active_sessions[cid]


def refresh_active_users_gauge() -> int:
    """Prune expired sessions, sync Prometheus gauge, and return active user count."""
    now = time.monotonic()
    with _lock:
        _prune_expired_locked(now)
        count = len(_active_sessions)
    ACTIVE_USERS.set(count)
    return count


def reset_presence_state_for_tests() -> None:
    """Clear tracked sessions (used by unit tests)."""
    with _lock:
        _active_sessions.clear()
    ACTIVE_USERS.set(0)


@router.post("/ping")
def ping_presence(payload: PresencePayload) -> dict:
    """Register or refresh an active browser session and return the live count."""
    now = time.monotonic()
    with _lock:
        _prune_expired_locked(now)
        if payload.client_id in _active_sessions or len(_active_sessions) < MAX_TRACKED_SESSIONS:
            _active_sessions[payload.client_id] = now
        count = len(_active_sessions)
    ACTIVE_USERS.set(count)
    return {"active_users": count, "ttl_seconds": int(ACTIVE_USER_TTL_SECONDS)}


@router.post("/leave", status_code=status.HTTP_204_NO_CONTENT)
def leave_presence(payload: PresencePayload) -> Response:
    """Remove a browser session immediately when the user closes the tab."""
    now = time.monotonic()
    with _lock:
        _active_sessions.pop(payload.client_id, None)
        _prune_expired_locked(now)
        count = len(_active_sessions)
    ACTIVE_USERS.set(count)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/count")
def get_active_user_count() -> dict:
    """Return the current number of active browser sessions."""
    return {"active_users": refresh_active_users_gauge()}
