import pytest

from app.domain.constants import AVAILABLE_GEMINI_MODELS
from app.domain.entities.agent import AgentConfig
from app.domain.exceptions import InvalidAgentConfigError, NoAvailableKeyError
from app.infrastructure.langchain.key_pool import GeminiKeyPool


def test_key_pool_rotates_and_skips_rate_limited_slot() -> None:
    pool = GeminiKeyPool(
        keys=[("Key #1", "secret-1"), ("Key #2", "secret-2")],
        cooldown_seconds=60,
    )

    first = pool.iter_candidates(AVAILABLE_GEMINI_MODELS[0], auto_fallback=False)
    assert [alias for alias, _, _ in first] == ["Key #1", "Key #2"]

    pool.mark_rate_limited("Key #1", AVAILABLE_GEMINI_MODELS[0])

    after_limit = pool.iter_candidates(AVAILABLE_GEMINI_MODELS[0], auto_fallback=False)
    assert [(alias, model) for alias, _, model in after_limit] == [
        ("Key #2", AVAILABLE_GEMINI_MODELS[0])
    ]


def test_key_pool_auto_fallback_expands_to_other_models() -> None:
    pool = GeminiKeyPool(keys=[("Key #1", "secret-1")], cooldown_seconds=60)
    pool.mark_rate_limited("Key #1", AVAILABLE_GEMINI_MODELS[0])

    candidates = pool.iter_candidates(AVAILABLE_GEMINI_MODELS[0], auto_fallback=True)
    models = [model for _, _, model in candidates]
    assert AVAILABLE_GEMINI_MODELS[0] not in models
    assert AVAILABLE_GEMINI_MODELS[1] in models


def test_key_pool_raises_when_empty() -> None:
    pool = GeminiKeyPool(keys=[], cooldown_seconds=60)
    with pytest.raises(NoAvailableKeyError):
        pool.iter_candidates(AVAILABLE_GEMINI_MODELS[0], auto_fallback=True)


def test_agent_config_rejects_invalid_model() -> None:
    with pytest.raises(InvalidAgentConfigError):
        AgentConfig(name="Test", system_prompt="Be helpful.", model_name="unknown-model")
