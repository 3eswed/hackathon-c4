"""LiteLLM wrapper — single integration point for all LLM calls."""
from __future__ import annotations

import json
import logging
from typing import Any, Optional, Type, TypeVar

import os

import litellm
from pydantic import BaseModel

from app.core.config import get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class LLMClient:
    """Thin, SOLID-compliant wrapper around LiteLLM.

    All callers go through this class so model, key, and retry logic
    live in exactly one place.
    """

    def __init__(self) -> None:
        settings = get_settings()
        self._model = settings.llm.model
        self._analysis_model = settings.llm.analysis_model
        self._temperature = settings.llm.temperature
        self._max_tokens = settings.llm.max_tokens
        self._timeout = settings.llm.timeout
        self._max_retries = settings.llm.max_retries

        litellm.set_verbose = False
        if settings.llm.api_key:
            os.environ.setdefault("OPENAI_API_KEY", settings.llm.api_key)

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        response_format: Optional[dict] = None,
    ) -> str:
        kwargs: dict[str, Any] = {
            "model": model or self._model,
            "messages": messages,
            "temperature": temperature if temperature is not None else self._temperature,
            "max_tokens": max_tokens or self._max_tokens,
            "timeout": self._timeout,
            "num_retries": self._max_retries,
        }
        if response_format:
            kwargs["response_format"] = response_format

        response = await litellm.acompletion(**kwargs)
        return response.choices[0].message.content or ""

    async def complete_structured(
        self,
        messages: list[dict[str, str]],
        schema: Type[T],
        *,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> T:
        """Return a validated Pydantic model parsed from JSON output."""
        schema_str = json.dumps(schema.model_json_schema(), indent=2)
        system_injection = (
            f"\n\nYou MUST respond with valid JSON matching this schema:\n```json\n{schema_str}\n```"
            "\nReturn ONLY the JSON object. No explanations, no markdown fences."
        )

        patched = list(messages)
        if patched and patched[0]["role"] == "system":
            patched[0] = {**patched[0], "content": patched[0]["content"] + system_injection}
        else:
            patched.insert(0, {"role": "system", "content": system_injection.strip()})

        raw = await self.complete(
            patched,
            model=model or self._analysis_model,
            temperature=temperature,
            response_format={"type": "json_object"},
        )

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            logger.error("LLM returned invalid JSON: %s", raw[:500])
            raise ValueError(f"LLM did not return valid JSON: {exc}") from exc

        return schema.model_validate(data)

    async def complete_analysis(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: Optional[float] = None,
    ) -> str:
        """Use the cheaper analysis model for classification / extraction tasks."""
        return await self.complete(
            messages,
            model=self._analysis_model,
            temperature=temperature,
        )


_client: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    global _client
    if _client is None:
        _client = LLMClient()
    return _client
