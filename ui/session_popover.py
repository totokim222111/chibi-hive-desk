"""Session switcher anchored to its harness character."""

from pathlib import PureWindowsPath
from time import time

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from hub.state import session_order
from ui.chibi_actor import CHARACTERS, CORAL, GOLD, font

STATUS = {
    "working": ("작업 중", "#B9DA83"), "needs_input": ("응답 대기", CORAL),
    "done": ("완료", GOLD), "error": ("오류", CORAL),
    "idle": ("대기 중", "#ADB8AE"), "sleep": ("쉬는 중", "#ADB8AE"),
}


def elapsed(stamp):
    sec = max(0, int(time() - stamp))
    if sec < 60:
        return "방금" if sec < 10 else f"{sec}초 전"
    if sec < 3600:
        return f"{sec // 60}분 전"
    if sec < 86400:
        return f"{sec // 3600}시간 전"
    return f"{sec // 86400}일 전"


class RowButton(QPushButton):
    resume_clicked = Signal(str)

    def __init__(self, row, parent=None):
        super().__init__(parent)
        self.setObjectName("sessionRow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(56)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        status, color = STATUS[row["status"]]
        title = row["title"] or PureWindowsPath(row["cwd"]).name or "이름 없는 작업"
        if not row.get("worker_id") and row.get("show_harness"):
            title = f"{title} · {CHARACTERS[row['harness']][1]}"
        detail = row["detail"] or status
        self.setAccessibleName(f"{title}, {status}, {detail}")
        self.setToolTip(f"{title}\n{detail}")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 7, 4)
        layout.setSpacing(8)
        indicator = QLabel("!" if row["unread"] else "•")
        indicator.setStyleSheet(f"color: {color}")
        indicator.setAlignment(Qt.AlignmentFlag.AlignCenter)
        indicator.setFixedWidth(16)
        indicator.setFont(font(16, True))
        layout.addWidget(indicator)
        body = QVBoxLayout()
        body.setSpacing(3)
        main = QLabel()
        main.setFont(font(13, True))
        main.setTextFormat(Qt.TextFormat.PlainText)
        max_w = 160 if (row.get("harness") == "claude" and not row.get("worker_id")) else 184
        main.setText(main.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, max_w))
        sub = QLabel()
        sub.setObjectName("muted")
        sub.setTextFormat(Qt.TextFormat.PlainText)
        sub.setText(sub.fontMetrics().elidedText(detail, Qt.TextElideMode.ElideRight, max_w))
        body.addWidget(main)
        body.addWidget(sub)
        layout.addLayout(body, 1)
        right = QVBoxLayout()
        right.setSpacing(4)
        right.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        self.timestamp = QLabel(elapsed(row["updated_at"]))
        self.timestamp.setObjectName("muted")
        right.addWidget(self.timestamp, 0, Qt.AlignmentFlag.AlignRight)
        if row.get("harness") == "claude" and not row.get("worker_id") and row.get("session_id"):
            term = QPushButton(">_")
            term.setObjectName("resumeBtn")
            term.setFixedSize(30, 20)
            term.setFont(font(10, True))
            term.setCursor(Qt.CursorShape.PointingHandCursor)
            term.setToolTip("터미널에서 이 세션 바로 이어하기 (claude --resume)")
            sid = row["session_id"]
            term.clicked.connect(lambda checked=False, target=sid: self.resume_clicked.emit(target))
            right.addWidget(term, 0, Qt.AlignmentFlag.AlignRight)
        layout.addLayout(right)
        indicator.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        for child in (main, sub, self.timestamp):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


class SessionPopover(QWidget):
    selected = Signal(str)
    worker_selected = Signal(str, str)
    resume_requested = Signal(str)
    acknowledged = Signal(str)

    def __init__(self, parent):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("세션 목록")
        self.setFont(font(11))
        self.setStyleSheet("""
            QFrame#card { background: rgba(27, 33, 30, 248); border-radius: 14px; }
            QLabel { color: #f5f7ef; background: transparent; }
            QLabel#muted { color: #bcc8bf; }
            QPushButton { color: #f5f7ef; border: none; }
            QPushButton#readAll { color: #d6e6c1; background: #354238; padding: 5px 9px; border-radius: 5px; }
            QPushButton#readAll:hover { background: #4a5d4d; }
            QPushButton#resumeBtn { color: #d6e6c1; background: #36473b; border: 1px solid #4c6352; border-radius: 4px; padding: 0; }
            QPushButton#resumeBtn:hover { background: #4c6352; border-color: #b9da83; color: #ffffff; }
            QPushButton#sessionRow { background: transparent; border-radius: 6px; text-align: left; }
            QPushButton#sessionRow:hover, QPushButton#sessionRow:focus { background: #354238; }
            QPushButton#readAll:focus { border: 1px solid #b9da83; }
            QScrollArea { background: transparent; border: none; }
            QScrollBar:vertical { background: transparent; width: 6px; margin: 2px 0; }
            QScrollBar::handle:vertical { background: rgba(132, 152, 138, 170); border-radius: 3px; min-height: 24px; }
            QScrollBar::handle:vertical:hover { background: rgba(185, 218, 131, 210); }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; border: none; }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
        """)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        panel = QFrame()
        panel.setObjectName("card")
        outer.addWidget(panel)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(15, 12, 15, 9)
        layout.setSpacing(7)
        header = QHBoxLayout()
        self.title = QLabel()
        self.title.setFont(font(15, True))
        header.addWidget(self.title, 1)
        self.clear = QPushButton("모두 읽음")
        self.clear.setObjectName("readAll")
        self.clear.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear.clicked.connect(lambda: self.acknowledged.emit(self.harness))
        header.addWidget(self.clear)
        layout.addLayout(header)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(self.scroll)
        self.feedback = QLabel("세션 창을 찾지 못했어요.")
        self.feedback.setObjectName("muted")
        self.feedback.hide()
        layout.addWidget(self.feedback)
        self.harness = ""
        self.signature = None
        self.row_buttons = {}
        self.setFixedWidth(319)

    def set_sessions(self, harness, sessions):
        rows = sorted(sessions, key=session_order)
        signature = harness, [(r["session_id"], r.get("worker_id"), r["status"], r["unread"],
                               r["title"], r["detail"], r["cwd"]) for r in rows]
        if signature == self.signature:
            for row in rows:
                self.row_buttons[row["session_id"], row.get("worker_id")].timestamp.setText(elapsed(row["updated_at"]))
            return
        self.signature, self.harness = signature, harness
        self.title.setText(CHARACTERS[harness][1] + "의 세션" if harness else "전체 세션")
        self.clear.setVisible(sum(row["unread"] for row in rows) >= 2)
        contents = QWidget()
        contents.setStyleSheet("QWidget { background: transparent; }")
        body = QVBoxLayout(contents)
        body.setSpacing(0)
        body.setContentsMargins(0, 0, 0, 0)
        self.row_buttons = {}
        for row in rows:
            key = row["session_id"], row.get("worker_id")
            button = RowButton({**row, "show_harness": not harness})
            button.clicked.connect(lambda checked=False, target=key: self.choose(*target))
            button.resume_clicked.connect(self.resume_requested.emit)
            body.addWidget(button)
            self.row_buttons[key] = button
        if not rows:
            empty = QLabel("최근 세션이 없어요.")
            empty.setObjectName("muted")
            empty.setContentsMargins(6, 9, 0, 10)
            body.addWidget(empty)
        body.addStretch()
        self.scroll.setWidget(contents)
        self.scroll.setFixedHeight(min(282, max(43, len(rows) * 56 + 2)))
        self.adjustSize()

    def choose(self, session_id, worker_id):
        self.feedback.hide()
        if worker_id:
            self.worker_selected.emit(session_id, worker_id)
        else:
            self.selected.emit(session_id)

    def show_focus_failure(self):
        self.feedback.show()
        self.adjustSize()

    def changeEvent(self, event):
        if event.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            self.hide()
        super().changeEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)
