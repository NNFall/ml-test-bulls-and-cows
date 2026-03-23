from __future__ import annotations

import logging
import random
from dataclasses import dataclass

from .agents import CodeBreaker, CodeMaker, TurnHint
from .validation import bulls_and_cows, first_valid_not_used, generate_all_codes, is_valid_code


@dataclass(slots=True)
class Player:
    name: str
    codemaker: CodeMaker
    codebreaker: CodeBreaker


@dataclass(slots=True)
class RoundResult:
    round_number: int
    codemaker_name: str
    codebreaker_name: str
    secret: str
    guessed: bool
    turns_used: int
    turns: list[TurnHint]


@dataclass(slots=True)
class MatchResult:
    game_number: int
    rounds: list[RoundResult]
    winner: str


class GameEngine:
    def __init__(
        self,
        player_a: Player,
        player_b: Player,
        logger: logging.Logger,
        max_turns: int | None = None,
        rounds: int = 2,
        rng: random.Random | None = None,
    ) -> None:
        if rounds < 2:
            raise ValueError("Игра должна содержать минимум 2 раунда для смены ролей")
        if max_turns is not None and max_turns <= 0:
            raise ValueError("max_turns должен быть > 0 или None")
        self.player_a = player_a
        self.player_b = player_b
        self.logger = logger
        self.max_turns = max_turns
        self.rounds = rounds
        self._rng = rng or random.Random()
        self._all_codes = generate_all_codes()
        self._safety_turn_cap = 200

    def play_match(self, game_number: int) -> MatchResult:
        limit_text = str(self.max_turns) if self.max_turns is not None else "без лимита"
        self.logger.info("=" * 72)
        self.logger.info("СТАРТ ИГРЫ %s", game_number)
        self.logger.info("Игроки: %s vs %s", self.player_a.name, self.player_b.name)
        self.logger.info("Правила: 4-значные числа, без повторов, лимит ходов=%s", limit_text)

        round_results: list[RoundResult] = []
        for round_number in range(1, self.rounds + 1):
            if round_number % 2 == 1:
                codemaker_player = self.player_a
                codebreaker_player = self.player_b
            else:
                codemaker_player = self.player_b
                codebreaker_player = self.player_a

            result = self._play_round(
                round_number=round_number,
                codemaker_player=codemaker_player,
                codebreaker_player=codebreaker_player,
            )
            round_results.append(result)

        winner = self._decide_match_winner(round_results)
        self.logger.info("ИГРА %s ЗАВЕРШЕНА. Победитель: %s", game_number, winner)
        self.logger.info("=" * 72)
        return MatchResult(game_number=game_number, rounds=round_results, winner=winner)

    def _play_round(
        self,
        round_number: int,
        codemaker_player: Player,
        codebreaker_player: Player,
    ) -> RoundResult:
        self.logger.info("РАУНД %s", round_number)
        self.logger.info("Загадывающий: %s | Отгадывающий: %s", codemaker_player.name, codebreaker_player.name)

        secret = codemaker_player.codemaker.start_round(
            round_id=round_number,
            opponent_name=codebreaker_player.name,
        )
        if not is_valid_code(secret):
            fallback_secret = self._rng.choice(self._all_codes)
            self.logger.warning(
                "Некорректный секрет от %s: %r. Использован резервный вариант: %s",
                codemaker_player.name,
                secret,
                fallback_secret,
            )
            secret = fallback_secret

        codebreaker_player.codebreaker.start_round(
            round_id=round_number,
            opponent_name=codemaker_player.name,
        )

        history: list[TurnHint] = []
        used_guesses: set[str] = set()

        turn = 1
        while True:
            if self.max_turns is not None and turn > self.max_turns:
                break
            if turn > self._safety_turn_cap:
                self.logger.warning(
                    "Достигнут технический предел безопасности (%s ходов). Раунд остановлен.",
                    self._safety_turn_cap,
                )
                break

            guess = codebreaker_player.codebreaker.make_guess(history)
            if (not is_valid_code(guess)) or (guess in used_guesses):
                fallback_guess = first_valid_not_used(self._all_codes, used_guesses)
                if fallback_guess is None:
                    raise RuntimeError("Не осталось доступных попыток")
                self.logger.warning(
                    "Некорректная/повторная попытка от %s: %r. Использован резервный вариант: %s",
                    codebreaker_player.name,
                    guess,
                    fallback_guess,
                )
                guess = fallback_guess

            used_guesses.add(guess)

            proposed_bulls, proposed_cows = codemaker_player.codemaker.score_guess(secret, guess, history)
            true_bulls, true_cows = bulls_and_cows(secret, guess)

            if (proposed_bulls, proposed_cows) != (true_bulls, true_cows):
                self.logger.warning(
                    "Несовпадение подсчета от %s для попытки %s. Предложено=(%s,%s), верно=(%s,%s). "
                    "Используется корректный результат.",
                    codemaker_player.name,
                    guess,
                    proposed_bulls,
                    proposed_cows,
                    true_bulls,
                    true_cows,
                )

            hint = TurnHint(turn=turn, guess=guess, bulls=true_bulls, cows=true_cows)
            history.append(hint)

            self.logger.info(
                "Ход %s: попытка=%s -> быки=%s, коровы=%s",
                turn,
                hint.guess,
                hint.bulls,
                hint.cows,
            )

            if true_bulls == 4:
                self.logger.info(
                    "Победитель раунда %s: %s (угадал за %s ходов)",
                    round_number,
                    codebreaker_player.name,
                    turn,
                )
                return RoundResult(
                    round_number=round_number,
                    codemaker_name=codemaker_player.name,
                    codebreaker_name=codebreaker_player.name,
                    secret=secret,
                    guessed=True,
                    turns_used=turn,
                    turns=history,
                )

            turn += 1

        not_guessed_turns = len(history)
        limit_text = str(self.max_turns) if self.max_turns is not None else "без лимита"
        self.logger.info(
            "Победитель раунда %s: %s (секрет не угадан, лимит=%s, сыграно ходов=%s)",
            round_number,
            codemaker_player.name,
            limit_text,
            not_guessed_turns,
        )
        return RoundResult(
            round_number=round_number,
            codemaker_name=codemaker_player.name,
            codebreaker_name=codebreaker_player.name,
            secret=secret,
            guessed=False,
            turns_used=not_guessed_turns,
            turns=history,
        )

    def _decide_match_winner(self, round_results: list[RoundResult]) -> str:
        attempts_by_breaker: dict[str, list[int]] = {}
        if self.max_turns is not None:
            penalty_base = self.max_turns
        else:
            penalty_base = max((r.turns_used for r in round_results), default=0) + 1

        for result in round_results:
            penalty_score = result.turns_used if result.guessed else penalty_base + 1
            attempts_by_breaker.setdefault(result.codebreaker_name, []).append(penalty_score)

        a_attempts = attempts_by_breaker.get(self.player_a.name, [])
        b_attempts = attempts_by_breaker.get(self.player_b.name, [])

        if not a_attempts and not b_attempts:
            return "Ничья"
        if not a_attempts:
            return self.player_b.name
        if not b_attempts:
            return self.player_a.name

        a_score = sum(a_attempts) / len(a_attempts)
        b_score = sum(b_attempts) / len(b_attempts)

        if a_score < b_score:
            return self.player_a.name
        if b_score < a_score:
            return self.player_b.name
        return "Ничья"
