"""Read-only enrichment of Claude Code / Claude Desktop session titles."""

import json
import os
from pathlib import Path
from time import time

from hub.watchers.common import newest


def _desktop_session_dirs(home=None, env=None):
    home = Path.home() if home is None else Path(home)
    env = os.environ if env is None else env
    candidates = []
    custom = env.get("CLAUDE_DESKTOP_DATA")
    if custom:
        candidates.append(Path(custom) / "claude-code-sessions")
    appdata = env.get("APPDATA")
    if appdata:
        candidates.append(Path(appdata) / "Claude/claude-code-sessions")
    local = env.get("LOCALAPPDATA")
    if local:
        packages = Path(local) / "Packages"
        if packages.is_dir():
            for pkg in packages.glob("Claude_*"):
                candidates.append(pkg / "LocalCache/Roaming/Claude/claude-code-sessions")
    # Support junction/moved ~/.claude layouts without hardcoding any drive letter.
    dot_claude = home / ".claude"
    try:
        resolved_parent = dot_claude.resolve().parent
        claude_data = resolved_parent / "Claude-Data"
        if claude_data.is_dir():
            for child in claude_data.iterdir():
                if child.is_dir():
                    candidates.append(child / "claude-code-sessions")
    except OSError:
        pass

    seen, result = set(), []
    for path in candidates:
        try:
            key = str(path.resolve()) if path.exists() else str(path)
        except OSError:
            key = str(path)
        if key not in seen and path.is_dir():
            seen.add(key)
            result.append(path)
    return tuple(result)


def _extract_transcript_title(path):
    try:
        with path.open("rb") as handle:
            chunk = handle.read(65536)
    except OSError:
        return ""
    for raw in chunk.splitlines():
        try:
            row = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            continue
        if not isinstance(row, dict):
            continue
        if row.get("type") == "summary" and isinstance(row.get("summary"), str):
            text = " ".join(row["summary"].split()).strip()
            if text:
                return text[:80]
        if row.get("type") == "user":
            msg = row.get("message", {})
            content = msg.get("content") if isinstance(msg, dict) else None
            text = ""
            if isinstance(content, str):
                text = content
            elif isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str):
                        text = part["text"]
                        break
            cleaned = " ".join(text.split()).strip()
            if cleaned and not cleaned.startswith("<"):
                return cleaned[:80]
    return ""


class ClaudeWatcher:
    """Enrich live Claude sessions with real Desktop titles and project transcripts."""

    def __init__(self, state, desktop_dirs=None, projects_dir=None, clock=time):
        self.state = state
        self.clock = clock
        self.desktop_dirs = tuple(desktop_dirs) if desktop_dirs is not None else None
        self.projects_dir = Path(projects_dir) if projects_dir is not None else (Path.home() / ".claude/projects")
        self.titles = {}
        self.file_mtimes = {}
        self.next_scan = 0.0

    def _roots(self):
        return self.desktop_dirs if self.desktop_dirs is not None else _desktop_session_dirs()

    def _scan_desktop_metadata(self):
        files = []
        for root in self._roots():
            try:
                files.extend(newest(root.rglob("*.json"), 40))
            except OSError:
                continue
        for path, info in files:
            if self.file_mtimes.get(path) == info.st_mtime:
                continue
            self.file_mtimes[path] = info.st_mtime
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict):
                continue
            cli_id = data.get("cliSessionId")
            title = data.get("title")
            if isinstance(cli_id, str) and cli_id and isinstance(title, str) and title.strip():
                self.titles[cli_id] = " ".join(title.split()).strip()[:120]

    def _title_from_projects(self, session_id):
        if not self.projects_dir.is_dir():
            return ""
        target = f"{session_id}.jsonl"
        try:
            for folder in self.projects_dir.iterdir():
                candidate = folder / target
                if candidate.is_file():
                    return _extract_transcript_title(candidate)
        except OSError:
            return ""
        return ""

    def poll(self):
        now = self.clock()
        if now >= self.next_scan:
            self._scan_desktop_metadata()
            self.next_scan = now + 4.0
        updated = 0
        snapshot = self.state.snapshot()
        for row in snapshot["sessions"]:
            if row["harness"] != "claude":
                continue
            sid = row["session_id"]
            title = self.titles.get(sid)
            if not title and not row.get("title"):
                title = self._title_from_projects(sid)
                if title:
                    self.titles[sid] = title
            if title and row.get("title") != title:
                self.state.ingest({
                    "harness": "claude",
                    "session_id": sid,
                    "title": title,
                    "updated_at": row["updated_at"] or now,
                })
                updated += 1
        return updated
