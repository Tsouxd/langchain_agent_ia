from app.application.dtos.auth_dto import AuthResultDTO, LoginUserDTO, RegisterUserDTO
from app.domain.entities.user import User
from app.domain.exceptions import (
    AuthenticationError,
    InvalidUserConfigError,
    UserAlreadyExistsError,
)
from app.domain.ports.agent_repository import AgentRepository
from app.domain.ports.auth_service import PasswordHasher, TokenService
from app.domain.ports.user_repository import UserRepository


class AuthUseCase:
    """Application service handling registration, login, and token verification."""

    def __init__(
        self,
        user_repo: UserRepository,
        password_hasher: PasswordHasher,
        token_service: TokenService,
        agent_repo: AgentRepository | None = None,
    ) -> None:
        self._user_repo = user_repo
        self._password_hasher = password_hasher
        self._token_service = token_service
        self._agent_repo = agent_repo

    async def register(self, dto: RegisterUserDTO) -> AuthResultDTO:
        if len(dto.password) < 8:
            raise InvalidUserConfigError("Password must be at least 8 characters long.")
        if len(dto.password.encode("utf-8")) > 128:
            raise InvalidUserConfigError("Password cannot exceed 128 bytes.")

        normalized_email = dto.email.strip().lower()
        normalized_username = dto.username.strip()

        if await self._user_repo.get_by_email(normalized_email) is not None:
            raise UserAlreadyExistsError("An account with this email already exists.")
        if await self._user_repo.get_by_username(normalized_username) is not None:
            raise UserAlreadyExistsError("This username is already taken.")

        is_first_user = (await self._user_repo.count()) == 0
        hashed = self._password_hasher.hash_password(dto.password)
        user = User(
            email=normalized_email,
            username=normalized_username,
            hashed_password=hashed,
        )
        created = await self._user_repo.create(user)

        if is_first_user and self._agent_repo is not None:
            await self._agent_repo.claim_unowned_agents(created.id)

        token = self._token_service.create_access_token(created)
        return AuthResultDTO(access_token=token, token_type="bearer", user=created)

    async def login(self, dto: LoginUserDTO) -> AuthResultDTO:
        identifier = dto.identifier.strip()
        if not identifier or not dto.password:
            raise AuthenticationError("Email/username and password are required.")

        user = (
            await self._user_repo.get_by_email(identifier.lower())
            if "@" in identifier
            else await self._user_repo.get_by_username(identifier)
        )
        if user is None or not self._password_hasher.verify_password(
            dto.password, user.hashed_password
        ):
            raise AuthenticationError("Invalid credentials.")
        if not user.is_active:
            raise AuthenticationError("User account is disabled.")

        token = self._token_service.create_access_token(user)
        return AuthResultDTO(access_token=token, token_type="bearer", user=user)

    async def get_current_user(self, token: str) -> User:
        payload = self._token_service.decode_access_token(token)
        user = await self._user_repo.get_by_id(payload.user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("Invalid or expired authentication session.")
        return user
