from __future__ import annotations

import logging
from pathlib import Path


def setup_game_logger(log_path: Path, verbose: bool = False) -> logging.Logger:
    logger = logging.getLogger(f"bulls_and_cows.{log_path.stem}")
    logger.handlers.clear()
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

    file_handler = logging.FileHandler(log_path, encoding="utf-8-sig")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    if verbose:
        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(logging.INFO)
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)

    return logger


def read_text_file(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()
