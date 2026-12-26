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


async def _transcribe_with_groq_whisper(audio_bytes: bytes, mime_type: str, api_key: str, timeout: float) -> dict[str, str]:
    ext = "mp4" if "mp4" in mime_type else "ogg" if "ogg" in mime_type else "wav" if "wav" in mime_type else "webm"
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {api_key}"},
            data={
                "model": "whisper-large-v3-turbo",
                "prompt": "Food ordering request in English, Hindi, or Hinglish (e.g., paneer biryani, masala dosa, under 300, no peanuts, make it two).",
            },
            files={"file": (f"voice.{ext}", audio_bytes, mime_type)},
        )
        resp.raise_for_status()
        data = resp.json()
    return {
        "transcript": (data.get("text") or "").strip(),
        "provider": "groq",
        "model": "whisper-large-v3-turbo",
    }


async def transcribe_audio(audio_bytes: bytes, content_type: str | None = None) -> dict[str, str]:
    """Transcribe English or Hinglish speech using Gemini audio first, then Groq Whisper fallback.

    Raises DomainError(VOICE_PROVIDER_NOT_CONFIGURED, 503) when neither key is set,
    letting the UI fall back gracefully to browser SpeechRecognition if available.
    """
    if not audio_bytes:
        raise DomainError("VALIDATION_ERROR", "Recorded audio was empty. Try holding/tapping the mic a bit longer.", status_code=422)
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise DomainError("VALIDATION_ERROR", "Audio clip exceeds 4 MB limit. Please keep voice commands under 60 seconds.", status_code=413)

    settings = get_settings()
    gemini_key = settings.gemini_api_key.strip()
    groq_key = settings.groq_api_key.strip()
    if not gemini_key and not groq_key:
        raise DomainError(
            "VOICE_PROVIDER_NOT_CONFIGURED",
            "Neither GEMINI_API_KEY nor GROQ_API_KEY is configured yet, so server-side voice transcription (needed for Brave/Firefox) is unavailable.",
            status_code=503,
        )

    mime_type = _normalize_mime(content_type)

    # 1. Try Gemini inline audio transcription first (handles Hinglish/Indian accents well)
    if gemini_key:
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
                resp = await client.post(url, params={"key": gemini_key}, json=payload)
                resp.raise_for_status()
                data = resp.json()
            cands = data.get("candidates") or []
            parts = (cands[0].get("content", {}).get("parts") or []) if cands else []
            transcript = " ".join(p.get("text", "") for p in parts if "text" in p).strip()
            return {"transcript": transcript, "provider": "gemini", "model": settings.gemini_model}
        except Exception as exc:
            logger.warning("voice_gemini_failed err=%s trying_groq_fallback=%s", type(exc).__name__, bool(groq_key))

    # 2. Automatic fallback: Groq Whisper Large V3 Turbo (ultra-fast, works in Brave/Firefox/Chrome/Safari)
    if groq_key:
        try:
            return await _transcribe_with_groq_whisper(audio_bytes, mime_type, groq_key, settings.llm_timeout_seconds)
        except Exception as exc:
            logger.warning("voice_groq_failed err=%s", type(exc).__name__)

    raise DomainError(
        "VOICE_TRANSCRIPTION_FAILED",
        "Voice transcription services were temporarily unavailable. Please retry or type your request.",
        status_code=502,
    )
