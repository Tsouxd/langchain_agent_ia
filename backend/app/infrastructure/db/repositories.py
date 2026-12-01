from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.constants import AgentExecutionMode
from app.domain.entities.agent import AgentConfig
from app.domain.entities.conversation import ChatMessage, ConversationSession, MessageRole
from app.domain.entities.execution_log import ExecutionLog, ExecutionStatus
from app.domain.entities.user import User
from app.domain.ports.agent_repository import AgentRepository
from app.domain.ports.conversation_repository import ConversationRepository
from app.domain.ports.execution_log_repository import ExecutionLogRepository
from app.domain.ports.user_repository import UserRepository
from app.infrastructure.db.models import (
    AgentModel,
    ExecutionLogModel,
    MessageModel,
    SessionModel,
    UserModel,
)


def _normalize_legacy_tools(raw_tools: list[str] | None) -> list[str]:
    normalized: list[str] = []
    for tool_name in raw_tools or []:
        mapped = "web_scrape" if tool_name == "web_fetch" else tool_name
        if mapped not in normalized:
            normalized.append(mapped)
    return normalized


class PostgresUserRepository(UserRepository):
    """PostgreSQL implementation of UserRepository."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, user: User) -> User:
        row = UserModel(
            id=user.id,
            email=user.email,
            username=user.username,
            hashed_password=user.hashed_password,
            is_active=user.is_active,
            created_at=user.created_at,
        )
        self._session.add(row)
        await self._session.commit()
        await self._session.refresh(row)
        return self._to_entity(row)

    async def get_by_id(self, user_id: UUID) -> User | None:
        row = await self._session.get(UserModel, user_id)
        return self._to_entity(row) if row else None

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(UserModel).where(UserModel.email == email.strip().lower())
        result = await self._session.execute(stmt)
        row = result.scalar_one_or_none()
        return self._to_entity(row) if row else None

    async def get_by_username(self, username: str) -> User | None:
        stmt = select(UserModel).where(func.lower(UserModel.username) == username.strip().lower())
        result = await self._session.execute(stmt)
        row = result.scalar_one_or_none()
        return self._to_entity(row) if row else None

    async def count(self) -> int:
        stmt = select(func.count()).select_from(UserModel)
        result = await self._session.execute(stmt)
        return int(result.scalar_one())

    @staticmethod
    def _to_entity(row: UserModel) -> User:
        return User(
            id=row.id,
            email=row.email,
            username=row.username,
            hashed_password=row.hashed_password,
            is_active=row.is_active,
            created_at=row.created_at,
        )


class PostgresAgentRepository(AgentRepository):
    """PostgreSQL implementation of AgentRepository."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, agent: AgentConfig) -> AgentConfig:
        row = AgentModel(
            id=agent.id,
            owner_id=agent.owner_id,
            name=agent.name,
            description=agent.description,
            system_prompt=agent.system_prompt,
            model_name=agent.model_name,
            auto_fallback=agent.auto_fallback,
            temperature=agent.temperature,
            tools=list(agent.tools),
            execution_mode=agent.execution_mode,
            max_steps=agent.max_steps,
            require_approval=agent.require_approval,
            created_at=agent.created_at,
            updated_at=agent.updated_at,
        )
        self._session.add(row)
        await self._session.commit()
        await self._session.refresh(row)
        return self._to_entity(row)

    async def get_by_id(self, agent_id: UUID) -> AgentConfig | None:
        row = await self._session.get(AgentModel, agent_id)
        return self._to_entity(row) if row else None

    async def list_all(self) -> list[AgentConfig]:
        result = await self._session.execute(
            select(AgentModel).order_by(AgentModel.created_at.desc())
        )
        return [self._to_entity(row) for row in result.scalars().all()]

    async def list_by_owner(self, owner_id: UUID) -> list[AgentConfig]:
        result = await self._session.execute(
            select(AgentModel)
            .where(AgentModel.owner_id == owner_id)
            .order_by(AgentModel.created_at.desc())
        )
        return [self._to_entity(row) for row in result.scalars().all()]

    async def claim_unowned_agents(self, owner_id: UUID) -> int:
        stmt = (
            update(AgentModel)
            .where(AgentModel.owner_id.is_(None))
            .values(owner_id=owner_id)
        )
        result = await self._session.execute(stmt)
        await self._session.commit()
        return int(result.rowcount or 0)

    async def update(self, agent: AgentConfig) -> AgentConfig:
        row = await self._session.get(AgentModel, agent.id)
        if row is None:
            return await self.create(agent)
        row.owner_id = agent.owner_id
        row.name = agent.name
        row.description = agent.description
        row.system_prompt = agent.system_prompt
        row.model_name = agent.model_name
        row.auto_fallback = agent.auto_fallback
        row.temperature = agent.temperature
        row.tools = list(agent.tools)
        row.execution_mode = agent.execution_mode
        row.max_steps = agent.max_steps
        row.require_approval = agent.require_approval
        row.updated_at = agent.updated_at
        await self._session.commit()
        await self._session.refresh(row)
        return self._to_entity(row)

    async def delete(self, agent_id: UUID) -> bool:
        row = await self._session.get(AgentModel, agent_id)
        if row is None:
            return False
        await self._session.delete(row)
        await self._session.commit()
        return True

    @staticmethod
    def _to_entity(row: AgentModel) -> AgentConfig:
        mode: AgentExecutionMode = (
            "autonomous" if row.execution_mode == "autonomous" else "react"
        )
        return AgentConfig(
            id=row.id,
            owner_id=row.owner_id,
            name=row.name,
            description=row.description,
            system_prompt=row.system_prompt,
            model_name=row.model_name,
            auto_fallback=row.auto_fallback,
            temperature=row.temperature,
            tools=_normalize_legacy_tools(row.tools),
            execution_mode=mode,
            max_steps=max(1, min(int(row.max_steps or 4), 8)),
            require_approval=bool(row.require_approval),
            created_at=row.created_at,
            updated_at=row.updated_at,
        )


class PostgresConversationRepository(ConversationRepository):
    """PostgreSQL implementation of ConversationRepository."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_session(self, session: ConversationSession) -> ConversationSession:
        row = SessionModel(
            id=session.id,
            agent_id=session.agent_id,
            title=session.title,
            created_at=session.created_at,
        )
        self._session.add(row)
        await self._session.commit()
        await self._session.refresh(row)
        return self._to_session_entity(row)

    async def get_session(self, session_id: UUID) -> ConversationSession | None:
        row = await self._session.get(SessionModel, session_id)
        return self._to_session_entity(row) if row else None

    async def list_sessions_by_agent(self, agent_id: UUID) -> list[ConversationSession]:
        stmt = (
            select(SessionModel)
            .where(SessionModel.agent_id == agent_id)
            .order_by(SessionModel.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return [self._to_session_entity(row) for row in result.scalars().all()]

    async def rename_session(self, session_id: UUID, title: str) -> ConversationSession | None:
        row = await self._session.get(SessionModel, session_id)
        if row is None:
            return None
        row.title = title.strip()[:160] or row.title
        await self._session.commit()
        await self._session.refresh(row)
        return self._to_session_entity(row)

    async def delete_session(self, session_id: UUID) -> bool:
        row = await self._session.get(SessionModel, session_id)
        if row is None:
            return False
        await self._session.delete(row)
        await self._session.commit()
        return True

    async def add_message(self, message: ChatMessage) -> ChatMessage:
        row = MessageModel(
            id=message.id,
            session_id=message.session_id,
            role=message.role,
            content=message.content,
            tool_name=message.tool_name,
            model_used=message.model_used,
            key_alias=message.key_alias,
            created_at=message.created_at,
        )
        self._session.add(row)
        await self._session.commit()
        await self._session.refresh(row)
        return self._to_message_entity(row)

    async def list_messages(self, session_id: UUID) -> list[ChatMessage]:
        stmt = (
            select(MessageModel)
            .where(MessageModel.session_id == session_id)
            .order_by(MessageModel.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return [self._to_message_entity(row) for row in result.scalars().all()]

    @staticmethod
    def _to_session_entity(row: SessionModel) -> ConversationSession:
        return ConversationSession(
            id=row.id,
            agent_id=row.agent_id,
            title=row.title,
            created_at=row.created_at,
        )

    @staticmethod
    def _to_message_entity(row: MessageModel) -> ChatMessage:
        role: MessageRole = row.role  # type: ignore[assignment]
        return ChatMessage(
            id=row.id,
            session_id=row.session_id,
            role=role,
            content=row.content,
            tool_name=row.tool_name,
            model_used=row.model_used,
            key_alias=row.key_alias,
            created_at=row.created_at,
        )


class PostgresExecutionLogRepository(ExecutionLogRepository):
    """PostgreSQL implementation of ExecutionLogRepository."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, log: ExecutionLog) -> ExecutionLog:
        row = ExecutionLogModel(
            id=log.id,
            agent_id=log.agent_id,
            session_id=log.session_id,
            key_alias=log.key_alias,
            model_name=log.model_name,
            status=log.status,
            latency_ms=log.latency_ms,
            tools_called=list(log.tools_called),
            error_message=log.error_message,
            created_at=log.created_at,
        )
        self._session.add(row)
        await self._session.commit()
        await self._session.refresh(row)
        return self._to_entity(row)

    async def list_by_agent(self, agent_id: UUID, limit: int = 50) -> list[ExecutionLog]:
        stmt = (
            select(ExecutionLogModel)
            .where(ExecutionLogModel.agent_id == agent_id)
            .order_by(ExecutionLogModel.created_at.desc())
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return [self._to_entity(row) for row in result.scalars().all()]

    async def list_by_owner(self, owner_id: UUID, limit: int = 50) -> list[ExecutionLog]:
        stmt = (
            select(ExecutionLogModel)
            .join(AgentModel, ExecutionLogModel.agent_id == AgentModel.id)
            .where(AgentModel.owner_id == owner_id)
            .order_by(ExecutionLogModel.created_at.desc())
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return [self._to_entity(row) for row in result.scalars().all()]

    async def list_recent(self, limit: int = 50) -> list[ExecutionLog]:
        stmt = (
            select(ExecutionLogModel)
            .order_by(ExecutionLogModel.created_at.desc())
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return [self._to_entity(row) for row in result.scalars().all()]

    @staticmethod
    def _to_entity(row: ExecutionLogModel) -> ExecutionLog:
        status: ExecutionStatus = row.status  # type: ignore[assignment]
        return ExecutionLog(
            id=row.id,
            agent_id=row.agent_id,
            session_id=row.session_id,
            key_alias=row.key_alias,
            model_name=row.model_name,
            status=status,
            latency_ms=row.latency_ms,
            tools_called=list(row.tools_called or []),
            error_message=row.error_message,
            created_at=row.created_at,
        )
