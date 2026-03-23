from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .schemas import parse_json_object


@dataclass(slots=True)
class LLMConfig:
    api_key: str
    model: str
    base_url: str
    folder_id: str | None = None
    timeout_s: float = 60.0
    temperature: float = 0.2
    max_tokens: int = 256


class OpenAICompatibleClient:
    """Thin wrapper around OpenAI-compatible chat completion endpoint."""

    def __init__(self, config: LLMConfig) -> None:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError(
                "Package 'openai' is required for Yandex provider. Install dependencies from requirements.txt"
            ) from exc

        headers: dict[str, str] = {}
        if config.folder_id:
            headers["x-folder-id"] = config.folder_id

        self._config = config
        self._resolved_model = _resolve_model_uri(config.model, config.folder_id)
        self._client = OpenAI(
            api_key=config.api_key,
            base_url=config.base_url,
            default_headers=headers or None,
            timeout=config.timeout_s,
        )

    def ask_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        payload = dict(
            model=self._resolved_model,
            temperature=self._config.temperature,
            max_tokens=self._config.max_tokens,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )

        try:
            response = self._client.chat.completions.create(
                **payload,
                response_format={"type": "json_object"},
            )
        except Exception:
            response = self._client.chat.completions.create(**payload)
        content = _extract_text_content(response.choices[0].message.content)
        return parse_json_object(content)


def _extract_text_content(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks: list[str] = []
        for part in content:
            text = None
            if isinstance(part, dict):
                text = part.get("text")
            else:
                text = getattr(part, "text", None)
            if isinstance(text, str):
                chunks.append(text)
        return "\n".join(chunks).strip()
    return str(content)


def _resolve_model_uri(model: str, folder_id: str | None) -> str:
    if "://" in model:
        return model
    if folder_id:
        return f"gpt://{folder_id}/{model}"
    return model
