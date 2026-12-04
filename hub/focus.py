"""Win32 window discovery and user-initiated focus."""

import ctypes as ct
from ctypes import wintypes as win
import os
from pathlib import Path, PureWindowsPath
import re
from shutil import which
import subprocess
from threading import Lock
from uuid import UUID

SAFE_SESSION_ID = re.compile(r"^[A-Za-z0-9_-]{4,128}$")
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_SHOWWINDOW = 0x0040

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
    for name in ("IsWindow", "IsWindowVisible", "IsIconic", "SetForegroundWindow", "BringWindowToTop"):
        _signature(USER32, name, win.BOOL, win.HWND)
    _signature(USER32, "GetWindow", win.HWND, win.HWND, win.UINT)
    _signature(USER32, "GetWindowTextW", ct.c_int, win.HWND, win.LPWSTR, ct.c_int)
    _signature(USER32, "GetWindowThreadProcessId", win.DWORD, win.HWND, ct.POINTER(win.DWORD))
    _signature(USER32, "EnumWindows", win.BOOL, ENUMPROC, win.LPARAM)
    _signature(USER32, "ShowWindow", win.BOOL, win.HWND, ct.c_int)
    _signature(USER32, "ShowWindowAsync", win.BOOL, win.HWND, ct.c_int)
    _signature(USER32, "SetWindowPos", win.BOOL, win.HWND, win.HWND, ct.c_int, ct.c_int, ct.c_int, ct.c_int, win.UINT)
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
    if available is None and USER32 and hwnd and USER32.IsWindow(hwnd):
        owner = window_pid(hwnd)
        if owner and (owner == pid or table.get(owner, (0, ""))[1] in names):
            return hwnd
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
        USER32.ShowWindow(hwnd, 9)  # SW_RESTORE
    else:
        USER32.ShowWindow(hwnd, 5)  # SW_SHOW
    # Lift Z-order reliably even for MSIX/Electron apps when Windows foreground lock is active.
    flags = SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW
    USER32.SetWindowPos(hwnd, win.HWND(HWND_TOPMOST), 0, 0, 0, 0, flags)
    USER32.SetWindowPos(hwnd, win.HWND(HWND_NOTOPMOST), 0, 0, 0, 0, flags)
    USER32.BringWindowToTop(hwnd)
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
        USER32.BringWindowToTop(hwnd)
        if USER32.SetForegroundWindow(hwnd) or foreground_window() == hwnd:
            return True
    finally:
        for thread in reversed(attached):
            USER32.AttachThreadInput(current, thread, False)

    # Window was still restored and lifted to top of Z-order even if OS blocked input focus.
    return bool(USER32.IsWindowVisible(hwnd) and not USER32.IsIconic(hwnd))


def resume_claude_in_terminal(session_id, cwd=""):
    """Open an exact Claude Code session in a terminal window via `claude --resume`."""
    if os.name != "nt" or not isinstance(session_id, str) or not SAFE_SESSION_ID.fullmatch(session_id):
        return False
    claude_bin = which("claude")
    if not claude_bin:
        return False
    workdir = cwd if cwd and Path(cwd).is_dir() else str(Path.home())
    escaped_bin = claude_bin.replace("'", "''")
    wt_bin = which("wt.exe")
    pwsh_bin = which("pwsh.exe") or which("powershell.exe")
    try:
        if wt_bin and pwsh_bin:
            subprocess.Popen(
                [wt_bin, "-d", workdir, pwsh_bin, "-NoExit", "-Command", f"& '{escaped_bin}' --resume {session_id}"],
                cwd=workdir,
            )
            return True
        if pwsh_bin:
            subprocess.Popen(
                [pwsh_bin, "-NoExit", "-Command", f"& '{escaped_bin}' --resume {session_id}"],
                cwd=workdir, creationflags=subprocess.CREATE_NEW_CONSOLE,
            )
            return True
    except OSError:
        return False
    return False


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
    def __init__(self, state, activate=None, resolve=None, open_thread=open_codex_thread,
                 resume_claude=resume_claude_in_terminal):
        self.state = state
        self.activate = activate or bring_to_front
        self.resolve = resolve or (lambda row: candidate_window(row, True))
        self.open_thread = open_thread
        self.resume_claude = resume_claude
        self.lock = Lock()

    def resume_session(self, session_id):
        with self.lock:
            session = self.state.get_session(session_id)
            if not session or session["harness"] != "claude":
                return {"focused": False, "queued": False, "request_id": None}
            ok = bool(self.resume_claude(session_id, session.get("cwd", "")))
            if ok:
                self.state.mark_read(session_id, session["updated_at"])
            return {"focused": ok, "queued": False, "request_id": None}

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
            all_sessions = self.state.snapshot()["sessions"]
            shared = bool(hwnd and not conversation_id and any(
                row["session_id"] != session_id and (
                    row["hwnd"] == hwnd
                    or (row["harness"] == session["harness"] and session["harness"] == "claude" and not row["hwnd"])
                )
                for row in all_sessions
            ))
            focused = bool(hwnd and self.activate(hwnd))
            request_id = self.state.queue_focus(conversation_id, None if worker_id else session) if conversation_id else None
            if focused and not worker_id:
                self.state.mark_read(session_id, session["updated_at"])
            return {"focused": focused, "queued": bool(request_id), "request_id": request_id, "shared_window": shared}
