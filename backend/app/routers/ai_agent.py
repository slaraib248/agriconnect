"""LangGraph AI advisor and multilingual voice assistant endpoints."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db
from app.core.rate_limit import rate_limit
from app.models.user import User
from app.services.ai_agent import run_agriconnect_agent
from app.services.speech_service import get_speech_capabilities

router = APIRouter(prefix="/api/v1/ai", tags=["AI Agent & Multilingual Voice"])


class ChatIn(BaseModel):
    message: str = Field(..., min_length=2, max_length=1000)
    language: str = Field(default="en", max_length=12)


@router.post("/chat", dependencies=[Depends(rate_limit(30, 60))])
async def ai_chat(
    payload: ChatIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await run_agriconnect_agent(
        db=db,
        user_id=current_user.id,
        query=payload.message,
        preferred_language=payload.language or current_user.preferred_language,
    )


@router.get("/speech/capabilities")
def speech_capabilities():
    return get_speech_capabilities()
