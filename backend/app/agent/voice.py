"""Audio transcription & voice helper using Gemini multimodal API (works in Brave, Firefox, Chrome, Safari)."""

from __future__ import annotations

import base64
import logging

import httpx

from app.config import get_settings
from app.domain.exceptions import DomainError

logger = logging.getLogger("twiggy.voice")

MAX_AUDIO_BYTES = 4 * 1024 * 1024  # 4 MiB (~2 min compressed voice clip)
ALLOWED_AUDIO_TYPES = frozenset(
    {
        "audio/webm",
        "audio/mp4",
        "audio/ogg",
        "audio/wav",
        "audio/x-wav",
        "audio/mpeg",
        "audio/aac",
        "audio/flac",
        "video/webm",  # Some browsers label webm audio recordings as video/webm
    }
)


def _normalize_mime(content_type: str | None) -> str:
    base = (content_type or "audio/webm").split(";", 1)[0].strip().lower()
    if base == "video/webm":
        return "audio/webm"
    if base not in ALLOWED_AUDIO_TYPES:
        return "audio/webm"
    return base


async def transcribe_audio(audio_bytes: bytes, content_type: str | None = None) -> dict[str, str]:
    """Transcribe English or Hinglish speech using Gemini inline audio input.

    Raises DomainError(VOICE_PROVIDER_NOT_CONFIGURED, 503) when GEMINI_API_KEY is missing,
    letting the UI fall back gracefully to browser SpeechRecognition if available.
    """
    if not audio_bytes:
        raise DomainError("VALIDATION_ERROR", "Recorded audio was empty. Try holding/tapping the mic a bit longer.", status_code=422)
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise DomainError("VALIDATION_ERROR", "Audio clip exceeds 4 MB limit. Please keep voice commands under 60 seconds.", status_code=413)

    settings = get_settings()
    api_key = settings.gemini_api_key.strip()
    if not api_key:
        raise DomainError(
            "VOICE_PROVIDER_NOT_CONFIGURED",
            "GEMINI_API_KEY is not configured on the server yet, so server-side voice transcription (needed for Brave/Firefox) is unavailable.",
            status_code=503,
        )

    mime_type = _normalize_mime(content_type)
    b64_audio = base64.b64encode(audio_bytes).decode("ascii")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": (
                            "Transcribe the spoken food order request accurately as plain text. "
                            "It may be in English, Hindi, or Hinglish (prefer Latin script for Hinglish/Hindi). "
                            "Return ONLY the spoken transcript with no extra commentary, quotes, or labels. "
                            "If no speech is audible, return an empty string."
                        )
                    },
                    {"inlineData": {"mimeType": mime_type, "data": b64_audio}},
                ],
            }
        ],
        "generationConfig": {"temperature": 0.0, "maxOutputTokens": 200},
    }

    try:
        async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
            resp = await client.post(url, params={"key": api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPStatusError as exc:
        logger.warning("voice_transcribe_http_error status=%s", exc.response.status_code)
        raise DomainError(
            "VOICE_TRANSCRIPTION_FAILED",
            "Voice transcription service returned an error. Please try again or type your request.",
            status_code=502,
        ) from exc
    except Exception as exc:
        logger.warning("voice_transcribe_error err=%s", type(exc).__name__)
        raise DomainError(
            "VOICE_TRANSCRIPTION_FAILED",
            "Could not reach voice transcription service. Please retry or type your request.",
            status_code=502,
        ) from exc

    cands = data.get("candidates") or []
    parts = (cands[0].get("content", {}).get("parts") or []) if cands else []
    transcript = " ".join(p.get("text", "") for p in parts if "text" in p).strip()
    return {"transcript": transcript, "provider": "gemini", "model": settings.gemini_model}
