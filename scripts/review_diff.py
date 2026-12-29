#!/usr/bin/env python3
"""Write the changes under review to one file, so that a read-only reviewer needs no shell.

Covers committed, staged, unstaged and new files. Never touches the working tree or the real Git index.
Pure Python standard library; requires Git.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Dict, List

SCRIPT_DIR = Path(__file__).resolve().parent
IN_CONSUMER = SCRIPT_DIR.parent.name == ".aief"
DEFAULT_ROOT = SCRIPT_DIR.parent.parent if IN_CONSUMER else SCRIPT_DIR.parent

# Generated content: listed in the output, but its diff is left out.
GENERATED = [
    "**/package-lock.json", "**/yarn.lock", "**/pnpm-lock.yaml", "**/poetry.lock", "**/uv.lock", "**/Cargo.lock",
    "**/go.sum", "**/packages.lock.json", "**/*.min.js", "**/*.min.css", "**/*.map", "**/*.snap",
    "graphify-out/**", ".agents/skills/**", ".claude/skills/**",
]  # fmt: skip
if IN_CONSUMER:
    GENERATED += [f".aief/{name}" for name in ("lock.json", "agents/**", "core/**", "quality/**", "scripts/**", "security/**",
                                               "skills/**", "templates/**", "workflows/**")]  # fmt: skip


class ReviewDiffError(RuntimeError):
    pass


def git(root: Path, *args: str, env: Dict[str, str] | None = None) -> bytes:
    proc = subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=root, env=env, capture_output=True, check=False)
    if proc.returncode:
        raise ReviewDiffError(f"git {args[0]}: {proc.stderr.decode('utf-8', 'replace').strip()}")
    return proc.stdout


def state_dir(root: Path) -> Path:
    if not (root / ".aief").is_dir():
        return root / ".framework-state"
    try:
        configured = json.loads((root / ".aief" / "config.json").read_text(encoding="utf-8"))["paths"]["stateDir"]
    except (OSError, ValueError, KeyError, TypeError):
        configured = ".aief/state"
    path = (root / str(configured)).resolve()
    if not path.is_relative_to(root):
        raise ReviewDiffError(f"paths.stateDir points outside the project: {configured}")
    return path


def write_review_diff(root: Path, base: str | None = None) -> Dict[str, object]:
    """Write <stateDir>/review/changes.diff and return its path, size and file lists."""
    root = Path(git(root, "rev-parse", "--show-toplevel").decode("utf-8").strip()).resolve()
    if base:
        start = git(root, "merge-base", base, "HEAD").decode().strip()
    else:
        try:
            start = git(root, "rev-parse", "--verify", "HEAD").decode().strip()
        except ReviewDiffError:  # no commit yet: compare with the empty tree
            start = git(root, "hash-object", "-t", "tree", os.devnull).decode().strip()

    index = Path(git(root, "rev-parse", "--path-format=absolute", "--git-path", "index").decode("utf-8").strip())
    with tempfile.TemporaryDirectory() as tmp:
        # A copy of the index lets new files appear in the diff without staging them for the user.
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}
        if index.exists():
            shutil.copy2(index, env["GIT_INDEX_FILE"])
        git(root, "add", "--intent-to-add", "--all", env=env)
        changed = git(root, "diff", "--name-only", "-z", start, env=env).decode("utf-8", "replace").split("\0")[:-1]
        keep = [f":(exclude,glob){pattern}" for pattern in GENERATED]
        reviewed = git(root, "diff", "--name-only", "-z", start, "--", ".", *keep, env=env).decode("utf-8", "replace").split("\0")[:-1]
        stat = git(root, "diff", "--stat=160", start, "--", ".", *keep, env=env).decode("utf-8", "replace")
        diff = git(root, "diff", "--no-ext-diff", "--no-color", start, "--", ".", *keep, env=env)

    if not changed:
        raise ReviewDiffError("no changes to review; for work already committed on a branch use --base <main branch>")
    left_out = sorted(set(changed) - set(reviewed))
    header = [f"# Changes since {start[:12]}", "", stat.rstrip(), ""]
    if left_out:
        header += [f"# {len(left_out)} generated file(s) changed, diff left out:", *(f"#   {name}" for name in left_out[:40])]
        header += [f"#   ... and {len(left_out) - 40} more"] if len(left_out) > 40 else []
        header.append("")
    out = state_dir(root) / "review" / "changes.diff"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes("\n".join(header).encode("utf-8") + b"\n" + diff)
    return {
        "path": out.relative_to(root).as_posix(),
        "files": reviewed,
        "left_out": left_out,
        "lines": diff.count(b"\n") + len(header),
    }


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="Repository root")
    parser.add_argument("--base", help="Also include what the current branch committed since it left this branch, e.g. main")
    args = parser.parse_args(argv)
    try:
        res = write_review_diff(args.root, args.base)
    except (ReviewDiffError, OSError) as exc:
        print(f"REVIEW_DIFF_ERROR: {exc}", file=sys.stderr)
        return 2
    print(f"{res['path']}: {len(res['files'])} file(s), {res['lines']} lines, {len(res['left_out'])} generated file(s) left out")  # type: ignore[arg-type]
    return 0


if __name__ == "__main__":
    sys.exit(main())
