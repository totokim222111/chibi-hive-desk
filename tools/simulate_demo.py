"""Capture the desktop demo using Qt's offscreen backend."""

import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description="치비 하이브 위젯 데모를 PNG로 저장합니다.")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--theme", choices=("office", "transparent"), default="office")
    args = parser.parse_args()
    result = subprocess.run(
        [sys.executable, "-B", str(ROOT / "ui/app.py"), "--demo", "--theme", args.theme,
         "--screenshot", str(args.out.resolve())],
        cwd=ROOT, check=False, timeout=45,
    )
    if result.returncode == 0:
        print(args.out.resolve())
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
