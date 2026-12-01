import json
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import StreamingResponse

from app.application.dtos.chat_dto import ResumeChatDTO, RunChatDTO
from app.application.use_cases.manage_agents import ManageAgentsUseCase
from app.application.use_cases.run_agent_chat import RunAgentChatUseCase
from app.domain.entities.user import User
from app.domain.exceptions import SessionNotFoundError
from app.domain.ports.conversation_repository import ConversationRepository
from app.presentation.dependencies import (
    get_conversation_repository,
    get_current_user,
    get_manage_agents_use_case,
    get_run_agent_chat_use_case,
    rate_limit_chat,
)
from app.presentation.schemas.chat_schema import (
    ChatRequest,
    ChatResumeRequest,
    MessageResponse,
    SessionResponse,
    SessionUpdateRequest,
)

router = APIRouter(prefix="/api/agents", tags=["chat"])


def _sse_response(session_id: UUID, stream, request: Request) -> StreamingResponse:
    async def sse_events():
        try:
            yield f"data: {json.dumps({'type': 'session', 'session_id': str(session_id)})}\n\n"
            async for event in stream:
                if await request.is_disconnected():
                    break
                data = {
                    "type": event.type,
                    "content": event.content,
                    "tool_name": event.tool_name,
                    "model_used": event.model_used,
                    "key_alias": event.key_alias,
                }
                yield f"data: {json.dumps(data)}\n\n"
        finally:
            aclose = getattr(stream, "aclose", None)
            if callable(aclose):
                await aclose()

    return StreamingResponse(sse_events(), media_type="text/event-stream")


@router.post("/{agent_id}/chat", dependencies=[Depends(rate_limit_chat)])
async def stream_chat(
    agent_id: UUID,
    payload: ChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    use_case: RunAgentChatUseCase = Depends(get_run_agent_chat_use_case),
) -> StreamingResponse:
    session_id, stream = await use_case.execute_stream(
        RunChatDTO(
            agent_id=agent_id,
            message=payload.message,
            session_id=payload.session_id,
            owner_id=current_user.id,
        )
    )
    return _sse_response(session_id, stream, request)


@router.post("/{agent_id}/chat/resume", dependencies=[Depends(rate_limit_chat)])
async def resume_chat(
    agent_id: UUID,
    payload: ChatResumeRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    use_case: RunAgentChatUseCase = Depends(get_run_agent_chat_use_case),
) -> StreamingResponse:
    session_id, stream = await use_case.execute_resume_stream(
        ResumeChatDTO(
            agent_id=agent_id,
            session_id=payload.session_id,
            approved=payload.approved,
            feedback=payload.feedback,
            owner_id=current_user.id,
        )
    )
    return _sse_response(session_id, stream, request)


@router.get("/{agent_id}/sessions", response_model=list[SessionResponse])
async def list_sessions(
    agent_id: UUID,
    current_user: User = Depends(get_current_user),
    agents_uc: ManageAgentsUseCase = Depends(get_manage_agents_use_case),
    repo: ConversationRepository = Depends(get_conversation_repository),
) -> list[SessionResponse]:
    await agents_uc.get_agent(agent_id, owner_id=current_user.id)
    sessions = await repo.list_sessions_by_agent(agent_id)
    return [
        SessionResponse(id=s.id, agent_id=s.agent_id, title=s.title, created_at=s.created_at)
        for s in sessions
    ]


@router.get("/sessions/{session_id}/messages", response_model=list[MessageResponse])
async def list_messages(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    agents_uc: ManageAgentsUseCase = Depends(get_manage_agents_use_case),
    repo: ConversationRepository = Depends(get_conversation_repository),
) -> list[MessageResponse]:
    session = await repo.get_session(session_id)
    if session is None:
        raise SessionNotFoundError(f"Session {session_id} not found.")
    await agents_uc.get_agent(session.agent_id, owner_id=current_user.id)
    messages = await repo.list_messages(session_id)
    return [
        MessageResponse(
            id=m.id,
            session_id=m.session_id,
            role=m.role,
            content=m.content,
            tool_name=m.tool_name,
            model_used=m.model_used,
            key_alias=m.key_alias,
            created_at=m.created_at,
        )
        for m in messages
    ]


@router.patch("/sessions/{session_id}", response_model=SessionResponse)
async def rename_session(
    session_id: UUID,
    payload: SessionUpdateRequest,
    current_user: User = Depends(get_current_user),
    agents_uc: ManageAgentsUseCase = Depends(get_manage_agents_use_case),
    repo: ConversationRepository = Depends(get_conversation_repository),
) -> SessionResponse:
    existing = await repo.get_session(session_id)
    if existing is None:
        raise SessionNotFoundError(f"Session {session_id} not found.")
    await agents_uc.get_agent(existing.agent_id, owner_id=current_user.id)
    session = await repo.rename_session(session_id, payload.title)
    if session is None:
        raise SessionNotFoundError(f"Session {session_id} not found.")
    return SessionResponse(
        id=session.id, agent_id=session.agent_id, title=session.title, created_at=session.created_at
    )


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    agents_uc: ManageAgentsUseCase = Depends(get_manage_agents_use_case),
    repo: ConversationRepository = Depends(get_conversation_repository),
) -> None:
    existing = await repo.get_session(session_id)
    if existing is None:
        raise SessionNotFoundError(f"Session {session_id} not found.")
    await agents_uc.get_agent(existing.agent_id, owner_id=current_user.id)
    deleted = await repo.delete_session(session_id)
    if not deleted:
        raise SessionNotFoundError(f"Session {session_id} not found.")
