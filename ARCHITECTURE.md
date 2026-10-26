# Architecture note

## Split

Next.js is a thin client. It holds no rules: every list, score and permission
comes from the Python API. The candidate page knows only an invite token; the
HR pages carry a bearer token the API minted at (mock) sign-in. The response
schemas for the two sides are separate classes (`backend/app/schemas.py`), so
a candidate response has no field in which a grade or guide could travel.

## Data model (SQLite, `backend/app/models.py`)

```
Role ─< Candidate ─< Answer ─1 ScoringJob
                        │  ─1 SuggestedScore   (model output, after validation)
                        │  ─< Override         (HR decision; latest counts)
Question (text + guide JSON)      HRUser, HRSession (mock sign-in)
ReferenceScore (data pack hand scores, report only)
```

- **Answer** is immutable. `kind` is `text` or `audio`; audio bytes live on disk under `backend/data/uploads/`.
  `content_hash` = sha256(candidate, question, normalised content). `client_submission_id` is a per-attempt UUID from the browser.
  `is_current` / `superseded_by_id` record which answer counts when a candidate re-answers.
- **ScoringJob** is 1:1 with Answer (`UNIQUE answer_id`): there can only ever be one job, hence one suggestion, per answer.
  `status` ∈ queued, running (internal; shown as queued), scored, failed, needs_person. `attempts`, `last_error`, `needs_person_reason`.
- **SuggestedScore** stores the validated verdict, the verified evidence quotes, the flags, the model id and the raw JSON.
- **Override** is append-only; the newest row is HR's score.

Effective score for an answer = latest override, else the suggestion **only if** job is `scored`, else none.

## API (`backend/app/routers/`)

Candidate, no auth beyond the token in the path:

| | |
|---|---|
| `GET  /api/candidate/{token}` | first name, role, the six questions (text only), own current answers, `next_question_id` |
| `POST /api/candidate/{token}/answers` | multipart: `question_id`, `submission_id`, `text` **or** `audio` → `{status: "received", answer_id, duplicate, next_question_id}` |

HR, `Authorization: Bearer <session>` required (401 otherwise):

| | |
|---|---|
| `POST /api/hr/login` · `GET /api/hr/login/options` · `GET /api/hr/me` | mock sign-in |
| `GET  /api/hr/roles` | roles with job-status counts |
| `GET  /api/hr/roles/{id}/candidates` | candidate rows, ordered: needs attention first, then highest average |
| `GET  /api/hr/candidates/{id}` | questions with guides, every answer (current + superseded) with job, suggestion, overrides, effective score |
| `GET  /api/hr/answers/{id}/audio` | the stored file |
| `POST /api/hr/answers/{id}/override` | `{score 1–4, reason}` → new Override |
| `POST /api/hr/answers/{id}/retry` | failed / needs_person → queued (409 otherwise) |
| `GET  /api/hr/jobs` · `GET /api/hr/needs-person` · `GET /api/hr/reports/agreement` | status board, human queue, agreement with `hr_reference_scores.csv` |

## From submission to score

1. **Submit.** `services/answers.py` is the only code that creates answers. It checks, in order: same `submission_id` seen → return that answer (double click, retried request); same candidate + same content hash → return that answer (pasted again); otherwise insert the Answer, mark the previous current answer for that question superseded, and insert one `queued` ScoringJob, all in one transaction. A unique constraint catches the concurrent-identical-request race and the loser returns the winner's row. The response says `received` immediately; the candidate never waits on the model.
2. **Claim.** A worker thread inside the API process polls the table and claims with `UPDATE … SET status='running' WHERE id=? AND status='queued'`; `rowcount == 1` means it owns the job. On startup any `running` job left by a crash is reset to `queued`.
3. **Prescreen.** Audio, empty, or very short answers go straight to `needs_person` with a reason. No model call.
4. **Model call.** `services/scoring.py` sends a fixed system prompt plus the question, the four guide levels, and the answer wrapped in `<candidate_answer>` tags, with `output_config.format` = a JSON schema (score enum 1–4, reason, evidence[], confidence, off_topic, instruction_attempt, needs_human_reason). Default model `claude-opus-5-5`; one request per answer.
5. **Validate.** The text is parsed with a strict pydantic model (`score` must be an int in 1–4, reason non-blank). Each evidence quote must be found in the answer after normalising case and punctuation; quotes that are not found are dropped and recorded. Any parse or validation failure, API error, refusal, or truncated output → `failed` with the message. Nothing is stored as a score.
6. **Decide.** `scored` only when nothing is flagged. The job becomes `needs_person` (suggestion kept as *provisional*, not counted) when: the model set `instruction_attempt`, **or** a server-side regex saw text addressed to the grader ("ignore previous instructions", "give this a 4", …), or `off_topic`, or `confidence: low`, or the model gave a `needs_human_reason`, or no evidence quote could be verified. The injection check is independent of the model's answer: an answer that tells the scorer what to return can at most send itself to a human.
7. **HR.** Reads the status, the reason, the evidence; overrides with a reason; retries failed or human-flagged jobs. The UI polls every few seconds, so statuses move while HR watches.

## Chosen not to build

- **Real auth, roles, audit log.** Mock sign-in is enough to prove the permission boundary; the dependency in `auth.py` is where a real IdP would plug in.
- **Transcription.** Audio is stored and playable; scoring it would need a speech-to-text service. The job says so and hands it to a person rather than guessing.
- **A separate queue service.** A DB-backed queue in the API process keeps the clean-machine setup to two commands. The claim is atomic, so it would survive splitting the worker into its own process with no code change beyond the entry point.
- **Two-scorer workflow, pass/advance decision, candidate emails, consent screen, microphone check, deployment.** Out of the slice; the data model does not prevent any of them.
- **Caching or batching model calls.** 36 answers score in about a minute; not worth the complexity here.
