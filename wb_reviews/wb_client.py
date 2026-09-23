"""Клиент официального API отзывов Wildberries (feedbacks-api)."""

from __future__ import annotations

import time
from dataclasses import dataclass

import requests

BASE_URL = "https://feedbacks-api.wildberries.ru"


@dataclass
class Review:
    id: str
    rating: int
    text: str
    pros: str
    cons: str
    product_name: str
    brand: str
    user_name: str

    @classmethod
    def from_api(cls, item: dict) -> "Review":
        details = item.get("productDetails") or {}
        return cls(
            id=item["id"],
            rating=int(item.get("productValuation") or 0),
            text=(item.get("text") or "").strip(),
            pros=(item.get("pros") or "").strip(),
            cons=(item.get("cons") or "").strip(),
            product_name=details.get("productName") or "",
            brand=details.get("brandName") or "",
            user_name=(item.get("userName") or "").strip(),
        )


class WBClient:
    def __init__(self, token: str, session: requests.Session | None = None):
        self.session = session or requests.Session()
        self.session.headers["Authorization"] = token

    def unanswered(self, limit: int = 100) -> list[Review]:
        resp = self.session.get(
            f"{BASE_URL}/api/v1/feedbacks",
            params={"isAnswered": "false", "take": limit, "skip": 0, "order": "dateDesc"},
            timeout=30,
        )
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("error"):
            raise RuntimeError(f"WB API: {payload.get('errorText')}")
        items = (payload.get("data") or {}).get("feedbacks") or []
        return [Review.from_api(i) for i in items]

    def answer(self, review_id: str, text: str) -> None:
        resp = self.session.post(
            f"{BASE_URL}/api/v1/feedbacks/answer",
            json={"id": review_id, "text": text},
            timeout=30,
        )
        resp.raise_for_status()
        # WB ограничивает частоту запросов — делаем паузу между ответами.
        time.sleep(0.4)
