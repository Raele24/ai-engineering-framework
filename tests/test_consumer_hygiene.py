"""What an installation leaves behind in a project: Git state, .gitignore, exit codes, notices, review diff."""

from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import bootstrap  # noqa: E402
import preflight  # noqa: E402
import validate  # noqa: E402


def git(cwd: Path, *args: str) -> str:
    config = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false", "-c", "core.quotePath=false"]
    proc = subprocess.run(["git", *config, *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", check=True)
    return proc.stdout


def script(cwd: Path, name: str, *args: str) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(cwd / ".aief" / "scripts" / name), *args]
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, check=False)


def install(target: Path, *args: str) -> str:
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = bootstrap.main([str(target), "--optional-packs", "none", *args])
    if code:
        raise AssertionError(buf.getvalue())
    return buf.getvalue()


class TestConsumerHygiene(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.target = Path(tmp.name).resolve() / "app"
        self.target.mkdir()

    def test_compose_and_branch_switch_leave_git_clean(self) -> None:
        git(self.target, "init", "-q", "-b", "main")
        (self.target / "a.txt").write_text("a", encoding="utf-8")
        git(self.target, "add", "-A")
        git(self.target, "commit", "-qm", "base")
        git(self.target, "checkout", "-qb", "with-aief")
        install(self.target, "--yes")
        git(self.target, "add", "-A")
        git(self.target, "commit", "-qm", "aief")

        licence = self.target / ".agents" / "skills" / "ponytail" / "LICENSE.upstream.txt"
        script_like = self.target / ".aief" / "templates" / "stacks" / "go.gitignore"
        for path in (licence, script_like):  # what a Windows checkout with core.autocrlf does
            path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        self.assertNotIn("Left as they are", install(self.target, "--update"))
        git(self.target, "checkout", "-q", "--", ".")

        self.assertEqual(script(self.target, "compose.py").returncode, 0)
        self.assertEqual(git(self.target, "status", "--short"), "", "compose must not change tracked files")
        git(self.target, "checkout", "-q", "main")
        self.assertTrue((self.target / ".aief" / "state" / "manifest.json").exists())
        self.assertEqual(git(self.target, "status", "--short"), "", "local state must stay ignored on other branches")

    def test_gitignore_covers_every_stack_and_changes_only_with_consent(self) -> None:
        for stack in set(preflight.STACK_ALIASES.values()):
            self.assertTrue((REPO_ROOT / "templates" / "stacks" / f"{stack}.gitignore").exists(), stack)

        gitignore = self.target / ".gitignore"
        original = b"/node_modules\r\n!.env.development\r\n"
        gitignore.write_bytes(original)
        out = install(self.target, "--yes", "--stacks", "react")
        self.assertEqual(gitignore.read_bytes(), original)
        self.assertIn("--merge-gitignore", out)

        install(self.target, "--update", "--merge-gitignore")
        merged = gitignore.read_bytes()
        self.assertTrue(merged.endswith(original), "project rules stay last, so they win")
        self.assertNotIn(b"node_modules/\r\n", merged)
        self.assertIn(b".next/\r\n", merged)
        install(self.target, "--update", "--merge-gitignore")
        self.assertEqual(gitignore.read_bytes(), merged)

    def test_init_without_a_terminal(self) -> None:
        cmd = [sys.executable, str(REPO_ROOT / "scripts" / "bootstrap.py"), str(self.target), "--optional-packs", "none"]
        cancelled = subprocess.run([*cmd, "--interactive"], stdin=subprocess.DEVNULL, capture_output=True, check=False)
        self.assertNotEqual(cancelled.returncode, 0)
        self.assertFalse((self.target / ".aief").exists())
        installed = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, check=False)
        self.assertEqual(installed.returncode, 0, installed.stderr)
        self.assertTrue((self.target / ".aief" / "lock.json").exists())

    def test_kept_files_and_restart_are_announced(self) -> None:
        settings = self.target / ".claude" / "settings.json"
        settings.parent.mkdir()
        settings.write_text(json.dumps({"permissions": {"allow": ["Bash(graphify *)"]}}), encoding="utf-8")
        out = install(self.target, "--yes", "--platforms", "claude-code")
        self.assertIn("- .claude/settings.json", out)
        self.assertIn("deny: Bash(git push --force*)", out)
        self.assertNotIn("allow: Bash(graphify *)", out)
        self.assertIn("Claude Code: start a new session", out)
        self.assertNotIn("Codex:", out)
        self.assertNotIn("RESTART NEEDED", install(self.target, "--update"))

    def test_secret_scan_covers_changed_files_locally_and_everything_in_ci(self) -> None:
        def found(**env: str) -> list[str]:
            with mock.patch.dict("os.environ", {"CI": "", **env}):
                return [err.split(":")[0] for err in validate.check_secrets(self.target)]

        def leak(rel: str) -> None:
            path = self.target / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("token = ghp_" + "a" * 36, encoding="utf-8")

        for rel in ("old.txt", ".next/cache.js"):
            leak(rel)
        self.assertEqual(found(), ["old.txt"], "outside Git: everything except build folders")

        git(self.target, "init", "-q", "-b", "main")
        (self.target / ".gitignore").write_text(".env\n.next/\n", encoding="utf-8")
        git(self.target, "add", "-A")
        git(self.target, "commit", "-qm", "base")
        for rel in ("new è.txt", "staged.txt", ".env"):
            leak(rel)
        git(self.target, "add", "staged.txt")
        self.assertEqual(found(), ["new è.txt", "staged.txt"])
        self.assertEqual(found(CI="true"), ["new è.txt", "old.txt", "staged.txt"])

    def test_review_diff_shows_all_changes_without_staging_them(self) -> None:
        install(self.target, "--yes")
        for name in ("changed.py", "deleted.py", "package-lock.json"):
            (self.target / name).write_text("old\n", encoding="utf-8")
        git(self.target, "init", "-q")
        git(self.target, "add", "-A")
        git(self.target, "commit", "-qm", "base")
        self.assertEqual(script(self.target, "review_diff.py").returncode, 2)

        (self.target / "changed.py").write_text("edited\n", encoding="utf-8")
        (self.target / "deleted.py").unlink()
        (self.target / "nuovo è.py").write_text("added\n", encoding="utf-8")
        (self.target / "package-lock.json").write_text("generated\n", encoding="utf-8")
        before = git(self.target, "status", "--short")
        res = script(self.target, "review_diff.py")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(git(self.target, "status", "--short"), before)
        diff = (self.target / ".aief" / "state" / "review" / "changes.diff").read_text(encoding="utf-8")
        for expected in ("+edited", "deleted.py", "nuovo è.py", "+added", "#   package-lock.json"):
            self.assertIn(expected, diff)
        self.assertNotIn("+generated", diff)


if __name__ == "__main__":
    unittest.main()
