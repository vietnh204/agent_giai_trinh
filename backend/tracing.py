"""Langfuse-backed observability for the driver appeal AI agent.

Initializes a Langfuse client from environment variables (loaded by
``backend.config`` via python-dotenv; this module never reads ``.env``
directly) and exposes:

* :func:`init_langfuse` — called once at application startup.
* :func:`get_langfuse` / :func:`flush` — client access and shutdown flush.
* :func:`observe` — decorator that wraps any agent/LLM function in a Langfuse
  span (no-op when Langfuse is disabled or credentials are missing).
* :func:`trace_workflow` — create a top-level trace for a case workflow.
* :func:`log_db_access` — log a database table read/write event.
* :func:`log_tool_usage` — log a tool/tool-call event (OCR, RAG, judge, baseline).
* :func:`log_document_access` — log a document/policy file read event.

Environment variables (set in ``.env``; read via pydantic-settings, never by
opening ``.env`` here):

    LANGFUSE_PUBLIC_KEY   — Langfuse public key
    LANGFUSE_SECRET_KEY   — Langfuse secret key
    LANGFUSE_HOST         — base URL, defaults to https://jp.cloud.langfuse.com
    LANGFUSE_ENABLED      — "true" to switch tracing on

Example::

    from backend.tracing import observe, trace_workflow, log_db_access

    @observe(name="judge.evaluate")
    def evaluate(request):
        ...

    trace = trace_workflow(case_id="DEMO_C001", name="case.analysis")
    log_db_access(trace, table="cases", operation="SELECT", record_id="DEMO_C001")
    log_tool_usage(trace, tool="baseline.assess_case", input={...}, output={...})
"""

from __future__ import annotations

import logging
import os
from typing import Any, Callable, Optional

from langfuse import Langfuse, observe as _langfuse_observe, propagate_attributes

from backend.config import get_settings

logger = logging.getLogger(__name__)

_langfuse: Optional[Langfuse] = None
# _initialized tracks whether we have *attempted* initialization. It is only
# set to True after a successful init, so a failed early attempt (e.g. during
# module import before startup) does not permanently disable tracing.
_initialized = False


def _sanitize_metadata(
    metadata: Optional[dict[str, Any]],
) -> Optional[dict[str, str]]:
    """Coerce metadata values to strings and truncate to 200 chars per v4 rules.

    Langfuse v4 requires ``metadata`` to be ``dict[str, str]`` with each value
    limited to 200 characters. Non-string values are coerced to strings;
    values exceeding the limit are dropped with a warning.
    """
    if metadata is None:
        return None
    sanitized: dict[str, str] = {}
    for key, value in metadata.items():
        if not isinstance(value, str):
            value = str(value)
        if len(value) > 200:
            logger.debug(
                "Langfuse metadata value for %s truncated to 200 chars", key
            )
            value = value[:200]
        sanitized[str(key)] = value
    return sanitized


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
        def evaluate(request): ...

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


def trace_workflow(
    case_id: str,
    name: str,
    *,
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
    metadata: Optional[dict[str, Any]] = None,
) -> Any:
    """Create a top-level Langfuse trace for a case workflow.

    Returns a LangfuseSpan object (or a no-op stub if Langfuse is disabled).
    The span groups all spans/events for a single case processing run.
    Use ``span.create_event(...)`` to add events to this trace.

    Args:
        case_id: The case identifier.
        name: Human-readable trace name (e.g. "case.analysis", "chat.query").
        session_id: Optional session ID for grouping related traces.
        user_id: Optional user ID (driver_ref or reviewer_ref).
        metadata: Additional metadata to attach to the trace.

    Returns:
        A LangfuseSpan object with ``create_event()`` and ``start_span()``
        methods, or a no-op stub when Langfuse is disabled.
    """
    client = get_langfuse()
    if client is None:
        return _NoOpTrace()

    # Sanitize metadata per v4 rules (dict[str, str], values ≤ 200 chars)
    safe_metadata = _sanitize_metadata(metadata) or {}
    safe_metadata["case_id"] = str(case_id)
    safe_metadata["workflow"] = str(name)
    if session_id:
        safe_metadata["session_id"] = str(session_id)[:200]
    if user_id:
        safe_metadata["user_id"] = str(user_id)[:200]

    span = client.start_observation(
        name=name,
        as_type="span",
        metadata=safe_metadata,
    )
    return span


class _NoOpTrace:
    """No-op stub that mimics the Langfuse span API when tracing is off."""

    def start_observation(self, *args: Any, **kwargs: Any) -> "_NoOpSpan":
        return _NoOpSpan()

    def create_event(self, *args: Any, **kwargs: Any) -> None:
        pass

    def update(self, *args: Any, **kwargs: Any) -> None:
        pass

    def end(self, *args: Any, **kwargs: Any) -> None:
        pass


class _NoOpSpan:
    """No-op stub that mimics the Langfuse span API when tracing is off."""

    def create_event(self, *args: Any, **kwargs: Any) -> None:
        pass

    def update(self, *args: Any, **kwargs: Any) -> None:
        pass

    def end(self, *args: Any, **kwargs: Any) -> None:
        pass


def log_db_access(
    trace_or_span: Any,
    *,
    table: str,
    operation: str,
    record_id: Optional[str] = None,
    details: Optional[dict[str, Any]] = None,
) -> None:
    """Log a database table access event to Langfuse.

    Args:
        trace_or_span: A Langfuse trace/span object (or _NoOpTrace/_NoOpSpan).
        table: Database table name (e.g. "cases", "evidences_ocr", "tickets").
        operation: Operation type (e.g. "SELECT", "INSERT", "UPDATE", "DELETE").
        record_id: Optional primary key of the affected record.
        details: Additional details (e.g. columns read, filter conditions).
    """
    client = get_langfuse()
    if client is None:
        return

    event_metadata: dict[str, Any] = {
        "table": table,
        "operation": operation,
        "component": "database",
    }
    if record_id:
        event_metadata["record_id"] = record_id
    if details:
        event_metadata.update(details)

    try:
        trace_or_span.create_event(
            name=f"db.{table}.{operation.lower()}",
            input={"table": table, "operation": operation, "record_id": record_id},
            output={"status": "ok"},
            metadata=_sanitize_metadata(event_metadata),
        )
    except Exception:  # noqa: BLE001 — tracing must never break the app
        logger.debug("Failed to log DB access event to Langfuse", exc_info=True)


def log_tool_usage(
    trace_or_span: Any,
    *,
    tool: str,
    input: Optional[dict[str, Any]] = None,
    output: Optional[dict[str, Any]] = None,
    duration_ms: Optional[float] = None,
    status: str = "ok",
    error: Optional[str] = None,
) -> None:
    """Log a tool/tool-call event to Langfuse.

    Args:
        trace_or_span: A Langfuse trace or span object.
        tool: Tool name (e.g. "ocr.parse", "rag.retrieve", "judge.evaluate",
            "baseline.assess_case").
        input: Input parameters passed to the tool.
        output: Output/result from the tool.
        duration_ms: Execution duration in milliseconds.
        status: "ok" or "error".
        error: Error message if status is "error".
    """
    client = get_langfuse()
    if client is None:
        return

    event_metadata: dict[str, Any] = {
        "tool": tool,
        "component": "tool",
        "status": status,
    }
    if duration_ms is not None:
        event_metadata["duration_ms"] = duration_ms
    if error:
        event_metadata["error"] = error

    try:
        trace_or_span.create_event(
            name=f"tool.{tool}",
            input=input or {},
            output=output or {},
            metadata=_sanitize_metadata(event_metadata),
        )
    except Exception:  # noqa: BLE001 — tracing must never break the app
        logger.debug("Failed to log tool usage event to Langfuse", exc_info=True)


def log_document_access(
    trace_or_span: Any,
    *,
    document_path: str,
    document_type: str = "policy",
    record_id: Optional[str] = None,
    details: Optional[dict[str, Any]] = None,
) -> None:
    """Log a document/policy file access event to Langfuse.

    Args:
        trace_or_span: A Langfuse trace or span object.
        document_path: Path to the document file.
        document_type: Type of document (e.g. "policy", "case", "evidence").
        record_id: Optional identifier of the document record.
        details: Additional details (e.g. clauses matched, lines read).
    """
    client = get_langfuse()
    if client is None:
        return

    event_metadata: dict[str, Any] = {
        "document_path": document_path,
        "document_type": document_type,
        "component": "document",
    }
    if record_id:
        event_metadata["record_id"] = record_id
    if details:
        event_metadata.update(details)

    try:
        trace_or_span.create_event(
            name=f"document.{document_type}.read",
            input={"document_path": document_path, "record_id": record_id},
            output={"status": "ok"},
            metadata=_sanitize_metadata(event_metadata),
        )
    except Exception:  # noqa: BLE001 — tracing must never break the app
        logger.debug("Failed to log document access event to Langfuse", exc_info=True)


def flush() -> None:
    """Flush pending Langfuse events (call at application shutdown)."""
    client = get_langfuse()
    if client is not None:
        try:
            client.flush()
        except Exception:  # noqa: BLE001
            pass


__all__ = [
    "init_langfuse",
    "get_langfuse",
    "observe",
    "trace_workflow",
    "log_db_access",
    "log_tool_usage",
    "log_document_access",
    "flush",
    "propagate_attributes",
]
