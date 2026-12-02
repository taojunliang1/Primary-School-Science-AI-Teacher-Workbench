"""Renderer regressions: a successful file must contain the promised content."""

from copy import deepcopy
from xml.etree import ElementTree

import pytest
from pptx import Presentation
from pydantic import ValidationError

from backend.artifact_preview import preview_slide
from backend.skill_runtime.ppt_master import (
    DeckSpecError, PptMasterService, build_svg, parse_deck_spec,
)
from backend.skill_runtime.pptx_export import export_presentation, px
from backend.skill_runtime.diagram_presets import PRESETS, silkworm_body
from backend.skill_runtime.teaching_diagram import TeachingDiagram, sanitize_diagram


def one_page(slide):
    return parse_deck_spec({"title": "科学证据", "slides": [slide]}, expected_pages=1)


def test_source_parser_reports_long_copy_instead_of_truncating():
    with pytest.raises(DeckSpecError, match="第 1 页要点超过 180"):
        one_page({"layout": "content", "title": "观察", "bullets": ["证" * 181]})


def test_long_teacher_notes_and_reference_survive_export(tmp_path):
    notes = "教师讲解：" + "观察时区分推测与证据。" * 300 + "\n最后追问：你的证据支持什么结论？"
    payload = {"title": "蚕的观察", "slides": [{
        "layout": "diagram", "title": "数一数蚕的足", "visualPreset": "silkworm-body",
        "note": notes,
    }]}
    deck = parse_deck_spec(payload, expected_pages=1)
    assert deck.slides[0].note.startswith(notes)
    assert "图解参考：" in deck.slides[0].note
    result = PptMasterService(tmp_path).create(payload, 4, expected_pages=1)
    assert Presentation(result.path).slides[0].notes_slide.notes_text_frame.text.startswith(notes)


def test_dense_projection_copy_requests_repair_instead_of_ellipsis():
    deck = one_page({
        "layout": "content", "title": "观察证据", "subtitle": "对照实验",
        "bullets": ["证据" * 90 for _ in range(6)], "takeaway": "用观察支持解释",
    })
    with pytest.raises(DeckSpecError, match="第 1 页.*可读版面") as caught:
        build_svg(deck.slides[0], 1, 1, deck)
    message = str(caught.value)
    assert "layout=content" in message and "bullets[0]" in message
    assert "文本框" in message and "下限 15px" in message
    assert "可容纳" in message and "建议该区域投影文字总计" in message
    assert caught.value.render_details["characterBudget"] < caught.value.render_details["characterCount"]
    assert deck.slides[0].bullets == ["证据" * 90 for _ in range(6)]


def test_overflow_feedback_locates_subtitle_and_gives_renderable_budget():
    original = "观" * 240
    deck = one_page({"layout": "content", "title": "观察证据", "subtitle": original,
                     "bullets": ["比较并记录现象"]})
    with pytest.raises(DeckSpecError) as caught:
        build_svg(deck.slides[0], 1, 1, deck)
    info = caught.value.render_details
    assert info["fields"] == ["subtitle（副标题）"]
    assert info["sourceValues"] == (original,)
    assert "下限 16px" in str(caught.value)
    assert original not in str(caught.value)  # Feedback contains an excerpt, not the whole paragraph.
    assert deck.slides[0].subtitle == original
    # A repair can act on the exact field and budget without erasing original content.
    deck.slides[0].subtitle = original[:info["characterBudget"]]
    deck.slides[0].note = original
    assert "<svg" in build_svg(deck.slides[0], 1, 1, deck)
    assert deck.slides[0].note == original


def test_overflow_feedback_identifies_specific_card_detail():
    deck = one_page({
        "layout": "concepts", "title": "概念辨析", "subtitle": "对照观察",
        "items": [{"label": "结构", "detail": "结构证据"},
                  {"label": "功能", "detail": "科学解释" * 55},
                  {"label": "联系", "detail": "联系实际现象"}], "takeaway": "用证据作出解释",
    })
    with pytest.raises(DeckSpecError) as caught:
        build_svg(deck.slides[0], 7, 20, deck)
    assert caught.value.render_details["page"] == 7
    assert caught.value.render_details["fields"] == ["items[1].detail（第 2 个信息块正文）"]
    assert "layout=concepts" in str(caught.value)
    assert "科学解释" in str(caught.value)


def test_ending_keeps_every_teaching_prompt():
    prompts = ["观察后提问", "比较证据", "解释现象", "迁移到新情境"]
    deck = one_page({"layout": "end", "title": "总结与迁移", "bullets": prompts})
    root = ElementTree.fromstring(build_svg(deck.slides[0], 1, 1, deck))
    copy = "".join(root.itertext())
    assert all(prompt in copy for prompt in prompts)


def test_native_table_uses_measured_rows_and_retains_cell_text(tmp_path):
    detail = "观察颜色和形状并写出判断依据" * 5
    deck = one_page({
        "layout": "record", "title": "把观察变成证据", "subtitle": "每次在同一时间观察",
        "items": [{"label": "观察记录", "detail": detail}, {"label": "判断依据", "detail": "引用现象"},
                  {"label": "变化"}, {"label": "讨论"}], "takeaway": "记录事实",
    })
    svg = build_svg(deck.slides[0], 1, 1, deck)
    presentation = export_presentation([(svg, "")])
    table, = [shape.table for shape in presentation.slides[0].shapes if shape.has_table]
    assert table.cell(1, 0).text.replace("\n", "") == detail
    assert table.rows[1].height > table.rows[0].height
    for row_index in (0, 1):
        cell = table.cell(row_index, 0)
        used = sum(paragraph.line_spacing for paragraph in cell.text_frame.paragraphs)
        assert used + cell.margin_top + cell.margin_bottom <= table.rows[row_index].height
    assert table.rows[2].height >= px(52)
    assert table.rows[3].height >= px(52)
    path = tmp_path / "table.pptx"
    presentation.save(path)
    preview, _ = preview_slide(path, 1)
    root = ElementTree.fromstring(preview)
    # The explicit native paragraphs must advance vertically within one cell.
    # Previously each paragraph restarted at the same centered baseline.
    row_top = 240 + table.rows[0].height / 9525
    row_bottom = row_top + table.rows[1].height / 9525
    lines = [node for node in root.iter() if node.tag.endswith("}text")
             and float(node.get("x")) == 76
             and row_top <= float(node.get("y")) < row_bottom]
    assert "".join(node.text for node in lines) == detail
    positions = [float(node.get("y")) for node in lines]
    assert len(positions) == len(set(positions)) > 1
    assert all(b - a == 26 for a, b in zip(positions, positions[1:]))
    assert positions[-1] <= row_bottom - table.cell(1, 0).margin_bottom / 9525


def test_overfull_record_cell_fails_before_export():
    deck = one_page({
        "layout": "record", "title": "观察记录", "subtitle": "每次在同一时间观察",
        "items": [{"label": "观察记录", "detail": "证" * 220} for _ in range(4)],
        "takeaway": "记录事实",
    })
    with pytest.raises(DeckSpecError, match="第 1 页.*文字超过"):
        build_svg(deck.slides[0], 1, 1, deck)


def diagram():
    return {"marks": [{"kind": "ellipse", "box": [100, 200, 300, 200]}],
            "labels": [{"text": "观察区域", "x": 100, "y": 700, "width": 200}]}


@pytest.mark.parametrize("kind", ["labels", "marks", "label_text", "unknown_mark"])
def test_diagram_repair_never_drops_scientific_content(kind):
    raw = diagram()
    if kind == "labels":
        raw["labels"] *= 13
    elif kind == "marks":
        raw["marks"] *= 65
    elif kind == "label_text":
        raw["labels"][0]["text"] = "重要条件" * 8
    else:
        raw["marks"].append({"kind": "unsupported-scientific-structure"})
    original = deepcopy(raw)
    repaired = sanitize_diagram(raw)
    assert repaired == original
    with pytest.raises(ValidationError):
        TeachingDiagram.model_validate(repaired)


def test_diagram_geometry_repair_handles_non_finite_coordinates():
    raw = diagram()
    raw["marks"][0]["box"] = [float("inf"), float("nan"), 300.2, 200.3]
    raw["labels"][0]["x"] = float("-inf")
    parsed = TeachingDiagram.model_validate(sanitize_diagram(raw))
    assert len(parsed.marks) == len(raw["marks"])
    assert parsed.labels[0].text == raw["labels"][0]["text"]


@pytest.mark.parametrize("preset", list(PRESETS))
def test_presets_keep_all_labels_in_narrow_diagram_frames(preset):
    deck = one_page({
        "layout": "diagram", "title": "科学结构观察", "visualPreset": preset,
        "subtitle": "对照图示解释观察到的现象", "takeaway": "根据证据提出解释",
        "bullets": ["观察结构的相同点和不同点", "根据位置说明各部分的作用", "记录证据并提出新的问题"],
    })
    root = ElementTree.fromstring(build_svg(deck.slides[0], 1, 1, deck))
    copy = "".join(root.itertext())
    assert all(label.text in copy for label in deck.slides[0].diagram.labels)


def test_silkworm_annotation_targets_land_on_named_structures():
    marks, labels = silkworm_body()
    targets = {entry["text"]: entry["target"] for entry in labels}

    def within_ellipse(point, shape):
        x, y, width, height = shape["box"]
        return ((point[0] - x - width / 2) / (width / 2)) ** 2 + \
               ((point[1] - y - height / 2) / (height / 2)) ** 2 <= 1

    assert within_ellipse(targets["头"], marks[1])
    assert within_ellipse(targets["胸"], marks[0])
    assert within_ellipse(targets["腹"], marks[0])
    assert any(mark["kind"] == "line" and targets["三对胸足"] in mark["points"]
               for mark in marks)
    for name, x in (("四对腹足", 529), ("尾足", 787)):
        foot = next(mark for mark in marks if mark["kind"] == "ellipse"
                    and mark["box"] == [x, 568, 30, 102])
        assert within_ellipse(targets[name], foot)
    spiracles = [mark for mark in marks if mark["kind"] == "ellipse"
                 and mark["box"][2:] == [8, 18]]
    assert len(spiracles) == 9
    assert any(within_ellipse(targets["气门"], mark) for mark in spiracles)
    # The abdominal target sits between divider lines, not on a body segment boundary.
    assert 645 < targets["气门"][0] < 691
