"""Desktop widget, office rendering, preferences and session navigation."""

import json
from math import ceil, pi, sin
from pathlib import Path
from time import monotonic

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QActionGroup, QColor, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication, QMenu, QToolTip, QWidget

from hub.detect import HARNESSES, resolve_enabled_harnesses
from hub.state import allocate_office_roster, live_office_session, office_worker_rows, session_order
from ui.chibi_actor import (CHARACTERS, CHARACTER_LINES, CORAL, GOLD, INK, ChibiActor,
                            SpriteBank, draw_documents, font, star)
from ui.office_scene import BACK, HEIGHT, PROPS, WIDTH, OfficeProps, floor_point, paint_floor, round_box, soft_shadow
from ui.office_sim import OfficeSimulation
from ui.session_popover import SessionPopover
from ui.skit_renderer import paint_skit

PREFS = Path(__file__).resolve().parents[1] / "ui_prefs.json"
SCALE = {"s1": 0.34, "s2": 0.55, "s3": 0.76, "s4": 1.0, "s5": 1.22}
SIZE_LABELS = {
    "s1": "1단계 · 초소형 (1/3)",
    "s2": "2단계 · 작게",
    "s3": "3단계 · 약간 작게",
    "s4": "4단계 · 기본",
    "s5": "5단계 · 크게",
}
LEGACY_SIZES = {"small": "s3", "normal": "s4", "large": "s5"}
OPACITY_LEVELS = {
    1.0: "선명하게 (100%)",
    0.78: "약간 투명 (78%)",
    0.55: "반투명 (55% · 기본)",
    0.32: "은은하게 (32%)",
    0.0: "배경 없음 (0%)",
}
HOTKEY_TEXT = "Ctrl+Alt+Shift+C"
THEME_LABELS = {"office": "미니 오피스", "transparent": "투명 데스크"}
FREQUENCIES = {"lively": "활발하게(기본)", "calm": "차분하게"}
LIMITS = {n: f"{n}명" for n in (3, 4, 6, 8, 10)}
HARNESS_LABELS = {"antigravity": "Antigravity", "claude": "Claude Code", "codex": "Codex"}
DEFAULTS = {
    "position": None, "size": "s4", "office_opacity": 0.55,
    "wings": False, "smart_hide": False, "click_through": False,
    "office_theme": "office", "max_chibis": 6, "compact_per_harness": False,
    "harness_mode": "auto", "manual_harnesses": None,
    "skit_frequency": "lively",
}


def load_prefs():
    try:
        raw = json.loads(PREFS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return DEFAULTS.copy()
    if not isinstance(raw, dict):
        return DEFAULTS.copy()
    prefs = DEFAULTS.copy()
    for key in ("wings", "smart_hide", "click_through", "compact_per_harness"):
        if type(raw.get(key)) is bool:
            prefs[key] = raw[key]
    raw_size = raw.get("size")
    if isinstance(raw_size, str):
        mapped = LEGACY_SIZES.get(raw_size, raw_size)
        if mapped in SCALE:
            prefs["size"] = mapped
    raw_opacity = raw.get("office_opacity")
    if isinstance(raw_opacity, (int, float)) and not isinstance(raw_opacity, bool):
        nearest = min(OPACITY_LEVELS, key=lambda v: abs(v - float(raw_opacity)))
        if abs(nearest - float(raw_opacity)) <= 0.05:
            prefs["office_opacity"] = nearest
    for key, choices in (("office_theme", THEME_LABELS), ("harness_mode", ("auto", "manual")),
                         ("skit_frequency", FREQUENCIES)):
        if isinstance(raw.get(key), str) and raw[key] in choices:
            prefs[key] = raw[key]
    if type(raw.get("max_chibis")) is int and raw["max_chibis"] in LIMITS:
        prefs["max_chibis"] = raw["max_chibis"]
    manual = raw.get("manual_harnesses")
    if isinstance(manual, list):
        prefs["manual_harnesses"] = [key for key in HARNESSES if key in manual]
    position = raw.get("position")
    if isinstance(position, list) and len(position) == 2 and all(type(n) is int and abs(n) < 100000 for n in position):
        prefs["position"] = position
    return prefs


def speech_geometry(anchor, width, obstacles):
    """Keep the top edge at head_top - 26, and draw the tip at the head itself."""
    tip = QPointF(anchor.x(), anchor.y())
    top = tip.y() - 26
    if top < 4:
        return None
    for dx in (0, -16, 16, -32, 32, -48, 48, -64, 64, -80, 80):
        left = max(5, min(WIDTH - width - 5, tip.x() - width / 2 + dx))
        rect = QRectF(left, top, width, 21)
        base = min(rect.right() - 8, max(rect.left() + 8, tip.x()))
        if abs(tip.x() - base) > 40 or any(rect.adjusted(-2, -1, 2, 1).intersects(t) for t in obstacles):
            continue
        triangle = QPolygonF([QPointF(base - 4, rect.bottom() - 1),
                              QPointF(base + 4, rect.bottom() - 1), tip])
        tail = QPainterPath()
        tail.addPolygon(triangle)
        tail.closeSubpath()
        if not any(tail.intersects(t) for t in obstacles):
            return rect, triangle
    return None


class StageWidget(QWidget):
    demo_requested = Signal()
    quit_requested = Signal()
    snapshot_changed = Signal(dict)
    click_through_changed = Signal(bool)
    MARGIN = 20

    def __init__(self, state, focus, persistent=True, frozen=False, theme=None, size=None, opacity=None):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.state, self.focus = state, focus
        self.persistent, self.frozen = persistent, frozen
        self.prefs = load_prefs() if persistent else DEFAULTS.copy()
        if theme:
            self.prefs["office_theme"] = theme
        if size in SCALE:
            self.prefs["size"] = size
        if opacity is not None and opacity in OPACITY_LEVELS:
            self.prefs["office_opacity"] = opacity
        self.sim = OfficeSimulation(seed=42 if frozen else None)
        self.sim.calm = self.prefs["skit_frequency"] == "calm"
        self.props = OfficeProps()
        self.sprites = SpriteBank(self)
        self.office_backing = QPixmap()
        self.office_backing_key = None
        self.hit_targets = []
        self.overflow_rect = QRectF()
        self.speech_layout = []
        self.roster = {}
        self.last_snapshot = {}
        self.last_signal = None
        self.now = 0.0 if frozen else monotonic()
        self.engaged = False
        self.setWindowTitle("치비 하이브")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.setFont(font(12))
        self.setStyleSheet("""
            QMenu { background: #222a24; color: #f5f7ef; padding: 5px; }
            QMenu::item { padding: 6px 16px 6px 22px; }
            QMenu::item:selected { background: #3a4c3d; }
            QMenu::separator { height: 1px; background: #435044; margin: 3px 7px; }
            QToolTip { color: #f5f7ef; background: #242c25; border: 0; padding: 4px; }
        """)
        self.popover = SessionPopover(self)
        self.popover.selected.connect(self.focus_session)
        self.popover.worker_selected.connect(self.focus_session)
        self.popover.resume_requested.connect(self.resume_claude_session)
        self.popover.acknowledged.connect(self.acknowledge)
        self.anchor_harness = ""
        self.origin = None
        self.dragged = False
        self.recent_click = None
        self.menu = None
        self.prefer_visible = False
        self.suspended = False
        self.display_timer = QTimer(self, timerType=Qt.TimerType.PreciseTimer)
        self.display_timer.timeout.connect(self.animate)
        self.state_timer = QTimer(self)
        self.state_timer.timeout.connect(self.refresh)
        self.apply_click_through()
        self.layout_stage()
        QApplication.instance().primaryScreenChanged.connect(self.follow_screen)
        self.follow_screen(QGuiApplication.primaryScreen())
        self.refresh()
        if not frozen:
            self.state_timer.start(250)

    def follow_screen(self, screen):
        if getattr(self, "screen_for_anchor", None):
            try:
                self.screen_for_anchor.availableGeometryChanged.disconnect(self.layout_stage)
            except (RuntimeError, TypeError):
                pass
        self.screen_for_anchor = screen
        if screen:
            screen.availableGeometryChanged.connect(self.layout_stage)
        self.layout_stage()

    def save(self):
        if self.persistent:
            try:
                temp = PREFS.with_suffix(".tmp")
                temp.write_text(json.dumps(self.prefs, ensure_ascii=False, indent=2), encoding="utf-8")
                temp.replace(PREFS)
            except OSError:
                pass

    def screen_bounds(self, point=None):
        screen = (QGuiApplication.screenAt(point) if point is not None else None) or QGuiApplication.primaryScreen()
        return screen.availableGeometry() if screen else QRect(0, 0, 1024, 640)

    def reposition(self):
        position = self.prefs["position"]
        if position:
            point = QPoint(*position)
            bounds = self.screen_bounds(point + self.rect().center())
        else:
            bounds = self.screen_bounds()
            point = QPoint(bounds.right() - self.width() - self.MARGIN + 1,
                           bounds.bottom() - self.height() - self.MARGIN + 1)
        self.move(max(bounds.left(), min(point.x(), bounds.right() - self.width() + 1)),
                  max(bounds.top(), min(point.y(), bounds.bottom() - self.height() + 1)))
        self.place_popover()

    def layout_stage(self, *_):
        bounds = self.screen_bounds()
        self.scale = min(SCALE[self.prefs["size"]], (bounds.width() - 8) / WIDTH, (bounds.height() - 8) / HEIGHT)
        self.setFixedSize(round(WIDTH * self.scale), round(HEIGHT * self.scale))
        self.reposition()

    def animate(self):
        now = monotonic()
        self.step(min(.12, now - self.now), now)

    def step(self, dt, now):
        self.now = now
        self.sim.step(dt, now)
        if self.isVisible():
            self.update()
        if not self.frozen:
            active = any(agent.skit or agent.moving for agent in self.sim.agents.values())
            interval = (22 if self.sim.calm else 17) if active else 33
            if self.display_timer.interval() != interval:
                self.display_timer.setInterval(interval)

    def refresh(self):
        snapshot = self.state.snapshot()
        self.last_snapshot = snapshot
        live = {row["harness"] for row in snapshot["sessions"] if live_office_session(row)}
        worker_rows = list(office_worker_rows(snapshot))
        live.update(row["harness"] for row in worker_rows if live_office_session(row))
        enabled = resolve_enabled_harnesses(snapshot["detected_harnesses"], self.prefs["harness_mode"],
                                            self.prefs["manual_harnesses"], live)
        self.roster = allocate_office_roster(snapshot, enabled, self.prefs["max_chibis"], self.prefs["compact_per_harness"])
        self.sim.sync(self.roster["actors"], self.now)
        if self.popover.isVisible():
            self.populate_popover()
        self.engaged = (any(row["harness"] in enabled and (row["unread"] or row["status"] == "working")
                            for row in snapshot["sessions"] + worker_rows)
                        or any(snapshot["harnesses"][h]["mood_override"] for h in enabled))
        if not self.frozen:
            visible = not self.suspended and (not self.prefs["smart_hide"] or self.engaged or self.prefer_visible)
            if not visible and self.isVisible():
                self.popover.hide()
                self.hide()
                self.display_timer.stop()
                self.sprites.pause()
            elif visible and not self.isVisible():
                self.now = monotonic()
                self.show()
                self.display_timer.start(33)
        signature = {key: value for key, value in snapshot.items() if key != "as_of"}, enabled
        if self.last_signal != signature:
            self.last_signal = signature
            self.snapshot_changed.emit(snapshot)
        self.update()

    def paintEvent(self, event):
        with QPainter(self) as painter:
            self.paint_stage(painter)

    def paint_stage(self, p):
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.scale(self.scale, self.scale)
        # Layered Windows ignore fully transparent pixels when hit-testing empty floor.
        p.fillRect(QRectF(0, 0, WIDTH, HEIGHT), QColor(0, 0, 0, 1))
        if self.prefs["office_theme"] == "office":
            self.paint_office(p)
        agents = sorted(self.sim.agents.values(), key=lambda agent: agent.y)
        self.sprites.sync(agents, not self.frozen and self.isVisible())
        placed = []
        anchors = {}
        self.hit_targets = []
        for agent in agents:
            foot = floor_point(agent.x, agent.y)
            height = 78 + 25 * agent.y
            soft_shadow(p, foot, height * .36, 10, 119)
            self.paint_delivery(p, agent, foot)
            wings = self.prefs["wings"] or agent.actor["coordinator"] or bool(agent.actor["worker_id"])
            sprite = self.sprites.sources[(agent.actor["character"], agent.motion)]
            body, head = ChibiActor.paint(p, sprite, agent, foot, height, self.now, wings)
            placed.append((agent, foot, body))
            anchors[agent.actor_id] = head
            self.hit_targets.append((agent.actor_id, body.adjusted(0, 2, 0, 2)))
        by_id = {agent.actor_id: (agent, foot, body) for agent, foot, body in placed}
        for agent, foot, body in placed:
            if agent.skit:
                paint_skit(p, agent, foot, body, self.now, by_id, floor_point, WIDTH)
        self.paint_hud(p, placed, anchors)

    def paint_office(self, painter):
        opacity = float(self.prefs.get("office_opacity", 0.55))
        if opacity <= 0.01:
            return
        ratio = self.devicePixelRatioF() * self.scale
        key = (round(ratio, 4), round(opacity, 3))
        if self.office_backing.isNull() or self.office_backing_key != key:
            backing = QPixmap(ceil(WIDTH * ratio), ceil(HEIGHT * ratio))
            backing.setDevicePixelRatio(ratio)
            backing.fill(Qt.GlobalColor.transparent)
            with QPainter(backing) as layer:
                layer.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
                layer.setOpacity(opacity)
                paint_floor(layer)
                layer.setOpacity(min(1.0, opacity * 1.25))
                for prop in sorted(PROPS):
                    self.props.paint(layer, prop)
            self.office_backing = backing
            self.office_backing_key = key
        painter.drawPixmap(QPointF(), self.office_backing)

    def paint_delivery(self, painter, agent, foot):
        if agent.moving and not agent.skit:
            direction = 1 if agent.facing_left else -1
            for index in range(3):
                phase = (self.now * 3 + .32 * index + agent.slot * .16) % 1
                color = QColor(243, 229, 189, int(143 * (1 - phase)))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color)
                painter.drawEllipse(foot + QPointF(direction * (12 + phase * 23), -2 - phase * 7),
                                    2 + phase * 3, 1 + phase * 1.8)
        age = self.now - agent.delivered_at
        if 0 <= age < .85:
            for index in range(3):
                dx = (index - 1) * (10 + age * 19)
                color = QColor(252, 218, 134, int(240 * (1 - age / .85)))
                star(painter, foot.x() + dx, foot.y() - 18 - age * 36 - (index % 2) * 8, 3, color)
            painter.save()
            painter.setOpacity(1 - age / .85)
            draw_documents(painter, foot.x() - 14 - age * 21, foot.y() - 19 - sin(age * pi) * 25, .7)
            painter.restore()

    @staticmethod
    def _label(painter, rect, text, fill, ink, radius=7):
        round_box(painter, rect, fill, radius)
        painter.setPen(QColor(ink))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)

    def paint_hud(self, p, placed, anchors):
        reserved = []
        self.overflow_rect = QRectF()
        tiny_mode = self.scale <= 0.45
        badge_boost = 1.55 if tiny_mode else (1.2 if self.scale <= 0.65 else 1.0)
        if self.roster["overflow_count"]:
            count = self.roster["overflow_count"]
            signal = self.roster["overflow_unread"]
            p.setFont(font(round(15 * badge_boost), True))
            width = round((62 if signal else 51) * badge_boost)
            height = round(27 * badge_boost)
            self.overflow_rect = QRectF(WIDTH - 99 - width, BACK + 8, width, height)
            round_box(p, self.overflow_rect, "#344e42", round(14 * badge_boost))
            p.setPen(QColor("#fff9e8"))
            title = self.overflow_rect.adjusted(0, 0, -round(14 * badge_boost), 0) if signal else self.overflow_rect
            p.drawText(title, Qt.AlignmentFlag.AlignCenter, f"+{count}")
            if signal:
                p.setPen(QColor(CORAL if self.roster["overflow_urgent"] else GOLD))
                signal_rect = self.overflow_rect.adjusted(width - round(24 * badge_boost), 0, -round(6 * badge_boost), 0)
                p.drawText(signal_rect, Qt.AlignmentFlag.AlignCenter, "!")
            reserved.append(self.overflow_rect)
        figures_by_id = {agent.actor_id: body for agent, _, body in placed}
        speeches = []
        for agent, foot, body in placed:
            actor = agent.actor
            if not tiny_mode:
                p.setFont(font(12, True))
                fm = p.fontMetrics()
                title = fm.elidedText(actor["display_label"], Qt.TextElideMode.ElideRight, 99)
                width = fm.horizontalAdvance(title) + 18
                figures = [other_body.adjusted(4, 3, -4, -4) for other, _, other_body in placed if other is not agent]
                options = ((0, 0), (-15, 2), (15, 2), (0, 15), (-30, 7), (30, 7),
                           (-52, 12), (52, 12), (-68, 0), (68, 0), (0, -body.height() - 29))
                for dx, dy in options:
                    left = min(WIDTH - width - 5, max(5, foot.x() - width / 2 + dx))
                    label = QRectF(left, min(HEIGHT - 22, foot.y() + 5 + dy), width, 21)
                    if not any(label.intersects(taken) for taken in figures + reserved):
                        break
                else:
                    label = None
                if label is not None:
                    if abs(label.center().x() - foot.x()) > 24 and label.y() > foot.y():
                        label_x = max(label.left() + 6, min(label.right() - 6, foot.x()))
                        p.setPen(QPen(QColor("#344e42"), 1.3))
                        p.drawLine(foot, QPointF(label_x, label.top() + 2))
                    self._label(p, label, title, QColor(41, 59, 49, 243), INK, 8)
                    reserved.append(label)
                    self.hit_targets.append((agent.actor_id, label))

            badge_y = max(12, body.top() + 1)
            unread = actor["unread"] and (actor["urgent"] or agent.state != "delivering_done")
            unread_count = actor["badge_unread"] or int(unread)
            if unread or (actor["badge_unread"] and actor["status"] != "done"):
                p.setFont(font(round(13 * badge_boost), True))
                pulse = (1 + sin(self.now * 6)) / 2 if actor["urgent"] else 0
                size = (22 + pulse * 3) * badge_boost
                bw = max(size, 28 * badge_boost) if unread_count > 1 else size
                badge = QRectF(min(WIDTH - bw - 4, body.right() - bw * 0.72), badge_y - pulse * 3, bw, size)
                self._label(p, badge, "!" if unread_count == 1 else f"!{unread_count}",
                            CORAL if actor["urgent"] else GOLD, "#291913", round(10 * badge_boost))
                reserved.append(badge)
                self.hit_targets.append((agent.actor_id, badge))
            if actor["badge_count"] >= 2:
                p.setFont(font(round(11 * badge_boost), True))
                cw, ch = round(33 * badge_boost), round(20 * badge_boost)
                badge = QRectF(max(4, body.left() - 4), badge_y, cw, ch)
                self._label(p, badge, f"• {actor['badge_count']}", "#35463c", INK, round(9 * badge_boost))
                reserved.append(badge)
            if agent.motion == "sleep" and not tiny_mode:
                p.setFont(font(12, True))
                zzz = QRectF(min(WIDTH - 35, body.right() - 22), badge_y + 2 - sin(self.now * 2) * 3, 29, 17)
                self._label(p, zzz, "Zzz", "#52646b", "#f0eddf")
                reserved.append(zzz)
            speech, remaining = agent.speech, agent.speech_until - self.now
            if self.now < agent.speech_started or tiny_mode:
                speech = ""
            if not speech and not tiny_mode and not agent.skit and agent.motion in {"alert", "done"} and actor["unread"]:
                speech = actor["speech"] or CHARACTER_LINES[actor["harness"]][agent.motion]
                remaining = 4.8 - (self.now - agent.state_since)
            if speech and remaining > 0:
                speeches.append((0 if actor["urgent"] else 1 if actor["unread"] else 2,
                                 speech, remaining, agent.actor_id))
        self.speech_layout = []
        for _, speech, remaining, actor_id in sorted(speeches, key=lambda item: item[0]):
            p.setFont(font(12, True))
            fm = p.fontMetrics()
            anchor = anchors[actor_id]
            obstacles = reserved + [body for key, body in figures_by_id.items() if key != actor_id]
            for max_text in (172, 115, 86):
                message = fm.elidedText(speech, Qt.TextElideMode.ElideRight, max_text)
                geometry = speech_geometry(anchor, fm.horizontalAdvance(message) + 18, obstacles)
                if geometry:
                    rect, tail = geometry
                    p.save()
                    p.setOpacity(min(1, remaining / .65))
                    self._label(p, rect, message, "#fcf4df", "#33473b", 8)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor("#fcf4df"))
                    p.drawPolygon(tail)
                    p.restore()
                    reserved.append(rect)
                    reserved.append(tail.boundingRect())
                    self.speech_layout.append((actor_id, rect, tail))
                    break

    def actor_at(self, point):
        return next((ident for ident, rect in reversed(self.hit_targets) if rect.contains(point)), None)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            point = event.position() / self.scale
            target = "+" if self.overflow_rect.contains(point) else self.actor_at(point)
            self.origin = event.globalPosition().toPoint(), self.pos(), target
            self.dragged = False
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.origin and event.buttons() & Qt.MouseButton.LeftButton and self.origin[2] is None:
            start, old, _ = self.origin
            delta = event.globalPosition().toPoint() - start
            if self.dragged or delta.manhattanLength() > QApplication.startDragDistance():
                self.dragged = True
                self.popover.hide()
                self.move(old + delta)
        else:
            point = event.position() / self.scale
            self.setCursor(Qt.CursorShape.PointingHandCursor if self.actor_at(point) or
                           self.overflow_rect.contains(point) else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or not self.origin:
            return
        start, _, target = self.origin
        self.origin = None
        if self.dragged:
            point = self.pos()
            self.set_pref("position", [point.x(), point.y()])
        elif (event.globalPosition().toPoint() - start).manhattanLength() <= QApplication.startDragDistance():
            urgent = self.urgent_target()
            selected = self.activate_target(target)
            self.recent_click = (monotonic(), urgent, selected)
        event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.origin = None
            urgent = self.urgent_target()
            if self.recent_click:
                at, before_click, selected = self.recent_click
                if 1000 * (monotonic() - at) <= QApplication.doubleClickInterval():
                    if before_click and before_click == selected:
                        event.accept()
                        return
                    urgent = before_click or urgent
            if urgent:
                self.focus_session(*urgent)
            event.accept()

    def urgent_target(self):
        rows = self.last_snapshot["sessions"] + list(office_worker_rows(self.last_snapshot))
        unread = [row for row in rows if row["unread"] and row["harness"] in self.roster["enabled_harnesses"]]
        if unread:
            row = min(unread, key=session_order)
            return row["session_id"], row.get("worker_id")
        return None

    def activate_target(self, target):
        if target == "+":
            self.open_popover()
        agent = self.sim.agents.get(target)
        if not agent:
            return None
        actor = agent.actor
        if actor.get("aggregated"):
            self.open_popover(actor["harness"])
        elif actor["session_id"]:
            selected = actor["session_id"], actor.get("worker_id")
            self.focus_session(*selected)
            return selected
        else:
            agent.hop_at = self.now
            if self.last_snapshot["harnesses"][actor["harness"]]["sessions"]:
                self.open_popover(actor["harness"])
        return None

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            point = QPointF(event.pos()) / self.scale
            agent = self.sim.agents.get(self.actor_at(point))
            if agent:
                actor = agent.actor
                details = " · ".join(part for part in (actor["display_label"], actor["role_tag"], actor["detail"]) if part)
                QToolTip.showText(event.globalPos(), details, self)
            elif self.overflow_rect.contains(point):
                QToolTip.showText(event.globalPos(), "전체 세션 보기", self)
            else:
                QToolTip.hideText()
            return True
        return super().event(event)

    def focus_session(self, session_id, worker_id=None):
        result = self.focus.focus(session_id, worker_id)
        succeeded = result and (result["focused"] or result["queued"])
        if succeeded:
            self.popover.hide()
            if result.get("shared_window"):
                row = self.state.get_session(session_id)
                agent = (
                    next((a for a in self.sim.agents.values() if a.actor["session_id"] == session_id), None)
                    or next((a for a in self.sim.agents.values()
                             if a.actor["harness"] == (row["harness"] if row else "")), None)
                )
                if agent and row:
                    label = (row.get("title") or "").strip() or (row.get("cwd") or "").replace("\\", "/").rstrip("/").split("/")[-1]
                    if label:
                        suffix = "창을 열었습니다." if row["harness"] == "claude" else "창을 열었어."
                        agent.say(f"{label[:18]} {suffix}", self.now)
        else:
            agent = next((a for a in self.sim.agents.values()
                          if (a.actor["session_id"], a.actor["worker_id"]) == (session_id, worker_id)), None)
            if agent:
                line = {"antigravity": "세션 창을 못 찾았어.", "claude": "세션 창을 찾지 못했습니다.",
                        "codex": "세션 창을 찾지 못했어."}[agent.actor["harness"]]
                agent.say(line, self.now)
            if self.popover.isVisible():
                self.popover.show_focus_failure()
        self.refresh()

    def resume_claude_session(self, session_id):
        resume_fn = getattr(self.focus, "resume_session", None)
        result = resume_fn(session_id) if callable(resume_fn) else {"focused": False}
        if result and result.get("focused"):
            self.popover.hide()
        elif self.popover.isVisible():
            self.popover.show_focus_failure()
        self.refresh()

    def acknowledge(self, harness):
        if harness:
            self.state.mark_harness_read(harness)
        else:
            for name in HARNESSES:
                self.state.mark_harness_read(name)
        for row in office_worker_rows(self.last_snapshot):
            if not harness or row["harness"] == harness:
                self.state.mark_worker_read(row["worker_id"])
        self.refresh()

    def open_popover(self, harness=None):
        self.anchor_harness = harness or ""
        if not self.isVisible():
            self.prefer_visible = True
            self.show()
        self.populate_popover()
        self.popover.feedback.hide()
        self.popover.adjustSize()
        self.place_popover()
        self.popover.show()
        self.popover.raise_()
        self.popover.activateWindow()

    def populate_popover(self):
        harness = self.anchor_harness
        rows = self.last_snapshot["harnesses"][harness]["sessions"] if harness else self.last_snapshot["sessions"]
        workers = [row for row in office_worker_rows(self.last_snapshot) if not harness or row["harness"] == harness]
        self.popover.set_sessions(harness, [*rows, *workers])
        self.place_popover()

    def place_popover(self):
        anchor = self.mapToGlobal(QPoint(self.width() // 2, 0))
        bounds = self.screen_bounds(anchor)
        x = min(bounds.right() - self.popover.width() + 1, anchor.x() - self.popover.width() // 2)
        y = anchor.y() - self.popover.height() - 5
        if y < bounds.top() and self.geometry().bottom() + self.popover.height() < bounds.bottom():
            y = self.geometry().bottom() + 5
        self.popover.move(max(bounds.left(), x), max(bounds.top(), y))

    def apply_click_through(self):
        shown = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, self.prefs["click_through"])
        if shown:
            self.show()

    def toggle_click_through(self):
        self.set_pref("click_through", not self.prefs["click_through"])

    def set_pref(self, key, value):
        previous = self.prefs.get(key)
        self.prefs[key] = value
        if key == "click_through":
            self.popover.hide()
            self.apply_click_through()
            if previous != value:
                self.click_through_changed.emit(bool(value))
        elif key == "size":
            self.office_backing = QPixmap()
            self.office_backing_key = None
            self.layout_stage()
        elif key == "office_opacity":
            self.office_backing = QPixmap()
            self.office_backing_key = None
        elif key == "position":
            self.reposition()
        elif key == "smart_hide":
            self.prefer_visible = False
        elif key == "skit_frequency":
            self.sim.set_calm(value == "calm", self.now)
        self.save()
        self.refresh()

    def play_skit(self, harness=None):
        self.prefer_visible = True
        self.refresh()
        available = [agent for agent in self.sim.agents.values()
                     if harness is None or agent.actor["harness"] == harness]
        if available:
            agent = self.sim.skit_random.choice([a for a in available if not a.skit] or available)
            self.sim.start_skit(agent, self.now, lively=True)
            self.update()

    def set_harness(self, harness, checked):
        choices = set(self.roster["enabled_harnesses"])
        choices.add(harness) if checked else choices.discard(harness)
        self.prefs["manual_harnesses"] = [key for key in HARNESSES if key in choices]
        self.set_pref("harness_mode", "manual")

    def contextMenuEvent(self, event):
        agent = self.sim.agents.get(self.actor_at(QPointF(event.pos()) / self.scale))
        harness = agent.actor["harness"] if agent else None
        if self.menu:
            self.menu.deleteLater()
        self.menu = self.build_menu(harness)
        self.menu.popup(event.globalPos())
        event.accept()

    def build_menu(self, harness=None, parent=None):
        menu = QMenu(parent or self)
        menu.setFont(font(12))
        sync = []
        sessions = self._submenu(menu, "세션 목록 열기")
        sessions.addAction("전체 세션", lambda: self.open_popover())
        for name in HARNESSES:
            session_list = sessions.addAction(CHARACTERS[name][1],
                                              lambda checked=False, key=name: self.open_popover(key))
            sync.append(lambda item=session_list, key=name: item.setVisible(key in self.roster["enabled_harnesses"]))
        if harness:
            menu.addAction(f"{CHARACTERS[harness][1]} 세션", lambda: self.open_popover(harness))
        skit = menu.addAction("재밌는 행동 바로 보기", lambda: self.play_skit(harness))
        sync.append(lambda: skit.setEnabled(any(harness in (None, agent.actor["harness"])
                                               for agent in self.sim.agents.values())))
        self._radio_menu(menu, "행동 빈도", "skit_frequency", FREQUENCIES, sync)
        menu.addSeparator()
        self._radio_menu(menu, "오피스 스타일", "office_theme", THEME_LABELS, sync)
        self._radio_menu(menu, "배경 투명도", "office_opacity", OPACITY_LEVELS, sync)
        limits = self._radio_menu(menu, "최대 치비 수", "max_chibis", LIMITS, sync)
        limits.addSeparator()
        self._check(limits, "하네스당 1명 압축 모드", "compact_per_harness", sync)
        harnesses = self._submenu(menu, "입주 하네스")
        auto = harnesses.addAction("자동 감지")
        auto.setCheckable(True)
        auto.triggered.connect(lambda: self.set_pref("harness_mode", "auto"))
        sync.append(lambda: auto.setChecked(self.prefs["harness_mode"] == "auto"))
        harnesses.addSeparator()
        for name in HARNESSES:
            item = harnesses.addAction(CHARACTERS[name][1])
            item.setCheckable(True)
            item.triggered.connect(lambda checked, key=name: self.set_harness(key, checked))
            sync.append(lambda action=item, key=name: self._sync_harness_action(action, key))
        menu.addSeparator()
        self._check(menu, "꿀벌 날개", "wings", sync)
        self._radio_menu(menu, "크기 (5단계)", "size", SIZE_LABELS, sync)
        self._check(menu, "스마트 숨김 모드", "smart_hide", sync)
        self._check(menu, f"클릭 통과 ({HOTKEY_TEXT})", "click_through", sync)
        menu.addAction("위치 초기화", lambda: self.set_pref("position", None))
        menu.addSeparator()
        menu.addAction("데모 연출", self.demo_requested.emit)
        menu.addAction("종료", self.quit_requested.emit)

        def sync_menu():
            for update in sync:
                update()

        menu.aboutToShow.connect(sync_menu)
        sync_menu()
        return menu

    def _sync_harness_action(self, action, name):
        label = CHARACTERS[name][1] + " · " + HARNESS_LABELS[name]
        if self.last_snapshot["detected_harnesses"].get(name, {}).get("installed"):
            label += " (설치됨)"
        action.setText(label)
        action.setChecked(name in self.roster["enabled_harnesses"])

    @staticmethod
    def _submenu(menu, title):
        child = QMenu(title, menu)
        menu.addMenu(child)
        return child

    def _check(self, menu, text, key, sync):
        action = menu.addAction(text)
        action.setCheckable(True)
        action.triggered.connect(lambda checked: self.set_pref(key, checked))
        sync.append(lambda: action.setChecked(self.prefs[key]))

    def _radio_menu(self, menu, label, key, choices, sync):
        submenu = self._submenu(menu, label)
        group = QActionGroup(submenu)
        for value, text in choices.items():
            action = submenu.addAction(text)
            action.setCheckable(True)
            group.addAction(action)
            action.triggered.connect(lambda checked=False, pref=value: self.set_pref(key, pref))
            sync.append(lambda item=action, pref=value: item.setChecked(self.prefs[key] == pref))
        return submenu
