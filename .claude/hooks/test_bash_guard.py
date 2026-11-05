# managed by project-template: change it upstream
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import types
import unittest
from unittest import mock

import bash_guard

HOOK = pathlib.Path(__file__).resolve().parent / "bash_guard.py"

DENY = [
    "git push --force origin dev",
    "git push -f",
    "git push origin +dev",
    "git push --force-with-lease",
    "rtk git push --force",
    "git -C repo push -fu origin dev",
    "git reset --hard HEAD~1",
    "git reset --ha",
    "rtk git reset --hard",
    "git diff --output=/tmp/x",
    "git diff --no-index a b",
    "git diff --ext-diff",
    "git log --output=x",
    "git show --ext-diff HEAD",
    "git diff --outp=/tmp/x",
    "git diff --o /tmp/x",
    "git log --no-ind a b",
    "git show --ext-d HEAD",
    "rtk git diff --output=/tmp/x",
    "git fetch --upload-pack=evil origin",
    "git fetch --upl=evil origin",
    "git fetch -u evil origin",
    "git branch -D dev",
    "docker compose down -v",
    "docker compose -f compose.yml down --volumes",
    "rm -rf /",
    "rm -rf ~",
    "rm -rf .",
    "rm -rf *",
    "rm -fr $HOME",
    'rm -rf "$HOME"',
    "cat .env",
    "source .env.local",
    "less .env.production",
    "cat ~/.ssh/id_ed25519",
    "cat ~/.aws/credentials",
    "cat deploy/server.pem",
    "echo ok && git push -f",
    'bash -c "git reset --hard"',
    "x=$(git push --force)",
    "ssh host 'rm -rf /'",
    "{ git push -f; }",
    "! git push -f",
    "/usr/bin/git push -f",
    "eval 'git push -f'",
    "eval git push -f",
    "timeout 5 git push -f",
    "nice git reset --hard",
    "xargs git push -f",
    "git --git-dir .git push -f",
    "git --work-tree . reset --hard",
    "grep TOKEN .env",
    "grep -A 3 TOKEN .env",
    "awk '{print}' .env.local",
    "cat api.key",
    'grep "" .env',
    "grep '' .env",
    "grep -e x .env",
    "grep -ex .env",
    "grep -f pat .env",
    "rg --regexp x .env",
    "rg --regexp=x .env",
    "sed -n p .env",
    "awk 1 .env.local",
    "grep -rn x ~/.ssh",
    "cat .e*",
    "cat .en?",
    "cat .[e]nv",
    "cat .*",
    "head deploy/*.pem",
    "grep TOKEN .e*",
    "cp .e* /tmp/x",
    "bash -c 'cat .e*'",
    "cat ~/.ss*/id_ed25519",
    "cat .{env,x}",
    "cat .e{n,}v",
    "head *.{pem,txt}",
    "cat .ENV",
    "cat .Env.local",
    "grep x .ENV",
    "cat ~/.SSH/id_ed25519",
    "cat .e\\nv",
    "grep x .e\\nv",
]
ASK = [
    "git push origin feat/x",
    "git push",
    "git tag v1.0.0",
    "gh pr merge 12",
    "gh release create v1",
    "gh workflow run deploy.yml",
    "make promote",
    "make release",
    "make rollback",
    "ssh host uptime",
    "scp a.txt host:b.txt",
    "make check && git push",
    "cat $F",
    'cat "$F"',
    "head -n 1 ${FILE}",
    "cat src/*.ts",
    "cat src/?.ts",
    "grep -n TODO *",
    "grep TOKEN $(ls)",
    "cat `ls`",
    "jq . $F",
    "cat {a,b}.ts",
    "cat a\\ b.txt",
]
ALLOW = [
    "git status",
    "git log --oneline",
    "git diff dev...HEAD",
    "git diff --exit-code",
    "git diff --output-indicator-new=+",
    "git diff -- README.md",
    "cat .env.example",
    "rm -rf node_modules",
    "rm -rf dist coverage",
    "rm -rf ./dist",
    "make check",
    "pnpm test",
    "grep -rn push docs",
    "docker compose down",
    "git tag -l",
    "git tag --list",
    "git fetch origin dev",
    "git fetch --prune",
    "git branch -d feat/x",
    "git branch --show-current",
    "git push-helper",
    'git commit -m "never run git push --force or cat .env"',
    "make release-notes",
    "rg -n 'api\\.key' src",
    'grep -rn "\\.pem" .gitignore',
    "grep -rn '\\.env' docs",
    "grep -rn 'a.*b' src",
    "rg -n '^export [$]' src",
    "awk '{print $1}' a.txt",
    "cat '*.ts'",
    "git tag --list v*",
    "ls src/*.ts",
    "git tag --contains HEAD",
    "git tag -n",
    "git tag --points-at HEAD",
    "git tag --merged dev",
    "git tag --no-merged dev",
    "git tag --sort=-v:refname",
    "cat src/monkey.keys.ts",
]


class ClassifyTest(unittest.TestCase):
    def assert_table(self, commands: list[str], want: str) -> None:
        for command in commands:
            with self.subTest(command=command):
                self.assertEqual(bash_guard.classify(command)[0], want)

    def test_deny(self) -> None:
        self.assert_table(DENY, "deny")

    def test_ask(self) -> None:
        self.assert_table(ASK, "ask")

    def test_allow(self) -> None:
        self.assert_table(ALLOW, "allow")

    def test_deny_wins_over_ask(self) -> None:
        decision, reason = bash_guard.classify("git push --force origin dev")
        self.assertEqual(decision, "deny")
        self.assertIn("force", reason)

    def test_search_deny_says_how_to_search_for_the_name(self) -> None:
        self.assertIn("\\.env", bash_guard.classify("grep -rn .env docs")[1])

    def test_wildcard_ask_names_the_reason(self) -> None:
        decision, reason = bash_guard.classify("cat src/*.ts")
        self.assertEqual(decision, "ask")
        self.assertIn("wildcard", reason)

    def test_extra_rules_are_anchored_at_a_command_start(self) -> None:
        rules = [("deny", r"make\s+nuke\b", "no nuking")]
        self.assertEqual(bash_guard.classify("cd x && make nuke", rules), ("deny", "no nuking"))
        self.assertEqual(bash_guard.classify("grep make nuke docs", rules)[0], "allow")


class LocalRulesTest(unittest.TestCase):
    def test_local_rule_that_does_not_compile_asks(self) -> None:
        broken = types.SimpleNamespace(RULES=[("deny", "(", "broken")])
        with mock.patch.dict(sys.modules, {"guard_local": broken}):
            rules = bash_guard._local_rules()
        self.assertEqual(len(rules), 1)
        self.assertEqual(rules[0][0], "ask")
        self.assertIn("guard_local.py does not load", rules[0][2])
        self.assertEqual(bash_guard.classify("git status", bash_guard.RULES + rules)[0], "ask")

    def test_valid_local_rules_are_kept(self) -> None:
        local = types.SimpleNamespace(RULES=[("deny", r"make\s+nuke\b", "no nuking")])
        with mock.patch.dict(sys.modules, {"guard_local": local}):
            self.assertEqual(bash_guard._local_rules(), local.RULES)


class FallbackTest(unittest.TestCase):
    def test_crash_fallback_blocks_risky(self) -> None:
        self.assertEqual(bash_guard.fallback('{"tool_input": {"command": "git push -f')[0], "deny")

    def test_crash_fallback_allows_harmless(self) -> None:
        self.assertEqual(bash_guard.fallback("{not json ls")[0], "allow")


class MainTest(unittest.TestCase):
    def run_hook(self, payload: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(HOOK)], input=payload, text=True, capture_output=True, timeout=30
        )

    def test_main_prints_nothing_for_allow(self) -> None:
        event = {"tool_name": "Bash", "tool_input": {"command": "git status"}}
        result = self.run_hook(json.dumps(event))
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_main_prints_a_deny_decision(self) -> None:
        event = {"tool_name": "Bash", "tool_input": {"command": "git reset --hard"}}
        result = self.run_hook(json.dumps(event))
        self.assertEqual(result.returncode, 0)
        output = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "PreToolUse")
        self.assertEqual(output["permissionDecision"], "deny")

    def test_main_falls_back_on_invalid_json(self) -> None:
        result = self.run_hook('{"tool_input": {"command": "git push -f')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
