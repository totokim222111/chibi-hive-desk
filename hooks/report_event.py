"""Standalone, fail-open status reporter for Claude Code and Antigravity."""

import sys

sys.dont_write_bytecode = True


def build_event(harness, label, body):
    from hub.activity import activity_for

    session = body.get("session_id") or body.get("conversationId") or body.get("conversation_id")
    if not isinstance(session, str) or not session:
        return None
    tool = body.get("tool_name") or body.get("toolName")
    if not tool and isinstance(body.get("toolCall"), dict):
        tool = body["toolCall"].get("name")
    activity, detail = activity_for(tool)
    status = "working"
    if label in ("UserPromptSubmit", "PreInvocation"):
        activity, detail = "thinking", "작업 시작"
    elif label == "SessionStart":
        status, detail = "idle", ""
    elif label in ("PreToolUse", "PostToolUse"):
        if body.get("error"):
            status, detail = "error", "도구 실행 중 오류"
        elif str(tool).casefold() in {"askuserquestion", "ask_user", "request_user_input", "notify_user"} and label == "PreToolUse":
            status, detail = "needs_input", "응답이 필요해요"
    elif label == "PostToolUseFailure":
        status, detail = "error", "도구 실행 중 오류"
    elif label == "Notification":
        kind = body.get("notification_type") or ""
        if kind not in {"permission_prompt", "idle_prompt", "elicitation_dialog", "elicitation"}:
            return None
        status, detail = "needs_input", "승인이 필요해요" if kind == "permission_prompt" else "응답이 필요해요"
    elif label == "Stop":
        reason = body.get("terminationReason")
        if body.get("error") or reason == "ERROR":
            status, detail = "error", "작업이 중단됐어요"
        elif reason == "USER_CANCELED":
            status, detail = "idle", "작업이 취소됐어요"
        elif body.get("fullyIdle") is False:
            activity, detail = "terminal", "백그라운드 작업 중"
        else:
            status, detail = "done", "작업 완료"
    else:
        return None

    cwd = body.get("cwd")
    if not cwd and isinstance(body.get("workspacePaths"), list) and body["workspacePaths"]:
        cwd = body["workspacePaths"][0]
    event = {"harness": harness, "session_id": session, "status": status, "activity_kind": activity, "detail": detail}
    if isinstance(cwd, str):
        event["cwd"] = cwd
    if harness == "antigravity":
        event["conversation_id"] = session
    return event


def report():
    import json
    import os
    import socket
    from time import time

    started = time()
    args = sys.argv[1:]
    harness = args[args.index("--harness") + 1]
    if harness not in {"claude", "antigravity"}:
        return
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from hub.runtime import endpoint

    address = endpoint()
    if address is None:
        return
    port, token = address
    headers = f"Host: 127.0.0.1:{port}\r\nX-Chibi-Hive-Token: {token}\r\n".encode("ascii")
    with socket.create_connection(("127.0.0.1", port), timeout=0.25) as client:
        client.sendall(b"HEAD /api/health HTTP/1.1\r\n" + headers + b"\r\n")
        with client.makefile("rb") as response:
            if not response.readline(1024).startswith(b"HTTP/1.1 200 "):
                return
            confirmed = False
            for _ in range(20):
                line = response.readline(1024)
                if line == b"\r\n":
                    break
                if not line:
                    return
                confirmed |= line.lower().strip() == b"x-chibi-hive-ready: 1"
            else:
                return
            if not confirmed:
                return
        body = json.loads(sys.stdin.buffer.read(8 * 1024 * 1024))
        if not isinstance(body, dict):
            return
        label = args[args.index("--event") + 1] if "--event" in args else (
            body.get("hook_event_name") or body.get("hookEventName")
        )
        event = build_event(harness, label, body)
        if event is None:
            return
        event["updated_at"] = started
        from hub.focus import candidate_window, parent_window, processes, window_pid, windows

        available = windows()
        parent = os.getppid()
        direct = [row for row in available if row[1] == parent]
        table = {} if len(direct) == 1 else processes()
        hwnd, pid, title = direct[0] if len(direct) == 1 else parent_window(parent, available, table)
        if not hwnd:
            hwnd = candidate_window(event, allow_process_only=harness == "antigravity", available=available, process_table=table)
            if hwnd:
                pid = window_pid(hwnd)
                title = next((name for handle, _, name in available if handle == hwnd), "")
        if hwnd:
            event.update(hwnd=hwnd, pid=pid, window_title=title)
        payload = json.dumps(event, separators=(",", ":")).encode("utf-8")
        request = (
            b"POST /api/event HTTP/1.1\r\n" + headers + b"Connection: close\r\nContent-Type: application/json\r\n"
            + f"Content-Length: {len(payload)}\r\n\r\n".encode("ascii")
        )
        client.sendall(request + payload)


if __name__ == "__main__":
    try:
        report()
    except BaseException:
        pass
    try:
        print("{}", flush=True)
    except OSError:
        pass
