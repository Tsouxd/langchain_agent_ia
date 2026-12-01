import json

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest

from app.application.use_cases.auth_use_cases import AuthUseCase
from app.application.use_cases.manage_agents import ManageAgentsUseCase
from app.application.use_cases.run_agent_chat import RunAgentChatUseCase
from app.domain.constants import AVAILABLE_GEMINI_MODELS
from app.infrastructure.security.auth_services import HS256TokenService, ScryptPasswordHasher
from app.infrastructure.security.rate_limiter import SlidingWindowRateLimiter
from app.presentation.api import agents, auth, chat, health, pool
from app.presentation.dependencies import (
    get_auth_use_case,
    get_conversation_repository,
    get_execution_log_repository,
    get_llm_gateway,
    get_manage_agents_use_case,
    get_rate_limiter,
    get_run_agent_chat_use_case,
)
from app.presentation.main_errors import register_exception_handlers
from app.presentation.security_middleware import SecurityHeadersMiddleware
from tests.fakes import (
    FakeLLMGateway,
    InMemoryAgentRepository,
    InMemoryConversationRepository,
    InMemoryExecutionLogRepository,
    InMemoryUserRepository,
)


def _build_test_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(SecurityHeadersMiddleware)
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(agents.router)
    app.include_router(chat.router)
    app.include_router(pool.router)

    user_repo = InMemoryUserRepository()
    agent_repo = InMemoryAgentRepository()
    conv_repo = InMemoryConversationRepository()
    log_repo = InMemoryExecutionLogRepository(agent_repo)
    llm_gateway = FakeLLMGateway()
    hasher = ScryptPasswordHasher()
    tokens = HS256TokenService("test-jwt-secret-key-at-least-32-chars", expire_minutes=60)
    limiter = SlidingWindowRateLimiter()

    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    app.dependency_overrides[get_auth_use_case] = lambda: AuthUseCase(
        user_repo, hasher, tokens, agent_repo
    )
    app.dependency_overrides[get_manage_agents_use_case] = lambda: ManageAgentsUseCase(agent_repo)
    app.dependency_overrides[get_conversation_repository] = lambda: conv_repo
    app.dependency_overrides[get_execution_log_repository] = lambda: log_repo
    app.dependency_overrides[get_llm_gateway] = lambda: llm_gateway
    app.dependency_overrides[get_run_agent_chat_use_case] = lambda: RunAgentChatUseCase(
        agent_repo, conv_repo, llm_gateway, log_repo
    )
    return app


@pytest.mark.asyncio
async def test_api_agents_chat_and_pool_flow_with_auth_and_isolation() -> None:
    app = _build_test_app()
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        health_res = await client.get("/health")
        assert health_res.status_code == 200
        assert health_res.json() == {"status": "ok"}

        # Protected endpoints require Bearer token
        assert (await client.get("/api/agents")).status_code == 401
        assert (await client.get("/api/agents/templates")).status_code == 401
        assert (await client.get("/api/pool/status")).status_code == 401
        assert (await client.get("/api/auth/me")).status_code == 401

        # Register User 1
        reg_res = await client.post(
            "/api/auth/register",
            json={
                "email": "alice@example.com",
                "username": "alice",
                "password": "strongpassword123",
            },
        )
        assert reg_res.status_code == 201
        token_1 = reg_res.json()["access_token"]
        headers_1 = {"Authorization": f"Bearer {token_1}"}

        me_res = await client.get("/api/auth/me", headers=headers_1)
        assert me_res.status_code == 200
        assert me_res.json()["username"] == "alice"

        templates_res = await client.get("/api/agents/templates", headers=headers_1)
        assert templates_res.status_code == 200
        templates = templates_res.json()
        assert any(t["id"] == "web-scraper" and "web_scrape" in t["tools"] for t in templates)
        assert any(
            t["id"] == "autonomous-scraper" and t["execution_mode"] == "autonomous"
            for t in templates
        )

        tpl_create_res = await client.post(
            "/api/agents/from-template/autonomous-scraper", headers=headers_1
        )
        assert tpl_create_res.status_code == 201
        auto_agent = tpl_create_res.json()
        assert auto_agent["execution_mode"] == "autonomous"
        assert auto_agent["require_approval"] is True

        auto_chat_res = await client.post(
            f"/api/agents/{auto_agent['id']}/chat",
            headers=headers_1,
            json={"message": "Veille sur books.toscrape.com"},
        )
        assert auto_chat_res.status_code == 200
        auto_events = [
            json.loads(line.replace("data: ", ""))
            for line in auto_chat_res.text.strip().split("\n\n")
            if line.startswith("data: ")
        ]
        auto_session_id = auto_events[0]["session_id"]
        assert any(e["type"] == "plan" for e in auto_events)
        assert any(e["type"] == "interrupt" for e in auto_events)

        resume_res = await client.post(
            f"/api/agents/{auto_agent['id']}/chat/resume",
            headers=headers_1,
            json={"session_id": auto_session_id, "approved": True, "feedback": "OK"},
        )
        assert resume_res.status_code == 200
        resume_events = [
            json.loads(line.replace("data: ", ""))
            for line in resume_res.text.strip().split("\n\n")
            if line.startswith("data: ")
        ]
        assert any(
            e["type"] == "token" and "Final autonomous report approved" in e["content"]
            for e in resume_events
        )

        assert (
            await client.post("/api/agents/from-template/does-not-exist", headers=headers_1)
        ).status_code == 404

        pool_res = await client.get("/api/pool/status", headers=headers_1)
        assert pool_res.status_code == 200
        assert pool_res.json()["total_keys"] == 1

        tools_res = await client.get("/api/pool/tools", headers=headers_1)
        assert tools_res.status_code == 200
        tool_names = [t["name"] for t in tools_res.json()]
        assert tool_names == ["current_datetime", "calculator", "web_scrape", "web_crawl"]

        create_res = await client.post(
            "/api/agents",
            headers=headers_1,
            json={
                "name": "API Test Agent",
                "system_prompt": "Be concise.",
                "model_name": AVAILABLE_GEMINI_MODELS[0],
                "tools": ["calculator"],
            },
        )
        assert create_res.status_code == 201
        agent_id = create_res.json()["id"]

        chat_res = await client.post(
            f"/api/agents/{agent_id}/chat",
            headers=headers_1,
            json={"message": "2+2?"},
        )
        assert chat_res.status_code == 200
        events = [
            json.loads(line.replace("data: ", ""))
            for line in chat_res.text.strip().split("\n\n")
            if line.startswith("data: ")
        ]
        session_id = events[0]["session_id"]
        assert any(e["type"] == "token" and "4.0" in e["content"] for e in events)

        rename_res = await client.patch(
            f"/api/agents/sessions/{session_id}",
            headers=headers_1,
            json={"title": "Math Session"},
        )
        assert rename_res.status_code == 200
        assert rename_res.json()["title"] == "Math Session"

        logs_res = await client.get("/api/pool/logs", headers=headers_1)
        assert logs_res.status_code == 200
        assert len(logs_res.json()) == 3
        assert logs_res.json()[0]["status"] == "success"

        # Register User 2 and verify isolation (cannot access User 1's agent/session/logs)
        reg_res_2 = await client.post(
            "/api/auth/register",
            json={
                "email": "bob@example.com",
                "username": "bob",
                "password": "anotherpassword123",
            },
        )
        assert reg_res_2.status_code == 201
        headers_2 = {"Authorization": f"Bearer {reg_res_2.json()['access_token']}"}

        assert (await client.get("/api/agents", headers=headers_2)).json() == []
        assert (await client.get(f"/api/agents/{agent_id}", headers=headers_2)).status_code == 403
        assert (
            await client.post(
                f"/api/agents/{agent_id}/chat",
                headers=headers_2,
                json={"message": "steal"},
            )
        ).status_code == 403
        assert (
            await client.post(
                f"/api/agents/{auto_agent['id']}/chat/resume",
                headers=headers_2,
                json={"session_id": auto_session_id, "approved": True},
            )
        ).status_code == 403
        assert (
            await client.get(f"/api/agents/sessions/{session_id}/messages", headers=headers_2)
        ).status_code == 403
        assert (await client.get("/api/pool/logs", headers=headers_2)).json() == []

        del_session_res = await client.delete(
            f"/api/agents/sessions/{session_id}", headers=headers_1
        )
        assert del_session_res.status_code == 204
