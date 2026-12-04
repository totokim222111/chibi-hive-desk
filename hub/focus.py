"""Win32 window discovery and user-initiated focus."""

import ctypes as ct
from ctypes import wintypes as win
import os
from pathlib import PureWindowsPath
from threading import Lock
from uuid import UUID

PROCESSES = {
    "antigravity": {"antigravity", "antigravity ide"},
    "claude": {"windowsterminal", "code", "pwsh", "powershell", "claude", "conhost"},
    "codex": {"codex", "windowsterminal", "code", "pwsh", "conhost"},
}
USER32 = ct.windll.user32 if os.name == "nt" else None
KERNEL32 = ct.windll.kernel32 if USER32 else None
ENUMPROC = getattr(ct, "WINFUNCTYPE", ct.CFUNCTYPE)(win.BOOL, win.HWND, win.LPARAM)


def _signature(lib, name, result, *arguments):
    fn = getattr(lib, name)
    fn.restype = result
    fn.argtypes = arguments


if USER32:
    for name in ("GetForegroundWindow",):
        _signature(USER32, name, win.HWND)
    for name in ("IsWindow", "IsWindowVisible", "IsIconic", "SetForegroundWindow"):
        _signature(USER32, name, win.BOOL, win.HWND)
    _signature(USER32, "GetWindow", win.HWND, win.HWND, win.UINT)
    _signature(USER32, "GetWindowTextW", ct.c_int, win.HWND, win.LPWSTR, ct.c_int)
    _signature(USER32, "GetWindowThreadProcessId", win.DWORD, win.HWND, ct.POINTER(win.DWORD))
    _signature(USER32, "EnumWindows", win.BOOL, ENUMPROC, win.LPARAM)
    _signature(USER32, "ShowWindowAsync", win.BOOL, win.HWND, ct.c_int)
    _signature(USER32, "AttachThreadInput", win.BOOL, win.DWORD, win.DWORD, win.BOOL)
    _signature(USER32, "PeekMessageW", win.BOOL, ct.POINTER(win.MSG), win.HWND, win.UINT, win.UINT, win.UINT)
    _signature(KERNEL32, "GetCurrentThreadId", win.DWORD)


class ProcessEntry(ct.Structure):
    _fields_ = [
        ("dwSize", win.DWORD), ("cntUsage", win.DWORD), ("th32ProcessID", win.DWORD),
        ("th32DefaultHeapID", ct.c_size_t), ("th32ModuleID", win.DWORD),
        ("cntThreads", win.DWORD), ("th32ParentProcessID", win.DWORD),
        ("pcPriClassBase", win.LONG), ("dwFlags", win.DWORD), ("szExeFile", win.WCHAR * 260),
    ]


def processes():
    if not KERNEL32:
        return {}
    _signature(KERNEL32, "CreateToolhelp32Snapshot", win.HANDLE, win.DWORD, win.DWORD)
    _signature(KERNEL32, "CloseHandle", win.BOOL, win.HANDLE)
    for name in ("Process32FirstW", "Process32NextW"):
        _signature(KERNEL32, name, win.BOOL, win.HANDLE, ct.POINTER(ProcessEntry))
    handle = KERNEL32.CreateToolhelp32Snapshot(2, 0)
    if handle == ct.c_void_p(-1).value or not handle:
        return {}
    table, entry = {}, ProcessEntry(dwSize=ct.sizeof(ProcessEntry))
    try:
        found = KERNEL32.Process32FirstW(handle, ct.byref(entry))
        while found:
            table[entry.th32ProcessID] = (entry.th32ParentProcessID, entry.szExeFile.casefold().removesuffix(".exe"))
            found = KERNEL32.Process32NextW(handle, ct.byref(entry))
    finally:
        KERNEL32.CloseHandle(handle)
    return table


def window_pid(hwnd):
    pid = win.DWORD()
    if USER32 and hwnd:
        USER32.GetWindowThreadProcessId(hwnd, ct.byref(pid))
    return pid.value


def windows():
    if not USER32:
        return []
    result = []

    @ENUMPROC
    def collect(hwnd, _):
        if USER32.IsWindowVisible(hwnd) and not USER32.GetWindow(hwnd, 4):  # GW_OWNER
            title = ct.create_unicode_buffer(512)
            if USER32.GetWindowTextW(hwnd, title, len(title)):
                result.append((hwnd, window_pid(hwnd), title.value))
        return True

    USER32.EnumWindows(collect, 0)
    return result


def foreground_window():
    return (USER32.GetForegroundWindow() or 0) if USER32 else 0


def parent_window(start_pid, available=None, process_table=None):
    candidates = windows() if available is None else available
    table = processes() if process_table is None else process_table
    seen = set()
    pid = start_pid
    while pid and pid not in seen:
        seen.add(pid)
        matches = [(hwnd, pid, title) for hwnd, owner, title in candidates if owner == pid]
        if len(matches) == 1:
            return matches[0]
        if matches:
            foreground = foreground_window()
            return next((row for row in matches if row[0] == foreground), (None, pid, ""))
        pid = table.get(pid, (0, ""))[0]
    return None, None, ""


def candidate_window(session, allow_process_only=True, available=None, process_table=None):
    table = processes() if process_table is None else process_table
    candidates = windows() if available is None else available
    hwnd, pid = session.get("hwnd"), session.get("pid")
    names = PROCESSES.get(session["harness"], set())
    for handle, owner, title in candidates:
        if handle == hwnd and (owner == pid if pid else table.get(owner, (0, ""))[1] in names):
            return handle
    matches = [handle for handle, owner, title in candidates if owner == pid]
    if len(matches) == 1:
        return matches[0]
    expected = session.get("window_title", "").strip().casefold()
    project = PureWindowsPath(session.get("cwd", "")).name.casefold()
    preferred = [row for row in candidates if table.get(row[1], (0, ""))[1] in names]
    for hint in (expected, project):
        if len(hint) >= 2:
            matches = [handle for handle, _, title in preferred if hint in title.casefold()]
            if len(matches) == 1:
                return matches[0]
    if allow_process_only:
        native = {"antigravity", "antigravity ide"} if session["harness"] == "antigravity" else {session["harness"]}
        matches = [handle for handle, owner, _ in preferred if table[owner][1] in native]
        if matches:
            return matches[0]
        if len(preferred) == 1:
            return preferred[0][0]
    return None


def bring_to_front(hwnd):
    if not USER32 or not hwnd or not USER32.IsWindow(hwnd):
        return False
    if USER32.IsIconic(hwnd):
        USER32.ShowWindowAsync(hwnd, 9)  # SW_RESTORE
    if foreground_window() == hwnd or USER32.SetForegroundWindow(hwnd):
        return True

    current = KERNEL32.GetCurrentThreadId()
    message = win.MSG()
    USER32.PeekMessageW(ct.byref(message), None, 0, 0, 0)  # Initialize the calling thread's message queue.
    threads = {
        USER32.GetWindowThreadProcessId(handle, None)
        for handle in (foreground_window(), hwnd) if handle
    } - {0, current}
    attached = [thread for thread in threads if USER32.AttachThreadInput(current, thread, True)]
    try:
        if USER32.SetForegroundWindow(hwnd) or foreground_window() == hwnd:
            return True
    finally:
        for thread in reversed(attached):
            USER32.AttachThreadInput(current, thread, False)

    return foreground_window() == hwnd


def open_codex_thread(session_id):
    if os.name != "nt":
        return False
    try:
        thread_id = UUID(session_id)
        os.startfile(f"codex://threads/{thread_id}")
    except (ValueError, OSError):
        return False
    return True


class FocusManager:
    def __init__(self, state, activate=None, resolve=None, open_thread=open_codex_thread):
        self.state = state
        self.activate = activate or bring_to_front
        self.resolve = resolve or (lambda row: candidate_window(row, True))
        self.open_thread = open_thread
        self.lock = Lock()

    def focus(self, session_id, worker_id=None):
        with self.lock:
            session = self.state.get_session(session_id)
            if not session:
                return None
            conversation_id = session["conversation_id"] if session["harness"] == "antigravity" else ""
            if worker_id:
                if not any(worker.get("conversation_id") == worker_id for worker in session["swarm_workers"]):
                    return None
                conversation_id = worker_id
            if session["harness"] == "codex" and self.open_thread(session_id):
                self.state.mark_read(session_id, session["updated_at"])
                return {"focused": True, "queued": False, "request_id": None}
            hwnd = self.resolve(session)
            focused = bool(hwnd and self.activate(hwnd))
            request_id = self.state.queue_focus(conversation_id, None if worker_id else session) if conversation_id else None
            if focused and not worker_id:
                self.state.mark_read(session_id, session["updated_at"])
            return {"focused": focused, "queued": bool(request_id), "request_id": request_id}
