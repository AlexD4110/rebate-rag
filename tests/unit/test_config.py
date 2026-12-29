from pathlib import Path

import pytest
from pydantic import ValidationError

from rebate_rag.config import ConfigError, load_settings

DEFAULT = Path(__file__).parents[2] / "config" / "default.yaml"


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep the developer's own variables and .env file out of the tests."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_default_config_loads() -> None:
    settings = load_settings(DEFAULT)
    assert settings.retrieval.top_k == 5
    assert settings.chunking.overlap_tokens < settings.chunking.size_tokens
    assert settings.anthropic_api_key is None


def test_environment_overrides_yaml(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REBATE_RAG_RETRIEVAL__TOP_K", "3")
    assert load_settings(DEFAULT).retrieval.top_k == 3


def test_api_key_comes_from_dotenv_and_is_masked(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("ANTHROPIC_API_KEY=test-value\nUNRELATED=1\n")
    settings = load_settings(DEFAULT)
    assert settings.anthropic_api_key is not None
    assert settings.anthropic_api_key.get_secret_value() == "test-value"
    assert "test-value" not in repr(settings)


def test_secret_in_yaml_is_rejected(tmp_path: Path) -> None:
    text = DEFAULT.read_text() + "\nanthropic_api_key: test-value\n"
    with pytest.raises(ConfigError, match="environment"):
        load_settings(write(tmp_path, text))


def test_unknown_key_fails_loudly(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="typo"):
        load_settings(write(tmp_path, DEFAULT.read_text() + "\ntypo: 1\n"))


def test_overlap_must_be_smaller_than_chunk(tmp_path: Path) -> None:
    text = DEFAULT.read_text().replace("overlap_tokens: 75", "overlap_tokens: 450")
    with pytest.raises(ValidationError):
        load_settings(write(tmp_path, text))


@pytest.mark.parametrize("text", ["", "- a list\n", "key: [unclosed\n"])
def test_unusable_file_raises_config_error(tmp_path: Path, text: str) -> None:
    with pytest.raises(ConfigError):
        load_settings(write(tmp_path, text))


def test_missing_file_raises_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        load_settings(tmp_path / "nope.yaml")


def test_config_hash_tracks_settings_not_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    before = load_settings(DEFAULT).config_hash()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-value")
    assert load_settings(DEFAULT).config_hash() == before
    monkeypatch.setenv("REBATE_RAG_RETRIEVAL__TOP_K", "3")
    assert load_settings(DEFAULT).config_hash() != before


def test_experiment_configs_change_only_what_they_name() -> None:
    root = Path(__file__).parents[2] / "config"
    base = load_settings(root / "default.yaml")
    experiment = load_settings(root / "experiments/structured.yaml")
    assert experiment.chunking.strategy == "structured"
    assert experiment.chunking.size_tokens == base.chunking.size_tokens
    assert experiment.models == base.models
