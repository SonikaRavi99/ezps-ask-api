"""Map LLM provider exceptions to HTTP responses (avoid opaque 500s)."""

from __future__ import annotations

from fastapi import HTTPException
from langchain_google_genai.chat_models import ChatGoogleGenerativeAIError
from openai import APIError, AuthenticationError, RateLimitError

try:
    from google.genai.errors import ServerError as GeminiServerError
except ImportError:  # pragma: no cover
    GeminiServerError = None  # type: ignore[misc, assignment]


def raise_http_for_llm(exc: BaseException) -> None:
    """Convert known LLM failures into HTTPException; re-raise anything else."""
    if isinstance(exc, AuthenticationError):
        raise HTTPException(
            status_code=401,
            detail="OpenAI authentication failed. Check OPENAI_API_KEY in backend/.env.",
        ) from exc
    if isinstance(exc, RateLimitError):
        raise HTTPException(
            status_code=429,
            detail="OpenAI quota/rate limit reached. Add billing/credits or wait, then retry.",
        ) from exc
    if isinstance(exc, APIError):
        raise HTTPException(status_code=502, detail=f"OpenAI API error: {exc}") from exc
    if isinstance(exc, ChatGoogleGenerativeAIError):
        raise HTTPException(
            status_code=502,
            detail=(
                f"Gemini API error: {exc}. "
                "Check GEMINI_MODEL in .env (e.g. gemini-2.5-flash) or retry shortly."
            ),
        ) from exc
    err_s = str(exc)
    if GeminiServerError is not None and isinstance(exc, GeminiServerError):
        code = getattr(exc, "status_code", None)
        if code == 503 or "503" in err_s or "UNAVAILABLE" in err_s:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Gemini API is temporarily unavailable (503 — high demand). "
                    "Wait a minute and retry, or set LLM_PROVIDER=openai in backend/.env."
                ),
            ) from exc
        raise HTTPException(status_code=502, detail=f"Gemini API error: {exc}") from exc
    if type(exc).__module__.startswith("google.genai"):
        if "503" in err_s or "UNAVAILABLE" in err_s:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Gemini API is temporarily unavailable. Wait and retry, "
                    "or set LLM_PROVIDER=openai in backend/.env."
                ),
            ) from exc
        raise HTTPException(status_code=502, detail=f"Gemini API error: {exc}") from exc
    if isinstance(exc, RuntimeError):
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    raise exc
