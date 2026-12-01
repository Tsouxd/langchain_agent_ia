from functools import lru_cache

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.use_cases.auth_use_cases import AuthUseCase
from app.application.use_cases.manage_agents import ManageAgentsUseCase
from app.application.use_cases.run_agent_chat import RunAgentChatUseCase
from app.core.config import get_settings
from app.domain.entities.user import User
from app.domain.exceptions import AuthenticationError
from app.domain.ports.auth_service import PasswordHasher, TokenService
from app.domain.ports.conversation_repository import ConversationRepository
from app.domain.ports.execution_log_repository import ExecutionLogRepository
from app.domain.ports.llm_gateway import LLMGateway
from app.infrastructure.db.base import get_db_session
from app.infrastructure.db.repositories import (
    PostgresAgentRepository,
    PostgresConversationRepository,
    PostgresExecutionLogRepository,
    PostgresUserRepository,
)
from app.infrastructure.langchain.gemini_agent_runner import GeminiAgentRunner
from app.infrastructure.langchain.key_pool import GeminiKeyPool
from app.infrastructure.security.auth_services import HS256TokenService, ScryptPasswordHasher
from app.infrastructure.security.rate_limiter import SlidingWindowRateLimiter

_bearer_scheme = HTTPBearer(auto_error=False)


@lru_cache
def get_llm_gateway() -> LLMGateway:
    """Singleton LLM gateway sharing the Gemini key pool across requests."""
    settings = get_settings()
    pool = GeminiKeyPool(
        keys=settings.load_google_api_keys(),
        cooldown_seconds=settings.key_cooldown_seconds,
    )
    return GeminiAgentRunner(pool)


@lru_cache
def get_password_hasher() -> PasswordHasher:
    return ScryptPasswordHasher()


@lru_cache
def get_token_service() -> TokenService:
    settings = get_settings()
    return HS256TokenService(
        secret_key=settings.resolve_jwt_secret(),
        expire_minutes=settings.access_token_expire_minutes,
    )


@lru_cache
def get_rate_limiter() -> SlidingWindowRateLimiter:
    return SlidingWindowRateLimiter()


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


async def rate_limit_auth(
    request: Request,
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
) -> None:
    ip = _extract_client_ip(request)
    await limiter.check(f"auth:{ip}", limit=10, window_seconds=60)


def get_auth_use_case(
    db: AsyncSession = Depends(get_db_session),
    password_hasher: PasswordHasher = Depends(get_password_hasher),
    token_service: TokenService = Depends(get_token_service),
) -> AuthUseCase:
    return AuthUseCase(
        user_repo=PostgresUserRepository(db),
        password_hasher=password_hasher,
        token_service=token_service,
        agent_repo=PostgresAgentRepository(db),
    )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    auth_use_case: AuthUseCase = Depends(get_auth_use_case),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise AuthenticationError("Authentication credentials were not provided.")
    return await auth_use_case.get_current_user(credentials.credentials)


async def rate_limit_chat(
    current_user: User = Depends(get_current_user),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
) -> None:
    await limiter.check(f"chat:{current_user.id}", limit=30, window_seconds=60)


def get_manage_agents_use_case(
    db: AsyncSession = Depends(get_db_session),
) -> ManageAgentsUseCase:
    return ManageAgentsUseCase(PostgresAgentRepository(db))


def get_conversation_repository(
    db: AsyncSession = Depends(get_db_session),
) -> ConversationRepository:
    return PostgresConversationRepository(db)


def get_execution_log_repository(
    db: AsyncSession = Depends(get_db_session),
) -> ExecutionLogRepository:
    return PostgresExecutionLogRepository(db)


def get_run_agent_chat_use_case(
    db: AsyncSession = Depends(get_db_session),
    llm_gateway: LLMGateway = Depends(get_llm_gateway),
) -> RunAgentChatUseCase:
    return RunAgentChatUseCase(
        agent_repo=PostgresAgentRepository(db),
        conversation_repo=PostgresConversationRepository(db),
        llm_gateway=llm_gateway,
        execution_log_repo=PostgresExecutionLogRepository(db),
    )
