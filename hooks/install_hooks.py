"""Merge or remove only Chibi Hive's hooks and plugin files."""

import argparse
from copy import deepcopy
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
PYTHON = Path(sys.executable)
SETTINGS = Path.home() / ".claude/settings.json"
PLUGIN = Path.home() / ".gemini/config/plugins/chibi-hive"
SOURCE = ROOT / "antigravity_plugin"
OWNER = ".chibi-hive-desk"
EVENTS = ("UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure", "Notification", "Stop")
TEMPLATES = {Path("hooks.json"), Path("mcp_config.json"), Path("sidecars/chibi_hive_board/main.mjs")}


def render_plugin_file(relative, raw):
    if relative not in TEMPLATES:
        return raw
    text = raw.decode("utf-8")
    py_str = str(PYTHON)
    root_str = str(ROOT)
    if relative.suffix == ".json":
        py_val = py_str.replace("\\", "\\\\")
        root_val = root_str.replace("\\", "\\\\")
        text = text.replace("__PYTHON__", py_val).replace("__ROOT__", root_val)
    else:
        text = text.replace("__PYTHON_POSIX__", PYTHON.as_posix()).replace("__ROOT_POSIX__", ROOT.as_posix())
    return text.encode("utf-8")


def hook_command(event):
    return f'"{PYTHON}" -B "{ROOT / "hooks/report_event.py"}" --harness claude --event {event}'


def merge(settings, install):
    revised = deepcopy(settings)
    hooks = revised.setdefault("hooks", {}) if install else revised.get("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("Claude settings의 hooks는 객체여야 합니다.")
    for event in EVENTS:
        rules = hooks.get(event, [])
        if not isinstance(rules, list):
            raise ValueError(f"Claude settings의 {event} 후크 목록을 읽을 수 없습니다.")
        command = hook_command(event)
        def ours(handler):
            return isinstance(handler, dict) and handler.get("command") == command and handler.get("type") == "command"
        has_own = any(
            ours(handler) for rule in rules if isinstance(rule, dict) and isinstance(rule.get("hooks"), list)
            for handler in rule["hooks"]
        )
        if install and not has_own:
            rule = {"hooks": [{"type": "command", "command": command, "timeout": 3, "async": True}]}
            if event in {"PreToolUse", "PostToolUse", "PostToolUseFailure", "Notification"}:
                rule["matcher"] = "*"
            hooks[event] = [*rules, rule]
        elif not install and has_own:
            kept = []
            for rule in rules:
                if isinstance(rule, dict) and isinstance(rule.get("hooks"), list) and any(map(ours, rule["hooks"])):
                    handlers = [handler for handler in rule["hooks"] if not ours(handler)]
                    if handlers:
                        kept.append({**rule, "hooks": handlers})
                else:
                    kept.append(rule)
            if kept:
                hooks[event] = kept
            else:
                del hooks[event]
    return revised


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        temp.write_bytes(data)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def plugin_files(source):
    return sorted(p.relative_to(source) for p in source.rglob("*") if p.is_file() and not p.is_symlink())


def apply(install, dry_run=False, settings_path=SETTINGS, destination=PLUGIN, source=SOURCE):
    before = settings_path.read_bytes() if settings_path.exists() else None
    settings = json.loads(before.decode("utf-8-sig")) if before is not None else {}
    if not isinstance(settings, dict):
        raise ValueError("Claude settings의 최상위 값은 객체여야 합니다.")
    revised = merge(settings, install)
    files = plugin_files(source)
    if not files or Path("plugin.json") not in files:
        raise ValueError("플러그인 매니페스트가 없습니다.")
    ownership = str(ROOT).encode("utf-8")
    marker = destination / OWNER
    owned = marker.is_file() and marker.read_bytes() == ownership
    if destination.exists() and not owned and install:
        raise ValueError(f"기존 플러그인 폴더의 소유권을 확인할 수 없습니다. {destination}")
    if dry_run:
        return {"changed": revised != settings, "hook_count": len(EVENTS), "plugin_files": len(files)}

    if install:
        # Mark ownership first so an interrupted install can be safely retried.
        atomic_write(marker, ownership)
        for relative in files:
            target = destination / relative
            if not target.resolve().is_relative_to(destination.resolve()):
                raise ValueError("플러그인 파일 경로가 설치 폴더를 벗어났습니다.")
            contents = render_plugin_file(relative, (source / relative).read_bytes())
            if not target.is_file() or target.read_bytes() != contents:
                atomic_write(target, contents)
    if revised != settings:
        if before is not None:
            suffix = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            backup = settings_path.with_name(f"{settings_path.name}.chibi-hive-{suffix}.bak")
            shutil.copy2(settings_path, backup)
        contents = (json.dumps(revised, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        atomic_write(settings_path, contents)
    if not install and owned:
        folders = set()
        for relative in files:
            target = destination / relative
            expected = render_plugin_file(relative, (source / relative).read_bytes())
            if target.resolve().is_relative_to(destination.resolve()) and target.is_file() and target.read_bytes() == expected:
                target.unlink()
                folders.update(parent for parent in target.parents if parent != destination and parent.is_relative_to(destination))
        marker.unlink()
        for folder in sorted(folders, key=lambda p: -len(p.parts)) + [destination]:
            try:
                folder.rmdir()
            except OSError:
                pass
    return {"changed": revised != settings, "hook_count": len(EVENTS), "plugin_files": len(files)}


def main():
    parser = argparse.ArgumentParser(description="치비 하이브 후크와 플러그인을 관리합니다.")
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("dry-run", "install", "uninstall"):
        mode.add_argument(f"--{flag}", action="store_true")
    args = parser.parse_args()
    try:
        result = apply(not args.uninstall, args.dry_run)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    prefix = "미리 확인" if args.dry_run else "설치 완료" if args.install else "제거 완료"
    print(f'{prefix} · Claude 후크 {result["hook_count"]}종 · Antigravity 파일 {result["plugin_files"]}개')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
