from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import UUID, uuid4

from app.domain.constants import (
    AVAILABLE_EXECUTION_MODES,
    AVAILABLE_GEMINI_MODELS,
    AVAILABLE_TOOL_NAMES,
    AgentExecutionMode,
)
from app.domain.exceptions import InvalidAgentConfigError


@dataclass
class AgentConfig:
    """Domain entity representing a configurable AI agent."""

    name: str
    system_prompt: str
    model_name: str = AVAILABLE_GEMINI_MODELS[0]
    auto_fallback: bool = True
    temperature: float = 0.3
    tools: list[str] = field(default_factory=list)
    description: str = ""
    execution_mode: AgentExecutionMode = "react"
    max_steps: int = 4
    require_approval: bool = False
    owner_id: UUID | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        """Enforce domain invariants on agent configuration."""
        if not self.name or not self.name.strip():
            raise InvalidAgentConfigError("Agent name cannot be empty.")
        if not self.system_prompt or not self.system_prompt.strip():
            raise InvalidAgentConfigError("System prompt cannot be empty.")
        if self.model_name not in AVAILABLE_GEMINI_MODELS:
            raise InvalidAgentConfigError(f"Unsupported model: {self.model_name}")
        if not 0.0 <= self.temperature <= 2.0:
            raise InvalidAgentConfigError("Temperature must be between 0.0 and 2.0.")
        if self.execution_mode not in AVAILABLE_EXECUTION_MODES:
            raise InvalidAgentConfigError(f"Unsupported execution mode: {self.execution_mode}")
        if not 1 <= self.max_steps <= 8:
            raise InvalidAgentConfigError("max_steps must be between 1 and 8.")
        invalid_tools = [t for t in self.tools if t not in AVAILABLE_TOOL_NAMES]
        if invalid_tools:
            raise InvalidAgentConfigError(f"Unsupported tools: {', '.join(invalid_tools)}")
