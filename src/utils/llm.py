"""LLM factory: Groq (default), Anthropic, OpenAI, Ollama (see LLM_PROVIDER)."""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Any, Literal, Protocol

from anthropic import APIStatusError, Anthropic
from langchain_core.messages import HumanMessage
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI

try:
    from langchain_community.chat_models import ChatOllama

    OLLAMA_AVAILABLE = True
except ImportError:
    OLLAMA_AVAILABLE = False
    ChatOllama = None  # type: ignore[misc, assignment]

from src.config import Settings, get_settings

logger = logging.getLogger(__name__)

# Primary / fallback Anthropic model ids (MVP — Sonnet standard, Haiku on retry tier).
ANTHROPIC_SONNET_MODEL = "claude-sonnet-4-20250514"

_anthropic_startup_logged: bool = False

# Sonnet/Haiku: on 429 (rate limit) or 529 (overloaded), retry before surfacing errors to callers.
_ANTHROPIC_MAX_RETRIES = 3
_ANTHROPIC_BACKOFF_BASE_SEC = 5.0


def _anthropic_error_is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, APIStatusError):
        code = getattr(exc, "status_code", None)
        return code in (429, 529)
    return False


def _log_anthropic_key_status(settings: Settings) -> None:
    """Once per process: warn if ANTHROPIC_API_KEY is missing (standard tier falls back to Groq)."""
    global _anthropic_startup_logged
    if _anthropic_startup_logged:
        return
    _anthropic_startup_logged = True
    key = (settings.anthropic_api_key or "").strip()
    if not key:
        logger.warning("ANTHROPIC_API_KEY not found, falling back to Groq")


def normalize_confidence_value(raw: Any) -> float:
    """Map model/API confidence to [0.0, 1.0] (handles 0–100 integers and percent strings)."""
    if raw is None:
        return 0.0
    if isinstance(raw, bool):
        return 1.0 if raw else 0.0
    if isinstance(raw, (int, float)):
        v = float(raw)
        if v > 1.0 and v <= 100.0:
            v = v / 100.0
        return max(0.0, min(1.0, v))
    if isinstance(raw, str):
        s = raw.strip().rstrip("%").strip().replace(",", ".")
        if not s:
            return 0.0
        try:
            v = float(s)
            if v > 1.0 and v <= 100.0:
                v = v / 100.0
            return max(0.0, min(1.0, v))
        except ValueError:
            return 0.0
    return 0.0


def stringify_ai_message_content(content: Any) -> str:
    """LangChain AIMessage.content may be str or list[dict|str] (provider-dependent)."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                if block.get("type") == "text":
                    parts.append(str(block.get("text", "")))
                else:
                    parts.append(
                        str(block.get("text", block.get("content", "")))
                    )
            else:
                parts.append(str(block))
        return "".join(parts)
    return str(content)


LLMTier = Literal["standard", "fallback", "economy"]


class LLMBackend(Protocol):
    def invoke_text(self, prompt: str) -> str: ...


class GroqChatBackend:
    """Groq cloud LLM — economy tier / backup when Anthropic key missing."""

    def __init__(self, settings: Settings) -> None:
        key = (settings.groq_api_key or "").strip()
        if not key:
            raise RuntimeError("GROQ_API_KEY is not set. Add it to .env for Groq fallback.")
        self._llm = ChatGroq(
            groq_api_key=key,
            model_name=settings.groq_model,
            temperature=0.1,
            max_retries=2,
            max_tokens=8192,
        )

    def invoke_text(self, prompt: str) -> str:
        msg = self._llm.invoke([HumanMessage(content=prompt)])
        if hasattr(msg, "content"):
            return stringify_ai_message_content(msg.content)
        return str(msg)


class OpenAIChatBackend:
    """OpenAI Chat Completions API via LangChain — set LLM_PROVIDER=openai."""

    def __init__(self, settings: Settings) -> None:
        key = (settings.openai_api_key or "").strip() or os.environ.get(
            "OPENAI_API_KEY", ""
        ).strip()
        if not key:
            raise RuntimeError("OPENAI_API_KEY is not set.")
        self._llm = ChatOpenAI(
            api_key=key,
            model=settings.openai_model,
            temperature=0.1,
            max_retries=2,
            max_tokens=8192,
        )

    def invoke_text(self, prompt: str) -> str:
        msg = self._llm.invoke([HumanMessage(content=prompt)])
        if hasattr(msg, "content"):
            return stringify_ai_message_content(msg.content)
        return str(msg)


class GroqChatBackend_fallback:
    """Groq backend with an explicit model override — used for the retry/fallback tier."""

    def __init__(self, settings: Settings, model: str) -> None:
        key = (settings.groq_api_key or "").strip()
        if not key:
            raise RuntimeError("GROQ_API_KEY is not set.")
        self._llm = ChatGroq(
            groq_api_key=key,
            model_name=model,
            temperature=0.1,
            max_retries=2,
            max_tokens=8192,
        )

    def invoke_text(self, prompt: str) -> str:
        msg = self._llm.invoke([HumanMessage(content=prompt)])
        if hasattr(msg, "content"):
            return stringify_ai_message_content(msg.content)
        return str(msg)


class OllamaBackend:
    """Local Ollama — set LLM_PROVIDER=ollama."""

    def __init__(self, settings: Settings) -> None:
        if not OLLAMA_AVAILABLE or ChatOllama is None:
            raise RuntimeError(
                "Ollama backend is not available (install langchain-community and use a local Ollama). "
                "On Railway set LLM_PROVIDER=groq."
            )
        self._model = settings.ollama_model
        self._llm = ChatOllama(
            base_url=settings.ollama_base_url,
            model=self._model,
            temperature=0.1,
            timeout=90.0,
        )

    def invoke_text(self, prompt: str) -> str:
        try:
            msg = self._llm.invoke([HumanMessage(content=prompt)])
            if hasattr(msg, "content"):
                return stringify_ai_message_content(msg.content)
            return str(msg)
        except Exception as e:
            raw = str(e)
            err = raw.lower()
            if (
                "404" in raw
                or "not found" in err
                or "does not exist" in err
                or ("model" in err and "pull" in err)
            ):
                raise RuntimeError(
                    f"Ollama model '{self._model}' not found or Ollama is down. "
                    f"Try: ollama pull {self._model} — or switch to Groq in .env (LLM_PROVIDER=groq)."
                ) from e
            raise


class AnthropicMessagesBackend:
    """Anthropic Messages API — direct SDK."""

    def __init__(self, settings: Settings, *, model: str) -> None:
        key = (settings.anthropic_api_key or "").strip()
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set.")
        self._client = Anthropic(api_key=key)
        self._model = model

    def invoke_text(self, prompt: str) -> str:
        # 1 try + _ANTHROPIC_MAX_RETRIES retries; exponential backoff from 5s (5, 10, 20).
        for attempt in range(1 + _ANTHROPIC_MAX_RETRIES):
            try:
                msg = self._client.messages.create(
                    model=self._model,
                    max_tokens=8192,
                    temperature=0.1,
                    messages=[{"role": "user", "content": prompt}],
                )
                parts: list[str] = []
                for block in msg.content:
                    if getattr(block, "type", None) == "text":
                        parts.append(getattr(block, "text", ""))
                return "".join(parts) if parts else ""
            except APIStatusError as e:
                if not _anthropic_error_is_retryable(e) or attempt >= _ANTHROPIC_MAX_RETRIES:
                    raise
                delay = _ANTHROPIC_BACKOFF_BASE_SEC * (2**attempt)
                code = getattr(e, "status_code", None)
                logger.warning(
                    "Anthropic Messages API retryable error (model=%s status=%s): %s — "
                    "sleeping %.1fs (attempt %s/%s)",
                    self._model,
                    code,
                    e,
                    delay,
                    attempt + 1,
                    _ANTHROPIC_MAX_RETRIES,
                )
                time.sleep(delay)


class AnthropicHaikuBackend(AnthropicMessagesBackend):
    """Claude Haiku — retry / ambiguous path."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings, model=settings.anthropic_fallback_model)


class AnthropicSonnetBackend(AnthropicMessagesBackend):
    """Claude Sonnet — primary classification and general cloud prompts."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings, model=ANTHROPIC_SONNET_MODEL)


def _standard_tier_backend(settings: Settings) -> LLMBackend:
    """Primary cloud model for 'standard' tier.

    Respects ``LLM_PROVIDER`` (env ``LLM_PROVIDER`` → ``Settings.llm_provider``, default ``groq``):
    - ``groq`` (default): Groq first even when ``ANTHROPIC_API_KEY`` is set — saves Sonnet credits.
    - ``anthropic`` / ``claude``: Sonnet when the Anthropic key is set.
    - ``openai``: ``ChatOpenAI`` with ``OPENAI_API_KEY``.
    - ``ollama``: local Ollama when available.

    If Groq is chosen but ``GROQ_API_KEY`` is missing, falls back to Sonnet when the Anthropic key exists.
    """
    s = settings
    provider = (s.llm_provider or "groq").lower()
    if provider == "ollama":
        if OLLAMA_AVAILABLE:
            return OllamaBackend(s)
        logger.warning(
            "LLM_PROVIDER=ollama but Ollama is unavailable; using cloud LLMs."
        )
    if provider == "openai":
        return OpenAIChatBackend(s)
    if provider in ("anthropic", "claude"):
        ak = (s.anthropic_api_key or "").strip()
        if ak:
            return AnthropicSonnetBackend(s)
        return GroqChatBackend(s)

    if (s.groq_api_key or "").strip():
        return GroqChatBackend(s)
    ak = (s.anthropic_api_key or "").strip()
    if ak:
        logger.warning(
            "GROQ_API_KEY unset; using Anthropic Sonnet (set LLM_PROVIDER=anthropic to prefer Sonnet when both keys exist)."
        )
        return AnthropicSonnetBackend(s)
    return GroqChatBackend(s)


def build_llm(settings: Settings | None = None) -> LLMBackend:
    """Same routing as ``get_llm(tier='standard')`` — Groq by default when ``LLM_PROVIDER=groq``."""
    s = settings or get_settings()
    _log_anthropic_key_status(s)
    return _standard_tier_backend(s)


def get_llm(
    tier: LLMTier = "standard",
    settings: Settings | None = None,
) -> LLMBackend:
    """standard → Groq by default; fallback → Groq 70b by default (Haiku when LLM_PROVIDER=anthropic); economy → Groq 8b."""
    s = settings or get_settings()
    _log_anthropic_key_status(s)
    if tier == "economy":
        provider = (s.llm_provider or "groq").lower()
        if provider == "ollama":
            if OLLAMA_AVAILABLE:
                return OllamaBackend(s)
            logger.warning(
                "LLM_PROVIDER=ollama but Ollama is unavailable; using Groq for economy tier."
            )
        if provider == "openai":
            return OpenAIChatBackend(s)
        return GroqChatBackend(s)
    if tier == "fallback":
        # Use Groq fallback model (llama-3.3-70b-versatile) instead of Anthropic to avoid
        # burning credits during development. Switch LLM_PROVIDER=anthropic to re-enable Haiku.
        provider = (s.llm_provider or "groq").lower()
        if provider == "openai":
            return OpenAIChatBackend(s)
        if provider in ("anthropic", "claude"):
            ak = (s.anthropic_api_key or "").strip()
            if ak:
                return AnthropicHaikuBackend(s)
        key = (s.groq_api_key or "").strip()
        if key:
            fallback_model = (s.groq_fallback_model or "llama-3.3-70b-versatile").strip()
            return GroqChatBackend_fallback(s, fallback_model)
        ak = (s.anthropic_api_key or "").strip()
        if ak:
            return AnthropicHaikuBackend(s)
        return GroqChatBackend(s)
    return _standard_tier_backend(s)


def parse_json_response(raw: str) -> dict[str, Any]:
    """Extract first JSON object from model output (handles fences and trailing prose)."""
    text = (raw or "").strip()
    if not text:
        return {}
    if "```" in text:
        start = text.find("```")
        sub = text[start + 3 :]
        if sub.lstrip().lower().startswith("json"):
            sub = sub.lstrip()[4:].lstrip()
        end = sub.find("```")
        if end != -1:
            text = sub[:end].strip()
        else:
            text = sub.strip()

    def _decode_obj(s: str) -> dict[str, Any]:
        dec = json.JSONDecoder()
        i = 0
        while i < len(s):
            if s[i] == "{":
                obj, _ = dec.raw_decode(s[i:])
                if isinstance(obj, dict):
                    return obj
            i += 1
        raise json.JSONDecodeError("no JSON object", s, 0)

    try:
        out = json.loads(text)
        return out if isinstance(out, dict) else {}
    except json.JSONDecodeError:
        pass
    try:
        return _decode_obj(text)
    except json.JSONDecodeError:
        a, b = text.find("{"), text.rfind("}")
        if a != -1 and b > a:
            return _decode_obj(text[a : b + 1])
        raise
