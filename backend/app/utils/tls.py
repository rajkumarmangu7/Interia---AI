"""Idempotent, thread-safe OS root CA store injection (never disables TLS verification)."""

import threading

_LOCK = threading.Lock()
_INJECTED = False


def inject_system_truststore() -> None:
    """Inject Windows/OS root CA store via truststore at most once per process."""
    global _INJECTED
    if _INJECTED:
        return
    with _LOCK:
        if _INJECTED:
            return
        try:
            import truststore

            truststore.inject_into_ssl()
        except Exception:
            pass
        _INJECTED = True
