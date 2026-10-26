"""HR API. Every route except login requires a (mock) HR bearer token."""
import os
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload

from ..auth import mint_session, require_hr
from ..db import get_db
from ..models import (
    Answer,
    Candidate,
    HRUser,
    JobStatus,
    Override,
    Question,
    ReferenceScore,
    Role,
    ScoringJob,
)
from ..schemas import (
    AgreementReport,
    AgreementRow,
    AnswerOut,
    CandidateDetail,
    CandidateRow,
    HRUserOut,
    JobBoard,
    JobOut,
    JobRow,
    LoginRequest,
    LoginResponse,
    NeedsPersonRow,
    OverrideOut,
    OverrideRequest,
    QuestionOut,
    RoleSummary,
    SuggestionOut,
)
from ..services import answers as answer_service

router = APIRouter(prefix="/api/hr", tags=["hr"])


def public_status(job: ScoringJob | None) -> str | None:
    if not job:
        return None
    return JobStatus.QUEUED if job.status == JobStatus.RUNNING else job.status


def effective(answer: Answer) -> tuple[int | None, str | None]:
    """HR override wins. Otherwise the suggestion counts only when the job is `scored`.
    Failed and needs_person jobs never produce a score."""
    if answer.overrides:
        return answer.overrides[-1].score, "override"
    if answer.job and answer.job.status == JobStatus.SCORED and answer.suggestion:
        return answer.suggestion.score, "suggested"
    return None, None


def answer_out(a: Answer) -> AnswerOut:
    job = a.job
    score, source = effective(a)
    suggestion = None
    if a.suggestion:
        suggestion = SuggestionOut(
            score=a.suggestion.score,
            reason=a.suggestion.reason,
            evidence=a.suggestion.evidence or [],
            flags=a.suggestion.flags or {},
            model=a.suggestion.model,
            created_at=a.suggestion.created_at,
            counts=bool(job and job.status == JobStatus.SCORED),
        )
    return AnswerOut(
        id=a.id,
        question_id=a.question_id,
        kind=a.kind,
        text=a.text,
        audio_original_name=a.audio_original_name,
        audio_mime=a.audio_mime,
        audio_bytes=a.audio_bytes,
        audio_url=f"/api/hr/answers/{a.id}/audio" if a.kind == "audio" else None,
        submitted_at=a.submitted_at,
        is_current=a.is_current,
        superseded_by_id=a.superseded_by_id,
        job=JobOut(
            id=job.id,
            status=public_status(job),
            attempts=job.attempts,
            last_error=job.last_error,
            needs_person_reason=job.needs_person_reason,
            updated_at=job.updated_at,
        )
        if job
        else None,
        suggestion=suggestion,
        overrides=[
            OverrideOut(
                id=o.id,
                score=o.score,
                reason=o.reason,
                hr_user=HRUserOut(id=o.hr_user.id, email=o.hr_user.email, name=o.hr_user.name),
                created_at=o.created_at,
            )
            for o in a.overrides
        ],
        effective_score=score,
        effective_source=source,
    )


def _avg(values: list[int]) -> float | None:
    return round(sum(values) / len(values), 2) if values else None


# ----------------------------------------------------------------- auth


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    token, user = mint_session(db, body.email)
    return LoginResponse(token=token, user=HRUserOut(id=user.id, email=user.email, name=user.name))


@router.get("/login/options", response_model=list[HRUserOut])
def login_options(db: Session = Depends(get_db)):
    """Mock sign-in helper: lists the seeded HR users so the UI can offer a picker."""
    return [HRUserOut(id=u.id, email=u.email, name=u.name) for u in db.query(HRUser).order_by(HRUser.name)]


@router.get("/me", response_model=HRUserOut)
def me(user: HRUser = Depends(require_hr)):
    return HRUserOut(id=user.id, email=user.email, name=user.name)


# ----------------------------------------------------------------- roles + candidates


@router.get("/roles", response_model=list[RoleSummary])
def roles(_: HRUser = Depends(require_hr), db: Session = Depends(get_db)):
    out = []
    for role in db.query(Role).order_by(Role.name):
        answers = (
            db.query(Answer)
            .join(Candidate)
            .options(joinedload(Answer.job))
            .filter(Candidate.role_id == role.id, Answer.is_current.is_(True))
            .all()
        )
        counts = Counter(public_status(a.job) for a in answers if a.job)
        out.append(
            RoleSummary(
                id=role.id,
                name=role.name,
                candidate_count=db.query(Candidate).filter(Candidate.role_id == role.id).count(),
                answers_count=len(answers),
                queued=counts.get("queued", 0),
                scored=counts.get("scored", 0),
                failed=counts.get("failed", 0),
                needs_person=counts.get("needs_person", 0),
            )
        )
    return out


def _candidate_row(db: Session, c: Candidate, total_questions: int) -> CandidateRow:
    current = [a for a in c.answers if a.is_current]
    scores = [s for s, _ in (effective(a) for a in current) if s is not None]
    counts = Counter(public_status(a.job) for a in current if a.job)
    return CandidateRow(
        id=c.id,
        name=c.name,
        email=c.email,
        role_id=c.role_id,
        invite_path=f"/interview/{c.invite_token}",
        answered_questions=len(current),
        total_questions=total_questions,
        avg_effective_score=_avg(scores),
        counted_scores=len(scores),
        queued=counts.get("queued", 0),
        failed=counts.get("failed", 0),
        needs_person=counts.get("needs_person", 0),
        has_audio=any(a.kind == "audio" for a in current),
        last_submitted_at=max((a.submitted_at for a in current), default=None),
    )


@router.get("/roles/{role_id}/candidates", response_model=list[CandidateRow])
def role_candidates(role_id: str, _: HRUser = Depends(require_hr), db: Session = Depends(get_db)):
    if not db.get(Role, role_id):
        raise HTTPException(status_code=404, detail="Unknown role")
    total_q = db.query(Question).count()
    rows = [
        _candidate_row(db, c, total_q)
        for c in db.query(Candidate)
        .options(joinedload(Candidate.answers).joinedload(Answer.job), joinedload(Candidate.answers).joinedload(Answer.overrides))
        .filter(Candidate.role_id == role_id)
        .all()
    ]
    # Reading order for HR: things that need a human first, then strongest candidates,
    # then whoever is still waiting on the scorer.
    rows.sort(
        key=lambda r: (
            -(r.needs_person + r.failed),
            -(r.avg_effective_score or 0),
            -r.counted_scores,
            r.name,
        )
    )
    return rows


@router.get("/candidates/{candidate_id}", response_model=CandidateDetail)
def candidate_detail(candidate_id: str, _: HRUser = Depends(require_hr), db: Session = Depends(get_db)):
    c = db.get(Candidate, candidate_id)
    if not c:
        raise HTTPException(status_code=404, detail="Unknown candidate")
    questions = db.query(Question).order_by(Question.ordinal).all()
    answers = sorted(c.answers, key=lambda a: (a.question.ordinal, a.submitted_at))
    outs = [answer_out(a) for a in answers]
    scores = [o.effective_score for o in outs if o.is_current and o.effective_score is not None]
    return CandidateDetail(
        id=c.id,
        name=c.name,
        email=c.email,
        role_name=c.role.name,
        invite_path=f"/interview/{c.invite_token}",
        questions=[QuestionOut(id=q.id, ordinal=q.ordinal, text=q.text, guide=q.guide) for q in questions],
        answers=outs,
        avg_effective_score=_avg(scores),
    )


@router.get("/answers/{answer_id}/audio")
def answer_audio(answer_id: str, _: HRUser = Depends(require_hr), db: Session = Depends(get_db)):
    a = db.get(Answer, answer_id)
    if not a or a.kind != "audio" or not a.audio_path or not os.path.exists(a.audio_path):
        raise HTTPException(status_code=404, detail="No audio for this answer")
    return FileResponse(a.audio_path, media_type=a.audio_mime or "application/octet-stream", filename=a.audio_original_name)


# ----------------------------------------------------------------- decisions


@router.post("/answers/{answer_id}/override", response_model=AnswerOut)
def override(answer_id: str, body: OverrideRequest, user: HRUser = Depends(require_hr), db: Session = Depends(get_db)):
    a = db.get(Answer, answer_id)
    if not a:
        raise HTTPException(status_code=404, detail="Unknown answer")
    db.add(Override(answer_id=a.id, hr_user_id=user.id, score=body.score, reason=body.reason.strip()))
    db.commit()
    db.refresh(a)
    return answer_out(a)


@router.post("/answers/{answer_id}/retry", response_model=AnswerOut)
def retry(answer_id: str, _: HRUser = Depends(require_hr), db: Session = Depends(get_db)):
    a = db.get(Answer, answer_id)
    if not a or not a.job:
        raise HTTPException(status_code=404, detail="Unknown answer")
    if a.job.status not in (JobStatus.FAILED, JobStatus.NEEDS_PERSON):
        raise HTTPException(status_code=409, detail=f"Job is {public_status(a.job)}; only failed or needs-a-person jobs can be retried")
    answer_service.requeue(db, a.job)
    db.refresh(a)
    return answer_out(a)


# ----------------------------------------------------------------- boards + reports


@router.get("/jobs", response_model=JobBoard)
def jobs(_: HRUser = Depends(require_hr), db: Session = Depends(get_db)):
    jobs = (
        db.query(ScoringJob)
        .options(joinedload(ScoringJob.answer).joinedload(Answer.candidate).joinedload(Candidate.role))
        .order_by(ScoringJob.updated_at.desc())
        .all()
    )
    rows = [
        JobRow(
            job=JobOut(
                id=j.id,
                status=public_status(j),
                attempts=j.attempts,
                last_error=j.last_error,
                needs_person_reason=j.needs_person_reason,
                updated_at=j.updated_at,
            ),
            answer_id=j.answer_id,
            question_id=j.answer.question_id,
            candidate_id=j.answer.candidate_id,
            candidate_name=j.answer.candidate.name,
            role_name=j.answer.candidate.role.name,
            is_current=j.answer.is_current,
            kind=j.answer.kind,
        )
        for j in jobs
    ]
    counts = Counter(r.job.status for r in rows)
    return JobBoard(counts={k: counts.get(k, 0) for k in ("queued", "scored", "failed", "needs_person")}, jobs=rows)


@router.get("/needs-person", response_model=list[NeedsPersonRow])
def needs_person(_: HRUser = Depends(require_hr), db: Session = Depends(get_db)):
    jobs = (
        db.query(ScoringJob)
        .options(joinedload(ScoringJob.answer).joinedload(Answer.candidate).joinedload(Candidate.role))
        .filter(ScoringJob.status == JobStatus.NEEDS_PERSON)
        .order_by(ScoringJob.updated_at.desc())
        .all()
    )
    return [
        NeedsPersonRow(
            answer_id=j.answer_id,
            candidate_id=j.answer.candidate_id,
            candidate_name=j.answer.candidate.name,
            role_name=j.answer.candidate.role.name,
            question_id=j.answer.question_id,
            kind=j.answer.kind,
            reason=j.needs_person_reason or "",
            provisional_score=j.answer.suggestion.score if j.answer.suggestion else None,
            is_current=j.answer.is_current,
        )
        for j in jobs
    ]


@router.get("/reports/agreement", response_model=AgreementReport)
def agreement(_: HRUser = Depends(require_hr), db: Session = Depends(get_db)):
    """How closely the counted suggestions agree with HR hand scores from the data pack."""
    rows: list[AgreementRow] = []
    diffs: list[int] = []
    for ref in db.query(ReferenceScore).order_by(ReferenceScore.answer_id):
        a = db.get(Answer, ref.answer_id)
        suggested = a.suggestion.score if a and a.suggestion and a.job and a.job.status == JobStatus.SCORED else None
        rows.append(
            AgreementRow(
                answer_id=ref.answer_id,
                question_id=ref.question_id,
                hr_score=ref.score,
                suggested_score=suggested,
                job_status=public_status(a.job) if a and a.job else None,
            )
        )
        if suggested is not None:
            diffs.append(abs(suggested - ref.score))
    n = len(diffs)
    return AgreementReport(
        compared=n,
        exact=sum(1 for d in diffs if d == 0),
        within_one=sum(1 for d in diffs if d <= 1),
        exact_rate=round(sum(1 for d in diffs if d == 0) / n, 2) if n else None,
        within_one_rate=round(sum(1 for d in diffs if d <= 1) / n, 2) if n else None,
        mean_abs_diff=round(sum(diffs) / n, 2) if n else None,
        rows=rows,
    )
