"""Offline fallback: staff reply chips + customer phrase cards.

Works with no API, no quota, no network — the counter never goes blank.
English first (IRIS 5 outputs English ASL translation); staff replies are
shown in large text and can be spoken via browser speechSynthesis.
"""
from __future__ import annotations

STAFF_REPLIES = {
    "clinic": [
        "Please take a queue number and wait for your name on the screen.",
        "The doctor will see you in about 15 minutes.",
        "Please show your ID card and insurance card.",
        "Do you have pain? Point to where it hurts.",
    ],
    "pharmacy": [
        "This medicine is taken twice a day after food.",
        "We are out of stock; it arrives tomorrow morning.",
        "Please wait here, I will prepare your medicine.",
    ],
    "shop": [
        "The total is shown on the screen. Cash or card?",
        "Please wait a moment, I will check the stock.",
        "Thank you, please come again.",
    ],
    "general": [
        "I understand. Please wait a moment.",
        "Can you sign that again, more slowly?",
        "Please write or type it here if that is easier.",
        "Your queue number is on the screen now.",
    ],
}

CUSTOMER_CARDS = [
    "I am Deaf. Please face me and use this screen.",
    "I need help, please.",
    "How much does this cost?",
    "Where is the toilet?",
    "I have an appointment today.",
    "Please write it down for me.",
]


def replies(category: str = "general") -> list[str]:
    return STAFF_REPLIES.get(category, STAFF_REPLIES["general"])


def search(query: str) -> list[str]:
    q = query.lower()
    pool = [p for v in STAFF_REPLIES.values() for p in v] + CUSTOMER_CARDS
    return [p for p in pool if q in p.lower()]
