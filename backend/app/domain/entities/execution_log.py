from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

ExecutionStatus = Literal["success", "rate_limited", "error"]


@dataclass
class ExecutionLog:
    """Audit record for a single LLM execution attempt."""

    agent_id: UUID
    key_alias: str
    model_name: str
    status: ExecutionStatus
    latency_ms: int
    session_id: UUID | None = None
    tools_called: list[str] = field(default_factory=list)
    error_message: str | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
