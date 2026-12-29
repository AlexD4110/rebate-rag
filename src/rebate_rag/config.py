"""Typed settings: YAML file values, overridden by environment variables and `.env`."""

import hashlib
from pathlib import Path
from typing import Any, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, SecretStr, model_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

SECRET_FIELDS = {"anthropic_api_key", "groq_api_key"}


class ConfigError(Exception):
    """The config file is missing, unreadable or holds something it must not."""


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Paths(_Section):
    """Data locations, relative to the repository root."""

    programs: Path
    sources: Path
    raw_dir: Path
    index_dir: Path
    prompt: Path
    log_file: Path


class Ingest(_Section):
    user_agent: str
    timeout_seconds: float = Field(gt=0)
    attempts: PositiveInt
    seconds_between_requests: float = Field(ge=0)


class Chunking(_Section):
    strategy: Literal["fixed", "structured"]
    size_tokens: PositiveInt
    overlap_tokens: int = Field(ge=0)

    @model_validator(mode="after")
    def _overlap_below_size(self) -> Self:
        if self.overlap_tokens >= self.size_tokens:
            raise ValueError("overlap_tokens must be smaller than size_tokens")
        return self


class Retrieval(_Section):
    mode: Literal["vector", "hybrid"]
    rrf_k: PositiveInt
    rerank: bool
    top_k: PositiveInt
    candidates: PositiveInt
    fallback_url: str


class Models(_Section):
    embedding: str
    query_instruction: str
    reranker: str
    llm_provider: Literal["ollama", "claude", "groq"]
    ollama_model: str
    ollama_url: str
    ollama_context_tokens: PositiveInt
    ollama_max_tokens: PositiveInt
    ollama_timeout_seconds: PositiveInt
    groq_model: str
    groq_url: str
    groq_max_tokens: PositiveInt
    groq_timeout_seconds: PositiveInt
    llm: str
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"]
    llm_max_tokens: PositiveInt


class Web(_Section):
    """Limits that keep a public page from using up the model's quota."""

    questions_per_minute_per_visitor: PositiveInt
    questions_per_day: PositiveInt


class IncomeBand(_Section):
    id: str
    label: str
    min: int = Field(ge=0)
    max: int | None


class Finder(_Section):
    income_bands: list[IncomeBand] = Field(min_length=1)
    pge_zip_prefixes: list[str]
    other_utility_zips: list[str]
    sample_questions: list[str]


class Settings(BaseSettings):
    """Resolved configuration for one run."""

    model_config = SettingsConfigDict(
        env_prefix="REBATE_RAG_",
        env_nested_delimiter="__",
        env_file=".env",
        extra="ignore",
        frozen=True,
    )

    paths: Paths
    chunking: Chunking
    retrieval: Retrieval
    models: Models
    finder: Finder
    ingest: Ingest
    web: Web
    anthropic_api_key: SecretStr | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY")
    groq_api_key: SecretStr | None = Field(default=None, validation_alias="GROQ_API_KEY")

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # Highest priority first. The YAML values arrive as init settings.
        return env_settings, dotenv_settings, init_settings

    def config_hash(self) -> str:
        """Short SHA-256 of every non-secret setting, recorded with each run."""
        payload = self.model_dump_json(exclude=SECRET_FIELDS)
        return hashlib.sha256(payload.encode()).hexdigest()[:12]


def _read(path: Path) -> dict[str, Any]:
    """One YAML mapping, merged over the file named by its `extends` key, if it has one."""
    try:
        data: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise ConfigError(f"cannot read config {path}: {error}") from error
    if not isinstance(data, dict):
        raise ConfigError(f"config {path} must be a mapping")
    parent = data.pop("extends", None)
    return _merge(_read(path.parent / str(parent)), data) if parent else data


def _merge(base: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in changes.items():
        both = isinstance(value, dict) and isinstance(merged.get(key), dict)
        merged[key] = _merge(merged[key], value) if both else value
    return merged


def load_settings(path: Path) -> Settings:
    """Load settings from a YAML file, then apply environment overrides."""
    data = _read(path)
    if any(str(key).lower() in SECRET_FIELDS for key in data):
        raise ConfigError(f"{path} holds a secret; set it in the environment or .env")
    # Settings ignores extras so unrelated .env lines are fine; YAML typos must still fail.
    unknown = sorted(str(key) for key in set(data) - set(Settings.model_fields))
    if unknown:
        raise ConfigError(f"unknown keys in {path}: {', '.join(unknown)}")
    return Settings(**data)
