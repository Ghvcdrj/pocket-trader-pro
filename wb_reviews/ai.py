"""Генерация ответов на отзывы с помощью ИИ (Gemini или Claude)."""

from __future__ import annotations

import os
import time

from .wb_client import Review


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


def build_system_prompt(shop_name: str, shop_notes: str = "") -> str:
    notes = f"\nЗаметки магазина (можно использовать как факты):\n{shop_notes}\n" if shop_notes else ""
    return SYSTEM_PROMPT.format(shop=shop_name, notes=notes)


def make_writer(shop_name: str, shop_notes: str = ""):
    """Gemini, если задан GEMINI_API_KEY, иначе Claude."""
    if os.environ.get("GEMINI_API_KEY"):
        return GeminiReplyWriter(shop_name, shop_notes)
    return ReplyWriter(shop_name, shop_notes)


class GeminiReplyWriter:
    def __init__(self, shop_name: str, shop_notes: str = "", client=None):
        if client is None:
            from google import genai

            client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
        self.client = client
        self.system = build_system_prompt(shop_name, shop_notes)
        self.model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
        # Бесплатный тариф Gemini разрешает около 10 запросов в минуту.
        self.pause = float(os.environ.get("GEMINI_PAUSE_SEC", "7"))
        self._last_call = 0.0

    def _generate(self, review: Review):
        from google.genai import types

        wait = self.pause - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()
        return self.client.models.generate_content(
            model=self.model,
            contents=build_user_message(review),
            config=types.GenerateContentConfig(
                system_instruction=self.system,
                max_output_tokens=1024,
                thinking_config=types.ThinkingConfig(thinking_budget=0),
            ),
        )

    def write(self, review: Review) -> str:
        from google.genai import errors

        try:
            response = self._generate(review)
        except errors.ClientError as exc:
            if exc.code != 429:
                raise
            time.sleep(60)  # упёрлись в лимит бесплатного тарифа — ждём минуту и пробуем ещё раз
            response = self._generate(review)
        text = (response.text or "").strip()
        if not text:
            raise RuntimeError("Gemini вернул пустой ответ (возможно, сработал фильтр) — ответьте вручную.")
        return text[:1000]


class ReplyWriter:
    def __init__(self, shop_name: str, shop_notes: str = "", client=None):
        if client is None:
            import anthropic

            client = anthropic.Anthropic()
        self.client = client
        self.system = build_system_prompt(shop_name, shop_notes)
        self.model = os.environ.get("CLAUDE_MODEL", "claude-opus-5")

    def write(self, review: Review) -> str:
        response = self.client.beta.messages.create(
            model=self.model,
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
