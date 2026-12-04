"""Bounded read-only discovery and incremental JSONL reads."""

from datetime import datetime
import json
import logging
from threading import Thread


def stamp(value, fallback=0):
    if type(value) in (float, int):
        return value / 1000 if value > 100_000_000_000 else value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except (ValueError, OverflowError, OSError):
            pass
    return fallback


def newest(paths, count):
    tracked = {}
    for path in paths:
        try:
            tracked[path] = path.stat()
        except OSError:
            pass
    return sorted(tracked.items(), key=lambda entry: entry[1].st_mtime_ns, reverse=True)[:count]


def json_object(line):
    try:
        value = json.loads(line)
        return value if isinstance(value, dict) else {}
    except (ValueError, RecursionError):
        return {}


class JsonlCursor:
    def __init__(self):
        self.offset = 0
        self.identity = None
        self.discarding = False

    def read(self, path, info, bootstrap=512 * 1024, budget=2 * 1024 * 1024):
        identity = info.st_dev, info.st_ino
        reset = self.identity != identity or self.offset > info.st_size
        if reset:
            self.identity = identity
            self.offset = 0
            self.discarding = False
        if self.offset == info.st_size:
            return reset, []
        rows = []
        try:
            with path.open("rb") as stream:
                if reset and info.st_size > bootstrap:
                    head = stream.readline(budget)
                    if head.endswith(b"\n"):
                        row = json_object(head)
                        if row:
                            rows.append((len(head), row))
                    self.offset = max(len(head), info.st_size - bootstrap)
                    stream.seek(self.offset - 1)
                    self.discarding = stream.read(1) != b"\n"
                stream.seek(self.offset)
                remaining = min(budget, info.st_size - self.offset)
                while remaining:
                    line = stream.readline(remaining)
                    if not line:
                        break
                    if not line.endswith(b"\n"):
                        if self.discarding or len(line) == budget:
                            self.offset += len(line)
                            self.discarding = True
                        break
                    self.offset += len(line)
                    remaining -= len(line)
                    if not self.discarding:
                        row = json_object(line)
                        if row:
                            rows.append((self.offset, row))
                    self.discarding = False
        except OSError:
            pass
        return reset, rows


def loop(watcher, stop, interval):
    def run():
        while not stop.is_set():
            try:
                watcher.poll()
            except (OSError, ValueError, TypeError):
                logging.exception("Watcher failed: %s", type(watcher).__name__)
            if stop.wait(interval):
                return
    thread = Thread(target=run, name=type(watcher).__name__, daemon=True)
    thread.start()
    return thread
