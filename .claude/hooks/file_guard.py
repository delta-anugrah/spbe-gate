# managed by project-template: change it upstream
from __future__ import annotations

import fnmatch
import os
import pathlib
import sys
from typing import Callable, Iterable

from hooklib import glob_targets_secret, is_secret_path, pre_tool, project_dir, read_event, run

GENERATED = ("postman/collections/**", "**/openapi.json", "**/*.gen.ts")
LOCKFILES = ("pnpm-lock.yaml", "package-lock.json", "uv.lock")
MIGRATIONS = "db/migrations/"
OWNED_LIST = ".template-owned"
READ_TOOLS = ("Read", "Grep", "Glob")
PATH_KEYS = ("file_path", "notebook_path", "path")
# Grep's file filter and Glob's pattern name files by wildcard.
GLOB_KEYS = {"Grep": "glob", "Glob": "pattern"}


def _is_generated(rel: str) -> bool:
    # A leading "**/" also covers a file at the project root.
    return any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(rel, g.replace("**/", "", 1)) for g in GENERATED)


def secret_verdict(path: str) -> tuple[str, str] | None:
    if is_secret_path(path):
        return "deny", f"{path} holds secrets; ask the owner to change it by hand."
    return None


# Outside the project (a path starting with ..) only the secret check applies.
def check_path(
    rel: str,
    is_tracked: Callable[[str], bool],
    read: bool = False,
    is_owned: Callable[[str], bool] = lambda _: False,
) -> tuple[str, str] | None:
    if not rel:
        return None
    verdict = secret_verdict(rel)
    if verdict or read or rel == ".." or rel.startswith("../"):
        return verdict
    shown, rel = rel, rel.lower()
    name = pathlib.PurePosixPath(rel).name
    if name in LOCKFILES:
        return "deny", f"{name} is written by the package manager; run pnpm install instead."
    if _is_generated(rel):
        return "deny", f"{shown} is generated; regenerate it instead of editing it."
    if rel.startswith(MIGRATIONS) and is_tracked(rel):
        return "deny", f"{shown} is already committed and applied; write a new migration."
    if rel == OWNED_LIST or is_owned(rel):
        return "ask", f"{shown} is template-owned; a local edit can conflict on the next copier update, so prefer changing it upstream."
    return None


def _inside(target: str, base: str) -> str:
    rel = os.path.relpath(target, base)
    return "" if rel == ".." or rel.startswith(".." + os.sep) else rel.replace(os.sep, "/")


# Project-relative POSIX path as written, or "" when the path is outside the project.
def relative_path(file_path: str, root: pathlib.Path) -> str:
    target = os.path.normpath(os.path.join(str(root), file_path))
    return _inside(target, str(root)) or _inside(target, os.path.realpath(str(root)))


# The path as written plus where symlinks really lead, so an alias cannot hide a protected file.
def relative_paths(file_path: str, root: pathlib.Path) -> list[str]:
    real_root = os.path.realpath(str(root))
    real = _inside(os.path.realpath(os.path.join(str(root), file_path)), real_root)
    return [p for p in dict.fromkeys([relative_path(file_path, root), real]) if p]


# Receives a lowercased path and compares it with the lowercased tracked files, as APFS does.
def git_tracked(root: pathlib.Path) -> Callable[[str], bool]:
    listed: list[set] = []

    def is_tracked(rel: str) -> bool:
        if not listed:
            out = run(["git", "ls-files", "-z"], root, timeout=10).stdout
            listed.append({p.lower() for p in out.split("\0") if p})
        return rel.lower() in listed[0]

    return is_tracked


# Reads .template-owned like a gitignore: the last matching line wins and "!" excludes.
def template_owned(root: pathlib.Path) -> Callable[[str], bool]:
    listed: list[list[str]] = []

    def is_owned(rel: str) -> bool:
        if not listed:
            owned_file = root / OWNED_LIST
            text = owned_file.read_text() if owned_file.is_file() else ""
            listed.append([line.strip().lower() for line in text.splitlines() if line.strip()])
        owned = False
        for line in listed[0]:
            if fnmatch.fnmatch(rel, line.lstrip("!")):
                owned = not line.startswith("!")
        return owned

    return is_owned


# A deny beats an ask, whichever path produced it.
def strongest(verdicts: Iterable[tuple[str, str] | None]) -> tuple[str, str] | None:
    found = [v for v in verdicts if v]
    return next((v for v in found if v[0] == "deny"), found[0] if found else None)


def check_file(file_path: str, root: pathlib.Path, read: bool) -> tuple[str, str] | None:
    target = os.path.normpath(os.path.join(str(root), file_path))
    # The resolved path gets the secret check even inside the project, where a symlink can lead outside.
    verdict = next((v for v in map(secret_verdict, (target, os.path.realpath(target))) if v), None)
    inside = relative_paths(file_path, root)
    if verdict or not inside:
        return verdict
    tracked = git_tracked(root)
    owned = template_owned(root)
    return strongest(check_path(p, tracked, read, owned) for p in inside)


def check_glob(pattern: str) -> tuple[str, str] | None:
    if glob_targets_secret(pattern):
        return "deny", f"{pattern} can match secret files (.env, keys, ~/.ssh, ~/.aws); name the files you need."
    return None


def main() -> int:
    try:
        event = read_event()
        tool = event.get("tool_name", "")
        tool_input = event.get("tool_input", {})
        paths = [tool_input[k] for k in PATH_KEYS if isinstance(tool_input.get(k), str) and tool_input[k]]
        pattern = tool_input.get(GLOB_KEYS.get(tool, ""))
        globs = [pattern] if isinstance(pattern, str) and pattern else []
        if not paths and not globs:
            return 0
    except Exception:
        return 0
    try:
        root = project_dir(event)
        read = tool in READ_TOOLS
        verdicts = [check_file(p, root, read) for p in paths] + [check_glob(g) for g in globs]
        verdict = strongest(verdicts)
    except Exception:
        # Fail closed for secrets: judge the raw paths when the real check crashes.
        raw = [str(p).replace("\\", "/") for p in paths + globs]
        verdict = next((v for v in (secret_verdict(p) or check_glob(p) for p in raw) if v), None)
    if verdict:
        print(pre_tool(*verdict))
    return 0


if __name__ == "__main__":
    sys.exit(main())
