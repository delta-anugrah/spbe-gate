# managed by project-template: change it upstream
from __future__ import annotations

import io
import pathlib
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr

import hooklib
import post_edit


class FakeRun:
    def __init__(self, fail_on: str = "", code: int = 1, stderr: str = "boom") -> None:
        self.calls: list[list[str]] = []
        self.fail_on, self.code, self.stderr = fail_on, code, stderr

    def __call__(self, cmd: list[str], cwd: pathlib.Path, timeout: int = 120) -> subprocess.CompletedProcess:
        self.calls.append(cmd)
        failed = self.fail_on in cmd
        return subprocess.CompletedProcess(cmd, self.code if failed else 0, "", self.stderr if failed else "")


class CommandsForTest(unittest.TestCase):
    def test_code_gets_prettier_then_eslint(self) -> None:
        for name in ("a.ts", "a.tsx", "a.mts", "a.cts", "a.js", "a.mjs", "a.cjs"):
            with self.subTest(name=name):
                cmds = post_edit.commands_for(name)
                self.assertEqual([c[2] for c in cmds], ["prettier", "eslint"])
                self.assertEqual(cmds[1], ["pnpm", "exec", "eslint", "--max-warnings=0", "--no-warn-ignored", name])

    def test_docs_and_config_get_prettier_only(self) -> None:
        for name in ("a.md", "a.json", "a.yml", "a.yaml", "a.css"):
            with self.subTest(name=name):
                self.assertEqual(post_edit.commands_for(name), [["pnpm", "exec", "prettier", "--write", name]])

    def test_other_files_and_ignored_folders_get_nothing(self) -> None:
        for name in ("a.py", "Makefile", "node_modules/x.js", "dist/a.ts", "apps/web/.next/a.js", ".claude/state/a.json"):
            with self.subTest(name=name):
                self.assertEqual(post_edit.commands_for(name), [])


class CheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_without_node_modules_nothing_runs(self) -> None:
        fake, err = FakeRun(), io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(post_edit.check("a.ts", self.root, fake), (0, ""))
        self.assertEqual(fake.calls, [])
        self.assertIn("NOT RUN: post_edit (run make setup)", err.getvalue())

    def test_passes_when_every_command_passes(self) -> None:
        (self.root / "node_modules").mkdir()
        fake = FakeRun()
        self.assertEqual(post_edit.check("a.ts", self.root, fake), (0, ""))
        self.assertEqual(len(fake.calls), 2)

    def test_a_failing_command_returns_2_and_stops(self) -> None:
        (self.root / "node_modules").mkdir()
        fake = FakeRun(fail_on="prettier")
        code, message = post_edit.check("a.ts", self.root, fake)
        self.assertEqual(code, 2)
        self.assertIn("pnpm exec prettier --write a.ts failed:", message)
        self.assertEqual(len(fake.calls), 1)

    def test_eslint_failure_names_eslint_and_keeps_the_last_40_lines(self) -> None:
        (self.root / "node_modules").mkdir()
        fake = FakeRun(fail_on="eslint", stderr="\n".join(f"line {i}" for i in range(100)))
        code, message = post_edit.check("a.ts", self.root, fake)
        self.assertEqual(code, 2)
        self.assertIn("eslint", message.splitlines()[0])
        self.assertEqual(len(message.splitlines()), 41)
        self.assertIn("line 99", message)
        self.assertNotIn("line 59\n", message)

    def test_timeout_and_missing_program_are_failures(self) -> None:
        (self.root / "node_modules").mkdir()
        for code in (hooklib.TIMED_OUT, hooklib.NOT_FOUND):
            with self.subTest(code=code):
                self.assertEqual(post_edit.check("a.md", self.root, FakeRun(fail_on="prettier", code=code))[0], 2)

    def test_no_commands_means_no_output(self) -> None:
        (self.root / "node_modules").mkdir()
        fake = FakeRun()
        self.assertEqual(post_edit.check("a.py", self.root, fake), (0, ""))
        self.assertEqual(fake.calls, [])


if __name__ == "__main__":
    unittest.main()
