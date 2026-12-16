import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import phrasebook
from app.adapter import LiveAdapter, MockAdapter, NotConfigured, Transcript, _extract_text
from app.quota import QuotaExceeded, QuotaGuard
from app.service import ConsentRequired, CounterService


class FakeLive:
    name = "live"
    calls = 0

    def transcribe(self, clip, filename="", duration_sec=6.0):
        FakeLive.calls += 1
        return Transcript("hello", "live", 10, duration_sec / 60.0)


class TestScaffold(unittest.TestCase):
    def test_mock_deterministic_and_labelled(self):
        a = MockAdapter().transcribe(b"x", "clinic.mp4")
        self.assertEqual(a.source, "mock")
        self.assertIn("appointment", a.text)
        self.assertEqual(a.minutes_charged, 0.0)

    def test_consent_required(self):
        with self.assertRaises(ConsentRequired):
            CounterService(MockAdapter()).transcribe(b"x", "clinic.mp4", consent=False)

    def test_two_way_session_and_queue(self):
        svc = CounterService(MockAdapter())
        svc.transcribe(b"x", "pharmacy.mp4", consent=True)
        svc.staff_reply("Please wait here.")
        self.assertEqual(svc.next_queue(), 1)
        ticket = svc.ticket()
        self.assertEqual(len(ticket["needs"]), 1)
        self.assertEqual(ticket["adapter"], "mock")

    def test_cache_saves_quota(self):
        FakeLive.calls = 0
        q = QuotaGuard()
        first = q.transcribe(FakeLive(), b"same-clip", duration_sec=60)
        second = q.transcribe(FakeLive(), b"same-clip", duration_sec=60)
        self.assertEqual(FakeLive.calls, 1)
        self.assertEqual(second.source, "cached")
        self.assertEqual(second.minutes_charged, 0.0)
        self.assertAlmostEqual(q.used, 1.0)
        self.assertEqual(first.source, "live")

    def test_reserve_protects_judge_minutes(self):
        q = QuotaGuard(budget_minutes=100, reserve_minutes=25)
        q.used = 74.5
        with self.assertRaises(QuotaExceeded):
            q.transcribe(FakeLive(), b"new", duration_sec=60)

    def test_clip_too_long_rejected_before_charge(self):
        with self.assertRaises(ValueError):
            QuotaGuard().transcribe(FakeLive(), b"x", duration_sec=999)

    def test_live_refuses_unconfigured(self):
        with self.assertRaises(NotConfigured):
            LiveAdapter("", "", "").transcribe(b"x")

    def test_extract_text_documented_shape(self):
        data = {"feedback_id": "f1", "prediction": [[
            {"prediction": "Hello.", "timestamp_start_sec": 0.0,
             "timestamp_end_sec": 1.0, "finished": True},
            {"prediction": "I need medicine.", "timestamp_start_sec": 1.0,
             "timestamp_end_sec": 3.0, "finished": True}]]}
        self.assertEqual(_extract_text(data), "Hello. I need medicine.")
        self.assertEqual(_extract_text({"prediction": []}), "")

    def test_live_v1_upload_and_poll(self):
        calls = []
        adapter = LiveAdapter("https://api.example.test/v1", "/sign/translations",
                              "test-key", poll_interval_sec=0)
        def fake(method, url, payload=None, raw=None, content_type="application/json"):
            calls.append((method, url, payload))
            if url.endswith("/files"):
                self.assertIn(b'name="purpose"', raw)
                self.assertLess(raw.index(b'name="purpose"'), raw.index(b'name="file"'))
                return 201, {"id": "file_1", "status": "ready"}
            if method == "POST":
                self.assertEqual(payload["model"], "iris.5.view")
                self.assertEqual(payload["input"], {"file_id": "file_1"})
                return 202, {"id": "slrtx_1", "status": "queued"}
            return 200, {"id": "slrtx_1", "status": "completed",
                         "text": "Thank you.", "confidence": 0.9,
                         "usage": {"input_seconds": 12}}
        adapter._request = fake
        result = adapter.transcribe(b"clip", "x.mp4", duration_sec=12)
        self.assertEqual(result.text, "Thank you.")
        self.assertEqual(result.source, "live")
        self.assertAlmostEqual(result.minutes_charged, 0.2)
        self.assertEqual(calls[-1][1],
                         "https://api.example.test/v1/sign/translations/slrtx_1")

    def test_offline_phrasebook(self):
        self.assertTrue(phrasebook.replies("clinic"))
        self.assertTrue(phrasebook.search("queue"))


if __name__ == "__main__":
    unittest.main()
