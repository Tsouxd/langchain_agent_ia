from dataclasses import dataclass, field
import time

from app.domain.constants import AVAILABLE_GEMINI_MODELS
from app.domain.exceptions import NoAvailableKeyError
from app.domain.ports.llm_gateway import KeySlotStatus


@dataclass
class _KeyState:
    alias: str
    secret: str
    total_requests: int = 0
    rate_limit_hits: int = 0
    cooldown_until_by_model: dict[str, float] = field(default_factory=dict)


class GeminiKeyPool:
    """Round-robin pool managing multiple Google AI Studio keys and model fallbacks."""

    def __init__(
        self,
        keys: list[tuple[str, str]],
        cooldown_seconds: int = 60,
    ) -> None:
        self._slots = [_KeyState(alias=alias, secret=secret) for alias, secret in keys]
        self._cooldown_seconds = cooldown_seconds
        self._cursor = 0

    def iter_candidates(
        self, preferred_model: str, auto_fallback: bool
    ) -> list[tuple[str, str, str]]:
        """Return ordered (alias, secret, model_name) candidates not currently in cooldown."""
        if not self._slots:
            raise NoAvailableKeyError("No GOOGLE_API_KEY configured in .env.")

        models = self._build_model_order(preferred_model, auto_fallback)
        now = time.monotonic()
        candidates: list[tuple[str, str, str]] = []

        total_keys = len(self._slots)
        start_idx = self._cursor % total_keys
        self._cursor = (self._cursor + 1) % total_keys

        for model_name in models:
            for offset in range(total_keys):
                slot = self._slots[(start_idx + offset) % total_keys]
                cooldown_until = slot.cooldown_until_by_model.get(model_name, 0.0)
                if cooldown_until <= now:
                    candidates.append((slot.alias, slot.secret, model_name))

        if not candidates:
            raise NoAvailableKeyError(
                "All configured Google AI Studio (key, model) slots are currently in cooldown."
            )
        return candidates

    def mark_success(self, alias: str) -> None:
        """Record a successful request for a key slot."""
        slot = self._find_slot(alias)
        if slot:
            slot.total_requests += 1

    def mark_rate_limited(self, alias: str, model_name: str) -> None:
        """Place a (key, model) pair in temporary cooldown after a 429/rate-limit error."""
        slot = self._find_slot(alias)
        if slot:
            slot.total_requests += 1
            slot.rate_limit_hits += 1
            slot.cooldown_until_by_model[model_name] = time.monotonic() + self._cooldown_seconds

    def get_status(self) -> list[KeySlotStatus]:
        """Return public health metrics for all key slots."""
        now = time.monotonic()
        statuses: list[KeySlotStatus] = []
        for slot in self._slots:
            max_remaining = max(
                (max(0, int(until - now)) for until in slot.cooldown_until_by_model.values()),
                default=0,
            )
            statuses.append(
                KeySlotStatus(
                    alias=slot.alias,
                    active=max_remaining == 0,
                    cooldown_remaining_seconds=max_remaining,
                    total_requests=slot.total_requests,
                    rate_limit_hits=slot.rate_limit_hits,
                )
            )
        return statuses

    def _find_slot(self, alias: str) -> _KeyState | None:
        for slot in self._slots:
            if slot.alias == alias:
                return slot
        return None

    @staticmethod
    def _build_model_order(preferred_model: str, auto_fallback: bool) -> list[str]:
        if not auto_fallback:
            return [preferred_model]
        remaining = [m for m in AVAILABLE_GEMINI_MODELS if m != preferred_model]
        return [preferred_model, *remaining]
