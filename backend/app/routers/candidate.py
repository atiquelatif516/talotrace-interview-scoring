"""Candidate API. Identified only by the invite token in the URL.

Never returns: grading guides, scores, job state, or anything about other
candidates. The response models in schemas.py have no such fields.
"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Answer, Candidate, Question
from ..schemas import CandidateAnswerState, CandidateInterview, CandidateQuestion, CandidateSubmitResponse
from ..services import answers as answer_service

router = APIRouter(prefix="/api/candidate", tags=["candidate"])


def _candidate(token: str, db: Session) -> Candidate:
    c = db.query(Candidate).filter(Candidate.invite_token == token).first()
    if not c:
        raise HTTPException(status_code=404, detail="This interview link is not valid")
    return c


def _state(db: Session, c: Candidate) -> CandidateInterview:
    questions = db.query(Question).order_by(Question.ordinal).all()
    current = (
        db.query(Answer)
        .filter(Answer.candidate_id == c.id, Answer.is_current.is_(True))
        .all()
    )
    answered = {
        a.question_id: CandidateAnswerState(
            question_id=a.question_id,
            kind=a.kind,
            submitted_at=a.submitted_at,
            text=a.text,
            audio_original_name=a.audio_original_name,
        )
        for a in current
    }
    next_q = next((q.id for q in questions if q.id not in answered), None)
    return CandidateInterview(
        first_name=c.name.split(" ")[0],
        role=c.role.name,
        questions=[CandidateQuestion(id=q.id, ordinal=q.ordinal, text=q.text) for q in questions],
        answers=answered,
        next_question_id=next_q,
        completed=next_q is None,
    )


@router.get("/{token}", response_model=CandidateInterview)
def get_interview(token: str, db: Session = Depends(get_db)):
    return _state(db, _candidate(token, db))


@router.post("/{token}/answers", response_model=CandidateSubmitResponse)
async def submit_answer(
    token: str,
    question_id: str = Form(...),
    submission_id: str = Form(..., min_length=8, max_length=64),
    text: str | None = Form(default=None),
    audio: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
):
    c = _candidate(token, db)
    q = db.get(Question, question_id)
    if not q:
        raise HTTPException(status_code=400, detail="Unknown question")

    if audio is not None and audio.filename:
        data = await audio.read()
        result = answer_service.submit_audio(
            db, c, q, data, audio.filename, audio.content_type, submission_id
        )
    elif text is not None and text.strip():
        if len(text) > 20000:
            raise HTTPException(status_code=413, detail="Answer is too long (max 20,000 characters)")
        result = answer_service.submit_text(db, c, q, text, submission_id)
    else:
        raise HTTPException(status_code=400, detail="Type an answer or attach an audio file")

    state = _state(db, c)
    return CandidateSubmitResponse(
        question_id=q.id,
        answer_id=result.answer.id,
        submitted_at=result.answer.submitted_at,
        duplicate=result.duplicate,
        next_question_id=state.next_question_id,
        completed=state.completed,
    )
