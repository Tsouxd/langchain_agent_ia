from dataclasses import dataclass, field
from datetime import datetime, timezone
import re
from uuid import UUID, uuid4

from app.domain.exceptions import InvalidUserConfigError

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{2,60}$")


@dataclass
class User:
    """Domain entity representing an authenticated platform user."""

    email: str
    username: str
    hashed_password: str
    is_active: bool = True
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        self.email = self.email.strip().lower()
        self.username = self.username.strip()
        self.validate()

    def validate(self) -> None:
        if not _EMAIL_RE.match(self.email):
            raise InvalidUserConfigError("Invalid email address.")
        if not _USERNAME_RE.match(self.username):
            raise InvalidUserConfigError(
                "Username must be 2-60 characters (letters, numbers, _, ., -)."
            )
        if not self.hashed_password:
            raise InvalidUserConfigError("Hashed password cannot be empty.")
