class DomainError(Exception):
    """Base exception for domain-level rule violations."""


class AgentNotFoundError(DomainError):
    """Raised when an agent cannot be located."""


class SessionNotFoundError(DomainError):
    """Raised when a conversation session cannot be located."""


class InvalidAgentConfigError(DomainError):
    """Raised when agent configuration violates domain constraints."""


class NoAvailableKeyError(DomainError):
    """Raised when all (key, model) pairs are exhausted or in cooldown."""


class InvalidUserConfigError(DomainError):
    """Raised when user registration or profile input violates domain constraints."""


class UserAlreadyExistsError(DomainError):
    """Raised when registering an email or username that already exists."""


class AuthenticationError(DomainError):
    """Raised when credentials or authentication tokens are missing or invalid."""


class AuthorizationError(DomainError):
    """Raised when an authenticated user lacks access to a resource."""


class RateLimitExceededError(DomainError):
    """Raised when a client exceeds the allowed request rate."""

    def __init__(self, message: str = "Too many requests.", retry_after_seconds: int = 60) -> None:
        super().__init__(message)
        self.retry_after_seconds = max(1, retry_after_seconds)
