"""Electrical paths and projection label clearance for the reusable circuits."""
from collections import defaultdict

import pytest

from backend.skill_runtime.diagram_presets import build_preset
from backend.skill_runtime.ppt_master import THEMES
from backend.skill_runtime.teaching_diagram import render_teaching_diagram


def paths(preset, battery, components, opened=()):
    diagram, _ = build_preset(preset)
    segments = [(a, b) for mark in diagram.marks if mark.kind == "line" and mark.color == "ink"
                for a, b in zip(mark.points, mark.points[1:])]
    points = {p for segment in segments for p in segment}
    graph = defaultdict(list)

    def connect(a, b, name=""):
        graph[a].append((b, name))
        graph[b].append((a, name))

    # Split the bus at each physical junction before finding source-return paths.
    for a, b in segments:
        on_segment = sorted(p for p in points
                            if min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
                            and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])
                            and (b[0] - a[0]) * (p[1] - a[1]) == (b[1] - a[1]) * (p[0] - a[0]))
        for left, right in zip(on_segment, on_segment[1:]):
            connect(left, right)
    for name, (a, b) in components.items():
        if name not in opened:
            connect(a, b, name)

    result = []

    def walk(node, visited, crossed):
        if node == battery[1]:
            result.append(frozenset(crossed))
            return
        for neighbour, name in graph[node]:
            if neighbour not in visited:
                walk(neighbour, visited | {neighbour}, crossed + ([name] if name else []))

    walk(battery[0], {battery[0]}, [])
    return result


def test_series_has_exactly_one_lamp_path_and_no_switch_or_battery_bypass():
    components = {"S": ((230, 230), (330, 230)),
                  "L1": ((450, 230), (550, 230)), "L2": ((680, 230), (780, 230))}
    args = ("circuit-series-two-lamps", ((425, 750), (510, 750)), components)
    assert paths(*args) == [frozenset({"S", "L1", "L2"})]
    assert paths(*args, opened={"S"}) == []
    assert paths(*args, opened={"L1"}) == []


def test_parallel_main_switch_controls_both_and_branch_switch_only_l1():
    components = {"S": ((280, 800), (380, 800)), "S1": ((300, 230), (400, 230)),
                  "L1": ((600, 230), (700, 230)), "L2": ((600, 490), (700, 490))}
    args = ("circuit-parallel-two-lamps", ((560, 800), (645, 800)), components)
    assert set(paths(*args)) == {frozenset({"S", "S1", "L1"}), frozenset({"S", "L2"})}
    assert paths(*args, opened={"S"}) == []
    assert paths(*args, opened={"S1"}) == [frozenset({"S", "L2"})]
    assert paths(*args, opened={"L2"}) == [frozenset({"S", "S1", "L1"})]


def intersects(segment, rect):
    x1, y1, x2, y2 = segment
    left, top, width, height = rect
    # A small clearance is required, not merely lack of exact intersection.
    left, top, right, bottom = left - 2, top - 2, left + width + 2, top + height + 2
    low, high = 0, 1
    dx, dy = x2 - x1, y2 - y1
    for p, q in ((-dx, x1 - left), (dx, right - x1), (-dy, y1 - top), (dy, bottom - y1)):
        if p == 0:
            if q < 0:
                return False
        elif p < 0:
            low = max(low, q / p)
        else:
            high = min(high, q / p)
    return low <= high


@pytest.mark.parametrize("preset", ["circuit-series-two-lamps", "circuit-parallel-two-lamps"])
@pytest.mark.parametrize("width", [696, 1112])
def test_circuit_labels_never_cover_wires_or_component_strokes(preset, width):
    diagram, _ = build_preset(preset)
    strokes, labels = [], []

    def line(x1, y1, x2, y2, *args, **kwargs):
        strokes.append((x1, y1, x2, y2))
        return ""

    def rect(x, y, w, h, *args, **kwargs):
        labels.append((x, y, w, h))
        return ""

    render_teaching_diagram(diagram, THEMES["science"], lambda *a, **kw: "", line, rect,
                            frame=(0, 0, width, 344))
    assert len(labels) == len(diagram.labels)
    assert not [(stroke, label) for stroke in strokes for label in labels if intersects(stroke, label)]
