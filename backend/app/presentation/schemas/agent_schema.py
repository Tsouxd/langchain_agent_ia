from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.constants import AVAILABLE_GEMINI_MODELS, AgentExecutionMode


class AgentCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    system_prompt: str = Field(..., min_length=1, max_length=16000)
    model_name: str = Field(default=AVAILABLE_GEMINI_MODELS[0])
    auto_fallback: bool = True
    temperature: float = Field(default=0.3, ge=0.0, le=2.0)
    tools: list[str] = Field(default_factory=list, max_length=20)
    execution_mode: AgentExecutionMode = "react"
    max_steps: int = Field(default=4, ge=1, le=8)
    require_approval: bool = False


class AgentUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    system_prompt: str | None = Field(default=None, min_length=1, max_length=16000)
    model_name: str | None = None
    auto_fallback: bool | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    tools: list[str] | None = Field(default=None, max_length=20)
    execution_mode: AgentExecutionMode | None = None
    max_steps: int | None = Field(default=None, ge=1, le=8)
    require_approval: bool | None = None


class AgentResponse(BaseModel):
    id: UUID
    name: str
    description: str
    system_prompt: str
    model_name: str
    auto_fallback: bool
    temperature: float
    tools: list[str]
    execution_mode: AgentExecutionMode
    max_steps: int
    require_approval: bool
    created_at: datetime
    updated_at: datetime


class AgentTemplateResponse(BaseModel):
    id: str
    name: str
    description: str
    system_prompt: str
    model_name: str
    auto_fallback: bool
    temperature: float
    tools: list[str]
    execution_mode: AgentExecutionMode
    max_steps: int
    require_approval: bool
    sample_prompts: list[str]


class AgentFromTemplateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
