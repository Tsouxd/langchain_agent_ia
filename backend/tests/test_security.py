import asyncio
import socket

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest

from app.application.use_cases.auth_use_cases import AuthUseCase
from app.domain.exceptions import RateLimitExceededError
from app.infrastructure.langchain.web_scraper import validate_public_hostname_dns
from app.infrastructure.security.auth_services import HS256TokenService, ScryptPasswordHasher
from app.infrastructure.security.rate_limiter import SlidingWindowRateLimiter
from app.infrastructure.security.sanitizers import redact_secrets
from app.presentation.api import auth, health
from app.presentation.dependencies import get_auth_use_case, get_rate_limiter
from app.presentation.main_errors import register_exception_handlers
from app.presentation.security_middleware import SecurityHeadersMiddleware
from tests.fakes import InMemoryAgentRepository, InMemoryUserRepository


@pytest.mark.asyncio
async def test_sliding_window_rate_limiter_enforces_limit_and_isolates_keys() -> None:
    limiter = SlidingWindowRateLimiter()
    await limiter.check("auth:1.2.3.4", limit=2, window_seconds=60)
    await limiter.check("auth:1.2.3.4", limit=2, window_seconds=60)

    with pytest.raises(RateLimitExceededError) as exc_info:
        await limiter.check("auth:1.2.3.4", limit=2, window_seconds=60)
    assert exc_info.value.retry_after_seconds >= 1

    # Different key remains unaffected
    await limiter.check("auth:5.6.7.8", limit=2, window_seconds=60)


def test_redact_secrets_masks_keys_tokens_and_db_urls() -> None:
    raw = (
        "Error calling https://generativelanguage.googleapis.com/v1?key=AIzaSySecretKey123456789012345 "
        "with header Bearer eyJhbGciOiJIUzI1NiJ9.abc.def and token AQ.Ab8RN6SecretToken123456789012345 "
        "on postgresql+asyncpg://postgres:supersecret@localhost:5432/db"
    )
    cleaned = redact_secrets(raw)

    assert "AIzaSySecretKey" not in cleaned
    assert "AQ.Ab8RN6SecretToken" not in cleaned
    assert "eyJhbGciOiJIUzI1NiJ9" not in cleaned
    assert "supersecret" not in cleaned
    assert "[REDACTED" in cleaned


@pytest.mark.asyncio
async def test_validate_public_hostname_dns_blocks_private_resolution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loop = asyncio.get_running_loop()

    async def fake_getaddrinfo_private(host, port, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))]

    monkeypatch.setattr(loop, "getaddrinfo", fake_getaddrinfo_private)
    with pytest.raises(ValueError, match="Blocked private or reserved IP"):
        await validate_public_hostname_dns("https://rebind.example.com/admin")

    async def fake_getaddrinfo_public(host, port, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(loop, "getaddrinfo", fake_getaddrinfo_public)
    await validate_public_hostname_dns("https://example.com/")


@pytest.mark.asyncio
async def test_security_headers_and_auth_rate_limit_429() -> None:
    app = FastAPI()
    app.add_middleware(SecurityHeadersMiddleware)
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(auth.router)

    limiter = SlidingWindowRateLimiter()
    user_repo = InMemoryUserRepository()
    agent_repo = InMemoryAgentRepository()
    auth_uc = AuthUseCase(
        user_repo,
        ScryptPasswordHasher(),
        HS256TokenService("security-test-secret-key-32-chars"),
        agent_repo,
    )
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    app.dependency_overrides[get_auth_use_case] = lambda: auth_uc

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        health_res = await client.get("/health")
        assert health_res.status_code == 200
        assert health_res.headers["x-content-type-options"] == "nosniff"
        assert health_res.headers["x-frame-options"] == "DENY"
        assert health_res.headers["referrer-policy"] == "strict-origin-when-cross-origin"
        assert "default-src 'none'" in health_res.headers["content-security-policy"]

        # 10 login attempts allowed, 11th returns 429 with Retry-After + no-store
        for _ in range(10):
            res = await client.post(
                "/api/auth/login",
                json={"identifier": "nobody", "password": "wrongpassword"},
            )
            assert res.status_code == 401
            assert res.headers["cache-control"] == "no-store"

        blocked = await client.post(
            "/api/auth/login",
            json={"identifier": "nobody", "password": "wrongpassword"},
        )
        assert blocked.status_code == 429
        assert int(blocked.headers["retry-after"]) >= 1
