"""Read-only Antigravity activity reader, shared with the Sidecar process."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
from time import time

from hub.state import STALE_SEC, activity_for
from hub.watchers.common import JsonlCursor, json_object, newest, stamp

BRAIN = Path.home() / ".gemini/antigravity/brain"
SWARM = ".system_generated/swarm"
LOG = ".system_generated/logs/transcript.jsonl"
SAFE_ID = re.compile(r"[a-zA-Z0-9_-]{1,180}\Z")
WORKER_STATUS = {
    "working": "working", "running": "working", "active": "working", "busy": "working",
    "planning": "working", "in_progress": "working", "started": "working",
    "waiting": "waiting", "idle": "waiting", "done": "waiting", "completed": "waiting", "pending": "waiting",
    "killed": "killed", "stopped": "killed", "terminated": "killed", "cancelled": "killed",
    "needs_you": "needs_you", "needs_input": "needs_you", "blocked": "needs_you",
    "error": "needs_you", "failed": "needs_you",
}


def value(row, *keys, default=""):
    for key in keys:
        if row.get(key) is not None and row[key] != "":
            return row[key]
    return default


def label(item, limit=180):
    return " ".join(item.split())[:limit] if isinstance(item, str) else ""


def transcript_for(root, conversation_id):
    path = root / conversation_id
    preferred = path / LOG
    return preferred if preferred.is_file() else path / "transcript.jsonl"


def load_json(path):
    try:
        with path.open("rb") as stream:
            return json.loads(stream.read(1024 * 1024))
    except (OSError, ValueError, RecursionError):
        return {}


def recent_lines(path, size=512 * 1024):
    try:
        with path.open("rb") as stream:
            position = stream.seek(0, 2)
            stream.seek(max(0, position - size))
            if position > size:
                stream.readline(size)
            return [row for line in stream.read(size).splitlines() if (row := json_object(line))]
    except OSError:
        return []


def transcript_state(rows, fallback):
    latest = {}
    for row in rows:
        # A transcript can append updates for the same step, including RUNNING -> DONE.
        index = row.get("step_index")
        key = index if type(index) is int else ("row", len(latest))
        latest[key] = row
    current = None
    for row in latest.values():
        kind = str(value(row, "type", "event", "hookEventName")).replace("-", "_").upper()
        status = str(row.get("status", "")).upper()
        updated = stamp(value(row, "created_at", "timestamp", "updated_at"), fallback)
        if kind in {"USER_INPUT", "USER_MESSAGE", "PREINVOCATION", "TASK_STARTED"}:
            result = "working", "thinking", "작업 시작"
        elif kind in {"STOP", "TASK_COMPLETE", "TURN_COMPLETED"}:
            if row.get("fullyIdle") is False:
                result = "working", "terminal", "백그라운드 작업 중"
            else:
                result = "done", "idle", "작업 완료"
        elif kind in {"NEEDS_INPUT", "NEEDS_YOU", "ASK_USER", "REQUEST_USER_INPUT"}:
            result = "needs_input", "idle", "응답이 필요해요"
        elif kind == "ERROR_MESSAGE" or status in {"ERROR", "FAILED"}:
            result = "error", "idle", "작업 중 오류"
        elif kind in {"PLANNER_RESPONSE", "ASSISTANT_MESSAGE"}:
            has_reply = isinstance(row.get("content"), str) and bool(row["content"].strip())
            result = ("done", "idle", "작업 완료") if has_reply and status in {"DONE", "COMPLETED"} else (
                "working", "thinking", "응답 작성 중"
            )
        elif kind in {"GENERIC", "TOOL_CALL", "PRETOOLUSE", "POSTTOOLUSE", "TOOL_USE"}:
            tool_call = row.get("toolCall")
            if not isinstance(tool_call, dict):
                tool_call = {}
            tool = value(row, "tool_name", "name", default=tool_call.get("name", ""))
            # Generic records have no name in the current transcript format.
            # Only classify the command marker, never expose its arguments or text.
            marker = str(row.get("content", "")).split(" ", 2)
            if not tool and len(marker) > 1 and marker[0] in {"Created", "Completed", "Ran", "Called"}:
                tool = marker[1]
            activity, detail = activity_for(tool)
            result = "working", activity, detail
        else:
            continue
        if current is None or updated >= current["updated_at"]:
            current = dict(zip(("status", "activity_kind", "detail"), result))
            current["updated_at"] = updated
            cwd = value(row, "cwd", "workspacePath", "workspace_path")
            if cwd:
                current["cwd"] = cwd
    return current


def member_rows(data):
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    if not isinstance(data, dict):
        return []
    container = value(data, "members", "workers", "roster", default=data)
    if isinstance(container, dict):
        return [dict(row, roster_key=key) for key, row in container.items() if isinstance(row, dict)]
    return member_rows(container) if isinstance(container, list) else []


def swarm_snapshot(root, conversation_id=None, now=None, since=None):
    now = time() if now is None else now
    if conversation_id and not SAFE_ID.fullmatch(conversation_id):
        return None
    choices = [root / conversation_id / SWARM] if conversation_id else root.glob(f"*/{SWARM}")
    ranked = newest((p / "members.json" for p in choices), 30)
    if not ranked:
        return None

    def last_change(entry):
        return max((info.st_mtime for _, info in newest((
            entry[0], entry[0].with_name("board.jsonl"), entry[0].with_name("view.json"),
            transcript_for(root, entry[0].parents[2].name),
        ), 1)), default=entry[1].st_mtime)

    roster_path, _ = max(ranked, key=last_change)
    coordinator_id = roster_path.parents[2].name
    folder = roster_path.parent
    data = load_json(roster_path)
    roster = member_rows(data)
    if isinstance(data, dict) and isinstance(data.get("coordinator"), dict):
        roster = [dict(data["coordinator"], coordinator=True), *roster]
    roster_updated = roster_path.stat().st_mtime
    modified = last_change((roster_path, roster_path.stat()))
    identities = {}
    members = []
    if not any(value(row, "conversation_id", "conversationId", "id", "roster_key") == coordinator_id for row in roster):
        roster.insert(0, {"conversation_id": coordinator_id, "name": "젬짱", "role": "조율", "coordinator": True})
    for row in roster:
        member_id = value(row, "conversation_id", "conversationId", "conversationID", "conv_id", "id", "roster_key")
        if not isinstance(member_id, str) or not SAFE_ID.fullmatch(member_id) or member_id in identities:
            continue
        role = label(value(row, "role", "task", "kind"), 30)
        coordinator = member_id == coordinator_id or row.get("coordinator") is True or role.casefold() in {"coordinator", "leader", "조율"}
        name = label(value(row, "name", "displayName", "display_name", "alias", "roster_key"), 40)
        name = name or ("젬짱" if coordinator else f"작업자 {len(members)}")
        raw_status = str(value(row, "status", "state", "phase")).lower().replace("-", "_").replace(" ", "_")
        status = WORKER_STATUS.get(raw_status, "waiting")
        path = transcript_for(root, member_id)
        transcript = None
        try:
            mtime = path.stat().st_mtime
            modified = max(modified, mtime)
            transcript = transcript_state(recent_lines(path), mtime)
        except OSError:
            pass
        if transcript and status != "killed" and (status != "needs_you" or transcript["updated_at"] > stamp(value(row, "updated_at", "updatedAt"), modified)):
            inferred = WORKER_STATUS.get(transcript["status"], "waiting")
            if not raw_status or transcript["updated_at"] > stamp(value(row, "updated_at", "updatedAt"), modified):
                status = inferred
        if status == "working" and now - max(stamp(value(row, "updated_at", "updatedAt"), roster_updated), (transcript or {}).get("updated_at", 0)) > STALE_SEC:
            status = "waiting"
        activity = (transcript or {}).get("detail") or label(value(row, "activity", "detail", "summary"), 120)
        member = {
            "conversation_id": member_id, "name": name, "role": role or ("조율" if coordinator else "작업자"),
            "model": label(value(row, "model", "modelName", "model_name"), 65),
            "status": status, "activity": activity, "coordinator": coordinator, "unread_posts": 0, "post_count": 0,
        }
        identities[member_id] = member
        members.append(member)

    aliases = {member["name"].casefold(): member["conversation_id"] for member in members}
    aliases.update({member_id.casefold(): member_id for member_id in identities})
    posts = []
    counts = Counter()
    edges = []
    for row in recent_lines(folder / "board.jsonl"):
        body = label(value(row, "text", "body", "content", "message", "post"), 300)
        if not body:
            continue
        author = value(row, "from", "author", "sender", "member", "name", "conversationId", "conversation_id")
        if isinstance(author, dict):
            author = value(author, "conversationId", "conversation_id", "id", "name")
        author = label(author, 50)
        from_id = aliases.get(author.casefold(), "")
        timestamp = stamp(value(row, "timestamp", "created_at", "createdAt", "ts", "time"))
        key = str(value(row, "id", "postId", "seq", default=len(posts) + 1))[:100]
        posts.append({"id": key, "author": identities.get(from_id, {}).get("name", author or "보드"),
                      "conversation_id": from_id, "text": body, "timestamp": timestamp})
        counts[from_id] += 1
        if from_id and (row.get("unread") is True or (timestamp and timestamp >= (since if since is not None else now - 300))):
            identities[from_id]["unread_posts"] += 1
        mentions = row.get("mentions", [])
        mentions = [mentions] if isinstance(mentions, str) else mentions if isinstance(mentions, list) else []
        mentions = list(mentions) + re.findall(r"@([\w-]+)", body)
        for mention in {label(value(m, "id", "name", "conversationId") if isinstance(m, dict) else m).lstrip("@").casefold() for m in mentions}:
            target = aliases.get(mention)
            if from_id and target and from_id != target:
                edges.append({"id": f"{key}-{target}", "from": from_id, "to": target, "timestamp": timestamp})
    for member in members:
        member["post_count"] = counts[member["conversation_id"]]
    view = load_json(folder / "view.json")
    summary = label(value(view, "summary", "narration", "narrator", "text", "overview") if isinstance(view, dict) else view, 300)
    return {"conversation_id": coordinator_id, "members": members, "posts": posts[-60:], "edges": edges[-20:],
            "summary": summary, "updated_at": modified, "active": any(m["status"] in {"working", "needs_you"} for m in members)}


class AntigravityWatcher:
    def __init__(self, state, root=BRAIN, clock=time):
        self.state, self.root, self.clock = state, root, clock
        self.started = clock()
        self.next_discovery = 0
        self.next_swarm = 0
        self.selected = []
        self.cursors = {}
        self.last_swarm = set()
        self.swarms = []

    def discover_swarm(self, now):
        if now >= self.next_swarm:
            self.swarms = []
            for roster, _ in newest(self.root.glob(f"*/{SWARM}/members.json"), 6):
                conversation_id = roster.parents[2].name
                swarm = swarm_snapshot(self.root, conversation_id, now, self.started)
                if swarm and (swarm["active"] or now - swarm["updated_at"] <= STALE_SEC):
                    self.swarms.append(swarm)
            self.next_swarm = now + 3
            return True
        return False

    def publish_swarms(self):
        found = set()
        for swarm in self.swarms:
            conversation_id = swarm["conversation_id"]
            found.add(conversation_id)
            event = {
                "harness": "antigravity", "session_id": conversation_id, "conversation_id": conversation_id,
                "swarm_workers": [m for m in swarm["members"] if not m["coordinator"]],
                "updated_at": swarm["updated_at"],
            }
            if not self.state.get_session(conversation_id) and swarm["active"]:
                event.update(status="working", activity_kind="thinking", detail="팀 작업 진행 중")
            self.state.ingest(event)
        for conversation_id in self.last_swarm - found:
            self.state.ingest({"harness": "antigravity", "session_id": conversation_id, "swarm_workers": []})
        self.last_swarm = found

    def poll(self):
        now = self.clock()
        swarm_changed = self.discover_swarm(now)
        workers = {m["conversation_id"] for s in self.swarms for m in s["members"] if not m["coordinator"]}
        if now >= self.next_discovery:
            if self.root.is_dir():
                self.selected = [path for path, _ in newest(
                    (transcript_for(self.root, p.name) for p in self.root.iterdir() if p.is_dir()), 12
                )]
            self.cursors = {p: c for p, c in self.cursors.items() if p in self.selected}
            self.next_discovery = now + 5
        for path in self.selected:
            try:
                info = path.stat()
            except OSError:
                continue
            path_id = path.parents[2].name if path.parent.name == "logs" else path.parent.name
            if path_id in workers:
                continue
            cursor = self.cursors.setdefault(path, JsonlCursor())
            _, records = cursor.read(path, info)
            if not records:
                continue
            event = transcript_state([row for _, row in records], info.st_mtime)
            if not event:
                continue
            event.update(harness="antigravity", session_id=path_id, conversation_id=path_id)
            event["unread"] = event["updated_at"] >= self.started
            self.state.ingest(event)
        if swarm_changed:
            self.publish_swarms()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--conversation")
    args = parser.parse_args()
    print(json.dumps(swarm_snapshot(BRAIN, args.conversation) or {}, ensure_ascii=True))


if __name__ == "__main__":
    main()
