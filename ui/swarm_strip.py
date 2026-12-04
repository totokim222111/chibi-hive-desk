"""Expandable Antigravity worker strip."""

from math import sin
from time import monotonic

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QToolButton, QWidget

from ui.chibi_actor import INK, Sprite, draw_sprite, draw_wings, font, placeholder

WORKER_LABELS = {"working": "작업 중", "waiting": "대기 중", "killed": "종료", "needs_you": "응답 필요"}
WORKER_COLORS = {"working": "#B9DA83", "waiting": "#BDC8BE", "killed": "#9BABA3", "needs_you": "#FF4D5E"}
WORKER_MOTIONS = {"working": "working", "waiting": "idle", "killed": "sleep", "needs_you": "alert"}


def character_for(worker, index):
    model = worker.get("model", "").lower()
    if "claude" in model:
        return "claude"
    if any(token in model for token in ("codex", "gpt", "openai")):
        return "chatjip"
    if "gemini" in model:
        return "gemhwang"
    return ("gemhwang", "claude", "chatjip")[index % 3]


class WorkerButton(QPushButton):
    def __init__(self, worker, index, wings, parent=None):
        super().__init__(parent)
        self.worker = worker
        self.wings = wings
        self.frozen = None
        self.phase = index * 1.35
        self.start = monotonic()
        self.setFixedSize(51, 62)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sprite = Sprite(character_for(worker, index), self)
        self.refresh(worker)

    def refresh(self, worker):
        self.worker = worker
        status = WORKER_LABELS.get(worker.get("status"), WORKER_LABELS["waiting"])
        name = worker.get("name") or "작업자"
        activity = worker.get("activity") or status
        self.setAccessibleName(f"{name}, {status}")
        self.setToolTip(f"{name} · {status}\n{activity}")
        self.sprite.select(WORKER_MOTIONS.get(worker.get("status"), "idle"), self.isVisible())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.scale(self.width() / 65, 1)
        phase = (self.frozen if self.frozen is not None else monotonic() - self.start) + self.phase
        bob = 2 * sin(phase * (6 if self.worker.get("status") == "working" else 2.2))
        p.setPen(Qt.PenStyle.NoPen)
        if self.underMouse() or self.hasFocus():
            p.setBrush(QColor("#405246"))
            p.drawRoundedRect(QRectF(1, 0, 63, 61), 8, 8)
        if self.wings:
            draw_wings(p, QPointF(32, 26 + bob), phase * 20, 13)
        color = WORKER_COLORS.get(self.worker.get("status"), WORKER_COLORS["waiting"])
        p.save()
        p.translate(0, bob)
        bounds = QRectF(9, 0, 47, 43)
        if not draw_sprite(p, self.sprite.pixmap(), bounds):
            p.save()
            p.translate(11, 14)
            p.scale(0.65, 0.65)
            placeholder(p, QRectF(0, 0, 65, 50), color)
            p.restore()
        p.restore()
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(50, 11), 3.2, 3.2)
        if self.worker.get("unread_posts"):
            p.setFont(font(10, True))
            p.setPen(QColor("#FFCF66"))
            p.drawText(QRectF(48, 14, 15, 14), Qt.AlignmentFlag.AlignCenter, "!")
        p.setFont(font(10, True))
        p.setPen(QColor(INK))
        role = p.fontMetrics().elidedText(self.worker.get("role") or "작업자", Qt.TextElideMode.ElideRight, 59)
        p.drawText(QRectF(3, 44, 59, 15), Qt.AlignmentFlag.AlignCenter, role)
        p.end()


class SwarmStrip(QWidget):
    worker_selected = Signal(str, str)
    layout_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("swarm")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet("""
            QWidget#swarm { background: rgba(31, 41, 34, 241); border-radius: 12px; }
            QToolButton { background: transparent; color: #e7efdb; border: none; padding: 7px; }
            QToolButton:hover, QToolButton:focus { color: #e7ffb1; }
        """)
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(4, 2, 4, 2)
        self.layout.setSpacing(1)
        self.toggle = QToolButton()
        self.toggle.setFont(font(12, True))
        self.toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle.clicked.connect(self.toggle_expanded)
        self.layout.addWidget(self.toggle)
        self.buttons = []
        self.rows = []
        self.expanded = True
        self.wings = False
        self.frozen = None

    def set_workers(self, swarm, wings):
        rows = [(group["session_id"], worker) for group in swarm for worker in group["workers"]
                if worker.get("conversation_id")]
        rows.sort(key=lambda pair: {"needs_you": 0, "working": 1, "waiting": 2, "killed": 3}.get(pair[1].get("status"), 4))
        active = sum(worker.get("status") in {"working", "needs_you"} for _, worker in rows)
        self.setVisible(bool(active))
        if rows == self.rows and wings == self.wings:
            return
        self.toggle.setAccessibleName("팀원 접기" if self.expanded else "팀원 펼치기")
        self.rows, self.wings = rows, wings
        self.rebuild()

    def toggle_expanded(self):
        self.expanded = not self.expanded
        self.rebuild()
        self.layout_changed.emit()

    def rebuild(self):
        for button in self.buttons:
            self.layout.removeWidget(button)
            button.hide()
            button.deleteLater()
        self.buttons = []
        self.toggle.setText("‹" if self.expanded else f"팀원 {len(self.rows)}  ›")
        self.toggle.setToolTip("팀원 접기" if self.expanded else "팀원 펼치기")
        self.toggle.setAccessibleName(self.toggle.toolTip())
        if self.expanded:
            for index, (session_id, worker) in enumerate(self.rows[:6]):
                button = WorkerButton(worker, index, self.wings, self)
                button.frozen = self.frozen
                button.clicked.connect(lambda checked=False, sid=session_id, cid=worker["conversation_id"]:
                                       self.worker_selected.emit(sid, cid))
                self.layout.addWidget(button)
                self.buttons.append(button)
        self.adjustSize()

    def animate(self):
        for button in self.buttons:
            button.sprite.animate(self.isVisible() and self.frozen is None)
            button.update()
