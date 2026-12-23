from copy import deepcopy
from datetime import date, datetime
import json

import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.collaboration_models import WorkspaceMember
from backend.mistake_models import MistakeAdvice, MistakeArchive
from backend.mistakes import archive_due_reports, mistake_items
from backend.school_models import HomeworkFeedback, HomeworkSubmission
from backend.tests.test_school import (
    API, ASSIGNMENT, CONTENT, TEXT, assignment, publish, school_server, submit,
)


def _path(ids):
    return f"{API}/classes/{ids['cl']}/mistakes"


def _prediction():
    return {
        "summary": "全部答错，另有两道题。",
        "topics": [{
            "knowledgePointId": "k1", "possibleCause": "可能混淆空气的位置与运动。",
            "action": "对照杯子直立和倾斜时的两幅图。", "check": "指出图中哪一部分由空气占据。",
        }],
    }


def test_collects_only_current_evidence_and_never_counts_multi_point_twice(school_server):
    client, headers, ids, engine, _ = school_server
    url = _path(ids)
    data = deepcopy(ASSIGNMENT)
    data["knowledgePoints"].append({"id": "space", "label": "空间与水位"})
    data["questions"][0]["knowledgePointIds"].append("space")
    task = client.post(f"{API}/classes/{ids['cl']}/assignments", headers=headers["owner"], json=data).json()
    client.post(f"{API}/assignments/{task['id']}/publish", headers=headers["owner"], json={"revision": 1})
    first = submit(client, headers, ids, task)
    assert client.get(url, headers=headers["viewer"]).json()["totals"]["count"] == 0
    results = deepcopy(CONTENT)
    results["results"][1].update(status="insufficient", evidenceQuote="", source="none")
    assert publish(client, headers, first, results).status_code == 200
    report = client.get(url, headers=headers["viewer"]).json()
    assert report["totals"] == dict(count=1, incorrect=1, partial=0, reviewed=1, students=1, assignments=1)
    assert [p["id"] for p in report["knowledgePoints"]] == ["air", "space"]
    assert report["items"][0]["questionType"] == "解释现象"
    assert report["items"][0]["evidenceQuote"] == CONTENT["results"][0]["evidenceQuote"]
    assert "referenceAnswer" not in str(report)
    assert len(report["advice"]) == 2
    with Session(engine) as db:
        assert mistake_items(db, ids["cl"]) == report["items"]
        assert not mistake_items(db, ids["cl"], ids["other_child"])
    results["results"][0]["status"] = "partial"
    assert publish(client, headers, first, results, revision=1).status_code == 200
    report = client.get(url, headers=headers["owner"], params={"knowledgePointId": "space"}).json()
    assert report["totals"]["partial"] == 1 and not report["totals"]["incorrect"]
    assert len(report["knowledgePoints"]) == 1
    pending = submit(client, headers, ids, task)
    assert not client.get(url, headers=headers["owner"]).json()["items"]
    results["results"][0]["status"] = "correct"
    assert publish(client, headers, pending, results).status_code == 200
    updated = client.get(url, headers=headers["owner"]).json()
    assert updated["totals"]["reviewed"] == 1 and not updated["items"]
    assert updated["basis"] != report["basis"]


def test_history_uses_beijing_midnight_period_end_and_catches_up_once(school_server, monkeypatch):
    client, headers, ids, engine, _ = school_server
    url = _path(ids)
    monkeypatch.setattr("backend.mistakes._today", lambda: date(2026, 12, 8))
    first = assignment(client, headers, ids)
    second = assignment(client, headers, ids)
    rows = []
    for task in (first, second, first):
        sub = submit(client, headers, ids, task)
        assert publish(client, headers, sub).status_code == 200
        rows.append(sub["id"])
    instants = [datetime(2026, 11, 29, 15, 59, 59), datetime(2026, 11, 29, 16), datetime(2026, 11, 30, 16)]
    with Session(engine) as db:
        for sub_id, instant in zip(rows, instants):
            db.get(HomeworkSubmission, sub_id).created_at = instant
            db.scalar(select(HomeworkFeedback).where(HomeworkFeedback.submission_id == sub_id)).created_at = instant
        db.commit()
        assert archive_due_reports(db) == 3  # two weeks and the completed month
        assert archive_due_reports(db) == 0
        assert len(db.scalars(select(MistakeArchive)).all()) == 3
    def get(**params):
        response = client.get(url, headers=headers["owner"], params=params)
        assert response.status_code == 200, response.text
        return response.json()
    assert not get()["items"]
    previous_week = get(period="week", offset=-1)
    assert (previous_week["start"], previous_week["end"]) == ("2026-11-30", "2026-12-06")
    assert previous_week["totals"]["count"] == 2
    assert previous_week["knowledgePoints"][0]["students"] == 1
    assert get(period="week", offset=-2)["items"][0]["submissionId"] == rows[0]
    assert get(period="month", offset=-1)["totals"]["count"] == 2
    assert get(period="month")["items"][0]["submissionId"] == rows[2]
    assert get(period="custom", start="2026-11-30", end="2026-11-30")["items"][0]["submissionId"] == rows[1]
    assert get(period="all", assignmentId=first["id"])["items"][0]["submissionId"] == rows[2]
    assert get(period="all", studentId=ids["other_child"])["items"] == []
    assert get(period="all", knowledgePointId="none")["items"] == []
    archives = client.get(url + "/archives", headers=headers["viewer"]).json()
    assert len(archives) == 2 and archives[0]["totals"] == previous_week["totals"]
    assert not any(k in str(archives) for k in ["studentName", "evidenceQuote", "prompt", "items"])
    for params in [{"period": "custom"}, {"period": "week", "offset": 1},
                   {"period": "custom", "start": "2026-12-31", "end": "2026-12-01"},
                   {"period": "all", "offset": -1}]:
        assert client.get(url, headers=headers["owner"], params=params).status_code == 422


def test_family_isolation_and_no_teacher_advice_draft_or_original_answers(school_server, monkeypatch):
    client, headers, ids, _, _ = school_server
    url = _path(ids)
    individual = f"{API}/students/{ids['child']}/mistakes"
    task = assignment(client, headers, ids)
    first = submit(client, headers, ids, task, aiConsent=False)
    assert publish(client, headers, first).status_code == 200
    for role in ["outsider", "other_parent", "parent", "student"]:
        assert client.get(url, headers=headers[role]).status_code == 404
        assert client.get(url + "/archives", headers=headers[role]).status_code == 404
    assert client.get(individual, headers=headers["other_parent"]).status_code == 404
    assert client.get(individual).status_code == 401
    params = {"studentId": ids["child"]}
    report = client.get(url, params=params, headers=headers["owner"]).json()
    calls = []

    async def predict(key, model, messages, **kwargs):
        calls.append(json.loads(messages[-1]["content"]))
        return _prediction()

    monkeypatch.setattr("backend.mistakes.request_deepseek_json", predict)
    for role in ("parent", "viewer", "outsider"):
        denied = client.post(url + "/ai", params=params, headers=headers[role], json={"basis": report["basis"]})
        assert denied.status_code == 404
    response = client.post(url + "/ai", params=params, headers=headers["editor"], json={"basis": report["basis"]})
    assert response.status_code == 200, response.text
    assert response.json()["topics"][0]["knowledgePointId"] == "air"
    assert "已核对 2 个题次，其中 1 个需巩固" in response.json()["summary"]
    assert "全部答错" not in response.json()["summary"]
    assert len(calls) == 1
    assert calls[0]["knowledgePoints"][0]["label"] == "空气占据空间"
    for private in ("样例甲", TEXT, "空气全部跑掉了", "studentId", "referenceAnswer", "纸巾为什么没有湿？"):
        assert private not in str(calls[0])
    assert client.get(url, params=params, headers=headers["owner"]).json()["ai"] == response.json()
    assert client.get(url, headers=headers["owner"]).json()["ai"] is None
    for role in ("parent", "student"):
        child = client.get(individual, headers=headers[role])
        assert child.json()["ai"] is None and child.json()["totals"]["count"] == 1
        assert "private, no-store" in child.headers["cache-control"]
        assert "referenceAnswer" not in child.text
    submit(client, headers, ids, task)
    assert client.get(url, params=params, headers=headers["owner"]).json()["ai"] is None
    stale = client.post(url + "/ai", params=params, headers=headers["owner"], json={"basis": report["basis"]})
    assert stale.status_code == 409 and len(calls) == 1


@pytest.mark.parametrize("change,expected", [("revoke", 404), ("resubmit", 409), ("bad_point", 502)])
def test_discards_untrustworthy_or_superseded_provider_results(school_server, monkeypatch, change, expected):
    client, headers, ids, engine, _ = school_server
    url = _path(ids)
    task = assignment(client, headers, ids)
    first = submit(client, headers, ids, task)
    assert publish(client, headers, first).status_code == 200
    basis = client.get(url, headers=headers["editor"]).json()["basis"]

    async def predict(*args, **kwargs):
        value = _prediction()
        with Session(engine) as db:
            if change == "revoke":
                db.execute(delete(WorkspaceMember).where(WorkspaceMember.user_id == ids["editor"]))
            elif change == "resubmit":
                db.add(HomeworkSubmission(assignment_id=task["id"], student_id=ids["child"], author_id=ids["parent"],
                                          attempt=2, text=TEXT, images=[], storage_id="b" * 32))
            else:
                value["topics"][0]["knowledgePointId"] = "unknown"
            db.commit()
        return value

    monkeypatch.setattr("backend.mistakes.request_deepseek_json", predict)
    response = client.post(url + "/ai", headers=headers["editor"], json={"basis": basis})
    assert response.status_code == expected, response.text
    with Session(engine) as db:
        assert db.scalar(select(MistakeAdvice)) is None
