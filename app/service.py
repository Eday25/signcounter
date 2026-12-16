"""Conversation service: two-way counter session with consent + ticket."""
from __future__ import annotations

import itertools
import time

from . import phrasebook
from .adapter import get_adapter
from .quota import QuotaGuard


class ConsentRequired(RuntimeError):
    pass


class CounterService:
    def __init__(self, adapter=None, quota: QuotaGuard | None = None):
        self.adapter = adapter or get_adapter()
        self.quota = quota or QuotaGuard()
        self.turns: list[dict] = []
        self._queue = itertools.count(1)
        self.queue_number: int | None = None

    def transcribe(self, clip: bytes, filename: str = "", duration_sec: float = 6.0,
                   consent: bool = False) -> dict:
        if not consent:
            raise ConsentRequired(
                "ASL video needs the signer's consent (hackathon rules); "
                "tick consent before recording/uploading.")
        result = self.quota.transcribe(self.adapter, clip, filename, duration_sec)
        turn = {"role": "customer", "text": result.text, "source": result.source,
                "latency_ms": result.latency_ms, "minutes_charged": result.minutes_charged,
                "ts": int(time.time())}
        self.turns.append(turn)
        return turn

    def staff_reply(self, text: str) -> dict:
        text = (text or "").strip()
        if not text:
            raise ValueError("empty reply")
        turn = {"role": "staff", "text": text, "source": "typed", "ts": int(time.time())}
        self.turns.append(turn)
        return turn

    def next_queue(self) -> int:
        self.queue_number = next(self._queue)
        return self.queue_number

    def ticket(self) -> dict:
        needs = [t["text"] for t in self.turns if t["role"] == "customer"]
        return {"queue_number": self.queue_number, "needs": needs,
                "turns": self.turns, "quota": self.quota.status(),
                "adapter": self.adapter.name}

    def reset(self) -> None:
        self.turns = []
        self.queue_number = None

    @staticmethod
    def phrases(category: str = "general") -> dict:
        return {"staff_replies": phrasebook.replies(category),
                "customer_cards": phrasebook.CUSTOMER_CARDS}
