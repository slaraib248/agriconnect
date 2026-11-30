"""Pluggable speech adapter interface (Web Speech primary + Whisper/Bhashini hooks)."""

from typing import Dict

from app.core.config import get_settings


def get_speech_capabilities() -> Dict[str, object]:
    settings = get_settings()
    return {
        "primary_client_engine": "web_speech_api",
        "configured_backend_provider": settings.SPEECH_PROVIDER,
        "whisper_configured": bool(settings.WHISPER_API_KEY),
        "bhashini_configured": bool(settings.BHASHINI_API_KEY and settings.BHASHINI_USER_ID),
        "supported_locales": ["en-IN", "kn-IN", "hi-IN"],
        "notes": "Browser Web Speech API handles live STT/TTS; Whisper/Bhashini keys in .env enable server-side audio fallback.",
    }
