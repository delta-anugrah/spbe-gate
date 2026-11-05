# managed by project-template: change it upstream
from __future__ import annotations

import json
import pathlib
import tempfile
import unittest

import docs_guard


class DocsGuardTest(unittest.TestCase):
    def test_steps_aside_when_global_exists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            present = pathlib.Path(tmp) / "docs_guard.py"
            present.write_text("")
            self.assertTrue(docs_guard.steps_aside(present))
            self.assertFalse(docs_guard.steps_aside(pathlib.Path(tmp) / "missing.py"))

    def test_is_doc(self) -> None:
        for path in ("README.md", "docs/a.txt", ".claude/skills/x/SKILL.md", "CLAUDE.md"):
            self.assertTrue(docs_guard.is_doc(path), path)
        self.assertFalse(docs_guard.is_doc("src/a.ts"))

    def test_is_code(self) -> None:
        self.assertTrue(docs_guard.is_code("packages/core/src/clock.ts"))
        self.assertTrue(docs_guard.is_code("Makefile"))
        self.assertFalse(docs_guard.is_code("README.md"))
        self.assertFalse(docs_guard.is_code("a/node_modules/x.js"))

    def test_big_reason(self) -> None:
        six = [f"src/f{i}.ts" for i in range(6)]
        self.assertIn("6 code files", docs_guard.big_reason(six, set()))
        self.assertIn("package.json", docs_guard.big_reason(["package.json"], set()))
        self.assertIsNone(docs_guard.big_reason(["src/a.ts", "src/b.ts"], set()))

    def test_big_reason_new_api_route(self) -> None:
        route = "apps/web/api/users.ts"
        self.assertIn("new API route", docs_guard.big_reason([route], {route}))
        self.assertIsNone(docs_guard.big_reason([route], set()))

    def test_transcript_events_in_order(self) -> None:
        def call(name: str, **inp: str) -> str:
            part = {"type": "tool_use", "name": name, "input": inp}
            return json.dumps({"message": {"content": [part]}})

        lines = [call("Edit", file_path="a.ts"), "not json", call("Agent", subagent_type="docs-sync")]
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "t.jsonl"
            path.write_text("\n".join(lines))
            self.assertEqual(docs_guard.transcript_events(str(path)), [("edit", "a.ts"), ("agent", "docs-sync")])
        self.assertEqual(docs_guard.transcript_events("/nonexistent/t.jsonl"), [])

    def test_git_changes_outside_a_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(docs_guard.git_changes(tmp, 0.0), ([], set()))


def call(name: str, **inp: str) -> str:
    return json.dumps({"message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}})


class ReviewTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.transcript = self.root / "t.jsonl"

    def event(self, *lines: str, **extra) -> dict:
        self.transcript.write_text("\n".join(lines))
        return {"session_id": "s1", "transcript_path": str(self.transcript), **extra}

    def test_small_change_blocks_once_then_passes(self) -> None:
        event = self.event(call("Edit", file_path="/work/src/a.ts"))
        first = docs_guard.review(event, self.root)
        self.assertEqual(json.loads(first)["decision"], "block")
        self.assertIn("a.ts", json.loads(first)["reason"])
        self.assertIsNone(docs_guard.review(event, self.root))

    def test_a_new_batch_of_code_blocks_again(self) -> None:
        docs_guard.review(self.event(call("Edit", file_path="/work/src/a.ts")), self.root)
        again = docs_guard.review(self.event(call("Edit", file_path="/work/src/b.ts")), self.root)
        self.assertIsNotNone(again)

    def test_doc_edit_after_code_passes(self) -> None:
        event = self.event(call("Edit", file_path="/work/src/a.ts"), call("Edit", file_path="/work/README.md"))
        self.assertIsNone(docs_guard.review(event, self.root))

    def test_doc_edit_before_code_does_not_count(self) -> None:
        event = self.event(call("Edit", file_path="/work/README.md"), call("Edit", file_path="/work/src/a.ts"))
        self.assertIsNotNone(docs_guard.review(event, self.root))

    def test_todo_edit_does_not_count(self) -> None:
        event = self.event(call("Edit", file_path="/work/src/a.ts"), call("Edit", file_path="/work/docs/TODO.md"))
        self.assertIsNotNone(docs_guard.review(event, self.root))

    def test_big_change_needs_a_sync_agent_after_the_code(self) -> None:
        code = call("Edit", file_path="/work/package.json")
        doc = call("Edit", file_path="/work/README.md")
        blocked = docs_guard.review(self.event(code, doc), self.root)
        self.assertIn("BIG change", json.loads(blocked)["reason"])
        for agent in ("docs-sync", "docs-sweep", "plugin:docs-sweep"):
            with self.subTest(agent=agent):
                event = self.event(code, call("Agent", subagent_type=agent))
                self.assertIsNone(docs_guard.review(event, self.root))

    def test_sync_agent_before_the_code_does_not_count(self) -> None:
        event = self.event(call("Agent", subagent_type="docs-sync"), call("Edit", file_path="/work/package.json"))
        self.assertIsNotNone(docs_guard.review(event, self.root))

    def test_big_change_blocks_twice_then_passes(self) -> None:
        event = self.event(call("Edit", file_path="/work/package.json"))
        self.assertIsNotNone(docs_guard.review(event, self.root))
        self.assertIsNotNone(docs_guard.review(event, self.root))
        self.assertIsNone(docs_guard.review(event, self.root))

    def test_stop_hook_active_returns_none(self) -> None:
        event = self.event(call("Edit", file_path="/work/src/a.ts"), stop_hook_active=True)
        self.assertIsNone(docs_guard.review(event, self.root))

    def test_no_code_means_no_block(self) -> None:
        self.assertIsNone(docs_guard.review(self.event(call("Edit", file_path="/work/README.md")), self.root))


if __name__ == "__main__":
    unittest.main()
