"""API response shapes.

Candidate schemas and HR schemas are separate on purpose: the candidate side
never has fields for guides, scores, jobs, or other candidates, so nothing of
that kind can be serialised to a candidate even by mistake.
"""
from datetime import datetime

from pydantic import BaseModel, Field

# ----------------------------------------------------------------- candidate side


class CandidateQuestion(BaseModel):
    id: str
    ordinal: int
    text: str


class CandidateAnswerState(BaseModel):
    question_id: str
    kind: str
    submitted_at: datetime
    text: str | None = None
    audio_original_name: str | None = None


class CandidateInterview(BaseModel):
    first_name: str
    role: str
    questions: list[CandidateQuestion]
    answers: dict[str, CandidateAnswerState]
    next_question_id: str | None
    completed: bool


class CandidateSubmitResponse(BaseModel):
    status: str = "received"
    question_id: str
    answer_id: str
    submitted_at: datetime
    duplicate: bool
    next_question_id: str | None
    completed: bool


# ----------------------------------------------------------------- HR side


class LoginRequest(BaseModel):
    email: str


class HRUserOut(BaseModel):
    id: str
    email: str
    name: str


class LoginResponse(BaseModel):
    token: str
    user: HRUserOut
    mock: bool = True
    note: str = "Mock sign-in: any seeded HR email signs in without a password."


class RoleSummary(BaseModel):
    id: str
    name: str
    candidate_count: int
    answers_count: int
    queued: int
    scored: int
    failed: int
    needs_person: int


class CandidateRow(BaseModel):
    id: str
    name: str
    email: str
    role_id: str
    invite_path: str
    answered_questions: int
    total_questions: int
    avg_effective_score: float | None
    counted_scores: int
    queued: int
    failed: int
    needs_person: int
    has_audio: bool
    last_submitted_at: datetime | None


class JobOut(BaseModel):
    id: str
    status: str  # queued | scored | failed | needs_person
    attempts: int
    last_error: str | None
    needs_person_reason: str | None
    updated_at: datetime


class SuggestionOut(BaseModel):
    score: int
    reason: str
    evidence: list[str]
    flags: dict
    model: str
    created_at: datetime
    counts: bool  # False when the job is needs_person: shown as provisional, never as the score


class OverrideOut(BaseModel):
    id: str
    score: int
    reason: str
    hr_user: HRUserOut
    created_at: datetime


class AnswerOut(BaseModel):
    id: str
    question_id: str
    kind: str
    text: str | None
    audio_original_name: str | None
    audio_mime: str | None
    audio_bytes: int | None
    audio_url: str | None
    submitted_at: datetime
    is_current: bool
    superseded_by_id: str | None
    job: JobOut | None
    suggestion: SuggestionOut | None
    overrides: list[OverrideOut]
    effective_score: int | None
    effective_source: str | None  # "override" | "suggested" | None


class QuestionOut(BaseModel):
    id: str
    ordinal: int
    text: str
    guide: dict


class CandidateDetail(BaseModel):
    id: str
    name: str
    email: str
    role: RoleSummary | None = None
    role_name: str
    invite_path: str
    questions: list[QuestionOut]
    answers: list[AnswerOut]
    avg_effective_score: float | None


class OverrideRequest(BaseModel):
    score: int = Field(ge=1, le=4)
    reason: str = Field(min_length=5, max_length=2000)


class JobRow(BaseModel):
    job: JobOut
    answer_id: str
    question_id: str
    candidate_id: str
    candidate_name: str
    role_name: str
    is_current: bool
    kind: str


class JobBoard(BaseModel):
    counts: dict[str, int]
    jobs: list[JobRow]


class NeedsPersonRow(BaseModel):
    answer_id: str
    candidate_id: str
    candidate_name: str
    role_name: str
    question_id: str
    kind: str
    reason: str
    provisional_score: int | None
    is_current: bool


class AgreementRow(BaseModel):
    answer_id: str
    question_id: str
    hr_score: int
    suggested_score: int | None
    job_status: str | None


class AgreementReport(BaseModel):
    compared: int
    exact: int
    within_one: int
    exact_rate: float | None
    within_one_rate: float | None
    mean_abs_diff: float | None
    rows: list[AgreementRow]
