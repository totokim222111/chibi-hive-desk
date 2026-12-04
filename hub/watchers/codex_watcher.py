"""Observe Codex rollouts and delegated CLI logs without changing Codex."""

from dataclasses import dataclass, field
import os
from pathlib import Path
from time import time

from hub.state import STALE_SEC, activity_for
from hub.watchers.common import JsonlCursor, newest, stamp


@dataclass
class Rollout:
    cursor: JsonlCursor = field(default_factory=JsonlCursor)
    baseline: int = 0
    session_id: str = ""
    cwd: str = ""
    status: str = "idle"
    turn_id: str = ""
    live_turn: bool = False
    updated: float = 0
    detail: str = ""
    activity: str = "idle"
    unread: bool = False


class CodexWatcher:
    def __init__(self, state, roots=None, delegated=None, clock=time):
        self.state = state
        self.clock = clock
        self.started = clock()
        if roots is not None:
            self.roots = tuple(roots)
        else:
            candidates = []
            codex_home = os.environ.get("CODEX_HOME")
            if codex_home:
                candidates.append(Path(codex_home) / "sessions")
            candidates.append(Path.home() / ".codex/sessions")
            seen = []
            for cand in candidates:
                if cand not in seen:
                    seen.append(cand)
            self.roots = tuple(seen)
        self.delegated = delegated if delegated is not None else Path.home() / ".claude/codex/runs"
        self.selected = self.discover()
        self.initial_sizes = {p: info.st_size for p, info, _ in self.selected}
        self.files = {}
        self.next_discovery = self.started

    def discover(self):
        rollouts = (p for root in self.roots for p in root.rglob("rollout-*.jsonl"))
        direct = newest(rollouts, 36)
        delegated = newest(self.delegated.glob("*/events.jsonl"), 20)
        return [(p, s, True) for p, s in delegated] + [(p, s, False) for p, s in direct]

    def poll(self):
        now = self.clock()
        if now >= self.next_discovery:
            self.selected = self.discover()
            self.next_discovery = now + 4
            self.files = {p: self.files[p] for p, _, _ in self.selected if p in self.files}
        delegated_ids = set()
        for path, _, delegated in self.selected:
            try:
                info = path.stat()
            except OSError:
                continue
            item = self.files.get(path)
            if item is None:
                baseline = self.initial_sizes.pop(path, info.st_size if info.st_mtime <= self.started else 0)
                item = self.files[path] = Rollout(baseline=min(baseline, info.st_size))
            reset, entries = item.cursor.read(path, info)
            if reset and item.session_id:
                item = self.files[path] = Rollout(cursor=item.cursor)
            original_status, original_update = item.status, item.updated
            for end, row in entries:
                fallback = info.st_mtime if end > item.baseline else min(info.st_mtime, self.started)
                updated = stamp(row.get("timestamp"), fallback)
                live = end > item.baseline and updated >= self.started
                self.parse(item, row, max(item.updated, updated), live, delegated)
            if item.session_id and delegated:
                delegated_ids.add(item.session_id)
            if not item.session_id:
                continue
            is_worker = delegated or item.session_id in delegated_ids
            if not delegated and item.session_id in delegated_ids:
                # Delegated runs are already tracked from runs/*/events.jsonl as worker actors without '!'.
                continue
            if not item.updated or (item.updated == original_update and item.status == original_status and not reset):
                continue
            status = item.status
            if status == "working" and now - item.updated > STALE_SEC:
                status = "idle"
            unread = False if is_worker else item.unread
            payload = {
                "harness": "codex", "session_id": item.session_id, "cwd": item.cwd,
                "status": status, "activity_kind": item.activity,
                "detail": item.detail if status != "idle" else "", "updated_at": item.updated,
                "unread": unread,
                "new_notification": (not is_worker) and status == original_status and unread and item.updated > original_update,
                "is_worker": is_worker,
            }
            if is_worker:
                payload["role_tag"] = "워커"
                payload["title"] = "워커"
            self.state.ingest(payload)

    @staticmethod
    def parse(item, row, updated, live, delegated):
        category = row.get("type")
        payload = row.get("payload", {})
        if not isinstance(payload, dict):
            return
        if category == "session_meta" or category == "thread.started":
            item.session_id = payload.get("session_id") or payload.get("id") or row.get("thread_id") or item.session_id
            item.cwd = payload.get("cwd") or item.cwd
            return
        if category == "turn_context":
            item.cwd = payload.get("cwd") or item.cwd
            return
        kind = payload.get("type")
        if (category == "event_msg" and kind == "task_started") or (delegated and category == "turn.started"):
            item.status, item.activity, item.detail = "working", "thinking", "작업 시작"
            item.updated, item.unread = updated, False
            item.turn_id = payload.get("turn_id", "")
            item.live_turn = live
        elif (category == "event_msg" and kind in {"task_complete", "turn_aborted"}) or (delegated and category in {"turn.completed", "turn.failed", "error"}):
            if item.turn_id and payload.get("turn_id") not in (None, item.turn_id):
                return
            success = kind == "task_complete" or category == "turn.completed"
            item.status, item.activity = ("done" if success else "error"), "idle"
            item.detail = "작업 완료" if success else "작업이 중단됐어요"
            item.updated = updated
            item.unread = live and (item.live_turn or kind == "task_complete" or category in {"turn.completed", "turn.failed"})
            item.live_turn = False
        elif (category == "response_item" and kind in {"custom_tool_call", "function_call", "reasoning"}) or (
            delegated and category in {"item.started", "item.updated"}
        ):
            if item.status != "working" and not (item.status == "idle" and live):
                return
            delegated_item = row.get("item") or {}
            tool = payload.get("name") or delegated_item.get("type") or kind
            item.status, item.updated = "working", updated
            item.activity, item.detail = activity_for(tool)
            item.live_turn = item.live_turn or live
