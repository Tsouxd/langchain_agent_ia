from collections.abc import AsyncIterator, Callable
import json
import re
from typing import Any, TypedDict
from uuid import uuid4

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.runnables import RunnableConfig
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.config import get_stream_writer
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import Command, interrupt

from app.domain.entities.agent import AgentConfig
from app.domain.entities.conversation import AgentStreamEvent, ChatMessage
from app.domain.ports.llm_gateway import KeySlotStatus, LLMGateway
from app.infrastructure.langchain.key_pool import GeminiKeyPool
from app.infrastructure.langchain.tools_registry import resolve_tools
from app.infrastructure.security.sanitizers import redact_secrets

_GRAPH_RECURSION_LIMIT = 21  # Up to 10 agent <-> tool cycles before final synthesis
_STEP_RECURSION_LIMIT = 11  # Up to 5 tool cycles per autonomous step

LLMFactory = Callable[[str, str, float], BaseChatModel]


class AutonomousState(TypedDict):
    goal: str
    history_messages: list[BaseMessage]
    plan: list[str]
    current_step: int
    findings: list[str]
    max_steps: int
    require_approval: bool
    approved: bool | None
    feedback: str
    done: bool
    final_answer: str


def _default_llm_factory(model_name: str, api_key: str, temperature: float) -> BaseChatModel:
    return ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=api_key,
        temperature=temperature,
    )


def _is_rate_limit_error(exc: Exception) -> bool:
    message = str(exc).lower()
    return "429" in message or "resourceexhausted" in message or "quota" in message


def _format_tool_error(exc: Exception) -> str:
    return f"Tool execution error: {redact_secrets(str(exc))}"


def _to_langchain_messages(history: list[ChatMessage], user_input: str) -> list[BaseMessage]:
    messages: list[BaseMessage] = []
    for msg in history:
        if msg.role == "user":
            messages.append(HumanMessage(content=msg.content))
        elif msg.role == "assistant":
            messages.append(AIMessage(content=msg.content))
    messages.append(HumanMessage(content=user_input))
    return messages


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in content
        ]
        return "".join(parts)
    return str(content or "")


def _parse_plan_steps(raw_text: str, goal: str, max_steps: int) -> list[str]:
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    bracket_match = re.search(r"\[.*\]", cleaned, re.DOTALL)
    if bracket_match:
        try:
            parsed = json.loads(bracket_match.group(0))
            if isinstance(parsed, list):
                steps = [str(item).strip() for item in parsed if str(item).strip()]
                if steps:
                    return steps[:max_steps]
        except json.JSONDecodeError:
            pass

    line_steps: list[str] = []
    for line in cleaned.splitlines():
        stripped = re.sub(r"^\s*(?:\d+[.)]|[-*•])\s*", "", line).strip()
        if stripped and len(stripped) > 3:
            line_steps.append(stripped)
    if line_steps:
        return line_steps[:max_steps]
    return [goal.strip() or "Exécuter l'objectif demandé"]


def _parse_critic_decision(raw_text: str) -> tuple[bool, str]:
    cleaned = raw_text.strip()
    brace_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if brace_match:
        try:
            parsed = json.loads(brace_match.group(0))
            if isinstance(parsed, dict):
                return bool(parsed.get("done", False)), str(parsed.get("reason", "")).strip()
        except json.JSONDecodeError:
            pass
    return False, ""


class GeminiAgentRunner(LLMGateway):
    """LangGraph + Google AI Studio implementation supporting ReAct and Autonomous modes."""

    def __init__(
        self,
        key_pool: GeminiKeyPool,
        llm_factory: LLMFactory | None = None,
        recursion_limit: int = _GRAPH_RECURSION_LIMIT,
    ) -> None:
        self._key_pool = key_pool
        self._llm_factory = llm_factory or _default_llm_factory
        self._recursion_limit = max(3, recursion_limit)
        self._checkpointer = InMemorySaver()

    def get_pool_status(self) -> list[KeySlotStatus]:
        return self._key_pool.get_status()

    async def stream_agent_reply(
        self,
        agent: AgentConfig,
        history: list[ChatMessage],
        user_input: str,
        *,
        thread_id: str | None = None,
    ) -> AsyncIterator[AgentStreamEvent]:
        candidates = self._key_pool.iter_candidates(agent.model_name, agent.auto_fallback)
        last_error: Exception | None = None

        for alias, secret, model_name in candidates:
            emitted_tokens = False
            try:
                if agent.execution_mode == "autonomous":
                    async for event in self._run_autonomous_with_candidate(
                        agent=agent,
                        history=history,
                        user_input=user_input,
                        alias=alias,
                        secret=secret,
                        model_name=model_name,
                        thread_id=thread_id or str(uuid4()),
                    ):
                        if event.type in {"token", "plan", "interrupt"}:
                            emitted_tokens = True
                        yield event
                else:
                    async for event in self._run_with_candidate(
                        agent=agent,
                        history=history,
                        user_input=user_input,
                        alias=alias,
                        secret=secret,
                        model_name=model_name,
                    ):
                        if event.type == "token":
                            emitted_tokens = True
                        yield event
                self._key_pool.mark_success(alias)
                yield AgentStreamEvent(type="done", model_used=model_name, key_alias=alias)
                return
            except Exception as exc:
                last_error = exc
                if _is_rate_limit_error(exc) and not emitted_tokens:
                    self._key_pool.mark_rate_limited(alias, model_name)
                    continue
                yield AgentStreamEvent(
                    type="error",
                    content=redact_secrets(str(exc)),
                    model_used=model_name,
                    key_alias=alias,
                )
                return

        yield AgentStreamEvent(
            type="error",
            content=f"All Gemini keys/models failed. Last error: {redact_secrets(str(last_error))}",
        )

    async def stream_agent_resume(
        self,
        agent: AgentConfig,
        *,
        thread_id: str,
        approved: bool,
        feedback: str = "",
    ) -> AsyncIterator[AgentStreamEvent]:
        candidates = self._key_pool.iter_candidates(agent.model_name, agent.auto_fallback)
        last_error: Exception | None = None

        for alias, secret, model_name in candidates:
            emitted_tokens = False
            try:
                tools = resolve_tools(agent.tools)
                llm = self._llm_factory(model_name, secret, agent.temperature)
                graph = self._build_autonomous_graph(
                    llm=llm,
                    system_prompt=agent.system_prompt,
                    tools=tools,
                    model_name=model_name,
                    alias=alias,
                )
                config: RunnableConfig = {
                    "configurable": {"thread_id": thread_id},
                    "recursion_limit": max(self._recursion_limit, agent.max_steps * 4 + 6),
                }
                snapshot = await graph.aget_state(config)
                if not snapshot.next:
                    yield AgentStreamEvent(
                        type="error",
                        content=(
                            "Aucun point de reprise autonome actif pour cette session. "
                            "Relancez une demande."
                        ),
                        model_used=model_name,
                        key_alias=alias,
                    )
                    return

                yield AgentStreamEvent(type="meta", model_used=model_name, key_alias=alias)
                async for event in self._stream_autonomous_graph(
                    graph=graph,
                    graph_input=Command(resume={"approved": approved, "feedback": feedback.strip()}),
                    config=config,
                    model_name=model_name,
                    alias=alias,
                ):
                    if event.type == "token":
                        emitted_tokens = True
                    yield event

                self._key_pool.mark_success(alias)
                yield AgentStreamEvent(type="done", model_used=model_name, key_alias=alias)
                return
            except Exception as exc:
                last_error = exc
                if _is_rate_limit_error(exc) and not emitted_tokens:
                    self._key_pool.mark_rate_limited(alias, model_name)
                    continue
                yield AgentStreamEvent(
                    type="error",
                    content=redact_secrets(str(exc)),
                    model_used=model_name,
                    key_alias=alias,
                )
                return

        yield AgentStreamEvent(
            type="error",
            content=f"All Gemini keys/models failed. Last error: {redact_secrets(str(last_error))}",
        )

    def _build_graph(self, llm: BaseChatModel, system_prompt: str, tools: list[Any]):
        runnable = llm.bind_tools(tools) if tools else llm

        async def call_model(
            state: MessagesState, config: RunnableConfig
        ) -> dict[str, list[BaseMessage]]:
            prompt_messages: list[BaseMessage] = [
                SystemMessage(content=system_prompt),
                *state["messages"],
            ]
            response = await runnable.ainvoke(prompt_messages, config)
            return {"messages": [response]}

        builder = StateGraph(MessagesState)
        builder.add_node("agent", call_model)
        builder.add_edge(START, "agent")

        if tools:
            builder.add_node("tools", ToolNode(tools, handle_tool_errors=_format_tool_error))
            builder.add_conditional_edges(
                "agent",
                tools_condition,
                {"tools": "tools", "__end__": END},
            )
            builder.add_edge("tools", "agent")
        else:
            builder.add_edge("agent", END)

        return builder.compile()

    def _build_autonomous_graph(
        self,
        *,
        llm: BaseChatModel,
        system_prompt: str,
        tools: list[Any],
        model_name: str,
        alias: str,
    ):
        react_subgraph = self._build_graph(llm, system_prompt, tools)

        async def planner_node(state: AutonomousState) -> dict[str, Any]:
            writer = get_stream_writer()
            tool_names = ", ".join(t.name for t in tools) if tools else "aucun outil"
            planning_prompt = (
                f"Objectif utilisateur : {state['goal']}\n"
                f"Outils disponibles : {tool_names}\n\n"
                f"Décompose cet objectif en un plan concis de 1 à {state['max_steps']} "
                "étapes actionnables. Réponds UNIQUEMENT par un tableau JSON de chaînes "
                "de caractères, par exemple : [\"Étape 1...\", \"Étape 2...\"]"
            )
            response = await llm.ainvoke(
                [
                    SystemMessage(content=system_prompt),
                    *state["history_messages"],
                    HumanMessage(content=planning_prompt),
                ]
            )
            steps = _parse_plan_steps(_extract_text(response.content), state["goal"], state["max_steps"])
            writer(
                AgentStreamEvent(
                    type="plan",
                    content=json.dumps(
                        {
                            "steps": steps,
                            "current_step": 0,
                            "completed_steps": 0,
                            "status": "planned",
                        },
                        ensure_ascii=False,
                    ),
                    model_used=model_name,
                    key_alias=alias,
                )
            )
            return {
                "plan": steps,
                "current_step": 0,
                "findings": [],
                "done": False,
                "approved": None,
                "feedback": "",
            }

        async def executor_node(state: AutonomousState) -> dict[str, Any]:
            writer = get_stream_writer()
            idx = state["current_step"]
            steps = state["plan"]
            task = steps[idx]

            writer(
                AgentStreamEvent(
                    type="plan",
                    content=json.dumps(
                        {
                            "steps": steps,
                            "current_step": idx,
                            "completed_steps": idx,
                            "status": "running",
                        },
                        ensure_ascii=False,
                    ),
                    model_used=model_name,
                    key_alias=alias,
                )
            )

            prior_context = (
                "\n".join(state["findings"])
                if state["findings"]
                else "Aucun résultat collecté pour le moment."
            )
            step_prompt = (
                f"Objectif global : {state['goal']}\n"
                f"Résultats déjà collectés :\n{prior_context}\n\n"
                f"Exécute maintenant uniquement l'étape {idx + 1}/{len(steps)} : {task}\n"
                "Utilise tes outils si besoin et résume factuellement ce que tu as obtenu."
            )

            step_chunks: list[str] = []
            step_final_messages: list[BaseMessage] = []

            try:
                async for mode, payload in react_subgraph.astream(
                    {"messages": [HumanMessage(content=step_prompt)]},
                    config={"recursion_limit": _STEP_RECURSION_LIMIT},
                    stream_mode=["updates"],
                ):
                    if mode == "updates" and isinstance(payload, dict):
                        if "agent" in payload:
                            for msg in payload["agent"].get("messages", []):
                                step_final_messages.append(msg)
                                if isinstance(msg, AIMessage):
                                    if msg.tool_calls:
                                        for call in msg.tool_calls:
                                            writer(
                                                AgentStreamEvent(
                                                    type="tool_start",
                                                    tool_name=call["name"],
                                                    content=json.dumps(call.get("args", {})),
                                                    model_used=model_name,
                                                    key_alias=alias,
                                                )
                                            )
                                    else:
                                        txt = _extract_text(msg.content).strip()
                                        if txt:
                                            step_chunks.append(txt)
                        if "tools" in payload:
                            for msg in payload["tools"].get("messages", []):
                                step_final_messages.append(msg)
                                if isinstance(msg, ToolMessage):
                                    writer(
                                        AgentStreamEvent(
                                            type="tool_end",
                                            tool_name=msg.name,
                                            content=redact_secrets(str(msg.content))[:500],
                                            model_used=model_name,
                                            key_alias=alias,
                                        )
                                    )
            except GraphRecursionError:
                step_chunks.append("Limite d'appels d'outils atteinte sur cette étape.")

            step_summary = "\n".join(step_chunks).strip()
            if not step_summary:
                last_tool_outputs = [
                    redact_secrets(str(m.content))[:300]
                    for m in step_final_messages
                    if isinstance(m, ToolMessage)
                ]
                step_summary = (
                    " ; ".join(last_tool_outputs) if last_tool_outputs else "Étape exécutée."
                )

            finding = f"### Étape {idx + 1} : {task}\n{step_summary}"
            return {
                "findings": [*state["findings"], finding],
                "current_step": idx + 1,
            }

        async def critic_node(state: AutonomousState) -> dict[str, Any]:
            writer = get_stream_writer()
            completed = state["current_step"]
            total = len(state["plan"])
            done = completed >= total or completed >= state["max_steps"]

            if not done:
                critic_prompt = (
                    f"Objectif : {state['goal']}\n"
                    f"Étapes exécutées ({completed}/{total}) :\n"
                    + "\n".join(state["findings"])
                    + f"\nProchaine étape prévue : {state['plan'][completed]}\n\n"
                    "L'objectif est-il déjà entièrement satisfait sans exécuter les étapes restantes ? "
                    'Réponds uniquement en JSON : {"done": true/false, "reason": "..."}'
                )
                response = await llm.ainvoke([HumanMessage(content=critic_prompt)])
                done, _reason = _parse_critic_decision(_extract_text(response.content))

            writer(
                AgentStreamEvent(
                    type="plan",
                    content=json.dumps(
                        {
                            "steps": state["plan"],
                            "current_step": completed,
                            "completed_steps": completed,
                            "status": "awaiting_approval" if (done and state["require_approval"]) else ("synthesizing" if done else "running"),
                        },
                        ensure_ascii=False,
                    ),
                    model_used=model_name,
                    key_alias=alias,
                )
            )
            return {"done": done}

        def route_after_critic(state: AutonomousState) -> str:
            if not state["done"]:
                return "executor"
            if state["require_approval"]:
                return "approval"
            return "synthesizer"

        async def approval_node(state: AutonomousState) -> dict[str, Any]:
            findings_preview = "\n\n".join(state["findings"])[:1200]
            decision = interrupt(
                {
                    "question": "Les étapes autonomes sont terminées. Validez-vous la génération du rapport final ?",
                    "goal": state["goal"],
                    "steps_completed": state["current_step"],
                    "total_steps": len(state["plan"]),
                    "summary": findings_preview,
                }
            )
            if isinstance(decision, dict):
                return {
                    "approved": bool(decision.get("approved", False)),
                    "feedback": str(decision.get("feedback", "")).strip(),
                }
            return {"approved": bool(decision), "feedback": ""}

        async def synthesizer_node(state: AutonomousState) -> dict[str, Any]:
            writer = get_stream_writer()
            if state["require_approval"] and state["approved"] is False:
                reason = f" ({state['feedback']})" if state["feedback"] else ""
                cancelled_text = (
                    f"Analyse autonome interrompue : validation refusée par l'utilisateur{reason}."
                )
                writer(
                    AgentStreamEvent(
                        type="token",
                        content=cancelled_text,
                        model_used=model_name,
                        key_alias=alias,
                    )
                )
                writer(
                    AgentStreamEvent(
                        type="plan",
                        content=json.dumps(
                            {
                                "steps": state["plan"],
                                "current_step": state["current_step"],
                                "completed_steps": state["current_step"],
                                "status": "cancelled",
                            },
                            ensure_ascii=False,
                        ),
                        model_used=model_name,
                        key_alias=alias,
                    )
                )
                return {"final_answer": cancelled_text}

            feedback_line = (
                f"\nConsigne utilisateur lors de la validation : {state['feedback']}"
                if state["feedback"]
                else ""
            )
            synthesis_prompt = (
                f"Objectif initial : {state['goal']}\n"
                f"{feedback_line}\n\n"
                "Résultats collectés par les étapes autonomes :\n"
                + "\n\n".join(state["findings"])
                + "\n\nRédige maintenant le rapport final complet, clair et structuré en Markdown."
            )

            full_parts: list[str] = []
            async for chunk in llm.astream(
                [SystemMessage(content=system_prompt), HumanMessage(content=synthesis_prompt)]
            ):
                token_text = _extract_text(chunk.content)
                if token_text:
                    full_parts.append(token_text)
                    writer(
                        AgentStreamEvent(
                            type="token",
                            content=token_text,
                            model_used=model_name,
                            key_alias=alias,
                        )
                    )

            writer(
                AgentStreamEvent(
                    type="plan",
                    content=json.dumps(
                        {
                            "steps": state["plan"],
                            "current_step": state["current_step"],
                            "completed_steps": len(state["plan"]),
                            "status": "done",
                        },
                        ensure_ascii=False,
                    ),
                    model_used=model_name,
                    key_alias=alias,
                )
            )
            return {"final_answer": "".join(full_parts)}

        builder = StateGraph(AutonomousState)
        builder.add_node("planner", planner_node)
        builder.add_node("executor", executor_node)
        builder.add_node("critic", critic_node)
        builder.add_node("approval", approval_node)
        builder.add_node("synthesizer", synthesizer_node)

        builder.add_edge(START, "planner")
        builder.add_edge("planner", "executor")
        builder.add_edge("executor", "critic")
        builder.add_conditional_edges(
            "critic",
            route_after_critic,
            {
                "executor": "executor",
                "approval": "approval",
                "synthesizer": "synthesizer",
            },
        )
        builder.add_edge("approval", "synthesizer")
        builder.add_edge("synthesizer", END)

        return builder.compile(checkpointer=self._checkpointer)

    async def _stream_autonomous_graph(
        self,
        *,
        graph: Any,
        graph_input: Any,
        config: RunnableConfig,
        model_name: str,
        alias: str,
    ) -> AsyncIterator[AgentStreamEvent]:
        async for mode, payload in graph.astream(
            graph_input,
            config=config,
            stream_mode=["custom", "updates"],
        ):
            if mode == "custom" and isinstance(payload, AgentStreamEvent):
                yield payload
            elif mode == "updates" and isinstance(payload, dict) and "__interrupt__" in payload:
                interrupts = payload["__interrupt__"]
                first_value = interrupts[0].value if interrupts else {}
                yield AgentStreamEvent(
                    type="interrupt",
                    content=json.dumps(first_value, ensure_ascii=False),
                    model_used=model_name,
                    key_alias=alias,
                )

    async def _run_autonomous_with_candidate(
        self,
        *,
        agent: AgentConfig,
        history: list[ChatMessage],
        user_input: str,
        alias: str,
        secret: str,
        model_name: str,
        thread_id: str,
    ) -> AsyncIterator[AgentStreamEvent]:
        yield AgentStreamEvent(type="meta", model_used=model_name, key_alias=alias)

        tools = resolve_tools(agent.tools)
        llm = self._llm_factory(model_name, secret, agent.temperature)
        graph = self._build_autonomous_graph(
            llm=llm,
            system_prompt=agent.system_prompt,
            tools=tools,
            model_name=model_name,
            alias=alias,
        )
        history_messages = _to_langchain_messages(history, user_input)[:-1]
        initial_state: AutonomousState = {
            "goal": user_input,
            "history_messages": history_messages,
            "plan": [],
            "current_step": 0,
            "findings": [],
            "max_steps": agent.max_steps,
            "require_approval": agent.require_approval,
            "approved": None,
            "feedback": "",
            "done": False,
            "final_answer": "",
        }
        config: RunnableConfig = {
            "configurable": {"thread_id": thread_id},
            "recursion_limit": max(self._recursion_limit, agent.max_steps * 4 + 6),
        }

        async for event in self._stream_autonomous_graph(
            graph=graph,
            graph_input=initial_state,
            config=config,
            model_name=model_name,
            alias=alias,
        ):
            yield event

    async def _run_with_candidate(
        self,
        agent: AgentConfig,
        history: list[ChatMessage],
        user_input: str,
        alias: str,
        secret: str,
        model_name: str,
    ) -> AsyncIterator[AgentStreamEvent]:
        yield AgentStreamEvent(type="meta", model_used=model_name, key_alias=alias)

        tools = resolve_tools(agent.tools)
        llm = self._llm_factory(model_name, secret, agent.temperature)
        graph = self._build_graph(llm, agent.system_prompt, tools)
        initial_messages = _to_langchain_messages(history, user_input)
        latest_messages: list[BaseMessage] = list(initial_messages)
        streamed_msg_ids: set[str] = set()

        try:
            async for mode, payload in graph.astream(
                {"messages": initial_messages},
                config={"recursion_limit": self._recursion_limit},
                stream_mode=["messages", "updates"],
            ):
                if mode == "messages":
                    msg_chunk, _meta = payload
                    if isinstance(msg_chunk, AIMessageChunk):
                        if msg_chunk.id:
                            streamed_msg_ids.add(msg_chunk.id)
                        if not getattr(msg_chunk, "tool_call_chunks", None):
                            token_text = _extract_text(msg_chunk.content)
                            if token_text:
                                yield AgentStreamEvent(
                                    type="token",
                                    content=token_text,
                                    model_used=model_name,
                                    key_alias=alias,
                                )
                    elif isinstance(msg_chunk, AIMessage):
                        already_streamed = bool(msg_chunk.id and msg_chunk.id in streamed_msg_ids)
                        if not already_streamed and not getattr(msg_chunk, "tool_calls", None):
                            token_text = _extract_text(msg_chunk.content)
                            if token_text:
                                yield AgentStreamEvent(
                                    type="token",
                                    content=token_text,
                                    model_used=model_name,
                                    key_alias=alias,
                                )
                elif mode == "updates" and isinstance(payload, dict):
                    if "agent" in payload:
                        for msg in payload["agent"].get("messages", []):
                            latest_messages.append(msg)
                            if isinstance(msg, AIMessage) and msg.tool_calls:
                                for call in msg.tool_calls:
                                    yield AgentStreamEvent(
                                        type="tool_start",
                                        tool_name=call["name"],
                                        content=json.dumps(call.get("args", {})),
                                        model_used=model_name,
                                        key_alias=alias,
                                    )
                    if "tools" in payload:
                        for msg in payload["tools"].get("messages", []):
                            latest_messages.append(msg)
                            if isinstance(msg, ToolMessage):
                                yield AgentStreamEvent(
                                    type="tool_end",
                                    tool_name=msg.name,
                                    content=redact_secrets(str(msg.content))[:500],
                                    model_used=model_name,
                                    key_alias=alias,
                                )
        except GraphRecursionError:
            while (
                latest_messages
                and isinstance(latest_messages[-1], AIMessage)
                and latest_messages[-1].tool_calls
            ):
                latest_messages.pop()

            synthesis_messages: list[BaseMessage] = [
                SystemMessage(content=agent.system_prompt),
                *latest_messages,
                HumanMessage(
                    content=(
                        "Limite d'étapes d'outils atteinte. Synthétise maintenant les résultats "
                        "déjà obtenus sans appeler d'autre outil."
                    )
                ),
            ]
            async for chunk in llm.astream(synthesis_messages):
                token_text = _extract_text(chunk.content)
                if token_text:
                    yield AgentStreamEvent(
                        type="token",
                        content=token_text,
                        model_used=model_name,
                        key_alias=alias,
                    )
