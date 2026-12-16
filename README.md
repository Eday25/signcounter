# SignCounter — IRIS 5 Hackathon (Sign-Speak)

Two-way service counter for Deaf customers, built for the IRIS 5 Hackathon.
**Status 16 Dec 2026: LIVE integration verified.** Registered for the
hackathon, $100 / 400-credit balance confirmed in the portal (no card),
and two official Sign-Speak sample clips translated exactly via the v1
API ("How are you?" iris.5.view, 35.9s, confidence 0.92; "How do I get
to the store from here?" iris.5.glimpse, 32.3s, confidence 0.99).
Total credits used: 0.057 of 400. Not yet submitted (deadline
1 Jan 2027 11:59 WIB). A labelled mock adapter remains for offline dev.

## Concept (why this can score)

Judging: impact on Deaf community 30%, technical 25%, innovation 20%,
accessibility/UX 15%, demo 10%.

- Problem: clinic/pharmacy/shop counters assume speech. A Deaf customer
  signs; staff cannot understand; paper notes are slow and error-prone.
- SignCounter: customer signs to camera / uploads a short clip →
  Sign-Speak IRIS 5 ASL→English text shown **large** for staff → staff taps
  a reply chip or types → shown large for the customer, optional browser
  voice → queue number + a needs ticket staff can act on.
- Differentiators vs a plain translator demo: (1) genuinely two-way,
  (2) offline phrase cards + staff chips so the counter never goes blank
  when API/quota/network fails, (3) consent gate before any clip is sent,
  (4) quota guard with a protected judge reserve + clip cache, so the
  prototype still works when judges try it 1–5 Jan 2027,
  (5) privacy: clips are not stored by the app; logs carry no content.
- Honest scope: IRIS 5 translates ASL→English. This is not BISINDO/
  Indonesian sign language; the pitch must say so plainly.

## Architecture

```
static/index.html  accessible UI (large text, aria-live, keyboard focus,
                   speechSynthesis, sample buttons labelled mock)
app/server.py      stdlib HTTP: /, /api/health, /api/phrases,
                   /api/transcribe, /api/reply, /api/queue, /api/ticket
app/service.py     CounterService: consent gate, turns, queue, ticket
app/quota.py       QuotaGuard: 100-min budget, 25-min judge reserve,
                   per-clip <=120s cap, sha256 result cache (0-min repeats)
app/adapter.py     MockAdapter (deterministic, offline) |
                   LiveAdapter (env-configured plug-in; refuses unconfigured)
app/phrasebook.py  offline staff replies + customer cards (clinic/pharmacy/shop)
app/cli.py         demo | phrases | quota
tests/test_app.py  8 unit tests, stdlib unittest
```

Python 3 stdlib only — runs on the VM with Rp0, no installs.

## Run (mock)

```bash
cd ~/workspace/iris-signspeak
python3 -m unittest discover -s tests -v
python3 -m app.cli demo
python3 -m app.server 8765   # http://127.0.0.1:8765
```

## Real API integration (verified 16 Dec 2026)

Portal keys are for `api.sign-speak.com/v1` (the legacy unversioned
`/recognize-sign` in the older docs rejects `s8k_` keys with 401).
Authoritative spec: `GET https://api.sign-speak.com/v1/openapi.json`.
Flow in `app/adapter.py`: `Authorization: Bearer <secret key>` ->
`POST /v1/files` (multipart, `purpose=input` part before `file`) ->
poll file until `ready` -> `POST /v1/sign/translations`
`{model: "iris.5.view", input: {file_id}}` -> poll until `completed`
(`text`, `confidence`, `segments`, `usage.input_seconds`).
Key lives only in local `.env` (gitignored, chmod 600).
Camera capture (`getUserMedia` + MediaRecorder, 20s cap) and clip
upload with real duration are wired in the UI.

Portal rates (1 credit = $0.25): iris.5.glimpse 0.2 credits/min
($0.05/min), glance 0.5 ($0.125), view 0.8 ($0.20), gaze 1.2 ($0.30);
usage cap 10 input-hours per rolling 30 days. The $100 hackathon
credit is 400 credits, expiring 16 Dec 2027; nothing is charged when
credits run out.

## Quota plan (internal guard: 100 input-minutes; credit buys far more)

| Use | Minutes |
|---|---|
| Smoke tests | 5 |
| Integration dev | 20 |
| Demo recording (cached clips reused) | 25 |
| **Judge reserve (protected by QuotaGuard)** | **25** |
| Contingency | 25 |

Savers: mock-first development, sha256 cache, <=120s clip cap (target
5–15s phrases), batch all test phrases into one session, precompute demo
clip results once and replay from cache, per-session live cap in UI copy.
Rules: nothing is charged when credits run out; continued use needs a
paid plan the entrant chooses — we do not choose it (paid hold).

## Evaluation metrics (report honestly in submission)

- Task success: % of 10 scripted counter phrases translated usably
  (human-rated: exact / usable / wrong), with the sample source stated.
- Latency: median/p95 clip→text seconds; minutes charged per clip.
- Quota: minutes used by phase vs plan; cache hit rate.
- Accessibility checks: keyboard-only flow, 200% zoom, contrast,
  aria-live announcement, offline mode still completes a transaction.
- Failure behaviour: no consent → blocked; quota exhausted → offline
  cards; API error → visible error, never a fake transcript.

## Demo video (≤3 min, YouTube/Vimeo public or unlisted) + submission

Script: 0:00 problem at a clinic counter → 0:20 sign a phrase, large text
appears → 0:50 staff chip reply + queue number → 1:20 pharmacy phrase +
voice playback → 1:50 offline cards when API is off → 2:15 quota/privacy/
consent design → 2:40 impact + honest ASL-only scope. Captions on.
Only consented/sample ASL footage; no third-party copyrighted material.

Submission form needs: name/email, project name, short description,
problem/who (≤1000 chars), which parts are new (≤1000), working prototype
live link free for judges through 5 Jan 2027, demo video link, how
Sign-Speak is integrated (≤1000), technical verification (repo link
helps), product feedback. One entry, final once submitted — submit only
after a full dry-run checklist. Deadline **1 Jan 2027 11:59 WIB**
(31 Dec 2026 11:59 PM ET). AI assistance disclosed honestly if asked.

## Hosting note

Prototype must be reachable free by judges through 5 Jan 2027. Decide at
build time: free static+serverless host or VM tunnel — only options that
cost Rp0 and need no card. Keep the API key server-side; add rate limits
so public traffic cannot burn the judge reserve.
