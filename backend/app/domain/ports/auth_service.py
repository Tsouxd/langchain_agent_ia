from abc import ABC, abstractmethod
from dataclasses import dataclass
from uuid import UUID

from app.domain.entities.user import User


@dataclass(frozen=True)
class TokenPayload:
    """Verified claims extracted from an access token."""

    user_id: UUID
    email: str
    exp: int


class PasswordHasher(ABC):
    """Port for password hashing and constant-time verification."""

    @abstractmethod
    def hash_password(self, password: str) -> str:
        """Hash a plain-text password."""

    @abstractmethod
    def verify_password(self, password: str, hashed_password: str) -> bool:
        """Verify a plain-text password against a stored hash."""


class TokenService(ABC):
    """Port for issuing and verifying authentication tokens."""

    @abstractmethod
    def create_access_token(self, user: User) -> str:
        """Generate a signed access token for the given user."""

    @abstractmethod
    def decode_access_token(self, token: str) -> TokenPayload:
        """Verify and decode an access token."""
