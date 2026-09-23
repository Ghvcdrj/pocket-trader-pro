"""Мастер настройки: спрашивает ключи и сохраняет их в .env, чтобы не редактировать файл вручную.

    python -m wb_reviews.setup ai   # ключ ИИ (Gemini)
    python -m wb_reviews.setup wb   # токен Wildberries и название магазина
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ENV = Path(".env")
EXAMPLE = Path(".env.example")


def read_env(path: Path = ENV) -> dict[str, str]:
    values = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"')
    return values


def set_value(key: str, value: str, path: Path = ENV) -> None:
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    for i, line in enumerate(lines):
        if line.split("=", 1)[0].strip() == key:
            lines[i] = f"{key}={value}"
            break
    else:
        lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def ask(key: str, prompt: str) -> None:
    value = ""
    while not value:
        value = input(prompt).strip().strip('"')
    set_value(key, value)
    print("Сохранено.\n")


def main(argv: list[str]) -> int:
    if not ENV.exists() and EXAMPLE.exists():
        shutil.copy(EXAMPLE, ENV)
    env = read_env()
    what = argv[0] if argv else "ai"

    if what == "ai" and not (env.get("GEMINI_API_KEY") or env.get("ANTHROPIC_API_KEY")):
        print("Нужен бесплатный ключ Gemini. Получить: https://aistudio.google.com/apikey")
        ask("GEMINI_API_KEY", "Вставьте ключ (правой кнопкой мыши в окне) и нажмите Enter: ")

    if what == "wb":
        if not env.get("WB_TOKEN"):
            print("Нужен токен Wildberries: кабинет продавца → Настройки → Доступ к API → «Вопросы и отзывы».")
            ask("WB_TOKEN", "Вставьте токен и нажмите Enter: ")
        if env.get("SHOP_NAME", "Lumiere") == "Lumiere":
            ask("SHOP_NAME", "Название вашего магазина: ")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
