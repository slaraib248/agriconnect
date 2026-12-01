"""Audio-first 22-language voice assistant router: /api/v1/voice/* and /api/voice/*."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db, require_roles
from app.models.user import User, UserRole
from app.services.voice_pipeline import (
    VOICE_CACHE_DIR,
    get_glossary_for_language,
    list_language_capabilities,
    mark_language_capability,
    run_voice_ask_pipeline,
)
from app.services.testlab_service import run_voice_matrix_suite

router = APIRouter(prefix="/api/v1/voice", tags=["Voice Assistant (22 Languages)"])
compat_router = APIRouter(prefix="/api/voice", tags=["Voice Assistant (compat)"])


class CapabilityUpdateIn(BaseModel):
    code: str
    tier: str
    stt_provider: Optional[str] = None
    tts_provider: Optional[str] = None


def _register_voice_routes(r: APIRouter) -> None:
    @r.get("/languages")
    def get_languages(db: Session = Depends(get_db)):
        return {"languages": list_language_capabilities(db)}

    @r.post("/capabilities/test")
    def update_language_capability(
        payload: CapabilityUpdateIn,
        db: Session = Depends(get_db),
        _admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        try:
            return mark_language_capability(
                db,
                code=payload.code,
                tier=payload.tier,
                stt_provider=payload.stt_provider,
                tts_provider=payload.tts_provider,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @r.post("/run-matrix")
    async def run_voice_matrix(
        db: Session = Depends(get_db),
        admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        return await run_voice_matrix_suite(db, triggered_by_id=admin.id, persist=True)

    @r.get("/glossary")
    def get_glossary(language: str = "en", db: Session = Depends(get_db)):
        return {"language": language, "terms": get_glossary_for_language(db, language)}

    @r.post("/ask")
    async def voice_ask(
        request: Request,
        language: str = Form("en"),
        text: Optional[str] = Form(None),
        save_recording: bool = Form(False),
        audio_file: Optional[UploadFile] = File(None),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
    ):
        ctype = (request.headers.get("content-type") or "").lower()
        audio_bytes: Optional[bytes] = None
        filename: Optional[str] = None

        if "application/json" in ctype:
            body = await request.json()
            language = str(body.get("language") or "en")
            text = body.get("text")
            save_recording = bool(body.get("save_recording", False))
        elif audio_file is not None:
            audio_bytes = await audio_file.read()
            filename = audio_file.filename

        try:
            return await run_voice_ask_pipeline(
                db,
                user_id=current_user.id,
                language=language,
                text=text,
                audio_bytes=audio_bytes,
                filename=filename,
                save_recording=save_recording,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @r.get("/audio/{filename}")
    def get_cached_audio(filename: str):
        safe_name = Path(filename).name
        target = VOICE_CACHE_DIR / safe_name
        if not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail="Cached audio not found")
        return FileResponse(path=str(target), media_type="audio/wav", filename=safe_name)


_register_voice_routes(router)
_register_voice_routes(compat_router)
