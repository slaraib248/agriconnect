"""22-language audio-first voice pipeline: STT -> glossary normalize -> LangGraph DB agent -> natural TTS."""

from __future__ import annotations

import hashlib
import math
import re
import struct
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.dataset_voice import AgriGlossary, LanguageCapability, VoiceAudioCache
from app.services.ai_agent import run_agriconnect_agent

settings = get_settings()

VOICE_CACHE_DIR = settings.resolved_storage_dir / "voice_cache"
VOICE_RECORDINGS_DIR = settings.resolved_storage_dir / "voice_recordings_optin"
VOICE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
VOICE_RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)

LOCALIZED_UNAVAILABLE_NOTICE: Dict[str, str] = {
    "en": "Server audio is currently unavailable for this language; showing text and using browser speech fallback.",
    "hi": "इस भाषा के लिए सर्वर ऑडियो अभी उपलब्ध नहीं है; टेक्स्ट और ब्राउज़र स्पीच का उपयोग किया जा रहा है।",
    "kn": "ಈ ಭಾಷೆಗೆ ಸರ್ವರ್ ಆಡಿಯೋ ಸದ್ಯಕ್ಕೆ ಲಭ್ಯವಿಲ್ಲ; ಪಠ್ಯ ಮತ್ತು ಬ್ರೌಸರ್ ಧ್ವನಿ ಬಳಸಲಾಗುತ್ತಿದೆ.",
    "ta": "இந்த மொழிக்கு சேவையக ஆடியோ தற்போது இல்லை; உரை மற்றும் உலாவி குரல் பயன்படுத்தப்படுகிறது.",
    "te": "ఈ భాషకు సర్వర్ ఆడియో ప్రస్తుతం అందుబాటులో లేదు; టెక్స్ట్ మరియు బ్రౌజర్ వాయిస్ ఉపయోగించబడుతోంది.",
    "ml": "ഈ ഭാഷയ്ക്ക് സെർവർ ഓഡിയോ നിലവിൽ ലഭ്യമല്ല; ടെക്സ്റ്റും ബ്രൗസർ ശബ്ദവും ഉപയോഗിക്കുന്നു.",
    "mr": "या भाषेसाठी सर्व्हर ऑडिओ सध्या उपलब्ध नाही; मजकूर आणि ब्राउझर आवाज वापरला जात आहे.",
    "gu": "આ ભાષા માટે સર્વર ઑડિઓ હાલમાં ઉપલબ્ધ નથી; ટેક્સ્ટ અને બ્રાઉઝર વૉઇસનો ઉપયોગ થાય છે.",
    "bn": "এই ভাষার জন্য সার্ভার অডিও বর্তমানে উপলব্ধ নয়; টেক্সট এবং ব্রাউজার ভয়েস ব্যবহার করা হচ্ছে।",
    "pa": "ਇਸ ਭਾਸ਼ਾ ਲਈ ਸਰਵਰ ਆਡੀਓ ਇਸ ਵੇਲੇ ਉਪਲਬਧ ਨਹੀਂ ਹੈ; ਟੈਕਸਟ ਅਤੇ ਬ੍ਰਾਊਜ਼ਰ ਆਵਾਜ਼ ਵਰਤੀ ਜਾ ਰਹੀ ਹੈ।",
    "or": "ଏହି ଭାଷା ପାଇଁ ସର୍ଭର ଅଡିଓ ବର୍ତ୍ତମାନ ଉପଲବ୍ଧ ନାହିଁ; ଟେକ୍ସଟ୍ ଏବଂ ବ୍ରାଉଜର୍ ଭଏସ୍ ବ୍ୟବହୃତ ହେଉଛି।",
    "ur": "اس زبان کے لیے سرور آڈیو فی الحال دستیاب نہیں ہے؛ متن اور براؤزر آواز استعمال کی جا رہی ہے۔",
}


def list_language_capabilities(db: Session) -> List[Dict[str, Any]]:
    rows = db.execute(select(LanguageCapability).order_by(LanguageCapability.id.asc())).scalars().all()
    return [
        {
            "code": r.code,
            "name": r.name,
            "native_name": r.native_name,
            "speech_locale": r.speech_locale,
            "stt_provider": r.stt_provider,
            "tts_provider": r.tts_provider,
            "translation_provider": r.translation_provider,
            "tier": r.tier,
            "last_tested_at": r.last_tested_at.isoformat() if r.last_tested_at else None,
        }
        for r in rows
    ]


def mark_language_capability(
    db: Session,
    *,
    code: str,
    tier: str,
    stt_provider: Optional[str] = None,
    tts_provider: Optional[str] = None,
) -> Dict[str, Any]:
    row = db.scalar(select(LanguageCapability).where(LanguageCapability.code == code))
    if not row:
        raise ValueError(f"Unsupported language code '{code}'.")
    row.tier = tier
    if stt_provider:
        row.stt_provider = stt_provider
    if tts_provider:
        row.tts_provider = tts_provider
    row.last_tested_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return {
        "code": row.code,
        "name": row.name,
        "tier": row.tier,
        "stt_provider": row.stt_provider,
        "tts_provider": row.tts_provider,
        "last_tested_at": row.last_tested_at.isoformat() if row.last_tested_at else None,
    }


def get_glossary_for_language(db: Session, language_code: str) -> List[Dict[str, str]]:
    rows = db.execute(select(AgriGlossary).where(AgriGlossary.language_code == language_code)).scalars().all()
    return [
        {
            "term_key": r.term_key,
            "canonical_en": r.canonical_en,
            "localized_term": r.localized_term,
            "category": r.category,
        }
        for r in rows
    ]


def normalize_query_with_glossary(db: Session, text: str, language_code: str) -> str:
    """Replace localized agricultural glossary terms with canonical English hints for DB tools."""
    if not text.strip():
        return text
    rows = db.execute(select(AgriGlossary).where(AgriGlossary.language_code == language_code)).scalars().all()
    normalized = text
    for r in rows:
        if r.localized_term and r.localized_term in normalized and r.canonical_en.lower() not in normalized.lower():
            normalized = f"{normalized} ({r.canonical_en})"
    return normalized


def format_spoken_numbers_and_units(text: str, language_code: str = "en") -> str:
    """Make prices, units, and symbols natural for TTS playback."""
    spoken = text
    spoken = re.sub(r"₹\s*([0-9]+(?:\.[0-9]+)?)\s*/\s*kg", r"\1 rupees per kilogram", spoken, flags=re.IGNORECASE)
    spoken = re.sub(r"₹\s*([0-9]+(?:\.[0-9]+)?)", r"\1 rupees", spoken)
    spoken = re.sub(r"\b([0-9]+(?:\.[0-9]+)?)\s*kg\b", r"\1 kilograms", spoken, flags=re.IGNORECASE)
    spoken = spoken.replace("•", ". ").replace("→", " to ")
    if language_code == "hi":
        spoken = spoken.replace("rupees per kilogram", "रुपये प्रति किलो").replace("rupees", "रुपये").replace("kilograms", "किलो")
    elif language_code == "kn":
        spoken = spoken.replace("rupees per kilogram", "ರೂಪಾಯಿ ಪ್ರತಿ ಕೆಜಿ").replace("rupees", "ರೂಪಾಯಿ").replace("kilograms", "ಕೆಜಿ")
    return re.sub(r"\s+", " ", spoken).strip()


def _write_demo_wav(path: Path, text: str) -> None:
    """Generate a clean, playable PCM WAV chime proportional to response length for offline Demo voice."""
    sample_rate = 16000
    duration_sec = min(2.2, max(0.7, len(text) * 0.012))
    n_samples = int(sample_rate * duration_sec)
    freq = 440.0 + (sum(ord(ch) for ch in text[:12]) % 160)
    with wave.open(str(path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_samples):
            t = i / sample_rate
            env = min(1.0, i / 800.0) * min(1.0, (n_samples - i) / 1200.0)
            val = int(12000 * env * math.sin(2.0 * math.pi * freq * t))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))


def stt_transcribe(
    audio_bytes: Optional[bytes],
    filename: Optional[str],
    language_code: str,
    fallback_text: Optional[str] = None,
) -> Tuple[str, str]:
    """Auto-fallback STT: Bhashini -> Whisper/AI4Bharat -> Demo voice / text."""
    if fallback_text and fallback_text.strip():
        return fallback_text.strip(), "browser_or_text"

    if not audio_bytes:
        return "", "none"

    # 1. Bhashini ASR (if keys configured in .env)
    if settings.BHASHINI_API_KEY and settings.BHASHINI_USER_ID:
        try:
            # Bhashini ULCA pipeline placeholder call (never logs keys)
            import base64

            b64 = base64.b64encode(audio_bytes).decode("ascii")
            resp = httpx.post(
                "https://dhruva-api.bhashini.gov.in/services/inference/pipeline",
                headers={"Authorization": settings.BHASHINI_API_KEY, "userID": settings.BHASHINI_USER_ID},
                json={
                    "pipelineTasks": [{"taskType": "asr", "config": {"language": {"sourceLanguage": language_code}}}],
                    "inputData": {"audio": [{"audioContent": b64}]},
                },
                timeout=12.0,
            )
            if resp.status_code == 200:
                out = resp.json().get("pipelineResponse", [{}])[0].get("output", [{}])[0].get("source", "")
                if out:
                    return out, "bhashini"
        except Exception:
            pass

    # 2. Whisper / AI4Bharat ASR fallback
    if settings.WHISPER_API_KEY:
        try:
            resp = httpx.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {settings.WHISPER_API_KEY}"},
                files={"file": (filename or "voice.webm", audio_bytes, "audio/webm")},
                data={"model": "whisper-1", "language": language_code},
                timeout=15.0,
            )
            if resp.status_code == 200 and resp.json().get("text"):
                return resp.json()["text"], "whisper"
        except Exception:
            pass

    # 3. Demo voice offline mock
    if settings.VOICE_ENABLE_DEMO_MOCK:
        return "What is tomato price in Shivamogga?", "demo_voice"

    return "", "browser"


def tts_synthesize(
    db: Session,
    *,
    text: str,
    language_code: str,
    tier: str,
) -> Tuple[Optional[str], str, bool]:
    """Auto-fallback TTS with VoiceAudioCache: Bhashini -> Indic-TTS -> Demo voice -> browser."""
    if tier == "text_only" and not settings.VOICE_ENABLE_DEMO_MOCK:
        return None, "browser", False

    text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    cache_key = hashlib.sha256(f"{language_code}:{text_hash}".encode("utf-8")).hexdigest()

    existing = db.scalar(select(VoiceAudioCache).where(VoiceAudioCache.cache_key == cache_key))
    if existing and Path(existing.file_path).exists():
        return f"/api/v1/voice/audio/{cache_key}.wav", existing.provider, existing.provider == "demo_voice"

    out_path = VOICE_CACHE_DIR / f"{cache_key}.wav"
    provider = "browser"
    is_demo = False

    # 1. Bhashini TTS
    if settings.BHASHINI_API_KEY and settings.BHASHINI_USER_ID:
        try:
            import base64

            resp = httpx.post(
                "https://dhruva-api.bhashini.gov.in/services/inference/pipeline",
                headers={"Authorization": settings.BHASHINI_API_KEY, "userID": settings.BHASHINI_USER_ID},
                json={
                    "pipelineTasks": [{"taskType": "tts", "config": {"language": {"sourceLanguage": language_code}}}],
                    "inputData": {"input": [{"source": text[:600]}]},
                },
                timeout=12.0,
            )
            if resp.status_code == 200:
                b64 = resp.json().get("pipelineResponse", [{}])[0].get("audio", [{}])[0].get("audioContent", "")
                if b64:
                    out_path.write_bytes(base64.b64decode(b64))
                    provider = "bhashini"
        except Exception:
            pass

    # 2. Indic-TTS fallback
    if provider == "browser" and settings.INDIC_TTS_API_KEY:
        try:
            resp = httpx.post(
                "https://tts.ai4bharat.org/synthesize",
                headers={"Authorization": f"Bearer {settings.INDIC_TTS_API_KEY}"},
                json={"text": text[:600], "language": language_code},
                timeout=12.0,
            )
            if resp.status_code == 200 and resp.content:
                out_path.write_bytes(resp.content)
                provider = "indic_tts"
        except Exception:
            pass

    # 3. Demo voice offline WAV cache
    if provider == "browser" and settings.VOICE_ENABLE_DEMO_MOCK and tier != "text_only":
        _write_demo_wav(out_path, text)
        provider = "demo_voice"
        is_demo = True

    if out_path.exists():
        db.add(
            VoiceAudioCache(
                cache_key=cache_key,
                language_code=language_code,
                text_hash=text_hash,
                provider=provider,
                file_path=str(out_path),
            )
        )
        db.commit()
        return f"/api/v1/voice/audio/{cache_key}.wav", provider, is_demo

    return None, "browser", False


async def run_voice_ask_pipeline(
    db: Session,
    *,
    user_id: int,
    language: str,
    text: Optional[str] = None,
    audio_bytes: Optional[bytes] = None,
    filename: Optional[str] = None,
    save_recording: bool = False,
) -> Dict[str, Any]:
    """End-to-end audio-first pipeline grounded in DB tools with opt-in recording privacy."""
    cap = db.scalar(select(LanguageCapability).where(LanguageCapability.code == language))
    if not cap:
        raise ValueError(f"Unsupported language '{language}'.")

    recording_saved = False
    if audio_bytes and save_recording:
        rec_name = f"optin_u{user_id}_{language}_{int(datetime.now(timezone.utc).timestamp())}.bin"
        (VOICE_RECORDINGS_DIR / rec_name).write_bytes(audio_bytes)
        recording_saved = True

    transcript, stt_provider = stt_transcribe(audio_bytes, filename, language, fallback_text=text)
    if not transcript:
        fallback_notice = LOCALIZED_UNAVAILABLE_NOTICE.get(language, LOCALIZED_UNAVAILABLE_NOTICE["en"])
        return {
            "transcript": "",
            "answer_text": fallback_notice,
            "spoken_text": fallback_notice,
            "audio_url": None,
            "audio_provider": "browser",
            "stt_provider": stt_provider,
            "language": language,
            "tier": cap.tier,
            "fallback_notice": fallback_notice,
            "is_demo_voice": settings.VOICE_ENABLE_DEMO_MOCK,
            "sources": {},
            "recording_saved": recording_saved,
        }

    normalized_query = normalize_query_with_glossary(db, transcript, language)
    agent_res = await run_agriconnect_agent(
        db,
        user_id=user_id,
        query=normalized_query,
        preferred_language=language if language in ("en", "kn", "hi") else "en",
    )
    answer_text = agent_res["answer"]
    spoken_text = format_spoken_numbers_and_units(answer_text, language_code=language)
    audio_url, audio_provider, is_demo = tts_synthesize(db, text=spoken_text, language_code=language, tier=cap.tier)

    fallback_notice: Optional[str] = None
    if cap.tier == "text_only" or audio_provider == "browser":
        fallback_notice = LOCALIZED_UNAVAILABLE_NOTICE.get(language, LOCALIZED_UNAVAILABLE_NOTICE["en"])

    return {
        "transcript": transcript,
        "answer_text": answer_text,
        "spoken_text": spoken_text,
        "audio_url": audio_url,
        "audio_provider": audio_provider,
        "stt_provider": stt_provider,
        "language": language,
        "tier": cap.tier,
        "fallback_notice": fallback_notice,
        "is_demo_voice": is_demo,
        "sources": agent_res.get("tool_evidence", {}),
        "recording_saved": recording_saved,
    }
