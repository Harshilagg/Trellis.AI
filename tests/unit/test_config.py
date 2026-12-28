from pathlib import Path

import pytest

from trellis_core.config.settings import AppConfig, load_config
from trellis_core.domain.errors import ConfigError
from trellis_evals.container import Container


def test_defaults_include_mock() -> None:
    assert "mock" in load_config().targets


def test_inline_secrets_are_rejected() -> None:
    with pytest.raises(ValueError, match="env"):
        AppConfig.model_validate(
            {"targets": {"x": {"type": "openai_compatible", "model": "m", "api_key": "sk-123"}}}
        )


def test_missing_config_path_raises(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        load_config(tmp_path / "nope.yaml")


async def test_missing_env_secret_is_a_config_error() -> None:
    config = AppConfig.model_validate(
        {
            "targets": {
                "oa": {"type": "openai_compatible", "model": "m", "api_key_env": "TRELLIS_TEST_KEY"}
            }
        }
    )
    async with Container(config, env={}) as container:
        with pytest.raises(ConfigError, match="TRELLIS_TEST_KEY"):
            container.target("oa")


async def test_no_judge_flag_disables_judge() -> None:
    config = AppConfig.model_validate({"judge": {"model": "m", "api_key_env": "K"}})
    async with Container(config, env={"K": "x"}, no_judge=True) as container:
        assert container.judge() is None
