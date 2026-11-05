# managed by project-template: change it upstream
from __future__ import annotations

import io
import re
import sys

from hooklib import glob_targets_secret, pre_tool, read_event

# A command word starts the line or follows a separator, so `cd x && git push` counts and `grep git push` does not.
START = r"(?:^|[;&|(\n{!]\s*)"
_ARGS = r"(?:-\S+\s+(?:[^-\s]\S*\s+)?)*"
# Wrappers that still run the command after them: VAR=val, do/then/else, sudo/env/nice/xargs, rtk, ssh host, sh -c.
WRAP = (
    r"(?:\w+=\S*\s+"
    r"|(?:do|then|else)\s+"
    r"|(?:sudo|env|time|nohup|exec|command|nice|xargs)\s+" + _ARGS + r"(?:\w+=\S*\s+)*"
    r"|timeout\s+" + _ARGS + r"\S+\s+"
    r"|eval\s+"
    r"|rtk\s+(?:proxy\s+)?"
    r"|ssh\s+" + _ARGS + r"\S+\s+"
    r"|docker(?:-compose|\s+compose)?\s+" + _ARGS + r"(?:exec|run)\s+" + _ARGS + r"\S+\s+"
    r"|(?:ba|z)?sh\s+-\w*c\s+"
    r")*"
)
START += WRAP + r"(?:\S*/)?"
SEG = r"[^;&|\n]*"
GIT = r"git\s+(?:-[Cc]\s+\S+\s+|--(?:git-dir|work-tree|namespace)\s+\S+\s+|--[\w-]+(?:=\S*)?\s+)*"
END = r"(?=\s|$|[;&|)])"
WORD_END = r"(?![\w-])"


def long_option(*names: str) -> str:
    # git, sort and other getopt_long tools accept any unambiguous prefix of a long option.
    def prefixes(name: str) -> str:
        tail = ""
        for char in reversed(name[1:]):
            tail = "(?:" + re.escape(char) + tail + ")?"
        return re.escape(name[0]) + tail

    return r"--(?:" + "|".join(prefixes(name) for name in names) + r")" + WORD_END


_SHELL_C = re.compile(r"(?:^|[\s;&|({!])(?:(?:\S*/)?(?:ba|z|da)?sh\s+(?:-\w+\s+)*-\w*c|eval)\s*$")
_SSH_HOST = re.compile(r"(?:^|[\s;&|(])ssh\s+" + _ARGS + r"[^-\s]\S*\s+$")
_FEEDS = re.compile(r"(?:^|[\s;&|(])(?:(?:\S*/)?(?:ba|z|da)?sh|ssh)\b")
_HEREDOC = re.compile(r"<<(-?)\s*(['\"]?)([\w.-]+)\2")
_SEPARATORS = re.compile(r"[;&|()<>\n`]")

# Case-insensitive: macOS file systems open .ENV as .env.
SECRET = (
    r"(?i:(?<![^\s/=])(?:\.env(?!\.(?:example|sample|template)(?![\w.-]))(?:\.[\w-]+)*(?![\w.-])"
    r"|\.(?:ssh|aws)(?:/|(?![\w.-]))|[\w.-]*\.(?:pem|key)(?![\w.-])))"
)
READER = r"(?:cat|less|more|head|tail|bat|batcat|nl|tac|xxd|od|strings|base64|jq|sort|uniq|cp|source|\.)\s"
# Any secret name after a search tool counts, even where it could be the pattern: -e, -f and "" make that unknowable.
SEARCHER = r"(?:grep|egrep|fgrep|rg|awk|sed)\s"
RM_TARGET = r"(?:/\*?|~/?\*?|\.{1,2}/?\*?|\*|\$\{?HOME\}?/?\*?)"

RULES: list[tuple[str, str, str]] = [
    (
        "deny",
        GIT + r"push" + WORD_END + SEG + r"\s(?:--force\b|-\w*f\w*\b|\+\S)",
        "force-push rewrites shared history; push normally or open a PR.",
    ),
    ("deny", GIT + r"reset" + WORD_END + SEG + r"\s--ha\w*", "git reset --hard throws away uncommitted work."),
    (
        "deny",
        GIT + r"(?:diff|log|show)" + WORD_END + SEG + r"\s" + long_option("output", "ext-diff", "no-index"),
        "--output writes files, --ext-diff runs programs and --no-index reads outside the repo.",
    ),
    (
        "deny",
        GIT + r"fetch" + WORD_END + SEG + r"\s(?:--upl[\w-]*|-\w*u\w*\b)",
        "git fetch --upload-pack runs an arbitrary program.",
    ),
    (
        "deny",
        GIT + r"branch" + WORD_END + SEG + r"\s(?:-\w*[Df]\w*\b|--forc\w*)",
        "force-deleting or moving a branch loses commits; use git branch -d.",
    ),
    (
        "deny",
        r"docker(?:-compose|\s+compose)\b" + SEG + r"\bdown\b" + SEG + r"\s(?:-\w*v\w*\b|--volumes\b)",
        "docker compose down -v deletes the database volumes.",
    ),
    (
        "deny",
        r"rm\s+(?:\S+\s+)*(?:-\w*[rR]\w*|--recursive)\s+(?:\S+\s+)*" + RM_TARGET + END,
        "rm -rf on /, ~, ., * or $HOME deletes far more than intended.",
    ),
    ("deny", READER + SEG + SECRET, "do not print or copy secret files (.env, keys, ~/.ssh, ~/.aws)."),
    (
        "deny",
        SEARCHER + SEG + SECRET,
        "do not search inside secret files (.env, keys, ~/.ssh, ~/.aws); to search for the name itself, escape the dot (\\.env).",
    ),
    ("ask", GIT + r"push" + WORD_END, "git push publishes commits; confirm the branch first."),
    ("ask", GIT + r"tag\s+(?!(?:-l|--list|-n\d*|--contains|--points-at|--merged|--no-merged|--sort)(?![\w-]))\S", "git tag creates or deletes a release tag."),
    ("ask", r"gh\s+pr\s+merge\b", "merging a PR changes a shared branch."),
    ("ask", r"gh\s+release\s+(?:create|delete|edit|upload)\b", "gh release changes a published release."),
    ("ask", r"gh\s+workflow\s+run\b", "gh workflow run can start a deploy."),
    ("ask", r"gh\s+repo\s+(?:create|delete|edit|rename|archive)\b", "gh repo changes a repository."),
    ("ask", r"make\s+" + _ARGS + r"(?:promote|release|rollback)" + WORD_END, "this make target deploys or releases."),
    ("ask", r"(?:ssh|scp)\s", "ssh and scp reach another machine."),
]

# A reader or searcher whose file arguments the shell expands (globs, $VAR, $(...)) could reach any file.
READS = re.compile(START + r"(?:" + READER + r"|" + SEARCHER + r")(" + SEG + r")")
EXPANDS = re.compile(r"[*?[{$\\]")
WILDCARD_SECRET = "this wildcard can match secret files (.env, keys, ~/.ssh, ~/.aws); name the files you need."
WILDCARD_ASK = "a wildcard, variable or escape in a file argument can expand to a secret file; confirm the files it reads."

RISKY = r"push|reset|rm\s|force|--volumes|down\s+-v|\.env|ssh|scp|tag|release|deploy"


def _local_rules() -> list[tuple[str, str, str]]:
    try:
        import guard_local

        for _, pattern, _ in guard_local.RULES:
            re.compile(START + pattern)
        return list(guard_local.RULES)
    except Exception as error:
        return [("ask", "", f"guard_local.py does not load ({error}); fix it.")]


LOCAL_RULES = _local_rules()


# Index just past the quote opened at text[i], or None when it never closes.
def _skip_quote(text: str, i: int) -> int | None:
    q, j = text[i], i + 1
    while j < len(text):
        if q == '"' and text[j] == "\\":
            j += 2
            continue
        if q == '"' and text.startswith("$(", j):
            j = _close_paren(text, j + 1) + 1
            continue
        if text[j] == q:
            return j + 1
        j += 1
    return None


def _heredoc_bodies(text: str, j: int, pending: list) -> tuple[list[str], int]:
    bodies = []
    for delim, dash, *_ in pending:
        start = j
        while True:
            nl = text.find("\n", j)
            line = text[j:] if nl < 0 else text[j:nl]
            if (line.lstrip("\t") if dash else line) == delim:
                bodies.append(text[start:j])
                j = len(text) if nl < 0 else nl + 1
                break
            if nl < 0:
                bodies.append(text[start:])
                j = len(text)
                break
            j = nl + 1
    return bodies, j


# Index of the ')' matching the '(' at text[i], skipping quotes and heredoc bodies.
def _close_paren(text: str, i: int) -> int:
    depth, j, pending = 0, i, []
    while j < len(text):
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if text.startswith("<<", j) and not text.startswith("<<<", j):
            m = _HEREDOC.match(text, j)
            if m:
                pending.append((m.group(3), m.group(1)))
                j = m.end()
                continue
        if c == "\n" and pending:
            _, j = _heredoc_bodies(text, j + 1, pending)
            pending = []
            continue
        if c in "'\"":
            k = _skip_quote(text, j)
            j = len(text) if k is None else k
            continue
        if c == "`":
            k = text.find("`", j + 1)
            j = len(text) if k < 0 else k + 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return j
        j += 1
    return len(text)


def _substitutions(text: str, depth: int, mask: bool = False) -> str:
    sub = "$ ; " if mask else " ; "
    out, j = [], 0
    while j < len(text):
        if text[j] == "\\":
            j += 2
            continue
        if text.startswith("$(", j):
            k = _close_paren(text, j + 1)
            out.append(sub + expose(text[j + 2 : k], depth + 1, mask) + " ; ")
            j = k + 1
            continue
        if text[j] == "`":
            k = text.find("`", j + 1)
            k = len(text) if k < 0 else k
            out.append(sub + expose(text[j + 1 : k], depth + 1, mask) + " ; ")
            j = k + 1
            continue
        j += 1
    return "".join(out)


# Keeps only what a shell would run; with mask, quoted words become "_" (or "_$" if they expand) and substitutions "$".
def expose(text: str, depth: int = 0, mask: bool = False) -> str:
    if depth > 8:
        return text
    sub = "$ ; " if mask else " ; "
    out, pending, j = [], [], 0
    while j < len(text):
        c = text[j]
        if c == "\\":
            out.append(text[j : j + 2])
            j += 2
            continue
        if text.startswith("<<", j) and not text.startswith("<<<", j):
            m = _HEREDOC.match(text, j)
            if m:
                segment = re.split(r"[;&|\n(]", "".join(out))[-1]
                pending.append((m.group(3), m.group(1), bool(m.group(2)), bool(_FEEDS.search(segment))))
                out.append(" ")
                j = m.end()
                continue
        if c == "\n" and pending:
            out.append("\n")
            bodies, j = _heredoc_bodies(text, j + 1, pending)
            for body, (_, _, quoted, feeds) in zip(bodies, pending):
                if feeds:
                    out.append(expose(body, depth + 1, mask) + "\n")
                elif not quoted:
                    out.append(_substitutions(body, depth, mask))
            pending = []
            continue
        if c == "`":
            k = text.find("`", j + 1)
            k = len(text) if k < 0 else k
            out.append(sub + expose(text[j + 1 : k], depth + 1, mask) + " ; ")
            j = k + 1
            continue
        if text.startswith("$(", j):
            k = _close_paren(text, j + 1)
            out.append(sub + expose(text[j + 2 : k], depth + 1, mask) + " ; ")
            j = k + 1
            continue
        if c in "'\"":
            k = _skip_quote(text, j)
            if k is None:
                # An unterminated quote is treated as commands rather than let through.
                out.append(" ; " + expose(text[j + 1 :], depth + 1, mask))
                break
            inner = text[j + 1 : k - 1]
            before = "".join(out)
            if _SHELL_C.search(before) or _SSH_HOST.search(before):
                out.append(" ; " + expose(inner, depth + 1, mask) + " ; ")
            elif mask:
                out.append("_$" if c == '"' and "$" in re.sub(r"\\.|\$\(", "", inner) else "_")
                if c == '"':
                    out.append(_substitutions(inner, depth, mask))
            else:
                out.append(_SEPARATORS.sub(" ", inner.replace('\\"', " ")))
                if c == '"':
                    out.append(_substitutions(inner, depth))
            j = k
            continue
        out.append(c)
        j += 1
    return "".join(out)


# Words the shell expands or unescapes in the file arguments of readers and searchers.
def expanded_args(command: str) -> list[str]:
    masked = expose(command, mask=True)
    words = (w for m in READS.finditer(masked) for w in m.group(1).split())
    return [w for w in words if EXPANDS.search(w)]


def unescape(word: str) -> str:
    return re.sub(r"\\(.)", r"\1", word)


def classify(command: str, rules: list[tuple[str, str, str]] = RULES + LOCAL_RULES) -> tuple[str, str]:
    code = expose(command)
    expanded = expanded_args(command)
    if any(glob_targets_secret(unescape(w)) for w in expanded):
        return "deny", WILDCARD_SECRET
    for wanted in ("deny", "ask"):
        for decision, pattern, reason in rules:
            if decision == wanted and re.search(START + pattern, code):
                return decision, reason
    if expanded:
        return "ask", WILDCARD_ASK
    return "allow", ""


def fallback(raw: str) -> tuple[str, str]:
    if re.search(RISKY, raw):
        return "deny", "bash_guard could not read this command and it looks risky; run it by hand."
    return "allow", ""


def main() -> int:
    raw = sys.stdin.read()
    try:
        event = read_event(io.StringIO(raw))
        if event.get("tool_name", "Bash") != "Bash":
            return 0
        decision, reason = classify(event.get("tool_input", {}).get("command", ""))
    except Exception:
        decision, reason = fallback(raw)
    if decision != "allow":
        print(pre_tool(decision, reason))
    return 0


if __name__ == "__main__":
    sys.exit(main())
