"""Slide compositions for the workbench's editable PowerPoint renderer."""

import re
from html import escape
from unicodedata import east_asian_width

from .teaching_diagram import render_teaching_diagram

CONTENT_LAYOUTS = {"figure", "compare", "process", "inquiry", "concepts", "diagram", "focus", "record"}
IMAGE_PANELS = {
    "cover": (716, 118, 500, 444),
    "figure": (64, 204, 676, 366),
    "content": (736, 204, 480, 366),
}
LABELS = {
    "section": "单元导学", "content": "核心新知", "figure": "实景观察与解释",
    "compare": "科学对照比较", "process": "演变与实验流程", "inquiry": "动手探究活动",
    "concepts": "核心概念拆解", "quote": "深度追问与研讨", "diagram": "结构与原理图解",
    "focus": "关键数据与规律", "record": "探究观察记录单",
}
LEFT = 64
RIGHT = 1216
CONTENT_WIDTH = RIGHT - LEFT


class TextFitError(ValueError):
    """Actionable layout failure; the source copy remains intact for repair."""

    def __init__(self, values, width, height, preferred, minimum, required_lines,
                 capacity_lines, *, region="文字超过版面可容纳范围"):
        self.values = tuple(str(value) for value in values)
        self.width, self.height = width, height
        self.preferred, self.minimum = preferred, minimum
        self.required_lines, self.capacity_lines = required_lines, capacity_lines
        self.character_count = sum(len(value) for value in self.values)
        per_line = max(0, int((width - 8) / minimum))
        self.character_budget = max(0, min(self.character_count - 1, per_line * capacity_lines))
        excerpts = [value if len(value) <= 48 else value[:36] + "…" + value[-10:]
                    for value in self.values]
        action = (f"建议该区域投影文字总计压缩至约 {self.character_budget} 字以内（含标点）"
                  if self.character_budget else "该区域已无可读文字空间，须更换版式或拆分信息区域")
        super().__init__(
            f"{region}；当前 {self.character_count} 字 / {len(self.values)} 段，"
            f"文本框 {width:g}×{height:g}px，目标字号 {preferred}px、下限 {minimum}px；"
            f"下限字号仍需 {required_lines} 行，可容纳 {capacity_lines} 行。"
            f"{action}；也可改用更宽的正文版式，不要继续缩小字号。"
            f"片段：{' | '.join(excerpts)}。完整事实、实验步骤及解释保留在教师备注 note。"
        )


def image_panel(layout):
    return IMAGE_PANELS[layout]


def _rect(x, y, w, h, color, radius=0, stroke="none", stroke_width=1):
    corner = f' rx="{radius}"' if radius else ""
    border = f' stroke="{stroke}" stroke-width="{stroke_width}"' if stroke != "none" else ""
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}"{corner} fill="{color}"{border}/>'


def _circle(x, y, r, color, stroke="none"):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}" stroke="{stroke}" stroke-width="2"/>'


def _line(x1, y1, x2, y2, color, width=2):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}"/>'


def _width(char, size):
    if char.isspace():
        return size * .36
    if east_asian_width(char) in {"W", "F", "A"}:
        return size
    return size * (.69 if char.isupper() else .59)


def _wrap(text, size, width):
    lines = []
    for paragraph in str(text).splitlines() or [""]:
        current = ""
        used = 0.0
        for char in paragraph.strip():
            char_width = _width(char, size)
            if current and used + char_width > width:
                split = current.rfind(" ") if char.isascii() and char.isalnum() else -1
                if split > len(current) // 2:
                    lines.append(current[:split])
                    current = current[split + 1:]
                elif char in "，。；：、！？）》】" and len(current) > 1:
                    lines.append(current[:-1].rstrip())
                    current = current[-1]
                else:
                    lines.append(current.rstrip())
                    current = ""
                used = sum(_width(letter, size) for letter in current)
            if current or not char.isspace():
                current += char
                used += char_width
        if current:
            lines.append(current.rstrip())
    return lines


def _fit(value, width, height, size, minimum):
    # Never export a successful-looking slide that silently loses scientific content.
    # The courseware pipeline can rewrite projection copy while retaining detail in notes.
    for selected in range(size, minimum - 1, -1):
        lines = _wrap(value, selected, max(40, width - 8))
        leading = round(selected * 1.32)
        if len(lines) * leading <= height:
            return selected, lines, leading
    lines = _wrap(value, minimum, max(40, width - 8))
    leading = round(minimum * 1.32)
    raise TextFitError([value], width, height, size, minimum, len(lines),
                       max(0, int(height // leading)))


def _text(value, x, top, width, height, size, color, *, bold=False, minimum=15, align="start"):
    if not value:
        return ""
    selected, lines, leading = _fit(value, width, height, size, minimum)
    anchor_x = {"start": x, "middle": x + width / 2, "end": x + width}[align]
    return "".join(
        f'<text x="{anchor_x}" y="{top + selected + index * leading}" '
        f'font-size="{selected}" fill="{color}" font-weight="{"bold" if bold else "normal"}" '
        f'text-anchor="{align}" data-width="{width}">{escape(line)}</text>'
        for index, line in enumerate(lines)
    )


def _cover_overview_card(deck, theme):
    previews = [
        page.title for page in deck.slides[1:]
        if page.layout not in {"cover", "end"} and page.title
    ][:4]
    if not previews:
        return ""
    body = _rect(706, 168, 510, 392, theme["surface"], 14, stroke=theme["soft"], stroke_width=2)
    body += _rect(706, 168, 510, 54, theme["soft"], 14)
    body += _text("本课探究脉络", 734, 181, 454, 34, 21, theme["primary"], bold=True)
    y = 244
    for idx, item in enumerate(previews, 1):
        body += _rect(734, y, 34, 30, theme["tint"], 8)
        body += _text(f"{idx:02d}", 734, y + 4, 34, 24, 16, theme["primary"], bold=True, align="middle")
        body += _text(item, 782, y + 2, 408, 56, 22, theme["ink"], minimum=16)
        y += 74
    return body


def _cover(slide, deck, theme):
    diagram = None
    if not slide.image_asset_id:
        diagram = next((page.diagram for page in deck.slides if page.diagram), None)
    has_visual = bool(slide.image_asset_id or diagram or len(deck.slides) >= 3)
    body = _rect(0, 0, 1280, 720, theme["bg"])
    body += _rect(0, 0, 1280, 12, theme["primary"])
    body += _rect(0, 12, 420, 4, theme["accent"])
    audience_label = deck.audience or "科学探究课堂课件"
    body += _rect(LEFT, 66, min(380, max(160, len(audience_label) * 22 + 36)), 38, theme["soft"], 10)
    body += _text(audience_label, LEFT + 18, 73, 350, 28, 19, theme["primary"], bold=True)
    if slide.image_asset_id:
        body += _rect(*image_panel("cover"), theme["surface"], 12, stroke=theme["soft"], stroke_width=2)
    elif diagram:
        body += _rect(698, 174, 518, 376, theme["surface"], 14, stroke=theme["soft"], stroke_width=2)
        body += _rect(698, 174, 518, 44, theme["soft"], 14)
        body += _text("核心科学图解预览", 722, 184, 460, 28, 17, theme["primary"], bold=True)
        body += render_teaching_diagram(
            diagram, theme, _text, _line, _rect, frame=(716, 232, 482, 298), show_labels=False,
        )
    elif has_visual:
        body += _cover_overview_card(deck, theme)
    width = 602 if has_visual else 1120
    title_y = 148 if has_visual else 196
    _, title_lines, leading = _fit(slide.title, width, 210, 66, 32)
    divider_y = title_y + len(title_lines) * leading + 18
    body += _text(slide.title, LEFT, title_y, width, 210, 66, theme["primary"], bold=True, minimum=32)
    body += _rect(LEFT, divider_y, 72, 6, theme["accent"], 3)
    subtitle_text = slide.subtitle or deck.subtitle
    sub_bottom = 520 if slide.takeaway else 610
    body += _text(
        subtitle_text, LEFT, divider_y + 24, width, max(60, sub_bottom - divider_y - 24),
        27, theme["ink"], minimum=18,
    )
    if slide.takeaway:
        body += _rect(LEFT, 540, width, 74, theme["surface"], 10, stroke=theme["soft"], stroke_width=1.5)
        body += _rect(LEFT, 540, 6, 74, theme["accent"], 3)
        body += _text(slide.takeaway, LEFT + 20, 552, width - 32, 54, 20, theme["primary"], bold=True, minimum=15)
    return body


def _body_top(slide):
    return 216 if (slide.subtitle and slide.layout not in {"focus", "quote", "record"}) else 192


def _header(slide, theme):
    badge_text = LABELS.get(slide.layout, "课堂学习")
    badge_w = max(124, len(badge_text) * 18 + 28)
    head = (
        _rect(0, 0, 1280, 6, theme["primary"])
        + _rect(LEFT, 32, badge_w, 30, theme["soft"], 8)
        + _text(badge_text, LEFT, 36, badge_w, 24, 16, theme["primary"], bold=True, align="middle")
        + _text(slide.title, LEFT, 74, CONTENT_WIDTH, 68, 39, theme["primary"], bold=True, minimum=23)
    )
    if slide.subtitle and slide.layout not in {"focus", "quote", "record"}:
        head += _text(slide.subtitle, LEFT, 148, CONTENT_WIDTH, 42, 21, theme["muted"], minimum=16)
        head += _line(LEFT, 198, RIGHT, 198, theme["soft"], 2)
    else:
        head += _line(LEFT, 168, RIGHT, 168, theme["soft"], 2)
    return head


def _footer(slide, page, total, theme):
    bar = _line(LEFT, 666, RIGHT, 666, theme["soft"], 1.5)
    # Subtle progress bar
    progress_w = max(16, round(180 * page / max(1, total)))
    bar += _rect(LEFT, 680, 180, 6, theme["soft"], 3)
    bar += _rect(LEFT, 680, progress_w, 6, theme["secondary"], 3)
    bar += _text(deck_title_hint(slide), 260, 673, 760, 24, 14, theme["muted"], minimum=13)
    bar += _text(f"{page:02d} / {total:02d}", 1102, 673, 114, 24, 15, theme["muted"], align="end", minimum=14)
    if slide.takeaway and slide.layout not in {"cover", "end"}:
        bar += _rect(LEFT, 598, CONTENT_WIDTH, 54, theme["tint"], 8)
        bar += _rect(LEFT, 598, 6, 54, theme["accent"], 3)
        bar += _text(slide.takeaway, 86, 605, 1112, 42, 21, theme["primary"], bold=True, minimum=15)
    return bar


def deck_title_hint(slide):
    return ""


def _point_values(slide):
    values = slide.bullets or [
        f"{item.label}：{item.detail}" if item.label and item.detail else (item.detail or item.label)
        for item in slide.items
    ] or [slide.subtitle]
    points = [re.sub(r"^\s*(?:[①-⑳•▪]|\d{1,2}[、)]|\d{1,2}[.．](?!\d))\s*", "", value)
              for value in values if value]
    return [value for value in points if value]


def _points(values, x, y, width, height, theme, *, numbered=True, start=1, preferred=28, cards=False):
    if not values:
        return ""
    card_pad = 14 if cards else 0
    text_inset = (46 if numbered else 26) + card_pad
    text_width = width - text_inset - card_pad
    min_font = 15
    selected_size = min_font
    lines = []
    leading = 20
    for size in range(preferred, min_font - 1, -1):
        leading = round(size * 1.32)
        lines = [len(_wrap(value, size, max(40, text_width - 8))) for value in values]
        row_extra = 20 if cards else 0
        used = sum(count * leading + row_extra for count in lines)
        if used + (len(values) - 1) * 10 <= height:
            selected_size = size
            break
    else:
        available = height - len(values) * row_extra - (len(values) - 1) * 10
        raise TextFitError(values, text_width, height, preferred, min_font, sum(lines),
                           max(0, int(available // leading)), region="本页要点超过可读版面")

    row_extra = 18 if cards else 0
    used = sum(count * leading + row_extra for count in lines)
    gap = max(8, min((height - used) // max(1, len(values) - 1), 20)) if len(values) > 1 else 0
    y += max(0, min(14, (height - used - gap * (len(values) - 1)) // 2))
    body = ""
    for index, (value, count) in enumerate(zip(values, lines), start):
        box_h = count * leading + row_extra
        if cards:
            body += _rect(x, y, width, box_h, theme["surface"], 10, stroke=theme["soft"], stroke_width=1.5)
            body += _rect(x, y, 5, box_h, theme["secondary"] if index % 2 == 0 else theme["primary"], 3)
        text_y = y + (row_extra // 2)
        if numbered:
            bx = x + card_pad
            body += _rect(bx, text_y + 2, 30, 28, theme["soft"], 7)
            body += _text(str(index), bx, text_y + 4, 30, 24, 16, theme["primary"], bold=True, align="middle")
        else:
            cx = x + card_pad + 6
            body += _circle(cx, text_y + (selected_size + 6) / 2, 4.5, theme["accent"])
        body += _text(value, x + text_inset, text_y, text_width, count * leading + 4,
                      selected_size, theme["ink"], minimum=selected_size)
        y += box_h + gap
    return body


def _content(slide, theme):
    top = _body_top(slide)
    bottom = 582 if slide.takeaway else 642
    avail_h = bottom - top
    values = _point_values(slide)
    if slide.image_asset_id:
        return (
            _points(values, LEFT, top, 648, avail_h, theme, preferred=26, cards=True)
            + _rect(*image_panel("content"), theme["surface"], 10, stroke=theme["soft"], stroke_width=1.5)
        )
    if len(values) <= 4:
        return _points(values, LEFT, top, CONTENT_WIDTH, avail_h, theme, numbered=True, preferred=29, cards=True)
    midpoint = (len(values) + 1) // 2
    return (
        _line(640, top + 6, 640, top + avail_h - 6, theme["soft"], 1.5)
        + _points(values[:midpoint], LEFT, top, 554, avail_h, theme, preferred=26)
        + _points(values[midpoint:], 666, top, 550, avail_h, theme, preferred=26, start=midpoint + 1)
    )


def _figure(slide, theme):
    top = 204
    bottom = 582 if slide.takeaway else 640
    return (
        _rect(*image_panel("figure"), theme["surface"], 10, stroke=theme["soft"], stroke_width=1.5)
        + _rect(764, top, 452, bottom - top, theme["surface"], 12, stroke=theme["soft"], stroke_width=1.5)
        + _rect(764, top, 452, 42, theme["soft"], 12)
        + _text("观察要点与证据发现", 786, top + 9, 410, 28, 18, theme["primary"], bold=True)
        + _points(_point_values(slide), 782, top + 52, 418, bottom - top - 64, theme, numbered=False, preferred=24)
    )


def _diagram(slide, theme):
    top = _body_top(slide)
    bottom = 584 if slide.takeaway else 644
    avail_h = bottom - top
    side_points = slide.bullets or [
        f"{item.label}：{item.detail}" if item.label and item.detail else (item.detail or item.label)
        for item in slide.items
    ]
    if side_points:
        diag_w = 724
        return (
            _rect(LEFT, top, diag_w, avail_h, theme["surface"], 12, stroke=theme["soft"], stroke_width=1.5)
            + render_teaching_diagram(slide.diagram, theme, _text, _line, _rect,
                                      frame=(LEFT + 14, top + 12, diag_w - 28, avail_h - 24))
            + _rect(808, top, 408, avail_h, theme["surface"], 12, stroke=theme["soft"], stroke_width=1.5)
            + _rect(808, top, 408, 40, theme["soft"], 12)
            + _text("核心结构与原理解析", 828, top + 8, 368, 26, 18, theme["primary"], bold=True)
            + _points(side_points, 822, top + 48, 380, avail_h - 58, theme, numbered=False, preferred=22)
        )
    return (
        _rect(LEFT, top, CONTENT_WIDTH, avail_h, theme["surface"], 12, stroke=theme["soft"], stroke_width=1.5)
        + render_teaching_diagram(
            slide.diagram, theme, _text, _line, _rect, frame=(LEFT + 20, top + 10, CONTENT_WIDTH - 40, avail_h - 20),
        )
    )


def _focus(slide, theme):
    bottom = 582 if slide.takeaway else 642
    top = 188
    avail_h = bottom - top
    support = slide.bullets or [
        f"{item.label}：{item.detail}" if item.label and item.detail else (item.detail or item.label)
        for item in slide.items
    ]
    if support:
        return (
            _rect(LEFT, top, 470, avail_h, theme["surface"], 14, stroke=theme["soft"], stroke_width=2)
            + _rect(LEFT, top, 470, 8, theme["accent"], 4)
            + _text(slide.value, LEFT + 24, top + 48, 422, 150, 84, theme["primary"],
                    bold=True, minimum=36, align="middle")
            + _line(LEFT + 70, top + 218, LEFT + 400, top + 218, theme["soft"], 2)
            + _text(slide.subtitle, LEFT + 28, top + 240, 414, avail_h - 260, 24, theme["ink"],
                    minimum=16, align="middle")
            + _points(support, 558, top, 658, avail_h, theme, numbered=True, preferred=25, cards=True)
        )
    return (
        _rect(114, top + 16, 1052, avail_h - 32, theme["surface"], 16, stroke=theme["soft"], stroke_width=2)
        + _rect(114, top + 16, 1052, 8, theme["accent"], 4)
        + _text(slide.value, 144, top + 58, 992, 168, 96, theme["primary"],
                bold=True, minimum=42, align="middle")
        + _line(440, top + 246, 840, top + 246, theme["accent"], 3)
        + _text(slide.subtitle, 164, top + 272, 952, 118, 29, theme["ink"], minimum=18, align="middle")
    )


def _compare(slide, theme):
    top = _body_top(slide)
    bottom = 582 if slide.takeaway else 642
    card_h = bottom - top
    body = ""
    for index, item in enumerate(slide.items[:2]):
        x = LEFT + index * 598
        card_w = 554
        header_fill = theme["tint"] if index else theme["soft"]
        accent_bar = theme["accent"] if index else theme["primary"]
        body += _rect(x, top, card_w, card_h, theme["surface"], 12, stroke=theme["soft"], stroke_width=1.5)
        body += _rect(x, top, card_w, 82, header_fill, 12)
        body += _rect(x, top, 6, 82, accent_bar, 3)
        body += _text(item.label, x + 26, top + 16, card_w - 48, 54, 30, theme["primary"], bold=True, minimum=19)
        body += _text(item.detail, x + 26, top + 102, card_w - 52, card_h - 122, 26, theme["ink"], minimum=17)
    # Central VS badge
    mid_y = top + card_h // 2
    body += _circle(640, mid_y, 24, theme["primary"])
    body += _text("对比", 616, mid_y - 11, 48, 24, 15, "#FFFFFF", bold=True, align="middle", minimum=13)
    return body


def _process(slide, theme):
    top = _body_top(slide)
    bottom = 582 if slide.takeaway else 642
    avail_h = bottom - top
    count = len(slide.items)
    width = CONTENT_WIDTH // count
    if count >= 4 or any(len(_wrap(item.label, 25, width - 36)) > 2
                         or len(_wrap(item.detail, 20, width - 36)) > 5 for item in slide.items):
        return _process_rows(slide, theme, top, avail_h)
    body = ""
    card_w = width - 22
    positions = [LEFT + index * width + card_w / 2 for index in range(count)]
    track_y = top + 44
    for x1, x2 in zip(positions, positions[1:]):
        body += _arrow(x1 + 36, track_y, x2 - 36, theme["accent"])
    for index, item in enumerate(slide.items):
        x = LEFT + index * width
        center = x + card_w / 2
        body += _rect(x, top + 84, card_w, avail_h - 92, theme["surface"], 12, stroke=theme["soft"], stroke_width=1.5)
        body += _rect(x, top + 84, card_w, 6, theme["primary"] if index % 2 == 0 else theme["secondary"], 3)
        body += _circle(center, track_y, 30, theme["primary"])
        body += _text(str(index + 1), center - 26, track_y - 16, 52, 34, 25, "#FFFFFF", bold=True, align="middle")
        body += _text(item.label, x + 18, top + 106, card_w - 36, 68, 28, theme["primary"],
                      bold=True, minimum=19, align="middle")
        body += _line(x + 28, top + 182, x + card_w - 28, top + 182, theme["soft"], 1.5)
        body += _text(item.detail, x + 20, top + 198, card_w - 40, avail_h - 216, 23, theme["ink"],
                      minimum=16)
    return body


def _arrow(x1, y, x2, color):
    return (
        _line(x1, y, x2, y, color, 2.5)
        + _line(x2 - 9, y - 6, x2, y, color, 2.5)
        + _line(x2 - 9, y + 6, x2, y, color, 2.5)
    )


def _process_rows(slide, theme, top=204, avail_h=376):
    step_gap = avail_h // max(1, len(slide.items))
    card_h = max(68, step_gap - 10)
    body = _line(88, top + 32, 88, top + 32 + (len(slide.items) - 1) * step_gap, theme["soft"], 4)
    for index, item in enumerate(slide.items):
        y = top + index * step_gap
        body += _rect(115, y, 1101, card_h, theme["surface"], 8, stroke=theme["soft"], stroke_width=1.5)
        body += _circle(88, y + card_h // 2, 20, theme["primary"])
        body += _text(str(index + 1), 70, y + card_h // 2 - 13, 36, 28, 20, "#FFFFFF", bold=True, align="middle")
        body += _text(item.label, 137, y + 10, 288, card_h - 18, 25, theme["primary"], bold=True, minimum=17)
        body += _line(443, y + 12, 443, y + card_h - 12, theme["soft"])
        body += _text(item.detail, 465, y + 4, 734, card_h - 6, 23, theme["ink"], minimum=15)
    return body


def _inquiry(slide, theme):
    top = _body_top(slide)
    bottom = 582 if slide.takeaway else 642
    avail_h = bottom - top
    row = avail_h // max(1, len(slide.items))
    card_h = max(76, row - 12)
    body = ""
    for index, item in enumerate(slide.items):
        y = top + index * row
        body += _rect(LEFT, y, CONTENT_WIDTH, card_h, theme["surface"], 10, stroke=theme["soft"], stroke_width=1.5)
        body += _rect(LEFT, y, 6, card_h, theme["primary"] if index % 2 == 0 else theme["accent"], 3)
        body += _rect(84, y + 16, 48, 32, theme["soft"], 8)
        body += _text(f"{index + 1:02d}", 84, y + 21, 48, 24, 18, theme["primary"], bold=True, align="middle")
        body += _text(item.label, 148, y + 14, 288, card_h - 26, 26, theme["primary"], bold=True, minimum=18)
        body += _line(454, y + 14, 454, y + card_h - 14, theme["soft"], 1.5)
        body += _text(item.detail, 478, y + 12, 716, card_h - 22, 23, theme["ink"], minimum=16)
    return body


def _concepts(slide, theme):
    top = _body_top(slide)
    bottom = 582 if slide.takeaway else 642
    card_h = bottom - top
    count = len(slide.items)
    width = (CONTENT_WIDTH - 24 * (count - 1)) // count
    body = ""
    palette = (theme["primary"], theme["secondary"], theme["accent"])
    for index, item in enumerate(slide.items):
        x = LEFT + index * (width + 24)
        bar_color = palette[index % len(palette)]
        body += _rect(x, top, width, card_h, theme["surface"], 12, stroke=theme["soft"], stroke_width=1.5)
        body += _rect(x, top, width, 7, bar_color, 4)
        body += _rect(x + 22, top + 24, 44, 28, theme["soft"], 7)
        body += _text(f"0{index + 1}", x + 22, top + 28, 44, 22, 15, theme["primary"], bold=True, align="middle")
        body += _text(item.label, x + 22, top + 64, width - 44, 86, 29, theme["primary"], bold=True, minimum=19)
        body += _line(x + 22, top + 158, x + width - 22, top + 158, theme["soft"], 1.5)
        body += _text(item.detail, x + 22, top + 174, width - 44, card_h - 194, 23, theme["ink"], minimum=16)
    return body


def _record(slide, theme):
    top = 194
    body = ""
    if slide.subtitle:
        body = _text(slide.subtitle, LEFT, 184, CONTENT_WIDTH, 48, 22, theme["ink"], minimum=16)
        top = 240
    bottom = 584 if slide.takeaway else 642
    # Use the same measured lines and row heights in the native PPTX table.
    # Merely reducing a font based on character count can still overflow a cell.
    width = CONTENT_WIDTH / len(slide.items) - 24
    headers = [_fit(item.label, width, 98, 22, 18) for item in slide.items]
    header_height = max(54, max(len(lines) * leading + 12 for _, lines, leading in headers))
    detail_space = bottom - top - header_height - 104 - 12
    details = [_fit(item.detail, width, detail_space, 20, 16) for item in slide.items]
    detail_height = max(72, max(len(lines) * leading + 12 for _, lines, leading in details))
    blank_height = (bottom - top - header_height - detail_height) / 2
    columns = ""
    for item, header, detail in zip(slide.items, headers, details):
        label_size, label_lines, label_leading = header
        detail_size, detail_lines, detail_leading = detail
        columns += (
            f'<column label="{escape(item.label, quote=True)}" detail="{escape(item.detail, quote=True)}"'
            f' label-size="{label_size}" detail-size="{detail_size}"'
            f' label-leading="{label_leading}" detail-leading="{detail_leading}">'
            + "".join(f'<label-line>{escape(line)}</label-line>' for line in label_lines)
            + "".join(f'<detail-line>{escape(line)}</detail-line>' for line in detail_lines)
            + '</column>'
        )
    return body + (
        f'<table x="{LEFT}" y="{top}" width="{CONTENT_WIDTH}" height="{bottom - top}"'
        f' row-heights="{header_height},{detail_height},{blank_height},{blank_height}"'
        f' header-fill="{theme["soft"]}" body-fill="{theme["surface"]}"'
        f' ink="{theme["ink"]}" rule="{theme["muted"]}">{columns}</table>'
    )


def _reflection(slide, theme):
    quote = slide.bullets[0] if slide.bullets else slide.subtitle
    extra = slide.bullets[1:] if len(slide.bullets) > 1 else []
    if extra:
        return (
            _rect(LEFT, 198, CONTENT_WIDTH, 168, theme["soft"], 12)
            + _rect(LEFT, 198, 8, 168, theme["primary"], 4)
            + _text(quote, 96, 222, 1088, 126, 36, theme["primary"], bold=True, minimum=22)
            + _points(extra, LEFT, 386, CONTENT_WIDTH, 192, theme, numbered=True, preferred=24, cards=True)
        )
    return (
        _rect(LEFT, 206, CONTENT_WIDTH, 358, theme["soft"], 14)
        + _rect(LEFT, 206, 8, 358, theme["primary"], 4)
        + _text(quote, 110, 246, 1054, 268, 46, theme["primary"], bold=True, minimum=24)
    )


def _section(slide, theme):
    body = (
        _rect(0, 0, 1280, 720, theme["bg"])
        + _rect(0, 0, 1280, 10, theme["primary"])
        + _rect(64, 136, 1152, 444, theme["soft"], 22)
        + _rect(112, 190, 68, 6, theme["accent"], 3)
        + _text(LABELS["section"], 112, 212, 320, 30, 19, theme["secondary"], bold=True)
        + _text(slide.title, 112, 252, 1040, 158, 54, theme["primary"], bold=True, minimum=28)
        + _text(slide.subtitle, 112, 424, 1020, 116, 26, theme["ink"], minimum=17)
    )
    return body


def _end(slide, theme):
    supporting = slide.takeaway or slide.subtitle or "你能结合今天的实验证据解释生活中的新现象吗？"
    extra = slide.bullets
    body = (
        _rect(0, 0, 1280, 720, theme["bg"])
        + _rect(0, 0, 1280, 12, theme["primary"])
        + _rect(LEFT, 92, 164, 34, theme["soft"], 8)
        + _text("总结与迁移挑战", LEFT, 98, 164, 24, 17, theme["primary"], bold=True, align="middle")
        + _text(slide.title, LEFT, 146, 1140, 126, 54, theme["primary"], bold=True, minimum=28)
        + _line(LEFT, 288, RIGHT, 288, theme["accent"], 3)
    )
    if extra:
        body += _rect(LEFT, 312, CONTENT_WIDTH, 102, theme["surface"], 12, stroke=theme["soft"], stroke_width=1.5)
        body += _rect(LEFT, 312, 6, 102, theme["accent"], 3)
        body += _text(supporting, LEFT + 24, 328, CONTENT_WIDTH - 48, 72, 27, theme["primary"], bold=True, minimum=18)
        body += _points(extra, LEFT, 432, CONTENT_WIDTH, 204, theme, numbered=True, preferred=23, cards=True)
    else:
        body += _rect(LEFT, 326, CONTENT_WIDTH, 240, theme["surface"], 14, stroke=theme["soft"], stroke_width=2)
        body += _rect(LEFT, 326, 8, 240, theme["accent"], 4)
        body += _text(supporting, LEFT + 34, 364, CONTENT_WIDTH - 68, 172, 36, theme["ink"], minimum=20)
    return body


RENDERERS = {
    "content": _content, "figure": _figure, "compare": _compare,
    "process": _process, "inquiry": _inquiry, "concepts": _concepts,
    "quote": _reflection, "diagram": _diagram, "focus": _focus, "record": _record,
}


def render_slide(slide, page, total, deck, theme):
    if slide.layout == "cover":
        body = _cover(slide, deck, theme)
    elif slide.layout == "section":
        body = _section(slide, theme)
    elif slide.layout == "end":
        body = _end(slide, theme)
    else:
        body = _rect(0, 0, 1280, 720, theme["bg"])
        body += _header(slide, theme) + RENDERERS[slide.layout](slide, theme)
    body += _footer(slide, page, total, theme)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" font-family="Microsoft YaHei">{body}</svg>'
