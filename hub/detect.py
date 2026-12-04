"""Read-only discovery of local harness installations."""

import os
from pathlib import Path, PureWindowsPath
from shutil import which

from hub.focus import processes as running_processes

HARNESSES = ("antigravity", "claude", "codex")
ANTIGRAVITY_KEY = r"HKCU\Software\Classes\antigravity"


def _registry_keys():
    if os.name != "nt":
        return ()
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ANTIGRAVITY_KEY.split("\\", 1)[1]):
            return (ANTIGRAVITY_KEY,)
    except OSError:
        return ()


def detect_installed_harnesses(env=None, home=None, path_lookup=None, processes=None, registry_keys=None):
    """Return installation flags and the probes that found each harness."""
    local_machine = env is None
    env = os.environ if local_machine else env
    home = Path.home() if home is None else Path(home)
    appdata = Path(env["LOCALAPPDATA"]) if env.get("LOCALAPPDATA") else None
    if path_lookup is None:
        def path_lookup(name):
            return which(name, path=env.get("PATH", "")) if env.get("PATH") else None

    if callable(processes):
        processes = processes()
    if processes is None:
        processes = (name for _, name in running_processes().values())
    elif isinstance(processes, dict):
        processes = (row[-1] if isinstance(row, (tuple, list)) else row for row in processes.values())
    names = {PureWindowsPath(str(name)).stem.casefold() for name in processes}
    if callable(registry_keys):
        registry_keys = registry_keys()
    keys = {key.casefold() for key in (_registry_keys() if registry_keys is None else registry_keys)}
    codex_data = env.get("CODEX_HOME")
    probes = {
        "antigravity": (
            ("local_app", appdata is not None and (appdata / "Programs/antigravity/Antigravity.exe").is_file()),
            ("home", (home / ".gemini/antigravity").is_dir()),
            ("registry", ANTIGRAVITY_KEY.casefold() in keys),
            ("process", bool(names & {"antigravity", "antigravity ide"})),
        ),
        "claude": (
            ("path", path_lookup("claude")),
            ("settings", (home / ".claude/settings.json").is_file()),
            ("home", (home / ".claude").is_dir()),
            ("process", "claude" in names),
        ),
        "codex": (
            ("path", path_lookup("codex")),
            ("local_app", appdata is not None and (appdata / "OpenAI/Codex").is_dir()),
            ("data_home", bool(codex_data) and Path(codex_data).is_dir()),
            ("home", (home / ".codex").is_dir()),
            ("process", "codex" in names),
        ),
    }
    detected = {}
    for harness, checks in probes.items():
        evidence = [label for label, found in checks if found]
        detected[harness] = {"installed": bool(evidence), "evidence": evidence}
    return detected


def resolve_enabled_harnesses(detected, mode="auto", manual=None, live_active_harnesses=None):
    installed = [name for name in HARNESSES if detected.get(name, {}).get("installed")]
    if mode == "manual":
        return [name for name in HARNESSES if name in (manual or ())] or installed or list(HARNESSES)
    live = set(live_active_harnesses or ())
    return [name for name in HARNESSES if name in installed or name in live] or list(HARNESSES)
