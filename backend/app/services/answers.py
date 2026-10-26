"""Answer submission: the one place that creates Answers and ScoringJobs.

Dedupe rules (in order):
1. Same `client_submission_id` seen before -> return that answer. Covers double
   clicks and retried requests.
2. Same candidate + same content hash -> return that answer. Covers the user
   pasting the same text again or re-uploading the same file.
3. Otherwise create a new Answer, mark the previous current answer for this
   question as superseded, and queue exactly one ScoringJob for the new answer.
"""
import hashlib
import os
import re
import uuid
from dataclasses import dataclass
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Answer, Candidate, JobStatus, Question, ScoringJob

ALLOWED_AUDIO_MIME = {
    "audio/mpeg",
    "audio/mp4",
    "audio/x-m4a",
    "audio/m4a",
    "audio/aac",
    "audio/wav",
    "audio/x-wav",
    "audio/webm",
    "audio/ogg",
    "video/mp4",  # some browsers label .m4a this way
    "application/octet-stream",  # fall back to extension check
}
ALLOWED_AUDIO_EXT = {".m4a", ".mp3", ".wav", ".webm", ".ogg", ".aac", ".mp4"}


@dataclass
class SubmitResult:
    answer: Answer
    duplicate: bool  # True if we returned an existing answer instead of creating one


def _hash(candidate_id: str, question_id: str, payload: bytes) -> str:
    h = hashlib.sha256()
    h.update(candidate_id.encode())
    h.update(b"|")
    h.update(question_id.encode())
    h.update(b"|")
    h.update(payload)
    return h.hexdigest()


def _normalise_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _find_existing(db: Session, candidate: Candidate, submission_id: str | None, content_hash: str) -> Answer | None:
    if submission_id:
        hit = db.query(Answer).filter(Answer.client_submission_id == submission_id).first()
        if hit:
            if hit.candidate_id != candidate.id:
                # Someone reused another candidate's submission id. Treat as a fresh attempt.
                return None
            return hit
    return (
        db.query(Answer)
        .filter(Answer.candidate_id == candidate.id, Answer.content_hash == content_hash)
        .first()
    )


def _store(
    db: Session,
    candidate: Candidate,
    question: Question,
    *,
    kind: str,
    content_hash: str,
    submission_id: str | None,
    text: str | None = None,
    audio: dict | None = None,
    answer_id: str | None = None,
    submitted_at: datetime | None = None,
) -> SubmitResult:
    existing = _find_existing(db, candidate, submission_id, content_hash)
    if existing:
        return SubmitResult(existing, duplicate=True)

    previous = (
        db.query(Answer)
        .filter(Answer.candidate_id == candidate.id, Answer.question_id == question.id, Answer.is_current.is_(True))
        .all()
    )
    answer = Answer(
        id=answer_id or uuid.uuid4().hex,
        candidate_id=candidate.id,
        question_id=question.id,
        kind=kind,
        text=text,
        content_hash=content_hash,
        client_submission_id=submission_id,
        is_current=True,
        **(audio or {}),
    )
    if submitted_at:
        answer.submitted_at = submitted_at
    db.add(answer)
    db.flush()  # the new row must exist before old rows can point at it
    for old in previous:
        old.is_current = False
        old.superseded_by_id = answer.id
    db.add(ScoringJob(answer_id=answer.id, status=JobStatus.QUEUED))
    try:
        db.commit()
    except IntegrityError:
        # Lost a race with an identical concurrent request: return the winner.
        db.rollback()
        existing = _find_existing(db, candidate, submission_id, content_hash)
        if existing:
            return SubmitResult(existing, duplicate=True)
        raise
    db.refresh(answer)
    return SubmitResult(answer, duplicate=False)


def submit_text(
    db: Session,
    candidate: Candidate,
    question: Question,
    text: str,
    submission_id: str | None,
    *,
    answer_id: str | None = None,
    submitted_at: datetime | None = None,
) -> SubmitResult:
    clean = _normalise_text(text or "")
    content_hash = _hash(candidate.id, question.id, clean.encode("utf-8"))
    return _store(
        db,
        candidate,
        question,
        kind="text",
        content_hash=content_hash,
        submission_id=submission_id,
        text=text,
        answer_id=answer_id,
        submitted_at=submitted_at,
    )


def submit_audio(
    db: Session,
    candidate: Candidate,
    question: Question,
    data: bytes,
    original_name: str,
    mime: str | None,
    submission_id: str | None,
    *,
    answer_id: str | None = None,
    submitted_at: datetime | None = None,
) -> SubmitResult:
    ext = os.path.splitext(original_name or "")[1].lower()
    if not data:
        raise HTTPException(status_code=400, detail="The audio file is empty")
    if len(data) > settings.max_audio_bytes:
        raise HTTPException(status_code=413, detail="Audio file is larger than 25 MB")
    if (mime not in ALLOWED_AUDIO_MIME) and (ext not in ALLOWED_AUDIO_EXT):
        raise HTTPException(status_code=415, detail="Please upload an audio file (m4a, mp3, wav, webm, ogg)")

    content_hash = _hash(candidate.id, question.id, data)
    existing = _find_existing(db, candidate, submission_id, content_hash)
    if existing:
        return SubmitResult(existing, duplicate=True)

    os.makedirs(settings.upload_dir, exist_ok=True)
    stored_name = f"{candidate.id}_{question.id}_{content_hash[:16]}{ext or '.bin'}"
    path = os.path.join(settings.upload_dir, stored_name)
    with open(path, "wb") as f:
        f.write(data)

    return _store(
        db,
        candidate,
        question,
        kind="audio",
        content_hash=content_hash,
        submission_id=submission_id,
        audio={
            "audio_path": path,
            "audio_original_name": original_name,
            "audio_mime": mime or "application/octet-stream",
            "audio_bytes": len(data),
        },
        answer_id=answer_id,
        submitted_at=submitted_at,
    )


def requeue(db: Session, job: ScoringJob) -> ScoringJob:
    """HR retry. Allowed from failed or needs_person; a queued job is left alone."""
    if job.status in (JobStatus.QUEUED, JobStatus.RUNNING):
        return job
    job.status = JobStatus.QUEUED
    job.last_error = None
    job.needs_person_reason = None
    job.started_at = None
    job.finished_at = None
    db.commit()
    db.refresh(job)
    return job
