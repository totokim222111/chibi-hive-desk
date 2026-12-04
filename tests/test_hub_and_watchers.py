import json
from pathlib import Path
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hooks.install_hooks import apply, merge
from hub.detect import ANTIGRAVITY_KEY, HARNESSES, detect_installed_harnesses, resolve_enabled_harnesses
from hub.focus import FocusManager, candidate_window
from hub.server import HubServer
from hub.state import HubState, allocate_office_roster
from hub.watchers.antigravity_watcher import AntigravityWatcher, swarm_snapshot
from hub.watchers.codex_watcher import CodexWatcher
from hub.watchers.focus_watcher import FocusWatcher
from ui.office_sim import OfficeSimulation


def emit(state, session_id, status, harness="antigravity", **extra):
    return state.ingest({"session_id": session_id, "harness": harness, "status": status, **extra})


def append(path, *rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as handle:
        for row in rows:
            handle.write(json.dumps(row).encode("utf-8") + b"\n")


def test_badge_counts_priority_and_expiry():
    now = [1_000_000]
    state = HubState(clock=lambda: now[0])
    emit(state, "A", "working", activity_kind="coding")
    now[0] += 1
    emit(state, "B", "working", activity_kind="research")
    emit(state, "C", "done", hwnd=85)
    emit(state, "D", "error", "claude")
    summary = state.snapshot()["harnesses"]["antigravity"]
    assert set(state.snapshot()["harnesses"]) == {"antigravity", "claude", "codex"}
    assert summary["active_count"] == 2
    assert summary["unread_total"] == summary["unread_done_count"] == 1
    assert summary["primary_motion"] == "research"
    assert summary["most_urgent_unread_session"]["session_id"] == "C"
    emit(state, "E", "needs_input")
    summary = state.snapshot()["harnesses"]["antigravity"]
    assert (summary["unread_done_count"], summary["unread_alert_count"], summary["unread_total"]) == (1, 1, 2)
    assert summary["primary_motion"] == "alert"
    assert summary["most_urgent_unread_session"]["session_id"] == "E"
    assert state.mark_read("E") == 1
    emit(state, "E", "needs_input")
    assert state.get_session("E")["unread"] is False
    now[0] += 1201
    assert state.get_session("A")["status"] == "idle"
    assert state.snapshot()["harnesses"]["antigravity"]["primary_motion"] == "done"
    state.mark_harness_read("antigravity")
    now[0] += 86401
    assert [s["session_id"] for s in state.snapshot()["sessions"]] == ["D"]


def test_foreground_dwell_and_fallback_match():
    state = HubState()
    emit(state, "A", "done", hwnd=77, pid=9)
    emit(state, "B", "needs_input", "claude", hwnd=77)
    emit(state, "C", "done", "codex", hwnd=78)
    time = [0]
    hwnd = [77]
    watcher = FocusWatcher(state, lambda: hwnd[0], lambda: time[0])
    assert watcher.poll() == 0
    time[0] = 0.5
    assert watcher.poll() == 0
    hwnd[0] = 78
    time[0] = 0.6
    assert watcher.poll() == 0
    hwnd[0] = 77
    time[0] = 0.7
    assert watcher.poll() == 0
    time[0] = 1.7
    assert watcher.poll() == 2
    assert state.get_session("C")["unread"] is True
    available = [(91, 9, "다른 창"), (100, 10, "탐험 프로젝트")]
    table = {9: (0, "antigravity"), 10: (0, "codex")}
    assert candidate_window(state.get_session("A"), False, available, table) == 91
    assert candidate_window({"harness": "codex", "window_title": "탐험"}, False, available, table) == 100


def test_codex_history_new_completion_and_partial_line(tmp_path):
    active = [1_000_000]
    clock = lambda: active[0]
    state = HubState(clock)
    path = tmp_path / "sessions/2026/12/04/rollout-example.jsonl"
    append(path, {"type": "session_meta", "payload": {"id": "codex-A", "cwd": "C:/workspace/garden"}},
           {"type": "event_msg", "timestamp": 999990, "payload": {"type": "task_started"}},
           {"type": "event_msg", "timestamp": 999999, "payload": {"type": "task_complete"}})
    watcher = CodexWatcher(state, (tmp_path / "sessions",), tmp_path / "delegated", clock)
    watcher.poll()
    assert state.get_session("codex-A")["status"] == "done"
    assert state.get_session("codex-A")["unread"] is False
    active[0] += 1
    append(path, {"type": "event_msg", "timestamp": active[0], "payload": {"type": "task_started", "turn_id": "new"}},
           {"type": "response_item", "timestamp": active[0], "payload": {"type": "custom_tool_call", "name": "apply_patch"}})
    watcher.poll()
    assert state.get_session("codex-A")["activity_kind"] == "coding"
    active[0] += 1
    row = json.dumps({"type": "event_msg", "timestamp": active[0], "payload": {"type": "task_complete", "turn_id": "new"}}).encode()
    with path.open("ab") as stream:
        stream.write(row[:20])
    watcher.poll()
    assert state.get_session("codex-A")["status"] == "working"
    with path.open("ab") as stream:
        stream.write(row[20:] + b"\n")
    watcher.poll()
    assert state.get_session("codex-A")["unread"] is True
    state.mark_read("codex-A")
    watcher.poll()
    assert state.get_session("codex-A")["unread"] is False


def test_codex_delegated_live_run(tmp_path):
    from time import time

    now = time()
    state = HubState()
    watcher = CodexWatcher(state, (), tmp_path)
    path = tmp_path / "run-a/events.jsonl"
    append(path, {"type": "thread.started", "thread_id": "delegate"},
           {"type": "turn.started", "timestamp": now + 1},
           {"type": "item.started", "timestamp": now + 1, "item": {"type": "command_execution"}})
    watcher.poll()
    row = state.get_session("delegate")
    assert row["activity_kind"] == "terminal"
    assert row["is_worker"] is True
    assert row["role_tag"] == "워커"
    roster = allocate_office_roster(state.snapshot(), ["codex"], max_chibis=6)
    worker_actor = next(a for a in roster["actors"] if a["session_id"] == "delegate")
    assert worker_actor["display_label"] == "워커"
    assert worker_actor["unread"] is False
    append(path, {"type": "turn.completed", "timestamp": now + 2})
    watcher.poll()
    assert state.get_session("delegate")["status"] == "done"
    assert state.get_session("delegate")["unread"] is False


def test_five_step_scale_opacity_and_legacy_size_migration(tmp_path, monkeypatch):
    from ui import stage_widget

    prefs_file = tmp_path / "ui_prefs.json"
    prefs_file.write_text(json.dumps({"size": "normal", "office_opacity": 0.55}), encoding="utf-8")
    monkeypatch.setattr(stage_widget, "PREFS", prefs_file)
    loaded = stage_widget.load_prefs()
    assert loaded["size"] == "s4"
    assert stage_widget.SCALE["s4"] == 1.0
    assert abs(stage_widget.SCALE["s1"] - (1 / 3)) < 0.02
    assert len(stage_widget.SCALE) == 5
    assert loaded["office_opacity"] == 0.55


def test_claude_watcher_enriches_desktop_title_and_resume(tmp_path):
    from hub.watchers.claude_watcher import ClaudeWatcher

    state = HubState(detector=dict)
    emit(state, "c-100", "working", "claude", cwd="C:/workspace/alpha", hwnd=12)
    meta_dir = tmp_path / "desktop"
    meta_dir.mkdir()
    (meta_dir / "local_abc.json").write_text(
        json.dumps({"sessionId": "local_abc", "cliSessionId": "c-100", "title": "실시간 디자인 캔버스"}),
        encoding="utf-8",
    )
    watcher = ClaudeWatcher(state, desktop_dirs=(meta_dir,), projects_dir=tmp_path / "projects")
    assert watcher.poll() == 1
    assert state.get_session("c-100")["title"] == "실시간 디자인 캔버스"

    resumed = []
    focus = FocusManager(state, resolve=lambda row: row["hwnd"], activate=lambda hwnd: True,
                         resume_claude=lambda sid, cwd: resumed.append((sid, cwd)) or True)
    emit(state, "c-100", "done", "claude", cwd="C:/workspace/alpha", hwnd=12)
    res = focus.resume_session("c-100")
    assert res["focused"] is True
    assert resumed == [("c-100", "C:/workspace/alpha")]
    assert state.get_session("c-100")["unread"] is False


def test_antigravity_swarm_and_transcript_fallback(tmp_path):
    from time import time

    now = time()
    folder = tmp_path / "coord/.system_generated/swarm"
    folder.mkdir(parents=True)
    (folder / "members.json").write_text(json.dumps({"members": {
        "art": {"name": "새싹", "role": "구현", "model": "gemini", "status": "working"},
        "test": {"name": "별빛", "role": "검수", "model": "claude", "status": "needs_you"},
    }}), encoding="utf-8")
    (folder / "view.json").write_text(json.dumps({"summary": "색상을 검토하고 있어요"}), encoding="utf-8")
    append(folder / "board.jsonl", {"from": "art", "text": "@별빛 살펴봐 주세요.", "timestamp": now})
    append(tmp_path / "art/.system_generated/logs/transcript.jsonl",
           {"type": "GENERIC", "status": "RUNNING", "created_at": now, "tool_name": "write_file"})
    append(tmp_path / "solo/.system_generated/logs/transcript.jsonl",
           {"type": "PLANNER_RESPONSE", "status": "DONE", "created_at": now - 43, "content": "마쳤어요"})
    result = swarm_snapshot(tmp_path, "coord", now, now - 1)
    assert result["active"] is True
    assert result["summary"] == "색상을 검토하고 있어요"
    assert result["edges"][0]["to"] == "test"
    assert [m["coordinator"] for m in result["members"]] == [True, False, False]
    assert result["members"][1]["activity"] == "코드 수정 중"
    assert result["members"][1]["unread_posts"] == 1
    state = HubState()
    watcher = AntigravityWatcher(state, tmp_path)
    watcher.poll()
    assert {m["name"] for m in state.get_session("coord")["swarm_workers"]} == {"새싹", "별빛"}
    assert state.get_session("solo")["status"] == "done"
    assert state.get_session("solo")["unread"] is False


def test_offline_hook_reporter_is_silent_and_exits_zero():
    script = str(ROOT / "hooks/report_event.py")
    code = (
        "import runpy,socket,sys\n"
        "from hub import runtime\n"
        "def offline(*args,**kwargs): raise ConnectionRefusedError('offline')\n"
        "runtime.endpoint=lambda:(48731,'a'*48)\n"
        "socket.create_connection=offline\n"
        "runpy.run_path(sys.argv.pop(1),run_name='__main__')\n"
    )
    result = subprocess.run([sys.executable, "-B", "-c", code, script, "--harness", "claude", "--event", "Stop"],
                            cwd=ROOT, input=b'{"session_id":"offline"}', capture_output=True, check=False, timeout=5)
    assert result.returncode == 0
    assert result.stdout.strip() == b"{}"
    assert result.stderr == b""


def test_installer_dry_run_preserves_settings_and_merge_is_idempotent(tmp_path):
    settings = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "existing"}]}]}, "setting": True}
    file = tmp_path / "settings.json"
    file.write_text(json.dumps(settings), encoding="utf-8")
    before = file.read_bytes()
    destination = tmp_path / "plugins/chibi-hive"
    result = apply(True, True, settings_path=file, destination=destination)
    assert result["changed"]
    assert result["plugin_files"] == 9
    assert file.read_bytes() == before
    assert not destination.parent.exists()
    changed = merge(settings, True)
    assert changed["hooks"]["Stop"][0] == settings["hooks"]["Stop"][0]
    assert changed == merge(changed, True)
    assert merge(changed, False) == settings
    dry_run = subprocess.run([sys.executable, "-B", str(ROOT / "hooks/install_hooks.py"), "--dry-run"],
                             capture_output=True, check=False, timeout=5)
    assert dry_run.returncode == 0, dry_run.stderr


def test_http_roundtrip_mood_focus_queue_and_browser_rejection():
    active = [1_000_000]
    detected = {"claude": {"installed": True, "evidence": ["path"]}}
    state = HubState(clock=lambda: active[0], detector=lambda: detected)
    focus = FocusManager(state, activate=lambda hwnd: hwnd == 77, resolve=lambda row: row["hwnd"])
    with HubServer(state, port=0, focus=focus) as server:
        thread = server.start()
        base = f"http://127.0.0.1:{server.server_port}"

        def request(route, data=None, headers=None):
            req = Request(base + route, json.dumps(data).encode() if data is not None else None,
                          {"Content-Type": "application/json", **(headers or {})})
            with urlopen(req, timeout=2) as response:
                return json.load(response)

        try:
            assert request("/api/health") == {"ok": True}
            request("/api/event", {"harness": "antigravity", "session_id": "A", "conversation_id": "A", "status": "done", "hwnd": 77})
            request("/api/event", {"harness": "claude", "session_id": "B", "status": "needs_input"})
            with pytest.raises(HTTPError) as error:
                request("/api/ack", {"harness": "claude"}, {"Origin": "https://example.org"})
            assert error.value.code == 403
            assert request("/api/ack", {"session_id": "B"})["marked"] == 1
            request("/api/mood", {"harness": "antigravity", "mood": "research", "speech": "찾아볼게요", "duration_sec": 3})
            snapshot = request("/api/state")
            assert snapshot["detected_harnesses"] == detected
            stage = snapshot["harnesses"]["antigravity"]
            assert stage["unread_total"] == 1 and stage["mood_override"]["speech"] == "찾아볼게요"
            focused = request("/api/focus", {"session_id": "A"})
            assert focused["focused"] is True and focused["queued"] is True
            queued = request("/api/focus-queue")["requests"]
            assert len(queued) == 1 and queued[0]["conversation_id"] == "A"
            assert request("/api/focus-queue/ack", {"request_id": queued[0]["request_id"]}) == {"ok": True}
            assert request("/api/focus-queue") == {"requests": []}
            assert request("/api/state")["harnesses"]["antigravity"]["unread_total"] == 0
            active[0] += 4
            assert request("/api/state")["harnesses"]["antigravity"]["mood_override"] is None
        finally:
            server.shutdown()
            thread.join(timeout=2)


@pytest.mark.parametrize(("harness", "probe", "value"), [
    ("antigravity", "file", "Programs/antigravity/Antigravity.exe"),
    ("antigravity", "home", ".gemini/antigravity"),
    ("antigravity", "registry", ANTIGRAVITY_KEY.lower()),
    ("antigravity", "process", "Antigravity.EXE"),
    ("claude", "path", "claude"),
    ("claude", "home_file", ".claude/settings.json"),
    ("claude", "home", ".claude"),
    ("claude", "process", "Claude.exe"),
    ("codex", "path", "codex"),
    ("codex", "local_dir", "OpenAI/Codex"),
    ("codex", "data_home", "codex-home"),
    ("codex", "home", ".codex"),
    ("codex", "process", "Codex"),
])
def test_detect_installed_harnesses(tmp_path, harness, probe, value):
    home, local = tmp_path / "user", tmp_path / "local"
    env = {"LOCALAPPDATA": str(local)}
    if probe in {"file", "home_file"}:
        path = (home if probe == "home_file" else local) / value
        path.parent.mkdir(parents=True)
        path.touch()
    elif probe in {"home", "local_dir", "data_home"}:
        parent = {"home": home, "local_dir": local, "data_home": tmp_path}[probe]
        path = parent / value
        path.mkdir(parents=True)
        if probe == "data_home":
            env["CODEX_HOME"] = str(path)
    detected = detect_installed_harnesses(env, home, {value: "found"}.get if probe == "path" else {}.get,
                                          [value] if probe == "process" else (),
                                          [value] if probe == "registry" else ())
    assert set(detected) == set(HARNESSES)
    assert resolve_enabled_harnesses(detected) == [harness]
    assert all(row["installed"] == bool(row["evidence"]) for row in detected.values())


def test_harness_resolution_auto_manual_live_union_and_fallback(tmp_path):
    detected = detect_installed_harnesses({}, tmp_path, {}.get, [], [])
    assert resolve_enabled_harnesses(detected) == list(HARNESSES)
    assert resolve_enabled_harnesses(detected, live_active_harnesses=["codex"]) == ["codex"]
    detected["claude"]["installed"] = True
    assert resolve_enabled_harnesses(detected, live_active_harnesses=["codex"]) == ["claude", "codex"]
    assert resolve_enabled_harnesses(detected, "manual", ["codex"], ["antigravity"]) == ["codex"]
    assert resolve_enabled_harnesses(detected, "manual", []) == ["claude"]


def test_office_roster_caps_and_sorts_sessions_with_read_alerts():
    state = HubState(clock=lambda: 1_000, detector=dict)
    emit(state, "busy-new", "working", "codex", cwd="C:/workspace/garden", updated_at=999)
    emit(state, "busy-old", "working", "codex", updated_at=998)
    emit(state, "complete", "done", updated_at=900)
    emit(state, "read-alert", "needs_input", "claude", updated_at=910, unread=False)
    emit(state, "urgent", "error", "claude", updated_at=920)
    emit(state, "ready", "needs_input", "claude", updated_at=915)
    emit(state, "silent", "done", updated_at=995, unread=False)
    roster = allocate_office_roster(state.snapshot(), HARNESSES, max_chibis=3)
    assert [row["session_id"] for row in roster["actors"]] == ["urgent", "ready", "read-alert"]
    assert [row["session_id"] for row in roster["overflow_sessions"]] == ["complete", "busy-new", "busy-old"]
    assert (roster["overflow_count"], roster["overflow_unread"], roster["overflow_urgent"]) == (3, 1, 0)
    emit(state, "fourth-alert", "needs_input", "claude", updated_at=911)
    emit(state, "fifth-alert", "needs_input", "claude", updated_at=909)
    roster = allocate_office_roster(state.snapshot(), HARNESSES, max_chibis=3)
    assert (roster["overflow_count"], roster["overflow_unread"], roster["overflow_urgent"]) == (5, 2, 1)
    visible = allocate_office_roster(state.snapshot(), HARNESSES, max_chibis=10)["actors"]
    assert next(row for row in visible if row["session_id"] == "busy-new")["display_label"] == "garden"


def test_office_residents_worker_priority_and_compact_aggregation():
    clock = [1_000]
    state = HubState(clock=lambda: clock[0], detector=dict)
    emit(state, "team", "working", title="치비 하이브", swarm_workers=[
        {"conversation_id": "worker", "name": "새싹", "status": "needs_you", "role": "tester"},
        {"conversation_id": "retired", "name": "별빛", "status": "killed"},
    ])
    snapshot = state.snapshot()
    roster = allocate_office_roster(snapshot, HARNESSES, 4)
    assert [row["actor_id"] for row in roster["actors"]] == [
        "session:team", "worker:team:worker", "resident:claude", "resident:codex",
    ]
    lead, worker, resident, _ = roster["actors"]
    assert lead["coordinator"] is True
    assert (worker["worker_id"], worker["display_label"], worker["role_tag"], worker["urgent"]) == (
        "worker", "새싹", "검수", True,
    )
    assert (resident["session_id"], resident["motion"], resident["is_resident"]) == (None, "idle", True)
    assert allocate_office_roster(snapshot, ["codex"])["actors"][0]["character"] == "chatjip"
    clock[0] += 301
    emit(state, "second", "working")
    emit(state, "unread", "done")
    actors = allocate_office_roster(state.snapshot(), HARNESSES, 8, compact_per_harness=True)["actors"]
    assert len(actors) == 3
    assert (actors[0]["badge_count"], actors[0]["badge_unread"], actors[0]["display_label"]) == (2, 1, "젬짱")
    assert actors[0]["session_id"] == "unread"
    assert actors[1]["status"] == actors[2]["status"] == "sleep"


def simulation_from(*statuses):
    state = HubState(clock=lambda: 1000, detector=dict)
    for index, status in enumerate(statuses):
        emit(state, str(index), status, HARNESSES[index % 3])
    enabled = HARNESSES[:min(3, len(statuses))]
    simulation = OfficeSimulation(seed=21)
    simulation.sync(allocate_office_roster(state.snapshot(), enabled)["actors"], 0)
    return simulation


def test_office_simulation_moves_separates_and_flips():
    sim = simulation_from("idle", "idle")
    a, b = sim.agents.values()
    a.x = b.x = .5
    a.y = b.y = .5
    sim.step(.48, .48)
    assert abs(a.x - b.x) > .08
    b.enter("strolling", "carry", .48, (.88, .72))
    right_start = b.x
    sim.step(.3, .78)
    assert b.x > right_start and b.facing_left is False
    b.enter("strolling", "carry", .78, (.25, .8))
    right_end = b.x
    sim.step(.3, 1.08)
    assert b.x < right_end and b.facing_left is True


def test_office_simulation_staggers_work_deliveries_and_returns_to_desk():
    sim = simulation_from("working", "working")
    a, b = sim.agents.values()
    assert 11 <= a.next_action <= 19 and 11 <= b.next_action <= 19
    assert a.next_action != b.next_action
    first = min((a, b), key=lambda agent: agent.next_action)
    now = first.next_action + .05
    sim.step(now, now)
    assert (first.state, first.motion, first.carrying) == ("delivering_docs", "carry", True)
    sim.step(8, now + 8)
    assert now < first.delivered_at < now + 8
    assert (first.state, first.motion, first.carrying) == ("at_desk", "working", False)


def test_office_simulation_done_carries_then_hops_on_arrival():
    sim = simulation_from("done")
    agent = next(iter(sim.agents.values()))
    assert (agent.state, agent.motion, agent.carrying) == ("delivering_done", "carry", True)
    sim.step(.2, .2)
    assert agent.y > .20 and agent.y < agent.ty
    sim.step(1.8, 2)
    assert (agent.state, agent.motion, agent.carrying, agent.moving) == ("celebrating", "done", False, False)
    assert .2 < agent.delivered_at == agent.hop_at <= 2


def test_full_office_couriers_reach_lounge_and_inbox():
    state = HubState(clock=lambda: 1000, detector=dict)
    for index in range(10):
        emit(state, str(index), "working", HARNESSES[index % 3])
    sim = OfficeSimulation()
    sim.sync(allocate_office_roster(state.snapshot(), HARNESSES, max_chibis=10)["actors"], 0)
    for frame in range(1, 801):
        sim.step(.05, frame * .05)
    assert len(sim.agents) == 10
    assert all(agent.delivered_at > 0 and agent.tx <= 1 and agent.ty <= 1 for agent in sim.agents.values())


def test_office_residents_exchange_chat_and_nap_after_quiet():
    sim = simulation_from("idle", "idle", "idle")
    for frame in range(1, 401):
        sim.step(.05, frame * .05)
        chatting = [agent for agent in sim.agents.values() if agent.state == "chatting"]
        if chatting:
            break
    assert len(chatting) == 2
    assert chatting[0].chat_partner == chatting[1].actor_id
    assert chatting[0].resume_at - chatting[0].state_since == 4
    assert all(agent.speech for agent in chatting)
    actors = [{**agent.actor, "motion": "sleep", "status": "sleep"} for agent in sim.agents.values()]
    now = frame * .05
    sim.sync(actors, now)
    sim.step(12, now + 12)
    assert all(agent.state == "sleep" and agent.chat_partner is None for agent in sim.agents.values())


def test_focus_exact_worker_and_codex_and_preserves_shared_terminal_unread():
    state = HubState(detector=dict)
    emit(state, "team", "working", conversation_id="team", hwnd=9,
         swarm_workers=[{"conversation_id": "worker", "status": "needs_you", "unread_posts": 1}])
    emit(state, "codex-thread", "done", "codex")
    emit(state, "claude-one", "needs_input", "claude", hwnd=8)
    emit(state, "claude-two", "error", "claude", hwnd=8)
    dispatches = []
    def open_thread(ident):
        dispatches.append(ident)
        return True

    focus = FocusManager(state, resolve=lambda row: row["hwnd"], activate=lambda hwnd: True, open_thread=open_thread)
    worker = focus.focus("team", "worker")
    assert worker["queued"] is True
    assert state.pending_focus()[0]["conversation_id"] == "worker"
    assert state.ack_focus(worker["request_id"])
    assert state.get_session("team")["swarm_workers"][0]["unread_posts"] == 0
    assert focus.focus("codex-thread")["focused"] and dispatches == ["codex-thread"]
    assert not state.get_session("codex-thread")["unread"]
    assert focus.focus("claude-one")["focused"] is True
    assert state.get_session("claude-one")["unread"] is False
    assert state.get_session("claude-two")["unread"] is True


@pytest.mark.parametrize("character", ["gemhwang", "claude", "chatjip"])
def test_office_skit_catalog_and_nonrepeating_shuffle(character):
    from random import Random

    from ui.office_skits import PARTNER_SKITS, SKITS, ShuffleDeck, skits_for_character
    from ui.skit_renderer import EFFECTS, PROPS

    cards = skits_for_character(character)
    assert len(cards) >= 120
    assert sum(card.character is None for card in cards) >= 95
    assert sum(card.character == character for card in cards) >= 25
    assert len(PARTNER_SKITS) >= 20 and len(PROPS) >= 35
    assert len({card.skit_id for card in SKITS}) == len(SKITS)
    assert len({card.title for card in cards}) == len(cards)
    assert all(any("가" <= symbol <= "힣" for symbol in card.title) for card in cards)
    assert all(card.category in {"coding", "research", "terminal", "done", "alert", "idle", "collab"}
               for card in cards)
    for card in cards:
        assert card.line(character)
        if card.partner_steps:
            assert card.line(character, partner=True)
            assert [step.seconds for step in card.steps] == [step.seconds for step in card.partner_steps]
        for phases in (card.steps, card.partner_steps) if card.partner_steps else (card.steps,):
            assert 2 <= len(phases) <= 4 and 3.5 <= sum(step.seconds for step in phases) <= 8.5
            assert any(step.speak for step in phases)
            assert any(step.move != "hold" for step in phases)
            for step in phases:
                assert step.prop in PROPS and step.effect in EFFECTS
                assert step.motion in {"idle", "working", "research", "done", "alert", "sleep", "carry"}
                assert step.seconds > 0 and step.speed > 0

    deck = ShuffleDeck(Random(22))
    deals = [deck.draw(cards) for _ in range(2 * len(cards))]
    assert len(set(deals[:len(cards)])) == len(set(deals[len(cards):])) == len(cards)
    assert all(a != b for a, b in zip(deals, deals[1:]))


def test_office_context_decks_and_skit_chase_flips():
    from ui.office_skits import SKIT_BY_ID
    from ui.office_sim import CONTEXTS

    sim = simulation_from("working")
    agent = next(iter(sim.agents.values()))
    for motion, categories in CONTEXTS.items():
        agent.actor["motion"] = motion
        cards = tuple(sim._solo_cards(agent))
        assert cards and all(card.category in categories for card in cards)
        assert len({agent.deck.draw(cards) for _ in cards}) == len(cards)
    agent.actor["motion"] = "working"
    agent.x, agent.y = .49, .64
    assert sim.start_skit(agent, 0, SKIT_BY_ID["bug_net"])
    active = agent.skit
    seen, phases, facing = [], set(), set()
    for frame in range(1, 301):
        now = frame / 60
        sim.step(1 / 60, now)
        if agent.skit is active:
            phases.add(active.phase)
            seen.append(active.step.prop)
            if active.step.move == "chase_target" and agent.moving:
                facing.add(agent.facing_left)
        else:
            break
    assert phases == {0, 1, 2} and {"flying_bug", "bug_net"} <= set(seen)
    assert facing == {False, True}
    assert agent.behavior == "working" and agent.skit is None


@pytest.mark.parametrize("skit_id, exchange, receipt", [
    ("paper_plane", "paper_plane", "lgtm_stamp"),
    ("high_five", "high_five", "medal_ribbon"),
    ("coffee_delivery", "espresso_shot", "coffee_iv"),
    ("battery_rescue", "usb_plug", "battery_low"),
])
def test_office_partner_actions_share_clock_and_cancel(skit_id, exchange, receipt):
    from ui.office_skits import SKIT_BY_ID

    sim = simulation_from("idle", "idle")
    sender, receiver = sim.agents.values()
    assert sim.start_skit(sender, 0, SKIT_BY_ID[skit_id], receiver)
    assert (sender.skit.partner, receiver.skit.partner) == (receiver.actor_id, sender.actor_id)
    sim.step(2, 2)
    assert sender.skit.step.prop == exchange and sender.skit.phase == receiver.skit.phase == 1
    assert sender.skit.started == receiver.skit.started
    assert not sender.facing_left and receiver.facing_left
    sim.step(2, 4)
    assert receiver.skit.phase == 2 and receiver.skit.step.prop == receipt and receiver.speech
    updated = {**sender.actor, "motion": "alert", "status": "needs_input"}
    sim.sync([updated, receiver.actor], 4)
    assert sender.skit is receiver.skit is None
    assert sender.behavior == "alert" and receiver.behavior == "idle"


def test_office_automatically_picks_collaborative_skit():
    sim = simulation_from("idle", "idle", "idle")
    for frame in range(1, 801):
        sim.step(.05, frame * .05)
        paired = [agent for agent in sim.agents.values() if agent.skit and agent.skit.partner]
        if paired:
            break
    assert len(paired) == 2
    assert paired[0].skit.skit == paired[1].skit.skit
    assert paired[0].skit.play_start == paired[1].skit.play_start


def test_office_vector_props_and_speech_geometry_render(monkeypatch):
    from PySide6.QtCore import QPointF, QRectF
    from PySide6.QtGui import QImage, QPainter, QPainterPath
    from PySide6.QtWidgets import QApplication

    from ui.office_scene import BACK, PROPS as OFFICE_PROPS, WIDTH
    from ui.skit_renderer import EFFECTS, MAX_PARTICLES, PROPS, paint_effect
    from ui.stage_widget import speech_geometry

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    assert app
    canvas = QImage(120, 120, QImage.Format.Format_ARGB32_Premultiplied)
    canvas.fill(0)
    with QPainter(canvas) as painter:
        painter.translate(60, 60)
        for draw in PROPS.values():
            for phase in range(4):
                painter.save()
                draw(painter, .63, .36, phase)
                painter.restore()
        for effect in EFFECTS:
            paint_effect(painter, effect, .63, .36, 1)
    assert MAX_PARTICLES == 5 and canvas.pixelColor(60, 60).alpha()

    desks = [item for item in OFFICE_PROPS if item[1] == "desk"]
    assert len(desks) == 4 and len({item[2][1] for item in desks}) == 1
    assert all(45 <= item[4] <= 55 for item in desks)
    head = QRectF(WIDTH - 138, BACK + 29, 58, 45)
    anchor = QPointF(WIDTH - 21, BACK + 74)
    assert speech_geometry(anchor, 90, [head]) is None
    rect, tail = speech_geometry(anchor, 70, [head])
    assert rect.top() == anchor.y() - 26 and 0 <= rect.left() < rect.right() <= WIDTH
    assert tail.at(2) == anchor and not rect.intersects(head)
    path = QPainterPath()
    path.addPolygon(tail)
    assert not path.intersects(head)
    assert speech_geometry(anchor, 90, [QRectF(0, BACK, WIDTH, 120)]) is None


def test_mcp_tools_list_wire_budget():
    from mcp_server.chibi_mood_mcp import handle

    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    process = subprocess.run([sys.executable, "-B", str(ROOT / "mcp_server/chibi_mood_mcp.py")],
                             input=json.dumps(request) + "\n", capture_output=True, text=True, timeout=8)
    assert process.returncode == 0, process.stderr
    assert len(process.stdout.strip()) <= 1100
    result = json.loads(process.stdout)
    assert result == handle(request)
    tools = {entry["name"]: entry["inputSchema"] for entry in result["result"]["tools"]}
    assert set(tools) == {"chibi_start", "chibi_done", "set_chibi_mood"}
    assert tools["chibi_start"]["required"] == tools["chibi_done"]["required"] == ["h"]
    assert tools["chibi_done"]["properties"]["need"] == {"type": "boolean"}


def test_mcp_session_calls_reuse_hook_session_and_keep_window(monkeypatch):
    from mcp_server import chibi_mood_mcp as mcp

    now = [1000]
    state = HubState(clock=lambda: now[0], detector=dict)
    emit(state, "hook-session", "working", "claude", hwnd=910, pid=91, window_title="터미널",
         activity_kind="coding", title="기존 작업")
    emit(state, "unrelated", "working", "claude", hwnd=920, pid=92, updated_at=999)
    server = HubServer(state, port=0, token="d" * 48)
    server.start()
    monkeypatch.setattr(mcp, "endpoint", lambda: (server.server_port, server.token))
    monkeypatch.setattr(mcp, "parent_window", lambda _pid: (910, 999, "do not overwrite"))
    monkeypatch.setattr(mcp, "candidate_window", lambda _event: None)

    def call(name, **arguments):
        return mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                           "params": {"name": name, "arguments": arguments}})

    ok = {"content": [{"type": "text", "text": "ok"}]}
    try:
        assert call("chibi_start", h="claude", t="작업 점검", k="research")["result"] == ok
        row = state.get_session("hook-session")
        assert (row["status"], row["activity_kind"], row["title"]) == ("working", "research", "작업 점검")
        assert (row["hwnd"], row["pid"], row["window_title"]) == (910, 91, "터미널")
        now[0] += 1
        assert call("chibi_done", h="claude", m="끝냈습니다.", need=False)["result"] == ok
        actor = allocate_office_roster(state.snapshot(), HARNESSES)["actors"][0]
        assert (actor["session_id"], actor["motion"], actor["urgent"], actor["unread"]) == (
            "hook-session", "done", False, True)
        assert state.get_session("hook-session")["speech"] == "끝냈습니다."
        now[0] += 1
        assert call("chibi_done", h="claude", need=True, s="mcp:claude")["result"] == ok
        row = state.get_session("hook-session")
        assert row["status"] == "needs_input" and row["unread"] is True
        actor = allocate_office_roster(state.snapshot(), HARNESSES)["actors"][0]
        assert (actor["motion"], actor["urgent"], actor["unread"]) == ("alert", True, True)
        assert state.get_session("mcp:claude") is None
        assert state.get_session("unrelated")["status"] == "working"
        assert call("chibi_done", h="claude", need=1)["error"]["code"] == -32602

        assert call("chibi_start", h="codex", k="terminal")["result"] == ok
        assert state.get_session("mcp:codex")["hwnd"] == 910
        assert call("chibi_done", h="codex", s="explicit-thread")["result"] == ok
        assert state.get_session("explicit-thread")["status"] == "done"
        assert state.get_session("mcp:codex")["status"] == "working"
        assert call("set_chibi_mood", harness="codex", mood="research", speech="확인했어.",
                    duration_sec=3)["result"] == ok
        assert state.snapshot()["harnesses"]["codex"]["mood_override"]["speech"] == "확인했어."

        now[0] += 601
        assert call("chibi_start", h="claude")["result"] == ok
        assert state.get_session("mcp:claude")["status"] == "working"
    finally:
        server.shutdown()
        server.server_close()


def test_mcp_implicit_done_stays_on_started_session_without_hwnd():
    now = [1000]
    state = HubState(clock=lambda: now[0], detector=dict)
    emit(state, "hook-a", "working", "antigravity")
    started = state.ingest_mcp({"harness": "antigravity", "status": "working", "activity_kind": "coding"})
    assert started["session_id"] == "hook-a"
    now[0] += 5
    emit(state, "hook-b", "working", "antigravity")
    result = state.ingest_mcp({"harness": "antigravity", "status": "done", "unread": True})
    assert result["session_id"] == "hook-a" and result["unread"]
    assert state.get_session("hook-b")["status"] == "working"


@pytest.mark.parametrize("theme", ["office", "transparent"])
def test_offscreen_office_demo_exercises_skit_and_hud_layout(monkeypatch, theme):
    from PySide6.QtGui import QFontDatabase, QImage
    from PySide6.QtWidgets import QApplication

    from ui.app import DemoFocus, cue_office, demo_state
    from ui.office_scene import BACK, WIDTH
    from ui.stage_widget import StageWidget

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    if sys.platform == "win32":
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/malgun.ttf")
    state = demo_state()
    stage = StageWidget(state, DemoFocus(state), persistent=False, frozen=True, theme=theme)
    try:
        cue_office(stage)
        canvas = QImage(stage.size(), QImage.Format.Format_ARGB32_Premultiplied)
        canvas.fill(0)
        stage.render(canvas)
        assert app and stage.roster["overflow_count"] == 1
        assert stage.overflow_rect.top() > BACK and stage.overflow_rect.right() < WIDTH - 90
        assert len(stage.speech_layout) == 3
        for _, bubble, tail in stage.speech_layout:
            assert bubble.top() == pytest.approx(tail.at(2).y() - 26)
            assert bubble.left() >= 5 and bubble.right() <= WIDTH - 5
        props = {agent.skit.step.prop for agent in stage.sim.agents.values() if agent.skit}
        assert {"rubber_duck", "fire_extinguisher", "bug_net", "paper_plane", "lgtm_stamp"} <= props
        seated = [agent for agent in stage.sim.agents.values() if agent.y == .20]
        assert len(seated) == 2 and all(agent.motion == "working" for agent in seated)
    finally:
        stage.close()
