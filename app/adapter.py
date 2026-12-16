"""Adapter layer for Sign-Speak IRIS 5.

LiveAdapter implements the official v1 API verified 16 Dec 2026 from
GET https://api.sign-speak.com/v1/openapi.json (portal keys are
'for api.sign-speak.com/v1'; the legacy unversioned /recognize-sign
rejects s8k_ keys with 401): Authorization: Bearer <secret key>,
POST /v1/files (multipart, purpose=input part before file part) ->
poll GET /v1/files/{id} until status=ready ->
POST /v1/sign/translations {model: iris.5.*, input: {file_id}} (202) ->
poll GET /v1/sign/translations/{id} until status=completed
{text, confidence, segments, usage:{input_seconds}}.
Portal rates: iris.5.view 0.8 credits/min = $0.20/min (1 credit=$0.25)
against the $100 / 400-credit hackathon balance.
Key comes only from SIGNSPEAK_API_KEY env / local .env, never from code.
MockAdapter is deterministic, offline, and clearly labelled mock.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.request
from pathlib import Path
from dataclasses import asdict, dataclass


@dataclass
class Transcript:
    text: str
    source: str  # mock | live | cached | offline
    latency_ms: int
    minutes_charged: float
    confidence: float | None = None  # only if real API returns it

    def to_dict(self) -> dict:
        return asdict(self)


class NotConfigured(RuntimeError):
    pass


MOCK_PHRASES = [
    ("pharmacy", "I need medicine for a headache, please."),
    ("clinic", "I have an appointment at ten. Where do I check in?"),
    ("price", "How much does this cost?"),
    ("queue", "What is my queue number?"),
    ("help", "Can you help me, please? I am Deaf."),
    ("thanks", "Thank you very much."),
]


class MockAdapter:
    """Deterministic stand-in so UI/tests/demo flow work with Rp0 and no key."""

    name = "mock"

    def transcribe(self, clip: bytes, filename: str = "", duration_sec: float = 6.0) -> Transcript:
        start = time.perf_counter()
        hay = (filename or "").lower()
        text = next((t for k, t in MOCK_PHRASES if k in hay), None)
        if text is None:
            idx = int(hashlib.sha256(clip or b"empty").hexdigest(), 16) % len(MOCK_PHRASES)
            text = MOCK_PHRASES[idx][1]
        return Transcript(
            text=text,
            source="mock",
            latency_ms=max(1, int((time.perf_counter() - start) * 1000)),
            minutes_charged=0.0,
        )


def _extract_text(data) -> str:
    """Collect prediction strings from the documented nested shape,
    tolerating flatter variants without inventing a transcript."""
    parts: list[str] = []

    def walk(node):
        if isinstance(node, dict):
            pred = node.get("prediction")
            if isinstance(pred, str) and pred.strip():
                parts.append(pred.strip())
            for v in node.values():
                if isinstance(v, (dict, list)):
                    walk(v)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data.get("prediction") if isinstance(data, dict) else data)
    if not parts and isinstance(data, dict):
        for k in ("text", "transcript", "caption"):
            if isinstance(data.get(k), str) and data[k].strip():
                return data[k].strip()
    return " ".join(parts)


class LiveAdapter:
    """Real Sign-Speak v1 adapter. Refuses to run without an API key."""

    name = "live"

    def __init__(self, api_url: str | None = None, path: str | None = None,
                 api_key: str | None = None, model: str | None = None,
                 poll_interval_sec: float = 2.0, poll_timeout_sec: float = 300.0):
        self.api_url = (api_url if api_url is not None else os.environ.get(
            "SIGNSPEAK_API_URL", "https://api.sign-speak.com/v1")).rstrip("/")
        self.path = path if path is not None else os.environ.get(
            "SIGNSPEAK_TRANSCRIBE_PATH", "/sign/translations")
        if not self.path.startswith("/"):
            self.path = "/" + self.path
        self.api_key = api_key if api_key is not None else os.environ.get("SIGNSPEAK_API_KEY", "")
        self.model = model if model is not None else os.environ.get("SIGNSPEAK_MODEL", "iris.5.view")
        self.poll_interval_sec = poll_interval_sec
        self.poll_timeout_sec = poll_timeout_sec

    def configured(self) -> bool:
        return bool(self.api_url and self.path and self.api_key)

    def _request(self, method: str, url: str, payload: dict | None = None,
                 raw: bytes | None = None, content_type: str = "application/json") -> tuple[int, dict]:
        data = raw if raw is not None else (
            json.dumps(payload).encode() if payload is not None else None)
        req = urllib.request.Request(
            url, data=data,
            headers={"Content-Type": content_type,
                     "Authorization": f"Bearer {self.api_key}"},
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:  # noqa: S310 - official API host
                return resp.status, json.loads(resp.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")[:500]
            raise RuntimeError(f"Sign-Speak API HTTP {e.code}: {body}") from e

    def _upload(self, clip: bytes, filename: str) -> str:
        boundary = "----signcounter" + hashlib.sha256(clip[:4096]).hexdigest()[:16]
        name = (filename or "clip.mp4").replace('"', "")
        body = b"".join([
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"purpose\"\r\n\r\ninput\r\n".encode(),
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
            f"Content-Type: application/octet-stream\r\n\r\n".encode(),
            clip, f"\r\n--{boundary}--\r\n".encode(),
        ])
        _, data = self._request("POST", self.api_url + "/files", raw=body,
                                content_type=f"multipart/form-data; boundary={boundary}")
        file_id = data.get("id")
        if not file_id:
            raise RuntimeError(f"upload response without id: {sorted(data)}")
        deadline = time.perf_counter() + self.poll_timeout_sec
        while data.get("status") == "processing":
            if time.perf_counter() > deadline:
                raise RuntimeError(f"file {file_id} still processing after {self.poll_timeout_sec:.0f}s")
            time.sleep(self.poll_interval_sec)
            _, data = self._request("GET", f"{self.api_url}/files/{file_id}")
        if data.get("status") != "ready":
            raise RuntimeError(f"file {file_id} status={data.get('status')} error={data.get('error')}")
        return file_id

    def transcribe(self, clip: bytes, filename: str = "", duration_sec: float = 6.0) -> Transcript:
        if not self.configured():
            raise NotConfigured(
                "Live Sign-Speak API not configured: set SIGNSPEAK_API_KEY "
                "(secret key from client.sign-speak.com) in local .env. Never commit the key."
            )
        start = time.perf_counter()
        file_id = self._upload(clip, filename)
        _, data = self._request("POST", self.api_url + self.path, {
            "model": self.model,
            "input": {"file_id": file_id},
            "hint": "Short phrase signed at a clinic, pharmacy or shop service counter.",
        })
        job_id = data.get("id")
        if not job_id:
            raise RuntimeError(f"translation response without id: {sorted(data)}")
        deadline = start + self.poll_timeout_sec
        while data.get("status") not in ("completed", "failed", "canceled", "cancelled"):
            if time.perf_counter() > deadline:
                raise RuntimeError(f"translation {job_id} not finished within {self.poll_timeout_sec:.0f}s")
            time.sleep(self.poll_interval_sec)
            _, data = self._request("GET", f"{self.api_url}{self.path}/{job_id}")
        if data.get("status") != "completed":
            raise RuntimeError(f"translation {job_id} status={data.get('status')} error={data.get('error')}")
        text = (data.get("text") or "").strip() or _extract_text(data)
        if not text:
            raise RuntimeError(f"completed translation with empty text: {sorted(data)}")
        billed = (data.get("usage") or {}).get("input_seconds", duration_sec)
        return Transcript(
            text=text, source="live",
            latency_ms=int((time.perf_counter() - start) * 1000),
            minutes_charged=round(float(billed) / 60.0, 4),
            confidence=data.get("confidence"),
        )


def load_dotenv(path: str | Path | None = None) -> None:
    """Load local .env (gitignored) into os.environ without overriding."""
    env_path = Path(path) if path else Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def get_adapter(mode: str | None = None):
    load_dotenv()
    mode = (mode or os.environ.get("SIGNSPEAK_MODE", "mock")).lower()
    if mode == "live":
        return LiveAdapter()
    if mode == "mock":
        return MockAdapter()
    raise ValueError(f"unknown SIGNSPEAK_MODE: {mode}")
