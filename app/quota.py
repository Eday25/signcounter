"""Quota guard + result cache for the 100 free API minutes.

Budget plan (100 min): 5 smoke, 20 integration dev, 25 demo recording,
25 reserved for judges (1-5 Jan 2027), 25 contingency. The guard refuses
live charges that would eat the judge reserve unless explicitly overridden
by the owner (allow_reserve=True) after submission.
Cache: identical clip bytes -> cached transcript, 0 minutes. This is the
main saver during demo rehearsals.
"""
from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path

from .adapter import Transcript


class QuotaExceeded(RuntimeError):
    pass


class QuotaGuard:
    def __init__(self, budget_minutes: float = 100.0, reserve_minutes: float = 25.0,
                 per_clip_max_sec: float = 120.0, state_path: str | Path | None = None):
        self.budget = budget_minutes
        self.reserve = reserve_minutes
        self.per_clip_max_sec = per_clip_max_sec
        self.used = 0.0
        self.cache: dict[str, dict] = {}
        self._lock = threading.Lock()
        self.state_path = Path(state_path) if state_path else None
        if self.state_path and self.state_path.exists():
            data = json.loads(self.state_path.read_text())
            self.used = float(data.get("used", 0.0))
            self.cache = data.get("cache", {})

    @property
    def usable(self) -> float:
        return max(0.0, self.budget - self.reserve - self.used)

    def status(self) -> dict:
        return {"budget_minutes": self.budget, "used_minutes": round(self.used, 3),
                "reserve_minutes": self.reserve, "usable_minutes": round(self.usable, 3),
                "cached_clips": len(self.cache)}

    def _save(self) -> None:
        if self.state_path:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            self.state_path.write_text(json.dumps({"used": self.used, "cache": self.cache}))

    def transcribe(self, adapter, clip: bytes, filename: str = "",
                   duration_sec: float = 6.0, allow_reserve: bool = False) -> Transcript:
        if duration_sec <= 0 or duration_sec > self.per_clip_max_sec:
            raise ValueError(f"clip duration must be 1..{self.per_clip_max_sec:.0f}s; trim before sending")
        key = hashlib.sha256(clip or b"").hexdigest()
        with self._lock:
            if key in self.cache and adapter.name == "live":
                hit = dict(self.cache[key])
                hit.update(source="cached", minutes_charged=0.0, latency_ms=1)
                return Transcript(**hit)
            cost = 0.0 if adapter.name == "mock" else duration_sec / 60.0
            limit = self.budget if allow_reserve else self.budget - self.reserve
            if self.used + cost > limit:
                raise QuotaExceeded(
                    f"would use {self.used + cost:.2f}/{self.budget:.0f} min "
                    f"(reserve {self.reserve:.0f} min for judges); use cached/demo mode")
            result = adapter.transcribe(clip, filename, duration_sec)
            self.used += result.minutes_charged
            if adapter.name == "live":
                self.cache[key] = result.to_dict()
            self._save()
            return result
