"""The pre-tool hook: what it stops, what it lets through, and the answer format of each platform."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import compose  # noqa: E402
import guard  # noqa: E402

FAKE_KEY = "AKIA" + "A1B2C3D4E5F6G7H8"


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=root, check=True, capture_output=True)


class GuardTests(unittest.TestCase):
    def test_destructive_commands_are_recognized_and_ordinary_ones_are_not(self) -> None:
        stopped = [
            "rm -rf src", "rm -r -f ../other", "cd app && rm -rf /", "rm -rf node_modules src", "sudo rm -Rf ~/x",
            "Remove-Item -Recurse -Force .\\src", "rmdir /s /q C:\\work", "bash -c 'rm -rf docs'", "rm -rf $DIR/dist",
            "git reset --hard HEAD~1", "git -C app reset --hard", "git clean -fdx", "git checkout -- .", "git restore .",
            "git push --force", "git push -f origin main", "git push --force-with-lease", "git push origin +main",
            "psql -c 'DROP TABLE users'", "echo 'truncate table a' | sqlcmd", "terraform destroy", "kubectl delete ns prod",
            "aws s3 rm s3://b --recursive", "docker system prune -a", "npm test\ngit reset --hard",
        ]  # fmt: skip
        allowed = [
            "rm -rf node_modules dist", "rm -rf ./app/__pycache__", "rm file.txt", "Remove-Item -Recurse .\\web\\dist",
            "git reset HEAD a.txt", "git clean -nd", "git checkout -b fix", "git restore --staged .", "git push -u origin feat",
            "git commit -m 'explain rm -rf and git reset --hard'", "grep -rn 'DROP TABLE' migrations", "echo git push --force",
            "cat > notes.md <<'EOF'\nrm -rf /\ngit reset --hard\nEOF", "npm run build", "python -c \"print('x')\"",
        ]  # fmt: skip
        for command in stopped:
            self.assertTrue(guard.destructive_reason(command), command)
        for command in allowed:
            self.assertEqual(guard.destructive_reason(command), "", command)

    def test_a_commit_with_secrets_is_refused_without_showing_the_value(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            git(root, "init", "-q")
            (root / "app.py").write_text("x = 1\n", encoding="utf-8")
            git(root, "add", ".")
            self.assertEqual(guard.commit_secrets("git commit -m first", root), [])
            git(root, "commit", "-qm", "first")

            (root / "app.py").write_text(f"x = 1\nkey = '{FAKE_KEY}'\n", encoding="utf-8")
            (root / ".env").write_text("TOKEN=abc\n", encoding="utf-8")
            (root / ".env.example").write_text("TOKEN=\n", encoding="utf-8")
            self.assertEqual(guard.commit_secrets("git commit -m second", root), [], "nothing is staged")
            self.assertEqual(guard.commit_secrets("git commit -am second", root), ["app.py: AWS_ACCESS_KEY"])
            self.assertEqual(guard.commit_secrets("git add . && git commit -m x", root), [".env: ENV_FILE", "app.py: AWS_ACCESS_KEY"])

            git(root, "add", "app.py")
            reply = guard.decide({"tool_name": "Bash", "tool_input": {"command": "git commit -m x"}, "cwd": str(root)})
            self.assertEqual(reply["hookSpecificOutput"]["permissionDecision"], "deny")
            self.assertNotIn(FAKE_KEY, json.dumps(reply))

    def test_every_kind_of_private_key_is_recognized(self) -> None:
        pattern = dict(guard.SECRET_PATTERNS)["PRIVATE_KEY"]
        for kind in ("", "RSA ", "OPENSSH ", "EC ", "DSA ", "ENCRYPTED "):
            self.assertRegex("-----BEGIN " + kind + "PRIVATE KEY-----", pattern)
        self.assertNotRegex("-----BEGIN " + "PUBLIC KEY-----", pattern)

    def test_each_platform_gets_its_own_answer_through_the_installed_command(self) -> None:
        bad = "git reset --hard"
        with tempfile.TemporaryDirectory() as tmp:
            sub = Path(tmp) / "app" / "src"
            sub.mkdir(parents=True)
            command = compose.guard_command(".aief/", f'"{sys.executable}"')

            def run(payload: object, args: str = "") -> object:
                proc = subprocess.run(command + args, shell=True, cwd=sub, input=json.dumps(payload).encode(), capture_output=True, check=False)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                return json.loads(proc.stdout) if proc.stdout else None

            claude = {"tool_name": "Bash", "tool_input": {"command": bad}}
            self.assertIsNone(run(claude), "a missing script must not block the session")
            scripts = Path(tmp) / ".aief" / "scripts"
            scripts.mkdir(parents=True)
            (scripts / "guard.py").write_bytes((REPO_ROOT / "scripts" / "guard.py").read_bytes())

            self.assertEqual(run(claude)["hookSpecificOutput"]["permissionDecision"], "ask")
            self.assertEqual(run(claude, " --no-ask")["hookSpecificOutput"]["permissionDecision"], "deny")  # Codex
            self.assertEqual(run({"tool_name": "run_shell_command", "tool_input": {"command": bad}})["decision"], "deny")  # Gemini
            self.assertEqual(run({"toolCall": {"name": "run_command", "args": {"CommandLine": bad}}})["decision"], "ask")  # Antigravity
            self.assertEqual(run({"toolName": "bash", "toolArgs": json.dumps({"command": bad})})["permissionDecision"], "ask")  # Copilot
            self.assertEqual(run({"tool_name": "Bash", "tool_input": {"command": "ls"}}), {})
            self.assertEqual(run("not a tool call"), {})


if __name__ == "__main__":
    unittest.main()
