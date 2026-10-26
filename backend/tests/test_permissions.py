import pytest

from app.db import SessionLocal
from app.models import ScoringJob
from app.worker import process_job
from tests.conftest import GOOD_ANSWER, good_verdict, submit_text

FORBIDDEN_KEYS = {"guide", "score", "suggestion", "suggested_score", "job", "status", "reason", "overrides", "effective_score"}


def _keys(obj, acc=None):
    acc = set() if acc is None else acc
    if isinstance(obj, dict):
        for k, v in obj.items():
            acc.add(k)
            _keys(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            _keys(v, acc)
    return acc


def test_candidate_view_never_contains_grades_or_guides(api, fake):
    submit_text(api, "tok-alex", "Q1", GOOD_ANSWER)
    fake.queue(good_verdict(4))
    with SessionLocal() as db:
        process_job(db, db.query(ScoringJob).one(), fake)

    body = api.get("/api/candidate/tok-alex").json()
    assert body["answers"]["Q1"]["text"] == GOOD_ANSWER
    leaked = _keys(body) & FORBIDDEN_KEYS
    assert not leaked, f"candidate payload leaked: {leaked}"
    # and nothing about anyone else
    assert "Bo" not in api.get("/api/candidate/tok-alex").text


def test_submit_response_has_no_score_fields(api):
    body = submit_text(api, "tok-alex", "Q1", GOOD_ANSWER).json()
    assert body["status"] == "received"
    assert not (_keys(body) & FORBIDDEN_KEYS - {"status"})


def test_unknown_invite_token_is_404(api):
    assert api.get("/api/candidate/not-a-token").status_code == 404
    assert submit_text(api, "not-a-token", "Q1", GOOD_ANSWER).status_code == 404


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/hr/roles"),
        ("get", "/api/hr/roles/backend-engineer/candidates"),
        ("get", "/api/hr/candidates/C1"),
        ("get", "/api/hr/jobs"),
        ("get", "/api/hr/needs-person"),
        ("get", "/api/hr/reports/agreement"),
        ("post", "/api/hr/answers/x/override"),
        ("post", "/api/hr/answers/x/retry"),
        ("get", "/api/hr/answers/x/audio"),
    ],
)
def test_hr_endpoints_reject_missing_or_candidate_credentials(api, method, path):
    assert getattr(api, method)(path).status_code == 401
    # An invite token is not an HR credential.
    assert getattr(api, method)(path, headers={"Authorization": "Bearer tok-alex"}).status_code == 401


def test_hr_login_rejects_unknown_email(api):
    assert api.post("/api/hr/login", json={"email": "nobody@example.com"}).status_code == 401


def test_override_requires_a_reason(api, hr):
    answer_id = submit_text(api, "tok-alex", "Q1", GOOD_ANSWER).json()["answer_id"]
    r = api.post(f"/api/hr/answers/{answer_id}/override", json={"score": 2, "reason": ""}, headers=hr)
    assert r.status_code == 422
    r = api.post(f"/api/hr/answers/{answer_id}/override", json={"score": 2, "reason": "Result is not checkable."}, headers=hr)
    assert r.status_code == 200
    assert r.json()["effective_score"] == 2 and r.json()["effective_source"] == "override"
    assert r.json()["overrides"][0]["hr_user"]["email"] == "hr.manager@example.com"
