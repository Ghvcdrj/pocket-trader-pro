"""Автоответчик на отзывы Wildberries.

Примеры:
    python -m wb_reviews --demo            # показать, как работает, без токена WB
    python -m wb_reviews                   # сделать черновики ответов в drafts.csv
    python -m wb_reviews --send            # опубликовать ответы на отзывы 4–5 звёзд
    python -m wb_reviews --send --min-rating 1   # отвечать на все отзывы
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path

from .ai import ReplyWriter
from .wb_client import Review, WBClient

DEMO_REVIEWS = [
    Review("demo-1", 5, "Платье село идеально, ткань приятная, муж оценил!", "Качество ткани", "", "Платье летнее миди", "Lumiere", "Анна"),
    Review("demo-2", 2, "Пришло с затяжкой на рукаве, очень расстроилась.", "", "Брак", "Свитер оверсайз", "Lumiere", "Покупатель"),
    Review("demo-3", 4, "", "Цвет как на фото", "Размер маломерит", "Джинсы mom fit", "Lumiere", "Ольга"),
]


def load_env(path: Path = Path(".env")) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"'))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wb_reviews", description="ИИ-ответы на отзывы Wildberries")
    parser.add_argument("--demo", action="store_true", help="прогнать на примерах, без Wildberries")
    parser.add_argument("--send", action="store_true", help="публиковать ответы (иначе только черновики)")
    parser.add_argument("--min-rating", type=int, default=4, help="публиковать автоматически только от этой оценки (по умолчанию 4)")
    parser.add_argument("--limit", type=int, default=50, help="сколько отзывов обработать за запуск")
    parser.add_argument("--out", default="drafts.csv", help="файл с черновиками")
    args = parser.parse_args(argv)

    load_env()
    shop = os.environ.get("SHOP_NAME", "Наш магазин")
    writer = ReplyWriter(shop, os.environ.get("SHOP_NOTES", ""))

    if args.demo:
        reviews, wb = DEMO_REVIEWS, None
    else:
        token = os.environ.get("WB_TOKEN")
        if not token:
            print("Нет WB_TOKEN. Создайте токен в кабинете продавца (Настройки → Доступ к API, категория «Вопросы и отзывы») и впишите в .env", file=sys.stderr)
            return 1
        wb = WBClient(token)
        reviews = wb.unanswered(args.limit)

    print(f"Отзывов без ответа: {len(reviews)}")
    rows = []
    for review in reviews:
        try:
            reply = writer.write(review)
        except Exception as exc:  # один плохой отзыв не должен останавливать остальные
            print(f"[{review.id}] ошибка: {exc}", file=sys.stderr)
            continue

        status = "черновик"
        if args.send and wb and review.rating >= args.min_rating:
            wb.answer(review.id, reply)
            status = "опубликован"

        print(f"\n★{review.rating} {review.product_name} — {status}\nОтзыв: {review.text or review.pros or review.cons}\nОтвет: {reply}")
        rows.append({"id": review.id, "rating": review.rating, "product": review.product_name,
                     "review": review.text, "reply": reply, "status": status})

    if rows:
        with open(args.out, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(f"\nСохранено в {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
