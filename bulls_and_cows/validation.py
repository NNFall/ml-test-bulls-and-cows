from __future__ import annotations

from itertools import permutations
from typing import Iterable

CODE_LENGTH = 4


def is_valid_code(code: str) -> bool:
    """Check that code is a 4-digit number, first digit is non-zero, and digits are unique."""
    return (
        isinstance(code, str)
        and len(code) == CODE_LENGTH
        and code.isdigit()
        and code[0] != "0"
        and len(set(code)) == CODE_LENGTH
    )


def validate_code(code: str, field_name: str = "code") -> None:
    if not is_valid_code(code):
        raise ValueError(
            f"{field_name} must be a 4-digit string with unique digits and non-zero first digit: {code!r}"
        )


def bulls_and_cows(secret: str, guess: str) -> tuple[int, int]:
    """Return (bulls, cows) for secret and guess."""
    validate_code(secret, "secret")
    validate_code(guess, "guess")

    bulls = sum(s == g for s, g in zip(secret, guess))
    secret_set = set(secret)
    cows = sum(d in secret_set for d in guess) - bulls
    return bulls, cows


def generate_all_codes() -> list[str]:
    """All valid 4-digit codes according to game rules."""
    digits = "0123456789"
    return [
        "".join(p)
        for p in permutations(digits, CODE_LENGTH)
        if p[0] != "0"
    ]


def first_valid_not_used(candidates: Iterable[str], used: set[str]) -> str | None:
    for code in candidates:
        if code not in used:
            return code
    return None
