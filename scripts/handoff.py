#!/usr/bin/env python3
"""Write or check a phase handoff packet, with the real hash of every file it names.

Write:  python handoff.py --phase 9 --from backend-engineer --to code-reviewer --output src/api.py --decision "Keep v1 routes"
Check:  python handoff.py --check            (the latest packet; exits 1 if a file is missing or changed)
Pure Python standard library.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import compose  # noqa: E402
from review_diff import DEFAULT_ROOT, ReviewDiffError, state_dir  # noqa: E402

PHASES = {
    1: "discovery", 2: "clarification", 3: "specification", 4: "research", 5: "architecture", 6: "planning", 7: "tasks",
    8: "delegation", 9: "implementation", 10: "code-review", 11: "testing", 12: "security", 13: "release",
    14: "documentation", 15: "retrospective",
}  # fmt: skip


class HandoffError(ValueError):
    pass


def artifact(root: Path, raw: str) -> Dict[str, str]:
    path = (root / raw).resolve()
    if not path.is_relative_to(root):
        raise HandoffError(f"outside the project: {raw}")
    if not path.is_file():
        raise HandoffError(f"file not found: {raw}")
    # Same hash whether Git checked the file out with LF or CRLF line endings.
    return {"path": path.relative_to(root).as_posix(), "sha256": compose.sha256_bytes(compose.normalize_newlines(path.read_bytes()))}


def latest_packet(handoffs_dir: Path) -> Path | None:
    """Return the packet written last, by its own timestamp and then by phase."""

    def key(path: Path) -> Tuple[str, str]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        return (str(data.get("timestamp_utc", "")) if isinstance(data, dict) else "", path.name)

    return max(handoffs_dir.glob("*.json"), key=key, default=None)


def check_artifacts(root: Path, packet: Dict[str, object]) -> Tuple[List[str], List[str]]:
    """Return (problems, files changed since the packet was written)."""
    problems: List[str] = []
    changed: List[str] = []
    for key in ("input_artifacts", "output_artifacts"):
        entries = packet.get(key)
        if not isinstance(entries, list):
            problems.append(f"{key} must be a list")
            continue
        for entry in entries:
            rel = entry.get("path") if isinstance(entry, dict) else None
            digest = entry.get("sha256") if isinstance(entry, dict) else None
            if not isinstance(rel, str) or not isinstance(digest, str):
                problems.append(f"{key}: every entry needs 'path' and 'sha256', got {entry!r}")
                continue
            path = (root / rel).resolve()
            if not path.is_relative_to(root.resolve()):
                problems.append(f"{key}: path outside the project: {rel}")
            elif not path.is_file():
                problems.append(f"{key}: file not found: {rel}")
            elif not compose.SHA256_HEX_RE.match(digest) or not digest.strip("0"):
                problems.append(f"{key}: no real hash for {rel}")
            elif not compose.file_matches_locked_hash(path, digest):
                changed.append(rel)
    return problems, changed


def write_packet(root: Path, args: argparse.Namespace) -> Path:
    state = state_dir(root)
    slug = f"{args.phase:02d}-{PHASES[args.phase]}"
    out = state / "handoffs" / f"phase-{args.phase:02d}-handoff.json"
    status = "awaiting_human_approval" if args.gate and not args.approved and args.status == "completed" else args.status
    packet = {
        "schema_version": "1.0.0",
        "phase_number": args.phase,
        "phase_slug": slug,
        "status": status,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "producer_role": args.producer,
        "next_role": args.next_role,
        "input_artifacts": [artifact(root, raw) for raw in args.input],
        "output_artifacts": [artifact(root, raw) for raw in args.output],
        "decisions_locked": args.decision,
        "open_risks": args.risk,
        "human_approval": {"gate_id": args.gate or "none", "required": bool(args.gate), "approved": bool(args.gate and args.approved)},
    }
    manifest_path = state / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else None
    compose.atomic_write_bytes(out, (json.dumps(packet, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    if isinstance(manifest, dict):
        completed = [e for e in manifest.get("completed_phases", []) if not (isinstance(e, dict) and e.get("phase") == args.phase)]
        if status == "completed":
            completed.append({"phase": args.phase, "handoff_file": out.relative_to(root).as_posix()})
        manifest.update(
            current_phase=args.phase,
            current_phase_slug=slug,
            status=status,
            active_gate=args.gate if status == "awaiting_human_approval" else None,
            completed_phases=completed,
        )
        compose.atomic_write_bytes(manifest_path, (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    return out


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="Repository root")
    parser.add_argument("--check", action="store_true", help="Check the latest packet (or the one of --phase) instead of writing")
    parser.add_argument("--phase", type=int, choices=sorted(PHASES), metavar="1-15", help="Workflow phase")
    parser.add_argument("--from", dest="producer", help="Role that hands the work off")
    parser.add_argument("--to", dest="next_role", help="Role that receives it")
    parser.add_argument("--status", choices=["completed", "blocked"], default="completed")
    parser.add_argument("--input", action="append", default=[], metavar="FILE", help="File this phase started from (repeatable)")
    parser.add_argument("--output", action="append", default=[], metavar="FILE", help="File this phase produced (repeatable)")
    parser.add_argument("--decision", action="append", default=[], metavar="TEXT", help="Decision the next role must keep (repeatable)")
    parser.add_argument("--risk", action="append", default=[], metavar="TEXT", help="Open risk (repeatable)")
    parser.add_argument("--gate", choices=list(compose.VALID_GATES), help="Human approval this phase needs")
    parser.add_argument("--approved", action="store_true", help="The user approved --gate")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        if not args.check:
            if args.phase is None or not args.producer or not args.next_role:
                parser.error("--phase, --from and --to are required")
            print(write_packet(root, args).relative_to(root).as_posix())
            return 0
        folder = state_dir(root) / "handoffs"
        path = folder / f"phase-{args.phase:02d}-handoff.json" if args.phase else latest_packet(folder)
        if path is None or not path.is_file():
            raise HandoffError("no handoff packet to check")
        packet = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(packet, dict):
            raise HandoffError(f"{path.name}: not a JSON object")
        problems, changed = check_artifacts(root, packet)
        problems += [f"changed after the handoff: {rel}" for rel in changed]
        for problem in problems:
            print(f"  - {problem}")
        print(f"{path.relative_to(root).as_posix()}: {'FAIL' if problems else 'OK'} (status: {packet.get('status')})")
        return 1 if problems else 0
    except (HandoffError, ReviewDiffError, OSError, ValueError) as exc:
        print(f"HANDOFF_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
