"""Small cel-painted office props and analytic effects. No image assets."""

from math import pi, sin

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainterPath, QPen, QPolygonF

INK = QColor("#564033")
CREAM, WHITE, GOLD, ORANGE = "#ffedcc", "#fff8e7", "#ffd26d", "#ed9c60"
RED, PINK, MINT, LEAF = "#eb7762", "#f2a9ae", "#9edac6", "#a7cd75"
BLUE, NAVY, BROWN, LILAC = "#9acde5", "#58728b", "#aa7954", "#c5aad8"
MAX_PARTICLES = 5


def style(p, fill, stroke=INK, width=1.35):
    p.setPen(QPen(QColor(stroke), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                  Qt.PenJoinStyle.RoundJoin) if stroke else Qt.PenStyle.NoPen)
    p.setBrush(QColor(fill) if fill else Qt.BrushStyle.NoBrush)


def box(p, x, y, w, h, fill, radius=2, stroke=INK):
    style(p, fill, stroke)
    p.drawRoundedRect(QRectF(x, y, w, h), radius, radius)


def oval(p, x, y, w, h, fill, stroke=INK):
    style(p, fill, stroke)
    p.drawEllipse(QRectF(x, y, w, h))


def poly(p, fill, *points, stroke=INK):
    style(p, fill, stroke)
    p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))


def line(p, *points, color=INK, width=1.35):
    style(p, None, color, width)
    p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))


def curve(p, start, control1, control2, end, color=INK, width=1.35):
    style(p, None, color, width)
    path = QPainterPath(QPointF(*start))
    path.cubicTo(QPointF(*control1), QPointF(*control2), QPointF(*end))
    p.drawPath(path)


def text(p, label, bounds, pixels=7, color=INK):
    font = QFont("Segoe UI")
    font.setPixelSize(pixels)
    font.setBold(True)
    p.setFont(font)
    p.setPen(QColor(color))
    p.drawText(QRectF(*bounds), Qt.AlignmentFlag.AlignCenter, label)


def diamond(p, x, y, size, fill):
    poly(p, fill, (x - size, y), (x - size * .24, y - size * .24), (x, y - size),
         (x + size * .24, y - size * .24), (x + size, y), (x + size * .24, y + size * .24),
         (x, y + size), (x - size * .24, y + size * .24), stroke=None)


def rubber_duck(p, t, u, phase):
    oval(p, -13, -2, 23, 13, GOLD)
    oval(p, -5, -11, 15, 14, "#ffe38a")
    poly(p, ORANGE, (8, -5), (15, -3), (13, 0), (8, 0))
    oval(p, 3, -7, 2.2, 2.2, INK, None)
    curve(p, (-9, 3), (-8, 8), (-2, 8), (1, 4), ORANGE)


def fire_extinguisher(p, t, u, phase):
    box(p, -8, -6, 16, 20, RED, 4)
    box(p, -6, 0, 12, 6, CREAM, 1)
    line(p, (-4, -7), (-4, -10), (6, -10), (9, -12), width=2)
    curve(p, (5, -9), (15, -12), (17, -7), (17, -3))
    line(p, (16, -4), (20, -3), width=2.5)


def laptop_fire(p, t, u, phase):
    box(p, -13, -8, 24, 15, NAVY, 2)
    poly(p, LILAC, (-14, 6), (12, 6), (16, 11), (-17, 11))
    poly(p, RED, (-7, 2), (-9, -5), (-3, -3), (-1, -16 + sin(t * 12) * 2),
         (4, -8), (5, -12), (10, -3), (8, 3))
    poly(p, GOLD, (-2, 2), (0, -5), (4, -1), (5, 2), stroke=None)


def sheet(p, x=0, y=0, shade=WHITE):
    box(p, x - 6, y - 8, 12, 16, shade, 1)
    line(p, (x - 3, y - 3), (x + 3, y - 3), color=BROWN)
    line(p, (x - 3, y), (x + 2, y), color=BROWN)


def paper_burst(p, t, u, phase):
    if phase == 1:
        return
    p.rotate(-12 + 5 * sin(t * 7))
    sheet(p, -3, 2, CREAM)
    sheet(p, 3, 0)


def paper_plane(p, t, u, phase):
    poly(p, WHITE, (-15, -7), (16, -4), (-4, 9), (-4, 2))
    poly(p, BLUE, (-4, 2), (16, -4), (-1, 5), (-4, 9))


def lgtm_stamp(p, t, u, phase):
    p.translate(0, -8 * max(0, 1 - u * 4) if phase > 0 else 0)
    box(p, -12, 3, 24, 8, RED, 2)
    box(p, -4, -5, 8, 8, BROWN, 1)
    box(p, -8, -11, 16, 7, GOLD, 4)
    text(p, "LGTM", (-12, 3, 24, 8), 6)


def bug_net(p, t, u, phase):
    p.rotate(-19 + 18 * sin(t * 8) if phase == 1 else -24)
    line(p, (0, 4), (0, 16), width=3)
    poly(p, "#c8e7cf", (-11, -10), (11, -10), (5, 7), (-5, 7))
    for x in (-7, -2, 3, 8):
        line(p, (x, -8), (-x * .48, 5), color="#85ab91", width=.75)
    oval(p, -11, -14, 22, 8, MINT)


def flying_bug(p, t, u, phase):
    flap = 3 + abs(sin(t * 35)) * 6
    oval(p, -11, -flap, 9, flap + 3, WHITE)
    oval(p, 2, -flap, 9, flap + 3, WHITE)
    oval(p, -7, -4, 14, 12, LEAF)
    line(p, (0, -4), (0, 6), color="#73994b")
    for x in (-4, 3):
        oval(p, x, 0, 2, 2, INK, None)
    line(p, (-4, -3), (-6, -7), (-8, -7))
    line(p, (4, -3), (6, -7), (8, -7))


def usb_plug(p, t, u, phase):
    box(p, 15, -7, 7, 14, NAVY, 2)
    line(p, (17, -3), (17, 3), color=CREAM, width=1.8)
    p.save()
    p.rotate((0, 180, 0, 0)[min(phase, 3)] + sin(u * pi) * (23 if phase < 2 else 0))
    p.translate(-8 + 5 * sin(pi * u) if phase < 2 else 2 * min(1, u * 3), 0)
    box(p, 2, -4, 12, 8, WHITE, 1)
    box(p, -9, -6, 13, 12, BLUE, 2)
    line(p, (-10, 0), (-16, 0), width=2)
    line(p, (8, -2), (8, 2))
    line(p, (11, -2), (11, 2))
    p.restore()
    if phase < 2 and u > .32:
        line(p, (11, -9), (15, -13), color=RED, width=1.4)
        line(p, (11, -13), (15, -9), color=RED, width=1.4)


def bsod_mini(p, t, u, phase):
    box(p, -14, -10, 28, 20, NAVY, 3)
    box(p, -11, -7, 22, 13, "#69a6e3", 2)
    text(p, ":(", (-10, -8, 20, 13), 9, WHITE)
    line(p, (-5, 12), (5, 12), width=2)


def espresso_shot(p, t, u, phase):
    oval(p, -13, 7, 26, 6, CREAM)
    oval(p, 5, -3, 8, 8, GOLD)
    box(p, -9, -4, 18, 13, WHITE, 4)
    oval(p, -8, -6, 16, 5, BROWN)
    for x in (-4, 3):
        curve(p, (x, -7), (x - 4, -10), (x + 5, -13), (x + sin(t * 7) * 2, -16), CREAM)


def coffee_iv(p, t, u, phase):
    line(p, (8, -14), (8, 13), (2, 13), (14, 13), width=2)
    line(p, (8, -14), (-4, -14), (-4, -10))
    box(p, -12, -10, 15, 18, CREAM, 3)
    box(p, -10, -1, 11, 7, BROWN, 1, None)
    curve(p, (-4, 8), (-6, 19), (4, 15), (3, 9))
    oval(p, 1, 7 + (t * 7) % 5, 3, 3, GOLD, None)


def cup_noodle(p, t, u, phase):
    poly(p, RED, (-12, -5), (12, -5), (8, 13), (-8, 13))
    oval(p, -12, -9, 24, 8, CREAM)
    line(p, (-8, 3), (7, 3), color=GOLD, width=2)
    for x in (2, 6):
        line(p, (x - 4, -2), (x + 7, -16 + 2 * sin(t * 6)), color=BROWN)


def gear_wrench(p, t, u, phase):
    p.rotate(-33 + sin(t * 9) * 28)
    poly(p, BLUE, (-3, 14), (-3, -1), (-7, -6), (-6, -12), (-4, -12),
         (-2, -7), (2, -7), (4, -12), (7, -11), (7, -5), (3, 0), (3, 14))
    oval(p, -1, 9, 2, 2, WHITE, None)


def server_rack(p, t, u, phase):
    box(p, -12, -13, 24, 27, NAVY, 3)
    for i in range(3):
        y = -10 + 7 * i
        box(p, -9, y, 18, 5, BLUE, 1)
        oval(p, 4, y + 1, 3, 3, LEAF if (int(t * 5) + i) % 3 else GOLD, None)
        line(p, (-6, y + 2.5), (-1, y + 2.5), color=NAVY)


def broom_sweep(p, t, u, phase):
    p.rotate(21 + 25 * sin(t * 9))
    line(p, (0, -17), (0, 5), color=BROWN, width=3)
    poly(p, GOLD, (-4, 3), (4, 3), (9, 14), (-9, 14))
    for x in (-4, 0, 4):
        line(p, (x * .5, 7), (x, 13), color=BROWN)


def sticky_notes(p, t, u, phase):
    for x, y, rotation, shade in ((-12, -8, -12, GOLD), (2, -8, 9, MINT), (-4, 2, -5, PINK)):
        p.save()
        p.translate(x, y + sin(t * 7 + x) * 1.1)
        p.rotate(rotation)
        box(p, 0, 0, 13, 12, shade, 1)
        line(p, (2, 4), (9, 4), width=1)
        p.restore()


def megaphone(p, t, u, phase):
    box(p, -4, 1, 5, 11, BROWN, 1)
    poly(p, RED, (-13, -4), (-5, -5), (11, -11), (11, 7), (-5, 1), (-13, 1))
    oval(p, 7, -11, 7, 18, CREAM)
    reach = sin(t * 15) * 2
    for y in (-6, 3):
        line(p, (16, y), (20 + reach, y - 2), color=GOLD)


def trophy_confetti(p, t, u, phase):
    oval(p, -15, -8, 13, 12, GOLD)
    oval(p, 2, -8, 13, 12, GOLD)
    box(p, -7, -10, 14, 16, GOLD, 5)
    box(p, -10, -12, 20, 5, "#ffe693", 2)
    box(p, -2, 6, 4, 6, GOLD, 1)
    box(p, -8, 10, 16, 4, BROWN, 1)
    diamond(p, 0, -2, 4, WHITE)


def battery_low(p, t, u, phase):
    box(p, 12, -3, 4, 6, NAVY, 1)
    box(p, -14, -8, 27, 16, CREAM, 3)
    if int(t * 7) % 2 == 0 or phase == 2:
        box(p, -11, -5, 4 if phase < 2 else 21 * u, 10, RED if phase < 2 else LEAF, 1, None)
    text(p, "1%" if phase < 2 else "+", (-6, -7, 17, 14), 8)


def argon_rocket(p, t, u, phase):
    p.rotate(25)
    if phase == 1:
        p.translate(0, -8 * sin(pi * u))
    poly(p, RED, (-6, 4), (-10, 13), (-4, 11), (4, 11), (10, 13), (6, 4))
    poly(p, CREAM, (-6, 7), (-5, -6), (0, -15), (5, -6), (6, 7), (3, 11), (-3, 11))
    oval(p, -3, -5, 6, 6, BLUE)
    poly(p, GOLD, (-3, 12), (0, 19 + sin(t * 19) * 3), (3, 12), stroke=None)


def apology_sweat(p, t, u, phase):
    line(p, (0, 4), (0, 14), color=BROWN, width=2)
    box(p, -15, -10, 30, 16, CREAM, 2)
    text(p, "미안", (-14, -10, 28, 15), 9)
    poly(p, BLUE, (14, -13), (12, -8), (15, -6), (18, -9))


def umbrella_rain(p, t, u, phase):
    curve(p, (2, -7), (2, 16), (0, 17), (-5, 12), INK, 2)
    poly(p, LILAC, (-16, 0), (-13, -7), (-6, -12), (2, -14), (11, -9), (16, 0),
         (7, -2), (0, 1), (-8, -2))
    line(p, (-7, -3), (-4, -10), (2, -14), (7, -3), color="#8f71a1")
    for i in range(3):
        y = (t * 18 + i * 5) % 18 - 10
        x = 19 + i * 3
        line(p, (x, y), (x - 2, y + 3), color=BLUE, width=1.1)


def whiteboard_chart(p, t, u, phase):
    line(p, (-9, 8), (-12, 14), color=BROWN, width=2)
    line(p, (9, 8), (12, 14), color=BROWN, width=2)
    box(p, -16, -11, 32, 21, CREAM, 2)
    line(p, (-11, 4), (-11, -6), (-11, 4), (12, 4), color=BROWN, width=1)
    tip = -7 + 18 * min(1, u * 2)
    line(p, (-8, 1), (-3, -2), (1, 0), (tip, -5), color="#54997c", width=2)
    oval(p, tip - 1, -6, 3, 3, RED, None)


def parcel_box(p, t, u, phase):
    box(p, -12, -5, 24, 17, ORANGE, 2)
    opening = 5 * sin(pi * u) if phase else 0
    poly(p, CREAM, (-12, -5), (-8, -9 - opening), (8, -9 - opening), (12, -5))
    box(p, -3, -4, 6, 10, GOLD, 0, None)
    line(p, (5, 8), (9, 8), color=BROWN)


def mini_fan(p, t, u, phase):
    line(p, (0, 4), (0, 13), (-8, 13), (8, 13), color=NAVY, width=2)
    oval(p, -12, -14, 24, 24, BLUE)
    p.rotate(t * 440)
    for _ in range(3):
        oval(p, -2, -10, 6, 11, WHITE)
        p.rotate(120)
    oval(p, -2, -2, 4, 4, NAVY)


def glasses_polish(p, t, u, phase):
    oval(p, -14, -5, 12, 11, BLUE)
    oval(p, 2, -5, 12, 11, BLUE)
    line(p, (-2, -1), (2, -1))
    x = sin(t * 9) * 10
    poly(p, CREAM, (x - 5, 3), (x + 3, 1), (x + 7, 9), (x - 2, 11))
    diamond(p, -x, -8, 3, WHITE)


def donut_snack(p, t, u, phase):
    oval(p, -12, -11, 24, 22, ORANGE)
    oval(p, -11, -10, 22, 18, PINK)
    oval(p, -4, -4, 8, 7, BROWN)
    for i, (x, y) in enumerate(((-8, -2), (-4, -7), (5, -6), (7, 4), (-6, 4))):
        line(p, (x, y), (x + 2, y - 1 + i % 2), color=WHITE if i % 2 else BLUE)
    if phase == 2 and u > .3:
        diamond(p, 12, -7, 3, GOLD)


def bungeoppang(p, t, u, phase):
    poly(p, ORANGE, (-5, -3), (-15, -9), (-14, 8), (-6, 4))
    oval(p, -9, -8, 22, 16, GOLD)
    oval(p, 7, -3, 2, 2, INK, None)
    for x in (-5, -1, 3):
        curve(p, (x, -3), (x + 3, -1), (x + 3, 1), (x, 3), BROWN, 1)


def rps_hand(p, t, u, phase):
    kind = (2 if phase == 3 else 1) if phase and u > .48 else 0
    box(p, -6, -3, 12, 14, CREAM, 4)
    if kind:
        for i in range(2 if kind == 1 else 4):
            x = -6 + 4 * i
            box(p, x, -12 + i % 2, 4, 12, CREAM, 2)
    else:
        for x in (-6, -2, 2):
            box(p, x, -6, 4, 6, CREAM, 1.5)
    oval(p, 2, 1, 8, 6, CREAM)


def high_five(p, t, u, phase):
    p.rotate(-33)
    rps_hand(p, t, 1, 3)


def paper_cup_phone(p, t, u, phase):
    p.rotate(-27)
    poly(p, CREAM, (-11, -8), (9, -8), (6, 8), (-7, 8))
    oval(p, -11, -12, 20, 7, PINK)
    line(p, (-6, 3), (6, 3), color=RED)
    curve(p, (0, 8), (4, 15), (9, 14), (15, 15))


def stretch_yoga(p, t, u, phase):
    box(p, -17, 7, 28, 5, MINT, 2)
    oval(p, 7, 6, 9, 7, LEAF)
    line(p, (2, 7), (2, 12), color=CREAM)
    reach = 5 * sin(pi * u)
    curve(p, (-12, 4), (-10, -11 - reach), (8, -11 - reach), (11, 4), GOLD, 2)


def cat_paw(p, t, u, phase):
    p.rotate(-12 + sin(t * 10) * 18)
    oval(p, -11, -5, 22, 16, CREAM)
    oval(p, -5, 0, 10, 7, PINK, None)
    for x, y in ((-9, -6), (-4, -9), (2, -9), (7, -6)):
        oval(p, x, y, 5, 6, CREAM)
        oval(p, x + 1, y + 1, 3, 3, PINK, None)


def bee_friend(p, t, u, phase):
    flap = 3 + abs(sin(t * 38)) * 6
    oval(p, -7, -flap - 3, 8, flap, WHITE)
    oval(p, 0, -flap - 3, 7, flap, BLUE)
    oval(p, -10, -4, 21, 11, GOLD)
    for x in (-5, 0):
        line(p, (x, -3), (x + 1, 6), width=2.5)
    oval(p, 5, -1, 2, 2, INK, None)
    line(p, (6, -4), (9, -7), (11, -7))


def magnifying_clue(p, t, u, phase):
    p.rotate(-17)
    line(p, (3, 3), (11, 13), color=BROWN, width=4)
    oval(p, -12, -12, 21, 20, BLUE)
    oval(p, -9, -9, 15, 14, "#d9f4e6")
    oval(p, -4, -5 + sin(t * 5), 4, 6, "#8dbf9b", None)
    oval(p, 0, -7 + sin(t * 5), 2, 2, "#8dbf9b", None)


def hourglass_wait(p, t, u, phase):
    if phase == 2:
        p.rotate(180 * min(1, u * 2.8))
    poly(p, WHITE, (-9, -11), (9, -11), (7, -5), (2, 0), (7, 5), (9, 11),
         (-9, 11), (-7, 5), (-2, 0), (-7, -5))
    poly(p, GOLD, (-6, 9), (0, 3 + 4 * (1 - u)), (6, 9), stroke=None)
    oval(p, -1, (t * 13) % 7, 2, 2, GOLD, None)
    for y in (-13, 10):
        box(p, -11, y, 22, 4, BROWN, 1)


def git_branch(p, t, u, phase):
    line(p, (-10, 8), (10, 8), width=2)
    curve(p, (-9, 8), (-3, -10), (4, -13), (10, -8), BROWN, 2)
    for x, y, fill in ((-10, 8, LEAF), (10, 8, MINT), (10, -8, PINK), (0, 8, GOLD)):
        oval(p, x - 3, y - 3, 6, 6, fill)
    diamond(p, -5 + u * 11, -3 - u * 4, 3, WHITE)


def medal_ribbon(p, t, u, phase):
    p.rotate(sin(t * 8) * 10)
    poly(p, RED, (-9, -14), (-2, -14), (5, 0), (0, 4))
    poly(p, BLUE, (2, -14), (9, -14), (0, 4), (-5, 0))
    oval(p, -8, -1, 16, 16, GOLD)
    diamond(p, 0, 7, 5, WHITE)


def music_notes(p, t, u, phase):
    for i, (x, y) in enumerate(((-8, 3), (5, -2), (13, 5))):
        y += 3 * sin(t * 8 + i)
        color = (LILAC, GOLD, MINT)[i]
        oval(p, x - 5, y, 8, 6, color)
        line(p, (x + 2, y + 1), (x + 2, y - 9), (x + 6, y - 7), color=INK, width=1.6)


PROPS = {draw.__name__: draw for draw in (
    rubber_duck, fire_extinguisher, laptop_fire, paper_burst, paper_plane, lgtm_stamp,
    bug_net, flying_bug, usb_plug, bsod_mini, coffee_iv, espresso_shot, cup_noodle,
    gear_wrench, server_rack, broom_sweep, sticky_notes, megaphone, trophy_confetti,
    battery_low, argon_rocket, apology_sweat, umbrella_rain, whiteboard_chart, parcel_box,
    mini_fan, glasses_polish, donut_snack, bungeoppang, rps_hand, high_five, paper_cup_phone,
    stretch_yoga, cat_paw, bee_friend, magnifying_clue, hourglass_wait, git_branch,
    medal_ribbon, music_notes,
)}
EFFECTS = frozenset({"glint", "spark", "trail", "sweat", "foam", "puff", "confetti",
                     "papers", "flight", "stamp", "contact", "string"})


def paint_effect(p, effect, t, u, phase):
    if effect in {"flight", "string", "contact"}:
        return
    if effect == "papers":
        # Scatter once, then collapse the same five papers into a stack.
        spread = min(1, u * 1.35) if phase == 1 else 1 - u
        for i in range(MAX_PARTICLES):
            p.save()
            p.translate((i - 2) * (3 + spread * 10), 12 - spread * (10 + (i % 3) * 7))
            p.rotate(spread * ((i - 2) * 19 + sin(t * 8 + i) * 20))
            p.scale(.69, .69)
            sheet(p, shade=WHITE if i % 2 else CREAM)
            p.restore()
        return
    if effect == "stamp" and u > .23:
        box(p, -13, 8, 26, 11, CREAM, 2, RED)
        text(p, "LGTM", (-12, 8, 24, 10), 7, RED)
    count = MAX_PARTICLES if effect in {"confetti", "foam", "spark"} else 3
    for i in range(count):
        travel = (t * (2 if effect == "foam" else 1.4) + i / count) % 1
        side = -1 if i % 2 else 1
        p.save()
        p.setOpacity((1 - travel) * .93)
        if effect == "foam":
            oval(p, 13 + 29 * travel, -5 + (i - 2) * travel * 5, 5 + travel * 6,
                 5 + travel * 6, WHITE, BLUE)
        elif effect in {"puff", "sweat", "trail"}:
            oval(p, side * (12 + travel * 10), 5 - travel * 23, 3 + travel * 4,
                 3 + travel * 5, BLUE if effect == "sweat" else CREAM, None)
        elif effect == "confetti":
            x = (i - 2) * (8 + travel * 5)
            p.translate(x, -11 - 21 * sin(pi * travel))
            p.rotate(i * 37 + travel * 160)
            box(p, -2, -3, 4, 6, (GOLD, BLUE, MINT, RED, LILAC)[i], 1, None)
        else:
            diamond(p, side * (12 + travel * 13), -6 - travel * (14 + i * 3),
                    2.8 + i * .36, GOLD if i % 2 else WHITE)
        p.restore()


def prop_point(foot, body, facing_left):
    distance = body.height() * .47 + 9
    x = foot.x() + (-distance if facing_left else distance)
    return QPointF(x, body.bottom() - body.height() * .29)


def paint_skit(p, agent, foot, body, now, placed, floor_point, width):
    run = agent.skit
    step = run.step
    t, u = (now - run.play_start) * step.speed, run.progress(now)
    point = prop_point(foot, body, agent.facing_left)
    partner = placed.get(run.partner)
    if partner and step.effect in {"flight", "string", "contact"}:
        other, other_foot, other_body = partner
        finish = prop_point(other_foot, other_body, other.facing_left)
        middle = (point + finish) / 2
        if step.effect == "flight":
            travel = min(1, u * 1.2)
            point += (finish - point) * travel
            point.setY(point.y() - sin(pi * travel) * 31)
        elif step.effect == "string":
            curve(p, (point.x(), point.y()), (middle.x(), middle.y() + 15),
                  (middle.x(), middle.y() + 15), (finish.x(), finish.y()), BROWN, 1)
        else:
            point = middle
    point.setX(min(width - 28, max(28, point.x())))
    p.save()
    p.translate(point)
    scale = .94 + .14 * agent.y
    p.scale(scale, scale)
    p.translate(0, 1.7 * sin(t * 8))
    mirror = (step.prop == "fire_extinguisher" and agent.facing_left
              or step.effect == "flight" and partner and finish.x() < foot.x())
    if mirror:
        p.scale(-1, 1)
    phase = 3 if step.prop == "rps_hand" and run.receiver and run.phase == 1 else run.phase
    PROPS[step.prop](p, t, u, phase)
    p.restore()

    p.save()
    p.translate(point)
    if step.effect == "foam" and agent.facing_left:
        p.scale(-1, 1)
    paint_effect(p, step.effect, t, u, run.phase)
    p.restore()

    if step.move == "chase_target" and (step.prop == "bug_net" or run.skit.skit_id in {"bee_patrol", "bee_race"}):
        if not run.receiver:
            target = floor_point(*run.chase_point(now))
            direction = -1 if target.x() < foot.x() else 1
            x = foot.x() + max(54, abs(target.x() - foot.x())) * direction
            x = min(width - 16, max(16, x))
            y = target.y() - 62 - 5 * sin(t * 10)
            heads = [bounds.adjusted(0, 0, 0, -bounds.height() * .4) for _, _, bounds in placed.values()]
            for dy in (0, -14, -28, 14):
                candidate = QRectF(x - 13, y + dy - 8, 26, 16)
                if not any(candidate.intersects(head) for head in heads):
                    y += dy
                    break
            p.save()
            p.translate(x, y)
            draw = bee_friend if "bee" in run.skit.skit_id else flying_bug
            draw(p, t, u, run.phase)
            p.restore()
