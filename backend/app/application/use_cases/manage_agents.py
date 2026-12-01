from datetime import datetime, timezone
from uuid import UUID

from app.application.dtos.agent_dto import CreateAgentDTO, UpdateAgentDTO
from app.domain.constants import AGENT_TEMPLATES, AgentTemplate
from app.domain.entities.agent import AgentConfig
from app.domain.exceptions import AgentNotFoundError, AuthorizationError
from app.domain.ports.agent_repository import AgentRepository


class ManageAgentsUseCase:
    """Application service handling CRUD operations for AI agents."""

    def __init__(self, repository: AgentRepository) -> None:
        self._repository = repository

    @staticmethod
    def list_templates() -> list[AgentTemplate]:
        return list(AGENT_TEMPLATES)

    async def create_from_template(
        self,
        template_id: str,
        *,
        owner_id: UUID | None = None,
        name_override: str | None = None,
    ) -> AgentConfig:
        template = next((t for t in AGENT_TEMPLATES if t.id == template_id), None)
        if template is None:
            raise AgentNotFoundError(f"Agent template '{template_id}' not found.")

        agent_name = (
            name_override.strip()
            if name_override and name_override.strip()
            else template.name
        )
        return await self.create_agent(
            CreateAgentDTO(
                owner_id=owner_id,
                name=agent_name,
                description=template.description,
                system_prompt=template.system_prompt,
                model_name=template.model_name,
                auto_fallback=template.auto_fallback,
                temperature=template.temperature,
                tools=list(template.tools),
                execution_mode=template.execution_mode,
                max_steps=template.max_steps,
                require_approval=template.require_approval,
            )
        )

    async def create_agent(self, dto: CreateAgentDTO) -> AgentConfig:
        agent = AgentConfig(
            owner_id=dto.owner_id,
            name=dto.name.strip(),
            description=dto.description.strip(),
            system_prompt=dto.system_prompt.strip(),
            model_name=dto.model_name,
            auto_fallback=dto.auto_fallback,
            temperature=dto.temperature,
            tools=list(dto.tools),
            execution_mode=dto.execution_mode,
            max_steps=dto.max_steps,
            require_approval=dto.require_approval,
        )
        return await self._repository.create(agent)

    async def get_agent(self, agent_id: UUID, *, owner_id: UUID | None = None) -> AgentConfig:
        agent = await self._repository.get_by_id(agent_id)
        if agent is None:
            raise AgentNotFoundError(f"Agent {agent_id} not found.")
        if owner_id is not None and agent.owner_id != owner_id:
            raise AuthorizationError("You do not have access to this agent.")
        return agent

    async def list_agents(self, *, owner_id: UUID | None = None) -> list[AgentConfig]:
        if owner_id is not None:
            return await self._repository.list_by_owner(owner_id)
        return await self._repository.list_all()

    async def update_agent(
        self, agent_id: UUID, dto: UpdateAgentDTO, *, owner_id: UUID | None = None
    ) -> AgentConfig:
        existing = await self.get_agent(agent_id, owner_id=owner_id)
        updated = AgentConfig(
            id=existing.id,
            owner_id=existing.owner_id,
            name=dto.name.strip() if dto.name is not None else existing.name,
            description=(
                dto.description.strip() if dto.description is not None else existing.description
            ),
            system_prompt=(
                dto.system_prompt.strip()
                if dto.system_prompt is not None
                else existing.system_prompt
            ),
            model_name=dto.model_name if dto.model_name is not None else existing.model_name,
            auto_fallback=(
                dto.auto_fallback if dto.auto_fallback is not None else existing.auto_fallback
            ),
            temperature=(
                dto.temperature if dto.temperature is not None else existing.temperature
            ),
            tools=list(dto.tools) if dto.tools is not None else existing.tools,
            execution_mode=(
                dto.execution_mode
                if dto.execution_mode is not None
                else existing.execution_mode
            ),
            max_steps=dto.max_steps if dto.max_steps is not None else existing.max_steps,
            require_approval=(
                dto.require_approval
                if dto.require_approval is not None
                else existing.require_approval
            ),
            created_at=existing.created_at,
            updated_at=datetime.now(timezone.utc),
        )
        return await self._repository.update(updated)

    async def delete_agent(self, agent_id: UUID, *, owner_id: UUID | None = None) -> None:
        await self.get_agent(agent_id, owner_id=owner_id)
        deleted = await self._repository.delete(agent_id)
        if not deleted:
            raise AgentNotFoundError(f"Agent {agent_id} not found.")
