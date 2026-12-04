"""Status-aware Windows tray icon and menu."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QSystemTrayIcon

from hub.state import office_worker_rows
from ui.chibi_actor import CHARACTERS, CORAL, GOLD, font
from ui.stage_widget import HOTKEY_TEXT


def tray_icon(active, unread, alert, click_through=False):
    pixmap = QPixmap(96, 96)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(2, 2)
    hex_pts = QPolygonF([QPointF(22, 2), QPointF(41, 12), QPointF(41, 34),
                         QPointF(22, 44), QPointF(3, 34), QPointF(3, 12)])
    p.setPen(QPen(QColor("#7CE4FF"), 2.6) if click_through else Qt.PenStyle.NoPen)
    p.setBrush(QColor("#27382D"))
    p.drawPolygon(hex_pts)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#F9D272") if not click_through else QColor(249, 210, 114, 180))
    p.drawRoundedRect(QRectF(9, 13, 26, 22), 9, 9)
    p.setBrush(QColor("#27382D"))
    for x in (16, 25):
        p.drawEllipse(QRectF(x, 20, 4, 5))
    if active:
        p.setBrush(QColor("#27382D"))
        p.drawEllipse(QPointF(9, 37), 6.5, 6.5)
        p.setBrush(QColor("#BBEF8B"))
        p.drawEllipse(QPointF(9, 37), 4.5, 4.5)
    if unread:
        p.setBrush(QColor(CORAL if alert else GOLD))
        p.drawEllipse(QPointF(36.5, 13), 11, 11)
        p.setPen(QColor("#231B13"))
        p.setFont(font(17, True))
        p.drawText(QRectF(25.5, 1.5, 22, 22), Qt.AlignmentFlag.AlignCenter, "!")
    p.end()
    return QIcon(pixmap)


class Tray(QSystemTrayIcon):
    def __init__(self, stage, parent=None):
        super().__init__(parent)
        self.stage = stage
        self.menu = stage.build_menu(parent=stage)
        self.setContextMenu(self.menu)
        self.activated.connect(self.clicked)
        stage.snapshot_changed.connect(self.refresh)
        stage.click_through_changed.connect(self.on_click_through)
        self.signature = None
        self.refresh(stage.last_snapshot)

    def on_click_through(self, enabled):
        self.refresh(self.stage.last_snapshot)
        if enabled:
            self.showMessage(
                "치비 하이브 · 클릭 통과 켜짐",
                f"해제하려면 {HOTKEY_TEXT} 를 누르거나\n작업표시줄 트레이 아이콘(^ 안)을 클릭하세요.",
                QSystemTrayIcon.MessageIcon.Information,
                4500,
            )
        else:
            self.showMessage(
                "치비 하이브 · 클릭 통과 해제됨",
                "이제 치비 오피스를 다시 클릭하고 드래그할 수 있어요.",
                QSystemTrayIcon.MessageIcon.Information,
                2500,
            )

    def refresh(self, snapshot):
        lines, active, unread, alerts = [], 0, 0, 0
        click_through = bool(self.stage.prefs.get("click_through"))
        if click_through:
            lines.append(f"[클릭 통과 켜짐 · 클릭 또는 {HOTKEY_TEXT} 로 해제]")
        workers = list(office_worker_rows(snapshot))
        for harness in self.stage.roster["enabled_harnesses"]:
            summary = snapshot["harnesses"][harness]
            team = [row for row in workers if row["harness"] == harness]
            working = summary["active_count"] + sum(row["status"] == "working" for row in team)
            count = summary["unread_total"] + sum(row["unread"] for row in team)
            alert = summary["unread_alert_count"] + sum(row["unread"] and row["status"] == "needs_input" for row in team)
            active, unread, alerts = active + working, unread + count, alerts + alert
            details = []
            if working:
                details.append(f"작업 {working}건")
            if alert:
                details.append(f"확인 필요 {alert}건")
            if summary["unread_done_count"]:
                details.append(f"완료 {summary['unread_done_count']}건")
            lines.append(CHARACTERS[harness][1] + " · " + ", ".join(details or ["대기 중"]))
        signature = bool(active), bool(unread), bool(alerts), click_through
        if signature != self.signature:
            self.signature = signature
            self.setIcon(tray_icon(*signature))
        self.setToolTip("\n".join(lines))

    def clicked(self, reason):
        if reason not in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            return
        if self.stage.prefs.get("click_through"):
            self.stage.set_pref("click_through", False)
            return
        self.stage.open_popover()
