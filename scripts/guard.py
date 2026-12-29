#!/usr/bin/env python3
"""Pre-tool hook: stop destructive commands and commits that contain secrets.

One script for Claude Code, Codex, Gemini CLI, Copilot, and Antigravity: it reads the tool call from stdin and
answers in the format of the platform that sent it. A destructive command needs the user's confirmation; where the
platform cannot ask (Codex, Gemini CLI) it is refused and the agent must hand it to the user.

This is a safety net for mistakes, not a sandbox: a command can be written in ways it does not recognize.
On an internal error it lets the call through, so that a bug here never blocks the whole session.
Pure Python standard library.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
from typing import Dict, List, Tuple

# Also used by validate.py and compose.py.
SECRET_PATTERNS: Tuple[Tuple[str, str], ...] = (
    ("PRIVATE_KEY", r"-----BEGIN (?:RSA |OPENSSH |EC |DSA |ENCRYPTED )?PRIVATE KEY-----"),
    ("GITHUB_PAT", r"ghp_[A-Za-z0-9]{36}"),
    ("GITHUB_FINE_PAT", r"github_pat_[A-Za-z0-9_]{82}"),
    ("OPENAI_KEY", r"sk-proj-[A-Za-z0-9_-]{40,}"),
    ("ANTHROPIC_KEY", r"sk-ant-api03-[A-Za-z0-9_-]{80,}"),
    ("AWS_ACCESS_KEY", r"AKIA[0-9A-Z]{16}"),
)
ENV_FILE = re.compile(r"(^|/)\.env(\.(?!example$|sample$|template$|dist$)[^/]+)?$")
MAX_NEW_FILE_BYTES = 1_000_000

# Folders that a build or a test run creates again.
CACHE_DIRS = {
    "node_modules", "dist", "build", "out", "target", "bin", "obj", "coverage", "htmlcov", "__pycache__", "venv", ".venv",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".cache", ".next", ".nuxt", ".angular", ".turbo", ".vite", ".gradle",
    ".parcel-cache", ".svelte-kit", ".playwright-cli", ".taste-skill", "test-results", "playwright-report",
}  # fmt: skip
PREFIX_WORDS = {"sudo", "env", "command", "time", "nohup", "exec", "&", "(", "{", "then", "do", "else"}
SHELLS = {"bash", "sh", "zsh", "dash", "cmd", "powershell", "pwsh"}
DB_CLIENTS = {"psql", "mysql", "mariadb", "sqlite3", "sqlcmd", "clickhouse-client", "duckdb", "sqlplus"}
CLOUD_CLIENTS = {"aws", "gcloud", "az", "kubectl", "terraform", "tofu", "pulumi", "gh"}
SQL_DESTRUCTIVE = re.compile(r"\b(?:drop\s+(?:table|database|schema)|truncate(?:\s+table)?\s+\w)", re.IGNORECASE)
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?^\s*\2\s*$", re.DOTALL | re.MULTILINE)
HERE_STRING = re.compile(r"@(['\"])\r?\n.*?\r?\n\1@", re.DOTALL)


def segments(command: str) -> List[List[str]]:
    """Split a command line into simple commands, each a list of words. Quoted text stays one word."""
    text = HERE_STRING.sub(" text ", HEREDOC.sub("\n", command)).replace("\\\n", " ").replace("`\n", " ")
    # Backslashes are Windows separators far more often than escapes in the words this script looks at.
    lexer = shlex.shlex(re.sub(r"\\(?![\"'])", "/", text).replace("\n", " ; "), posix=True, punctuation_chars=";|&()")
    lexer.whitespace_split = True
    lexer.commenters = ""
    result: List[List[str]] = [[]]
    for word in lexer:
        if word and set(word) <= set(";|&()"):
            result.append([])
        else:
            result[-1].append(word)
    return [seg for seg in result if seg]


def program(words: List[str]) -> Tuple[str, List[str]]:
    """Return the program name without folder and extension, and its arguments."""
    rest = list(words)
    while rest and (rest[0].lower() in PREFIX_WORDS or re.match(r"^\w+=", rest[0])):
        rest.pop(0)
    if not rest:
        return "", []
    return re.sub(r"\.(exe|cmd|bat)$", "", rest[0].rsplit("/", 1)[-1].lower()), rest[1:]


def git_call(args: List[str]) -> Tuple[str, List[str], str]:
    """Return the git subcommand, its arguments, and the folder given with -C."""
    rest, folder = list(args), ""
    while rest and rest[0].startswith("-"):
        option = rest.pop(0)
        if option in {"-C", "-c", "--git-dir", "--work-tree"} and rest:
            value = rest.pop(0)
            folder = value if option == "-C" else folder
    return (rest[0], rest[1:], folder) if rest else ("", [], folder)


def short_flag(args: List[str], letter: str) -> bool:
    return any(re.match(r"^-[A-Za-z]+$", a) and letter in a for a in args)


def is_cache_path(path: str) -> bool:
    parts = [p for p in path.strip("/").split("/") if p not in {"", "."}]
    outside = path.startswith(("/", "~")) or re.match(r"^[A-Za-z]:", path) or ".." in parts or "$" in path
    return bool(parts) and not outside and any(p.lower() in CACHE_DIRS for p in parts)


def destructive_reason(command: str) -> str:
    """Say what is destructive in the command, or return an empty string."""
    parsed = segments(command)
    calls = [program(words) for words in parsed]
    for name, args in calls:
        lowered = [a.lower() for a in args]
        if name in SHELLS:
            for i, arg in enumerate(lowered[:-1]):
                if arg in {"-c", "/c", "/k", "-command"} or re.match(r"^-[a-z]*c$", arg):
                    nested = destructive_reason(" ".join(args[i + 1 :]))
                    if nested:
                        return nested
        elif name in {"rm", "remove-item", "ri", "rmdir", "rd", "del", "erase"}:
            recursive = "--recursive" in lowered or "/s" in lowered or any(re.match(r"^-r(e[a-z]*)?$", a) for a in lowered)
            if recursive or (name == "rm" and (short_flag(args, "r") or short_flag(args, "R"))):
                targets = [a for a in args if not a.startswith("-") and not re.match(r"^/[A-Za-z]$", a)]
                if not targets or not all(is_cache_path(t) for t in targets):
                    return f"deletes {' '.join(targets) or 'files'} and everything inside"
        elif name == "git":
            sub, rest, _ = git_call(args)
            if sub == "reset" and "--hard" in rest:
                return "git reset --hard discards the uncommitted changes"
            if sub == "clean" and (short_flag(rest, "f") or "--force" in rest) and not (short_flag(rest, "n") or "--dry-run" in rest):
                return "git clean deletes the untracked files"
            if sub in {"checkout", "restore"} and "." in rest and "--staged" not in rest:
                return f"git {sub} . discards the uncommitted changes"
            if sub == "push" and (
                short_flag(rest, "f") or "--mirror" in rest or any(a.startswith("--force") or a.startswith("+") for a in rest)
            ):
                return "a forced push rewrites the history of the remote branch"
        elif name in CLOUD_CLIENTS and any(a in {"delete", "destroy", "rb", "purge"} or a.startswith(("delete-", "terminate-")) for a in lowered):
            return f"{name} deletes remote resources"
        elif name == "aws" and "rm" in lowered and "--recursive" in lowered:
            return "aws deletes remote resources"
        elif name == "docker" and ("prune" in lowered or lowered[:2] == ["volume", "rm"]):
            return "docker deletes volumes or images"
    if SQL_DESTRUCTIVE.search(command) and any(word.rsplit("/", 1)[-1].lower() in DB_CLIENTS for words in parsed for word in words):
        return "the SQL drops or empties a table or a database"
    return ""


def git(folder: Path, *args: str) -> str:
    proc = subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=folder, capture_output=True, check=False, timeout=15)
    return proc.stdout.decode("utf-8", "replace") if proc.returncode == 0 else ""


def commit_secrets(command: str, cwd: Path) -> List[str]:
    """List the secrets that a `git commit` in this command would record, as `file: rule`. Never returns the value."""
    commit_folder = None
    takes_all = adds_new = False
    for words in segments(command):
        name, args = program(words)
        if name in SHELLS and args:
            nested = commit_secrets(args[-1], cwd) if args[-1] != command else []
            if nested:
                return nested
        if name != "git":
            continue
        sub, rest, folder = git_call(args)
        if sub == "add":
            takes_all = adds_new = True
        elif sub == "commit":
            commit_folder = cwd / folder
            takes_all = takes_all or "--all" in rest or short_flag(rest, "a")
    if commit_folder is None or not commit_folder.is_dir():
        return []

    # `git add` runs after this check, so everything it could pick up is read from the working tree.
    has_head = bool(git(commit_folder, "rev-parse", "--verify", "HEAD"))
    diff_args = ["diff", "--no-color", "--no-ext-diff", "--unified=0", *([] if has_head and takes_all else ["--cached"]), *(["HEAD"] if has_head else [])]
    found: List[str] = []

    def scan(rel: str, text: str) -> None:
        found.extend(f"{rel}: {rule}" for rule, pattern in SECRET_PATTERNS if re.search(pattern, text))

    added: Dict[str, List[str]] = {}
    current, in_header = "", False
    for line in git(commit_folder, *diff_args).splitlines():
        if line.startswith("diff --git "):
            in_header = True
        elif in_header and line.startswith("+++ "):
            current = line[4:].strip().strip('"')
            current = "" if current == "/dev/null" else current[2:]
            if current:
                added.setdefault(current, [])
        elif line.startswith("@@"):
            in_header = False
        elif not in_header and line.startswith("+") and current:
            added[current].append(line[1:])
    for rel, lines in added.items():
        if ENV_FILE.search(rel):
            found.append(f"{rel}: ENV_FILE")
        scan(rel, "\n".join(lines))
    if adds_new:
        top = Path(git(commit_folder, "rev-parse", "--show-toplevel").strip() or commit_folder)
        for rel in git(top, "ls-files", "--others", "--exclude-standard", "-z").split("\0"):
            path = top / rel
            if not rel or not path.is_file() or path.stat().st_size > MAX_NEW_FILE_BYTES:
                continue
            if ENV_FILE.search(rel):
                found.append(f"{rel}: ENV_FILE")
            scan(rel, path.read_text(encoding="utf-8", errors="replace"))
    return sorted(set(found))


def read_call(payload: Dict[str, object]) -> Tuple[str, str, Path]:
    """Return (answer format, command, folder) from the payload of any supported platform."""
    if isinstance(payload.get("toolCall"), dict):
        call: Dict[str, object] = payload["toolCall"]  # type: ignore[assignment]
        args = call.get("args") if isinstance(call.get("args"), dict) else {}
        workspaces = payload.get("workspacePaths") or ["."]
        folder = args.get("Cwd") or payload.get("cwd") or workspaces[0]  # type: ignore[union-attr,index]
        return "antigravity", str(args.get("CommandLine") or ""), Path(str(folder))  # type: ignore[union-attr]
    style = "copilot" if "toolName" in payload else ("gemini" if payload.get("tool_name") == "run_shell_command" else "claude")
    args = payload.get("toolArgs") if style == "copilot" else payload.get("tool_input")
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = {"command": args}
    command = args.get("command") if isinstance(args, dict) else ""
    return style, command if isinstance(command, str) else "", Path(str(payload.get("cwd") or "."))


def answer(style: str, decision: str, reason: str) -> Dict[str, object]:
    if style in {"antigravity", "gemini"}:
        return {"decision": decision, "reason": reason}
    fields = {"permissionDecision": decision, "permissionDecisionReason": reason}
    return fields if style == "copilot" else {"hookSpecificOutput": {"hookEventName": "PreToolUse", **fields}}


def decide(payload: Dict[str, object], can_ask: bool = True) -> Dict[str, object]:
    """Return the platform's answer, or an empty object to leave the decision to its normal permissions."""
    style, command, cwd = read_call(payload)
    if not command:
        return {}
    secrets = commit_secrets(command, cwd)
    if secrets:
        listed = "; ".join(secrets[:10])
        return answer(style, "deny", f"AIEF guard: this commit would record secrets ({listed}). Take them out, or ignore the file, then commit again.")
    reason = destructive_reason(command)
    if not reason:
        return {}
    if can_ask and style != "gemini":
        return answer(style, "ask", f"AIEF guard: {reason}. Confirm only if you want this.")
    return answer(style, "deny", f"AIEF guard: {reason}. Do not work around this: tell the user the target and the impact, and let them run the command.")


def main() -> int:
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        print(json.dumps(decide(payload, can_ask="--no-ask" not in sys.argv[1:])))
    except Exception as exc:  # a broken check must not stop the session
        print(f"AIEF guard skipped: {type(exc).__name__}: {exc}", file=sys.stderr)
        print("{}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
