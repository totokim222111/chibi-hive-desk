"""In-memory state shared by the desktop, watchers and loopback API."""

from collections import Counter
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from math import isfinite
from pathlib import PureWindowsPath
from threading import RLock
from time import monotonic, time
from uuid import uuid4

from hub.activity import activity_for
from hub.detect import HARNESSES, detect_installed_harnesses

STATUSES = {"working", "needs_input", "done", "error", "idle", "sleep"}
ACTIVITIES = {"coding", "research", "terminal", "thinking", "idle"}
ALERTS = {"needs_input", "error"}
NOTIFICATIONS = ALERTS | {"done"}
MOODS = {"idle", "working", "research", "done", "alert", "sleep"}
STALE_SEC = 20 * 60
READ_TTL_SEC = 24 * 60 * 60
OFFICE_QUIET_SEC = 5 * 60
MCP_SESSION_WINDOW = 10 * 60
CHARACTER_IDS = {"antigravity": "gemhwang", "claude": "claude", "codex": "chatjip"}
CHARACTER_NAMES = {"antigravity": "젬짱", "claude": "클로드짱", "codex": "지피짱"}
WORKER_STATUS = {"working": "working", "needs_you": "needs_input", "waiting": "idle", "killed": "sleep"}
WORKER_ROLES = {
    "coordinator": "조율", "leader": "조율", "coder": "구현", "implementer": "구현",
    "researcher": "조사", "reviewer": "검수", "tester": "검수", "worker": "작업자",
}


def session_order(session):
    if session["unread"] and session["status"] in ALERTS:
        rank = 0
    elif session["unread"] and session["status"] == "done":
        rank = 1
    elif session["status"] == "working":
        rank = 2
    else:
        rank = 3
    return rank, -session["updated_at"]


def office_session_order(session):
    rank = 0 if session["status"] in ALERTS else session_order(session)[0]
    return rank, -session["updated_at"], session["session_id"]


def live_office_session(session):
    if session.get("is_worker"):
        return session["status"] == "working"
    return bool(session["unread"] or session["status"] in ALERTS | {"working"})


def office_worker_rows(snapshot):
    parents = {row["session_id"]: row for row in snapshot["sessions"] if row["harness"] == "antigravity"}
    groups = {group["session_id"]: group["workers"] for group in snapshot.get("swarm", ())}
    for ident, parent in parents.items():
        for worker in groups.get(ident, parent.get("swarm_workers", ())):
            worker_id = worker.get("conversation_id")
            if not worker_id:
                continue
            status = WORKER_STATUS.get(worker.get("status"), "idle")
            role = worker.get("role", "")
            yield {
                **parent, "worker_id": worker_id, "status": status,
                "title": worker.get("name") or "팀 작업자",
                "activity_kind": ("research" if role in {"researcher", "reviewer", "조사", "검수"} else "coding")
                if status == "working" else "idle",
                "detail": worker.get("activity", ""), "speech": "",
                "unread": bool(worker.get("unread_posts") or
                               (status == "needs_input" and "read_through" not in worker)),
                "role_tag": WORKER_ROLES.get(role.casefold(), role or "작업자"),
                "coordinator": False,
            }


def _office_actor(harness, status, row=None):
    data = row or {}
    worker_id = data.get("worker_id")
    is_worker = bool(data.get("is_worker"))
    session_id = data.get("session_id")
    unread = False if is_worker else bool(data.get("unread"))
    activity = data.get("activity_kind", "idle")
    motion = ("alert" if status in ALERTS and unread else "idle" if status in ALERTS
              else "research" if status == "working" and activity == "research" else status)
    label = data["title"] if worker_id else ("워커" if is_worker else CHARACTER_NAMES[harness])
    return {
        "actor_id": f"worker:{session_id}:{worker_id}" if worker_id
        else f"session:{session_id}" if session_id else f"resident:{harness}",
        "harness": harness, "character": CHARACTER_IDS[harness], "session_id": session_id,
        "worker_id": worker_id, "is_worker": is_worker, "display_label": label,
        "role_tag": data.get("role_tag", "워커" if is_worker else ("조율" if data.get("swarm_workers") else "")),
        "status": status, "activity_kind": activity, "motion": motion,
        "unread": unread, "urgent": unread and status in ALERTS,
        "badge_count": 0, "badge_unread": 0, "detail": data.get("detail", ""),
        "speech": data.get("speech", ""), "is_resident": row is None,
        "coordinator": bool(data.get("swarm_workers") and not worker_id),
    }


def allocate_office_roster(snapshot, enabled_harnesses, max_chibis=6, compact_per_harness=False):
    enabled = [harness for harness in HARNESSES if harness in enabled_harnesses]
    limit = max(3, min(10, max_chibis)) if type(max_chibis) is int else 6
    sessions = [row for row in snapshot["sessions"] if row["harness"] in enabled]
    active = sorted((row for row in sessions if live_office_session(row)), key=office_session_order)
    workers = sorted(
        (row for row in office_worker_rows(snapshot)
         if row["harness"] in enabled and row["status"] in {"working", "needs_input"}),
        key=lambda row: (-row["updated_at"], row["worker_id"]),
    )
    as_of = snapshot.get("as_of", time())
    actors = []
    overflow = []
    if not compact_per_harness:
        # Worker visits yield to active sessions. Unread history with any other status follows workers.
        busy = [row for row in active if office_session_order(row)[0] < 3]
        history = [row for row in active if office_session_order(row)[0] == 3]
        visible = (busy + workers + history)[:limit]
        visible_ids = {row["session_id"] for row in visible if not row.get("worker_id")}
        overflow = [row for row in active if row["session_id"] not in visible_ids]
        actors = [_office_actor(row["harness"], row["status"], row) for row in visible]
    for harness in enabled:
        rows = [row for row in active if row["harness"] == harness]
        summary = snapshot.get("harnesses", {}).get(harness, {})
        newest = max((row["updated_at"] for row in sessions if row["harness"] == harness),
                     default=snapshot.get("started_at", as_of))
        resident_status = "sleep" if as_of - newest > OFFICE_QUIET_SEC else "idle"
        if compact_per_harness:
            members = rows + [row for row in workers if row["harness"] == harness]
            lead = next((row for row in members if row["unread"]), members[0] if members else None)
            actor = _office_actor(harness, lead["status"] if lead else resident_status, lead)
            actor.update(actor_id=f"compact:{harness}", display_label=CHARACTER_NAMES[harness],
                         badge_count=summary.get("active_count", sum(r["status"] == "working" for r in rows)),
                         badge_unread=summary.get("unread_total", sum(r["unread"] for r in rows)),
                         aggregated=len(members) > 1)
            actors.append(actor)
        elif not rows and len(actors) < limit:
            actors.append(_office_actor(harness, resident_status))
    visible_counts = {harness: sum(actor["harness"] == harness for actor in actors) for harness in enabled}
    rows_by_id = {row["session_id"]: row for row in active}
    for actor in actors:
        harness = actor["harness"]
        if not compact_per_harness and not actor["worker_id"] and not actor.get("is_worker") and visible_counts[harness] > 1:
            row = rows_by_id.get(actor["session_id"])
            if row:
                label = row.get("title", "").strip() or PureWindowsPath(row.get("cwd", "")).name or CHARACTER_NAMES[harness]
                actor["display_label"] = label if len(label) <= 26 else label[:25] + "…"
        mood = snapshot.get("harnesses", {}).get(harness, {}).get("mood_override")
        if mood and not actor["unread"] and not actor["worker_id"] and not actor.get("is_worker"):
            actor.update(motion=mood["mood"], speech=mood["speech"], mood_started_at=mood["started_at"])
    labels = Counter((actor["harness"], actor["display_label"]) for actor in actors)
    duplicates = Counter()
    for actor in actors:
        key = actor["harness"], actor["display_label"]
        if labels[key] > 1 and actor["session_id"]:
            duplicates[key] += 1
            actor["display_label"] += f" · {duplicates[key]}"
    return {"actors": actors, "overflow_sessions": overflow, "overflow_count": len(overflow),
            "overflow_unread": sum(row["unread"] for row in overflow),
            "overflow_urgent": sum(row["unread"] and row["status"] in ALERTS for row in overflow),
            "enabled_harnesses": enabled}


@dataclass
class Session:
    session_id: str
    harness: str
    title: str = ""
    cwd: str = ""
    status: str = "idle"
    activity_kind: str = "idle"
    detail: str = ""
    speech: str = ""
    hwnd: int | None = None
    window_title: str = ""
    pid: int | None = None
    conversation_id: str = ""
    swarm_workers: list = field(default_factory=list)
    updated_at: float = 0
    completed_at: float | None = None
    unread: bool = False
    is_worker: bool = False
    role_tag: str = ""


class HubState:
    def __init__(self, clock=time, detector=detect_installed_harnesses):
        self.clock = clock
        self.started_at = clock()
        self.detector = detector
        self.detected_harnesses = {}
        self.next_detection = 0
        self.lock = RLock()
        self.sessions = {}
        self.moods = {}
        self.focus_requests = {}
        self.mcp_sessions = {}

    def ingest_mcp(self, event):
        harness = event.get("harness")
        if harness not in HARNESSES:
            raise ValueError("invalid harness")
        default = f"mcp:{harness}"
        session_id = event.get("session_id", default)
        with self.lock:
            event = dict(event, session_id=session_id)
            binding = None
            if session_id == default:
                now = self.clock()
                cutoff = now - MCP_SESSION_WINDOW
                hwnd = event.get("hwnd")
                key = (harness, hwnd if type(hwnd) is int else None)
                recent = [row for row in self.sessions.values()
                          if row.harness == harness and row.updated_at >= cutoff
                          and not row.session_id.startswith("mcp:")]
                if recent:
                    bound_id, bound_at = self.mcp_sessions.get(key, (None, 0))
                    followup = event.get("status") in NOTIFICATIONS and bound_at >= cutoff
                    row = max(recent, key=lambda row: (followup and row.session_id == bound_id,
                                                      bool(hwnd and row.hwnd == hwnd),
                                                      row.status == "working", row.updated_at))
                    binding = key, row.session_id, now
                    event["session_id"] = row.session_id
                    for key in ("hwnd", "pid", "window_title"):
                        if getattr(row, key):
                            event.pop(key, None)
            if event.get("status") == "working" and "activity_kind" not in event:
                previous = self.sessions.get(event["session_id"])
                if previous is None or previous.activity_kind == "idle":
                    event["activity_kind"] = "coding"
            result = self.ingest(event)
            if binding:
                key, bound_id, bound_at = binding
                self.mcp_sessions[key] = bound_id, bound_at
            return result

    def ingest(self, event):
        session_id, harness = event.get("session_id"), event.get("harness")
        if not isinstance(session_id, str) or not session_id or len(session_id) > 180 or harness not in HARNESSES:
            raise ValueError("invalid session_id or harness")
        status, activity = event.get("status"), event.get("activity_kind")
        if status is not None and (not isinstance(status, str) or status not in STATUSES):
            raise ValueError("invalid status")
        if activity is not None and (not isinstance(activity, str) or activity not in ACTIVITIES):
            raise ValueError("invalid activity_kind")
        updated = event.get("updated_at", self.clock())
        if type(updated) not in (int, float) or not isfinite(updated) or updated < 0:
            raise ValueError("invalid updated_at")
        updated = min(updated, self.clock())
        with self.lock:
            session = self.sessions.get(session_id)
            if session is None:
                session = self.sessions[session_id] = Session(session_id, harness)
            elif session.harness != harness:
                raise ValueError("session belongs to another harness")

            # Older watcher metadata can enrich a hook event without undoing it.
            current = updated >= session.updated_at
            for key, limit in (("title", 200), ("cwd", 1400), ("window_title", 240), ("conversation_id", 180), ("role_tag", 60)):
                value = event.get(key)
                if isinstance(value, str) and value and (current or not getattr(session, key)):
                    setattr(session, key, value[:limit])
            if event.get("is_worker") is True:
                session.is_worker = True
                if not session.role_tag:
                    session.role_tag = "워커"
                if not session.title:
                    session.title = "워커"
            for key in ("hwnd", "pid"):
                value = event.get(key)
                if type(value) is int and 0 < value < (1 << 63) and (current or not getattr(session, key)):
                    setattr(session, key, value)
            workers = event.get("swarm_workers")
            if isinstance(workers, list):
                previous = {worker.get("conversation_id"): worker for worker in session.swarm_workers}
                session.swarm_workers = []
                for row in workers[:64]:
                    if not isinstance(row, dict):
                        continue
                    worker = {key: row[key][:180] for key in
                              ("conversation_id", "name", "role", "model", "status", "activity")
                              if isinstance(row.get(key), str)}
                    for key in ("unread_posts", "post_count"):
                        count = row.get(key)
                        worker[key] = max(0, min(1_000_000, count)) if type(count) is int else 0
                    session.swarm_workers.append(worker)
                for worker in session.swarm_workers:
                    old = previous.get(worker.get("conversation_id"), {})
                    if old.get("read_through", -1) >= worker.get("post_count", 0):
                        worker.update(unread_posts=0, read_through=old["read_through"])
            if not current or (status is None and activity is None and not any(k in event for k in ("detail", "speech")) and session.updated_at):
                return asdict(session)

            old_status = session.status
            if status is not None:
                session.status = status
            session.updated_at = updated
            if activity is not None:
                session.activity_kind = activity
            if session.status != "working":
                session.activity_kind = "idle"
            for key, limit in (("detail", 240), ("speech", 120)):
                if isinstance(event.get(key), str):
                    setattr(session, key, event[key][:limit])
                elif session.status != old_status:
                    setattr(session, key, "")
            if session.status == "done":
                if old_status != "done" or session.completed_at is None:
                    session.completed_at = updated
            else:
                session.completed_at = None
            if session.is_worker:
                session.unread = False
            elif session.status not in NOTIFICATIONS:
                session.unread = False
            elif old_status != session.status or event.get("new_notification") is True:
                session.unread = event.get("unread", True) is True
            return asdict(session)

    def maintain(self):
        now = self.clock()
        with self.lock:
            for key, session in list(self.sessions.items()):
                age = now - session.updated_at
                if session.status == "working" and age > STALE_SEC:
                    session.status = session.activity_kind = "idle"
                    session.detail = session.speech = ""
                if not session.unread and age > READ_TTL_SEC:
                    del self.sessions[key]
            self.moods = {key: val for key, val in self.moods.items() if val["expires_at"] > now}
            self.focus_requests = {key: val for key, val in self.focus_requests.items() if val["expires_at"] > now}
            self.mcp_sessions = {key: val for key, val in self.mcp_sessions.items()
                                 if now - val[1] <= MCP_SESSION_WINDOW}

    def _mark(self, predicate):
        with self.lock:
            count = 0
            for session in self.sessions.values():
                if predicate(session):
                    count += int(session.unread)
                    session.unread = False
            return count

    def mark_read(self, session_id, through=None):
        return self._mark(lambda s: s.session_id == session_id and (through is None or s.updated_at <= through))

    def mark_harness_read(self, harness):
        return self._mark(lambda s: s.harness == harness)

    def mark_read_by_hwnd(self, hwnd):
        return self._mark(lambda s: bool(hwnd) and s.hwnd == hwnd)

    def mark_worker_read(self, conversation_id):
        with self.lock:
            for session in self.sessions.values():
                for worker in session.swarm_workers:
                    if worker.get("conversation_id") == conversation_id:
                        worker.update(unread_posts=0, read_through=worker.get("post_count", 0))

    def get_session(self, session_id):
        self.maintain()
        with self.lock:
            session = self.sessions.get(session_id)
            return asdict(session) if session else None

    def set_mood(self, harness, mood, speech="", duration_sec=8):
        if harness not in HARNESSES or not isinstance(mood, str) or mood not in MOODS or not isinstance(speech, str):
            raise ValueError("invalid mood")
        if type(duration_sec) not in (float, int) or not isfinite(duration_sec) or not 0 < duration_sec <= 60:
            raise ValueError("duration_sec must be within (0, 60]")
        now = self.clock()
        with self.lock:
            self.moods[harness] = {"mood": mood, "speech": speech[:120], "started_at": now, "expires_at": now + duration_sec}

    def queue_focus(self, conversation_id, session=None):
        self.maintain()
        with self.lock:
            # A newer user click supersedes earlier pending navigation.
            self.focus_requests.clear()
            request_id = uuid4().hex
            self.focus_requests[request_id] = {
                "request_id": request_id, "conversation_id": conversation_id,
                "session_id": session["session_id"] if session else None,
                "through": session["updated_at"] if session else None,
                "expires_at": self.clock() + 15,
            }
            return request_id

    def pending_focus(self):
        self.maintain()
        with self.lock:
            return [{key: val[key] for key in ("request_id", "conversation_id", "expires_at")} for val in self.focus_requests.values()]

    def ack_focus(self, request_id):
        self.maintain()
        with self.lock:
            row = self.focus_requests.pop(request_id, None)
            if not row:
                return False
            self.mark_worker_read(row["conversation_id"])
            if row["session_id"]:
                self.mark_read(row["session_id"], row["through"])
            return True

    def snapshot(self):
        self.maintain()
        with self.lock:
            if monotonic() >= self.next_detection:
                self.detected_harnesses = self.detector()
                self.next_detection = monotonic() + 30
            detected = deepcopy(self.detected_harnesses)
            sessions = sorted((asdict(s) for s in self.sessions.values()), key=session_order)
            moods = deepcopy(self.moods)
        harnesses = {}
        swarm = []
        for harness in HARNESSES:
            rows = [s for s in sessions if s["harness"] == harness]
            active = [s for s in rows if s["status"] == "working"]
            done = sum(s["status"] == "done" and s["unread"] for s in rows)
            alerts = sum(s["status"] in ALERTS and s["unread"] for s in rows)
            if alerts:
                motion = "alert"
            elif active:
                motion = "research" if active[0]["activity_kind"] == "research" else "working"
            elif done:
                motion = "done"
            else:
                motion = "sleep" if rows and rows[0]["status"] == "sleep" else "idle"
            harnesses[harness] = {
                "active_count": len(active), "unread_done_count": done,
                "unread_alert_count": alerts, "unread_total": done + alerts,
                "primary_motion": motion, "mood_override": moods.get(harness),
                "most_urgent_unread_session": next((s for s in rows if s["unread"]), None),
                "sessions": rows,
            }
            swarm.extend({"session_id": s["session_id"], "workers": s["swarm_workers"]} for s in rows if s["swarm_workers"])
        return {"harnesses": harnesses, "sessions": sessions, "swarm": swarm,
                "detected_harnesses": detected, "as_of": self.clock(), "started_at": self.started_at}
