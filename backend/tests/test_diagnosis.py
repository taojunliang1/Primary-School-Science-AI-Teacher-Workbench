import base64
from copy import deepcopy
import io
import json
from types import SimpleNamespace
from xml.etree import ElementTree

from fastapi import HTTPException
from PIL import Image
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database import make_engine
from backend.diagnosis import DiagnosisContent, Photo, commentary_slide, normalize_photo, validate_evidence
from backend.models import LessonDiagnosis, LessonRubric, LessonUnit
from backend.skill_runtime.ppt_master import PptMasterService, build_svg, parse_deck_spec
from backend.tests.test_prep import DECK, LESSON, LESSONS, prep_server


def photo_payload():
    raw = io.BytesIO()
    image = Image.new("RGB", (300, 200), "white")
    exif = Image.Exif()
    exif[270] = "private metadata must be stripped"
    image.save(raw, format="JPEG", exif=exif)
    return {"filename": "记录单.jpg", "contentBase64": base64.b64encode(raw.getvalue()).decode()}


CONTENT = {
    "transcripts": [{"imageIndex": 1, "text": "纸巾没有湿。我认为空气跑掉了。", "legibility": "clear"}],
    "results": [
        {"criterionIndex": 0, "status": "meets", "imageIndex": 1, "evidenceQuote": "纸巾没有湿",
         "location": "中部记录", "suggestion": "补充杯子保持竖直的操作条件。"},
        {"criterionIndex": 1, "status": "developing", "imageIndex": 1, "evidenceQuote": "我认为空气跑掉了",
         "location": "下部结论", "suggestion": "观察倾斜杯子时是否有气泡，再比较纸巾干湿。"},
        {"criterionIndex": 2, "status": "insufficient", "imageIndex": None, "evidenceQuote": "",
         "location": "", "suggestion": "补充倾斜杯子的对照记录。"},
    ],
    "summary": "已有干湿观察，但解释还需要与气泡现象联系。",
    "nextSteps": ["对比竖直和倾斜杯子中的纸巾干湿，记录气泡现象。"],
}


def prepared(client, owner):
    lesson = client.post(LESSONS, headers=owner, json={**LESSON,
        "objectives": "记录纸巾干湿，并用观察证据解释空气占据空间。"}).json()
    route = f"{LESSONS}/{lesson['id']}"
    rubric = client.get(route + "/rubric", headers=owner).json()
    criteria = [{"dimension": name, "evidence": "记录纸巾干湿", "meets": "用记录说明证据",
                 "developing": "仍需补充解释", "followUp": "你的依据是什么？"}
                for name in ["观察记录", "证据解释", "控制条件"]]
    saved = client.put(route + "/rubric", headers=owner,
        json={"revision": 0, "basis": rubric["currentBasis"], "criteria": criteria})
    assert saved.status_code == 200, saved.text
    return route, {"rubricRevision": saved.json()["revision"], "basis": saved.json()["basis"],
                   "studentAlias": "匿名小组 A", "images": [photo_payload()]}


def fake_model(monkeypatch, content=None):
    calls = []
    async def provider(key, model, messages, **options):
        calls.append(messages)
        return deepcopy(CONTENT if content is None else content)
    monkeypatch.setattr("backend.diagnosis.request_deepseek_json", provider)
    return calls


def confirm_body(view):
    keys = ["revision", "rubricRevision", "basis", "studentAlias", "transcripts",
            "results", "summary", "nextSteps"]
    return {key: view[key] for key in keys}


def test_diagnosis_is_private_confirmed_and_deletable(prep_server, monkeypatch):
    client, _, owner, other, artifact_dir, owner_id = prep_server
    route, body = prepared(client, owner)
    api = route + "/diagnoses"
    calls = fake_model(monkeypatch)
    assert client.post(api, headers=other, json=body).status_code == 404
    assert client.post(api, json=body).status_code == 401
    assert not calls
    response = client.post(api, headers=owner, json=body)
    assert response.status_code == 201, response.text
    record = response.json()
    assert record["status"] == "draft" and not record["stale"]
    assert record["revision"] == 1 and record["appendedRevision"] is None
    assert calls[0][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    resource = api + "/" + str(record["id"])
    assert client.get(resource, headers=other).status_code == 404
    assert client.get(api, headers=owner).json()[0]["id"] == record["id"]
    image = client.get(record["images"][0]["url"], headers=owner)
    assert image.status_code == 200 and not Image.open(io.BytesIO(image.content)).getexif()
    assert client.get(record["images"][0]["url"]).status_code == 401
    assert client.get(record["images"][0]["url"], headers=other).status_code == 404
    assert client.get(resource + "/feedback.png", headers=owner).status_code == 409
    confirmed = client.put(resource, headers=owner, json=confirm_body(record))
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "confirmed" and confirmed.json()["revision"] == 2
    assert client.put(resource, headers=owner, json=confirm_body(record)).status_code == 409
    svg = client.get(resource + "/feedback.svg", headers=owner, params={"school": "<script>alert(1)</script>"})
    assert svg.status_code == 200 and "<script>" not in svg.text and "&lt;script&gt;" in svg.text
    ElementTree.fromstring(svg.content)
    png = client.get(resource + "/feedback.png", headers=owner)
    assert png.status_code == 200 and Image.open(io.BytesIO(png.content)).width == 1080
    assert client.delete(resource, headers=other).status_code == 404
    assert client.delete(resource, headers=owner).status_code == 204
    assert client.get(resource, headers=owner).status_code == 404
    assert not list((artifact_dir / ".diagnosis-photos" / str(owner_id)).rglob("*.jpg"))


def test_missing_or_wrong_photo_evidence_never_becomes_a_score(prep_server, monkeypatch):
    client, _, owner, _, _, _ = prep_server
    route, body = prepared(client, owner)
    raw = deepcopy(CONTENT)
    raw["results"][0]["evidenceQuote"] = "模型杜撰的实验结果"
    fake_model(monkeypatch, raw)
    assert client.post(route + "/diagnoses", headers=owner, json=body).status_code == 422
    assert client.get(route + "/diagnoses", headers=owner).json() == []
    raw = deepcopy(CONTENT)
    raw["transcripts"][0]["legibility"] = "unreadable"
    fake_model(monkeypatch, raw)
    assert client.post(route + "/diagnoses", headers=owner, json=body).status_code == 422


def test_evidence_binds_exact_image_and_every_criterion():
    value = deepcopy(CONTENT)
    value["transcripts"].append({"imageIndex": 2, "text": "另一张照片没有该句", "legibility": "clear"})
    value["results"][0]["imageIndex"] = 2
    with pytest.raises(HTTPException):
        validate_evidence(DiagnosisContent.model_validate(value), 2, 3)
    value = deepcopy(CONTENT)
    value["results"][2]["criterionIndex"] = 1
    with pytest.raises(HTTPException):
        validate_evidence(DiagnosisContent.model_validate(value), 1, 3)
    value = deepcopy(CONTENT)
    for result in value["results"]:
        result.update(status="insufficient", imageIndex=None, evidenceQuote="", location="")
    value["transcripts"][0].update(text="", legibility="unreadable")
    validate_evidence(DiagnosisContent.model_validate(value), 1, 3)


def test_normalize_photo_validates_bytes_and_strips_metadata():
    data, width, height = normalize_photo(Photo.model_validate(photo_payload()))
    assert (width, height) == (300, 200)
    assert not Image.open(io.BytesIO(data)).getexif()
    with pytest.raises(HTTPException):
        normalize_photo(Photo(filename="fake.jpg", contentBase64=base64.b64encode(b"not a photo").decode()))


def test_rubric_change_during_ai_response_does_not_save_stale_diagnosis(prep_server, monkeypatch):
    client, settings, owner, _, artifact_dir, _ = prep_server
    route, body = prepared(client, owner)
    lesson_id = int(route.split("/")[-1])
    async def provider(*args, **kwargs):
        engine = make_engine(settings.database_url)
        with Session(engine) as db:
            rubric = db.get(LessonRubric, lesson_id)
            rubric.revision += 1
            db.commit()
        engine.dispose()
        return deepcopy(CONTENT)
    monkeypatch.setattr("backend.diagnosis.request_deepseek_json", provider)
    response = client.post(route + "/diagnoses", headers=owner, json=body)
    assert response.status_code == 409, response.text
    assert client.get(route + "/diagnoses", headers=owner).json() == []
    assert not list(artifact_dir.rglob("*.jpg"))


def test_confirmed_diagnosis_appends_a_real_revision_only_once(prep_server, monkeypatch):
    client, _, owner, other, artifact_dir, owner_id = prep_server
    route, body = prepared(client, owner)
    original = PptMasterService(artifact_dir).create(DECK, owner_id, expected_pages=2)
    assert client.post(route + "/attach", headers=owner, json={"artifactId": original.artifact_id}).status_code == 200
    fake_model(monkeypatch)
    record = client.post(route + "/diagnoses", headers=owner, json=body).json()
    resource = route + "/diagnoses/" + str(record["id"])
    payload = {"revision": 1, "diagnosisRevision": 1}
    assert client.post(resource + "/append", headers=owner, json=payload).status_code == 409
    confirmed = client.put(resource, headers=owner, json=confirm_body(record)).json()
    payload["diagnosisRevision"] = confirmed["revision"]
    assert client.post(resource + "/append", headers=other, json=payload).status_code == 404
    assert client.post(resource + "/append", headers=owner, json={**payload, "revision": 999}).status_code == 409
    response = client.post(resource + "/append", headers=owner, json=payload)
    assert response.status_code == 200, response.text
    deck = response.json()
    assert deck["revision"] == 2 and deck["artifact"]["slideCount"] == 3
    assert deck["deck"]["slides"][:2] == client.get(route + "/versions/1", headers=owner).json()["deck"]["slides"]
    added = deck["deck"]["slides"][-1]
    assert added["layout"] == "compare"
    assert "我认为空气跑掉了" in added["items"][0]["detail"]
    assert "观察倾斜杯子" in added["items"][1]["detail"]
    assert all(result["suggestion"] in added["note"] for result in CONTENT["results"])
    assert client.post(resource + "/append", headers=owner, json={"revision": 2, "diagnosisRevision": 2}).status_code == 409
    assert len(client.get(route + "/versions", headers=owner).json()) == 2
    assert client.put(resource, headers=owner, json=confirm_body(confirmed)).status_code == 409
    assert client.get("/api/v1/chat/artifacts/" + original.artifact_id, headers=owner).status_code == 200
    client.patch(route, headers=owner, json={"objectives": "更新后的教学目标"})
    assert client.get(resource, headers=owner).json()["stale"]
    assert client.get(resource + "/feedback.svg", headers=owner).status_code == 409


def test_commentary_keeps_full_evidence_in_notes_and_exports(tmp_path):
    long = deepcopy(CONTENT)
    long["results"][1]["evidenceQuote"] = "这是完整保留的原始证据。" * 19
    long["results"][1]["suggestion"] = "观察水中杯口的气泡，并补充对照条件。" * 8
    record = SimpleNamespace(id=1, student_alias="匿名组", content=long,
                             criteria=[{"dimension": d} for d in ["观察", "推理", "变量"]])
    slide = commentary_slide(record)
    assert "…" in slide["items"][0]["detail"]
    assert long["results"][1]["evidenceQuote"] in slide["note"]
    assert long["results"][1]["suggestion"] in slide["note"]
    service = PptMasterService(tmp_path)
    result = service.create({"title": "针对真实记录的讲评", "slides": [slide]}, 1)
    assert result.path.exists()


def test_photo_cleanup_failure_preserves_retryable_record(prep_server, monkeypatch):
    client, _, owner, _, _, _ = prep_server
    route, body = prepared(client, owner)
    fake_model(monkeypatch)
    record = client.post(route + "/diagnoses", headers=owner, json=body).json()
    resource = route + "/diagnoses/" + str(record["id"])
    def failure(*args):
        raise PermissionError("file is being read")
    monkeypatch.setattr("backend.diagnosis.remove_photos", failure)
    response = client.delete(resource, headers=owner)
    assert response.status_code == 503
    assert client.get(resource, headers=owner).status_code == 200
    assert client.get(record["images"][0]["url"], headers=owner).status_code == 200


def test_feedback_uses_china_calendar_date():
    from backend.feedback_card import render_feedback
    payload = {**deepcopy(CONTENT), "title": "实验", "studentAlias": "匿名组",
               "criteria": [{"dimension": str(i)} for i in range(3)],
               "confirmedAt": "2026-12-02T23:15:00+00:00", "revision": 2}
    result = render_feedback(payload, "svg").decode()
    assert "2026-12-03" in result and "2026-12-02" not in result


def test_append_limit_and_failed_export_preserve_original_version(prep_server, monkeypatch):
    from backend.skill_runtime.ppt_master import DeckSpecError
    client, _, owner, _, artifact_dir, owner_id = prep_server
    route, body = prepared(client, owner)
    source = {**deepcopy(DECK), "slides": deepcopy(DECK["slides"]) * 15}
    original = PptMasterService(artifact_dir).create(source, owner_id, expected_pages=30)
    client.post(route + "/attach", headers=owner, json={"artifactId": original.artifact_id})
    fake_model(monkeypatch)
    record = client.post(route + "/diagnoses", headers=owner, json=body).json()
    resource = route + "/diagnoses/" + str(record["id"])
    confirmed = client.put(resource, headers=owner, json=confirm_body(record)).json()
    assert client.post(resource + "/append", headers=owner,
        json={"revision": 1, "diagnosisRevision": confirmed["revision"]}).status_code == 422
    saved = client.put(route + "/deck", headers=owner, json={"revision": 1, "deck": deepcopy(DECK)}).json()
    def broken(*args, **kwargs):
        raise DeckSpecError("模拟导出容量错误")
    monkeypatch.setattr(PptMasterService, "create", broken)
    failure = client.post(resource + "/append", headers=owner,
        json={"revision": saved["revision"], "diagnosisRevision": confirmed["revision"]})
    assert failure.status_code == 422
    assert client.get(route + "/deck", headers=owner).json() == saved
    assert client.get(resource, headers=owner).json()["appendedRevision"] is None
