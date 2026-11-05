# managed by project-template: change it upstream
from __future__ import annotations

import json
import pathlib
import re
import sys
from typing import Callable, Optional

from hooklib import NOT_FOUND, TIMED_OUT, State, project_dir, read_event, run, stop_block

CODE_EXT = (".ts", ".tsx", ".mts", ".cts", ".js", ".mjs", ".cjs")
MAX_BLOCKS = 2
DB_DOWN = r"ECONNREFUSED[^\n]*:5432"
TAIL_LINES = 40


def porcelain_paths(raw: str) -> list[str]:
    entries, paths, i = raw.split("\0"), [], 0
    while i < len(entries) and len(entries[i]) > 3:
        status, name = entries[i][:2], entries[i][3:]
        i += 2 if "R" in status or "C" in status else 1
        if "D" not in status:
            paths.append(name)
    return paths


def changed_code(root: pathlib.Path, run: Callable = run) -> list[str]:
    prefix = run(["git", "rev-parse", "--show-prefix"], root).stdout.strip()
    raw = run(["git", "status", "--porcelain", "-z", "--untracked-files=all"], root).stdout
    paths = [p[len(prefix):] for p in porcelain_paths(raw) if p.startswith(prefix)]
    return [p for p in paths if p.endswith(CODE_EXT)]


def not_run(reason: str) -> str:
    return json.dumps({"systemMessage": f"NOT RUN: {reason}"})


def checks(files: list[str]) -> list[list[str]]:
    return [["pnpm", "run", "typecheck"], ["pnpm", "exec", "vitest", "related", "--run", "--passWithNoTests", "--project", "!*-int", *files]]


def gate(event: dict, root: pathlib.Path, run: Callable, state: State) -> Optional[str]:
    if event.get("stop_hook_active"):
        return None
    files = changed_code(root, run)
    if not files:
        return None
    data = state.load()
    blocks = int(data.get("blocks", 0))
    if blocks >= MAX_BLOCKS:
        return None
    for cmd in checks(files):
        result = run(cmd, root)
        if result.returncode == 0:
            continue
        output = result.stdout + result.stderr
        if result.returncode == NOT_FOUND:
            return not_run("stop_gate (pnpm is not installed)")
        if result.returncode == TIMED_OUT:
            return not_run(f"{' '.join(cmd)} timed out")
        if re.search(DB_DOWN, output):
            return not_run("tests need the database, start it and rerun")
        data["blocks"] = blocks + 1
        state.save(data)
        tail = "\n".join(output.strip().splitlines()[-TAIL_LINES:])
        return stop_block(f"{' '.join(cmd)} failed (block {blocks + 1}/{MAX_BLOCKS}):\n{tail}")
    return None


def main() -> int:
    try:
        event = read_event()
        root = project_dir(event)
        state = State(root, "stop_gate", str(event.get("session_id") or "unknown"))
        output = gate(event, root, run, state)
    except Exception:
        return 0
    if output:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
