"""Endpoints REST del asistente conversacional de ayuda de Flowly."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.core.config import settings
from app.core.deps import CurrentUser, get_current_user
from app.core.rate_limit import limiter
from app.modules.assistant import service
from app.modules.assistant.schemas import AssistantStatus, ChatRequest, ChatResponse

router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.get("/status", response_model=AssistantStatus)
def assistant_status(
    _current: CurrentUser = Depends(get_current_user),
) -> AssistantStatus:
    return AssistantStatus(
        configured=bool(settings.GEMINI_API_KEY.strip()),
        model=settings.GEMINI_MODEL.strip() or "gemini-3.5-flash-lite",
    )


@router.post("/chat", response_model=ChatResponse)
@limiter.limit("30/minute")
def chat(
    request: Request,
    payload: ChatRequest,
    current: CurrentUser = Depends(get_current_user),
) -> ChatResponse:
    _ = request
    reply, model, suggestions = service.ask_assistant(
        message=payload.message,
        history=payload.history,
        current_path=payload.current_path,
        user_name=current.full_name or current.email,
    )
    return ChatResponse(reply=reply, model=model, suggestions=suggestions)
