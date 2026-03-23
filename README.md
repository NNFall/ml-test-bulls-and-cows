# Bulls and Cows: AI vs AI (Yandex AI Studio)

Терминальная программа на Python, где два агента играют в «Быки и коровы» по классическим правилам (4 цифры, без повторений).

## Что реализовано

- Игровой движок `GameEngine`:
  - смена ролей по раундам (`CodeMaker`/`CodeBreaker`),
  - валидация кода и попыток,
  - корректный расчет быков и коров,
  - определение победителя раунда и всей игры,
  - логирование всех ходов.
- Два режима агентов:
  - `local` (без API, для отладки и воспроизводимых тестов),
  - `yandex` (OpenAI-compatible API для Yandex AI Studio).
- Подготовлены промты и JSON-схемы для обоих агентов.
- Есть примеры логов 3 игр (`logs/samples/*.txt`).

## Структура проекта

- `main.py` — CLI запуск игр.
- `bulls_and_cows/engine.py` — игровой движок.
- `bulls_and_cows/agents.py` — реализации `CodeMaker`/`CodeBreaker`.
- `bulls_and_cows/llm_client.py` — клиент OpenAI-compatible API.
- `bulls_and_cows/validation.py` — валидация и расчет bulls/cows.
- `prompts/` — промты агентов.
- `prompts/schemas/` — JSON-схемы ответов.
- `logs/submission/` — финальные 3 лога для сдачи (`game_1.txt`, `game_2.txt`, `game_3.txt`).
- `archive_logs/` — архив старых тестовых логов.
- `report.md` — краткий отчет.
- `YANDEX_SETUP_RU.md` — подробная пошаговая настройка Yandex Cloud/AI Studio.

## Требования

- Python 3.12+
- Пакет `openai` (для `--provider yandex`)

Установка:

```bash
pip install -r requirements.txt
```

## Запуск

### 1) Локальный режим (без API)

```bash
python main.py --provider local --games 3 --max-turns 0 --logs-dir logs/samples --save-prefix sample_game --seed 42
```

### 2) Yandex AI Studio режим

1. Пройди подробный чеклист из `YANDEX_SETUP_RU.md`.
2. Создай 2 агента в Yandex AI Studio:
   - `CodeMaker`:
     - инструкция: `prompts/codemaker_prompt.md`
     - схема: `prompts/schemas/codemaker_unified.schema.json` (одна схема для двух типов ответа)
   - `CodeBreaker`:
     - инструкция: `prompts/codebreaker_prompt.md`
     - схема: `prompts/schemas/codebreaker_guess.schema.json`
3. Настрой переменные окружения (см. `.env.example`).
4. Запусти:

```bash
python main.py --provider yandex --games 3 --max-turns 0 --logs-dir logs --save-prefix yandex_game
```

Если endpoint/модель отличаются, передайте их явно:

```bash
python main.py --provider yandex --base-url <url> --model <model_name>
```

## Логика определения победителя

- Игра состоит из нескольких раундов (по умолчанию 2), роли меняются каждый раунд.
- По умолчанию запуск идет без лимита ходов (`--max-turns 0`).
- Победитель раунда:
  - если `CodeBreaker` угадал число — победил `CodeBreaker`;
  - иначе победил `CodeMaker`.
- Победитель матча:
  - для каждого игрока считается средний score в роли `CodeBreaker` по всем его раундам;
  - score раунда:
    - `turns_used`, если угадал;
    - штрафное значение, если не угадал (актуально при явном лимите ходов или технической остановке).
  - победитель — игрок с меньшим средним score; при равенстве — ничья.

## Важные технические детали

- Движок всегда пересчитывает `bulls/cows` локально, чтобы гарантировать корректность результата.
- Если LLM вернул невалидный JSON или невалидное число, используется fallback-стратегия и это фиксируется в логах.
- Валидация числа: строго 4 цифры, первая не `0`, все цифры уникальны.

## Файлы для сдачи (готово)

- Исходный код проекта (`main.py`, `bulls_and_cows/*`, `prompts/*`).
- README: `README.md`.
- Промты агентов:
  - `prompts/codemaker_prompt.md`
  - `prompts/codebreaker_prompt.md`
- Примеры логов 3 игр:
  - `logs/submission/game_1.txt`
  - `logs/submission/game_2.txt`
  - `logs/submission/game_3.txt`
- Краткий отчет: `report.md`.
