from copy import deepcopy
from datetime import timedelta
import json

import pytest
from fastapi import HTTPException
from sqlalchemy import delete
from sqlalchemy.orm import Session

from backend.collaboration_models import WorkspaceMember
from backend.mistakes import question_type
from backend.practice import screen_variants, utcnow
from backend.practice_models import PracticeSession
from backend.school_models import FamilyStudentLink
from backend.tests.test_school import ASSIGNMENT, TEXT, assignment, publish, school_server, submit


API = "/api/v1/practice"
QUESTION = {
    "prompt": "为什么用手指堵住注射器出口后，活塞很难一直推到底？",
    "options": ["空气可以被压缩，但仍占据空间", "空气完全消失", "空气变成了液体", "活塞变长了"],
    "answerIndex": 0,
    "explanation": "空气能被压缩，仍然占据一定的空间。堵住出口后，里面的空气无法排出。",
    "questionType": "解释现象",
}
OTHER = {
    "prompt": "倒扣空杯进入水中，倾斜后可以观察到什么？",
    "options": ["杯子变大", "水全部消失", "气泡从杯口冒出", "杯口缩小"],
    "answerIndex": 2,
    "explanation": "杯中的空气可以从侧面的杯口逸出，形成气泡。",
    "questionType": "观察记录",
}
PACKAGE = {"knowledgePointId": "air", "questions": [QUESTION, OTHER], "confirmed": True}
DRAW = {"knowledgePointId": "air", "count": 5}


def paths(ids):
    return f"{API}/classes/{ids['cl']}", f"{API}/students/{ids['child']}"


@pytest.mark.parametrize("target,prompt", [
    ("解释现象", "比较两组实验数据时，纸团始终干燥。下面哪种解释最合理？"),
    ("实验设计", "哪种实验设计能比较保温效果？"),
    ("概念辨析", "哪一项属于液体？"),
    ("观察记录", "哪一条是直接观察到的记录？"),
    ("数据分析", "两束光照下的示例读数分别为 5 和 8 勒克斯。这些数据支持哪项结论？"),
    ("科学应用", "冬天要减少杯中热量流失。哪种做法能解决这个问题？"),
])
def test_generated_type_is_checked_against_the_final_task(target, prompt):
    assert question_type(prompt) == target
    raw = {"questions": [{**QUESTION, "questionType": None, "prompt": prompt}]}
    result = screen_variants(raw, {"题数": 1, "题型": target, "原题": "原题"})
    assert result.questions[0].questionType == target


@pytest.mark.parametrize("changes,reason", [
    ({"prompt": "倒扣杯中棉花仍是干的。哪种解释最合理？", "explanation": "棉花变干说明水没有到达杯底。"}, "状态变化"),
    ({"prompt": "要公平地研究杯内水面的变化，应该怎样做比较最合理？"}, "题型"),
    ({"prompt": "用针在塑料袋上扎一个孔。为什么空气跑出来了？"}, "器材"),
    ({"options": ["用针扎孔", "多喝水", "把纸团弄湿", "空气占据空间"]}, "器材"),
    ({"explanation": "可以点燃酒精灯来检查。"}, "器材"),
    ({"questionType": "观察记录"}, "题型"),
])
def test_generation_rejects_inconsistent_or_unsafe_drafts(changes, reason):
    raw = {"questions": [{**QUESTION, **changes}]}
    with pytest.raises(HTTPException) as caught:
        screen_variants(raw, {"题数": 1, "题型": "解释现象", "原题": "原题"})
    assert caught.value.status_code == 502 and reason in caught.value.detail


def test_spare_candidate_replaces_a_near_copy_of_the_source():
    source = "把干纸巾固定在杯底，将杯口朝下，竖直缓慢压入浅水中。取出后纸巾没有湿，为什么？"
    repeat = "把一团干纸巾固定在透明塑料杯底部的内侧，杯口朝下，竖直缓慢压入浅水中，杯口没有倾斜。取出后，纸巾没有湿。为什么会这样？"
    draft = screen_variants({"questions": [{**QUESTION, "prompt": repeat}, QUESTION]},
                            {"题数": 1, "题型": "解释现象", "原题": source})
    assert [q.prompt for q in draft.questions] == [QUESTION["prompt"]]


def test_valid_drafts_survive_an_invalid_sibling():
    draft = screen_variants({"questions": [QUESTION, OTHER]}, {"题数": 2, "题型": "解释现象", "原题": "原题"})
    assert [q.prompt for q in draft.questions] == [QUESTION["prompt"]]


def test_spare_candidate_replaces_a_different_question_type():
    prompts = ["为什么纸团没有变湿？", "哪项做法能验证空气占空间？", "为什么会有气泡？", "为什么水没能充满倒扣杯？"]
    draft = screen_variants({"questions": [{**QUESTION, "prompt": p} for p in prompts]},
                            {"题数": 3, "题型": "解释现象", "原题": "原题"})
    assert [q.prompt for q in draft.questions] == [prompts[0], prompts[2], prompts[3]]


def test_variant_source_uses_only_teacher_material_and_drafts_remain_private(school_server, monkeypatch):
    c, h, ids, _, _ = school_server
    a = assignment(c, h, ids)
    sub = submit(c, h, ids, a, aiConsent=False)
    teacher, family = paths(ids)
    generate = teacher + "/generate"
    request = {"knowledgePointId": "air", "count": 1, "assignmentId": a["id"], "questionId": "q1"}
    prompts = []

    async def provider(key, model, messages, **kwargs):
        prompts.append(messages)
        return {"questions": [{k: v for k, v in QUESTION.items() if k != "questionType"}]}

    monkeypatch.setattr("backend.practice.request_deepseek_json", provider)
    assert c.post(generate, headers=h["owner"], json=request).status_code == 409
    assert publish(c, h, sub).status_code == 200
    assert c.post(generate, headers=h["viewer"], json=request).status_code == 404
    assert c.post(generate, headers=h["owner"], json={**request, "questionId": "q2"}).status_code == 409
    assert c.post(generate, headers=h["owner"], json={**request, "questionType": "数据分析"}).status_code == 409
    assert not prompts
    preview = c.post(generate, headers=h["editor"], json=request)
    assert preview.status_code == 200, preview.text
    assert preview.json() == {"questions": [QUESTION]}
    assert len(prompts) == 1
    material = json.loads(prompts[0][1]["content"])
    assert material == {"年级": "三年级", "知识点": "空气占据空间", "题数": 1,
                        "原题": ASSIGNMENT["questions"][0]["prompt"], "题型": "解释现象"}
    assert TEXT not in str(prompts) and "样例甲" not in str(prompts)
    assert c.get(teacher + "/bank", headers=h["owner"]).json()["questions"] == []
    assert c.post(family + "/sessions", headers=h["student"], json=DRAW).status_code == 409
    assert c.post(generate, headers=h["owner"], json={**request, "count": 2}).status_code == 502
    submit(c, h, ids, a)
    # A resubmission changes the live book. Older reports retain a valid teacher-written source.
    assert c.post(generate, headers=h["owner"], json=request).status_code == 200


def test_generated_draft_rechecks_team_access_and_provider_output(school_server, monkeypatch):
    c, h, ids, engine, _ = school_server
    assignment(c, h, ids)
    url = paths(ids)[0] + "/generate"
    request = {"knowledgePointId": "air", "count": 1}

    async def malformed(*args, **kwargs):
        return {"questions": [{**QUESTION, "answerIndex": 4}]}

    async def revoked(*args, **kwargs):
        with Session(engine) as db:
            db.execute(delete(WorkspaceMember).where(WorkspaceMember.user_id == ids["editor"]))
            db.commit()
        return {"questions": [QUESTION]}

    monkeypatch.setattr("backend.practice.request_deepseek_json", malformed)
    assert c.post(url, headers=h["owner"], json=request).status_code == 502
    monkeypatch.setattr("backend.practice.request_deepseek_json", revoked)
    assert c.post(url, headers=h["editor"], json=request).status_code == 404


def test_bank_permissions_set_validation_and_batch_atomicity(school_server):
    c, h, ids, _, _ = school_server
    teacher, family = paths(ids)
    bank = teacher + "/bank"
    assert c.get(bank).status_code == 401
    assert c.post(bank, headers=h["owner"], json=PACKAGE).status_code == 422
    assignment(c, h, ids)
    for role in ("parent", "student", "outsider"):
        assert c.get(bank, headers=h[role]).status_code == 404
    assert c.get(bank, headers=h["viewer"]).status_code == 200
    assert c.post(bank, headers=h["viewer"], json=PACKAGE).status_code == 404
    assert c.get(family, headers=h["other_parent"]).status_code == 404
    assert c.post(family + "/sessions", headers=h["owner"], json=DRAW).status_code == 404
    for invalid in [{"confirmed": False}, {"confirmed": 1}, {"knowledgePointId": "unknown"},
                    {"questions": [QUESTION, QUESTION]}, {"questions": [{**QUESTION, "answerIndex": True}]},
                    {"questions": [{**QUESTION, "options": ["A", "B", " B ", "D"]}]}]:
        assert c.post(bank, headers=h["editor"], json={**PACKAGE, **invalid}).status_code == 422
    made = c.post(bank, headers=h["editor"], json={**PACKAGE, "questions": [QUESTION]})
    assert made.status_code == 201, made.text
    assert made.json()["knowledgePoints"][0]["available"] == 1
    duplicate = deepcopy(QUESTION)
    duplicate["prompt"] = "   " + duplicate["prompt"].replace("，", "， ")
    assert c.post(bank, headers=h["owner"], json={**PACKAGE, "questions": [OTHER, duplicate]}).status_code == 409
    assert len(c.get(bank, headers=h["owner"]).json()["questions"]) == 1


def test_draw_resume_mark_history_and_statistics(school_server):
    c, h, ids, _, _ = school_server
    assignment(c, h, ids)
    teacher, family = paths(ids)
    bank = teacher + "/bank"
    published = c.post(bank, headers=h["owner"], json=PACKAGE).json()
    assert published["knowledgePoints"][0]["available"] == 2
    draw = c.post(family + "/sessions", headers=h["student"], json=DRAW)
    assert draw.status_code == 201, draw.text
    path = family + f"/sessions/{draw.json()['id']}/submit"
    questions = draw.json()["questions"]
    assert draw.json()["total"] == 2 and len({q["id"] for q in questions}) == 2
    assert "answerIndex" not in draw.text and "explanation" not in draw.text
    overview = c.get(family, headers=h["student"])
    assert "answerIndex" not in overview.text and "explanation" not in overview.text
    assert overview.json()["pending"] == draw.json()
    assert c.get(family, headers=h["parent"]).json()["pending"] is None
    answers = [{"id": q["id"], "selectedIndex": 0} for q in reversed(questions)]
    assert c.post(path, headers=h["other_parent"], json={"answers": answers}).status_code == 404
    assert c.post(path, headers=h["parent"], json={"answers": answers}).status_code == 409
    for invalid in [answers[:1], [answers[0]] * 2, [{**answers[0], "id": 999}, answers[1]]]:
        assert c.post(path, headers=h["student"], json={"answers": invalid}).status_code == 422
    result = c.post(path, headers=h["student"], json={"answers": answers})
    assert result.status_code == 200, result.text
    assert result.json()["correct"] == 1
    for q in result.json()["questions"]:
        expected = QUESTION if q["prompt"] == QUESTION["prompt"] else OTHER
        assert q["selectedIndex"] == 0 and q["answerIndex"] == expected["answerIndex"]
        assert q["explanation"] == expected["explanation"]
    assert c.post(path, headers=h["student"], json={"answers": answers}).status_code == 409
    assert c.get(family, headers=h["parent"]).json()["history"] == [result.json()]
    summary = c.get(family, headers=h["student"]).json()
    assert summary["pending"] is None
    point = summary["knowledgePoints"][0]
    assert (point["attempts"], point["correct"]) == (2, 1)
    retry = c.post(family + "/sessions", headers=h["student"], json={**DRAW, "count": 1}).json()
    assert retry["questions"][0]["prompt"] == OTHER["prompt"]
    extra = {**QUESTION, "prompt": "请解释密封空瓶在水中为什么会受到向上的浮力。"}
    assert c.post(bank, headers=h["owner"], json={**PACKAGE, "questions": [extra]}).status_code == 201
    unseen = c.post(family + "/sessions", headers=h["student"], json={**DRAW, "count": 1}).json()
    assert unseen["questions"][0]["prompt"] == extra["prompt"]
    assert c.delete(bank + f"/{unseen['questions'][0]['id']}", headers=h["owner"]).status_code == 200
    filtered = c.post(family + "/sessions", headers=h["student"], json={**DRAW, "questionType": "解释现象"}).json()
    assert filtered["total"] == 1 and filtered["questions"][0]["prompt"] == QUESTION["prompt"]
    selected = {"id": filtered["questions"][0]["id"], "selectedIndex": 0}
    assert c.post(family + f"/sessions/{filtered['id']}/submit", headers=h["student"], json={"answers": [selected]}).status_code == 200
    stats = c.get(bank, headers=h["viewer"]).json()["stats"]
    assert stats == [{"knowledgePointId": "air", "attempts": 3, "correct": 2, "students": 1}]
    other = c.get(f"{API}/students/{ids['other_child']}", headers=h["other_parent"]).json()
    assert other["history"] == [] and other["knowledgePoints"][0]["attempts"] == 0
    assert c.delete(bank + f"/{selected['id']}", headers=h["owner"]).status_code == 200
    old = c.get(family, headers=h["parent"]).json()
    assert len(old["history"]) == 2 and old["history"][0]["correct"] == 1
    assert old["knowledgePoints"][0]["available"] == 1


def test_redraw_expiry_retirement_and_revoked_family(school_server):
    c, h, ids, engine, _ = school_server
    assignment(c, h, ids)
    teacher, family = paths(ids)
    bank = teacher + "/bank"
    saved = c.post(bank, headers=h["owner"], json={**PACKAGE, "questions": [QUESTION]}).json()
    qid = saved["questions"][0]["id"]
    body = {"answers": [{"id": qid, "selectedIndex": 0}]}

    def draw():
        return c.post(family + "/sessions", headers=h["student"], json=DRAW).json()["id"]

    def finish(round_id):
        return c.post(family + f"/sessions/{round_id}/submit", headers=h["student"], json=body)

    first, second = draw(), draw()
    assert second != first and finish(first).status_code == 409
    with Session(engine) as db:
        db.get(PracticeSession, second).expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert finish(second).status_code == 409
    assert c.get(family, headers=h["student"]).json()["pending"] is None
    third = draw()
    assert c.delete(bank + f"/{qid}", headers=h["viewer"]).status_code == 404
    assert c.delete(bank + f"/{qid}", headers=h["editor"]).status_code == 200
    assert finish(third).status_code == 409
    assert c.get(family, headers=h["student"]).json()["pending"] is None
    assert c.post(bank, headers=h["owner"], json=PACKAGE).status_code == 201
    fourth = draw()
    with Session(engine) as db:
        db.execute(delete(FamilyStudentLink).where(FamilyStudentLink.user_id == ids["student"]))
        db.commit()
    assert finish(fourth).status_code == 404
    assert c.get(family, headers=h["student"]).status_code == 404
