"""Background scorer.

A DB-backed queue: `scoring_jobs` rows with status=queued are claimed one at a
time with an atomic UPDATE (queued -> running), so a job is never scored twice
even with several worker threads. Restarting the API resets any stuck
`running` jobs back to `queued`.
"""
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import update
from sqlalchemy.orm import Session

from .config import settings
from .models import JobStatus, ScoringJob, SuggestedScore, now
from .services.scoring import ModelClient, score_answer

log = logging.getLogger("scorer")


def claim_next(db: Session) -> ScoringJob | None:
    job = (
        db.query(ScoringJob)
        .filter(ScoringJob.status == JobStatus.QUEUED)
        .order_by(ScoringJob.created_at)
        .first()
    )
    if not job:
        return None
    result = db.execute(
        update(ScoringJob)
        .where(ScoringJob.id == job.id, ScoringJob.status == JobStatus.QUEUED)
        .values(status=JobStatus.RUNNING, started_at=now(), attempts=ScoringJob.attempts + 1)
    )
    db.commit()
    if result.rowcount != 1:
        return None  # someone else got it
    db.refresh(job)
    return job


def process_job(db: Session, job: ScoringJob, client: ModelClient) -> ScoringJob:
    """Score one claimed job and persist the outcome. Safe to call directly in tests."""
    answer = job.answer
    outcome = score_answer(answer, client)

    if outcome.suggestion:
        existing = db.query(SuggestedScore).filter(SuggestedScore.answer_id == answer.id).first()
        if existing:
            db.delete(existing)
            db.flush()
        s = outcome.suggestion
        db.add(
            SuggestedScore(
                answer_id=answer.id,
                score=s.score,
                reason=s.reason,
                evidence=s.evidence,
                flags=s.flags,
                model=s.model,
                raw_response=s.raw,
            )
        )
    elif outcome.status != "scored":
        # No usable suggestion: make sure a stale one from an earlier run does not linger.
        stale = db.query(SuggestedScore).filter(SuggestedScore.answer_id == answer.id).first()
        if stale:
            db.delete(stale)

    job.status = {
        "scored": JobStatus.SCORED,
        "needs_person": JobStatus.NEEDS_PERSON,
        "failed": JobStatus.FAILED,
    }[outcome.status]
    job.needs_person_reason = outcome.needs_person_reason
    job.last_error = outcome.error
    job.finished_at = now()
    db.commit()
    db.refresh(job)
    log.info("job %s answer %s -> %s", job.id[:8], answer.id, job.status)
    return job


def reset_stuck_running(db: Session) -> int:
    result = db.execute(
        update(ScoringJob).where(ScoringJob.status == JobStatus.RUNNING).values(status=JobStatus.QUEUED, started_at=None)
    )
    db.commit()
    return result.rowcount


class Worker:
    def __init__(self, session_factory, client: ModelClient, poll_seconds: float, concurrency: int):
        self._sessions = session_factory
        self._client = client
        self._poll = poll_seconds
        self._pool = ThreadPoolExecutor(max_workers=max(1, concurrency), thread_name_prefix="scorer")
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="scorer-dispatch", daemon=True)

    def start(self):
        with self._sessions() as db:
            n = reset_stuck_running(db)
            if n:
                log.info("re-queued %d jobs left running by a previous process", n)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _loop(self):
        while not self._stop.is_set():
            dispatched = 0
            for _ in range(self._pool._max_workers):
                with self._sessions() as db:
                    job = claim_next(db)
                if not job:
                    break
                self._pool.submit(self._run, job.id)
                dispatched += 1
            if not dispatched:
                self._stop.wait(self._poll)

    def _run(self, job_id: str):
        with self._sessions() as db:
            job = db.get(ScoringJob, job_id)
            if not job:
                return
            try:
                process_job(db, job, self._client)
            except Exception:  # last line of defence: never leave a job stuck in running
                log.exception("unexpected error scoring job %s", job_id)
                db.rollback()
                job = db.get(ScoringJob, job_id)
                job.status = JobStatus.FAILED
                job.last_error = "Unexpected worker error; see server log"
                job.finished_at = now()
                db.commit()


def build_default_client() -> ModelClient:
    from .services.scoring import AnthropicModelClient

    return AnthropicModelClient(model=settings.scorer_model, api_key=settings.anthropic_api_key)
