# managed by project-template: change it upstream
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import file_guard

HOOK = pathlib.Path(__file__).resolve().parent / "file_guard.py"
TRACKED = {"db/migrations/0001_init.sql"}


def tracked(rel: str) -> bool:
    return rel in TRACKED


class CheckPathTest(unittest.TestCase):
    def test_deny(self) -> None:
        paths = [
            ".env",
            "apps/api/.env.local",
            ".env.production",
            "pnpm-lock.yaml",
            "packages/x/package-lock.json",
            "uv.lock",
            "postman/collections/x.yaml",
            "packages/contracts/openapi.json",
            "openapi.json",
            "src/schema.gen.ts",
            "db/migrations/0001_init.sql",
            "../outside/.env",
            "../outside/a.pem",
        ]
        for rel in paths:
            with self.subTest(rel=rel):
                result = file_guard.check_path(rel, tracked)
                self.assertIsNotNone(result)
                self.assertEqual(result[0], "deny")

    def test_reasons_name_the_fix(self) -> None:
        self.assertIn("pnpm install", file_guard.check_path("pnpm-lock.yaml", tracked)[1])
        self.assertIn("regenerate", file_guard.check_path("a.gen.ts", tracked)[1])
        self.assertIn("new migration", file_guard.check_path("db/migrations/0001_init.sql", tracked)[1])

    def test_allow(self) -> None:
        paths = [
            ".env.example",
            "db/migrations/0002_new.sql",
            "packages/core/src/clock.ts",
            "docs/env.md",
            "../outside/pnpm-lock.yaml",
            "../outside/db/migrations/0001_init.sql",
            "",
        ]
        for rel in paths:
            with self.subTest(rel=rel):
                self.assertIsNone(file_guard.check_path(rel, tracked))


class TemplateOwnedTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        (self.root / ".template-owned").write_text(
            "packages/core/**\n!packages/core/src/config/project-schema.ts\nMakefile\n"
        )

    def verdict(self, rel: str, read: bool = False) -> tuple[str, str] | None:
        return file_guard.check_file(rel, self.root, read)

    def test_asks_before_editing_owned_files(self) -> None:
        for rel in ("packages/core/src/clock.ts", "Makefile", "makefile", ".template-owned"):
            with self.subTest(rel=rel):
                decision, reason = self.verdict(rel)
                self.assertEqual(decision, "ask")
                self.assertIn("upstream", reason)

    def test_allows_excluded_and_project_files(self) -> None:
        for rel in ("packages/core/src/config/project-schema.ts", "apps/api/src/app.ts", "../Makefile"):
            with self.subTest(rel=rel):
                self.assertIsNone(self.verdict(rel))

    def test_reads_never_ask(self) -> None:
        self.assertIsNone(self.verdict("packages/core/src/clock.ts", read=True))

    def test_no_list_means_no_ask(self) -> None:
        (self.root / ".template-owned").unlink()
        self.assertIsNone(self.verdict("packages/core/src/clock.ts"))

    def test_deny_beats_ask(self) -> None:
        (self.root / ".template-owned").write_text("db/**\n")
        self.assertEqual(file_guard.strongest([("ask", "a"), None, ("deny", "d")]), ("deny", "d"))
        self.assertEqual(self.verdict("db/x.gen.ts")[0], "deny")


class ReadCheckTest(unittest.TestCase):
    def test_read_denies_secrets_only(self) -> None:
        for rel in (".env.prod", "apps/api/.env", "x.pem", "keys/a.KEY", ".ENV"):
            with self.subTest(rel=rel):
                self.assertEqual(file_guard.check_path(rel, tracked, read=True)[0], "deny")

    def test_read_allows_the_rest(self) -> None:
        for rel in (".env.example", "package.json", "pnpm-lock.yaml", "src/a.gen.ts", "db/migrations/0001_init.sql"):
            with self.subTest(rel=rel):
                self.assertIsNone(file_guard.check_path(rel, tracked, read=True))


class RelativePathTest(unittest.TestCase):
    def test_inside_and_outside(self) -> None:
        root = pathlib.Path("/proj")
        self.assertEqual(file_guard.relative_path("/proj/a/b.ts", root), "a/b.ts")
        self.assertEqual(file_guard.relative_path("a/b.ts", root), "a/b.ts")
        self.assertEqual(file_guard.relative_path("/proj/a/../.env", root), ".env")
        self.assertEqual(file_guard.relative_path("/elsewhere/.env", root), "")


class SymlinkAndCaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.real = pathlib.Path(os.path.realpath(self.tmp.name)) / "real"
        self.real.mkdir()
        self.link = pathlib.Path(self.tmp.name) / "link"
        os.symlink(self.real, self.link)

    def denied(self, file_path: str, root: pathlib.Path) -> bool:
        paths = file_guard.relative_paths(file_path, root)
        return any(file_guard.check_path(p, tracked) for p in paths)

    def test_symlinked_project_root(self) -> None:
        self.assertTrue(self.denied(str(self.real / ".env"), self.link))
        self.assertTrue(self.denied(str(self.link / ".env"), self.real))

    def test_in_project_alias_to_a_secret(self) -> None:
        (self.real / ".env").write_text("X=1")
        os.symlink(self.real / ".env", self.real / "alias.ts")
        self.assertTrue(self.denied("alias.ts", self.real))

    def test_case_variants(self) -> None:
        for rel in (".ENV", "apps/.Env.Local", "PNPM-LOCK.YAML", "A.GEN.TS", "DB/Migrations/0001_init.sql"):
            with self.subTest(rel=rel):
                self.assertIsNotNone(file_guard.check_path(rel, lambda r: True))

    def test_dotdot_prefixed_names_are_inside(self) -> None:
        self.assertEqual(file_guard.relative_path("..foo", self.real), "..foo")
        self.assertIsNotNone(file_guard.check_path("..foo/.env", tracked))
        self.assertEqual(file_guard.relative_path("../x", self.real), "")


class GitTrackedTest(unittest.TestCase):
    def test_tracked_migration_matches_case_insensitively(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "db" / "migrations").mkdir(parents=True)
            (root / "db" / "migrations" / "0001_a.sql").write_text("x")
            git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
            subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
            subprocess.run(["git", "add", "-A"], cwd=tmp, check=True)
            subprocess.run([*git, "commit", "-qm", "init"], cwd=tmp, check=True)
            is_tracked = file_guard.git_tracked(root)
            hit = file_guard.check_path("DB/Migrations/0001_a.sql", is_tracked)
            self.assertEqual(hit[0], "deny")
            self.assertIn("DB/Migrations/0001_a.sql", hit[1])
            self.assertIsNone(file_guard.check_path("db/migrations/0002_new.sql", is_tracked))


class MainTest(unittest.TestCase):
    def run_hook(self, payload: dict, root: str) -> subprocess.CompletedProcess:
        env = {**os.environ, "CLAUDE_PROJECT_DIR": root}
        return subprocess.run(
            [sys.executable, str(HOOK)], input=json.dumps(payload), text=True, capture_output=True, env=env, check=False
        )

    def test_denies_a_secret_file(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            result = self.run_hook({"tool_input": {"file_path": os.path.join(root, ".env")}}, root)
        self.assertEqual(result.returncode, 0)
        out = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")

    def test_read_tool_denies_secrets_and_allows_the_rest(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            for name, denied in ((".env.prod", True), ("x.pem", True), (".env.example", False), ("pnpm-lock.yaml", False)):
                with self.subTest(name=name):
                    event = {"tool_name": "Read", "tool_input": {"file_path": os.path.join(root, name)}}
                    result = self.run_hook(event, root)
                    self.assertEqual(result.returncode, 0)
                    self.assertEqual("deny" in result.stdout, denied)

    def test_env_file_still_denied_when_the_check_crashes(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            event = {"tool_input": {"file_path": os.path.join(root, ".env.prod")}}
            env = {**os.environ, "CLAUDE_PROJECT_DIR": root, "PYTHONPATH": ""}
            code = (
                "import sys, file_guard; sys.argv=['x']; "
                "file_guard.relative_paths = lambda *a: 1/0; sys.exit(file_guard.main())"
            )
            result = subprocess.run(
                [sys.executable, "-c", code], input=json.dumps(event), text=True, capture_output=True,
                env={**env, "PYTHONPATH": str(HOOK.parent)}, check=False,
            )
        self.assertEqual(result.returncode, 0)
        self.assertIn("deny", result.stdout)

    def test_reads_the_notebook_path(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            result = self.run_hook({"tool_input": {"notebook_path": os.path.join(root, "uv.lock")}}, root)
        self.assertIn("deny", result.stdout)

    def test_outside_secrets_are_denied_and_other_outside_files_pass(self) -> None:
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as other:
            for tool, path, denied in (
                ("Read", os.path.join(other, ".env"), True),
                ("Edit", os.path.join(other, "id.key"), True),
                ("Read", os.path.join(other, ".ssh", "id_ed25519"), True),
                ("Read", os.path.join(other, ".aws", "credentials"), True),
                ("Edit", os.path.join(other, "pnpm-lock.yaml"), False),
                ("Read", os.path.join(other, "notes.md"), False),
            ):
                with self.subTest(path=path):
                    result = self.run_hook({"tool_name": tool, "tool_input": {"file_path": path}}, root)
                    self.assertEqual("deny" in result.stdout, denied)

    def test_outside_symlink_to_a_secret_is_denied(self) -> None:
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as other:
            secret = pathlib.Path(other) / ".env"
            secret.write_text("X=1")
            os.symlink(secret, pathlib.Path(other) / "notes.md")
            event = {"tool_name": "Read", "tool_input": {"file_path": os.path.join(other, "notes.md")}}
            self.assertIn("deny", self.run_hook(event, root).stdout)

    def test_inside_symlink_to_an_outside_secret_is_denied(self) -> None:
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as other:
            (pathlib.Path(other) / ".ssh").mkdir()
            key = pathlib.Path(other) / ".ssh" / "id_rsa"
            key.write_text("k")
            env = pathlib.Path(other) / ".env"
            env.write_text("X=1")
            os.symlink(key, pathlib.Path(root) / "notes.md")
            os.symlink(env, pathlib.Path(root) / "cfg.txt")
            for name in ("notes.md", "cfg.txt"):
                with self.subTest(name=name):
                    event = {"tool_name": "Read", "tool_input": {"file_path": os.path.join(root, name)}}
                    self.assertIn("deny", self.run_hook(event, root).stdout)
                    self.assertIsNotNone(file_guard.check_file(name, pathlib.Path(root), read=True))

    def test_grep_and_glob(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            for tool, tool_input, denied in (
                ("Grep", {"pattern": "TOKEN", "path": os.path.join(root, ".env")}, True),
                ("Grep", {"pattern": "x", "path": "/home/u/.ssh"}, True),
                ("Grep", {"pattern": "x", "path": os.path.expanduser("~/.aws")}, True),
                ("Grep", {"pattern": "x", "path": root, "glob": ".env*"}, True),
                ("Grep", {"pattern": "x", "glob": "**/*.pem"}, True),
                ("Grep", {"pattern": ".env", "path": os.path.join(root, "docs")}, False),
                ("Grep", {"pattern": "x", "path": os.path.join(root, "pnpm-lock.yaml")}, False),
                ("Grep", {"pattern": "x", "glob": "*.ts"}, False),
                ("Grep", {"pattern": "x"}, False),
                ("Glob", {"pattern": "**/.env*"}, True),
                ("Glob", {"pattern": "**/.env"}, True),
                ("Glob", {"pattern": "*", "path": "/home/u/.ssh"}, True),
                ("Glob", {"pattern": "**/*.ts", "path": root}, False),
                ("Glob", {"pattern": ".env.example"}, False),
                ("Glob", {"pattern": "**/{.env,a}"}, True),
                ("Glob", {"pattern": "**/.ENV"}, True),
                ("Grep", {"pattern": "x", "glob": "*.{pem,key}"}, True),
                ("Grep", {"pattern": "x", "glob": "*.{ts,tsx}"}, False),
            ):
                with self.subTest(tool=tool, tool_input=tool_input):
                    result = self.run_hook({"tool_name": tool, "tool_input": tool_input}, root)
                    self.assertEqual(result.returncode, 0)
                    self.assertEqual("deny" in result.stdout, denied)

    def test_silent_for_a_normal_file_and_bad_input(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            ok = self.run_hook({"tool_input": {"file_path": os.path.join(root, "a.ts")}}, root)
            bad = subprocess.run(
                [sys.executable, str(HOOK)], input="not json", text=True, capture_output=True, check=False
            )
        for result in (ok, bad):
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
