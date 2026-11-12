"""Langfuse-backed observability for the driver appeal AI agent.

Initializes a Langfuse client from environment variables (loaded by
``backend.config`` via python-dotenv; this module never reads ``.env``
directly) and exposes:

* :func:`init_langfuse` — called once at application startup.
* :func:`observe` — decorator that wraps any agent/LLM function in a Langfuse
  span (no-op when Langfuse is disabled or credentials are missing).
* :func:`get_langfuse` / :func:`flush` — client access and shutdown flush.

Environment variables (set in ``.env``; read via pydantic-settings, never by
opening ``.env`` here):

    LANGFUSE_PUBLIC_KEY   — Langfuse public key
    LANGFUSE_SECRET_KEY   — Langfuse secret key
    LANGFUSE_HOST         — base URL, defaults to https://jp.cloud.langfuse.com
    LANGFUSE_ENABLED      — "true" to switch tracing on

Example::

    from backend.tracing import observe

    @observe(as_type="generation", name="judge.evaluate")
    def evaluate(request):
        ...
"""

from __future__ import annotations

import logging
import os
from typing import Any, Callable, Optional

from langfuse import Langfuse, observe as _langfuse_observe

from backend.config import get_settings

logger = logging.getLogger(__name__)

_langfuse: Optional[Langfuse] = None
# _initialized tracks whether we have *attempted* initialization. It is only
# set to True after a successful init, so a failed early attempt (e.g. during
# module import before startup) does not permanently disable tracing.
_initialized = False


def init_langfuse() -> Optional[Langfuse]:
    """Initialize the Langfuse client once.

    Safe to call multiple times. Returns the client when enabled and
    credentials are present, otherwise ``None`` (tracing silently disabled).
    """
    global _langfuse, _initialized
    if _langfuse is not None:
        return _langfuse

    settings = get_settings()
    public_key = (
        settings.langfuse_public_key
        or os.environ.get("LANGFUSE_PUBLIC_KEY", "")
    )
    secret_key = (
        settings.langfuse_secret_key
        or os.environ.get("LANGFUSE_SECRET_KEY", "")
    )
    host = (
        settings.langfuse_host
        or os.environ.get("LANGFUSE_HOST", "https://jp.cloud.langfuse.com")
    )

    if not settings.langfuse_enabled:
        logger.debug("Langfuse tracing disabled by settings (LANGFUSE_ENABLED).")
        _initialized = True
        return None

    if not public_key or not secret_key:
        logger.warning(
            "Langfuse enabled but LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY "
            "are missing; tracing disabled."
        )
        _initialized = True
        return None

    try:
        _langfuse = Langfuse(
            public_key=public_key,
            secret_key=secret_key,
            host=host,
            environment=settings.app_env,
            release=None,
            tracing_enabled=True,
        )
        ok = _langfuse.auth_check()
        if not ok:
            logger.warning("Langfuse auth check failed; tracing disabled.")
            _langfuse = None
            _initialized = True
        else:
            _initialized = True
            logger.info(
                "Langfuse tracing initialized (host=%s, env=%s)",
                host,
                settings.app_env,
            )
    except Exception as exc:  # noqa: BLE001 — tracing must never break the app
        logger.warning("Failed to initialize Langfuse client: %s", exc)
        _langfuse = None
        _initialized = True
    return _langfuse


def get_langfuse() -> Optional[Langfuse]:
    """Return the Langfuse client, initializing lazily on first use."""
    global _langfuse, _initialized
    if _langfuse is None and not _initialized:
        init_langfuse()
    return _langfuse


def observe(
    func: Optional[Callable[..., Any]] = None,
    *,
    name: Optional[str] = None,
    as_type: Optional[str] = None,
    capture_input: bool = True,
    capture_output: bool = True,
) -> Any:
    """Decorator wrapping a function in a Langfuse span.

    Usage::

        @observe(name="judge.evaluate", as_type="generation")
        def evaluate(...): ...

        @observe()  # empty parens also works
        async def stream(...): ...

    When Langfuse is unavailable the decorated function is returned unchanged,
    so call sites never need to guard against a missing client.

    The client is resolved lazily at *call time* (not decoration time), so
    decorating a module before ``init_langfuse()`` has run is safe: the first
    call will trigger initialization.
    """

    def _wrap(f: Callable[..., Any]) -> Callable[..., Any]:

        def _wrapped(*args: Any, **kwargs: Any) -> Any:
            client = get_langfuse()
            if client is None:
                return f(*args, **kwargs)
            # Apply the real Langfuse observe decorator at call time so the
            # client is guaranteed to be initialized (or confirmed disabled).
            decorated = _langfuse_observe(
                func=f,
                name=name,
                as_type=as_type,
                capture_input=capture_input,
                capture_output=capture_output,
            )
            return decorated(*args, **kwargs)

        return _wrapped

    # Support both @observe and @observe(name="...").
    if func is not None:
        return _wrap(func)
    return _wrap


def flush() -> None:
    """Flush pending Langfuse events (call at application shutdown)."""
    client = get_langfuse()
    if client is not None:
        try:
            client.flush()
        except Exception:  # noqa: BLE001
            pass


__all__ = ["init_langfuse", "get_langfuse", "observe", "flush"]
