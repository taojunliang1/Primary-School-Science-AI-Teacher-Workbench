import asyncio
import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from backend.chat import ChatRequest, chat_events
from backend.courseware import _draft_issues, courseware_events
from backend.prep import LessonFields, LessonUpdate
from backend.rubrics import basis, fingerprint
from backend.skill_runtime.media import MediaService
from backend.skill_runtime.ppt_master import PptMasterService
from backend.subjects import DEFAULT_SUBJECT, get_subject, subject_catalog, subject_prompt
from backend.tests.test_prep import LESSON, LESSONS, prep_server


def test_packages_are_real_validated_catalogs_not_mutable_shared_state():
    packages = subject_catalog()
    assert packages[0]["id"] == DEFAULT_SUBJECT
    physics = next(p for p in packages if p["id"] == "middle-physics")
    assert physics["example"]["grade"] in physics["grades"]
    assert "circuit-simple" in physics["diagramPresets"]
    circuit_presets = {"circuit-series-two-lamps", "circuit-parallel-two-lamps"}
    assert circuit_presets <= set(physics["diagramPresets"])
    assert circuit_presets <= set(get_subject(DEFAULT_SUBJECT)["diagramPresets"])
    for preset in circuit_presets:
        assert f"visualPreset={preset}" in subject_prompt("middle-physics")
    assert "预设开关均为断开" in subject_prompt("middle-physics")
    assert "silkworm-body" not in physics["diagramPresets"]
    assert "市电" in physics["example"]["materials"]
    changed = get_subject("middle-physics")
    changed["diagramPresets"].append("silkworm-body")
    assert "silkworm-body" not in get_subject("middle-physics")["diagramPresets"]
    assert "物理模型" in subject_prompt("middle-physics")
    assert "规范观察" in subject_prompt(DEFAULT_SUBJECT)


def test_subject_and_grade_validation_keeps_legacy_primary_labels():
    assert LessonFields(**LESSON).subject_id == DEFAULT_SUBJECT
    assert LessonFields(**{**LESSON,"grade":"三(1)班科学"}).grade == "三(1)班科学"
    with pytest.raises(ValidationError):
        LessonFields(**LESSON,subjectId="middle-physics")
    assert LessonFields(**{**LESSON,"grade":"初三"},subjectId="middle-physics").subject_id == "middle-physics"
    with pytest.raises(ValidationError):
        LessonUpdate(subjectId="../../private")
    with pytest.raises(ValidationError):
        ChatRequest(subject_id="unknown",messages=[{"role":"user","content":"你好"}])


def test_rubric_hash_preserves_old_primary_and_invalidates_subject_switch():
    legacy = dict(title="电路",grade="九年级",objectives="观察灯泡状态",materials="低压电池组")
    primary = basis(SimpleNamespace(**legacy,subject_id=DEFAULT_SUBJECT))
    physics = basis(SimpleNamespace(**legacy,subject_id="middle-physics"))
    assert primary == legacy
    assert fingerprint(primary) == fingerprint(legacy)
    assert physics["subject_id"] == "middle-physics"
    assert fingerprint(physics) != fingerprint(primary)


def test_chat_subject_changes_real_provider_context(monkeypatch):
    captured = []
    async def stream(client,key,model,messages,tools,**options):
        captured.append(messages[0]["content"])
        yield {"choices":[{"delta":{"content":"先断开开关，再检查接线。"},"finish_reason":"stop"}]}
    monkeypatch.setattr("backend.chat._stream_deepseek",stream)
    payload=ChatRequest(subject_id="middle-physics",enable_skills=False,thinking=False,
                        messages=[{"role":"user","content":"怎样安全连接电路？"}])
    async def run():
        return [e async for e in chat_events(payload,"test",SimpleNamespace(catalog_text=lambda:""),None,None,1)]
    assert asyncio.run(run())[-1]["type"]=="done"
    assert "初中物理" in captured[0] and "严禁连接市电" in captured[0]


def test_physics_courseware_stages_receive_package_and_reject_foreign_presets(tmp_path):
    seen=[]
    page={"layout":"content","title":"低压电路安全","bullets":["连接前断开开关，由教师确认电源与灯泡规格匹配。"],"note":"先确认低压电池组，再检查导线绝缘，闭合前由教师检查是否存在短路。"}
    async def complete(prompt,context,**options):
        seen.append(prompt)
        if "逐页蓝图" in prompt:return "第 1 页｜低压电路安全｜断开开关后接线"
        if "质量与版面终审" in prompt:return json.dumps({"checks":[{"page":1,"issue":"低压安全要求明确，证据与操作一致"}],"replacements":[]})
        return json.dumps({"title":"安全连接","slides":[page]})
    async def run():
        return [e async for e in courseware_events(complete,[{"role":"user","content":"制作1页低压电路课件"}],
            PptMasterService(tmp_path),MediaService(tmp_path/'media'),1,'test',1,None,False,subject_id="middle-physics")]
    assert asyncio.run(run())[-1]["reply"]["artifacts"][0]["slideCount"]==1
    assert len(seen)>=3 and all("当前学科配置：初中物理" in p for p in seen)
    wrong={"title":"电路","_subject_id":"middle-physics","slides":[{**page,"layout":"diagram","visualPreset":"silkworm-body"}]}
    assert "不属于当前学科包" in _draft_issues(wrong,False)[1]


def test_subject_persists_with_teacher_isolation_and_combined_patch_validation(prep_server):
    client,_,owner,other,*_=prep_server
    payload={**LESSON,"subjectId":"middle-physics","grade":"九年级","title":"串联与并联"}
    created=client.post(LESSONS,headers=owner,json=payload)
    assert created.status_code==201,created.text
    lesson=created.json();assert lesson["subjectId"]=="middle-physics"
    route=f"{LESSONS}/{lesson['id']}"
    assert client.patch(route,headers=owner,json={"grade":"三年级"}).status_code==422
    assert client.patch(route,headers=other,json={"subjectId":DEFAULT_SUBJECT}).status_code==404
    assert client.get(LESSONS,headers=owner).json()[0]["subjectId"]=="middle-physics"
    restored=client.patch(route,headers=owner,json={"subjectId":DEFAULT_SUBJECT,"grade":"三年级"})
    assert restored.status_code==200 and restored.json()["subjectId"]==DEFAULT_SUBJECT


def test_physics_rubric_uses_package_dimensions_and_grounded_original(prep_server,monkeypatch):
    client,_,owner,*_=prep_server
    created=client.post(LESSONS,headers=owner,json={**LESSON,"subjectId":"middle-physics","grade":"九年级", "objectives":"记录灯泡状态并解释支路关系"}).json()
    prompts=[]
    async def provider(key,model,messages,**kwargs):
        prompts.append(messages[0]["content"])
        return {"criteria":[{"dimension":d,"evidence":"记录灯泡状态","meets":"准确记录","developing":"记录尚缺项目","followUp":"哪项记录支持你的解释？"} for d in ["连接关系","安全操作","记录与解释"]]}
    monkeypatch.setattr("backend.rubrics.request_deepseek_json",provider)
    response=client.post(f"{LESSONS}/{created['id']}/rubric/draft",headers=owner)
    assert response.status_code==200,response.text
    assert "物理模型与连接关系" in prompts[0] and "严禁连接市电" in prompts[0]
