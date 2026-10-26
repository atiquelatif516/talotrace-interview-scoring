# Interview scoring

A small internal app for the HR take-home. Candidates answer six interview
questions from a personal link; a background job asks a language model to
suggest a 1–4 score against the grading guide; HR reads the suggestion and
the reason, and decides.

**HR decides. The system suggests.** A suggestion only counts when its job is
`scored`; failed jobs and answers that need a person never show up as a score.

- `backend/` – Python 3.12, FastAPI, SQLAlchemy, SQLite. Owns the data, the rules and the permissions.
- `frontend/` – Next.js 16 (App Router, TypeScript, Tailwind). Two areas: `/interview/<token>` and `/hr`.
- `data/pack/` – the challenge data pack (synthetic). `questions.md`, 35 answers (5 audio), HR reference scores.
- [`ARCHITECTURE.md`](ARCHITECTURE.md) – one-page note: data model, endpoints, how an answer becomes a score, what was left out.

## What is mocked (and labelled as such)

| Thing | Status |
|---|---|
| HR sign-in | **Mocked.** Pick a seeded HR email, no password. The API still issues a bearer token and every HR route requires it. |
| Email to candidates | **Mocked.** HR copies the personal link from the candidate list instead. |
| Audio transcription | **Not built.** Audio answers are stored, HR can play them, and the job lands in *needs a person*. |
| The scorer | **Real.** Every job calls Anthropic's Messages API (`claude-opus-5-5` by default). Tests replace the client with a fake. |

## Setup

Requirements: Python 3.12+, Node 20+, an Anthropic API key.

```bash
# 1. backend
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then put your key in ANTHROPIC_API_KEY=
python -m app.seed ../data/pack # loads questions, candidates, answers, queues 36 scoring jobs

# 2. frontend
cd ../frontend
npm install
cp .env.example .env.local      # NEXT_PUBLIC_API_URL=http://localhost:8000
```

The seed is idempotent; run it again and nothing is duplicated. It also adds
one synthetic candidate of our own (`T9001`, "injection case") whose answer
tries to instruct the scorer.

## Run

Two terminals:

```bash
# API + background scorer, http://localhost:8000  (docs at /docs)
cd backend && python -m uvicorn app.main:app --port 8000

# UI, http://localhost:3000
cd frontend && npm run dev
```

If port 3000 is taken, run `npm run dev -- --port 3001` and add
`http://localhost:3001` to `CORS_ORIGINS` in `backend/.env`.

Then:

1. Open http://localhost:3000/hr/login, sign in as any HR user.
2. **Scoring jobs** shows the 36 jobs moving from *queued* to *scored* / *needs a person* (about a minute for the pack).
3. Open a role, then a candidate: each answer with its suggested score, the reason, the quoted evidence, and *Set HR score* (a reason is required).
4. **Copy link** on a candidate row gives their personal interview URL. Open it in a private window to act as the candidate.

To start over: stop the API, delete `backend/data/`, run the seed again.

## Test

```bash
cd backend && python -m pytest -q      # 33 tests, no network, fake model client
cd frontend && npx tsc --noEmit && npm run lint
```

The backend tests cover: double-click and resubmission dedupe, superseded
answers, audio upload, candidate payloads never containing grades or guides,
HR routes rejecting missing or candidate credentials, model output validation
(out-of-range score, non-JSON, fabricated evidence), failed jobs showing no
score and being retryable, and answers that instruct the scorer landing in
*needs a person* even when the model returns a 4.

## Job statuses

| Status | Meaning | HR sees |
|---|---|---|
| `queued` | waiting for, or being processed by, the worker | "Waiting for the scorer" |
| `scored` | model output validated and stored | suggested score + reason + evidence; counts unless HR overrides |
| `failed` | API error, invalid JSON, schema violation, cut-off | the error and a **Retry** button; no score |
| `needs_person` | empty answer, audio, instruction attempt, off-topic, low confidence, unverifiable evidence | the reason, the model's provisional read (not counted), **Retry** and **Set HR score** |
