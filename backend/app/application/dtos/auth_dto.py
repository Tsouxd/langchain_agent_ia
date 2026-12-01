from dataclasses import dataclass

from app.domain.entities.user import User


@dataclass(frozen=True)
class RegisterUserDTO:
    """Input data for registering a new user account."""

    email: str
    username: str
    password: str


@dataclass(frozen=True)
class LoginUserDTO:
    """Input data for authenticating an existing user."""

    identifier: str
    password: str


@dataclass(frozen=True)
class AuthResultDTO:
    """Authenticated user paired with a signed access token."""

    access_token: str
    token_type: str
    user: User
