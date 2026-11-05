# managed by project-template: change it upstream
from __future__ import annotations

import pathlib
import sys
from typing import Callable

from hooklib import project_dir, read_event, run
from file_guard import relative_path

CODE = (".ts", ".tsx", ".mts", ".cts", ".js", ".mjs", ".cjs")
FORMAT_ONLY = (".json", ".md", ".yml", ".yaml", ".css")
SKIP = ("node_modules/", "dist/", ".next/", ".claude/state/")
TAIL_LINES = 40


def commands_for(rel: str) -> list[list[str]]:
    if any(rel.startswith(s) or f"/{s}" in rel for s in SKIP):
        return []
    prettier = ["pnpm", "exec", "prettier", "--write", rel]
    if rel.endswith(CODE):
        return [prettier, ["pnpm", "exec", "eslint", "--max-warnings=0", "--no-warn-ignored", rel]]
    return [prettier] if rel.endswith(FORMAT_ONLY) else []


def check(rel: str, root: pathlib.Path, run: Callable = run) -> tuple[int, str]:
    commands = commands_for(rel)
    if not commands:
        return 0, ""
    if not (root / "node_modules").is_dir():
        print("NOT RUN: post_edit (run make setup)", file=sys.stderr)
        return 0, ""
    for cmd in commands:
        result = run(cmd, root)
        if result.returncode != 0:
            tail = "\n".join((result.stdout + result.stderr).strip().splitlines()[-TAIL_LINES:])
            return 2, f"{' '.join(cmd)} failed:\n{tail}"
    return 0, ""


def main() -> int:
    try:
        event = read_event()
        file_path = event.get("tool_input", {}).get("file_path")
        if not file_path:
            return 0
        root = project_dir(event)
        code, message = check(relative_path(file_path, root), root)
    except Exception:
        return 0
    if code:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
