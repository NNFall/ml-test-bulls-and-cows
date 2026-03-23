from __future__ import annotations

import argparse
import os
import random
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from bulls_and_cows.agents import LLMCodeBreaker, LLMCodeMaker, LocalCodeBreaker, LocalCodeMaker
from bulls_and_cows.engine import GameEngine, MatchResult, Player
from bulls_and_cows.io_utils import read_text_file, setup_game_logger
from bulls_and_cows.llm_client import LLMConfig, OpenAICompatibleClient


DEFAULT_BASE_URL = "https://ai.api.cloud.yandex.net/v1"
DEFAULT_MODEL = "yandexgpt/latest"


def load_env_file(path: Path = Path(".env")) -> None:
    """Load KEY=VALUE pairs from .env into process environment."""
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().lstrip("\ufeff")
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(slots=True)
class RunStats:
    total_games: int
    wins: dict[str, int]
    draws: int
    avg_turns_when_guessed: float


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Матч 'Быки и коровы' между двумя ИИ-агентами (CodeMaker/CodeBreaker)."
    )
    parser.add_argument("--provider", choices=["local", "yandex"], default="local")
    parser.add_argument("--games", type=int, default=1)
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument(
        "--max-turns",
        type=int,
        default=0,
        help="Лимит ходов в раунде. 0 = без лимита (рекомендуется).",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--logs-dir", type=Path, default=Path("logs"))
    parser.add_argument("--save-prefix", default="game")
    parser.add_argument("--verbose", action="store_true")

    parser.add_argument("--base-url", default=os.getenv("YANDEX_BASE_URL", DEFAULT_BASE_URL))
    parser.add_argument("--model", default=os.getenv("YANDEX_MODEL", DEFAULT_MODEL))
    parser.add_argument("--api-key", default=os.getenv("YANDEX_API_KEY"))
    parser.add_argument("--folder-id", default=os.getenv("YANDEX_FOLDER_ID"))

    return parser.parse_args()


def build_players(
    provider: str,
    seed: int,
    logger,
    base_url: str,
    model: str,
    api_key: str | None,
    folder_id: str | None,
) -> tuple[Player, Player]:
    rng = random.Random(seed)
    seed_a = rng.randint(1, 10_000_000)
    seed_b = rng.randint(1, 10_000_000)

    if provider == "local":
        player_a = Player(
            name="Agent_A",
            codemaker=LocalCodeMaker(random.Random(seed_a)),
            codebreaker=LocalCodeBreaker(random.Random(seed_a + 11)),
        )
        player_b = Player(
            name="Agent_B",
            codemaker=LocalCodeMaker(random.Random(seed_b)),
            codebreaker=LocalCodeBreaker(random.Random(seed_b + 11)),
        )
        return player_a, player_b

    if not api_key:
        raise ValueError("Для --provider yandex требуется переменная YANDEX_API_KEY")

    root_dir = Path(__file__).resolve().parent
    codemaker_prompt = read_text_file(root_dir / "prompts" / "codemaker_prompt.md")
    codebreaker_prompt = read_text_file(root_dir / "prompts" / "codebreaker_prompt.md")

    client_a = OpenAICompatibleClient(
        LLMConfig(
            api_key=api_key,
            base_url=base_url,
            model=model,
            folder_id=folder_id,
        )
    )
    client_b = OpenAICompatibleClient(
        LLMConfig(
            api_key=api_key,
            base_url=base_url,
            model=model,
            folder_id=folder_id,
        )
    )

    player_a = Player(
        name="Agent_A",
        codemaker=LLMCodeMaker(
            name="Agent_A_CodeMaker",
            client=client_a,
            system_prompt=codemaker_prompt,
            rng=random.Random(seed_a),
            logger=logger,
        ),
        codebreaker=LLMCodeBreaker(
            name="Agent_A_CodeBreaker",
            client=client_a,
            system_prompt=codebreaker_prompt,
            rng=random.Random(seed_a + 11),
            logger=logger,
        ),
    )
    player_b = Player(
        name="Agent_B",
        codemaker=LLMCodeMaker(
            name="Agent_B_CodeMaker",
            client=client_b,
            system_prompt=codemaker_prompt,
            rng=random.Random(seed_b),
            logger=logger,
        ),
        codebreaker=LLMCodeBreaker(
            name="Agent_B_CodeBreaker",
            client=client_b,
            system_prompt=codebreaker_prompt,
            rng=random.Random(seed_b + 11),
            logger=logger,
        ),
    )
    return player_a, player_b


def compute_stats(results: list[MatchResult], player_a: str, player_b: str) -> RunStats:
    wins = {player_a: 0, player_b: 0}
    draws = 0
    turns: list[int] = []

    for result in results:
        if result.winner == "Ничья":
            draws += 1
        else:
            wins[result.winner] = wins.get(result.winner, 0) + 1

        for round_result in result.rounds:
            if round_result.guessed:
                turns.append(round_result.turns_used)

    avg_turns = (sum(turns) / len(turns)) if turns else 0.0
    return RunStats(
        total_games=len(results),
        wins=wins,
        draws=draws,
        avg_turns_when_guessed=avg_turns,
    )


def print_stats(stats: RunStats) -> None:
    print("=" * 72)
    print("Сводка запуска")
    print(f"Всего игр: {stats.total_games}")
    for player_name, wins in stats.wins.items():
        print(f"Побед {player_name}: {wins}")
    print(f"Ничьих: {stats.draws}")
    print(f"Среднее число ходов до угадывания: {stats.avg_turns_when_guessed:.2f}")
    print("=" * 72)


def main() -> None:
    load_env_file()
    args = parse_args()
    max_turns: int | None = None if args.max_turns == 0 else args.max_turns
    args.logs_dir.mkdir(parents=True, exist_ok=True)

    run_results: list[MatchResult] = []
    utc_stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")

    for game_idx in range(1, args.games + 1):
        game_seed = args.seed + game_idx * 1000
        log_filename = f"{args.save_prefix}_{utc_stamp}_{game_idx}.txt"
        log_path = args.logs_dir / log_filename
        logger = setup_game_logger(log_path=log_path, verbose=args.verbose)

        player_a, player_b = build_players(
            provider=args.provider,
            seed=game_seed,
            logger=logger,
            base_url=args.base_url,
            model=args.model,
            api_key=args.api_key,
            folder_id=args.folder_id,
        )

        engine = GameEngine(
            player_a=player_a,
            player_b=player_b,
            logger=logger,
            max_turns=max_turns,
            rounds=args.rounds,
            rng=random.Random(game_seed + 222),
        )

        match_result = engine.play_match(game_number=game_idx)
        run_results.append(match_result)

        print(f"Игра {game_idx}, победитель: {match_result.winner}")
        print(f"Лог сохранен: {log_path}")

    stats = compute_stats(run_results, player_a="Agent_A", player_b="Agent_B")
    print_stats(stats)


if __name__ == "__main__":
    main()
