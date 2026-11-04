# managed by project-template: change it upstream
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import unittest

import readonly_bash

HOOK = pathlib.Path(__file__).resolve().parent / "readonly_bash.py"


class AllowedTest(unittest.TestCase):
    def test_read_only_commands_pass(self) -> None:
        for command in [
            "git diff origin/dev...HEAD",
            "git fetch origin dev",
            "make check",
            "pnpm exec vitest run",
            "pnpm exec playwright test",
            "gh pr view 3",
            "git log --oneline -15 | head -5",
            "make test 2>&1",
            "grep -rn 'a && b' docs",
            "python3 -m unittest discover -s .claude/hooks",
            "git tag",
            "git tag --list v*",
            "git tag --sort=-v:refname",
            "git tag -l v1 --contains abc",
            "git tag -l 'v*' --sort=-v:refname",
            "git branch",
            "git branch -vv",
            "git branch -a --contains abc123",
            "git branch --show-current",
            "gh api -X GET /repos/o/r/pulls",
            "make check test",
            "make check-env-example",
            "uniq -c a",
            "pnpm exec tsc --noEmit",
            "pnpm exec playwright test",
            "cat .env.example",
            "grep -rn 'a.*b' src",
            "ls src/*.ts",
        ]:
            self.assertTrue(readonly_bash.allowed(command), command)

    def test_everything_else_is_denied(self) -> None:
        for command in [
            "git push",
            "git commit -m x",
            "rm a",
            "pnpm add left-pad",
            "git diff && rm a",
            "make release",
            "cat a > b",
            "git diff --output=x",
            "git diff --outp=x",
            "git log --no-ind a b",
            "sort --out=x a",
            "sort --compress-prog=sh a",
            "rg --pr=sh x",
            "find . -delete",
            "find . -exec rm {} ;",
            "git branch -D x",
            "echo $(rm a)",
            "ls `rm a`",
            "sort -o a a",
            "gh api -X POST /x",
            "bash -c 'rm a'",
            "rg --pre sh x",
            "rg --pre=sh x",
            "sort --compress-program=sh a",
            "sort -o b a",
            "uniq a b",
            "find . -fls out",
            "find . -fprint out",
            "find . -fprintf out x",
            "find . -ok rm {} ;",
            "find . -okdir rm {} ;",
            "make check -f evil.mk",
            "make check -C /tmp",
            "make check --file evil.mk",
            "make check SHELL=evil",
            "make release",
            "gh api -X GET /x --method DELETE",
            "gh api -X GET /x -f a=b",
            "gh api -X GET /x -F a=b",
            "gh api -X GET /x --field a=b",
            "gh api -X GET /x --raw-field a=b",
            "gh api -X GET /x --input f",
            "gh api -X GET /graphql",
            "gh api /x",
            "git branch --delete x",
            "git branch newbranch",
            "git branch -f x",
            "git branch -u origin/x",
            "git branch -vv -D x",
            "git tag v1",
            "git tag --sort=x v9",
            "git tag --contains abc v9",
            "git tag -d v1",
            "git tag --list v1 -d x",
            "pnpm exec tsc",
            "pnpm exec tsc -b",
            "pnpm exec playwright install",
            "pnpm exec playwright test --update-snapshots",
            "pnpm exec vitest run -u",
            "pnpm exec vitest run --outputFile=x",
            "cat .env",
            "head .env",
            "tail -n 3 .env.local",
            "cat .e*",
            "cat $F",
            "cat src/*.ts",
            'grep -n x "$F"',
            "head -n 1 ${F}",
            "jq . src/*.json",
            "grep -rn x ~/.ssh",
            "cat .{env,x}",
            "cat .e{n,}v",
            "cat .ENV",
            "head .Env.local",
            "cat .e\\nv",
        ]:
            self.assertFalse(readonly_bash.allowed(command), command)


class MainTest(unittest.TestCase):
    def run_hook(self, payload: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(HOOK)], input=payload, text=True, capture_output=True, timeout=30)

    def test_allowed_command_prints_nothing(self) -> None:
        result = self.run_hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": "make check"}}))
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_denied_command_names_the_segment(self) -> None:
        result = self.run_hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push"}}))
        output = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(output["permissionDecision"], "deny")
        self.assertEqual(output["permissionDecisionReason"], "read-only agent: git push is not on the allowlist")

    def test_wildcard_reason_names_the_word(self) -> None:
        result = self.run_hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": "cat src/*.ts"}}))
        reason = json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("src/*.ts", reason)

    def test_invalid_json_is_denied(self) -> None:
        result = self.run_hook("{not json")
        self.assertEqual(json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
