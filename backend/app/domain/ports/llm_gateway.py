from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass

from app.domain.entities.agent import AgentConfig
from app.domain.entities.conversation import AgentStreamEvent, ChatMessage


@dataclass(frozen=True)
class KeySlotStatus:
    """Public health status of a single API key slot (never includes the secret)."""

    alias: str
    active: bool
    cooldown_remaining_seconds: int
    total_requests: int
    rate_limit_hits: int


class LLMGateway(ABC):
    """Port for executing an agent turn and inspecting the key pool."""

    @abstractmethod
    def stream_agent_reply(
        self,
        agent: AgentConfig,
        history: list[ChatMessage],
        user_input: str,
        *,
        thread_id: str | None = None,
    ) -> AsyncIterator[AgentStreamEvent]:
        """Stream events (tokens, tool calls, plan, interrupt, metadata) for a single turn."""

    async def stream_agent_resume(
        self,
        agent: AgentConfig,
        *,
        thread_id: str,
        approved: bool,
        feedback: str = "",
    ) -> AsyncIterator[AgentStreamEvent]:
        """Resume a paused autonomous execution after human approval/rejection."""
        yield AgentStreamEvent(
            type="error",
            content="Resume is not supported by this LLM gateway.",
        )

    @abstractmethod
    def get_pool_status(self) -> list[KeySlotStatus]:
        """Return current health and usage metrics for all configured API keys."""
