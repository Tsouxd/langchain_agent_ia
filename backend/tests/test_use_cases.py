import pytest

from app.application.dtos.agent_dto import CreateAgentDTO, UpdateAgentDTO
from app.application.dtos.chat_dto import RunChatDTO
from app.application.use_cases.manage_agents import ManageAgentsUseCase
from app.application.use_cases.run_agent_chat import RunAgentChatUseCase
from app.domain.constants import AVAILABLE_GEMINI_MODELS
from app.domain.entities.conversation import AgentStreamEvent
from app.domain.exceptions import AgentNotFoundError
from tests.fakes import (
    FakeLLMGateway,
    InMemoryAgentRepository,
    InMemoryConversationRepository,
    InMemoryExecutionLogRepository,
)


class _SlowFakeLLMGateway(FakeLLMGateway):
    def __init__(self) -> None:
        self.closed = False

    async def stream_agent_reply(self, agent, history, user_input, *, thread_id=None):
        try:
            yield AgentStreamEvent(type="meta", model_used=agent.model_name, key_alias="Key #1")
            yield AgentStreamEvent(
                type="token",
                content="Partial output",
                model_used=agent.model_name,
                key_alias="Key #1",
            )
            yield AgentStreamEvent(
                type="token",
                content=" should not be read",
                model_used=agent.model_name,
                key_alias="Key #1",
            )
        finally:
            self.closed = True


@pytest.mark.asyncio
async def test_manage_agents_crud() -> None:
    repo = InMemoryAgentRepository()
    use_case = ManageAgentsUseCase(repo)

    created = await use_case.create_agent(
        CreateAgentDTO(
            name="Veille Tech",
            system_prompt="Be concise.",
            model_name=AVAILABLE_GEMINI_MODELS[0],
            tools=["calculator"],
        )
    )
    assert created.name == "Veille Tech"
    assert len(await use_case.list_agents()) == 1

    updated = await use_case.update_agent(created.id, UpdateAgentDTO(name="Veille v2"))
    assert updated.name == "Veille v2"

    await use_case.delete_agent(created.id)
    with pytest.raises(AgentNotFoundError):
        await use_case.get_agent(created.id)


@pytest.mark.asyncio
async def test_manage_agents_create_from_template() -> None:
    repo = InMemoryAgentRepository()
    use_case = ManageAgentsUseCase(repo)

    templates = use_case.list_templates()
    assert any(t.id == "web-scraper" for t in templates)

    created = await use_case.create_from_template("web-scraper", name_override="Mon Scraper Test")
    assert created.name == "Mon Scraper Test"
    assert "web_scrape" in created.tools
    assert "web_crawl" in created.tools

    with pytest.raises(AgentNotFoundError):
        await use_case.create_from_template("unknown-template")


@pytest.mark.asyncio
async def test_run_agent_chat_persists_messages_and_execution_log() -> None:
    agent_repo = InMemoryAgentRepository()
    conv_repo = InMemoryConversationRepository()
    log_repo = InMemoryExecutionLogRepository()
    llm = FakeLLMGateway()

    agent_uc = ManageAgentsUseCase(agent_repo)
    agent = await agent_uc.create_agent(
        CreateAgentDTO(
            name="Math Helper",
            system_prompt="Solve math.",
            model_name=AVAILABLE_GEMINI_MODELS[0],
            tools=["calculator"],
        )
    )

    chat_uc = RunAgentChatUseCase(agent_repo, conv_repo, llm, log_repo)
    session_id, stream = await chat_uc.execute_stream(
        RunChatDTO(agent_id=agent.id, message="What is 2 + 2?")
    )

    events = [event async for event in stream]
    assert any(e.type == "token" and "4.0" in e.content for e in events)

    messages = await conv_repo.list_messages(session_id)
    assert [m.role for m in messages] == ["user", "tool", "assistant"]
    assert messages[1].tool_name == "calculator"

    logs = await log_repo.list_by_agent(agent.id)
    assert len(logs) == 1
    assert logs[0].status == "success"
    assert logs[0].tools_called == ["calculator"]
    assert logs[0].key_alias == "Key #1"


@pytest.mark.asyncio
async def test_run_agent_chat_stop_closes_stream_and_persists_partial_reply() -> None:
    agent_repo = InMemoryAgentRepository()
    conv_repo = InMemoryConversationRepository()
    log_repo = InMemoryExecutionLogRepository()
    llm = _SlowFakeLLMGateway()

    agent_uc = ManageAgentsUseCase(agent_repo)
    agent = await agent_uc.create_agent(
        CreateAgentDTO(
            name="Scraper Helper",
            system_prompt="Scrape sites.",
            model_name=AVAILABLE_GEMINI_MODELS[0],
            tools=["web_scrape"],
        )
    )

    chat_uc = RunAgentChatUseCase(agent_repo, conv_repo, llm, log_repo)
    session_id, stream = await chat_uc.execute_stream(
        RunChatDTO(agent_id=agent.id, message="Scrape example.com")
    )

    first = await anext(stream)
    second = await anext(stream)
    assert first.type == "meta"
    assert second.type == "token"
    await stream.aclose()

    assert llm.closed is True
    messages = await conv_repo.list_messages(session_id)
    assert [m.role for m in messages] == ["user", "assistant"]
    assert "Partial output" in messages[1].content
    assert "[Analyse interrompue]" in messages[1].content

    logs = await log_repo.list_by_agent(agent.id)
    assert len(logs) == 1
    assert logs[0].status == "error"
    assert logs[0].error_message == "Analysis stopped by user."
