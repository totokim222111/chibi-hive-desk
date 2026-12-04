#!/usr/bin/env python3
"""Generate GitHub release media: 15s animated demo MP4/GIF and annotated Korean screenshots."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from time import time

os.environ["QT_QPA_PLATFORM"] = "offscreen"

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

MEDIA = ROOT / "docs" / "media"
MEDIA.mkdir(parents=True, exist_ok=True)

from PIL import Image, ImageDraw, ImageFont
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QFontDatabase, QImage, QLinearGradient, QPainter, QPen, QPolygonF,
)
from PySide6.QtWidgets import QApplication

from hub.state import HubState
from ui.app import DemoFocus, demo_state
from ui.chibi_actor import font as qt_font
from ui.stage_widget import StageWidget


def find_ffmpeg() -> str:
    env_path = os.environ.get("FFMPEG_PATH")
    if env_path and Path(env_path).is_file():
        return env_path
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise FileNotFoundError("ffmpeg not found on PATH (or set FFMPEG_PATH)")


def draw_backdrop(painter: QPainter, w: int, h: int) -> None:
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    grad = QLinearGradient(80, h, w * 0.72, 10)
    grad.setColorAt(0, QColor("#182c25"))
    grad.setColorAt(0.55, QColor("#2c4138"))
    grad.setColorAt(1, QColor("#5b6d55"))
    painter.fillRect(0, 0, w, h, grad)
    painter.setPen(QColor(135, 158, 126, 95))
    painter.setBrush(QColor(82, 105, 83, 125))
    painter.drawEllipse(QRectF(-w * 0.45, -h * 0.92, w * 1.25, h * 1.65))
    painter.setPen(QColor(90, 114, 96, 90))
    painter.setBrush(QColor(54, 78, 66, 130))
    painter.drawEllipse(QRectF(-w * 0.42, h * 0.46, w * 1.35, h * 1.32))


def draw_cursor(painter: QPainter, x: float, y: float, clicking: bool = False) -> None:
    painter.save()
    if clicking:
        painter.setPen(QPen(QColor(255, 214, 102, 220), 2.5))
        painter.setBrush(QColor(255, 214, 102, 70))
        painter.drawEllipse(QPointF(x, y), 14, 14)
    poly = QPolygonF([
        QPointF(x, y),
        QPointF(x, y + 20),
        QPointF(x + 5.5, y + 15.5),
        QPointF(x + 9.5, y + 23),
        QPointF(x + 12.5, y + 21.5),
        QPointF(x + 8.5, y + 14),
        QPointF(x + 15, y + 14),
    ])
    painter.setPen(QPen(QColor("#1a221d"), 1.6))
    painter.setBrush(QColor("#ffffff"))
    painter.drawPolygon(poly)
    painter.restore()


def sync_movies_to_time(stage: StageWidget, t: float) -> None:
    """Advance cached QMovie sprites deterministically in offscreen rendering."""
    for src in stage.sprites.sources.values():
        movie = getattr(src, "movie", None)
        if movie is not None and movie.isValid():
            count = movie.frameCount()
            if count > 1:
                idx = int(t * 12.0) % count
                movie.jumpToFrame(idx)


def qimage_to_rgb_bytes(img: QImage) -> bytes:
    conv = img.convertToFormat(QImage.Format.Format_RGB888)
    w, h = conv.width(), conv.height()
    bpl = conv.bytesPerLine()
    raw = bytes(conv.constBits())
    if bpl == w * 3:
        return raw
    return b"".join(raw[y * bpl: y * bpl + w * 3] for y in range(h))


def build_rich_demo_state() -> HubState:
    now = time()
    state = HubState()
    rows = [
        ("antigravity", "demo-0", "치비 하이브", "working", "coding", "에피소드 연출 다듬는 중", 18, False),
        ("antigravity", "demo-1", "바람 정원", "done", "idle", "테스트 통과! 확인해봐!", 95, False),
        ("claude", "demo-2", "유리 온실", "working", "research", "모듈 구조를 검토 중입니다.", 34, False),
        ("claude", "demo-3", "달빛 서재", "needs_input", "idle", "배포 실행 승인이 필요합니다.", 12, False),
        ("codex", "demo-4", "새벽 우체국", "working", "coding", "API 핸들러 구현 중이야.", 25, False),
        ("codex", "demo-worker", "워커", "working", "terminal", "테스트 러너 실행 중", 9, True),
        ("antigravity", "demo-5", "별빛 지도", "working", "research", "관련 문서 검색 중", 72, False),
    ]
    for harness, sid, title, status, activity, detail, age, is_worker in rows:
        state.ingest({
            "harness": harness,
            "session_id": sid,
            "title": title,
            "status": status,
            "activity_kind": activity,
            "detail": detail,
            "speech": "승인이 필요합니다." if status == "needs_input" else "",
            "conversation_id": sid if harness == "antigravity" else "",
            "updated_at": now - age,
            "unread": (status in {"done", "needs_input"}) and not is_worker,
            "is_worker": is_worker,
            "role_tag": "워커" if is_worker else "",
        })
    return state


def capture_office_and_modes() -> None:
    # 1. Clean overview shot (4-step default, 55% translucent office, rich active skits)
    state = build_rich_demo_state()
    stage = StageWidget(state, DemoFocus(state), persistent=False, frozen=False, theme="office", size="s4", opacity=0.55)
    stage.state_timer.stop()
    stage.display_timer.stop()
    stage.show()
    QApplication.processEvents()
    stage.now = 0.0
    stage.sim.sync(stage.roster["actors"], 0.0)
    agents = list(stage.sim.agents.values())
    from ui.office_skits import SKIT_BY_ID
    for idx, skid in ((0, "duck_debug"), (2, "bug_net"), (4, "hotfix_foam")):
        if idx < len(agents) and skid in SKIT_BY_ID:
            stage.sim.start_skit(agents[idx], 0.0, skit=SKIT_BY_ID[skid])
    for step_i in range(62):
        stage.step(1 / 24, step_i / 24)
    sync_movies_to_time(stage, 62 / 24)

    w, h = 920, 520
    canvas = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(canvas)
    draw_backdrop(p, w, h)
    start = QPoint((w - stage.width()) // 2, h - stage.height() - 28)
    stage.render(p, start)
    p.end()
    canvas.save(str(MEDIA / "office-overview.png"), "PNG")
    stage.close()

    # 2. Modes & sizes comparison (left: transparent s3, right: tiny s1 1/3 + mini office s2)
    s_trans = StageWidget(demo_state(), DemoFocus(state), persistent=False, frozen=True, theme="transparent", size="s3", opacity=0.55)
    s_tiny = StageWidget(demo_state(), DemoFocus(state), persistent=False, frozen=True, theme="office", size="s1", opacity=0.55)
    s_s2 = StageWidget(demo_state(), DemoFocus(state), persistent=False, frozen=True, theme="office", size="s2", opacity=0.32)
    for st in (s_trans, s_tiny, s_s2):
        st.show()
        QApplication.processEvents()
        st.step(0.016, 1.35)
        sync_movies_to_time(st, 1.35)

    cw, ch = 1080, 520
    comp = QImage(cw, ch, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(comp)
    draw_backdrop(p, cw, ch)
    p.setPen(QPen(QColor(240, 246, 232, 48), 1))
    p.setBrush(QColor(18, 28, 24, 92))
    p.drawRoundedRect(QRectF(24, 24, 536, 472), 16, 16)
    p.drawRoundedRect(QRectF(580, 24, 476, 472), 16, 16)

    p.setFont(qt_font(15, True))
    p.setPen(QColor("#f3f7ec"))
    p.drawText(QRectF(42, 36, 496, 28), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
               "투명 데스크 모드 · 배경 없이 캐릭터만 자유 이동")
    p.drawText(QRectF(598, 36, 444, 28), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
               "5단계 크기 & 배경 투명도 비교")

    s_trans.render(p, QPoint(46, 128))
    p.setFont(qt_font(12, True))
    p.setPen(QColor("#d5e2ce"))
    p.drawText(QRectF(598, 76, 440, 22), Qt.AlignmentFlag.AlignLeft, "1단계 · 초소형 (1/3 크기, ! 배지 확대 유지)")
    s_tiny.render(p, QPoint(705, 102))
    p.drawText(QRectF(598, 248, 440, 22), Qt.AlignmentFlag.AlignLeft, "2단계 · 작게 + 배경 투명도 32%")
    s_s2.render(p, QPoint(638, 272))
    p.end()
    comp.save(str(MEDIA / "modes-and-sizes.png"), "PNG")
    for st in (s_trans, s_tiny, s_s2):
        st.close()


def capture_notify_session_guide() -> None:
    """Annotated Korean guide screenshot showing ! badge -> open session popover -> click to switch."""
    state = build_rich_demo_state()
    stage = StageWidget(state, DemoFocus(state), persistent=False, frozen=False, theme="office", size="s4", opacity=0.55)
    stage.state_timer.stop()
    stage.display_timer.stop()
    stage.show()
    QApplication.processEvents()
    stage.now = 0.0
    stage.sim.sync(stage.roster["actors"], 0.0)
    # Step forward until done chibi arrives at inbox and shows its gold '!' clearly
    for step_i in range(84):
        stage.step(1 / 24, step_i / 24)
    sync_movies_to_time(stage, 84 / 24)
    stage.open_popover("antigravity")
    QApplication.processEvents()

    w, h = 1140, 700
    canvas = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(canvas)
    draw_backdrop(p, w, h)

    stage_pos = QPoint(w - stage.width() - 32, h - stage.height() - 18)
    stage.render(p, stage_pos)

    pop = stage.popover
    pop.adjustSize()
    pop_pos = QPoint(stage_pos.x() + 175, 42)
    pop.render(p, pop_pos)

    # Locate the actual done chibi ('demo-1') on screen for an accurate pointer
    from ui.office_scene import floor_point
    done_agent = next((a for a in stage.sim.agents.values() if a.actor.get("session_id") == "demo-1"), None)
    if done_agent is not None:
        fp = floor_point(done_agent.x, done_agent.y)
        done_badge_pt = QPointF(stage_pos.x() + fp.x() + 26, stage_pos.y() + fp.y() - 62)
    else:
        done_badge_pt = QPointF(stage_pos.x() + 145, stage_pos.y() + 260)

    # Highlight first row ("바람 정원" done !) inside popover with subtle glowing outline
    row_rect = QRectF(pop_pos.x() + 14, pop_pos.y() + 44, pop.width() - 28, 56)
    p.setPen(QPen(QColor("#FFB800"), 2.2))
    p.setBrush(QColor(255, 184, 0, 28))
    p.drawRoundedRect(row_rect, 8, 8)
    draw_cursor(p, row_rect.right() - 28, row_rect.center().y() + 2, clicking=True)

    # Order cards top->bottom so leader lines NEVER cross each other!
    cards = [
        (
            "1", "#B9DA83",
            "치비 클릭 → 세션 목록 열기",
            "미확인 !이 1건이면 클릭 한 번에 바로 창 이동!\n세션이 여러 개면 위로 세션 목록이 열려요.",
            QPointF(pop_pos.x() - 2, pop_pos.y() + 22),
        ),
        (
            "2", "#7CE4FF",
            "항목 클릭 → 원래 창으로 전환",
            "완료된 작업을 누르면 해당 터미널·에디터 창으로\n즉시 전환되고 ! 알림이 자동 해제돼요.",
            QPointF(row_rect.left() - 2, row_rect.center().y()),
        ),
        (
            "3", "#FFB800",
            "완료·승인 알림 (!)",
            "완료는 골드 !, 승인 필요는 빨강 !이 치비 머리\n위에서 점프해요. (위임 워커는 ! 알림 제외)",
            done_badge_pt,
        ),
    ]

    p.setFont(qt_font(18, True))
    p.setPen(QColor("#f6f9f0"))
    p.drawText(QRectF(36, 30, 440, 32), Qt.AlignmentFlag.AlignLeft, "! 알림 확인 & 원클릭 세션 전환")
    p.setFont(qt_font(12, False))
    p.setPen(QColor("#c7d6c4"))
    p.drawText(QRectF(36, 64, 460, 22), Qt.AlignmentFlag.AlignLeft, "바깥 아무 곳이나 클릭하거나 Esc를 누르면 목록이 바로 닫힙니다.")

    cy = 112
    for num, color, title, desc, target in cards:
        box = QRectF(36, cy, 376, 114)
        p.setPen(QPen(QColor(255, 255, 255, 36), 1.2))
        p.setBrush(QColor(22, 30, 26, 228))
        p.drawRoundedRect(box, 12, 12)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(QRectF(box.left() + 14, box.top() + 16, 28, 28))
        p.setPen(QColor("#1a201b"))
        p.setFont(qt_font(14, True))
        p.drawText(QRectF(box.left() + 14, box.top() + 16, 28, 28), Qt.AlignmentFlag.AlignCenter, num)
        p.setPen(QColor("#f5f8ef"))
        p.setFont(qt_font(14, True))
        p.drawText(QRectF(box.left() + 52, box.top() + 16, 310, 26), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
        p.setPen(QColor("#cad7c8"))
        p.setFont(qt_font(12, False))
        p.drawText(QRectF(box.left() + 52, box.top() + 46, 312, 58), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, desc)
        start_pt = QPointF(box.right(), box.center().y())
        pen = QPen(QColor(color), 2.0, Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.drawLine(start_pt, target)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(target, 4.5, 4.5)
        cy += 140

    p.end()
    canvas.save(str(MEDIA / "notify-and-session-switch.png"), "PNG")
    stage.close()


def build_demo_video_15s() -> None:
    """Render a true 15-second (24fps = 360 frames) animated office showcase MP4 + preview GIF."""
    ffmpeg = find_ffmpeg()
    fps = 24
    duration_sec = 15
    total_frames = fps * duration_sec
    w, h = 920, 560

    state = build_rich_demo_state()
    stage = StageWidget(state, DemoFocus(state), persistent=False, frozen=False, theme="office", size="s4", opacity=0.55)
    stage.state_timer.stop()
    stage.display_timer.stop()
    stage.show()
    QApplication.processEvents()

    # Kick off diverse showcase skits at staged times so all 15s stay lively
    stage.now = 0.0
    stage.sim.sync(stage.roster["actors"], 0.0)
    agents = list(stage.sim.agents.values())

    # Trigger initial lively skits on different agents
    def trigger_by_id(agent, skit_id: str, t: float) -> None:
        from ui.office_skits import SKIT_BY_ID
        skit = SKIT_BY_ID.get(skit_id)
        if skit:
            stage.sim.start_skit(agent, t, skit=skit)

    mp4_path = MEDIA / "demo-15s.mp4"
    gif_path = MEDIA / "demo-preview.gif"

    cmd = [
        ffmpeg, "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps),
        "-i", "-",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-preset", "medium", "-crf", "21",
        "-movflags", "+faststart",
        str(mp4_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    stage_pos = QPoint((w - stage.width()) // 2, h - stage.height() - 18)
    popover_open = False
    t = 0.0
    dt = 1.0 / fps

    try:
        for frame in range(total_frames):
            t = frame * dt
            # Choreograph memorable skits throughout the 15 seconds
            if frame == 6 and len(agents) >= 5:
                trigger_by_id(agents[0], "duck_debug", t)
                trigger_by_id(agents[2], "bug_net", t)
                trigger_by_id(agents[4], "hotfix_foam", t)
            elif frame == 110 and len(agents) >= 4:
                trigger_by_id(agents[1], "paper_plane", t)
                trigger_by_id(agents[3], "paper_cleanup", t)
            elif frame == 195:
                # Open session popover when simulated cursor clicks the done '!' chibi
                stage.open_popover("antigravity")
                QApplication.processEvents()
                popover_open = True
            elif frame == 258 and popover_open:
                # Simulate clicking completed session -> mark read & close popover!
                state.mark_read("demo-1")
                stage.popover.hide()
                popover_open = False
                stage.refresh()
            elif frame == 272 and len(agents) >= 5:
                trigger_by_id(agents[0], "release_rocket", t)
                trigger_by_id(agents[4], "espresso_bench", t)

            stage.step(dt, t)
            sync_movies_to_time(stage, t)

            canvas = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
            p = QPainter(canvas)
            draw_backdrop(p, w, h)
            stage.render(p, stage_pos)

            if popover_open and stage.popover.isVisible():
                pop = stage.popover
                pop.adjustSize()
                pop_pos = QPoint(stage_pos.x() + 145, max(12, stage_pos.y() - pop.height() + 92))
                pop.render(p, pop_pos)
                # Animated pointer moving to click completed item
                if 210 <= frame <= 257:
                    prog = min(1.0, (frame - 210) / 28.0)
                    row_x = pop_pos.x() + pop.width() * 0.55
                    row_y = pop_pos.y() + 68
                    cx = pop_pos.x() + 40 + (row_x - (pop_pos.x() + 40)) * prog
                    cy = pop_pos.y() + pop.height() + 40 + (row_y - (pop_pos.y() + pop.height() + 40)) * prog
                    clicking = frame >= 246
                    if frame >= 235:
                        p.setPen(QPen(QColor("#FFB800"), 2))
                        p.setBrush(QColor(255, 184, 0, 32))
                        p.drawRoundedRect(QRectF(pop_pos.x() + 14, pop_pos.y() + 44, pop.width() - 28, 54), 8, 8)
                    draw_cursor(p, cx, cy, clicking=clicking)
            elif 175 <= frame < 195:
                # Pointer gliding toward the done chibi right before click
                prog = (frame - 175) / 20.0
                tx, ty = stage_pos.x() + 210, stage_pos.y() + 255
                draw_cursor(p, tx - 90 * (1 - prog), ty + 55 * (1 - prog), clicking=(frame >= 191))

            p.end()
            proc.stdin.write(qimage_to_rgb_bytes(canvas))
    finally:
        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="ignore")
        rc = proc.wait()
        stage.close()
        if rc != 0:
            raise RuntimeError(f"ffmpeg failed ({rc}): {stderr[-600:]}")

    # Create compact inline GIF preview for GitHub README (10fps, 640px wide, clean palette)
    palette = MEDIA / "_palette.png"
    subprocess.run(
        [ffmpeg, "-y", "-i", str(mp4_path),
         "-vf", "fps=10,scale=640:-1:flags=lanczos,palettegen=max_colors=128:stats_mode=diff",
         str(palette)],
        check=True, capture_output=True,
    )
    subprocess.run(
        [ffmpeg, "-y", "-i", str(mp4_path), "-i", str(palette),
         "-lavfi", "fps=10,scale=640:-1:flags=lanczos[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=3",
         str(gif_path)],
        check=True, capture_output=True,
    )
    palette.unlink(missing_ok=True)
    webp_path = MEDIA / "demo-15s.webp"
    subprocess.run(
        [ffmpeg, "-y", "-i", str(mp4_path),
         "-vf", "fps=20,scale=920:-1:flags=lanczos",
         "-c:v", "libwebp", "-lossless", "0", "-compression_level", "4", "-q:v", "82",
         "-loop", "0", "-preset", "default", "-an", str(webp_path)],
        check=True, capture_output=True,
    )
    print(f"VIDEO_OK mp4={mp4_path.stat().st_size // 1024}KB webp={webp_path.stat().st_size // 1024}KB gif={gif_path.stat().st_size // 1024}KB")


def main() -> int:
    app = QApplication([sys.argv[0]])
    if os.name == "nt":
        fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        for filename in ("malgun.ttf", "malgunbd.ttf", "segoeui.ttf"):
            QFontDatabase.addApplicationFont(str(fonts / filename))
    app.setFont(qt_font(12))
    capture_office_and_modes()
    capture_notify_session_guide()
    if "--images-only" not in sys.argv:
        build_demo_video_15s()
    print("ALL_MEDIA_DONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
