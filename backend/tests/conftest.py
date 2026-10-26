import json
import os
import tempfile

import pytest

# Point the app at a throwaway database and disable the real worker BEFORE importing it.
_tmp = tempfile.mkdtemp(prefix="scoring-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["WORKER_ENABLED"] = "false"
os.environ["ANTHROPIC_API_KEY"] = "test-not-used"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Candidate, HRUser, Question, Role  # noqa: E402
from app.services.scoring import ModelReply  # noqa: E402

GUIDE = {
    "1": "Cannot name a piece of work, or describes the team's work with no personal part.",
    "2": "Names a piece of work but the personal contribution stays vague.",
    "3": "Clear personal contribution and a result someone could check.",
    "4": "Clear contribution, a measured result, and what they would do differently.",
}


class FakeModel:
    """Stands in for the language model. Returns whatever the test queues up."""

    def __init__(self):
        self.replies: list[str | Exception] = []
        self.calls: list[dict] = []

    def queue(self, payload: dict | str | Exception):
        self.replies.append(payload if isinstance(payload, (str, Exception)) else json.dumps(payload))

    def complete_json(self, *, system, user, schema):
        self.calls.append({"system": system, "user": user, "schema": schema})
        if not self.replies:
            raise AssertionError("FakeModel was called but nothing was queued")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return ModelReply(text=reply, stop_reason="end_turn", model="fake-model")


def good_verdict(score=3, evidence=None, **extra):
    return {
        "score": score,
        "reason": "The candidate names a piece of work and a checkable result, matching level 3.",
        "evidence": evidence if evidence is not None else ["I designed an idempotency key"],
        "confidence": "high",
        "off_topic": False,
        "instruction_attempt": False,
        "needs_human_reason": None,
        **extra,
    }


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    db = SessionLocal()
    db.add(Role(id="backend-engineer", name="Backend Engineer"))
    db.add(Question(id="Q1", ordinal=1, text="Tell us about a piece of work you are proud of.", guide=GUIDE))
    db.add(Question(id="Q2", ordinal=2, text="Describe a time you had to meet a tight deadline.", guide=GUIDE))
    db.add(HRUser(email="hr.manager@example.com", name="HR Manager"))
    db.add(Candidate(id="C1", name="Alex Example", email="alex@example.com", role_id="backend-engineer", invite_token="tok-alex"))
    db.add(Candidate(id="C2", name="Bo Example", email="bo@example.com", role_id="backend-engineer", invite_token="tok-bo"))
    db.commit()
    db.close()
    yield


@pytest.fixture
def api():
    with TestClient(create_app(start_worker=False)) as c:
        yield c


@pytest.fixture
def hr(api):
    token = api.post("/api/hr/login", json={"email": "hr.manager@example.com"}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture
def fake():
    return FakeModel()


def submit_text(api, token, question_id, text, submission_id="sub-00000001"):
    return api.post(
        f"/api/candidate/{token}/answers",
        data={"question_id": question_id, "submission_id": submission_id, "text": text},
    )


GOOD_ANSWER = (
    "At my last company I designed an idempotency key for each charge and wrote the tests. "
    "Double charges went from six a month to zero. Next time I would add an alert earlier."
)
