# managed by project-template: change it upstream
from __future__ import annotations

import io
import json
import os
import pathlib
import sys
import tempfile
import time
import unittest
from unittest import mock

import hooklib


class ReadEventTest(unittest.TestCase):
    def test_empty_input_is_an_empty_event(self) -> None:
        self.assertEqual(hooklib.read_event(io.StringIO("")), {})

    def test_invalid_json_raises(self) -> None:
        with self.assertRaises(ValueError):
            hooklib.read_event(io.StringIO("{nope"))

    def test_reads_an_object(self) -> None:
        self.assertEqual(hooklib.read_event(io.StringIO('{"a": 1}')), {"a": 1})


class SecretPathTest(unittest.TestCase):
    def test_secret_paths(self) -> None:
        for path in (".env", "a/.env.local", "/home/u/.ssh", "~/.ssh/id_ed25519", "/home/u/.aws/credentials", "x.PEM", "k.key"):
            with self.subTest(path=path):
                self.assertTrue(hooklib.is_secret_path(path))

    def test_plain_paths(self) -> None:
        for path in (".env.example", "src/a.ts", "docs/ssh.md", "a.keys.ts", "/home/u/notes", ""):
            with self.subTest(path=path):
                self.assertFalse(hooklib.is_secret_path(path))

    def test_globs_that_target_secrets(self) -> None:
        for pattern in (".e*", "**/.env*", ".en?", ".[e]nv", ".*", "*.pem", "deploy/*.KEY", "~/.ss*/id", "**/.env", "**/{.env,a}", "{.env,x}", "**/*.{pem,key}", ".e{n,}v", "**/.ENV*", ".{e,x}*", "{,x}" * 9 + ".{env,x}"):
            with self.subTest(pattern=pattern):
                self.assertTrue(hooklib.glob_targets_secret(pattern))

    def test_globs_that_do_not(self) -> None:
        for pattern in ("*", "**/*", "src/*.ts", "*.*", "$F", "**/*.md", ".env.example", "?", "{a,b}.ts", "src/{x,y}/*.ts"):
            with self.subTest(pattern=pattern):
                self.assertFalse(hooklib.glob_targets_secret(pattern))


class ExpandBracesTest(unittest.TestCase):
    def test_expands_nested_and_sequential_alternatives(self) -> None:
        self.assertEqual(sorted(hooklib.expand_braces("a{b,c}d{e,f}")), ["abde", "abdf", "acde", "acdf"])
        self.assertEqual(sorted(hooklib.expand_braces("x{a,{b,c}}")), ["xa", "xb", "xc"])
        self.assertEqual(hooklib.expand_braces("plain"), ["plain"])

    def test_stays_bounded(self) -> None:
        self.assertLessEqual(len(hooklib.expand_braces("{a,b}" * 20)), hooklib.MAX_BRACE_WORDS + 2)


class ProjectDirTest(unittest.TestCase):
    def test_env_wins(self) -> None:
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": "/p"}):
            self.assertEqual(hooklib.project_dir({"cwd": "/c"}), pathlib.Path("/p"))

    def test_event_cwd_then_process_cwd(self) -> None:
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": ""}):
            self.assertEqual(hooklib.project_dir({"cwd": "/c"}), pathlib.Path("/c"))
            self.assertEqual(hooklib.project_dir({}), pathlib.Path.cwd())


class OutputTest(unittest.TestCase):
    def test_pre_tool(self) -> None:
        out = json.loads(hooklib.pre_tool("ask", "why"))["hookSpecificOutput"]
        self.assertEqual(
            out,
            {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": "why"},
        )

    def test_stop_block(self) -> None:
        self.assertEqual(json.loads(hooklib.stop_block("why")), {"decision": "block", "reason": "why"})

    def test_session_context(self) -> None:
        out = json.loads(hooklib.session_context("hi"))["hookSpecificOutput"]
        self.assertEqual(out, {"hookEventName": "SessionStart", "additionalContext": "hi"})


class RunTest(unittest.TestCase):
    def test_captures_text(self) -> None:
        result = hooklib.run([sys.executable, "-c", "print('ok')"], pathlib.Path.cwd())
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "ok"))

    def test_timeout_returns_124(self) -> None:
        cmd = [sys.executable, "-c", "import time; time.sleep(5)"]
        self.assertEqual(hooklib.run(cmd, pathlib.Path.cwd(), timeout=1).returncode, 124)

    def test_timeout_kills_grandchildren(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pid_file = pathlib.Path(tmp) / "pid"
            child = "import os, time; open(r'%s', 'w').write(str(os.getpid())); time.sleep(8)" % pid_file
            code = "import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', %r]); time.sleep(8)" % child
            started = time.monotonic()
            result = hooklib.run([sys.executable, "-c", code], pathlib.Path.cwd(), timeout=1)
            self.assertEqual(result.returncode, 124)
            self.assertLess(time.monotonic() - started, 4)
            pid = int(pid_file.read_text())
            time.sleep(0.3)
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)

    def test_missing_program_returns_127(self) -> None:
        self.assertEqual(hooklib.run(["no-such-program-x"], pathlib.Path.cwd()).returncode, 127)


class StateTest(unittest.TestCase):
    def test_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state = hooklib.State(pathlib.Path(tmp), "stop_gate", "s1")
            self.assertEqual(state.load(), {})
            state.save({"tries": 2})
            self.assertEqual(state.load(), {"tries": 2})
            self.assertTrue((pathlib.Path(tmp) / ".claude/state/stop_gate-s1.json").is_file())

    def test_session_id_cannot_leave_the_state_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hooklib.State(pathlib.Path(tmp), "x", "../../evil").save({})
            self.assertEqual(len(list((pathlib.Path(tmp) / ".claude/state").iterdir())), 1)

    def test_corrupt_state_loads_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state = hooklib.State(pathlib.Path(tmp), "x", "s")
            state.save({})
            state.path.write_text("{broken")
            self.assertEqual(state.load(), {})


if __name__ == "__main__":
    unittest.main()
