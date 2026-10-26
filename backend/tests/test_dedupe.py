from app.models import Answer, ScoringJob
from tests.conftest import GOOD_ANSWER, submit_text


def test_double_click_same_submission_id_creates_one_answer_and_one_job(api, db):
    r1 = submit_text(api, "tok-alex", "Q1", GOOD_ANSWER, "sub-aaaaaaaa")
    r2 = submit_text(api, "tok-alex", "Q1", GOOD_ANSWER, "sub-aaaaaaaa")
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["answer_id"] == r2.json()["answer_id"]
    assert r1.json()["duplicate"] is False and r2.json()["duplicate"] is True
    assert db.query(Answer).count() == 1
    assert db.query(ScoringJob).count() == 1


def test_same_text_resent_with_new_submission_id_is_still_one_answer(api, db):
    r1 = submit_text(api, "tok-alex", "Q1", GOOD_ANSWER, "sub-aaaaaaaa")
    r2 = submit_text(api, "tok-alex", "Q1", "  " + GOOD_ANSWER + "\n", "sub-bbbbbbbb")  # whitespace differs only
    assert r1.json()["answer_id"] == r2.json()["answer_id"]
    assert db.query(ScoringJob).count() == 1


def test_changed_answer_supersedes_previous_and_hr_sees_which_counts(api, db, hr):
    first = submit_text(api, "tok-alex", "Q1", GOOD_ANSWER, "sub-aaaaaaaa").json()["answer_id"]
    second = submit_text(api, "tok-alex", "Q1", GOOD_ANSWER + " Also, I led the rollout.", "sub-bbbbbbbb").json()["answer_id"]
    assert first != second
    assert db.query(ScoringJob).count() == 2

    detail = api.get("/api/hr/candidates/C1", headers=hr).json()
    by_id = {a["id"]: a for a in detail["answers"]}
    assert by_id[first]["is_current"] is False
    assert by_id[first]["superseded_by_id"] == second
    assert by_id[second]["is_current"] is True

    # Candidate state points at the current answer only.
    state = api.get("/api/candidate/tok-alex").json()
    assert state["answers"]["Q1"]["text"].endswith("I led the rollout.")


def test_same_text_from_two_candidates_is_two_answers(api, db):
    submit_text(api, "tok-alex", "Q1", GOOD_ANSWER, "sub-aaaaaaaa")
    submit_text(api, "tok-bo", "Q1", GOOD_ANSWER, "sub-bbbbbbbb")
    assert db.query(Answer).count() == 2


def test_audio_upload_is_stored_and_deduped(api, db, hr):
    files = {"audio": ("answer.m4a", b"\x00\x00\x00\x1cftypM4A fake-bytes", "audio/mp4")}
    r1 = api.post("/api/candidate/tok-alex/answers", data={"question_id": "Q2", "submission_id": "sub-audio001"}, files=files)
    r2 = api.post("/api/candidate/tok-alex/answers", data={"question_id": "Q2", "submission_id": "sub-audio002"}, files=files)
    assert r1.status_code == 200, r1.text
    assert r1.json()["answer_id"] == r2.json()["answer_id"]
    a = db.query(Answer).one()
    assert a.kind == "audio" and a.audio_bytes == len(files["audio"][1])

    detail = api.get("/api/hr/candidates/C1", headers=hr).json()
    ans = detail["answers"][0]
    assert ans["kind"] == "audio" and ans["audio_original_name"] == "answer.m4a"
    audio = api.get(ans["audio_url"], headers=hr)
    assert audio.status_code == 200 and audio.content == files["audio"][1]


def test_rejects_non_audio_upload_and_empty_submission(api):
    r = api.post(
        "/api/candidate/tok-alex/answers",
        data={"question_id": "Q1", "submission_id": "sub-00000001"},
        files={"audio": ("notes.txt", b"hello", "text/plain")},
    )
    assert r.status_code == 415
    r = submit_text(api, "tok-alex", "Q1", "   ")
    assert r.status_code == 400
