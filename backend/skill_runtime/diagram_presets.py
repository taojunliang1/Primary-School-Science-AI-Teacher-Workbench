"""Editable, sourced science diagrams for common classroom investigations."""

from math import sqrt

from .teaching_diagram import TeachingDiagram


def oval(x, y, w, h, fill="soft", stroke="primary"):
    return {"kind": "ellipse", "box": [x, y, w, h], "fill": fill, "stroke": stroke}


def box(x, y, w, h, fill="soft", stroke="none"):
    return {"kind": "rect", "box": [x, y, w, h], "fill": fill, "stroke": stroke}


def line(*points, color="primary", weight=3):
    return {"kind": "line", "points": list(points), "color": color, "weight": weight}


def label(text, x, y, width=170, target=None):
    entry = {"text": text, "x": x, "y": y, "width": width}
    if target is not None:
        entry["target"] = target
    return entry


def silkworm_body():
    body = [oval(180, 316, 668, 290), oval(106, 353, 109, 220, "surface")]
    for x in (231, 277, 323, 369, 415, 461, 507, 553, 599, 645, 691, 737):
        reach = round(144 * sqrt(1 - ((x - 514) / 334) ** 2))
        body.append(line((x, 461 - reach), (x + 4, 463), (x, 461 + reach), color="secondary", weight=1))
    for x in (221, 265, 309):
        body.append(line((x, 576), (x - 7, 659), (x + 8, 670), weight=3))
    for x in (437, 483, 529, 575, 787):
        body.append(oval(x, 568, 30, 102, "soft"))
    # One thoracic and eight abdominal spiracles, centered within their
    # segments rather than on the segment divider lines.
    for center_x in (222, 346, 392, 438, 484, 530, 576, 622, 668):
        body.append(oval(center_x - 4, 476, 8, 18, "accent", "none"))
    body += [oval(144, 420, 12, 26, "ink", "none"),
             line((138, 507), (146, 522), (158, 525), weight=2)]
    labels = [
        label("头", 40, 80, 130, (160, 390)),
        label("胸", 210, 80, 135, (267, 405)),
        label("腹", 440, 80, 160, (539, 376)),
        # This leader enters the same abdominal segment as its target.
        label("气门", 610, 80, 180, (668, 485)),
        label("三对胸足", 126, 780, 190, (258, 659)),
        label("四对腹足", 410, 780, 205, (544, 635)),
        label("尾足", 746, 780, 150, (802, 635)),
    ]
    return body, labels


def silkworm_cycle():
    marks = [oval(x, y, 19, 52, "accent", "none")
             for x, y in [(70, 327), (93, 318), (116, 341), (81, 392), (105, 400)]]
    marks += [oval(298, 350, 122, 105), oval(281, 371, 26, 66, "surface"),
              oval(567, 289, 88, 239, "tint", "accent"), oval(584, 313, 53, 187, "soft", "none"),
              oval(801, 300, 65, 170), oval(875, 300, 65, 170), oval(855, 346, 26, 158, "primary"),
              line((866, 346), (848, 312)), line((870, 346), (892, 312))]
    for x in (315, 336, 357, 378, 399):
        marks.append(line((x, 363), (x, 447), color="secondary", weight=1))
    for start, end in ((165, 267), (436, 536), (669, 777)):
        marks += [line((start, 409), (end, 409), color="accent"),
                  line((end - 13, 384), (end, 409), (end - 13, 434), color="accent")]
    marks += [line((877, 625), (877, 817), (100, 817), (100, 625), color="secondary", weight=2),
              line((90, 650), (100, 625), (110, 650), color="secondary", weight=2)]
    return marks, [label("卵", 40, 139, 120), label("幼虫", 284, 139, 130),
                   label("蛹（茧内）", 536, 139, 152), label("成虫（蚕蛾）", 775, 139, 185),
                   label("产卵，开始下一代", 380, 777, 240)]


def silkworm_egg():
    marks = [oval(224, 270, 542, 465, "soft", "secondary"),
             line((280, 500), (710, 500), color="soft", weight=1)]
    for x, y in [(343, 370), (428, 342), (511, 399), (584, 348),
                 (314, 503), (402, 483), (493, 521), (560, 482), (633, 514)]:
        marks.append(oval(x, y, 33, 68, "sun", "accent"))
    return marks, [label("蚕卵", 396, 88, 182, (531, 425))]


def silkworm_larva():
    marks, _ = silkworm_body()
    return marks, [label("蚕幼虫", 387, 84, 208, (459, 315)),
                   label("观察体节和足", 387, 787, 208, (519, 570))]


def silkworm_pupa():
    marks = [
        oval(218, 206, 568, 596, "tint", "accent"),
        oval(254, 238, 495, 525, "surface", "secondary"),
        oval(389, 311, 230, 380, "soft"),
        oval(409, 311, 190, 110, "primary"),
    ]
    marks += [line((x, 479), (x, 610), color="muted", weight=1) for x in (447, 482, 517, 552)]
    return marks, [label("茧壳", 75, 40, 175, (339, 273)),
                   label("茧中的蛹", 690, 54, 204, (582, 440))]


def silkworm_moth():
    marks = [
        oval(233, 240, 248, 374, "soft"), oval(514, 240, 248, 374, "soft"),
        oval(276, 388, 208, 269, "surface"), oval(510, 388, 208, 269, "surface"),
        oval(450, 308, 99, 381, "tint"), oval(457, 260, 85, 104, "primary"),
        line((485, 275), (453, 207), (408, 161)), line((513, 275), (547, 207), (593, 161)),
    ]
    return marks, [label("翅", 146, 743, 153, (348, 485)),
                   label("触角", 685, 100, 165, (548, 200))]


def air_cup():
    marks = [box(63, 408, 874, 345), line((63, 408), (937, 408), color="secondary"),
             line((498, 227), (498, 750), color="secondary", weight=1),
             box(175, 262, 152, 389, "surface"),
             line((146, 657), (176, 251), (326, 251), (355, 657)),
             line((149, 654), (353, 654), color="secondary", weight=2),
             box(197, 277, 107, 71, "sun"),
             line((591, 638), (699, 245), (839, 408), (714, 745)),
             line((598, 635), (711, 744), color="secondary", weight=2),
             line((618, 408), (839, 408), color="secondary", weight=2),
             box(740, 412, 55, 52, "sun")]
    for x, y, width in ((580, 571, 13), (553, 502, 18), (586, 464, 11)):
        marks.append(oval(x, y, width, width * 3, "surface", "secondary"))
    return marks, [label("直着压入", 116, 54, 238), label("倾斜杯口", 642, 54, 207),
                   label("空气留在杯内", 125, 812, 225, (250, 464)),
                   label("气泡逸出，水进入", 604, 812, 294, (585, 573))]


def water_cycle():
    marks = [box(442, 688, 493, 152),
             oval(302, 242, 135, 153), oval(378, 187, 119, 202), oval(457, 237, 122, 152),
             line((68, 765), (186, 480), (302, 733), (419, 616), (521, 704), color="muted", weight=4),
             line((758, 665), (814, 489), (774, 333), (620, 319), color="accent"),
             line((633, 298), (620, 319), (633, 346), color="accent"),
             line((365, 418), (340, 623), color="secondary"),
             line((330, 594), (340, 623), (355, 599), color="secondary"),
             line((408, 418), (383, 623), color="secondary"),
             line((373, 594), (383, 623), (398, 599), color="secondary"),
             line((291, 676), (393, 753), (516, 770), color="secondary"),
             line((503, 743), (516, 770), (502, 793), color="secondary")]
    return marks, [label("凝结成云", 348, 40, 214, (435, 255)),
                   label("降水", 64, 291, 170, (350, 485)),
                   label("地表径流", 40, 817, 206, (360, 733)),
                   label("蒸发", 790, 175, 145, (789, 443)),
                   label("地表水", 684, 852, 188, (751, 769))]


def insect_body():
    marks = [
        # Wings (forewings & hindwings attached to thorax)
        oval(240, 185, 310, 115, "surface", "secondary"),
        oval(265, 255, 275, 105, "surface", "secondary"),
        oval(240, 560, 310, 115, "surface", "secondary"),
        oval(265, 505, 275, 105, "surface", "secondary"),
        line((280, 240), (510, 240), color="muted", weight=1),
        line((280, 615), (510, 615), color="muted", weight=1),
        # Head, Thorax, Segmented Abdomen
        oval(135, 375, 115, 120, "soft", "primary"),
        oval(245, 355, 185, 160, "tint", "primary"),
        oval(425, 392, 435, 86, "soft", "primary"),
        # Compound eyes & antennae
        oval(142, 380, 42, 46, "sun", "accent"),
        oval(142, 444, 42, 46, "sun", "accent"),
        line((140, 405), (92, 365), color="ink", weight=2),
        line((140, 465), (92, 505), color="ink", weight=2),
        # 3 pairs of thoracic legs
        line((280, 365), (245, 295), (215, 275), color="primary", weight=3),
        line((335, 358), (330, 285), (305, 260), color="primary", weight=3),
        line((390, 365), (425, 295), (455, 275), color="primary", weight=3),
        line((280, 505), (245, 575), (215, 595), color="primary", weight=3),
        line((335, 512), (330, 585), (305, 610), color="primary", weight=3),
        line((390, 505), (425, 575), (455, 595), color="primary", weight=3),
    ]
    for seg_x in (495, 560, 625, 690, 755, 810):
        marks.append(line((seg_x, 396), (seg_x, 474), color="secondary", weight=2))
    labels = [
        label("头部（触角+复眼）", 25, 65, 235, (165, 395)),
        label("胸部（运动中心）", 300, 55, 220, (335, 370)),
        label("两对翅", 565, 65, 150, (430, 235)),
        label("腹部（细长分节）", 740, 120, 225, (660, 415)),
        label("1对复眼与口器", 25, 785, 215, (158, 468)),
        label("三对足（均生于胸）", 310, 800, 250, (330, 585)),
    ]
    return marks, labels


def insect_incomplete_cycle():
    marks = [
        box(75, 480, 220, 200, "soft", "secondary"),
        oval(140, 535, 34, 48, "sun", "accent"),
        oval(188, 550, 34, 48, "sun", "accent"),
        box(365, 450, 250, 230, "soft", "secondary"),
        oval(435, 525, 115, 76, "tint", "primary"),
        line((445, 525), (420, 495), color="primary", weight=2),
        line((485, 601), (470, 642), color="primary", weight=2),
        oval(725, 345, 195, 76, "soft", "primary"),
        oval(740, 265, 150, 75, "surface", "secondary"),
        oval(740, 425, 150, 75, "surface", "secondary"),
        line((305, 565), (355, 565), color="accent", weight=4),
        line((340, 548), (355, 565), (340, 582), color="accent", weight=3),
        line((625, 535), (710, 425), color="accent", weight=4),
        line((692, 428), (710, 425), (708, 446), color="accent", weight=3),
        line((815, 250), (815, 150), (185, 150), (185, 465), color="secondary", weight=2),
        line((173, 445), (185, 465), (197, 445), color="secondary", weight=2),
    ]
    labels = [
        label("① 卵（产于水草/水中）", 55, 735, 265, (175, 565)),
        label("② 稚虫/若虫（多次蜕皮）", 355, 735, 285, (490, 565)),
        label("③ 成虫（羽化展翅）", 690, 560, 250, (815, 385)),
        label("不完全变态：无蛹期，成虫产卵循环", 295, 45, 390, (500, 150)),
    ]
    return marks, labels


def circuit_simple():
    marks = [
        # Wire loop
        line((180, 260), (180, 680), (820, 680), (820, 260), color="secondary", weight=4),
        line((180, 260), (410, 260), color="secondary", weight=4),
        line((575, 260), (820, 260), color="secondary", weight=4),
        # Switch blade
        oval(410, 246, 24, 28, "surface", "primary"),
        oval(560, 246, 24, 28, "surface", "primary"),
        line((430, 255), (552, 205), color="accent", weight=4),
        # Battery cell (bottom)
        box(410, 628, 175, 104, "tint", "primary"),
        box(585, 652, 22, 56, "accent", "primary"),
        # Light bulb (right)
        oval(755, 365, 130, 150, "sun", "accent"),
        box(790, 510, 60, 58, "soft", "primary"),
        line((805, 510), (805, 435), (835, 435), (835, 510), color="ink", weight=2),
    ]
    labels = [
        label("开关（控制通断）", 385, 72, 225, (495, 225)),
        label("导线（形成闭合回路）", 45, 430, 255, (180, 470)),
        label("小灯泡（两个连接点+灯丝）", 645, 115, 305, (820, 415)),
        label("电池（正极+与负极-电源）", 365, 795, 295, (500, 680)),
    ]
    return marks, labels


def _circuit_lamp(x, y):
    # The 1000-unit canvas is displayed approximately twice as wide as high in
    # a diagram+explanation slide. These proportions make a round lamp symbol.
    return [oval(x - 50, y - 100, 100, 200, "surface", "primary"),
            line((x - 35, y - 70), (x + 35, y + 70), weight=3),
            line((x - 35, y + 70), (x + 35, y - 70), weight=3)]


def _circuit_switch(x, y):
    # Leads stop at the two terminals: no invisible wire bypasses the open blade.
    return [oval(x - 5, y - 10, 10, 20, "surface", "primary"),
            oval(x + 95, y - 10, 10, 20, "surface", "primary"),
            line((x, y), (x + 85, y - 70), color="accent", weight=3)]


def _circuit_battery(x, y):
    # Two cells: long plate (+) at left, short plate (-) at right. There is no
    # conductor behind either cell; only the internal inter-cell link is drawn.
    return [line((x, y - 60), (x, y + 60), weight=4),
            line((x + 25, y - 35), (x + 25, y + 35), weight=4),
            line((x + 60, y - 60), (x + 60, y + 60), weight=4),
            line((x + 85, y - 35), (x + 85, y + 35), weight=4),
            line((x + 25, y), (x + 60, y), color="ink", weight=3)]


def circuit_series_two_lamps():
    """One path through S, L1 and L2; S is open for safe pre-connection reading."""
    marks = [
        line((425, 750), (150, 750), (150, 230), (230, 230), color="ink"),
        line((330, 230), (450, 230), color="ink"),
        line((550, 230), (680, 230), color="ink"),
        line((780, 230), (850, 230), (850, 750), (510, 750), color="ink"),
        *_circuit_switch(230, 230), *_circuit_lamp(500, 230),
        *_circuit_lamp(730, 230), *_circuit_battery(425, 750),
    ]
    return marks, [label("S（断开）", 170, 20, 230),
                   label("L1", 450, 400, 120), label("L2", 680, 400, 120),
                   label("低压电池组（+ 左 / − 右）", 285, 880, 460)]


def circuit_parallel_two_lamps():
    """Two lamp branches share the supply; S controls both and S1 only L1."""
    marks = [
        line((150, 230), (150, 800), (280, 800), color="ink"),
        line((380, 800), (560, 800), color="ink"),
        line((645, 800), (850, 800), (850, 230), color="ink"),
        line((150, 230), (300, 230), color="ink"),
        line((400, 230), (600, 230), color="ink"),
        line((700, 230), (850, 230), color="ink"),
        line((150, 490), (600, 490), color="ink"),
        line((700, 490), (850, 490), color="ink"),
        *_circuit_switch(280, 800), *_circuit_switch(300, 230),
        *_circuit_lamp(650, 230), *_circuit_lamp(650, 490),
        *_circuit_battery(560, 800),
        oval(145, 480, 10, 20, "ink", "none"),
        oval(845, 480, 10, 20, "ink", "none"),
    ]
    return marks, [label("S1（断开）", 250, 20, 250),
                   label("L1", 600, 20, 120), label("L2", 600, 615, 120),
                   label("S（断开）", 200, 880, 230),
                   label("低压电池组（+ 左 / − 右）", 480, 880, 460)]


def states_of_matter():
    marks = [
        box(75, 360, 220, 210, "soft", "primary"),
        oval(135, 425, 42, 42, "surface", "primary"),
        oval(185, 425, 42, 42, "surface", "primary"),
        oval(160, 475, 42, 42, "surface", "primary"),
        box(390, 360, 220, 210, "tint", "secondary"),
        line((415, 475), (585, 475), color="secondary", weight=3),
        oval(465, 505, 36, 36, "surface", "secondary"),
        oval(520, 515, 36, 36, "surface", "secondary"),
        oval(705, 355, 225, 215, "surface", "accent"),
        oval(755, 405, 28, 28, "sun", "accent"),
        oval(845, 435, 28, 28, "sun", "accent"),
        oval(785, 495, 28, 28, "sun", "accent"),
        # Heating arrows (top)
        line((305, 415), (380, 415), color="accent", weight=4),
        line((365, 398), (380, 415), (365, 432), color="accent", weight=3),
        line((620, 415), (695, 415), color="accent", weight=4),
        line((680, 398), (695, 415), (680, 432), color="accent", weight=3),
        # Cooling arrows (bottom)
        line((695, 515), (620, 515), color="secondary", weight=4),
        line((635, 498), (620, 515), (635, 532), color="secondary", weight=3),
        line((380, 515), (305, 515), color="secondary", weight=4),
        line((320, 498), (305, 515), (320, 532), color="secondary", weight=3),
    ]
    labels = [
        label("固态（冰：固定形状）", 55, 215, 255, (185, 360)),
        label("液态（水：可流动定体积）", 360, 105, 285, (500, 360)),
        label("气态（水蒸气：充满空间）", 675, 215, 285, (815, 355)),
        label("受热吸热：融化 → 蒸发/沸腾", 160, 680, 315, (342, 415)),
        label("遇冷放热：凝结 → 凝固结冰", 535, 680, 315, (655, 515)),
    ]
    return marks, labels


def plant_organs():
    marks = [
        line((120, 690), (880, 690), color="muted", weight=3),
        # Roots
        line((500, 690), (500, 860), color="ink", weight=4),
        line((500, 735), (420, 815), color="ink", weight=2),
        line((500, 755), (585, 830), color="ink", weight=2),
        line((500, 795), (445, 865), color="ink", weight=2),
        # Stem
        box(486, 285, 28, 405, "primary", "primary"),
        # Leaves
        oval(330, 455, 160, 82, "soft", "primary"),
        oval(510, 395, 160, 82, "soft", "primary"),
        # Flower & Fruit
        oval(455, 175, 90, 95, "sun", "accent"),
        oval(535, 295, 62, 68, "tint", "accent"),
    ]
    labels = [
        label("花与果实（繁殖器官）", 585, 95, 255, (505, 215)),
        label("叶（光合作用与蒸腾）", 665, 365, 255, (615, 435)),
        label("茎（支撑与双向运输）", 125, 325, 255, (495, 375)),
        label("根（固定植株与吸水肥）", 595, 765, 275, (535, 785)),
    ]
    return marks, labels


def lever_balance():
    marks = [
        line((100, 680), (900, 680), color="muted", weight=2),
        # Fulcrum
        oval(465, 555, 70, 125, "primary", "primary"),
        # Beam
        line((160, 555), (840, 555), color="ink", weight=5),
        # Resistance weight (left)
        box(205, 435, 110, 118, "tint", "accent"),
        # Effort force arrow (right)
        line((780, 355), (780, 540), color="secondary", weight=4),
        line((764, 515), (780, 540), (796, 515), color="secondary", weight=3),
    ]
    labels = [
        label("阻力点（重物作用处）", 95, 265, 255, (260, 495)),
        label("支点（杠杆绕着转动的点）", 365, 745, 285, (500, 615)),
        label("用力点（施加动力处）", 655, 225, 255, (780, 450)),
    ]
    return marks, labels


def optics_light():
    marks = [
        box(120, 500, 760, 260, "soft", "secondary"),
        line((120, 500), (880, 500), color="primary", weight=3),
        line((500, 180), (500, 760), color="muted", weight=2),
        oval(195, 215, 46, 46, "sun", "accent"),
        # Incident ray
        line((235, 255), (500, 500), color="accent", weight=4),
        # Reflected ray
        line((500, 500), (765, 255), color="secondary", weight=3),
        # Refracted ray (bent closer to normal in water)
        line((500, 500), (645, 740), color="primary", weight=4),
    ]
    labels = [
        label("入射光（沿直线传播）", 65, 95, 250, (355, 365)),
        label("法线（垂直界面参考线）", 385, 55, 265, (500, 225)),
        label("反射光（反射角=入射角）", 680, 115, 275, (655, 355)),
        label("折射光（斜射入水发生偏折）", 635, 790, 305, (595, 655)),
    ]
    return marks, labels


def magnet_poles():
    marks = [
        box(210, 405, 290, 130, "accent", "primary"),
        box(500, 405, 290, 130, "secondary", "primary"),
        oval(240, 255, 520, 140, "none", "muted"),
        oval(240, 545, 520, 140, "none", "muted"),
        line((485, 255), (515, 255), color="primary", weight=3),
        line((500, 243), (515, 255), (500, 267), color="primary", weight=2),
        line((485, 685), (515, 685), color="primary", weight=3),
        line((500, 673), (515, 685), (500, 697), color="primary", weight=2),
    ]
    labels = [
        label("N极（北极·磁性最强端）", 95, 125, 275, (285, 455)),
        label("S极（南极·磁性最强端）", 635, 125, 275, (715, 455)),
        label("中间区域磁性最弱", 375, 765, 245, (500, 535)),
    ]
    return marks, labels


_SILKWORM_LIFECYCLE_SOURCE = "https://www.mdpi.com/2227-9717/9/10/1730"
_CURRICULUM_2022_SOURCE = "义务教育科学课程标准（2022年版）教学图解规范"
_CIRCUIT_SOURCE = "本项目自绘电路符号示意；仅使用匹配的低压电池组，接线和通电须经教师检查"
PRESETS = {
    "silkworm-body": (silkworm_body, "https://pmc.ncbi.nlm.nih.gov/articles/PMC5436023/"),
    "silkworm-cycle": (silkworm_cycle, _SILKWORM_LIFECYCLE_SOURCE),
    "silkworm-egg": (silkworm_egg, _SILKWORM_LIFECYCLE_SOURCE),
    "silkworm-larva": (silkworm_larva, _SILKWORM_LIFECYCLE_SOURCE),
    "silkworm-pupa": (silkworm_pupa, _SILKWORM_LIFECYCLE_SOURCE),
    "silkworm-moth": (silkworm_moth, _SILKWORM_LIFECYCLE_SOURCE),
    "air-cup": (air_cup, "https://teachersinstitute.yale.edu/curriculum/units/2016/4/16.04.08/5"),
    "water-cycle": (water_cycle, "https://www.usgs.gov/water-science-school/water-cycle-diagrams"),
    "insect-body": (insect_body, _CURRICULUM_2022_SOURCE),
    "insect-incomplete-cycle": (insect_incomplete_cycle, _CURRICULUM_2022_SOURCE),
    "circuit-simple": (circuit_simple, _CURRICULUM_2022_SOURCE),
    "circuit-series-two-lamps": (circuit_series_two_lamps, _CIRCUIT_SOURCE),
    "circuit-parallel-two-lamps": (circuit_parallel_two_lamps, _CIRCUIT_SOURCE),
    "states-of-matter": (states_of_matter, _CURRICULUM_2022_SOURCE),
    "plant-organs": (plant_organs, _CURRICULUM_2022_SOURCE),
    "lever-balance": (lever_balance, _CURRICULUM_2022_SOURCE),
    "optics-light": (optics_light, _CURRICULUM_2022_SOURCE),
    "magnet-poles": (magnet_poles, _CURRICULUM_2022_SOURCE),
}


def build_preset(name: str):
    build, source = PRESETS[name]
    marks, labels = build()
    return TeachingDiagram.model_validate({"marks": marks, "labels": labels}), source
