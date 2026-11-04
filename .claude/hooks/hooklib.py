# managed by project-template: change it upstream
from __future__ import annotations

import fnmatch
import json
import os
import pathlib
import re
import signal
import subprocess
import sys

TIMED_OUT = 124
NOT_FOUND = 127
ENV_FILE = re.compile(r"^\.env(\..+)?$")
SECRET_EXT = (".pem", ".key")
SECRET_DIRS = (".ssh", ".aws")
# A glob part that matches one of these names but none of the plain ones aims at a secret.
SECRET_SAMPLES = (".env", ".env.local", ".env.production", "id.pem", "id.key") + SECRET_DIRS
PLAIN_SAMPLES = ("a.ts", "readme.md")
WILDCARD = re.compile(r"[*?[{]")
BRACE = re.compile(r"\{([^{}]*,[^{}]*)\}")
MAX_BRACE_WORDS = 64


def read_event(stream=sys.stdin) -> dict:
    raw = stream.read()
    if not raw.strip():
        return {}
    event = json.loads(raw)
    if not isinstance(event, dict):
        raise ValueError("hook event is not a JSON object")
    return event


def is_secret_name(name: str) -> bool:
    name = name.lower()
    return (bool(ENV_FILE.match(name)) and name != ".env.example") or name.endswith(SECRET_EXT)


def _parts(path: str) -> list[str]:
    return [p for p in path.replace("\\", "/").lower().split("/") if p]


def is_secret_path(path: str) -> bool:
    parts = _parts(path)
    return bool(parts) and (is_secret_name(parts[-1]) or any(p in SECRET_DIRS for p in parts))


def _glob_hits(part: str, names: tuple) -> bool:
    # A shell or tool wildcard does not match a leading dot unless the glob part starts with one.
    return any(fnmatch.fnmatchcase(n, part) for n in names if part.startswith(".") or not n.startswith("."))


# Expands {a,b} alternatives the way a shell or a glob tool does, innermost first, up to a bounded number of words.
def expand_braces(pattern: str) -> list[str]:
    words, done = [pattern], []
    while words and len(words) + len(done) <= MAX_BRACE_WORDS:
        word = words.pop()
        m = BRACE.search(word)
        if not m:
            done.append(word)
            continue
        words.extend(word[: m.start()] + alt + word[m.end() :] for alt in m.group(1).split(","))
    return list(dict.fromkeys(done + words))


def _glob_aims_at_secret(pattern: str) -> bool:
    if is_secret_path(pattern):
        return True
    wild = [p for p in _parts(pattern) if WILDCARD.search(p)]
    return any(_glob_hits(p, SECRET_SAMPLES) and not _glob_hits(p, PLAIN_SAMPLES) for p in wild)


def glob_targets_secret(pattern: str) -> bool:
    words = expand_braces(pattern)
    # A word left unexpanded at the cap could still hide a secret name, so fail closed.
    return any(BRACE.search(word) or _glob_aims_at_secret(word) for word in words)


def project_dir(event: dict) -> pathlib.Path:
    root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd")
    return pathlib.Path(root) if root else pathlib.Path.cwd()


def pre_tool(decision: str, reason: str) -> str:
    output = {"hookEventName": "PreToolUse", "permissionDecision": decision, "permissionDecisionReason": reason}
    return json.dumps({"hookSpecificOutput": output})


def stop_block(reason: str) -> str:
    return json.dumps({"decision": "block", "reason": reason})


def session_context(text: str) -> str:
    return json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}})


def run(cmd: list[str], cwd: pathlib.Path, timeout: int = 120) -> subprocess.CompletedProcess:
    try:
        proc = subprocess.Popen(
            cmd, cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True
        )
    except FileNotFoundError as error:
        return subprocess.CompletedProcess(cmd, NOT_FOUND, "", str(error))
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        # The child leads its own session, so killing the group also stops grandchildren holding the pipes.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            proc.kill()
        proc.communicate()
        return subprocess.CompletedProcess(cmd, TIMED_OUT, "", f"timed out after {timeout}s")
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


class State:
    def __init__(self, root: pathlib.Path, hook: str, session_id: str) -> None:
        safe_id = re.sub(r"[^\w-]", "_", session_id)
        self.path = root / ".claude" / "state" / f"{hook}-{safe_id}.json"

    def load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data), encoding="utf-8")
