"""Common LLM orchestration and fallback utilities for Chatbot RAG.

Provides unified priority-based provider routing (DeepSeek <-> NVIDIA NIM),
automatic error handling, rate-limit fallback (HTTP 429), SSL verification fallbacks,
and connection management.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import threading
from typing import Any, AsyncGenerator

try:
    from langfuse import get_client
except Exception:
    get_client = None

try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

import httpx

from backend.config import Settings

logger = logging.getLogger(__name__)

# Client HTTP dùng chung (keep-alive): tạo client mới mỗi lần gọi làm mỗi request tốn thêm TLS handshake (~1 s tới NIM).
# Gắn theo event loop; tạo lại nếu loop đổi, vì client của loop cũ sẽ lỗi.
_SHARED_CLIENTS: dict[bool, tuple[Any, httpx.AsyncClient]] = {}


def _shared_client(verify: bool) -> httpx.AsyncClient:
    loop = asyncio.get_running_loop()
    cached = _SHARED_CLIENTS.get(verify)
    if cached is None or cached[0] is not loop:
        client = httpx.AsyncClient(verify=verify)
        _SHARED_CLIENTS[verify] = (loop, client)
        return client
    return cached[1]


# Danh sách mã lỗi HTTP kích hoạt fallback sang provider tiếp theo ngay lập tức (bao gồm 429 Rate Limit)
IMMEDIATE_FALLBACK_HTTP_STATUS_CODES: set[int] = {
    429,  # Too Many Requests / Rate Limit -> Kích hoạt fallback ngay lập tức
    408,  # Request Timeout
    500,  # Internal Server Error
    502,  # Bad Gateway
    503,  # Service Unavailable
    504,  # Gateway Timeout
    400,  # Bad Request
    401,  # Unauthorized
    403,  # Forbidden
    404,  # Not Found / Model not available
}


def build_providers_priority(
    settings: Settings,
    nim_model: str,
    deepseek_model: str | None = None,
    nim_payload_extra: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Construct ordered list of LLM providers according to settings preference and keys."""
    ds_model = deepseek_model or settings.deepseek_model
    providers: list[dict[str, Any]] = []

    deepseek_config = {
        "provider": "DeepSeek",
        "url": f"{settings.deepseek_base_url}/chat/completions",
        "headers": {
            "Authorization": f"Bearer {settings.deepseek_api_key}",
            "Content-Type": "application/json",
        },
        "model": ds_model,
        "payload_extra": {},
    }

    nim_config = {
        "provider": "NVIDIA NIM",
        "url": f"{settings.nvidia_base_url}/v1/chat/completions",
        "headers": {
            "Authorization": f"Bearer {settings.nvidia_api_key}",
            "Content-Type": "application/json",
        },
        "model": nim_model,
        "payload_extra": nim_payload_extra or {},
    }

    if settings.llm_provider == "deepseek":
        if settings.deepseek_api_key:
            providers.append(deepseek_config)
        else:
            logger.warning(
                "DeepSeek provider được cấu hình nhưng thiếu DEEPSEEK_API_KEY. Tự động chuyển sang NVIDIA NIM."
            )

        if settings.nvidia_api_key:
            providers.append(nim_config)
        else:
            logger.debug("NVIDIA_API_KEY chưa cấu hình; phương án fallback NIM không khả dụng")
    else:
        # NVIDIA NIM is primary
        if settings.nvidia_api_key:
            providers.append(nim_config)
        else:
            logger.warning(
                "NVIDIA NIM provider được cấu hình nhưng thiếu NVIDIA_API_KEY. Tự động chuyển sang DeepSeek."
            )

        if settings.deepseek_api_key:
            providers.append(deepseek_config)
        else:
            logger.debug("DEEPSEEK_API_KEY chưa cấu hình; phương án fallback DeepSeek không khả dụng")

    return providers


async def call_chat_with_fallback(
    messages: list[dict[str, str]],
    settings: Settings,
    nim_model: str,
    deepseek_model: str | None = None,
    temperature: float = 0.2,
    max_tokens: int = 2048,
    extra_body: dict[str, Any] | None = None,
    timeout: float = 15.0,
    caller_label: str = "LLM",
) -> tuple[str, str]:
    """Call chat completions API trying primary provider first, falling back on error.

    Args:
        messages: Chat conversation history / prompts formatted for OpenAI-compatible API.
        settings: Application settings with API keys and URLs.
        nim_model: NIM model ID to use if calling NVIDIA NIM.
        deepseek_model: DeepSeek model name (defaults to settings.deepseek_model).
        temperature: Sampling temperature.
        max_tokens: Maximum completion tokens.
        extra_body: Extra parameters for NIM (e.g. {"top_p": 0.95}).
        timeout: Request timeout in seconds.
        caller_label: Label for log messages (e.g. 'Decomposer', 'Generator').

    Returns:
        tuple[content, model_used]

    Raises:
        RuntimeError: If all providers fail or no providers are configured.
    """
    providers_to_try = build_providers_priority(
        settings=settings,
        nim_model=nim_model,
        deepseek_model=deepseek_model,
        nim_payload_extra=extra_body,
    )

    if not providers_to_try:
        raise RuntimeError(f"[{caller_label}] Không có provider LLM nào khả dụng (thiếu cả DeepSeek và NVIDIA API keys).")

    last_error: Exception | None = None
    ssl_verify = getattr(settings, "ssl_verify", True)

    langfuse_client = None
    if get_client is not None:
        try:
            langfuse_client = get_client()
        except Exception:
            langfuse_client = None

    for p_idx, p_config in enumerate(providers_to_try):
        provider = p_config["provider"]
        url = p_config["url"]
        headers = p_config["headers"]
        model_name = p_config["model"]
        payload_extra = p_config.get("payload_extra", {})

        payload: dict[str, Any] = {
            "model": model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            **payload_extra,
        }

        gen_ctx = None
        if langfuse_client is not None:
            try:
                gen_ctx = langfuse_client.start_as_current_observation(
                    as_type="generation",
                    name=f"{caller_label} ({provider})",
                    model=model_name,
                    input=messages,
                    metadata={
                        "caller": caller_label,
                        "provider": provider,
                        "attempt": p_idx + 1,
                    },
                )
            except Exception:
                gen_ctx = None

        if gen_ctx is None:
            gen_ctx = contextlib.nullcontext()

        with gen_ctx as generation:
            try:
                logger.debug("[%s] Gọi provider: %s (model: %s)", caller_label, provider, model_name)
                # No silent verify=False retry: it would send the API key over unverified TLS. Use SSL_VERIFY to opt out.
                client = _shared_client(ssl_verify)
                resp = await client.post(url, headers=headers, json=payload, timeout=timeout)

                if resp is not None and resp.status_code == 200:
                    data = resp.json()
                    choices = data.get("choices", [])
                    if choices:
                        content = choices[0]["message"]["content"].strip()
                        if content:
                            used_model = data.get("model", model_name)
                            usage = data.get("usage", {})
                            if generation and hasattr(generation, "update"):
                                try:
                                    generation.update(
                                        output=content,
                                        model=used_model,
                                        usage_details={
                                            "input": usage.get("prompt_tokens", 0),
                                            "output": usage.get("completion_tokens", 0),
                                            "total": usage.get("total_tokens", 0),
                                        },
                                    )
                                except Exception:
                                    pass
                            if p_idx > 0:
                                logger.info(
                                    "✅ [%s] Fallback thành công sang %s (model: %s)",
                                    caller_label,
                                    provider,
                                    used_model,
                                )
                            return content, used_model

                    logger.warning(
                        "[%s] %s trả về 200 OK nhưng nội dung rỗng/thiếu choices: %s",
                        caller_label,
                        provider,
                        resp.text[:200],
                    )
                    if generation and hasattr(generation, "update"):
                        try:
                            generation.update(
                                level="WARNING",
                                status_message="200 OK nhưng nội dung rỗng hoặc thiếu choices",
                            )
                        except Exception:
                            pass
                elif resp is not None:
                    status_codes_to_check = set(getattr(settings, "llm_fallback_status_codes", [])) | IMMEDIATE_FALLBACK_HTTP_STATUS_CODES
                    err_status = f"HTTP {resp.status_code}: {resp.text[:200]}"
                    if resp.status_code == 429:
                        logger.warning(
                            "🚨 [%s] %s gặp mã lỗi HTTP 429 (Rate Limit / Quá tải). Kích hoạt fallback ngay lập tức!",
                            caller_label,
                            provider,
                        )
                    elif resp.status_code in status_codes_to_check:
                        logger.warning(
                            "⚠️ [%s] %s gặp mã lỗi HTTP %d nằm trong danh sách kích hoạt fallback: %s",
                            caller_label,
                            provider,
                            resp.status_code,
                            resp.text[:200],
                        )
                    else:
                        logger.warning(
                            "[%s] %s trả về HTTP %d: %s",
                            caller_label,
                            provider,
                            resp.status_code,
                            resp.text[:200],
                        )
                    if generation and hasattr(generation, "update"):
                        try:
                            generation.update(
                                level="ERROR",
                                status_message=err_status,
                            )
                        except Exception:
                            pass

            except Exception as exc:
                last_error = exc
                if generation and hasattr(generation, "update"):
                    try:
                        generation.update(
                            level="ERROR",
                            status_message=f"{type(exc).__name__}: {exc}",
                        )
                    except Exception:
                        pass
                next_provider = providers_to_try[p_idx + 1]["provider"] if p_idx + 1 < len(providers_to_try) else "Không còn (Hết danh sách)"
                # Định dạng tên lỗi rõ ràng thay vì chuỗi rỗng khi exc không có message text (e.g. ConnectTimeout)
                err_details = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
                logger.warning(
                    "❌ [%s] Lỗi khi gọi %s (%s). Tự động kích hoạt cơ chế fallback sang %s.",
                    caller_label,
                    provider,
                    err_details,
                    next_provider,
                )

    raise RuntimeError(
        f"[{caller_label}] Toàn bộ providers ({[p['provider'] for p in providers_to_try]}) đều thất bại: {last_error}"
    )


def _flush_langfuse_bg() -> None:
    """Gửi ngay batch Langfuse đang chờ thay vì đợi 5s; flush() chặn nên chạy ở thread riêng để không khóa event loop."""
    def _run() -> None:
        try:
            get_client().flush()
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True).start()


async def stream_chat_with_fallback(
    messages: list[dict[str, str]],
    settings: Settings,
    nim_model: str,
    deepseek_model: str | None = None,
    temperature: float = 0.2,
    max_tokens: int = 2048,
    extra_body: dict[str, Any] | None = None,
    timeout: float = 45.0,
    caller_label: str = "LLM",
) -> AsyncGenerator[str, None]:
    """Stream chat completion tokens trying primary provider first, falling back on error.

    Args:
        messages: Chat conversation history / prompts formatted for OpenAI-compatible API.
        settings: Application settings with API keys and URLs.
        nim_model: NIM model ID to use if calling NVIDIA NIM.
        deepseek_model: DeepSeek model name (defaults to settings.deepseek_model).
        temperature: Sampling temperature.
        max_tokens: Maximum completion tokens.
        extra_body: Extra parameters for NIM (e.g. {"top_p": 0.95}).
        timeout: Request timeout in seconds.
        caller_label: Label for log messages.

    Yields:
        Individual content token strings as they are generated by the model.

    Raises:
        RuntimeError: If all providers fail or no providers are configured.
    """
    providers_to_try = build_providers_priority(
        settings=settings,
        nim_model=nim_model,
        deepseek_model=deepseek_model,
        nim_payload_extra=extra_body,
    )

    if not providers_to_try:
        raise RuntimeError(f"[{caller_label}] Không có provider LLM nào khả dụng (thiếu cả DeepSeek và NVIDIA API keys).")

    last_error: Exception | None = None
    ssl_verify = getattr(settings, "ssl_verify", True)
    status_codes_to_check = set(getattr(settings, "llm_fallback_status_codes", [])) | IMMEDIATE_FALLBACK_HTTP_STATUS_CODES

    for p_idx, p_config in enumerate(providers_to_try):
        provider = p_config["provider"]
        url = p_config["url"]
        headers = dict(p_config["headers"])
        headers["Accept"] = "text/event-stream"
        model_name = p_config["model"]
        payload_extra = p_config.get("payload_extra", {})

        payload: dict[str, Any] = {
            "model": model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
            **payload_extra,
        }

        yielded_any = False

        # Non-current observation: safe to hold open across `yield` (no OTel context detach issues).
        generation = None
        out_parts: list[str] = []
        if get_client is not None:
            try:
                generation = get_client().start_observation(
                    as_type="generation",
                    name=f"{caller_label} ({provider})",
                    model=model_name,
                    input=messages,
                    metadata={"caller": caller_label, "provider": provider, "attempt": p_idx + 1, "stream": True},
                )
            except Exception:
                generation = None

        def _end_gen(**kw: Any) -> None:
            if generation is not None:
                try:
                    generation.update(output="".join(out_parts), **kw)
                    generation.end()
                except Exception:
                    pass
                _flush_langfuse_bg()

        try:
            logger.debug("[%s] Bắt đầu stream provider: %s (model: %s)", caller_label, provider, model_name)

            async def _stream_response(client: httpx.AsyncClient) -> AsyncGenerator[str, None]:
                nonlocal yielded_any
                async with client.stream("POST", url, headers=headers, json=payload, timeout=timeout) as resp:
                    if resp.status_code != 200:
                        err_body = await resp.aread()
                        err_text = err_body.decode("utf-8", errors="replace")[:250]
                        if resp.status_code == 429:
                            logger.warning(
                                "🚨 [%s] %s gặp mã lỗi HTTP 429 (Rate Limit / Quá tải). Kích hoạt fallback!",
                                caller_label,
                                provider,
                            )
                        elif resp.status_code in status_codes_to_check:
                            logger.warning(
                                "⚠️ [%s] %s gặp mã lỗi HTTP %d nằm trong fallback list: %s",
                                caller_label,
                                provider,
                                resp.status_code,
                                err_text,
                            )
                        else:
                            logger.warning(
                                "[%s] %s trả về HTTP %d: %s",
                                caller_label,
                                provider,
                                resp.status_code,
                                err_text,
                            )
                        raise httpx.HTTPStatusError(
                            message=f"HTTP {resp.status_code}: {err_text}",
                            request=resp.request,
                            response=resp,
                        )

                    async for line in resp.aiter_lines():
                        line = line.strip()
                        if not line or line.startswith(":"):
                            continue
                        if line.startswith("data:"):
                            data_str = line[5:].strip()
                            if data_str == "[DONE]":
                                break
                            try:
                                chunk = json.loads(data_str)
                            except Exception:
                                continue
                            choices = chunk.get("choices", [])
                            if not choices:
                                continue
                            delta = choices[0].get("delta", {})
                            content = delta.get("content")
                            if content:
                                yielded_any = True
                                yield content

            async for token in _stream_response(_shared_client(ssl_verify)):
                out_parts.append(token)
                yield token

            if yielded_any:
                _end_gen()
                if p_idx > 0:
                    logger.info("✅ [%s] Streaming fallback thành công sang %s (model: %s)", caller_label, provider, model_name)
                return

            logger.warning("[%s] %s trả về 200 OK nhưng không sinh token nào", caller_label, provider)
            _end_gen(level="WARNING", status_message="200 OK nhưng không sinh token nào")

        except BaseException as exc:
            # BaseException so client disconnect (GeneratorExit/CancelledError) still closes the generation.
            _end_gen(level="ERROR", status_message=f"{type(exc).__name__}: {exc}")
            if not isinstance(exc, Exception):
                raise
            last_error = exc
            next_provider = providers_to_try[p_idx + 1]["provider"] if p_idx + 1 < len(providers_to_try) else "Không còn (Hết danh sách)"
            err_details = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
            logger.warning(
                "❌ [%s] Lỗi khi stream %s (%s). Tự động kích hoạt cơ chế fallback sang %s.",
                caller_label,
                provider,
                err_details,
                next_provider,
            )
            if yielded_any:
                raise exc

    raise RuntimeError(
        f"[{caller_label}] Toàn bộ providers ({[p['provider'] for p in providers_to_try]}) đều thất bại: {last_error}"
    )


__all__ = [
    "IMMEDIATE_FALLBACK_HTTP_STATUS_CODES",
    "build_providers_priority",
    "call_chat_with_fallback",
    "stream_chat_with_fallback",
]
