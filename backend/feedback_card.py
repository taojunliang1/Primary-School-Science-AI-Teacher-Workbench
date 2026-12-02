"""Printable feedback cards built only from a teacher-confirmed diagnosis."""
from html import escape
from datetime import datetime, timedelta, timezone
import io
from pathlib import Path
import re

from PIL import Image, ImageDraw, ImageFont

INK = "#233B3A"
MUTED = "#607472"
GREEN = "#0F766E"
PALE = "#ECFDF5"
STATUS = {"meets": ("已找到证据", "#047857"),
          "developing": ("下一步练习", "#9A5B13"),
          "insufficient": ("等待补充证据", "#536471")}
WIDTH = 1080
PADDING = 58


def clean(value):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "", str(value))


def font(size):
    candidates = [
        Path("C:/Windows/Fonts/msyh.ttc"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf"),
        Path("/usr/share/fonts/truetype/noto/NotoSansSC-Regular.ttf"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return ImageFont.truetype(str(candidate), size)
    raise OSError("A Chinese text font is required")


def wrap(text, face, width):
    lines = []
    for paragraph in clean(text).splitlines() or [""]:
        line = ""
        for char in paragraph:
            if line and face.getlength(line + char) > width:
                lines.append(line)
                line = char
            else:
                line += char
        lines.append(line)
    return lines


def layout(payload):
    """Return a shared SVG/PNG drawing list; no embedded images or executable markup."""
    commands = []
    y = 56
    faces = {}
    def text(value, size=26, fill=INK, x=PADDING, width=WIDTH-2*PADDING, gap=12):
        nonlocal y
        if size not in faces:
            faces[size] = font(size)
        face = faces[size]
        for line in wrap(value, face, width):
            commands.append(("text", x, y, line, size, fill))
            y += int(size * 1.55)
        y += gap
    text("科学探究 · 成长反馈卡", 38, GREEN, gap=22)
    text(payload["title"], 32, gap=10)
    text("对象：" + payload["studentAlias"] + "    教师已确认 · 不作考试评分", 22, MUTED)
    text(payload["summary"], 26, gap=24)
    for result in sorted(payload["results"], key=lambda row: row["criterionIndex"]):
        criterion = payload["criteria"][result["criterionIndex"]]
        start = y
        commands.append(("rect-placeholder", len(commands), start))
        y += 22
        text(criterion["dimension"], 29, GREEN, x=PADDING+24, width=WIDTH-2*PADDING-48, gap=6)
        status, colour = STATUS[result["status"]]
        text(status, 22, colour, x=PADDING+24, width=WIDTH-2*PADDING-48, gap=8)
        quote = result.get("evidenceQuote") or "这张记录目前没有足够的可辨认证据，请补充观察或重新拍照。"
        text("记录证据：" + quote, 24, x=PADDING+24, width=WIDTH-2*PADDING-48)
        if result.get("location") and result.get("imageIndex"):
            text(f"证据位置：照片 {result['imageIndex']} · {result['location']}", 20, MUTED,
                 x=PADDING+24, width=WIDTH-2*PADDING-48, gap=6)
        text("下一步：" + result["suggestion"], 24, x=PADDING+24, width=WIDTH-2*PADDING-48, gap=18)
        height = y - start
        placeholder = next(i for i in range(len(commands)-1, -1, -1) if commands[i][0] == "rect-placeholder")
        commands[placeholder] = ("rect", PADDING, start, WIDTH-2*PADDING, height, "#F2F8F5")
        y += 24
    text("接下来，可以这样做", 30, GREEN)
    for index, step in enumerate(payload["nextSteps"], 1):
        text(f"{index}. {step}", 24, gap=8)
    y += 15
    if payload.get("school"):
        text(payload["school"], 22, GREEN, gap=6)
    confirmed = payload.get("confirmedAt", "")
    stamp = datetime.fromisoformat(confirmed.replace("Z", "+00:00")) if confirmed else None
    if stamp is not None and stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    date = stamp.astimezone(timezone(timedelta(hours=8))).date().isoformat() if stamp else ""
    text(f"教师确认：{date} · 诊断版本 v{payload['revision']}", 20, MUTED, gap=5)
    text("依据本次照片及本课量表形成；证据不足表示需要补充记录，不代表学生能力不足。", 20, MUTED)
    return commands, y + 38, faces


def render_feedback(payload, format):
    commands, height, faces = layout(payload)
    if format == "svg":
        parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img">',
                 "<title>教师确认的科学探究成长反馈卡</title>",
                 f'<rect width="{WIDTH}" height="{height}" fill="#FFFFFF"/>',
                 f'<rect width="{WIDTH}" height="12" fill="{GREEN}"/>']
        for command in commands:
            if command[0] == "rect":
                _, x, y, width, h, fill = command
                parts.append(f'<rect x="{x}" y="{y}" width="{width}" height="{h}" rx="12" fill="{fill}"/>')
            else:
                _, x, y, value, size, fill = command
                parts.append(f'<text x="{x}" y="{y+size}" font-family="Microsoft YaHei,Noto Sans CJK SC,sans-serif" font-size="{size}" fill="{fill}">{escape(clean(value))}</text>')
        parts.append("</svg>")
        return "".join(parts).encode("utf-8")
    image = Image.new("RGB", (WIDTH, height), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, WIDTH, 12), fill=GREEN)
    for command in commands:
        if command[0] == "rect":
            _, x, y, width, h, fill = command
            draw.rounded_rectangle((x, y, x+width, y+h), radius=12, fill=fill)
        else:
            _, x, y, value, size, fill = command
            draw.text((x, y), clean(value), font=faces[size], fill=fill, anchor="lt")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()
