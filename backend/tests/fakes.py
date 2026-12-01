from collections.abc import AsyncIterator
from uuid import UUID

from app.domain.entities.agent import AgentConfig
from app.domain.entities.conversation import AgentStreamEvent, ChatMessage, ConversationSession
from app.domain.entities.execution_log import ExecutionLog
from app.domain.entities.user import User
from app.domain.ports.agent_repository import AgentRepository
from app.domain.ports.conversation_repository import ConversationRepository
from app.domain.ports.execution_log_repository import ExecutionLogRepository
from app.domain.ports.llm_gateway import KeySlotStatus, LLMGateway
from app.domain.ports.user_repository import UserRepository


class InMemoryUserRepository(UserRepository):
    def __init__(self) -> None:
        self._users: dict[UUID, User] = {}

    async def create(self, user: User) -> User:
        self._users[user.id] = user
        return user

    async def get_by_id(self, user_id: UUID) -> User | None:
        return self._users.get(user_id)

    async def get_by_email(self, email: str) -> User | None:
        target = email.strip().lower()
        return next((u for u in self._users.values() if u.email == target), None)

    async def get_by_username(self, username: str) -> User | None:
        target = username.strip().lower()
        return next((u for u in self._users.values() if u.username.lower() == target), None)

    async def count(self) -> int:
        return len(self._users)


class InMemoryAgentRepository(AgentRepository):
    def __init__(self) -> None:
        self._items: dict[UUID, AgentConfig] = {}

    async def create(self, agent: AgentConfig) -> AgentConfig:
        self._items[agent.id] = agent
        return agent

    async def get_by_id(self, agent_id: UUID) -> AgentConfig | None:
        return self._items.get(agent_id)

    async def list_all(self) -> list[AgentConfig]:
        return list(self._items.values())

    async def list_by_owner(self, owner_id: UUID) -> list[AgentConfig]:
        return [a for a in self._items.values() if a.owner_id == owner_id]

    async def claim_unowned_agents(self, owner_id: UUID) -> int:
        claimed = 0
        for agent in self._items.values():
            if agent.owner_id is None:
                agent.owner_id = owner_id
                claimed += 1
        return claimed

    async def update(self, agent: AgentConfig) -> AgentConfig:
        self._items[agent.id] = agent
        return agent

    async def delete(self, agent_id: UUID) -> bool:
        return self._items.pop(agent_id, None) is not None


class InMemoryConversationRepository(ConversationRepository):
    def __init__(self) -> None:
        self._sessions: dict[UUID, ConversationSession] = {}
        self._messages: dict[UUID, list[ChatMessage]] = {}

    async def create_session(self, session: ConversationSession) -> ConversationSession:
        self._sessions[session.id] = session
        self._messages[session.id] = []
        return session

    async def get_session(self, session_id: UUID) -> ConversationSession | None:
        return self._sessions.get(session_id)

    async def list_sessions_by_agent(self, agent_id: UUID) -> list[ConversationSession]:
        return [s for s in self._sessions.values() if s.agent_id == agent_id]

    async def rename_session(self, session_id: UUID, title: str) -> ConversationSession | None:
        session = self._sessions.get(session_id)
        if session is None:
            return None
        session.title = title
        return session

    async def delete_session(self, session_id: UUID) -> bool:
        self._messages.pop(session_id, None)
        return self._sessions.pop(session_id, None) is not None

    async def add_message(self, message: ChatMessage) -> ChatMessage:
        self._messages.setdefault(message.session_id, []).append(message)
        return message

    async def list_messages(self, session_id: UUID) -> list[ChatMessage]:
        return list(self._messages.get(session_id, []))


class InMemoryExecutionLogRepository(ExecutionLogRepository):
    def __init__(self, agent_repo: InMemoryAgentRepository | None = None) -> None:
        self._logs: list[ExecutionLog] = []
        self._agent_repo = agent_repo

    async def add(self, log: ExecutionLog) -> ExecutionLog:
        self._logs.append(log)
        return log

    async def list_by_agent(self, agent_id: UUID, limit: int = 50) -> list[ExecutionLog]:
        return [log for log in reversed(self._logs) if log.agent_id == agent_id][:limit]

    async def list_by_owner(self, owner_id: UUID, limit: int = 50) -> list[ExecutionLog]:
        if self._agent_repo is None:
            return list(reversed(self._logs))[:limit]
        owned_ids = {a.id for a in await self._agent_repo.list_by_owner(owner_id)}
        return [log for log in reversed(self._logs) if log.agent_id in owned_ids][:limit]

    async def list_recent(self, limit: int = 50) -> list[ExecutionLog]:
        return list(reversed(self._logs))[:limit]


class FakeLLMGateway(LLMGateway):
    async def stream_agent_reply(
        self,
        agent: AgentConfig,
        history: list[ChatMessage],
        user_input: str,
        *,
        thread_id: str | None = None,
    ) -> AsyncIterator[AgentStreamEvent]:
        yield AgentStreamEvent(type="meta", model_used=agent.model_name, key_alias="Key #1")
        if agent.execution_mode == "autonomous":
            yield AgentStreamEvent(
                type="plan",
                content='{"steps":["Step 1","Step 2"],"current_step":0,"completed_steps":0,"status":"planned"}',
                model_used=agent.model_name,
                key_alias="Key #1",
            )
            if agent.require_approval:
                yield AgentStreamEvent(
                    type="interrupt",
                    content='{"question":"Approve report?","summary":"Collected data."}',
                    model_used=agent.model_name,
                    key_alias="Key #1",
                )
                yield AgentStreamEvent(type="done", model_used=agent.model_name, key_alias="Key #1")
                return
        yield AgentStreamEvent(
            type="tool_start",
            tool_name="calculator",
            content='{"expression": "2 + 2"}',
            model_used=agent.model_name,
            key_alias="Key #1",
        )
        yield AgentStreamEvent(
            type="tool_end",
            tool_name="calculator",
            content="4.0",
            model_used=agent.model_name,
            key_alias="Key #1",
        )
        yield AgentStreamEvent(
            type="token",
            content=f"Result for '{user_input}' is 4.0.",
            model_used=agent.model_name,
            key_alias="Key #1",
        )
        yield AgentStreamEvent(type="done", model_used=agent.model_name, key_alias="Key #1")

    async def stream_agent_resume(
        self,
        agent: AgentConfig,
        *,
        thread_id: str,
        approved: bool,
        feedback: str = "",
    ) -> AsyncIterator[AgentStreamEvent]:
        yield AgentStreamEvent(type="meta", model_used=agent.model_name, key_alias="Key #1")
        text = "Final autonomous report approved." if approved else "Autonomous execution cancelled."
        yield AgentStreamEvent(
            type="token",
            content=text,
            model_used=agent.model_name,
            key_alias="Key #1",
        )
        yield AgentStreamEvent(type="done", model_used=agent.model_name, key_alias="Key #1")

    def get_pool_status(self) -> list[KeySlotStatus]:
        return [
            KeySlotStatus(
                alias="Key #1",
                active=True,
                cooldown_remaining_seconds=0,
                total_requests=1,
                rate_limit_hits=0,
            )
        ]
