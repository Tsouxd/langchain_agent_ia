from uuid import UUID

from fastapi import APIRouter, Body, Depends, status

from app.application.dtos.agent_dto import CreateAgentDTO, UpdateAgentDTO
from app.application.use_cases.manage_agents import ManageAgentsUseCase
from app.domain.entities.agent import AgentConfig
from app.domain.entities.user import User
from app.presentation.dependencies import get_current_user, get_manage_agents_use_case
from app.presentation.schemas.agent_schema import (
    AgentCreateRequest,
    AgentFromTemplateRequest,
    AgentResponse,
    AgentTemplateResponse,
    AgentUpdateRequest,
)

router = APIRouter(prefix="/api/agents", tags=["agents"])


def _to_response(agent: AgentConfig) -> AgentResponse:
    return AgentResponse(
        id=agent.id,
        name=agent.name,
        description=agent.description,
        system_prompt=agent.system_prompt,
        model_name=agent.model_name,
        auto_fallback=agent.auto_fallback,
        temperature=agent.temperature,
        tools=agent.tools,
        execution_mode=agent.execution_mode,
        max_steps=agent.max_steps,
        require_approval=agent.require_approval,
        created_at=agent.created_at,
        updated_at=agent.updated_at,
    )


@router.get("", response_model=list[AgentResponse])
async def list_agents(
    current_user: User = Depends(get_current_user),
    use_case: ManageAgentsUseCase = Depends(get_manage_agents_use_case),
) -> list[AgentResponse]:
    agents = await use_case.list_agents(owner_id=current_user.id)
    return [_to_response(agent) for agent in agents]


@router.get("/templates", response_model=list[AgentTemplateResponse])
async def list_agent_templates(
    _: User = Depends(get_current_user),
    use_case: ManageAgentsUseCase = Depends(get_manage_agents_use_case),
) -> list[AgentTemplateResponse]:
    return [
        AgentTemplateResponse(
            id=tpl.id,
            name=tpl.name,
            description=tpl.description,
            system_prompt=tpl.system_prompt,
            model_name=tpl.model_name,
            auto_fallback=tpl.auto_fallback,
            temperature=tpl.temperature,
            tools=list(tpl.tools),
            execution_mode=tpl.execution_mode,
            max_steps=tpl.max_steps,
            require_approval=tpl.require_approval,
            sample_prompts=list(tpl.sample_prompts),
        )
        for tpl in use_case.list_templates()
    ]


@router.post(
    "/from-template/{template_id}",
    response_model=AgentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_agent_from_template(
    template_id: str,
    payload: AgentFromTemplateRequest | None = Body(default=None),
    current_user: User = Depends(get_current_user),
    use_case: ManageAgentsUseCase = Depends(get_manage_agents_use_case),
) -> AgentResponse:
    agent = await use_case.create_from_template(
        template_id,
        owner_id=current_user.id,
        name_override=payload.name if payload else None,
    )
    return _to_response(agent)


@router.post("", response_model=AgentResponse, status_code=status.HTTP_201_CREATED)
async def create_agent(
    payload: AgentCreateRequest,
    current_user: User = Depends(get_current_user),
    use_case: ManageAgentsUseCase = Depends(get_manage_agents_use_case),
) -> AgentResponse:
    agent = await use_case.create_agent(
        CreateAgentDTO(
            owner_id=current_user.id,
            name=payload.name,
            description=payload.description,
            system_prompt=payload.system_prompt,
            model_name=payload.model_name,
            auto_fallback=payload.auto_fallback,
            temperature=payload.temperature,
            tools=payload.tools,
            execution_mode=payload.execution_mode,
            max_steps=payload.max_steps,
            require_approval=payload.require_approval,
        )
    )
    return _to_response(agent)


@router.get("/{agent_id}", response_model=AgentResponse)
async def get_agent(
    agent_id: UUID,
    current_user: User = Depends(get_current_user),
    use_case: ManageAgentsUseCase = Depends(get_manage_agents_use_case),
) -> AgentResponse:
    return _to_response(await use_case.get_agent(agent_id, owner_id=current_user.id))


@router.patch("/{agent_id}", response_model=AgentResponse)
async def update_agent(
    agent_id: UUID,
    payload: AgentUpdateRequest,
    current_user: User = Depends(get_current_user),
    use_case: ManageAgentsUseCase = Depends(get_manage_agents_use_case),
) -> AgentResponse:
    agent = await use_case.update_agent(
        agent_id,
        UpdateAgentDTO(
            name=payload.name,
            description=payload.description,
            system_prompt=payload.system_prompt,
            model_name=payload.model_name,
            auto_fallback=payload.auto_fallback,
            temperature=payload.temperature,
            tools=payload.tools,
            execution_mode=payload.execution_mode,
            max_steps=payload.max_steps,
            require_approval=payload.require_approval,
        ),
        owner_id=current_user.id,
    )
    return _to_response(agent)


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_agent(
    agent_id: UUID,
    current_user: User = Depends(get_current_user),
    use_case: ManageAgentsUseCase = Depends(get_manage_agents_use_case),
) -> None:
    await use_case.delete_agent(agent_id, owner_id=current_user.id)
