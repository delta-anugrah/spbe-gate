# managed by project-template: change it upstream
from __future__ import annotations

import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import session_guard


def line(role: str, **usage: int) -> str:
    return json.dumps({"message": {"role": role, "usage": usage}})


class UsageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = pathlib.Path(self.tmp.name) / "t.jsonl"

    def test_sums_the_three_fields_of_the_last_assistant_line(self) -> None:
        rows = [
            line("assistant", input_tokens=1, cache_read_input_tokens=1),
            line("assistant", input_tokens=10, cache_read_input_tokens=200, cache_creation_input_tokens=3000, output_tokens=99),
            json.dumps({"message": {"role": "user", "content": "hi"}}),
            "not json",
        ]
        self.path.write_text("\n".join(rows) + "\n")
        self.assertEqual(session_guard.usage_tokens(self.path), 3210)

    def test_missing_keys_count_zero(self) -> None:
        self.path.write_text(line("assistant", input_tokens=5) + "\n")
        self.assertEqual(session_guard.usage_tokens(self.path), 5)

    def test_none_without_assistant_usage_or_file(self) -> None:
        self.path.write_text(json.dumps({"message": {"role": "user"}}) + "\n")
        self.assertIsNone(session_guard.usage_tokens(self.path))
        self.assertIsNone(session_guard.usage_tokens(self.path.with_name("missing.jsonl")))


class UsageHardeningTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = pathlib.Path(self.tmp.name) / "t.jsonl"

    def test_skips_sidechain_and_zero_usage_lines(self) -> None:
        side = json.dumps({"isSidechain": True, "message": {"role": "assistant", "usage": {"input_tokens": 9999}}})
        rows = [line("assistant", input_tokens=700), side, line("assistant", input_tokens=0)]
        self.path.write_text("\n".join(rows) + "\n")
        self.assertEqual(session_guard.usage_tokens(self.path), 700)

    def test_reads_only_the_tail_of_a_big_file(self) -> None:
        filler = json.dumps({"message": {"role": "user", "content": "x" * 200}})
        self.path.write_text(line("assistant", input_tokens=5) + "\n" + "\n".join([filler] * 50) + "\n" + line("assistant", input_tokens=42) + "\n")
        with mock.patch.object(session_guard, "read_lines", wraps=session_guard.read_lines) as spy:
            self.assertEqual(session_guard.usage_tokens(self.path, tail=2000), 42)
        self.assertEqual([c.args[1] for c in spy.call_args_list], [2000])

    def test_falls_back_to_a_full_read(self) -> None:
        filler = json.dumps({"message": {"role": "user", "content": "x" * 200}})
        self.path.write_text(line("assistant", input_tokens=5) + "\n" + "\n".join([filler] * 50) + "\n")
        self.assertEqual(session_guard.usage_tokens(self.path, tail=2000), 5)


class DecideTest(unittest.TestCase):
    def test_soft_at_sixty_percent(self) -> None:
        level, reason = session_guard.decide(120000, 200000, [], False)
        self.assertEqual(level, "soft")
        self.assertIn("60", reason)
        self.assertIn("recommend a new session", reason)

    def test_hard_at_seventy_five_percent(self) -> None:
        level, reason = session_guard.decide(150000, 200000, ["soft"], False)
        self.assertEqual(level, "hard")
        self.assertIn("handoff skill", reason)

    def test_hard_wins_when_nothing_fired(self) -> None:
        self.assertEqual(session_guard.decide(150000, 200000, [], False)[0], "hard")

    def test_each_level_fires_once(self) -> None:
        self.assertEqual(session_guard.decide(150000, 200000, ["soft", "hard"], False), (None, None))
        self.assertEqual(session_guard.decide(120000, 200000, ["soft"], False), (None, None))

    def test_quiet_below_soft_and_when_unknown_or_active(self) -> None:
        self.assertEqual(session_guard.decide(119999, 200000, [], False), (None, None))
        self.assertEqual(session_guard.decide(None, 200000, [], False), (None, None))
        self.assertEqual(session_guard.decide(190000, 200000, [], True), (None, None))

    def test_window_comes_from_the_environment(self) -> None:
        with mock.patch.dict(os.environ, {"CLAUDE_CONTEXT_WINDOW": "100000"}):
            self.assertEqual(session_guard.context_window(), 100000)
            self.assertEqual(session_guard.decide(61000, session_guard.context_window(), [], False)[0], "soft")

    def test_non_positive_window_falls_back(self) -> None:
        for value in ("0", "-5"):
            with mock.patch.dict(os.environ, {"CLAUDE_CONTEXT_WINDOW": value}):
                self.assertEqual(session_guard.context_window(), 200000)

    def test_bad_window_falls_back(self) -> None:
        with mock.patch.dict(os.environ, {"CLAUDE_CONTEXT_WINDOW": "abc"}):
            self.assertEqual(session_guard.context_window(), 200000)


class GuardTest(unittest.TestCase):
    def test_records_the_level_and_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            transcript = root / "t.jsonl"
            transcript.write_text(line("assistant", input_tokens=130000) + "\n")
            event = {"transcript_path": str(transcript), "session_id": "s1"}
            state = session_guard.State(root, "session_guard", "s1")
            out = json.loads(session_guard.guard(event, state))
            self.assertEqual(out["decision"], "block")
            self.assertIn("65%", out["reason"])
            self.assertEqual(state.load()["fired"], ["soft"])
            self.assertIsNone(session_guard.guard(event, state))


if __name__ == "__main__":
    unittest.main()
