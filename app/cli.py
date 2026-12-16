"""CLI: python3 -m app.cli demo|phrases|quota"""
from __future__ import annotations

import json
import sys

from .service import CounterService


def main(argv: list[str]) -> int:
    svc = CounterService()
    cmd = argv[1] if len(argv) > 1 else "demo"
    if cmd == "demo":
        print("SignCounter demo (MOCK adapter — not the real Sign-Speak API)")
        for name in ("clinic.mp4", "pharmacy.mp4", "price.mp4"):
            turn = svc.transcribe(b"sample:" + name.encode(), name, 6, consent=True)
            print(f"  customer [{turn['source']}] {turn['text']}")
        svc.staff_reply(svc.phrases("clinic")["staff_replies"][0])
        print(f"  queue #{svc.next_queue()}")
        print(json.dumps(svc.ticket()["quota"]))
    elif cmd == "phrases":
        print(json.dumps(svc.phrases(argv[2] if len(argv) > 2 else "general"), indent=2))
    elif cmd == "quota":
        print(json.dumps(svc.quota.status(), indent=2))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
