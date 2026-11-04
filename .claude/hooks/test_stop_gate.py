# managed by project-template: change it upstream
from __future__ import annotations

import json
import pathlib
import subprocess
import tempfile
import unittest
from typing import Optional

import stop_gate
from hooklib import State

STATUS = " M src/a.ts\0?? src/b.tsx\0 D src/gone.ts\0 M README.md\0R  src/new name.ts\0src/old.ts\0?? other/x.ts\0"


class FakeRun:
    def __init__(self, status: str = STATUS, fail_on: str = "", out: str = "boom", code: int = 1, prefix: str = "") -> None:
        self.calls: list[list[str]] = []
        self.status, self.fail_on, self.out, self.code, self.prefix = status, fail_on, out, code, prefix

    def __call__(self, cmd: list[str], cwd: pathlib.Path, timeout: int = 120) -> subprocess.CompletedProcess:
        self.calls.append(cmd)
        if cmd[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(cmd, 0, self.prefix, "")
        if cmd[:2] == ["git", "status"]:
            return subprocess.CompletedProcess(cmd, 0, self.status, "")
        failed = self.fail_on in cmd
        return subprocess.CompletedProcess(cmd, self.code if failed else 0, self.out if failed else "", "")


class RealGitTest(unittest.TestCase):
    def test_new_file_in_a_new_directory_is_listed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
            (root / "packages" / "foo").mkdir(parents=True)
            (root / "packages" / "foo" / "a.ts").write_text("x")
            self.assertEqual(stop_gate.changed_code(root), ["packages/foo/a.ts"])


class GateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.state = State(self.root, "stop_gate", "s1")

    def test_respects_stop_hook_active(self) -> None:
        fake = FakeRun(fail_on="typecheck")
        self.assertIsNone(stop_gate.gate({"stop_hook_active": True}, self.root, fake, self.state))
        self.assertEqual(fake.calls, [])

    def test_no_code_change_no_run(self) -> None:
        fake = FakeRun(status=" M README.md\0 D a.ts\0")
        self.assertIsNone(stop_gate.gate({}, self.root, fake, self.state))
        self.assertEqual(fake.calls[-1], ["git", "status", "--porcelain", "-z", "--untracked-files=all"])
        self.assertNotIn(["pnpm", "run", "typecheck"], fake.calls)

    def test_changed_code_filters_deleted_and_non_code(self) -> None:
        self.assertEqual(stop_gate.changed_code(self.root, FakeRun()), ["src/a.ts", "src/b.tsx", "src/new name.ts", "other/x.ts"])

    def test_changed_code_is_relative_to_the_project_root(self) -> None:
        fake = FakeRun(prefix="src/")
        self.assertEqual(stop_gate.changed_code(self.root, fake), ["a.ts", "b.tsx", "new name.ts"])

    def test_blocks_on_typecheck_failure(self) -> None:
        out = stop_gate.gate({}, self.root, FakeRun(fail_on="typecheck", out="TS2322"), self.state)
        decoded = json.loads(out)
        self.assertEqual(decoded["decision"], "block")
        self.assertIn("pnpm run typecheck failed (block 1/2):", decoded["reason"])
        self.assertIn("TS2322", decoded["reason"])

    def test_vitest_gets_the_changed_files(self) -> None:
        fake = FakeRun()
        stop_gate.gate({}, self.root, fake, self.state)
        self.assertEqual(fake.calls[-1], ["pnpm", "exec", "vitest", "related", "--run", "--passWithNoTests", "--project", "!*-int", "src/a.ts", "src/b.tsx", "src/new name.ts", "other/x.ts"])

    def test_caps_blocks_per_session(self) -> None:
        fake = FakeRun(fail_on="typecheck")
        self.assertIsNotNone(stop_gate.gate({}, self.root, fake, self.state))
        self.assertIsNotNone(stop_gate.gate({}, self.root, fake, self.state))
        self.assertIsNone(stop_gate.gate({}, self.root, fake, self.state))

    def assert_not_run(self, out: Optional[str], text: str) -> None:
        self.assertEqual(list(json.loads(out)), ["systemMessage"])
        self.assertIn("NOT RUN", json.loads(out)["systemMessage"])
        self.assertIn(text, json.loads(out)["systemMessage"])
        self.assertEqual(self.state.load(), {})

    def test_db_down_is_not_run(self) -> None:
        fake = FakeRun(fail_on="vitest", out="connect ECONNREFUSED 127.0.0.1:5432")
        out = stop_gate.gate({}, self.root, fake, self.state)
        self.assert_not_run(out, "tests need the database, start it and rerun")

    def test_missing_pnpm_is_not_run(self) -> None:
        out = stop_gate.gate({}, self.root, FakeRun(fail_on="typecheck", code=127), self.state)
        self.assert_not_run(out, "pnpm is not installed")

    def test_timeout_is_not_run(self) -> None:
        out = stop_gate.gate({}, self.root, FakeRun(fail_on="typecheck", code=124), self.state)
        self.assert_not_run(out, "timed out")

    def test_passes_when_checks_pass(self) -> None:
        fake = FakeRun()
        self.assertIsNone(stop_gate.gate({}, self.root, fake, self.state))
        self.assertEqual(len(fake.calls), 4)


if __name__ == "__main__":
    unittest.main()
