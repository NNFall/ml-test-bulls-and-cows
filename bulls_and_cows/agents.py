from __future__ import annotations

import json
import logging
import random
from dataclasses import dataclass
from typing import Protocol

from .llm_client import OpenAICompatibleClient
from .schemas import SchemaError, extract_guess, extract_score, extract_secret
from .validation import bulls_and_cows, first_valid_not_used, generate_all_codes, validate_code


@dataclass(slots=True)
class TurnHint:
    turn: int
    guess: str
    bulls: int
    cows: int

    def to_dict(self) -> dict[str, int | str]:
        return {
            "turn": self.turn,
            "guess": self.guess,
            "bulls": self.bulls,
            "cows": self.cows,
        }


class CodeMaker(Protocol):
    def start_round(self, round_id: int, opponent_name: str) -> str:
        ...

    def score_guess(self, secret: str, guess: str, history: list[TurnHint]) -> tuple[int, int]:
        ...


class CodeBreaker(Protocol):
    def start_round(self, round_id: int, opponent_name: str) -> None:
        ...

    def make_guess(self, history: list[TurnHint]) -> str:
        ...


class LocalCodeMaker:
    def __init__(self, rng: random.Random) -> None:
        self._rng = rng
        self._all_codes = generate_all_codes()

    def start_round(self, round_id: int, opponent_name: str) -> str:
        return self._rng.choice(self._all_codes)

    def score_guess(self, secret: str, guess: str, history: list[TurnHint]) -> tuple[int, int]:
        return bulls_and_cows(secret, guess)


class LocalCodeBreaker:
    def __init__(self, rng: random.Random) -> None:
        self._rng = rng
        self._all_codes = generate_all_codes()
        self._used: set[str] = set()

    def start_round(self, round_id: int, opponent_name: str) -> None:
        self._used.clear()

    def make_guess(self, history: list[TurnHint]) -> str:
        candidates = self._all_codes
        for item in history:
            candidates = [
                code
                for code in candidates
                if bulls_and_cows(code, item.guess) == (item.bulls, item.cows)
            ]

        guess = first_valid_not_used(candidates, self._used)
        if guess is None:
            guess = first_valid_not_used(self._all_codes, self._used)
        if guess is None:
            raise RuntimeError("Не осталось валидных попыток")

        self._used.add(guess)
        return guess


class LLMCodeMaker:
    def __init__(
        self,
        name: str,
        client: OpenAICompatibleClient,
        system_prompt: str,
        rng: random.Random,
        logger: logging.Logger,
        retries: int = 3,
    ) -> None:
        self.name = name
        self._client = client
        self._system_prompt = system_prompt
        self._rng = rng
        self._logger = logger
        self._retries = retries
        self._fallback = LocalCodeMaker(rng)
        self._used_secrets: set[str] = set()

    def start_round(self, round_id: int, opponent_name: str) -> str:
        nonce = self._rng.randint(1000, 9999)
        forbidden = sorted(self._used_secrets | {"1234", "4321", "5678", "8765", "9876"})
        user_prompt = (
            "Task: choose a secret code for Bulls and Cows.\n"
            "Rules: 4 digits, unique digits, first digit is non-zero.\n"
            "Avoid trivial patterns and frequently used demo numbers.\n"
            "Use the nonce to diversify the choice.\n"
            "Return JSON only: {\"secret\": \"1234\"}.\n"
            f"Round: {round_id}. Opponent: {opponent_name}.\n"
            f"Nonce: {nonce}\n"
            f"Forbidden secrets: {forbidden}"
        )

        for attempt in range(1, self._retries + 1):
            try:
                payload = self._client.ask_json(self._system_prompt, user_prompt)
                secret = extract_secret(payload)
                if secret in forbidden:
                    raise SchemaError(f"Запрещенный/шаблонный секрет: {secret}")
                self._used_secrets.add(secret)
                return secret
            except Exception as exc:
                self._logger.warning(
                    "CodeMaker %s: некорректный ответ с секретом на попытке %s: %s",
                    self.name,
                    attempt,
                    exc,
                )

        secret = self._fallback.start_round(round_id, opponent_name)
        while secret in forbidden:
            secret = self._fallback.start_round(round_id, opponent_name)
        self._used_secrets.add(secret)
        self._logger.warning("CodeMaker %s: использован резервный секрет: %s", self.name, secret)
        return secret

    def score_guess(self, secret: str, guess: str, history: list[TurnHint]) -> tuple[int, int]:
        validate_code(secret, "secret")
        validate_code(guess, "guess")

        user_prompt = (
            "Task: score a Bulls and Cows guess against the secret code.\n"
            "Rules reminder: bulls = correct digit in correct place, cows = correct digit wrong place.\n"
            "Return JSON only: {\"bulls\": 0, \"cows\": 0}.\n"
            f"Secret: {secret}\n"
            f"Guess: {guess}\n"
            f"History (for context): {json.dumps([h.to_dict() for h in history], ensure_ascii=True)}"
        )

        for attempt in range(1, self._retries + 1):
            try:
                payload = self._client.ask_json(self._system_prompt, user_prompt)
                score = extract_score(payload)
                return score.bulls, score.cows
            except Exception as exc:
                self._logger.warning(
                    "CodeMaker %s: некорректный ответ с оценкой на попытке %s: %s",
                    self.name,
                    attempt,
                    exc,
                )

        fallback = bulls_and_cows(secret, guess)
        self._logger.warning(
            "CodeMaker %s: использован резервный подсчет для попытки %s: %s",
            self.name,
            guess,
            fallback,
        )
        return fallback


class LLMCodeBreaker:
    def __init__(
        self,
        name: str,
        client: OpenAICompatibleClient,
        system_prompt: str,
        rng: random.Random,
        logger: logging.Logger,
        retries: int = 3,
    ) -> None:
        self.name = name
        self._client = client
        self._system_prompt = system_prompt
        self._rng = rng
        self._logger = logger
        self._retries = retries
        self._fallback = LocalCodeBreaker(rng)
        self._used: set[str] = set()

    def start_round(self, round_id: int, opponent_name: str) -> None:
        self._used.clear()
        self._fallback.start_round(round_id, opponent_name)

    def make_guess(self, history: list[TurnHint]) -> str:
        user_prompt = (
            "Task: suggest next guess in Bulls and Cows.\n"
            "Rules: guess must be a 4-digit string with unique digits and non-zero first digit.\n"
            "Use history to stay logically consistent.\n"
            "Return JSON only: {\"guess\": \"1234\"}.\n"
            f"History: {json.dumps([h.to_dict() for h in history], ensure_ascii=True)}"
        )

        for attempt in range(1, self._retries + 1):
            try:
                payload = self._client.ask_json(self._system_prompt, user_prompt)
                guess = extract_guess(payload)
                if guess in self._used:
                    raise SchemaError(f"Повторная попытка: {guess}")
                self._used.add(guess)
                return guess
            except Exception as exc:
                self._logger.warning(
                    "CodeBreaker %s: некорректная попытка на шаге %s: %s",
                    self.name,
                    attempt,
                    exc,
                )

        guess = self._fallback.make_guess(history)
        self._used.add(guess)
        self._logger.warning("CodeBreaker %s: использована резервная попытка: %s", self.name, guess)
        return guess
