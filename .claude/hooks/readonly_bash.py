# managed by project-template: change it upstream
from __future__ import annotations

import io
import re
import sys
from typing import Callable

from bash_guard import SECRET, expanded_args, expose, long_option
from hooklib import pre_tool, read_event

END = r"(?=\s|$)"
LAST = r"\s*$"
TARGETS = "check|test|lint|typecheck|ai-lint|test-hooks|check-docs|check-comments|check-workflows|check-env-example|doctor"
BRANCH_FLAGS = r"(?:-[arv]+|--(?:all|remotes|verbose|show-current)|--(?:list|contains|merged|no-merged)(?:\s+[^-\s]\S*)?)"
TAG_FLAGS = r"(?:-n\d*|--sort(?:=\S+)?|--(?:contains|merged|no-merged|points-at)(?:\s+[^-\s]\S*)?)"
TAG_LIST = r"(?:-l|--list)(?:\s+(?:" + TAG_FLAGS + r"|[^-\s]\S*))*"
ALLOW: list[str] = [
    r"git\s+(?:status|log|diff|show|fetch|merge-base|rev-parse|ls-files|blame)" + END,
    r"git\s+branch(?:\s+" + BRANCH_FLAGS + r")*" + LAST,
    r"git\s+tag(?:\s+" + TAG_FLAGS + r")*(?:\s+" + TAG_LIST + r")?" + LAST,
    r"(?:grep|rg|cat|head|tail|ls|find|wc|sort|uniq|jq)" + END,
    r"make\s+(?:" + TARGETS + r")(?:\s+(?:" + TARGETS + r"))*" + LAST,
    r"pnpm\s+(?:test|run\s+(?:typecheck|lint|test)|exec\s+(?:vitest|playwright|tsc)|outdated|why|view|audit)" + END,
    r"npm\s+view" + END,
    r"node\s+scripts/[\w-]+\.mjs" + END,
    r"python3\s+-m\s+unittest" + END,
    r"gh\s+(?:pr\s+(?:view|diff|checks)|run\s+(?:view|list))" + END,
    r"gh\s+api\s+-X\s+GET\s+(?![^\s]*graphql)[^-\s]\S*" + LAST,
]
# Options that write a file, run a program or change state, on an otherwise read-only command.
DENY_ARGS = re.compile(
    r"\s(?:"
    + long_option(
        "output", "ext-diff", "no-index", "upload-pack", "pre-glob", "hostname-bin", "compress-program",
        "outputFile", "update-snapshots",
    )
    + r"|(?:-exec|-execdir|-ok|-okdir|-delete|-fls|-fprint\w*)(?![\w-]))"
)
# Command-specific rules: a pattern for the segment start, and a test that returns True to deny.
SPECIFIC: list[tuple[str, Callable[[str], bool]]] = [
    (r"sort" + END, lambda s: bool(re.search(r"\s-\w*o", s))),
    (r"uniq" + END, lambda s: sum(1 for w in s.split()[1:] if not w.startswith("-")) > 1),
    (r"pnpm\s+exec\s+tsc" + END, lambda s: "--noEmit" not in s or bool(re.search(r"\s(?:-b|--build)\b", s))),
    (r"pnpm\s+exec\s+playwright" + END, lambda s: bool(re.search(r"\s(?:install|install-deps)\b", s))),
    (r"pnpm\s+(?:test|run|exec\s+vitest)" + END, lambda s: bool(re.search(r"\s(?:-u|--update)\b", s))),
]
BENIGN_REDIRECT = re.compile(r"\d*>&\d+|\d*>\s*/dev/null")
SEPARATORS = re.compile(r"[;&|\n()]+")


def segments(command: str) -> list[str]:
    code = BENIGN_REDIRECT.sub(" ", expose(command))
    return [s.strip() for s in SEPARATORS.split(code) if s.strip()]


def segment_allowed(segment: str) -> bool:
    if re.search(r"[<>]", segment) or DENY_ARGS.search(segment) or re.search(SECRET, segment):
        return False
    if any(re.match(start, segment) and denies(segment) for start, denies in SPECIFIC):
        return False
    return any(re.match(pattern, segment) for pattern in ALLOW)


def first_blocked(command: str) -> str | None:
    blocked = next((s for s in segments(command) if not segment_allowed(s)), None)
    if blocked is None:
        blocked = next((f"{w} (a wildcard, variable or escape in a file argument)" for w in expanded_args(command)), None)
    return blocked


def allowed(command: str) -> bool:
    return first_blocked(command) is None


def main() -> int:
    try:
        event = read_event(io.StringIO(sys.stdin.read()))
        if event.get("tool_name", "Bash") != "Bash":
            return 0
        blocked = first_blocked(event.get("tool_input", {}).get("command", ""))
    except Exception:
        blocked = "(unreadable command)"
    if blocked is not None:
        print(pre_tool("deny", f"read-only agent: {blocked} is not on the allowlist"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
