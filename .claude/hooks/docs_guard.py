# managed by project-template: change it upstream
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

from hooklib import State, project_dir, read_event, stop_block

GLOBAL = Path.home() / ".claude/hooks/docs_guard.py"
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
AGENT_TOOLS = {"Agent", "Task"}
SYNC_AGENT_RE = re.compile(r"(^|:)docs-(sync|sweep)$")
CODE_EXT = {
    ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".html", ".css", ".scss", ".vue", ".svelte",
    ".sh", ".bash", ".zsh", ".go", ".rs", ".java", ".kt", ".swift", ".rb", ".php", ".sql",
    ".yml", ".yaml", ".toml", ".json", ".ini", ".cfg", ".prisma",
}
CODE_NAMES = {"Makefile", "Dockerfile", "docker-compose.yml", "Procfile", ".env.example"}
DOC_RE = re.compile(r"(^|/)(docs?/|\.claude/skills/|\.agents/skills/)|(^|/)(CLAUDE|AGENTS|README)[^/]*$|\.(md|mdx|rst|pdf)$", re.I)
# To-do lists are docs, but editing one says nothing about the code.
NOT_SYNC_DOC_RE = re.compile(r"(^|/)(BACKLOG|TODO)[^/]*\.md$", re.I)
# Scratch space, Claude config and vendored folders are never the project's code.
IGNORE_RE = re.compile(r"^(/private)?/tmp/|/\.claude/(projects|hooks|plugins|todos|state)/|/node_modules/|/\.venv/")
BIG_RE = re.compile(
    r"(^|/)(schema\.prisma|migrations/|\.github/workflows/|deploy/|Dockerfile[^/]*|docker-compose[^/]*"
    r"|compose\.ya?ml|package\.json|Makefile|\.env\.example|pyproject\.toml|requirements[^/]*\.txt)"
)
API_RE = re.compile(r"(^|/)(api|routes?)/")
BIG_FILE_COUNT = 6
SMALL_LIMIT = 1
BIG_LIMIT = 2

SMALL = """Docs sync check: this session changed code, and no documentation was touched after the last code change.

Before you finish: grep the tracked .md files (CLAUDE.md / AGENTS.md, README*, docs/, \
.claude/skills/) for the names you changed (functions, routes, env vars, settings, \
screen labels) and fix what is now wrong. In your final message, list the docs you \
changed, or say in one line why none needed a change.

Code files changed: {files}"""

BIG = """Docs sync check: this session made a BIG change ({why}), and no `docs-sync` / `docs-sweep` \
agent ran after the last code change. Editing one doc does not count.

Before you finish: run the `docs-sync` agent if this project has one, otherwise `docs-sweep`, \
with the list of changed files below. Fix every doc it reports. In your final message, \
list the docs you changed.

Code files changed: {files}"""


def steps_aside(global_path: Path = GLOBAL) -> bool:
    return global_path.exists()


def is_doc(path: str) -> bool:
    return bool(DOC_RE.search(path))


def is_code(path: str) -> bool:
    if IGNORE_RE.search(path) or is_doc(path):
        return False
    p = Path(path)
    return p.suffix.lower() in CODE_EXT or p.name in CODE_NAMES


def transcript_events(transcript: str) -> list[tuple[str, str]]:
    events: list[tuple[str, str]] = []
    try:
        with open(transcript, encoding="utf-8") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                message = entry.get("message") if isinstance(entry, dict) else None
                if not isinstance(message, dict):
                    continue
                content = message.get("content")
                for part in content if isinstance(content, list) else []:
                    if not (isinstance(part, dict) and part.get("type") == "tool_use"):
                        continue
                    inp = part.get("input") or {}
                    if part.get("name") in EDIT_TOOLS:
                        path = inp.get("file_path") or inp.get("notebook_path")
                        if path:
                            events.append(("edit", path))
                    elif part.get("name") in AGENT_TOOLS:
                        events.append(("agent", str(inp.get("subagent_type") or "")))
    except OSError:
        pass
    return events


def session_start(transcript: str) -> float:
    try:
        st = os.stat(transcript)
    except OSError:
        return 0.0
    return getattr(st, "st_birthtime", st.st_ctime)


def git(cwd: str, *args: str) -> Optional[str]:
    try:
        r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def git_changes(cwd: str, since: float) -> tuple[list[str], set[str]]:
    top = git(cwd, "rev-parse", "--show-toplevel")
    if top is None:
        return [], set()
    root = top.strip()
    changed: set[str] = set()
    new: set[str] = set()
    for line in (git(cwd, "status", "--porcelain") or "").splitlines():
        name = line[3:].split(" -> ")[-1].strip().strip('"')
        path = os.path.join(root, name)
        try:
            if name and os.path.getmtime(path) >= since:
                changed.add(path)
                if line[:2] in ("??", "A ", "AM"):
                    new.add(path)
        except OSError:
            continue
    if since:
        log = git(cwd, "log", f"--since=@{int(since)}", "--name-status", "--format=") or ""
        for line in log.splitlines():
            parts = line.split("\t")
            if len(parts) < 2 or parts[0].startswith("D"):
                continue
            path = os.path.join(root, parts[-1])
            changed.add(path)
            if parts[0].startswith("A"):
                new.add(path)
    return sorted(changed), new


def big_reason(code: list[str], new: set[str]) -> Optional[str]:
    if len(code) >= BIG_FILE_COUNT:
        return f"{len(code)} code files"
    for p in code:
        if BIG_RE.search(p):
            return f"touches {Path(p).name}"
    for p in code:
        if p in new and API_RE.search(p):
            return f"new API route {p.split('/api/')[-1] if '/api/' in p else Path(p).name}"
    return None


def review(event: dict, root: Path) -> Optional[str]:
    if event.get("stop_hook_active"):
        return None
    transcript = event.get("transcript_path") or ""
    events = transcript_events(transcript)
    git_files, new_files = git_changes(str(root), session_start(transcript))
    edits = [(i, p) for i, (kind, p) in enumerate(events) if kind == "edit"]
    code_idx = [i for i, p in edits if is_code(p)]
    code = sorted({p for _, p in edits if is_code(p)} | {p for p in git_files if is_code(p)})
    if not code:
        return None
    last_code = code_idx[-1] if code_idx else -1
    why = big_reason(code, new_files)
    if why:
        synced = any(kind == "agent" and SYNC_AGENT_RE.search(t) and i > last_code
                     for i, (kind, t) in enumerate(events))
        limit = BIG_LIMIT
    else:
        doc_after = [i for i, p in edits if is_doc(p) and not IGNORE_RE.search(p)
                     and not NOT_SYNC_DOC_RE.search(p) and i > last_code]
        synced = bool(doc_after) or (last_code < 0 and any(
            is_doc(p) and not NOT_SYNC_DOC_RE.search(p) for p in git_files))
        limit = SMALL_LIMIT
    if synced:
        return None
    signature = hashlib.sha256("\n".join(code).encode()).hexdigest()
    state = State(root, "docs_guard", str(event.get("session_id") or "unknown"))
    data = state.load()
    count = int(data.get("count", 0)) if data.get("signature") == signature else 0
    if count >= limit:
        return None
    state.save({"signature": signature, "count": count + 1})
    shown = ", ".join(Path(p).name for p in code[:12]) + (f" (+{len(code) - 12} more)" if len(code) > 12 else "")
    return stop_block(BIG.format(why=why, files=shown) if why else SMALL.format(files=shown))


def main() -> int:
    if steps_aside():
        return 0
    try:
        event = read_event()
        output = review(event, project_dir(event))
    except Exception:
        return 0
    if output:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
