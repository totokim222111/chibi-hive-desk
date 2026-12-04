"""Chibi Hive desktop entry point and offscreen demo capture."""

import argparse
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import sys
from threading import Event

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def demo_state():
    from time import time
    from hub.detect import HARNESSES
    from hub.state import HubState

    now = time()
    state = HubState(detector=lambda: {key: {"installed": True, "evidence": []} for key in HARNESSES})
    workers = [
        {"conversation_id": "demo-art", "name": "새싹", "role": "구현", "model": "gemini",
         "status": "working", "activity": "동작 틀을 맞추고 있어요", "unread_posts": 0},
        {"conversation_id": "demo-map", "name": "모래", "role": "조사", "model": "claude",
         "status": "working", "activity": "참고 자료를 살펴보고 있어요", "unread_posts": 1},
        {"conversation_id": "demo-test", "name": "별빛", "role": "검수", "model": "gpt",
         "status": "needs_you", "activity": "색상 승인을 기다려요", "unread_posts": 0},
    ]
    rows = [
        ("antigravity", "demo-0", "치비 하이브", "working", "coding", "캐릭터 동작을 연결 중이야.", 27),
        ("antigravity", "demo-1", "별빛 아틀리에", "working", "coding", "무대 배치를 손보고 있어.", 61),
        ("antigravity", "demo-2", "바람 정원", "done", "idle", "테스트 끝났어!", 129),
        ("claude", "demo-3", "달빛 서재", "needs_input", "idle", "실행 승인이 필요합니다.", 13),
        ("codex", "demo-4", "새벽 우체국", "working", "coding", "세션 목록을 수정 중이야.", 8),
        ("claude", "demo-5", "유리 온실", "working", "coding", "변경 사항을 검토 중입니다.", 12),
        ("codex", "demo-6", "구름 지도", "working", "research", "참고 자료를 확인 중이야.", 38),
    ]
    for harness, sid, title, status, activity, detail, age in rows:
        state.ingest({
            "harness": harness, "session_id": sid, "title": title, "status": status,
            "activity_kind": activity, "detail": detail,
            "speech": "승인이 필요합니다." if status == "needs_input" else "",
            "conversation_id": sid if harness == "antigravity" else "",
            "updated_at": now - age, "swarm_workers": workers if sid == "demo-0" else [],
        })
    return state


class DemoFocus:
    def __init__(self, state):
        self.state = state

    def focus(self, session_id, worker_id=None):
        if worker_id:
            self.state.mark_worker_read(worker_id)
        else:
            self.state.mark_read(session_id)
        return {"focused": True, "queued": False}


def cue_office(stage):
    """Rehearse the same office beats on the offscreen widget for both themes."""
    from ui.office_skits import SKIT_BY_ID

    sim = stage.sim
    agents = {agent.actor["session_id"]: agent for agent in sim.agents.values()}
    duck_debugger = agents["demo-0"]
    first_seat = next(agent for agent in agents.values() if agent.slot == 0)
    first_seat.slot, duck_debugger.slot = duck_debugger.slot, first_seat.slot
    marks = {
        "demo-0": (.17, .20), "demo-4": (.54, .20), "demo-5": (.48, .60),
        "demo-2": (.25, .94), "demo-6": (.59, .94), "demo-3": (.86, .77),
    }
    for session_id, mark in marks.items():
        agent = agents[session_id]
        agent.x, agent.y = mark
        agent.enter("at_desk" if session_id in {"demo-0", "demo-4"} else "idle", agent.behavior, 0)
        agent.next_action = 100
        agent.say("", 0, 0)
    sim.start_skit(agents["demo-2"], 0, SKIT_BY_ID["paper_plane"], agents["demo-6"])
    sim.start_skit(duck_debugger, 0, SKIT_BY_ID["duck_debug"])
    for frame in range(1, 143):
        now = frame / 60
        if frame == 52:
            sim.start_skit(agents["demo-5"], now, SKIT_BY_ID["bug_net"])
            agents["demo-5"].skit.mark = (.52, .62)
        if frame == 61:
            sim.start_skit(agents["demo-3"], now, SKIT_BY_ID["hotfix_foam"])
            agents["demo-3"].skit.mark = (.84, .76)
            agents["demo-3"].say("실행 승인이 필요합니다.", now, 4)
        stage.step(1 / 60, now)


def capture(stage, path):
    from PySide6.QtCore import QPoint, QRectF
    from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter
    from PySide6.QtWidgets import QApplication

    stage.show()
    QApplication.processEvents()
    cue_office(stage)
    viewport_width, viewport_height = 860, 510
    canvas = QImage(viewport_width, viewport_height, QImage.Format.Format_ARGB32_Premultiplied)
    canvas.fill(QColor("#23392F"))
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = QLinearGradient(65, 490, 780, 15)
    color.setColorAt(0, QColor("#253a34"))
    color.setColorAt(1, QColor("#52665e"))
    painter.fillRect(canvas.rect(), color)
    painter.setPen(QColor("#64776c"))
    painter.setBrush(QColor("#435a50"))
    painter.drawEllipse(QRectF(-555, -759, 1350, 1030))
    painter.setPen(QColor("#52695b"))
    painter.setBrush(QColor("#3c5349"))
    painter.drawEllipse(QRectF(-535, 278, 1460, 880))
    start = QPoint(viewport_width - stage.width() - 24, viewport_height - stage.height() - 23)
    stage.render(painter, start)
    painter.end()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not canvas.save(str(path), "PNG"):
        raise OSError(f"PNG 저장 실패: {path}")


def lock_instance():
    if os.name != "nt":
        return None, True
    dll = ctypes.WinDLL("kernel32", use_last_error=True)
    dll.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    dll.CreateMutexW.restype = wintypes.HANDLE
    dll.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = dll.CreateMutexW(None, False, "Local\\ChibiHiveDesk-48731")
    return (dll, handle), bool(handle and ctypes.get_last_error() != 183)


def main():
    parser = argparse.ArgumentParser(description="치비 하이브 데스크")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--theme", choices=("office", "transparent"))
    parser.add_argument("--size", choices=("s1", "s2", "s3", "s4", "s5"))
    parser.add_argument("--opacity", type=float)
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    if args.screenshot:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QAbstractNativeEventFilter
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication, QMessageBox
    from ui.chibi_actor import font
    from ui.stage_widget import StageWidget

    app = QApplication([sys.argv[0]])
    if args.screenshot and os.name == "nt":
        fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        for filename in ("malgun.ttf", "malgunbd.ttf", "segoeui.ttf"):
            QFontDatabase.addApplicationFont(str(fonts / filename))
    app.setFont(font(12))
    app.setApplicationName("치비 하이브")
    app.setQuitOnLastWindowClosed(False)
    if args.screenshot:
        state = demo_state()
        stage = StageWidget(state, DemoFocus(state), persistent=False, frozen=True,
                            theme=args.theme, size=args.size, opacity=args.opacity)
        capture(stage, args.screenshot)
        stage.close()
        return 0

    lock, available = (None, True) if args.demo else lock_instance()
    if not available:
        if lock and lock[1]:
            lock[0].CloseHandle(lock[1])
        return 0

    from hub.server import PublishedHub
    from hub.state import HubState
    from hub.watchers.antigravity_watcher import AntigravityWatcher
    from hub.watchers.claude_watcher import ClaudeWatcher
    from hub.watchers.codex_watcher import CodexWatcher
    from hub.watchers.common import loop
    from hub.watchers.focus_watcher import FocusWatcher
    from ui.tray import Tray

    stop = Event()
    live_hub, threads = None, []
    hotkey_registered, hotkey_filter = False, None
    HOTKEY_ID = 0x4348
    state = demo_state() if args.demo else HubState()
    try:
        if not args.demo:
            try:
                live_hub = PublishedHub(state)
            except OSError:
                QMessageBox.warning(None, "치비 하이브", "로컬 허브를 시작할 수 없어요. 폴더 권한을 확인해 주세요.")
                return 1
            watchers = (
                (AntigravityWatcher(state), 0.9), (CodexWatcher(state), 0.8),
                (ClaudeWatcher(state), 3.0), (FocusWatcher(state, discover=True), 0.5),
            )
            threads = [loop(watcher, stop, interval) for watcher, interval in watchers]
        stage = StageWidget(state, DemoFocus(state) if args.demo else live_hub.server.focus,
                            persistent=not args.demo, theme=args.theme, size=args.size, opacity=args.opacity)
        stage.quit_requested.connect(app.quit)
        tray = Tray(stage, app)
        tray.show()

        if os.name == "nt":
            class HotkeyFilter(QAbstractNativeEventFilter):
                def nativeEventFilter(self, event_type, message):
                    if event_type in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                        try:
                            msg = wintypes.MSG.from_address(int(message))
                            if msg.message == 0x0312 and msg.wParam == HOTKEY_ID:
                                stage.toggle_click_through()
                                return True, 0
                        except (TypeError, ValueError, OSError):
                            pass
                    return False, 0

            # Ctrl+Alt+Shift+C (MOD_ALT=1 | MOD_CONTROL=2 | MOD_SHIFT=4 | MOD_NOREPEAT=0x4000)
            if ctypes.windll.user32.RegisterHotKey(None, HOTKEY_ID, 0x4007, 0x43):
                hotkey_registered = True
                hotkey_filter = HotkeyFilter()
                app.installNativeEventFilter(hotkey_filter)

        demo_stages = []

        def show_demo():
            if demo_stages:
                widget = demo_stages.pop()
                widget.popover.close()
                widget.close()
                widget.deleteLater()
                if not args.demo:
                    stage.suspended = False
                    stage.refresh()
                return
            if args.demo:
                stage.state = demo_state()
                stage.focus = DemoFocus(stage.state)
                stage.sim.sync([], stage.now)
                stage.refresh()
                return
            sample = demo_state()
            widget = StageWidget(sample, DemoFocus(sample), persistent=False,
                                 theme=stage.prefs["office_theme"],
                                 size=stage.prefs["size"],
                                 opacity=stage.prefs["office_opacity"])
            widget.quit_requested.connect(app.quit)
            widget.demo_requested.connect(show_demo)
            demo_stages.append(widget)
            stage.suspended = True
            stage.refresh()

        stage.demo_requested.connect(show_demo)
        app.aboutToQuit.connect(tray.hide)
        return app.exec()
    finally:
        if hotkey_registered and os.name == "nt":
            try:
                if hotkey_filter is not None:
                    app.removeNativeEventFilter(hotkey_filter)
                ctypes.windll.user32.UnregisterHotKey(None, HOTKEY_ID)
            except OSError:
                pass
        stop.set()
        if live_hub:
            live_hub.close()
        for thread in threads:
            thread.join(timeout=1)
        if lock and lock[1]:
            lock[0].CloseHandle(lock[1])


if __name__ == "__main__":
    raise SystemExit(main())
