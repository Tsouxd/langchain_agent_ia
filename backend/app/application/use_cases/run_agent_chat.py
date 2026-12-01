import asyncio
from collections.abc import AsyncIterator
import time
from uuid import UUID

from app.application.dtos.chat_dto import ResumeChatDTO, RunChatDTO
from app.domain.entities.agent import AgentConfig
from app.domain.entities.conversation import (
    AgentStreamEvent,
    ChatMessage,
    ConversationSession,
)
from app.domain.entities.execution_log import ExecutionLog
from app.domain.exceptions import AgentNotFoundError, AuthorizationError, SessionNotFoundError
from app.domain.ports.agent_repository import AgentRepository
from app.domain.ports.conversation_repository import ConversationRepository
from app.domain.ports.execution_log_repository import ExecutionLogRepository
from app.domain.ports.llm_gateway import LLMGateway


class RunAgentChatUseCase:
    """Orchestrates conversation persistence, tool trace logging, and streaming execution."""

    def __init__(
        self,
        agent_repo: AgentRepository,
        conversation_repo: ConversationRepository,
        llm_gateway: LLMGateway,
        execution_log_repo: ExecutionLogRepository | None = None,
    ) -> None:
        self._agent_repo = agent_repo
        self._conversation_repo = conversation_repo
        self._llm_gateway = llm_gateway
        self._execution_log_repo = execution_log_repo

    async def execute_stream(
        self, dto: RunChatDTO
    ) -> tuple[UUID, AsyncIterator[AgentStreamEvent]]:
        agent = await self._agent_repo.get_by_id(dto.agent_id)
        if agent is None:
            raise AgentNotFoundError(f"Agent {dto.agent_id} not found.")
        if dto.owner_id is not None and agent.owner_id != dto.owner_id:
            raise AuthorizationError("You do not have access to this agent.")

        session = await self._resolve_session(dto.agent_id, dto.session_id, dto.message)
        history = await self._conversation_repo.list_messages(session.id)

        user_msg = ChatMessage(session_id=session.id, role="user", content=dto.message)
        await self._conversation_repo.add_message(user_msg)

        llm_stream = self._llm_gateway.stream_agent_reply(
            agent=agent,
            history=history,
            user_input=dto.message,
            thread_id=str(session.id),
        )
        return session.id, self._wrap_stream(agent=agent, session_id=session.id, llm_stream=llm_stream)

    async def execute_resume_stream(
        self, dto: ResumeChatDTO
    ) -> tuple[UUID, AsyncIterator[AgentStreamEvent]]:
        agent = await self._agent_repo.get_by_id(dto.agent_id)
        if agent is None:
            raise AgentNotFoundError(f"Agent {dto.agent_id} not found.")
        if dto.owner_id is not None and agent.owner_id != dto.owner_id:
            raise AuthorizationError("You do not have access to this agent.")

        session = await self._resolve_session(dto.agent_id, dto.session_id, "")
        decision_label = "Validation accordée" if dto.approved else "Validation refusée"
        feedback_suffix = f" ({dto.feedback.strip()})" if dto.feedback.strip() else ""
        await self._conversation_repo.add_message(
            ChatMessage(
                session_id=session.id,
                role="user",
                content=f"[{decision_label}{feedback_suffix}]",
            )
        )

        llm_stream = self._llm_gateway.stream_agent_resume(
            agent=agent,
            thread_id=str(session.id),
            approved=dto.approved,
            feedback=dto.feedback,
        )
        return session.id, self._wrap_stream(agent=agent, session_id=session.id, llm_stream=llm_stream)

    def _wrap_stream(
        self,
        *,
        agent: AgentConfig,
        session_id: UUID,
        llm_stream: AsyncIterator[AgentStreamEvent],
    ) -> AsyncIterator[AgentStreamEvent]:
        async def event_generator() -> AsyncIterator[AgentStreamEvent]:
            started_at = time.monotonic()
            full_reply: list[str] = []
            tools_called: list[str] = []
            model_used: str = agent.model_name
            key_alias: str = "unassigned"
            error_message: str | None = None
            completed = False
            interrupted = False

            try:
                async for event in llm_stream:
                    if event.type == "token":
                        full_reply.append(event.content)
                    elif event.type == "tool_end" and event.tool_name:
                        tools_called.append(event.tool_name)
                        await self._conversation_repo.add_message(
                            ChatMessage(
                                session_id=session_id,
                                role="tool",
                                tool_name=event.tool_name,
                                content=event.content,
                                model_used=event.model_used,
                                key_alias=event.key_alias,
                            )
                        )
                    elif event.type == "error":
                        error_message = event.content

                    if event.model_used:
                        model_used = event.model_used
                    if event.key_alias:
                        key_alias = event.key_alias
                    yield event
                completed = True
            except (asyncio.CancelledError, GeneratorExit):
                interrupted = True
                error_message = error_message or "Analysis stopped by user."
                raise
            finally:
                aclose = getattr(llm_stream, "aclose", None)
                if callable(aclose):
                    try:
                        await aclose()
                    except Exception:
                        pass

                if completed or interrupted:
                    assistant_text = "".join(full_reply).strip()
                    try:
                        if assistant_text:
                            persisted_content = (
                                f"{assistant_text}\n\n*[Analyse interrompue]*"
                                if interrupted and not completed
                                else assistant_text
                            )
                            await asyncio.shield(
                                self._conversation_repo.add_message(
                                    ChatMessage(
                                        session_id=session_id,
                                        role="assistant",
                                        content=persisted_content,
                                        model_used=model_used,
                                        key_alias=key_alias,
                                    )
                                )
                            )

                        if self._execution_log_repo is not None:
                            latency_ms = int((time.monotonic() - started_at) * 1000)
                            await asyncio.shield(
                                self._execution_log_repo.add(
                                    ExecutionLog(
                                        agent_id=agent.id,
                                        session_id=session_id,
                                        key_alias=key_alias,
                                        model_name=model_used,
                                        status="error" if error_message else "success",
                                        latency_ms=latency_ms,
                                        tools_called=tools_called,
                                        error_message=error_message,
                                    )
                                )
                            )
                    except Exception:
                        pass

        return event_generator()

    async def _resolve_session(
        self, agent_id: UUID, session_id: UUID | None, first_message: str
    ) -> ConversationSession:
        if session_id is None:
            title = first_message.strip()[:60] or "New conversation"
            return await self._conversation_repo.create_session(
                ConversationSession(agent_id=agent_id, title=title)
            )
        session = await self._conversation_repo.get_session(session_id)
        if session is None or session.agent_id != agent_id:
            raise SessionNotFoundError(f"Session {session_id} not found for agent {agent_id}.")
        return session
