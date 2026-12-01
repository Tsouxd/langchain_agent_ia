from collections.abc import AsyncIterator, Iterator
import json
from typing import Any

from langchain_core.callbacks import (
    AsyncCallbackManagerForLLMRun,
    CallbackManagerForLLMRun,
)
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
import pytest

from app.domain.constants import AVAILABLE_GEMINI_MODELS
from app.domain.entities.agent import AgentConfig
from app.infrastructure.langchain.gemini_agent_runner import GeminiAgentRunner
from app.infrastructure.langchain.key_pool import GeminiKeyPool


class _FakeToolCallingChatModel(BaseChatModel):
    responses: list[AIMessage]
    rate_limit_once: bool = False
    _call_index: int = 0
    _failed_once: bool = False

    @property
    def _llm_type(self) -> str:
        return "fake-tool-calling"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "_FakeToolCallingChatModel":
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        raise NotImplementedError

    async def _agenerate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        if self.rate_limit_once and not self._failed_once:
            self._failed_once = True
            raise RuntimeError("429 ResourceExhausted quota exceeded")
        msg = self.responses[min(self._call_index, len(self.responses) - 1)]
        self._call_index += 1
        return ChatResult(generations=[ChatGeneration(message=msg)])

    def _stream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        raise NotImplementedError

    async def _astream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        if self.rate_limit_once and not self._failed_once:
            self._failed_once = True
            raise RuntimeError("429 ResourceExhausted quota exceeded")
        msg = self.responses[min(self._call_index, len(self.responses) - 1)]
        self._call_index += 1
        chunk = AIMessageChunk(
            content=msg.content,
            id=msg.id,
            tool_call_chunks=[
                {
                    "name": tc["name"],
                    "args": json.dumps(tc["args"]),
                    "id": tc["id"],
                    "index": idx,
                    "type": "tool_call_chunk",
                }
                for idx, tc in enumerate(msg.tool_calls or [])
            ],
        )
        yield ChatGenerationChunk(message=chunk)


@pytest.mark.asyncio
async def test_langgraph_runner_executes_tool_loop_and_streams_events() -> None:
    pool = GeminiKeyPool([("Key #1", "secret-1")], cooldown_seconds=60)
    fake_llm = _FakeToolCallingChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "calculator", "args": {"expression": "6 * 7"}, "id": "call_1"}
                ],
            ),
            AIMessage(content="The answer is 42.0."),
        ]
    )

    runner = GeminiAgentRunner(pool, llm_factory=lambda *_: fake_llm)
    agent = AgentConfig(
        name="LangGraph Calc",
        system_prompt="Use calculator.",
        model_name=AVAILABLE_GEMINI_MODELS[0],
        tools=["calculator"],
    )

    events = [
        event
        async for event in runner.stream_agent_reply(agent=agent, history=[], user_input="6*7?")
    ]
    types = [e.type for e in events]
    assert types[0] == "meta"
    assert "tool_start" in types
    assert "tool_end" in types
    assert "token" in types
    assert types[-1] == "done"

    tool_end = next(e for e in events if e.type == "tool_end")
    assert tool_end.tool_name == "calculator"
    assert "42.0" in tool_end.content

    tokens = "".join(e.content for e in events if e.type == "token")
    assert "42.0" in tokens


@pytest.mark.asyncio
async def test_langgraph_runner_synthesizes_final_answer_on_recursion_limit() -> None:
    pool = GeminiKeyPool([("Key #1", "secret-1")], cooldown_seconds=60)
    fake_llm = _FakeToolCallingChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "calculator", "args": {"expression": "1 + 1"}, "id": "call_1"}
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "calculator", "args": {"expression": "2 + 2"}, "id": "call_2"}
                ],
            ),
            AIMessage(content="Synthèse finale: 2.0 obtenu."),
        ]
    )

    # recursion_limit=3 allows: agent (1) -> tools (2) -> agent (3) -> GraphRecursionError -> synthesis
    runner = GeminiAgentRunner(pool, llm_factory=lambda *_: fake_llm, recursion_limit=3)
    agent = AgentConfig(
        name="Loop Guard",
        system_prompt="Be helpful.",
        model_name=AVAILABLE_GEMINI_MODELS[0],
        tools=["calculator"],
    )

    events = [
        event
        async for event in runner.stream_agent_reply(agent=agent, history=[], user_input="loop")
    ]
    assert events[-1].type == "done"
    tokens = "".join(e.content for e in events if e.type == "token")
    assert "Synthèse finale" in tokens


@pytest.mark.asyncio
async def test_langgraph_runner_fails_over_on_429_before_tokens() -> None:
    pool = GeminiKeyPool(
        [("Key #1", "secret-1"), ("Key #2", "secret-2")],
        cooldown_seconds=60,
    )
    failing_llm = _FakeToolCallingChatModel(responses=[], rate_limit_once=True)
    healthy_llm = _FakeToolCallingChatModel(responses=[AIMessage(content="Recovered on Key #2")])

    call_count = 0

    def factory(model_name: str, api_key: str, temperature: float):
        nonlocal call_count
        call_count += 1
        return failing_llm if api_key == "secret-1" else healthy_llm

    runner = GeminiAgentRunner(pool, llm_factory=factory)
    agent = AgentConfig(
        name="Failover Agent",
        system_prompt="Be concise.",
        model_name=AVAILABLE_GEMINI_MODELS[0],
        auto_fallback=True,
        tools=[],
    )

    events = [
        event
        async for event in runner.stream_agent_reply(agent=agent, history=[], user_input="hi")
    ]
    assert call_count >= 2
    assert any(e.type == "token" and "Recovered on Key #2" in e.content for e in events)
    assert events[-1].type == "done"
    assert events[-1].key_alias == "Key #2"


@pytest.mark.asyncio
async def test_langgraph_autonomous_mode_plans_executes_interrupts_and_resumes() -> None:
    pool = GeminiKeyPool([("Key #1", "secret-1")], cooldown_seconds=60)
    fake_llm = _FakeToolCallingChatModel(
        responses=[
            # 1. planner
            AIMessage(content='["Calculer 6*7", "Vérifier le résultat"]'),
            # 2. executor step 1 -> tool call
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "calculator", "args": {"expression": "6 * 7"}, "id": "call_step1"}
                ],
            ),
            # 3. executor step 1 summary
            AIMessage(content="Le produit vaut 42.0."),
            # 4. critic -> done early
            AIMessage(content='{"done": true, "reason": "Objectif déjà atteint"}'),
            # 5. synthesizer after resume
            AIMessage(content="Rapport autonome validé : 42.0."),
        ]
    )

    runner = GeminiAgentRunner(pool, llm_factory=lambda *_: fake_llm)
    agent = AgentConfig(
        name="Autonomous Calc",
        system_prompt="Be thorough.",
        model_name=AVAILABLE_GEMINI_MODELS[0],
        tools=["calculator"],
        execution_mode="autonomous",
        max_steps=3,
        require_approval=True,
    )

    thread_id = "auto-thread-1"
    first_events = [
        event
        async for event in runner.stream_agent_reply(
            agent=agent,
            history=[],
            user_input="Calcule 6*7 et vérifie.",
            thread_id=thread_id,
        )
    ]

    assert any(e.type == "plan" for e in first_events)
    assert any(e.type == "tool_end" and "42.0" in e.content for e in first_events)
    assert any(e.type == "interrupt" for e in first_events)
    assert first_events[-1].type == "done"

    resumed_events = [
        event
        async for event in runner.stream_agent_resume(
            agent=agent,
            thread_id=thread_id,
            approved=True,
            feedback="Ajoute un titre",
        )
    ]
    tokens = "".join(e.content for e in resumed_events if e.type == "token")
    assert "Rapport autonome validé" in tokens
    assert resumed_events[-1].type == "done"
