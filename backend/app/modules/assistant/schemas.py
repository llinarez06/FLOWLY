"""Esquemas Pydantic del asistente conversacional de ayuda de Flowly."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=3000)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=16)
    current_path: str | None = Field(default=None, max_length=200)


class ChatResponse(BaseModel):
    reply: str
    model: str
    suggestions: list[str] = Field(default_factory=list)


class AssistantStatus(BaseModel):
    configured: bool
    model: str
