"""Генерация ответов на отзывы с помощью Claude."""

from __future__ import annotations

import os

import anthropic

from .wb_client import Review

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5")

SYSTEM_PROMPT = """Ты — менеджер по работе с покупателями магазина «{shop}» на Wildberries.
Пишешь публичный ответ продавца на отзыв покупателя. Ответ увидят все будущие покупатели,
поэтому он работает как реклама магазина.

Правила:
- Пиши по-русски, тепло и по-человечески, без канцелярита и шаблонных фраз.
- 2–4 предложения, не больше 500 символов.
- Обращайся по имени, если оно есть и похоже на настоящее имя.
- Упомяни конкретику из отзыва, чтобы было видно, что его прочитали.
- Положительный отзыв: поблагодари, подчеркни достоинство товара, пригласи вернуться.
- Негативный отзыв: извинись без оправданий и споров, коротко объясни или предложи решение
  (обмен/возврат через Wildberries), попроси написать в чат с продавцом. Никогда не обвиняй покупателя.
- Не выдумывай факты о товаре, скидки и обещания, которых нет в отзыве или в заметках магазина.
- Не используй эмодзи, ссылки, телефоны и e-mail (Wildberries их запрещает).
{notes}
Выведи только текст ответа, без кавычек и пояснений."""


def build_user_message(review: Review) -> str:
    parts = [
        f"Товар: {review.product_name or 'не указан'}",
        f"Оценка: {review.rating} из 5",
        f"Имя покупателя: {review.user_name or 'не указано'}",
    ]
    if review.pros:
        parts.append(f"Достоинства: {review.pros}")
    if review.cons:
        parts.append(f"Недостатки: {review.cons}")
    parts.append(f"Текст отзыва: {review.text or '(покупатель поставил только оценку)'}")
    return "\n".join(parts)


class ReplyWriter:
    def __init__(self, shop_name: str, shop_notes: str = "", client: anthropic.Anthropic | None = None):
        self.client = client or anthropic.Anthropic()
        notes = f"\nЗаметки магазина (можно использовать как факты):\n{shop_notes}\n" if shop_notes else ""
        self.system = SYSTEM_PROMPT.format(shop=shop_name, notes=notes)

    def write(self, review: Review) -> str:
        response = self.client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            thinking={"type": "adaptive"},
            output_config={"effort": "low"},
            system=[{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": build_user_message(review)}],
            betas=["server-side-fallback-2026-07-01"],
            extra_body={"fallbacks": "default"},
        )
        if response.stop_reason == "refusal":
            raise RuntimeError("Модель отказалась отвечать на этот отзыв — ответьте вручную.")
        text = "".join(b.text for b in response.content if b.type == "text").strip()
        if not text:
            raise RuntimeError("Пустой ответ модели.")
        return text[:1000]
