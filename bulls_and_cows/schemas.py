from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from .validation import validate_code


class SchemaError(ValueError):
    """Raised when model output does not match expected JSON schema."""


@dataclass(slots=True)
class Score:
    bulls: int
    cows: int


def parse_json_object(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if not text:
        raise SchemaError("Empty model response")

    if text.startswith("```"):
        text = _strip_code_fences(text)

    obj = _try_load_json(text)
    if obj is None:
        match = re.search(r"\{.*\}", text, flags=re.S)
        if not match:
            raise SchemaError(f"Could not locate JSON object in response: {raw!r}")
        obj = _try_load_json(match.group(0))

    if not isinstance(obj, dict):
        raise SchemaError("Response JSON must be an object")
    return obj


def extract_secret(payload: dict[str, Any]) -> str:
    secret = payload.get("secret")
    if not isinstance(secret, str):
        raise SchemaError("Field 'secret' must be a string")
    validate_code(secret, "secret")
    return secret


def extract_guess(payload: dict[str, Any]) -> str:
    guess = payload.get("guess")
    if not isinstance(guess, str):
        raise SchemaError("Field 'guess' must be a string")
    validate_code(guess, "guess")
    return guess


def extract_score(payload: dict[str, Any]) -> Score:
    bulls = payload.get("bulls")
    cows = payload.get("cows")
    if not isinstance(bulls, int) or not isinstance(cows, int):
        raise SchemaError("Fields 'bulls' and 'cows' must be integers")
    if not (0 <= bulls <= 4 and 0 <= cows <= 4 and bulls + cows <= 4):
        raise SchemaError("Invalid bulls/cows values")
    return Score(bulls=bulls, cows=cows)


def _try_load_json(text: str) -> Any | None:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _strip_code_fences(text: str) -> str:
    lines = text.splitlines()
    if not lines:
        return text
    if lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()
