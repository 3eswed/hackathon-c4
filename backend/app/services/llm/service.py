"""
LLMService — the single entry point for all LLM calls.

Follows the backend-llm-prompt skill pattern:
  - Prompts live in app/resources/prompts/<name>.yaml
  - Never call litellm directly — always use LLMService.call()
  - Supports free-text and structured JSON (Pydantic model) outputs
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional, Type, TypeVar

import litellm
import yaml
from pydantic import BaseModel

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_PROMPTS_DIR = Path(__file__).parents[2] / "resources" / "prompts"


def _safe_format(template: str, variables: dict[str, Any]) -> str:
    """
    Substitute only known {variable_name} placeholders in a template string.

    Unlike str.format(), this leaves every other { } sequence untouched so
    that JSON examples embedded in prompt YAML files are not misinterpreted
    as missing template variables.
    """
    result = template
    for key, value in variables.items():
        result = result.replace(f"{{{key}}}", str(value))
    return result

# Drop unsupported params silently (e.g. top_p on o-series models)
litellm.drop_params = True


@dataclass(frozen=True)
class PromptConfig:
    prompt_name: str
    model: str
    temperature: float
    top_p: float
    max_tokens: int
    reasoning_effort: Optional[str]
    system_prompt: str
    user_prompt_template: str
    seed: Optional[int] = None


class LLMService:
    """Single LiteLLM wrapper — all LLM calls go through here."""

    def __init__(self) -> None:
        from app.core.config import get_settings
        settings = get_settings()
        if settings.llm.api_key:
            os.environ.setdefault("OPENAI_API_KEY", settings.llm.api_key)

    # ── Prompt loading ────────────────────────────────────────────────────────

    @staticmethod
    @lru_cache(maxsize=32)
    def load_prompt_config(filename: str) -> PromptConfig:
        """Load and cache a prompt YAML from app/resources/prompts/."""
        path = _PROMPTS_DIR / filename
        if not path.exists():
            raise FileNotFoundError(f"Prompt file not found: {path}")
        data = yaml.safe_load(path.read_text())
        seed_val = data.get("seed")
        return PromptConfig(
            prompt_name=data["prompt_name"],
            model=data["model"],
            temperature=float(data.get("temperature", 0.2)),
            top_p=float(data.get("top_p", 1.0)),
            max_tokens=int(data.get("max_tokens", 2048)),
            reasoning_effort=data.get("reasoning_effort"),
            system_prompt=data["system_prompt"].strip(),
            user_prompt_template=data["user_prompt_template"].strip(),
            seed=int(seed_val) if seed_val is not None else None,
        )

    # ── Call: free text ───────────────────────────────────────────────────────

    async def call(
        self,
        config: PromptConfig,
        *,
        text: str = "",
        extra_vars: dict[str, Any] | None = None,
        response_model: Optional[Type[T]] = None,
    ) -> str | T:
        """
        Call the LLM using a loaded PromptConfig.

        Args:
            config:         Loaded via LLMService.load_prompt_config()
            text:           Primary {text} variable in the user_prompt_template
            extra_vars:     Additional template variables beyond {text}
            response_model: Pydantic class — when provided, LiteLLM uses
                            OpenAI's structured-output mode (json_schema) which
                            *constrains* the LLM to emit exactly that shape.
                            No manual JSON parsing needed; validation is automatic.

        Returns:
            str if response_model is None, else a validated Pydantic model instance
        """
        variables = {"text": text, **(extra_vars or {})}
        user_content = _safe_format(config.user_prompt_template, variables)

        messages = [
            {"role": "system", "content": config.system_prompt},
            {"role": "user", "content": user_content},
        ]

        kwargs: dict[str, Any] = {
            "model": config.model,
            "messages": messages,
            "temperature": config.temperature,
            "top_p": config.top_p,
            "max_tokens": config.max_tokens,
            "num_retries": 3,
            "timeout": 120,
        }
        if config.reasoning_effort:
            kwargs["reasoning_effort"] = config.reasoning_effort
        if config.seed is not None:
            kwargs["seed"] = config.seed

        if response_model is not None:
            # Pass the Pydantic *class* directly — LiteLLM converts this to
            # OpenAI's json_schema structured-output format, which constrains
            # the model output to exactly match the schema.
            kwargs["response_format"] = response_model

        response = await litellm.acompletion(**kwargs)
        raw: str = response.choices[0].message.content or ""

        if response_model is None:
            return raw.strip()

        # Structured output: the LLM is constrained to emit valid JSON matching
        # the schema — validate and return the typed model directly.
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1].lstrip("json").strip()
        try:
            return response_model.model_validate_json(raw)
        except Exception as exc:
            logger.error(
                "LLMService [%s] schema validation failed: %s | raw=%s",
                config.prompt_name, exc, raw[:300],
            )
            raise ValueError(
                f"Structured output validation failed for '{config.prompt_name}': {exc}"
            ) from exc

    # ── Convenience: raw completion (backward compat) ─────────────────────────

    async def raw_complete(
        self,
        model: str,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.2,
        max_tokens: int = 4096,
        json_mode: bool = False,
    ) -> str:
        """Escape hatch for callers that build messages manually."""
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "num_retries": 3,
            "timeout": 120,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        response = await litellm.acompletion(**kwargs)
        return (response.choices[0].message.content or "").strip()


@lru_cache(maxsize=1)
def get_llm_service() -> LLMService:
    return LLMService()
