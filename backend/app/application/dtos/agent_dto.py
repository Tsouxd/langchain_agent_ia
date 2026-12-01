from dataclasses import dataclass, field
from uuid import UUID

from app.domain.constants import AgentExecutionMode


@dataclass(frozen=True)
class CreateAgentDTO:
    """Input data for creating a new agent."""

    name: str
    system_prompt: str
    model_name: str
    auto_fallback: bool = True
    temperature: float = 0.3
    tools: list[str] = field(default_factory=list)
    description: str = ""
    execution_mode: AgentExecutionMode = "react"
    max_steps: int = 4
    require_approval: bool = False
    owner_id: UUID | None = None


@dataclass(frozen=True)
class UpdateAgentDTO:
    """Input data for updating an existing agent."""

    name: str | None = None
    system_prompt: str | None = None
    model_name: str | None = None
    auto_fallback: bool | None = None
    temperature: float | None = None
    tools: list[str] | None = None
    description: str | None = None
    execution_mode: AgentExecutionMode | None = None
    max_steps: int | None = None
    require_approval: bool | None = None
