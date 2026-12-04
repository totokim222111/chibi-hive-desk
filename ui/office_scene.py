"""Paint the projected office floor and its movable-depth props."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QPen, QPolygonF, QRadialGradient

from ui.chibi_actor import ASSETS, draw_documents, draw_sprite, transparent_sprite
from ui.office_sim import COFFEE, DESKS, INBOX, PLANT

WIDTH, HEIGHT = 646, 392
BACK, FRONT = 115, 357
PROPS = (
    *((y, "desk", (x - .028, y - .025), 78, 55) for x, y in DESKS),
    (INBOX[1], "inbox", INBOX, 86, 53),
    (PLANT[1], "plant", PLANT, 54, 82),
    (COFFEE[1], "coffee", COFFEE, 55, 65),
)


def floor_point(x, y):
    return QPointF(WIDTH / 2 + (x - .5) * (470 + 135 * y), BACK + (FRONT - BACK) * y)


def polygon(painter, points, fill, stroke=None):
    painter.setPen(QPen(QColor(stroke), 1) if stroke else Qt.PenStyle.NoPen)
    painter.setBrush(QColor(fill))
    painter.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))


def round_box(painter, rect, fill, radius=4, stroke=None):
    painter.setPen(QPen(QColor(stroke), 1) if stroke else Qt.PenStyle.NoPen)
    painter.setBrush(QColor(fill))
    painter.drawRoundedRect(rect, radius, radius)


def soft_shadow(painter, foot, rx, ry, alpha=80):
    painter.save()
    painter.translate(foot)
    painter.scale(1, ry / rx)
    gradient = QRadialGradient(QPointF(), rx)
    gradient.setColorAt(0, QColor(40, 47, 35, alpha))
    gradient.setColorAt(.53, QColor(40, 47, 35, alpha // 2))
    gradient.setColorAt(1, QColor(40, 47, 35, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gradient)
    painter.drawEllipse(QPointF(), rx, rx)
    painter.restore()


def _floor_outline(drop=0):
    path = QPainterPath()
    path.moveTo(100, BACK + drop)
    path.lineTo(WIDTH - 100, BACK + drop)
    path.quadTo(WIDTH - 84, BACK + drop, WIDTH - 76, BACK + 16 + drop)
    path.lineTo(WIDTH - 17, FRONT + drop)
    path.quadTo(WIDTH - 12, FRONT + 14 + drop, WIDTH - 30, FRONT + 14 + drop)
    path.lineTo(30, FRONT + 14 + drop)
    path.quadTo(12, FRONT + 14 + drop, 17, FRONT + drop)
    path.lineTo(76, BACK + 16 + drop)
    path.quadTo(84, BACK + drop, 100, BACK + drop)
    path.closeSubpath()
    return path


def paint_floor(painter):
    soft_shadow(painter, QPointF(WIDTH / 2, 367), WIDTH / 2 - 5, 25, 133)
    painter.setPen(QPen(QColor("#a19578"), 1))
    painter.setBrush(QColor(151, 139, 108, 235))
    painter.drawPath(_floor_outline(10))
    path = _floor_outline()
    glaze = QLinearGradient(0, BACK, 0, FRONT)
    glaze.setColorAt(0, QColor(221, 223, 197, 246))
    glaze.setColorAt(.52, QColor(197, 204, 173, 247))
    glaze.setColorAt(1, QColor(179, 194, 160, 245))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(glaze)
    painter.drawPath(path)
    painter.save()
    painter.setClipPath(path)
    for row in range(1, 11):
        y = BACK + (FRONT - BACK + 26) * (row / 10.0) ** 1.32
        last_y = BACK + (FRONT - BACK + 26) * ((row - 1) / 10.0) ** 1.32
        painter.setPen(QColor(82, 96, 67, 36))
        painter.drawLine(QPointF(16, y), QPointF(WIDTH - 16, y))
        painter.setPen(QColor(255, 250, 225, 63))
        painter.drawLine(QPointF(16, y + 1), QPointF(WIDTH - 16, y + 1))
        painter.setPen(QColor(98, 106, 77, 25))
        for seam in range(7):
            x = 45 + seam * 100 + (0, 27, 52, 84)[row % 4]
            painter.drawLine(QPointF(x, y), QPointF(x + 2, last_y))
    painter.restore()
    painter.setPen(QPen(QColor(255, 250, 223, 183), 1.4))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path)

    # The woven runner leaves room to cross the floor in front of the desks.
    rug = [(205, 289), (486, 289), (504, 350), (187, 350)]
    polygon(painter, [(x, y + 2) for x, y in rug], "#95a489")
    polygon(painter, rug, "#a7b49b", "#c6ceb2")
    for y in (294, 297, 342, 345):
        infill = (350 - y) * .3 + 6
        painter.setPen(QColor(229, 231, 205, 126 if y in (294, 345) else 68))
        painter.drawLine(QPointF(187 + infill, y), QPointF(504 - infill, y))
    painter.setPen(QColor(227, 228, 195, 170))
    for x in range(193, 503, 5):
        painter.drawLine(QPointF(x, 350), QPointF(x - .5, 353))


def _desk(painter):
    round_box(painter, QRectF(-39, -25, 8, 25), "#8f6750", 2)
    round_box(painter, QRectF(30, -26, 8, 26), "#8f6750", 2)
    polygon(painter, [(-45, -28), (45, -28), (43, -20), (-44, -20)], "#a4795c", "#936953")
    polygon(painter, [(-35, -38), (35, -38), (46, -28), (-46, -28)], "#ecce9f", "#cba57b")
    round_box(painter, QRectF(-16, -51, 27, 17), "#435951", 2, "#a4b997")
    round_box(painter, QRectF(-13, -48, 21, 11), "#83a38b", 1)
    round_box(painter, QRectF(-21, -35, 35, 3), "#627969", 1)
    draw_documents(painter, 26, -32, .60)
    painter.setPen(QColor(255, 240, 198, 170))
    painter.drawLine(QPointF(-43, -28), QPointF(43, -28))


def _inbox(painter):
    polygon(painter, [(-32, -10), (31, -10), (25, -2), (-26, -2)], "#886347")
    polygon(painter, [(-30, -36), (28, -36), (37, -15), (-37, -15)], "#c18d59", "#775741")
    polygon(painter, [(-26, -32), (24, -32), (29, -19), (-29, -19)], "#755d4b")
    draw_documents(painter, -5, -25, 1.75)
    polygon(painter, [(-37, -15), (37, -15), (31, -7), (-32, -7)], "#d6a476", "#9a6e4d")
    round_box(painter, QRectF(-9, -14, 16, 4), "#f1deb0", 1)


def _plant(painter):
    polygon(painter, [(-15, -24), (15, -24), (11, 0), (-10, 0)], "#ba866d", "#976550")
    round_box(painter, QRectF(-17, -28, 34, 7), "#d6a68a", 2)
    painter.setPen(QPen(QColor("#51755a"), 2))
    for x, y, angle, color in [(-14, -49, -42, "#7d9f6b"), (10, -58, 31, "#8fa774"),
                               (-8, -63, -26, "#668e67"), (18, -39, 55, "#5a835f")]:
        painter.setPen(QPen(QColor("#51755a"), 2))
        painter.drawLine(QPointF(0, -26), QPointF(x, y))
        painter.save()
        painter.translate(x, y)
        painter.rotate(angle)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        painter.drawEllipse(QRectF(-6, -14, 12, 22))
        painter.restore()


def _coffee(painter):
    round_box(painter, QRectF(-24, -39, 48, 39), "#997858", 3)
    round_box(painter, QRectF(-21, -29, 42, 22), "#af8a62", 2)
    round_box(painter, QRectF(-27, -42, 54, 8), "#dfbb85", 2)
    round_box(painter, QRectF(-18, -62, 22, 23), "#506860", 4)
    round_box(painter, QRectF(-14, -56, 14, 5), "#a5b596", 1)
    round_box(painter, QRectF(9, -52, 11, 12), "#fff0cc", 2)
    painter.setPen(QPen(QColor("#ffedc4"), 2))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawArc(QRectF(16, -50, 8, 7), -90 * 16, 180 * 16)


VECTOR_PROPS = {"desk": _desk, "inbox": _inbox, "plant": _plant, "coffee": _coffee}


class OfficeProps:
    def __init__(self):
        self.images = {name: transparent_sprite(ASSETS / "props" / f"office_{name}.png") for name in VECTOR_PROPS}

    def paint(self, painter, prop):
        _, kind, position, width, height = prop
        foot = floor_point(*position)
        scale = .88 + position[1] * .22
        soft_shadow(painter, foot, width * .48 * scale, 10 * scale, 127)
        target = QRectF(foot.x() - width * scale / 2, foot.y() - height * scale, width * scale, height * scale)
        if not draw_sprite(painter, self.images[kind], target):
            painter.save()
            painter.translate(foot)
            fallback_scale = scale * .84 if kind == "desk" else scale
            painter.scale(fallback_scale, fallback_scale)
            VECTOR_PROPS[kind](painter)
            painter.restore()
