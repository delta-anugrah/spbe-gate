# managed by project-template: change it upstream
from __future__ import annotations

import pathlib
import subprocess
import tempfile
import unittest

import session_brief
from hooklib import run

TODO = "# TODO\n\n## Now\n\n" + "".join(f"- [ ] T-{i} item {i}\n" for i in range(1, 6)) + "\n## Next\n\n- [ ] T-9 later\n"
PROGRESS = "# Progress\n\nNewest first.\n\n## 2026-01-02 · repo · second\n\nbody two\n\n## 2026-01-01 · repo · first\n\nbody one\n"


FORMAT_HEADER = "# Progress\n\nNewest first. Every entry follows this format:\n\n```markdown\n## YYYY-MM-DD · area · title (PR #n / tag)\n\n**1. Result**\n```\n"
FIRST_ENTRY = "\n## 2026-10-27 · repo · Generated from project-template\n\nreal body\n"


class BriefTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        subprocess.run(["git", "init", "-q", "-b", "work"], cwd=self.root, check=True)
        (self.root / "docs").mkdir()

    def test_shows_branch_and_dirty_files(self) -> None:
        (self.root / "a.txt").write_text("x")
        text = session_brief.brief(self.root, run)
        self.assertIn("Branch: work", text)
        self.assertIn("Dirty: 1 files", text)
        self.assertIn("a.txt", text)

    def test_non_utf8_docs_do_not_crash(self) -> None:
        (self.root / "docs" / "PROGRESS.md").write_bytes(b"# P\n\n## 2026 caf\xe9\n\nbody\n")
        self.assertIn("Last PROGRESS entry:", session_brief.brief(self.root, run))

    def test_dirty_paths_are_capped_at_ten(self) -> None:
        for i in range(12):
            (self.root / f"f{i:02}.txt").write_text("x")
        text = session_brief.brief(self.root, run)
        self.assertIn("Dirty: 12 files", text)
        self.assertIn("f09.txt", text)
        self.assertNotIn("f10.txt", text)

    def test_todo_shows_first_three_now_items(self) -> None:
        (self.root / "docs" / "TODO.md").write_text(TODO)
        text = session_brief.brief(self.root, run)
        self.assertIn("TODO (Now):", text)
        self.assertIn("T-3 item 3", text)
        self.assertNotIn("T-4", text)
        self.assertNotIn("T-9", text)

    def test_progress_shows_only_the_first_entry(self) -> None:
        (self.root / "docs" / "PROGRESS.md").write_text(PROGRESS)
        text = session_brief.brief(self.root, run)
        self.assertIn("Last PROGRESS entry:", text)
        self.assertIn("body two", text)
        self.assertNotIn("body one", text)

    def test_progress_entry_is_cut_at_forty_lines(self) -> None:
        (self.root / "docs" / "PROGRESS.md").write_text("# P\n\n## e\n" + "".join(f"line{i}\n" for i in range(60)))
        text = session_brief.brief(self.root, run)
        self.assertIn("line38", text)
        self.assertNotIn("line39", text)

    def test_progress_skips_the_fenced_format_block(self) -> None:
        (self.root / "docs" / "PROGRESS.md").write_text(FORMAT_HEADER + FIRST_ENTRY)
        text = session_brief.brief(self.root, run)
        self.assertIn("Generated from project-template", text)
        self.assertIn("real body", text)
        self.assertNotIn("YYYY-MM-DD", text)

    def test_progress_with_only_the_format_block_has_no_entries(self) -> None:
        (self.root / "docs" / "PROGRESS.md").write_text(FORMAT_HEADER)
        text = session_brief.brief(self.root, run)
        self.assertIn("Last PROGRESS entry: no entries yet", text)
        self.assertNotIn("YYYY-MM-DD", text)

    def test_missing_files_are_named(self) -> None:
        text = session_brief.brief(self.root, run)
        self.assertIn("docs/TODO.md not found", text)
        self.assertIn("docs/PROGRESS.md not found", text)


if __name__ == "__main__":
    unittest.main()
