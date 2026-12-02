import asyncio
import json

from backend.courseware import (
    _heal_deck_for_export,
    _prefer_lesson_diagrams,
    courseware_events,
    extract_json_object,
)
from backend.prep_ai import extract_equipment
from backend.rubrics import Criterion, verify
from backend.skill_runtime.media import MediaService
from backend.skill_runtime.ppt_master import PptMasterService


def test_extract_json_object_handles_markdown_fences_and_prose():
    wrapped = "好的，这是为您生成的 JSON：\n```json\n{\"title\": \"蜻蜓的奥秘\", \"slides\": []}\n```\n请查收。"
    assert extract_json_object(wrapped) == {"title": "蜻蜓的奥秘", "slides": []}


def test_large_14_page_deck_retries_incorrect_section_count_without_padding(tmp_path):
    ppt = PptMasterService(tmp_path, MediaService(tmp_path / "media"))
    section_calls = []

    async def fake_complete(prompt, context, **options):
        if not options.get("json_output"):
            return "\n".join(f"第 {i} 页：探究节点 {i}" for i in range(1, 15))
        if "本次只制作第" in prompt:
            section_calls.append(prompt)
            # Ensure contradictory full-deck page count directive was stripped from section prompt.
            assert "总页数：14" not in prompt
            if "第 1–5 页" in prompt:
                # Return one extra substantive page first, then comply on this range only.
                slides = [
                    {"layout": "cover", "title": "蜻蜓与昆虫世界", "subtitle": "四年级科学深度探究", "note": "导入观察"}
                ] + [
                    {
                        "layout": "content",
                        "title": f"观察探究 {i}",
                        "subtitle": "聚焦昆虫形态与运动器官的关系",
                        "bullets": [f"关键证据 {i}A：蜻蜓胸部着生两对膜质翅与三对足", f"关键证据 {i}B：复眼视野宽广利于捕食"],
                        "takeaway": "昆虫身体分为头、胸、腹三部分。",
                        "note": "引导学生指图核对结构位置。",
                    }
                    for i in range(2, 7)
                ]
                if sum("第 1–5 页" in call for call in section_calls) > 1:
                    slides = slides[:5]
                return json.dumps({"title": "蜻蜓与昆虫世界", "theme": "science", "audience": "四年级", "slides": slides}, ensure_ascii=False)
            if "第 6–10 页" in prompt:
                slides = [
                    {
                        "layout": "diagram",
                        "title": "蜻蜓整体身体结构",
                        "subtitle": "头、胸、腹三部分与运动器官分布",
                        "visualPreset": "insect-body",
                        "bullets": ["头部：1对复眼与1对触角", "胸部：2对翅与3对足集中着生", "腹部：细长分节便于平衡与呼吸"],
                        "takeaway": "翅和足都长在胸部而非腹部。",
                        "note": "纠正学生把腿画在肚子上的常见迷思。",
                    },
                    *[
                        {
                            "layout": "compare",
                            "title": f"完全与不完全变态对比 {i}",
                            "subtitle": "比较家蚕与蜻蜓发育阶段的异同",
                            "items": [
                                {"label": "蜻蜓（不完全变态）", "detail": "一生经历卵、稚虫（水虿）、成虫三个阶段，无蛹期，幼体水生"},
                                {"label": "家蚕（完全变态）", "detail": "一生经历卵、幼虫、蛹、成虫四个阶段，形态与习性差异巨大"},
                            ],
                            "takeaway": "是否有蛹期是区分两类变态发育的核心依据。",
                            "note": "组织同桌对照生活史图卡找出关键差异。",
                        }
                        for i in range(7, 11)
                    ],
                ]
                return json.dumps({"title": "蜻蜓与昆虫世界", "slides": slides}, ensure_ascii=False)
            if "第 11–14 页" in prompt:
                slides = [
                    {
                        "layout": "inquiry",
                        "title": "动手探究：昆虫结构观察站",
                        "subtitle": "运用放大镜按序观察昆虫标本并核对证据",
                        "items": [
                            {"label": "器材与分工", "detail": "昆虫标本、手持放大镜、观察记录单；两人一组轮流观察记录"},
                            {"label": "观察顺序", "detail": "先整体划分头胸腹，再局部观察翅和足着生在哪一部分"},
                        ],
                        "takeaway": "科学观察应遵循从整体到局部的顺序。",
                        "note": "提醒轻拿轻放标本，如实记录。",
                    },
                    {
                        "layout": "record",
                        "title": "课堂观察记录单",
                        "subtitle": "如实记录观察到的部位特征与数量证据",
                        "items": [
                            {"label": "观察部位", "detail": "头部 / 胸部 / 腹部"},
                            {"label": "数量与形态特征", "detail": "写出对数或节数特征，可配简图说明"},
                            {"label": "证据来源", "detail": "标本实测或结构图核对"},
                        ],
                        "takeaway": "先记录观察事实，再得出结论。",
                        "note": "巡视指导学生区分事实与猜测。",
                    },
                    {
                        "layout": "focus",
                        "title": "复眼视觉奥秘",
                        "value": "≈ 360°",
                        "subtitle": "蜻蜓一对复眼由上万只小眼组成，形成近乎全向的动态视野",
                        "bullets": [
                            "多向感知：无需频繁转头即可察觉上方与侧后方飞虫的运动轨迹",
                            "结构适应：发达的复眼与两对独立控制的翅膀配合，支撑空中悬停捕食",
                        ],
                        "takeaway": "生物体的精妙结构与其捕食生存方式高度适应。",
                        "note": "结合高速摄影描述，帮助学生建立结构与功能相适应的跨学科概念。",
                    },
                    {
                        "layout": "end",
                        "title": "总结与课后迁移挑战",
                        "takeaway": "用今天学到的“头—胸—腹—翅足位置”观察法检验蚂蚁和蜘蛛谁才是昆虫！",
                        "bullets": ["回顾核心概念：昆虫身体分头胸腹，胸部生有三对足", "迁移思辨：蜘蛛有8条腿且身体分两部分，它属于昆虫吗？"],
                        "note": "用蜘蛛反例检测学生是否真正掌握昆虫判定标准。",
                    },
                ]
                return json.dumps({"title": "蜻蜓与昆虫世界", "slides": slides}, ensure_ascii=False)
        review_text = context[-1]["content"]
        if "本组待审页（使用原始页码）：\n" in review_text:
            rows = json.loads(review_text.split("本组待审页（使用原始页码）：\n")[1].split("\n版面及字段检查结果")[0])
            return json.dumps({"checks": [{"page": row["page"], "issue": "本页观察任务与教学证据相符。"} for row in rows], "replacements": []})
        return '{"replacements":[]}'

    async def run():
        events = []
        async for ev in courseware_events(
            fake_complete,
            [{"role": "user", "content": "请制作《蜻蜓与昆虫世界》14 页 PPT"}],
            ppt,
            MediaService(tmp_path / "media"),
            1,
            "deepseek-v4-pro",
            14,
            "蜻蜓与昆虫世界",
            False,
        ):
            events.append(ev)
        return events

    events = asyncio.run(run())
    done = events[-1]
    assert done["type"] == "done"
    artifact = done["reply"]["artifacts"][0]
    assert artifact["slideCount"] == 14
    assert len(section_calls) >= 3


def test_heal_deck_for_export_recovers_malformed_slides_without_502(tmp_path):
    broken = {
        "title": "电路实验课",
        "theme": "ocean",
        "slides": [
            {"layout": "unknown_layout", "title": "点亮小灯泡"},
            {
                "layout": "compare",
                "title": "只有一项的对比页",
                "items": [{"label": "通路", "detail": "电流形成闭合回路，小灯泡正常发光"}],
            },
            {
                "layout": "diagram",
                "title": "简单闭合电路图解",
                "diagram": {
                    "marks": [{"kind": "ellipse", "box": [850.5, 920.2, 400, 300]}],
                    "labels": [{"text": "超出边界的电池标签", "x": 960, "y": 980, "width": 250}],
                },
            },
            {
                "layout": "content",
                "title": "超过六条要点的页面",
                "bullets": [f"实验注意事项第 {i} 条：检查导线绝缘层完好，切勿将电池正负极直接短接" for i in range(1, 9)],
            },
        ],
    }
    for slide in broken["slides"]:
        slide["note"] = "请先核对电池和灯座连接点，让学生根据小灯泡是否发光判断电路是否闭合。"
    upgraded = _prefer_lesson_diagrams(broken, "做一份电路实验课件")
    assert upgraded["slides"][2]["visualPreset"] == "circuit-simple"
    healed = _heal_deck_for_export(upgraded, photo_sources=False)
    result = PptMasterService(tmp_path).create(healed, user_id=2, expected_pages=4)
    assert result.slide_count == 4


def test_equipment_extraction_retains_items_mentioned_multiple_times(monkeypatch):
    async def fake_json(_key, _model, _messages, **_kwargs):
        return {
            "items": [
                {"name": "烧杯", "quantity": "每组2个", "evidence": "实验器材：每组2个烧杯"},
                {"name": "温度计", "quantity": "1支", "evidence": "温度计1支"},
            ]
        }

    monkeypatch.setattr("backend.prep_ai.request_deepseek_json", fake_json)
    materials = "实验器材：每组2个烧杯、温度计1支。\n实验步骤：第一步，向烧杯中倒入温水并用温度计测量。"
    extracted = asyncio.run(extract_equipment("test-key", materials))
    assert [item.name for item in extracted.items] == ["烧杯", "温度计"]
    assert extracted.items[0].quantity == "每组2个"


def test_rubric_verification_snaps_whitespace_normalized_evidence():
    data = {
        "objectives": "1. 能够准确观察并记录杯底纸巾的干湿现象；\n2. 能依据实验证据解释空气占据空间。",
        "materials": "",
    }
    criteria = [
        Criterion(
            dimension="现象观察记录",
            evidence="能够准确观察并记录杯底纸巾的干湿现象",
            meets="如实记录直压时纸巾保持干燥",
            developing="记录模糊或混淆预测与实测",
            followUp="你是从哪个部位看到纸巾没湿的？",
        ),
        Criterion(
            dimension="证据推理能力",
            evidence="能依据实验证据解释空气占据空间",
            meets="结合气泡逸出与进水对比说明空气占据杯内空间",
            developing="仅复述结论未联系实验现象",
            followUp="杯子倾斜冒出的气泡说明里面原本有什么？",
        ),
    ]
    verify(criteria, data, allow_snap=True)
    assert all(any(c.evidence in data[k] for k in ("objectives", "materials")) for c in criteria)


def test_auto_login_dev_session_allows_seamless_entry_when_enabled(tmp_path, monkeypatch):
    from secrets import token_urlsafe
    from alembic import command
    from alembic.config import Config
    from fastapi.testclient import TestClient
    from backend.config import ROOT, Settings
    from backend.main import create_app

    db_url = f"sqlite:///{tmp_path / 'auto.sqlite3'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("SKILL_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    cfg = Config(str(ROOT / "alembic.ini"))
    command.upgrade(cfg, "head")
    app = create_app(Settings(db_url, token_urlsafe(48), serve_frontend=False, deepseek_api_key="k", auto_login=True))
    with TestClient(app) as client:
        dev = client.post("/api/v1/auth/dev-session")
        assert dev.status_code == 200
        assert dev.json()["user"]["username"] == "teacher"
        # Unauthenticated or placeholder-token calls also resolve cleanly while auto_login is active
        todos = client.get("/api/v1/todos", params={"date": "2026-12-02"})
        assert todos.status_code == 200
        lessons = client.get("/api/v1/prep/lessons", headers={"Authorization": "Bearer auto-session"})
        assert lessons.status_code == 200
