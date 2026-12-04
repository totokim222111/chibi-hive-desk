"""Transparent sprites, procedural motion and compact notification badges."""

from math import cos, pi, sin
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QMovie, QPainter, QPen, QPixmap, QPolygonF, QTransform

from hub.state import CHARACTER_IDS, CHARACTER_NAMES

ASSETS = Path(__file__).resolve().parents[1] / "assets"
CHARACTERS = {
    harness: (CHARACTER_IDS[harness], CHARACTER_NAMES[harness], accent)
    for harness, accent in (("antigravity", "#B9DA83"), ("claude", "#F5AE91"), ("codex", "#94DAD0"))
}
MOTIONS = ("idle", "working", "research", "done", "alert", "sleep", "carry")
GOLD, CORAL = "#FFB800", "#FF4D5E"
INK = "#F4F7EE"
CHARACTER_LINES = {
    "antigravity": {
        "idle": "", "working": "열심히 짜는 중!", "research": "자료 뒤지는 중~",
        "done": "끝났어! 빨리 봐봐!", "alert": "잠깐! 확인해줘!", "sleep": "잠깐만 쉬어야지~",
    },
    "claude": {
        "idle": "", "working": "작업 진행 중입니다.", "research": "근거 검토 중입니다.",
        "done": "작업을 마쳤습니다.", "alert": "승인이 필요합니다.", "sleep": "눈을 조금만…",
    },
    "codex": {
        "idle": "", "working": "작업 진행 중이야.", "research": "코드를 확인 중이야.",
        "done": "완료. 확인했어.", "alert": "지금 확인이 필요해.", "sleep": "대기 중이야.",
    },
}
_WING_PROPS = None


def wing_props():
    global _WING_PROPS
    if _WING_PROPS is None:
        loaded = []
        for name in ("wings_open.png", "wings_down.png"):
            path = ASSETS / "props" / name
            pix = transparent_sprite(path) if path.is_file() else QPixmap()
            loaded.append(pix if not pix.isNull() else None)
        _WING_PROPS = tuple(loaded)
    return _WING_PROPS


def font(pixels, bold=False):
    result = QFont("Malgun Gothic")
    result.setPixelSize(pixels)
    if bold:
        result.setWeight(QFont.Weight.Bold)
    return result


def sprite_bounds(pixmap, target):
    if pixmap.isNull():
        return target
    scale = min(target.width() / pixmap.width(), target.height() / pixmap.height())
    width, height = pixmap.width() * scale, pixmap.height() * scale
    return QRectF(target.center().x() - width / 2, target.bottom() - height, width, height)


def draw_sprite(painter, pixmap, target, facing_left=False):
    if pixmap.isNull():
        return False
    bounds = sprite_bounds(pixmap, target)
    painter.save()
    if facing_left:
        painter.translate(2 * target.center().x(), 0)
        painter.scale(-1, 1)
    painter.drawPixmap(bounds, pixmap, QRectF(pixmap.rect()))
    painter.restore()
    return True


def placeholder(painter, bounds, accent):
    painter.save()
    painter.translate(bounds.center().x() - 29, bounds.bottom() - 62)
    painter.setPen(QPen(QColor("#223029"), 2))
    painter.setBrush(QColor(accent))
    painter.drawRoundedRect(QRectF(14, 34, 30, 26), 10, 10)
    painter.setBrush(QColor("#FFE9CE"))
    painter.drawEllipse(QRectF(3, 9, 52, 39))
    painter.setBrush(QColor(accent))
    painter.drawRoundedRect(QRectF(4, 3, 50, 18), 9, 9)
    painter.setBrush(QColor("#223029"))
    painter.drawEllipse(QRectF(17, 26, 4, 6))
    painter.drawEllipse(QRectF(37, 26, 4, 6))
    painter.drawArc(QRectF(24, 28, 10, 9), 195 * 16, 150 * 16)
    painter.restore()


def alpha_bounds(image, pad_ratio=0.0):
    if image.isNull() or not image.hasAlphaChannel():
        return image.rect()
    alpha = image.convertToFormat(QImage.Format.Format_Alpha8)
    buffer = alpha.constBits()
    stride = alpha.bytesPerLine()
    width, height = alpha.width(), alpha.height()
    x0, y0, x1, y1 = width, height, -1, -1
    for y in range(height):
        row = bytes(buffer[y * stride:y * stride + width])
        content = row.strip(b"\0")
        if content:
            left = len(row) - len(row.lstrip(b"\0"))
            x0, x1 = min(x0, left), max(x1, left + len(content) - 1)
            y0, y1 = min(y0, y), y
    if x1 < x0 or y1 < y0:
        return image.rect()
    pad_x = int((x1 - x0 + 1) * pad_ratio)
    pad_y = int((y1 - y0 + 1) * pad_ratio)
    x0 = max(0, x0 - pad_x)
    y0 = max(0, y0 - pad_y)
    x1 = min(width - 1, x1 + pad_x)
    y1 = min(height - 1, y1 + pad_y)
    return QRectF(x0, y0, x1 - x0 + 1, y1 - y0 + 1).toRect()


def transparent_sprite(path, pad_ratio=0.0):
    image = QImage(str(path))
    if image.isNull():
        return QPixmap()
    # Leave the source untouched. Trim transparent margins for consistent sprite sizing.
    if image.hasAlphaChannel():
        rect = alpha_bounds(image, pad_ratio=pad_ratio)
        image = image.copy(rect)
    return QPixmap.fromImage(image)


def head_center(image, crop):
    """Estimate the crown's horizontal center from several opaque head scanlines."""
    if crop.isEmpty() or not image.hasAlphaChannel():
        return 0.0
    alpha = image.convertToFormat(QImage.Format.Format_Alpha8)
    buffer, stride = alpha.constBits(), alpha.bytesPerLine()
    centers = []
    for part in (.14, .20, .26, .32, .38):
        row = (crop.y() + int(crop.height() * part)) * stride + crop.x()
        pixels = buffer[row:row + crop.width()]
        solid = [column for column, opacity in enumerate(pixels) if opacity > 200]
        if solid:
            # Ignore isolated opaque ornament pixels at either edge.
            margin = len(solid) // 12
            centers.append((solid[margin] + solid[-1 - margin]) / 2)
    return (sum(centers) / len(centers) + .5) / crop.width() - .5 if centers else 0.0


class Sprite:
    def __init__(self, character, parent, repaint_on_frame=True):
        self.root = ASSETS / "characters" / character
        self.parent = parent
        self.movie = None
        self.movie_crops = {}
        self.head_centers = {}
        self.cache = {}
        self.carry_fallback = False
        self.motion = None
        self.repaint_on_frame = repaint_on_frame
        self.cropped_frame = None

    def select(self, motion, animate=True):
        if motion == self.motion:
            return
        self.motion = motion
        self.close()
        self.carry_fallback = False
        animation = self.root / "anim" / f"{motion}.webp"
        if animation.is_file():
            movie = QMovie(str(animation), parent=self.parent)
            if movie.isValid():
                self.movie = movie
                movie.jumpToFrame(0)
                if self.repaint_on_frame:
                    movie.frameChanged.connect(lambda _frame: self.parent.update())
                if animate:
                    movie.start()
                return
            movie.deleteLater()
        if motion not in self.cache:
            candidates = [self.root / "keyframes_rgba" / f"{motion}.png"]
            if motion == "carry":
                candidates.append(self.root / "sheet_crops/side.png")
            candidates.append(self.root / "sheet_crops/front.png")
            for path in candidates:
                if not path.is_file():
                    continue
                pixmap = transparent_sprite(path)
                if not pixmap.isNull():
                    self.cache[motion] = pixmap, motion == "carry" and path.parent.name == "sheet_crops"
                    break
        _, self.carry_fallback = self.cache.get(motion, (None, motion == "carry"))

    def close(self):
        self.cropped_frame = None
        if self.movie:
            self.movie.stop()
            self.movie.deleteLater()
            self.movie = None

    def animate(self, running):
        if self.movie:
            if running and self.movie.state() == QMovie.MovieState.NotRunning:
                self.movie.start()
            elif (running and self.movie.state() == QMovie.MovieState.Paused
                  or not running and self.movie.state() == QMovie.MovieState.Running):
                self.movie.setPaused(not running)

    def pixmap(self):
        if self.movie and not self.movie.currentPixmap().isNull():
            pix = self.movie.currentPixmap()
            key = self.motion, self.movie.currentFrameNumber()
            if self.cropped_frame is None or self.cropped_frame[0] != key:
                if key not in self.movie_crops:
                    self.movie_crops[key] = alpha_bounds(self.movie.currentImage())
                self.cropped_frame = key, pix.copy(self.movie_crops[key])
            return self.cropped_frame[1]
        return self.cache.get(self.motion, (QPixmap(), False))[0]

    def head_offset(self):
        if self.cropped_frame is None:
            return 0.0
        key = self.cropped_frame[0]
        if key not in self.head_centers:
            self.head_centers[key] = head_center(self.movie.currentImage(), self.movie_crops[key])
        return self.head_centers[key]


def draw_wings(painter, center, phase, width=24):
    wings_open, wings_down = wing_props()
    sprite = wings_open if sin(phase) >= 0 else (wings_down or wings_open)
    if sprite and not sprite.isNull():
        painter.save()
        painter.translate(center)
        flap_y = 0.86 + 0.14 * abs(cos(phase))
        painter.scale(1.0, flap_y)
        w = width * 2.0
        h = w * (sprite.height() / max(1, sprite.width()))
        painter.setOpacity(0.88)
        painter.drawPixmap(QRectF(-w / 2, -h * 0.62, w, h), sprite, QRectF(sprite.rect()))
        painter.restore()
        return
    painter.save()
    painter.translate(center)
    painter.setPen(QPen(QColor(221, 251, 230, 180), 0.9))
    painter.setBrush(QColor(200, 246, 222, 106))
    for direction in (-1, 1):
        painter.save()
        painter.scale(direction, 0.68 + 0.32 * cos(phase))
        painter.rotate(-27 + sin(phase) * 12)
        painter.drawEllipse(QRectF(8, -9, width, 15))
        painter.drawEllipse(QRectF(8, 0, width * 0.7, 10))
        painter.restore()
    painter.restore()


def star(painter, x, y, radius, color):
    painter.setBrush(color)
    painter.setPen(Qt.PenStyle.NoPen)
    points = [QPointF(x + cos(i * pi / 4) * radius * (1 if i % 2 == 0 else 0.31),
                      y + sin(i * pi / 4) * radius * (1 if i % 2 == 0 else 0.31)) for i in range(8)]
    painter.drawPolygon(QPolygonF(points))


def draw_documents(painter, x, y, scale=1.0):
    painter.save()
    painter.translate(x, y)
    painter.scale(scale, scale)
    painter.setPen(QPen(QColor("#877355"), 0.8))
    for offset, fill in ((2, "#d5b17c"), (0, "#fff3d7")):
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(QRectF(-8, -5 + offset, 15, 8), 1.4, 1.4)
    painter.drawLine(QPointF(-5, -2), QPointF(2, -2))
    painter.restore()


class SpriteBank:
    """One lazy QMovie per existing character and motion, with no frame cache."""

    def __init__(self, parent):
        self.parent = parent
        self.sources = {}
        self.active = set()

    def sync(self, agents, running):
        speeds = {}
        for agent in agents:
            key = (agent.actor["character"], agent.motion)
            speed = round(100 * agent.skit.step.speed) if agent.skit else 100
            if abs(speed - 100) >= abs(speeds.get(key, 100) - 100):
                speeds[key] = speed
        for key in self.active - speeds.keys():
            self.sources[key].animate(False)
        for key, speed in speeds.items():
            if key not in self.sources:
                self.sources[key] = Sprite(key[0], self.parent, repaint_on_frame=False)
                self.sources[key].select(key[1], animate=False)
            sprite = self.sources[key]
            if sprite.movie and speed != sprite.movie.speed():
                sprite.movie.setSpeed(speed)
            sprite.animate(running)
        self.active = set(speeds)

    def pause(self):
        for key in self.active:
            self.sources[key].animate(False)


class ChibiActor:
    @staticmethod
    def paint(painter, sprite, agent, foot, height, now, wings=False):
        speed = agent.skit.step.speed if agent.skit else 1
        phase = now + agent.slot * .18
        hop_age = now - agent.hop_at
        lift = 12 * sin(pi * hop_age / .65) if 0 <= hop_age < .65 else 0
        if agent.moving:
            lift += abs(sin(phase * speed * (17 if agent.carrying else 11))) * 2.6
        rotation, squeeze = 0, 1
        if agent.skit:
            skit_lift, rotation, squeeze = agent.skit.pose(now)
            lift += skit_lift
        shift = -1 if agent.facing_left else 1
        rect = QRectF(foot.x() - height * .50, foot.y() - height - lift, height, height)
        if wings:
            draw_wings(painter, QPointF(foot.x(), foot.y() - height * .32 - lift), phase * 21, height * .40)
        pixmap = sprite.pixmap()
        transform = QTransform().translate(foot.x(), foot.y()).rotate(rotation).scale(squeeze, 1).translate(-foot.x(), -foot.y())
        painter.save()
        painter.setTransform(transform, True)
        if not draw_sprite(painter, pixmap, rect, agent.facing_left):
            placeholder(painter, rect, CHARACTERS[agent.actor["harness"]][2])
        if sprite.carry_fallback and agent.carrying:
            draw_documents(painter, foot.x() + shift * height * .21, foot.y() - height * .27 - lift)
        painter.restore()
        bounds = sprite_bounds(pixmap, rect)
        head = QPointF(bounds.center().x() + shift * sprite.head_offset() * bounds.width(), bounds.top())
        return transform.mapRect(bounds), transform.map(head)
