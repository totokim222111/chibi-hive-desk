"""Read foreground handles without sending input or activating windows."""

from time import monotonic

from hub.focus import candidate_window, foreground_window, processes, window_pid, windows


class FocusWatcher:
    def __init__(self, state, foreground=foreground_window, clock=monotonic, discover=False):
        self.state = state
        self.foreground = foreground
        self.clock = clock
        self.discover = discover
        self.hwnd = 0
        self.since = clock()

    def poll(self):
        hwnd, now = self.foreground(), self.clock()
        if hwnd != self.hwnd:
            self.hwnd, self.since = hwnd, now
            return 0
        if not hwnd or now - self.since <= 0.8:
            return 0
        if self.discover:
            rows = self.state.snapshot()["sessions"]
            pending = [row for row in rows if row["unread"] and not row["hwnd"]]
            matching = {row["session_id"] for row in rows if row["hwnd"] == hwnd}
            if pending:
                available, table = windows(), processes()
                for row in pending:
                    if candidate_window(row, False, available, table) == hwnd:
                        matching.add(row["session_id"])
                        self.state.ingest({
                            "session_id": row["session_id"], "harness": row["harness"],
                            "hwnd": hwnd, "pid": window_pid(hwnd), "updated_at": row["updated_at"],
                        })
            if len(matching) > 1:
                return 0
        return self.state.mark_read_by_hwnd(hwnd)
