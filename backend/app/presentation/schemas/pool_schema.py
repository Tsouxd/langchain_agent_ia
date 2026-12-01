from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class KeySlotStatusResponse(BaseModel):
    alias: str
    active: bool
    cooldown_remaining_seconds: int
    total_requests: int
    rate_limit_hits: int


class PoolOverviewResponse(BaseModel):
    total_keys: int
    available_models: list[str]
    available_tools: list[str]
    keys: list[KeySlotStatusResponse]


class ToolMetadataResponse(BaseModel):
    name: str
    description: str


class ExecutionLogResponse(BaseModel):
    id: UUID
    agent_id: UUID
    session_id: UUID | None = None
    key_alias: str
    model_name: str
    status: str
    latency_ms: int
    tools_called: list[str]
    error_message: str | None = None
    created_at: datetime
