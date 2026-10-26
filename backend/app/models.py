"""Database model.

Role -> Candidate -> Answer -> ScoringJob (1:1) -> SuggestedScore (1:1)
                                 \\-> Override (many, latest counts)

An Answer is immutable once stored. A resubmission for the same question
creates a new Answer and marks the old one superseded, so HR can always see
which one counts (`is_current`).
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid.uuid4().hex


class JobStatus:
    QUEUED = "queued"
    RUNNING = "running"  # transient; shown to HR as "queued"
    SCORED = "scored"
    FAILED = "failed"
    NEEDS_PERSON = "needs_person"


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)


class Question(Base):
    __tablename__ = "questions"
    id: Mapped[str] = mapped_column(String, primary_key=True)  # "Q1".."Q6"
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    guide: Mapped[dict] = mapped_column(JSON, nullable=False)  # {"1": "...", ..., "4": "..."}


class Candidate(Base):
    __tablename__ = "candidates"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    email: Mapped[str] = mapped_column(String, nullable=False)
    role_id: Mapped[str] = mapped_column(ForeignKey("roles.id"), nullable=False)
    invite_token: Mapped[str] = mapped_column(String, unique=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    role: Mapped[Role] = relationship()
    answers: Mapped[list["Answer"]] = relationship(back_populates="candidate", order_by="Answer.submitted_at")


class Answer(Base):
    __tablename__ = "answers"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidates.id"), nullable=False, index=True)
    question_id: Mapped[str] = mapped_column(ForeignKey("questions.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False)  # "text" | "audio"
    text: Mapped[str | None] = mapped_column(Text)
    audio_path: Mapped[str | None] = mapped_column(String)
    audio_original_name: Mapped[str | None] = mapped_column(String)
    audio_mime: Mapped[str | None] = mapped_column(String)
    audio_bytes: Mapped[int | None] = mapped_column(Integer)
    # sha256 over (candidate, question, content). Same content twice => same answer.
    content_hash: Mapped[str] = mapped_column(String, nullable=False, index=True)
    # Client-generated per attempt. Protects against double clicks / retried requests.
    client_submission_id: Mapped[str | None] = mapped_column(String, unique=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    superseded_by_id: Mapped[str | None] = mapped_column(ForeignKey("answers.id"))

    candidate: Mapped[Candidate] = relationship(back_populates="answers")
    question: Mapped[Question] = relationship()
    job: Mapped["ScoringJob | None"] = relationship(back_populates="answer", uselist=False)
    suggestion: Mapped["SuggestedScore | None"] = relationship(back_populates="answer", uselist=False)
    overrides: Mapped[list["Override"]] = relationship(back_populates="answer", order_by="Override.created_at")

    __table_args__ = (UniqueConstraint("candidate_id", "content_hash", name="uq_answer_content"),)


class ScoringJob(Base):
    __tablename__ = "scoring_jobs"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    answer_id: Mapped[str] = mapped_column(ForeignKey("answers.id"), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default=JobStatus.QUEUED, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text)
    needs_person_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    answer: Mapped[Answer] = relationship(back_populates="job")


class SuggestedScore(Base):
    """What the model suggested, after validation. One per answer; a retry replaces it."""

    __tablename__ = "suggested_scores"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    answer_id: Mapped[str] = mapped_column(ForeignKey("answers.id"), unique=True, nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[list] = mapped_column(JSON, default=list)  # verbatim quotes, verified against the answer
    flags: Mapped[dict] = mapped_column(JSON, default=dict)  # instruction_attempt, off_topic, confidence
    model: Mapped[str] = mapped_column(String, nullable=False)
    raw_response: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    answer: Mapped[Answer] = relationship(back_populates="suggestion")


class HRUser(Base):
    __tablename__ = "hr_users"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)


class HRSession(Base):
    """MOCK sign-in: a bearer token minted for a known HR email. No password."""

    __tablename__ = "hr_sessions"
    token: Mapped[str] = mapped_column(String, primary_key=True)
    hr_user_id: Mapped[str] = mapped_column(ForeignKey("hr_users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    user: Mapped[HRUser] = relationship()


class Override(Base):
    __tablename__ = "overrides"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    answer_id: Mapped[str] = mapped_column(ForeignKey("answers.id"), nullable=False, index=True)
    hr_user_id: Mapped[str] = mapped_column(ForeignKey("hr_users.id"), nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    answer: Mapped[Answer] = relationship(back_populates="overrides")
    hr_user: Mapped[HRUser] = relationship()


class ReferenceScore(Base):
    """HR hand scores from the data pack (hr_reference_scores.csv). Used only for the agreement report."""

    __tablename__ = "reference_scores"
    answer_id: Mapped[str] = mapped_column(String, primary_key=True)
    question_id: Mapped[str] = mapped_column(String, nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    scored_by: Mapped[str] = mapped_column(String, nullable=False)
