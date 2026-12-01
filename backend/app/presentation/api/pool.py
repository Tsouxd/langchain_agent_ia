from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.application.use_cases.manage_agents import ManageAgentsUseCase
from app.domain.constants import AVAILABLE_GEMINI_MODELS, AVAILABLE_TOOL_NAMES
from app.domain.entities.user import User
from app.domain.ports.execution_log_repository import ExecutionLogRepository
from app.domain.ports.llm_gateway import LLMGateway
from app.infrastructure.langchain.tools_registry import list_tool_metadata
from app.presentation.dependencies import (
    get_current_user,
    get_execution_log_repository,
    get_llm_gateway,
    get_manage_agents_use_case,
)
from app.presentation.schemas.pool_schema import (
    ExecutionLogResponse,
    KeySlotStatusResponse,
    PoolOverviewResponse,
    ToolMetadataResponse,
)

router = APIRouter(prefix="/api/pool", tags=["pool"])


@router.get("/status", response_model=PoolOverviewResponse)
async def get_pool_status(
    _: User = Depends(get_current_user),
    llm_gateway: LLMGateway = Depends(get_llm_gateway),
) -> PoolOverviewResponse:
    statuses = llm_gateway.get_pool_status()
    return PoolOverviewResponse(
        total_keys=len(statuses),
        available_models=list(AVAILABLE_GEMINI_MODELS),
        available_tools=list(AVAILABLE_TOOL_NAMES),
        keys=[
            KeySlotStatusResponse(
                alias=s.alias,
                active=s.active,
                cooldown_remaining_seconds=s.cooldown_remaining_seconds,
                total_requests=s.total_requests,
                rate_limit_hits=s.rate_limit_hits,
            )
            for s in statuses
        ],
    )


@router.get("/tools", response_model=list[ToolMetadataResponse])
async def get_available_tools(
    _: User = Depends(get_current_user),
) -> list[ToolMetadataResponse]:
    return [ToolMetadataResponse(**item) for item in list_tool_metadata()]


@router.get("/logs", response_model=list[ExecutionLogResponse])
async def list_execution_logs(
    agent_id: UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    agents_uc: ManageAgentsUseCase = Depends(get_manage_agents_use_case),
    repo: ExecutionLogRepository = Depends(get_execution_log_repository),
) -> list[ExecutionLogResponse]:
    if agent_id is not None:
        await agents_uc.get_agent(agent_id, owner_id=current_user.id)
        logs = await repo.list_by_agent(agent_id, limit=limit)
    else:
        logs = await repo.list_by_owner(current_user.id, limit=limit)
    return [
        ExecutionLogResponse(
            id=log.id,
            agent_id=log.agent_id,
            session_id=log.session_id,
            key_alias=log.key_alias,
            model_name=log.model_name,
            status=log.status,
            latency_ms=log.latency_ms,
            tools_called=log.tools_called,
            error_message=log.error_message,
            created_at=log.created_at,
        )
        for log in logs
    ]
