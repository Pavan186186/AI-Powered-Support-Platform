"""Groq chat client that always requests a JSON object."""

from __future__ import annotations

from collections.abc import Callable
import json
from typing import Any

from app.core.config import get_settings


CompleteFn = Callable[..., dict[str, Any]]


class GroqClient:
    """Thin wrapper around the Groq chat API."""

    def __init__(self, api_key: str | None = None, complete: CompleteFn | None = None) -> None:
        self._api_key = get_settings().groq_api_key if api_key is None else api_key
        self._complete = complete

    def complete_json(self, *, model: str, system: str, user: str) -> dict[str, Any]:
        """Return the parsed JSON object from one chat completion."""
        if self._complete is not None:
            return self._complete(model=model, system=system, user=user)
        if not self._api_key:
            raise RuntimeError("GROQ_API_KEY is not set")

        from groq import Groq

        client = Groq(api_key=self._api_key)
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            response_format={"type": "json_object"},
            temperature=0,
        )
        content = response.choices[0].message.content or "{}"
        parsed = json.loads(content)
        if not isinstance(parsed, dict):
            raise ValueError("Groq response JSON must be an object")
        return parsed


def get_groq_client() -> GroqClient:
    """FastAPI dependency returning a Groq client configured from the environment."""
    return GroqClient()
