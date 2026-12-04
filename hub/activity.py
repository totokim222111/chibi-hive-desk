"""Classify tool names without collecting tool arguments."""


def activity_for(tool):
    name = str(tool).casefold()
    if any(word in name for word in ("patch", "edit", "write", "replace", "file_change", "apply")):
        return "coding", "코드 수정 중"
    if any(word in name for word in ("search", "grep", "read", "glob", "fetch", "web", "list", "browse", "find")):
        return "research", "자료 확인 중"
    if any(word in name for word in ("exec", "bash", "shell", "sandbox", "terminal", "command", "stdin", "run")):
        return "terminal", "명령 실행 중"
    return "thinking", "작업 검토 중"
