"""Validate and render editable instructional diagram geometry."""

from math import ceil
from typing import Annotated, Any, Literal
from unicodedata import east_asian_width

from pydantic import BaseModel, Field, StringConstraints, model_validator

Coordinate = Annotated[int, Field(ge=0, le=1000, strict=True)]
Point = tuple[Coordinate, Coordinate]
Color = Literal["primary", "secondary", "accent", "sun", "ink", "muted", "soft", "surface", "tint"]
VALID_COLORS = {"primary", "secondary", "accent", "sun", "ink", "muted", "soft", "surface", "tint"}


class DiagramLine(BaseModel):
    kind: Literal["line"]
    points: Annotated[list[Point], Field(min_length=2, max_length=24)]
    color: Color = "primary"
    weight: Annotated[int, Field(ge=1, le=8, strict=True)] = 2


class DiagramShape(BaseModel):
    kind: Literal["ellipse", "rect"]
    box: tuple[Coordinate, Coordinate, Coordinate, Coordinate]
    fill: Color | Literal["none"] = "soft"
    stroke: Color | Literal["none"] = "primary"

    @model_validator(mode="after")
    def check_bounds(self):
        x, y, width, height = self.box
        if not width or not height or x + width > 1000 or y + height > 1000:
            raise ValueError("图形超出画布")
        return self


class DiagramLabel(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=28)]
    x: Coordinate
    y: Coordinate
    width: Annotated[int, Field(ge=80, le=560, strict=True)] = 170
    target: Point | None = None


class TeachingDiagram(BaseModel):
    marks: Annotated[list[Annotated[DiagramLine | DiagramShape, Field(discriminator="kind")]],
                     Field(min_length=1, max_length=64)]
    labels: Annotated[list[DiagramLabel], Field(min_length=1, max_length=12)]

    @model_validator(mode="after")
    def check_labels(self):
        boxes = []
        for label in self.labels:
            x, y, right, bottom = label.x, label.y, label.x + label.width, label.y + 96
            if right > 1000 or bottom > 1000:
                raise ValueError("说明标签超出画布")
            if any(x < r and right > l and y < b and bottom > t for l, t, r, b in boxes):
                raise ValueError("说明标签互相重叠")
            boxes.append((x, y, right, bottom))
        return self


def _clamp_coord(val: Any, low: int = 0, high: int = 1000, default: int = 100) -> int:
    try:
        num = int(round(float(val)))
    except (TypeError, ValueError, OverflowError):
        return default
    return max(low, min(high, num))


def sanitize_diagram(raw: Any) -> Any:
    """Coerce float/out-of-bounds LLM coordinates into valid canvas geometry without altering already-valid diagrams."""
    if not isinstance(raw, dict):
        return raw
    raw_marks = raw.get("marks")
    raw_labels = raw.get("labels")
    if not isinstance(raw_marks, list) or not isinstance(raw_labels, list):
        return raw

    # Geometry coercion must not turn an incomplete scientific diagram into a
    # successful export by dropping marks, endpoints, or annotation text.
    if not 1 <= len(raw_marks) <= 64 or not 1 <= len(raw_labels) <= 12:
        return raw
    clean_marks: list[dict[str, Any]] = []
    for item in raw_marks:
        if not isinstance(item, dict):
            return raw
        kind = str(item.get("kind") or "").strip().lower()
        if kind in {"circle", "oval"}:
            kind = "ellipse"
        elif kind in {"rectangle", "box"}:
            kind = "rect"
        if kind == "line":
            pts = item.get("points")
            if not isinstance(pts, list) or not 2 <= len(pts) <= 24:
                return raw
            clean_pts = []
            for pt in pts:
                if isinstance(pt, (list, tuple)) and len(pt) >= 2:
                    clean_pts.append((_clamp_coord(pt[0]), _clamp_coord(pt[1])))
                else:
                    return raw
            if all(p == clean_pts[0] for p in clean_pts[1:]):
                x0, y0 = clean_pts[0]
                clean_pts[1] = (x0 + 20 if x0 <= 980 else x0 - 20, y0)
            color = item.get("color", "primary")
            if not isinstance(color, str) or color not in VALID_COLORS:
                color = "primary"
            weight = _clamp_coord(item.get("weight", 2), 1, 8, 2)
            clean_marks.append({"kind": "line", "points": clean_pts, "color": color, "weight": weight})
        elif kind in {"ellipse", "rect"}:
            box = item.get("box")
            if not isinstance(box, (list, tuple)) or len(box) < 4:
                return raw
            x = _clamp_coord(box[0], 0, 960, 100)
            y = _clamp_coord(box[1], 0, 960, 100)
            w = _clamp_coord(box[2], 12, 1000 - x, 120)
            h = _clamp_coord(box[3], 12, 1000 - y, 80)
            fill = item.get("fill", "soft")
            if not isinstance(fill, str) or (fill not in VALID_COLORS and fill != "none"):
                fill = "soft"
            stroke = item.get("stroke", "primary")
            if not isinstance(stroke, str) or (stroke not in VALID_COLORS and stroke != "none"):
                stroke = "primary"
            clean_marks.append({"kind": kind, "box": (x, y, w, h), "fill": fill, "stroke": stroke})
        else:
            return raw

    clean_labels: list[dict[str, Any]] = []
    for entry in raw_labels:
        if not isinstance(entry, dict):
            return raw
        text = str(entry.get("text") or "").strip()
        if not 1 <= len(text) <= 28:
            return raw
        x = _clamp_coord(entry.get("x", 80), 0, 920, 80)
        y = _clamp_coord(entry.get("y", 80), 0, 900, 80)
        width = _clamp_coord(entry.get("width", 170), 80, 560, 170)
        target = entry.get("target")
        clean_target = None
        if isinstance(target, (list, tuple)) and len(target) >= 2:
            clean_target = [_clamp_coord(target[0]), _clamp_coord(target[1])]
        label_dict: dict[str, Any] = {"text": text, "x": x, "y": y, "width": width}
        if clean_target is not None:
            label_dict["target"] = clean_target
        clean_labels.append(label_dict)

    if not clean_marks or not clean_labels:
        return raw
    candidate = fit_labels({"marks": clean_marks, "labels": clean_labels})
    return candidate


def fit_labels(raw):
    """Reposition crowded labels while retaining their scientific anchor points."""
    if not isinstance(raw, dict) or not isinstance(raw.get("labels"), list):
        return raw
    if not 1 <= len(raw["labels"]) <= 12:
        return raw
    packed = []
    bounds = []
    for entry in raw["labels"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("text"), str):
            return raw
        x, y, width = entry.get("x"), entry.get("y"), entry.get("width", 170)
        if any(type(value) is not int for value in (x, y, width)):
            return raw
        text = entry["text"].strip()
        if not 1 <= len(text) <= 28:
            return raw
        units = sum(17 if east_asian_width(char) in {"W", "F", "A"} else 12 for char in text)
        width = min(560, max(width, 80, ceil((units + 16) / 1.08)))
        x = min(max(x, 0), 1000 - width)
        y = min(max(y, 0), 904)
        positions = sorted(
            ((left, top) for left in sorted({x, 1000 - width, *range(0, 1001 - width, 25)})
             for top in sorted({y, 904, *range(0, 905, 32)})),
            key=lambda pos: abs(pos[0] - x) + abs(pos[1] - y) * 2,
        )
        for left, top in positions:
            right, bottom = left + width, top + 96
            if not any(left < r and right > l and top < b and bottom > t for l, t, r, b in bounds):
                bounds.append((left, top, right, bottom))
                packed.append({**entry, "x": left, "y": top, "width": width})
                break
        else:
            return raw
    return {**raw, "labels": packed}


def render_teaching_diagram(diagram, theme, text, line, rect, *,
                            frame=(88, 184, 1104, 380), show_labels=True):
    left, top, width, height = frame
    if show_labels:
        # Diagram pages with supporting copy use a narrower frame than full-page
        # diagrams. Pack labels for that actual width, keeping every anchor.
        raw = diagram.model_dump(mode="json")
        for entry in raw["labels"]:
            units = sum(17 if east_asian_width(char) in {"W", "F", "A"} else 12
                        for char in entry["text"])
            entry["width"] = min(560, max(entry["width"], ceil((units + 20) * 1000 / width)))
        try:
            diagram = TeachingDiagram.model_validate(fit_labels(raw))
        except ValueError as exc:
            raise ValueError("图解标签过密；请精简标签或改用独立的全宽图解页") from exc

    def point(x, y):
        return round(left + width * x / 1000), round(top + height * y / 1000)

    parts = []
    for mark in diagram.marks:
        if isinstance(mark, DiagramLine):
            for start, end in zip(mark.points, mark.points[1:]):
                if start != end:
                    parts.append(line(*point(*start), *point(*end), theme[mark.color], mark.weight))
            continue
        x, y, w, h = mark.box
        px, py = point(x, y)
        right, bottom = point(x + w, y + h)
        fill = theme.get(mark.fill, "none")
        stroke = theme.get(mark.stroke, "none")
        if mark.kind == "ellipse":
            tag = f'<ellipse cx="{(px + right) / 2}" cy="{(py + bottom) / 2}" rx="{(right-px)/2}" ry="{(bottom-py)/2}"'
        else:
            tag = f'<rect x="{px}" y="{py}" width="{right-px}" height="{bottom-py}" rx="8"'
        parts.append(f'{tag} fill="{fill}" stroke="{stroke}" stroke-width="2"/>')

    if not show_labels:
        return "".join(parts)

    for label in diagram.labels:
        x, y = point(label.x, label.y)
        box_width = round(width * label.width / 1000)
        if label.target:
            target_x, target_y = point(*label.target)
            anchor_y = y + (36 if target_y > y + 18 else 0)
            parts.append(line(x + box_width // 2, anchor_y,
                              target_x, target_y, theme["secondary"], 1.8))
            parts.append(
                f'<ellipse cx="{target_x}" cy="{target_y}" rx="4" ry="4" fill="{theme["accent"]}" stroke="none"/>'
            )
        parts.append(rect(x, y, box_width, 36, theme["surface"], 6))
        parts.append(
            f'<rect x="{x}" y="{y}" width="{box_width}" height="36" rx="6" fill="none" stroke="{theme["soft"]}" stroke-width="1.5"/>'
        )
        parts.append(text(label.text, x + 4, y + 2, box_width - 8, 34, 21, theme["primary"],
                          bold=True, minimum=15, align="middle"))
    return "".join(parts)
