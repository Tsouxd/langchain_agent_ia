import time
from uuid import uuid4

import pytest

from app.application.dtos.auth_dto import LoginUserDTO, RegisterUserDTO
from app.application.use_cases.auth_use_cases import AuthUseCase
from app.domain.entities.agent import AgentConfig
from app.domain.entities.user import User
from app.domain.exceptions import (
    AuthenticationError,
    InvalidUserConfigError,
    UserAlreadyExistsError,
)
from app.infrastructure.security.auth_services import HS256TokenService, ScryptPasswordHasher
from tests.fakes import InMemoryAgentRepository, InMemoryUserRepository


def test_scrypt_password_hasher_hashes_and_verifies() -> None:
    hasher = ScryptPasswordHasher()
    hashed = hasher.hash_password("MySecretPass!123")

    assert hashed.startswith("scrypt$")
    assert hasher.verify_password("MySecretPass!123", hashed) is True
    assert hasher.verify_password("WrongPassword", hashed) is False
    assert hasher.verify_password("MySecretPass!123", "invalid-format") is False


def test_hs256_token_service_creates_verifies_and_rejects_tampered_or_expired() -> None:
    service = HS256TokenService("super-secret-signing-key-32-chars", expire_minutes=60)
    user = User(email="alice@example.com", username="alice", hashed_password="hashed")

    token = service.create_access_token(user)
    payload = service.decode_access_token(token)
    assert payload.user_id == user.id
    assert payload.email == "alice@example.com"

    # Tamper payload
    parts = token.split(".")
    tampered = f"{parts[0]}.{parts[1]}x.{parts[2]}"
    with pytest.raises(AuthenticationError):
        service.decode_access_token(tampered)

    # Expired token
    expired_service = HS256TokenService("super-secret-signing-key-32-chars", expire_minutes=1)
    expired_service._expire_seconds = -10
    expired_token = expired_service.create_access_token(user)
    assert time.time() > 0
    with pytest.raises(AuthenticationError, match="expired"):
        service.decode_access_token(expired_token)


@pytest.mark.asyncio
async def test_auth_use_case_register_login_and_first_user_claims_unowned_agents() -> None:
    user_repo = InMemoryUserRepository()
    agent_repo = InMemoryAgentRepository()
    legacy_agent = AgentConfig(name="Legacy", system_prompt="Be helpful", owner_id=None)
    await agent_repo.create(legacy_agent)

    use_case = AuthUseCase(
        user_repo=user_repo,
        password_hasher=ScryptPasswordHasher(),
        token_service=HS256TokenService("test-secret-key-with-sufficient-length"),
        agent_repo=agent_repo,
    )

    reg = await use_case.register(
        RegisterUserDTO(email="Alice@Example.com", username="alice", password="password123")
    )
    assert reg.user.email == "alice@example.com"
    assert (await agent_repo.get_by_id(legacy_agent.id)).owner_id == reg.user.id

    # Login by email and by username
    by_email = await use_case.login(
        LoginUserDTO(identifier="alice@example.com", password="password123")
    )
    by_username = await use_case.login(LoginUserDTO(identifier="alice", password="password123"))
    assert by_email.user.id == reg.user.id
    assert by_username.user.id == reg.user.id

    # Invalid password
    with pytest.raises(AuthenticationError):
        await use_case.login(LoginUserDTO(identifier="alice", password="wrong"))

    # Duplicate email / username
    with pytest.raises(UserAlreadyExistsError):
        await use_case.register(
            RegisterUserDTO(email="alice@example.com", username="alice2", password="password123")
        )
    with pytest.raises(UserAlreadyExistsError):
        await use_case.register(
            RegisterUserDTO(email="other@example.com", username="alice", password="password123")
        )

    # Weak password
    with pytest.raises(InvalidUserConfigError):
        await use_case.register(
            RegisterUserDTO(email="short@example.com", username="short", password="123")
        )

    # Unknown user in token
    unknown_user = User(
        id=uuid4(), email="ghost@example.com", username="ghost", hashed_password="x"
    )
    ghost_token = use_case._token_service.create_access_token(unknown_user)
    with pytest.raises(AuthenticationError):
        await use_case.get_current_user(ghost_token)
