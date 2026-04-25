from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    raw = path.read_text()
    # Expand env vars inside yaml values (${VAR} syntax)
    expanded = os.path.expandvars(raw)
    return yaml.safe_load(expanded) or {}


_YAML_CONFIG: dict[str, Any] = _load_yaml(
    Path(__file__).parents[2] / "config" / "settings.yaml"
)


def _yaml(section: str, key: str, default: Any = None) -> Any:
    return _YAML_CONFIG.get(section, {}).get(key, default)


class AppSettings(BaseSettings):
    name: str = _yaml("app", "name", "Scientific Protocol Generator")
    version: str = _yaml("app", "version", "1.0.0")
    debug: bool = False
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    model_config = SettingsConfigDict(env_prefix="APP_", env_file=".env", extra="ignore")


class ServerSettings(BaseSettings):
    host: str = "0.0.0.0"
    port: int = 8000

    model_config = SettingsConfigDict(env_prefix="SERVER_", env_file=".env", extra="ignore")


class MongoSettings(BaseSettings):
    uri: str = "mongodb://localhost:27017"
    database: str = "sciprotocol"
    col_questions: str = "questions"
    col_search_results: str = "search_results"
    col_protocols: str = "protocols"
    col_feedback: str = "feedback"

    model_config = SettingsConfigDict(env_prefix="MONGODB_", env_file=".env", extra="ignore")


class RedisSettings(BaseSettings):
    url: str = "redis://localhost:6379"
    ttl_seconds: int = 3600
    search_cache_ttl: int = 86400

    model_config = SettingsConfigDict(env_prefix="REDIS_", env_file=".env", extra="ignore")


class LLMSettings(BaseSettings):
    api_key: str = Field(default="", alias="OPENAI_API_KEY")
    model: str = "gpt-4o"
    analysis_model: str = "gpt-4o-mini"
    temperature: float = 0.2
    max_tokens: int = 4096
    timeout: int = 120
    max_retries: int = 3

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)


class SemanticScholarSettings(BaseSettings):
    base_url: str = "https://api.semanticscholar.org/graph/v1"
    api_key: str = ""
    max_results: int = 20
    fields: str = "title,abstract,authors,year,externalIds,tldr,citationCount,openAccessPdf"

    model_config = SettingsConfigDict(env_prefix="SEMANTIC_SCHOLAR_", env_file=".env", extra="ignore")


class SearchSettings(BaseSettings):
    fuzzy_threshold: int = 70
    fuzzy_max_candidates: int = 50
    reranker_top_k: int = 5
    relevance_threshold: float = 0.6
    tavily_api_key: str = Field(default="", alias="TAVILY_API_KEY")

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)


class AgentSettings(BaseSettings):
    max_iterations: int = 10
    timeout: int = 300

    model_config = SettingsConfigDict(env_prefix="AGENT_", env_file=".env", extra="ignore")


class Settings(BaseSettings):
    app: AppSettings = Field(default_factory=AppSettings)
    server: ServerSettings = Field(default_factory=ServerSettings)
    mongo: MongoSettings = Field(default_factory=MongoSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    semantic_scholar: SemanticScholarSettings = Field(default_factory=SemanticScholarSettings)
    search: SearchSettings = Field(default_factory=SearchSettings)
    agents: AgentSettings = Field(default_factory=AgentSettings)
    log_level: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
