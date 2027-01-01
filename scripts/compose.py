#!/usr/bin/env python3
"""Consumer composition engine for AI Engineering Framework.

Composes active framework rules, granular feature toggles (disabled skills, agents,
phases, gates, mechanisms), and project-owned customizations (.aief/custom/, or legacy .framework-custom/)
into platform-native inline instructions and skill projections across all 5 platforms.

Can be executed standalone inside any bootstrapped consumer repository (`python .aief/scripts/compose.py`)
or imported directly by `scripts/bootstrap.py`. Pure Python standard library.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import posixpath
import re
import stat
import sys
from typing import Dict, Iterable, List, Set, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if SCRIPT_DIR.parent.name == ".aief":
    # Consumer installs: a __pycache__ here would outlive a switch to a branch without .aief/.gitignore.
    sys.dont_write_bytecode = True
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import guard  # noqa: E402
import platform_capabilities  # noqa: E402

def _default_repo_root() -> Path:
    parent = SCRIPT_DIR.parent
    return parent.parent if parent.name == ".aief" else parent


AIEF_DIR = ".aief"
DEFAULT_OVERLAY_DIR = ".aief/custom"
ISOLATED_CONFIG_REL = ".aief/config.json"
ISOLATED_LOCK_REL = ".aief/lock.json"
ISOLATED_STATE_REL = ".aief/state"
LEGACY_OVERLAY_DIR = ".framework-custom"
LEGACY_CONFIG_REL = "project.framework.json"
LEGACY_LOCK_REL = ".framework-lock.json"
LEGACY_STATE_REL = ".framework-state"
FRAMEWORK_ASSET_SUBDIRS: Tuple[str, ...] = (
    "core/",
    "agents/",
    "skills/",
    "workflows/",
    "templates/",
    "quality/",
    "security/",
    "integrations/",
    "scripts/",
)
DEFAULT_INJECTION_MODE = "inline"
DEFAULT_INLINE_MAX_BYTES = 16384
MAX_INLINE_BYTES_CAP = 65536
CODEX_DOC_MAX_BYTES = 32768  # Codex cuts AGENTS.md beyond this size (default of project_doc_max_bytes)
FRAMEWORK_VERSION = "0.8.0"
LOCKFILE_NAME = ISOLATED_LOCK_REL
LOCKFILE_SCHEMA_VERSION = "2.0.0"


def resolve_consumer_layout(root: Path, force_layout: str | None = None) -> Dict[str, str]:
    """Resolve isolated (.aief/) vs legacy root consumer paths."""
    is_legacy = force_layout == "legacy" or (
        force_layout != "isolated"
        and not (root / AIEF_DIR).is_dir()
        and ((root / LEGACY_LOCK_REL).exists() or (root / LEGACY_CONFIG_REL).exists())
    )
    if is_legacy:
        return {
            "mode": "legacy",
            "fw_prefix": "",
            "config_rel": LEGACY_CONFIG_REL,
            "lock_rel": LEGACY_LOCK_REL,
            "state_rel": LEGACY_STATE_REL,
            "overlay_default": LEGACY_OVERLAY_DIR,
            "hooks_rel": ".agents/hooks.json",
            "agy_skills_rel": "adapters/antigravity/skills.json",
            "agy_mcp_rel": ".agents/mcp_config.json",
            "compose_cmd": "python scripts/compose.py",
            "validate_cmd": "python scripts/validate.py --mode consumer",
        }
    return {
        "mode": "isolated",
        "fw_prefix": f"{AIEF_DIR}/",
        "config_rel": ISOLATED_CONFIG_REL,
        "lock_rel": ISOLATED_LOCK_REL,
        "state_rel": ISOLATED_STATE_REL,
        "overlay_default": DEFAULT_OVERLAY_DIR,
        "hooks_rel": ".agents/hooks.json",
        "agy_skills_rel": f"{AIEF_DIR}/adapters/antigravity/skills.json",
        "agy_mcp_rel": ".agents/mcp_config.json",
        "compose_cmd": f"python {AIEF_DIR}/scripts/compose.py",
        "validate_cmd": f"python {AIEF_DIR}/scripts/validate.py --mode consumer",
    }

SUPPORTED_PROJECTION_ROOTS: Set[str] = {".agents/skills", ".claude/skills"}

VALID_OWNERSHIP_CLASSES: Set[str] = {
    "framework_managed",
    "platform_projected_skill",
    "consumer_owned",
    "consumer_customized_generated",
    "consumer_custom_skill",
    "consumer_custom_agent",
    "consumer_custom_prompt",
    "consumer_custom_mcp",
    "obsolete_framework_managed",
    "unknown_untracked",
}

RESERVED_PROMPT_SLUGS: Set[str] = {"grill-me", "validate-framework", "workflow"}
MCP_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
VALID_GATES: Tuple[str, ...] = (
    "Gate-01a",
    "Gate-01b",
    "Gate-Design",
    "Gate-02",
    "Gate-03",
    "Gate-Sec",
    "Gate-04",
    "Gate-05",
)
VALID_MECHANISMS: Set[str] = {"tdd", "handoffs", "graphify", "code-review", "delegation", "hooks"}

# What each workflow profile runs; the rules behind it are in core/rules/workflow-profiles.md.
PROFILE_PHASES: Dict[str, Set[int]] = {
    "hotfix": {9, 10, 13},
    "standard": {2, 3, 5, 6, 9, 10, 11, 13, 14},
    "full": set(range(1, 16)),
}
PROFILE_GATES: Dict[str, Set[str]] = {
    "hotfix": {"Gate-02", "Gate-Sec", "Gate-04", "Gate-05"},
    "standard": {"Gate-01b", "Gate-Design", "Gate-02", "Gate-Sec", "Gate-04", "Gate-05"},
    "full": set(VALID_GATES),
}
RISK_AREAS = "authentication, permissions, or exposure of personal data; migration or deletion of stored data; payments; security; public APIs"
LANGUAGE_CODE_RE = re.compile(r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$")
MULTILINGUAL_SKILL = "multilingual-ui"
ALL_PLATFORMS: Tuple[str, ...] = ("antigravity", "copilot", "claude-code", "codex", "gemini-cli")

FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
EXTERNAL_LINK_PREFIXES = ("http://", "https://", "mailto:", "#", "file://", "customization://", "conversation://")
FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
ROLE_SKILLS_LINE_RE = re.compile(r"^((?:required|on_demand)_skills:\s*\[)([^\]]*)(\]\s*)$", re.MULTILINE)
CONSUMER_ASSET_REF_RE = re.compile(
    r"(?<![A-Za-z0-9_./-])(core/schemas/|templates/|scripts/(?:validate|compose|preflight|readiness|review_diff|handoff|guard)\.py)"
)
CONSUMER_PREFLIGHT_DOC_RE = re.compile(r"(?<![A-Za-z0-9_./-])docs/ENVIRONMENT_PREFLIGHT\.md")
CONSUMER_LEGACY_CONFIG_RE = re.compile(r"(?<![A-Za-z0-9_./-])project\.framework\.json")
SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")
WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")

DEFAULT_CUSTOM_INSTRUCTIONS_TEMPLATE = """# Project-Specific AI Instructions (Consumer-Owned)

<!--
  Add architecture notes, build/test commands, database rules, naming conventions,
  and domain constraints specific to this repository below.
  Run `python .aief/scripts/compose.py` after editing to refresh platform entry files.
  This custom folder is NEVER overwritten by `bootstrap.py --update` or `aief update`.
-->
"""

OPTIONAL_PACK_DIRS: Dict[str, str] = {
    "communication": "skills/optional/communication",
    "context-engineering": "skills/optional/context-engineering",
    "agent-architecture": "skills/optional/agent-architecture",
    "frontend-design": "skills/optional/frontend-design",
    "growth-media": "skills/optional/growth-media",
    "backend-dotnet": "skills/optional/backend-dotnet",
}


class BootstrapSecurityError(ValueError):
    """Raised when a target path attempts traversal, symlink escape, or case collision."""


class LockfileError(ValueError):
    """Raised when .framework-lock.json is corrupted or ambiguous (fail-closed)."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def normalize_newlines(data: bytes) -> bytes:
    """Convert CRLF to LF, leaving binary data (recognised by a NUL byte, as Git does) unchanged."""
    return data if b"\x00" in data else data.replace(b"\r\n", b"\n")


def file_matches_locked_hash(path: Path, expected_sha256: object) -> bool:
    """Return True if path matches expected SHA-256, also when Git checked it out with CRLF line endings."""
    if not isinstance(expected_sha256, str) or not expected_sha256:
        return False
    target_hex = expected_sha256.lower()
    raw_bytes = path.read_bytes()
    if sha256_bytes(raw_bytes) == target_hex:
        return True
    return sha256_bytes(normalize_newlines(raw_bytes)) == target_hex


def validate_safe_rel_path(rel_path: str, label: str = "path") -> str:
    """Reject traversal, absolute paths, drive prefixes, and NUL bytes; return POSIX rel path."""
    if not isinstance(rel_path, str) or not rel_path.strip():
        raise BootstrapSecurityError(f"Unsafe empty {label}")
    if "\x00" in rel_path:
        raise BootstrapSecurityError(f"NUL byte rejected in {label}: {rel_path!r}")
    normalized_raw = rel_path.replace("\\", "/")
    if normalized_raw.startswith("/") or WINDOWS_DRIVE_RE.match(normalized_raw):
        raise BootstrapSecurityError(f"Absolute or drive-qualified {label} rejected: {rel_path}")
    parts = [p for p in normalized_raw.split("/") if p != ""]
    if not parts or any(part in {".", ".."} for part in parts):
        raise BootstrapSecurityError(f"Path traversal or dot segment rejected in {label}: {rel_path}")
    return "/".join(parts)


def is_reparse_or_symlink(path: Path) -> bool:
    """Return True if path is a symlink or Windows junction/reparse point without following it."""
    if path.is_symlink():
        return True
    try:
        st = os.lstat(path)
    except OSError:
        return False
    attrs = getattr(st, "st_file_attributes", 0)
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400)
    return bool(attrs & reparse_flag)


def assert_safe_target_path(base_root: Path, rel_path: str, label: str = "destination") -> Path:
    """Validate rel_path stays inside base_root and traverses no symlinks or Windows junctions."""
    safe_rel = validate_safe_rel_path(rel_path, label=label)
    base_resolved = base_root.resolve()
    current = base_root
    for segment in safe_rel.split("/"):
        current = current / segment
        if current.exists() or is_reparse_or_symlink(current):
            if is_reparse_or_symlink(current):
                raise BootstrapSecurityError(
                    f"Symlink or reparse point rejected at {current.relative_to(base_root).as_posix()}"
                )
    dst = base_root / Path(safe_rel)
    resolved = dst.resolve(strict=False)
    if not resolved.is_relative_to(base_resolved):
        raise BootstrapSecurityError(f"Resolved {label} escapes target root: {rel_path}")
    return dst


def check_case_collisions(rel_paths: Iterable[str]) -> None:
    """Reject distinct relative paths that collide case-insensitively on Windows."""
    seen: Dict[str, str] = {}
    for rel in rel_paths:
        key = rel.casefold()
        if key in seen and seen[key] != rel:
            raise BootstrapSecurityError(
                f"Case-insensitive path collision detected: '{seen[key]}' vs '{rel}'"
            )
        seen[key] = rel


def atomic_write_bytes(target_path: Path, data: bytes) -> None:
    """Atomically write data using a same-directory temp file and os.replace."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_name(f".{target_path.name}.{os.getpid()}.tmp")
    try:
        with tmp_path.open("wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target_path)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def read_normalized_text_bytes(src: Path) -> bytes:
    return normalize_newlines(src.read_bytes())


def parse_simple_frontmatter(markdown_text: str) -> Tuple[Dict[str, object], str]:
    """Parse canonical YAML frontmatter and return (metadata_dict, body_without_frontmatter)."""
    normalized = markdown_text.replace("\r\n", "\n")
    match = FRONTMATTER_RE.match(normalized)
    if not match:
        return {}, normalized
    raw_block = match.group(1)
    body = normalized[match.end() :]
    result: Dict[str, object] = {}
    for raw_line in raw_block.split("\n"):
        line = raw_line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, val = line.split(":", 1)
        key = key.strip()
        val = val.strip()
        if val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            if not inner:
                result[key] = []
            else:
                items: List[object] = []
                for part in inner.split(","):
                    cleaned = part.strip().strip('"').strip("'")
                    items.append(int(cleaned) if cleaned.isdigit() else cleaned)
                result[key] = items
        elif (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            result[key] = val[1:-1]
        elif val.lower() in ("true", "false"):
            result[key] = val.lower() == "true"
        elif val.isdigit():
            result[key] = int(val)
        else:
            result[key] = val
    return result, body


def rewrite_markdown_relative_links(
    markdown_text: str,
    src_rel_path: str,
    dst_rel_path: str,
    fw_prefix: str = "",
    skill_dir_map: Dict[str, str] | None = None,
    strip_upstream_snapshot_links: bool = False,
) -> str:
    """Rewrite Markdown relative link targets when moving a file across directory depths."""
    normalized = markdown_text.replace("\r\n", "\n")
    src_dir = posixpath.dirname(src_rel_path.replace("\\", "/"))
    dst_dir = posixpath.dirname(dst_rel_path.replace("\\", "/"))
    if src_dir == dst_dir and not strip_upstream_snapshot_links:
        return normalized

    fenced_blocks: List[str] = []

    def _mask_fenced(match: re.Match[str]) -> str:
        idx = len(fenced_blocks)
        fenced_blocks.append(match.group(0))
        return f"\x00FENCED_{idx}\x00"

    masked = FENCED_CODE_RE.sub(_mask_fenced, normalized)

    inline_spans: List[str] = []

    def _mask_inline(match: re.Match[str]) -> str:
        idx = len(inline_spans)
        inline_spans.append(match.group(0))
        return f"\x00INLINE_{idx}\x00"

    masked = INLINE_CODE_RE.sub(_mask_inline, masked)

    sorted_skill_prefixes = (
        sorted(skill_dir_map.keys(), key=len, reverse=True) if skill_dir_map else []
    )

    def _repl(match: re.Match[str]) -> str:
        label = match.group(1)
        raw_target = match.group(2).strip()
        if (
            not raw_target
            or raw_target.startswith((*EXTERNAL_LINK_PREFIXES, "/"))
            or re.match(r"^[A-Za-z]:[/\\]", raw_target)
        ):
            return match.group(0)
        path_part, sep, fragment = raw_target.partition("#")
        path_part = path_part.strip()
        if not path_part:
            return match.group(0)
        repo_rel_target = posixpath.normpath(
            posixpath.join(src_dir, path_part) if src_dir else path_part
        )
        if strip_upstream_snapshot_links and posixpath.basename(repo_rel_target) == "UPSTREAM_SKILL.md":
            return label

        mapped_skill_target: str | None = None
        for canon_sdir in sorted_skill_prefixes:
            if repo_rel_target == canon_sdir or repo_rel_target.startswith(f"{canon_sdir}/"):
                suffix = repo_rel_target[len(canon_sdir) :]
                mapped_skill_target = f"{skill_dir_map[canon_sdir]}{suffix}"  # type: ignore[index]
                break

        if mapped_skill_target is not None:
            repo_rel_target = mapped_skill_target
        elif (
            fw_prefix
            and not repo_rel_target.startswith(fw_prefix)
            and any(repo_rel_target.startswith(pref) or repo_rel_target == pref.rstrip("/") for pref in FRAMEWORK_ASSET_SUBDIRS)
        ):
            repo_rel_target = f"{fw_prefix}{repo_rel_target}"
        new_rel = posixpath.relpath(repo_rel_target, dst_dir if dst_dir else ".")
        if dst_dir == "" and path_part.startswith("./") and not new_rel.startswith("."):
            new_rel = f"./{new_rel}"
        rebuilt_target = f"{new_rel}{sep}{fragment}" if sep else new_rel
        return f"[{label}]({rebuilt_target})"

    rewritten = MD_LINK_RE.sub(_repl, masked)
    for idx, span in enumerate(inline_spans):
        rewritten = rewritten.replace(f"\x00INLINE_{idx}\x00", span)
    for idx, block in enumerate(fenced_blocks):
        rewritten = rewritten.replace(f"\x00FENCED_{idx}\x00", block)
    return rewritten


def verify_projected_markdown_links(dst_rel_path: str, markdown_text: str, available_targets: Set[str]) -> None:
    """Verify that relative links in a projected Markdown file stay in the project and point to files that will exist."""
    stripped = INLINE_CODE_RE.sub("", FENCED_CODE_RE.sub("", markdown_text))
    dst_dir = posixpath.dirname(dst_rel_path) or "."
    for match in MD_LINK_RE.finditer(stripped):
        raw_target = match.group(2).strip()
        target_clean = raw_target.split("#", 1)[0].strip()
        if not target_clean or raw_target.startswith(EXTERNAL_LINK_PREFIXES):
            continue
        if target_clean.startswith("/") or WINDOWS_DRIVE_RE.match(target_clean):
            raise BootstrapSecurityError(f"Projected file '{dst_rel_path}' has an absolute link: '{raw_target}'")
        joined = posixpath.normpath(posixpath.join(dst_dir, target_clean))
        if joined == ".." or joined.startswith("../"):
            raise BootstrapSecurityError(f"Projected file '{dst_rel_path}' link escapes consumer root: '{raw_target}'")
        if joined not in available_targets:
            raise ValueError(f"Projected file '{dst_rel_path}' references missing target '{joined}' (from '{raw_target}')")


def resolve_platform_projection_roots(
    source_root: Path,
    platforms: List[str],
) -> Tuple[Dict[str, List[str]], Dict[str, str]]:
    """Derive {projection_root: [platform_ids]} and {platform_id: projection_root} from capabilities."""
    cap_path = source_root / "core" / "platform-capabilities.json"
    model = platform_capabilities.load_platform_capabilities(cap_path)
    root_to_platforms: Dict[str, List[str]] = {}
    platform_to_root: Dict[str, str] = {}
    for pid in platforms:
        cap = platform_capabilities.get_platform(model, pid)
        native_paths = cap.get("native_skill_dirs", {}).get("paths", [])
        chosen_root = ""
        for pattern in native_paths:
            prefix = str(pattern).split("/<name>/", 1)[0].rstrip("/")
            if prefix in SUPPORTED_PROJECTION_ROOTS:
                chosen_root = prefix
                break
        if chosen_root:
            platform_to_root[pid] = chosen_root
            root_to_platforms.setdefault(chosen_root, [])
            if pid not in root_to_platforms[chosen_root]:
                root_to_platforms[chosen_root].append(pid)
    return root_to_platforms, platform_to_root


def resolve_configured_state_dir(
    config_data: Dict[str, object] | None,
    default_state_dir: str = ISOLATED_STATE_REL,
) -> str:
    """Resolve and validate configured paths.stateDir, falling back to default_state_dir when omitted."""
    fallback = validate_safe_rel_path(default_state_dir, label="paths.stateDir")
    if not isinstance(config_data, dict):
        return fallback
    paths = config_data.get("paths")
    if not isinstance(paths, dict) or "stateDir" not in paths:
        return fallback
    raw_state = paths["stateDir"]
    if not isinstance(raw_state, str):
        raise BootstrapSecurityError(f"Unsafe non-string paths.stateDir: {raw_state!r}")
    return validate_safe_rel_path(raw_state.strip(), label="paths.stateDir")


def build_initial_manifest_payload(
    project_name: str,
    framework_version: str = FRAMEWORK_VERSION,
    workflow_profile: str = "standard",
) -> Dict[str, object]:
    """Build initial consumer state manifest payload without fabricating phase history."""
    return {
        "schema_version": "1.0.0",
        "project_name": project_name,
        "project_type": "consumer",
        "framework_version": framework_version or FRAMEWORK_VERSION,
        "workflow_profile": workflow_profile or "standard",
        "current_phase": 1,
        "current_phase_slug": "01-discovery",
        "status": "bootstrapped",
        "active_gate": "Gate-01a" if workflow_profile == "full" else "Gate-01b",
        "completed_phases": [],
    }


SELF_IGNORING_GITIGNORE = b"# Local files: ignored on every branch, even where .aief/.gitignore does not exist\n*\n"


def missing_self_ignores(target_dir: Path, state_rel: str) -> List[str]:
    """Return the .gitignore files to add inside untracked .aief folders so they stay ignored on any branch."""
    wanted = [state_rel] if state_rel == ISOLATED_STATE_REL else []
    if (target_dir / ".aief" / "scripts" / "__pycache__").is_dir():
        wanted.append(".aief/scripts/__pycache__")
    return [f"{rel}/.gitignore" for rel in wanted if not (target_dir / Path(rel) / ".gitignore").exists()]


# Files each platform reads once per session; changing them needs a new session.
SESSION_FILES: Dict[str, Tuple[Tuple[str, ...], str]] = {
    "claude-code": (("AGENTS.md", "CLAUDE.md", ".claude/", ".mcp.json"), "Claude Code: start a new session"),
    "copilot": (
        ("AGENTS.md", ".github/", ".vscode/mcp.json", ".agents/skills/"),
        "Copilot: run 'Developer: Reload Window' in VS Code, then open a new chat",
    ),
    "codex": (
        ("AGENTS.md", ".codex/", ".agents/skills/"),
        "Codex: start a new session, then type /hooks and approve the framework hook if it is new or changed",
    ),
    "gemini-cli": (("AGENTS.md", "GEMINI.md", ".gemini/", ".agents/skills/"), "Gemini CLI: close it and start it again"),
    "antigravity": (("AGENTS.md", "GEMINI.md", ".agents/"), "Antigravity: restart the IDE, then open a new conversation"),
}


def restart_notes(changed_paths: Iterable[str], platforms: Iterable[str]) -> List[str]:
    """Return one restart hint per enabled platform whose session files changed."""
    changed = list(changed_paths)
    return [
        SESSION_FILES[plat][1]
        for plat in platforms
        if plat in SESSION_FILES and any(rel.startswith(SESSION_FILES[plat][0]) for rel in changed)
    ]


def print_change_notes(summary: Dict[str, object], platforms: Iterable[str], dry_run: bool) -> None:
    """Name the files left untouched and say which tools must be restarted."""
    skipped = [str(rel) for rel in summary.get("skipped_modified", [])]  # type: ignore[union-attr]
    if skipped:
        print("\n  Left as they are because you changed them (framework updates not applied):")
        for rel in skipped[:15]:
            print(f"    - {rel}")
        if len(skipped) > 15:
            print(f"    - ... and {len(skipped) - 15} more")
    changed = [str(rel) for key in ("created", "updated", "pruned") for rel in summary.get(key, [])]  # type: ignore[union-attr]
    notes = [] if dry_run else restart_notes(changed, platforms)
    if notes:
        print("\n  RESTART NEEDED: open sessions still use the old instructions.")
        for note in notes:
            print(f"    - {note}")


def ensure_consumer_state(
    target_dir: Path,
    state_rel: str,
    is_isolated: bool,
    cfg: Dict[str, object],
    raw_lock: Dict[str, object],
    dry_run: bool = False,
) -> List[str]:
    """Ensure local consumer state directories and initial manifest.json exist without overwriting existing state."""
    assert_safe_target_path(target_dir, state_rel, label="paths.stateDir")
    subdirs = ("handoffs", "session-handoffs", "scratch") if is_isolated else ("handoffs", "scratch")
    initialized: List[str] = []
    missing_dirs: List[Path] = []

    for sub in subdirs:
        sub_rel = f"{state_rel}/{sub}"
        sub_path = assert_safe_target_path(target_dir, sub_rel, label="consumer state dir")
        if not sub_path.exists():
            initialized.append(sub_rel)
            missing_dirs.append(sub_path)

    manifest_rel = f"{state_rel}/manifest.json"
    manifest_path = assert_safe_target_path(target_dir, manifest_rel, label="consumer state manifest")
    manifest_missing = not manifest_path.exists()
    if manifest_missing:
        initialized.append(manifest_rel)

    self_ignores = missing_self_ignores(target_dir, state_rel)
    initialized.extend(self_ignores)

    if not dry_run:
        for dir_path in missing_dirs:
            dir_path.mkdir(parents=True, exist_ok=True)
        for rel in self_ignores:
            atomic_write_bytes(assert_safe_target_path(target_dir, rel, label="state gitignore"), SELF_IGNORING_GITIGNORE)
        if manifest_missing:
            project_name = str(cfg.get("projectName") or target_dir.name).strip() or target_dir.name
            fw_version = (
                str(cfg.get("frameworkVersion") or raw_lock.get("framework_version") or FRAMEWORK_VERSION).strip()
                or FRAMEWORK_VERSION
            )
            wf_profile = str(cfg.get("workflowProfile") or "standard").strip() or "standard"
            manifest_payload = build_initial_manifest_payload(
                project_name=project_name,
                framework_version=fw_version,
                workflow_profile=wf_profile,
            )
            atomic_write_bytes(
                manifest_path,
                (json.dumps(manifest_payload, indent=2) + "\n").encode("utf-8"),
            )

    return initialized


def rewrite_consumer_state_and_asset_refs(
    text: str,
    state_rel: str,
    fw_prefix: str = "",
) -> str:
    """Rewrite upstream .framework-state and bare framework asset refs for consumer layouts."""
    rewritten = text
    if state_rel and state_rel != LEGACY_STATE_REL:
        rewritten = rewritten.replace(LEGACY_STATE_REL, state_rel)
    if fw_prefix:
        rewritten = CONSUMER_PREFLIGHT_DOC_RE.sub(f"{fw_prefix}ENVIRONMENT_PREFLIGHT.md", rewritten)
        rewritten = CONSUMER_LEGACY_CONFIG_RE.sub(f"{fw_prefix}config.json", rewritten)
        rewritten = CONSUMER_ASSET_REF_RE.sub(lambda m: f"{fw_prefix}{m.group(1)}", rewritten)
    return rewritten


# Skills renamed to match their official name; keeps older disabled.skills entries working.
RENAMED_SKILLS: Dict[str, str] = {
    "taste-skill": "design-taste-frontend",
    "brand-strategy": "brand",
    "grill-me": "requirements-interview",
    "agent-browser": "browser-verification",
    "web-design-guidelines": "web-ui-standards",
    "canvas-design": "design-tokens",
}


# Skills useful to one stack only: a project that declares its stacks gets them only when that stack is there.
STACK_SKILLS: Dict[str, str] = {"angular-developer": "node-angular", "angular-new-app": "node-angular"}


def normalize_project_controls(
    config_data: Dict[str, object] | None,
    default_overlay_dir: str = DEFAULT_OVERLAY_DIR,
) -> Dict[str, object]:
    """Normalize optional disabled.* and customizations.* settings with safe v0.3/v0.4/v0.5 defaults."""
    cfg = config_data if isinstance(config_data, dict) else {}
    raw_disabled = cfg.get("disabled")
    disabled_obj = raw_disabled if isinstance(raw_disabled, dict) else {}

    disabled_skills = {str(x).strip() for x in disabled_obj.get("skills", []) if str(x).strip()}
    disabled_skills |= {RENAMED_SKILLS[name] for name in disabled_skills if name in RENAMED_SKILLS}
    if not is_multilingual(cfg):
        disabled_skills.add(MULTILINGUAL_SKILL)  # loaded only by projects with more than one interface language
    stacks = cfg.get("stacks")
    if isinstance(stacks, list) and stacks:
        disabled_skills |= {skill for skill, stack in STACK_SKILLS.items() if stack not in stacks}
    disabled_agents = {str(x).strip() for x in disabled_obj.get("agents", []) if str(x).strip()}
    disabled_phases = {int(x) for x in disabled_obj.get("phases", []) if isinstance(x, int)}
    disabled_gates = {str(x).strip() for x in disabled_obj.get("gates", []) if str(x).strip()}
    disabled_mechanisms = {
        str(x).strip().lower()
        for x in disabled_obj.get("mechanisms", [])
        if str(x).strip().lower() in VALID_MECHANISMS
    }

    # Honor legacy qualityGates booleans as implicit mechanism toggles when explicitly False
    q_gates = cfg.get("qualityGates")
    if isinstance(q_gates, dict):
        if q_gates.get("requireTddRedGreen") is False:
            disabled_mechanisms.add("tdd")
        if q_gates.get("requireIndependentCodeReview") is False:
            disabled_mechanisms.add("code-review")
        if q_gates.get("requireGraphifyCheck") is False:
            disabled_mechanisms.add("graphify")

    raw_custom = cfg.get("customizations")
    custom_obj = raw_custom if isinstance(raw_custom, dict) else {}
    raw_overlay = str(custom_obj.get("overlayDir") or default_overlay_dir).strip() or default_overlay_dir
    overlay_dir = validate_safe_rel_path(raw_overlay, label="customizations.overlayDir")
    mode = str(custom_obj.get("promptInjectionMode") or DEFAULT_INJECTION_MODE).strip().lower()
    if mode not in {"inline", "reference"}:
        mode = DEFAULT_INJECTION_MODE
    raw_budget = custom_obj.get("inlineMaxBytes", DEFAULT_INLINE_MAX_BYTES)
    inline_max_bytes = (
        max(1024, min(MAX_INLINE_BYTES_CAP, int(raw_budget)))
        if isinstance(raw_budget, int)
        else DEFAULT_INLINE_MAX_BYTES
    )

    return {
        "disabled": {
            "skills": disabled_skills,
            "agents": disabled_agents,
            "phases": disabled_phases,
            "gates": disabled_gates,
            "mechanisms": disabled_mechanisms,
        },
        "customizations": {
            "overlayDir": overlay_dir,
            "promptInjectionMode": mode,
            "inlineMaxBytes": inline_max_bytes,
        },
    }


def normalize_language(raw: object) -> Dict[str, object] | None:
    """Return {interface: [codes], code, docs}, or None when the project has not chosen its languages yet."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("config 'language' must be an object with interface, code and docs")
    interface = raw.get("interface")
    codes = [interface] if isinstance(interface, str) else interface
    if not isinstance(codes, list) or not codes:
        raise ValueError("language.interface needs at least one language code, for example [\"it\"]")
    result: Dict[str, object] = {"interface": codes, "code": raw.get("code"), "docs": raw.get("docs")}
    for value in [*codes, result["code"], result["docs"]]:
        if not isinstance(value, str) or not LANGUAGE_CODE_RE.match(value):
            raise ValueError(f"Invalid language code {value!r}: use codes such as it, en, pt-BR")
    return result


def is_multilingual(cfg: Dict[str, object]) -> bool:
    language = normalize_language(cfg.get("language"))
    return language is not None and len(set(language["interface"])) > 1  # type: ignore[arg-type]


def _language_bullet(cfg: Dict[str, object], config_rel: str, compose_cmd: str) -> str:
    language = normalize_language(cfg.get("language"))
    if language is None:
        return (
            "- **Project Language: NOT SET.** Before the first change, ask the user which languages to use for the interface "
            "(more than one makes the project multilingual), for code and comments, and for documents. Save the answer in "
            f"`{config_rel}` as `\"language\": {{\"interface\": [\"it\"], \"code\": \"en\", \"docs\": \"it\"}}`, then run `{compose_cmd}`."
        )
    codes: List[str] = language["interface"]  # type: ignore[assignment]
    interface = f"`{codes[0]}`"
    if is_multilingual(cfg):
        interface += f" (main), translated into {', '.join(f'`{c}`' for c in codes[1:])}; read the `{MULTILINGUAL_SKILL}` skill before writing interface text"
    return (
        f"- **Project Language:** Interface {interface}. Identifiers and comments `{language['code']}`. "
        f"Documents `{language['docs']}`. Every agent and subagent keeps to these."
    )


def _strip_html_comments(markdown_text: str) -> str:
    return re.sub(r"<!--.*?-->", "", markdown_text, flags=re.DOTALL).strip()


def _is_placeholder_instructions(markdown_text: str) -> bool:
    stripped = _strip_html_comments(markdown_text)
    default_stripped = _strip_html_comments(DEFAULT_CUSTOM_INSTRUCTIONS_TEMPLATE)
    return not stripped or stripped == default_stripped


def _scan_for_secrets(text: str, source_label: str) -> None:
    """Reject literal secrets matching framework patterns inside custom MCP/overlay files."""
    for rule_id, pattern in guard.SECRET_PATTERNS:
        if re.search(pattern, text):
            raise BootstrapSecurityError(
                f"Literal secret rejected in {source_label} matching rule '{rule_id}'; use ${{ENV_VAR}} placeholders instead"
            )


def _toml_str(value: str) -> str:
    return json.dumps(str(value), ensure_ascii=False)


def _toml_key(key: str) -> str:
    if re.fullmatch(r"[A-Za-z0-9_-]+", key):
        return key
    return json.dumps(key, ensure_ascii=False)


def _toml_value(val: object) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        return repr(val)
    if isinstance(val, list):
        return "[" + ", ".join(_toml_value(item) for item in val) + "]"
    return _toml_str(str(val))


ENV_REF_RE = re.compile(r"\$\{(\w+)\}")


def _codex_mcp_lines(name: str, cfg: Dict[str, object]) -> List[str]:
    """Codex does not expand ${VAR}: it wants the names of the variables in dedicated keys."""
    env_vars: List[str] = []
    tables: Dict[str, Dict[str, object]] = {"env": {}, "http_headers": {}, "env_http_headers": {}}
    scalars = {k: cfg[k] for k in ("command", "args", "url", "cwd") if cfg.get(k) is not None}
    for key, value in sorted((cfg.get("env") or {}).items()):  # type: ignore[union-attr]
        ref = ENV_REF_RE.fullmatch(str(value))
        if ref and ref.group(1) == key:
            env_vars.append(key)
        else:
            tables["env"][key] = value
    for key, value in sorted((cfg.get("headers") or {}).items()):  # type: ignore[union-attr]
        ref = ENV_REF_RE.fullmatch(str(value))
        bearer = re.fullmatch(r"Bearer \$\{(\w+)\}", str(value))
        if bearer and key.lower() == "authorization":
            scalars["bearer_token_env_var"] = bearer.group(1)
        elif ref:
            tables["env_http_headers"][key] = ref.group(1)
        else:
            tables["http_headers"][key] = value
    if env_vars:
        scalars["env_vars"] = env_vars
    section = f"mcp_servers.{_toml_key(name)}"
    lines = ["", f"[{section}]", *(f"{k} = {_toml_value(v)}" for k, v in scalars.items())]
    for table, values in tables.items():
        if values:
            lines += ["", f"[{section}.{table}]", *(f"{_toml_key(str(k))} = {_toml_value(v)}" for k, v in values.items())]
    return lines


def _build_codex_config_toml(digest: str, mcp_servers: Dict[str, Dict[str, object]]) -> str:
    lines = [
        f"# AUTO-GENERATED CONSUMER ADAPTER | Canonical Digest: {digest}",
        "# OpenAI Codex workspace configuration (.codex/config.toml)",
        "",
        'approval_policy = "on-request"',
        'sandbox_mode = "workspace-write"',
    ]
    for srv_name in sorted(mcp_servers.keys()):
        lines += _codex_mcp_lines(srv_name, mcp_servers[srv_name])
    return "\n".join(lines).rstrip() + "\n"


def _mcp_servers_for(platform: str, mcp_servers: Dict[str, Dict[str, object]]) -> Dict[str, Dict[str, object]]:
    """Write remote servers with the key that each platform reads; local (stdio) servers are the same everywhere."""
    servers: Dict[str, Dict[str, object]] = {}
    for name in sorted(mcp_servers):
        entry = dict(mcp_servers[name])
        if platform == "copilot":
            entry.setdefault("type", "stdio" if "command" in entry else "http")
            entry = json.loads(ENV_REF_RE.sub(r"${env:\1}", json.dumps(entry)))
        elif "url" in entry:
            transport = entry.pop("type", "http")
            if platform == "claude-code":
                entry["type"] = transport
            elif platform == "antigravity":
                entry["serverUrl"] = entry.pop("url")
            elif platform == "gemini-cli" and transport != "sse":
                entry["httpUrl"] = entry.pop("url")
        servers[name] = entry
    return servers


def _build_mcp_json(platform: str, mcp_servers: Dict[str, Dict[str, object]]) -> str:
    key = "servers" if platform == "copilot" else "mcpServers"
    return json.dumps({key: _mcp_servers_for(platform, mcp_servers)}, indent=2) + "\n"


def guard_command(fw_prefix: str, python: str = "python", args: str = "") -> str:
    """Command that runs scripts/guard.py from any folder of the project, in sh, PowerShell, and cmd.exe alike.

    The script is looked for from the current folder upwards. If it is missing nothing happens: running a missing
    file directly makes Python exit with code 2, which several platforms read as "block every command".
    """
    code = (
        "import os,pathlib,runpy;p=pathlib.Path(os.environ.get('CLAUDE_PROJECT_DIR') or '.').resolve();"
        f"g=[f for d in (p,*p.parents) for f in [d/'{fw_prefix}scripts/guard.py'] if f.is_file()];"
        "g and runpy.run_path(str(g[0]),run_name='__main__')"
    )
    return f'{python} -I -c "{code}"' + (f" {args}" if args else "")


def render_hook_files(fw_prefix: str) -> Dict[str, Dict[str, object]]:
    """Return the hook configuration of each platform; Claude Code and Gemini CLI keep it inside their settings."""
    command = guard_command(fw_prefix)
    label = "Checking the command"
    return {
        "claude-code": {
            "PreToolUse": [{"matcher": "Bash|PowerShell", "hooks": [{"type": "command", "command": command, "timeout": 30}]}]
        },
        "gemini-cli": {
            "BeforeTool": [
                {
                    "matcher": "run_shell_command",
                    "hooks": [{"name": "aief-guard", "type": "command", "command": command, "timeout": 30000}],
                }
            ]
        },
        "codex": {
            "hooks": {
                "PreToolUse": [
                    {
                        "matcher": "Bash",
                        "hooks": [
                            {
                                "type": "command",
                                "command": guard_command(fw_prefix, "python3", "--no-ask"),
                                "commandWindows": guard_command(fw_prefix, args="--no-ask"),
                                "timeout": 30,
                                "statusMessage": label,
                            }
                        ],
                    }
                ]
            }
        },
        # Copilot CLI refuses the call when a hook fails, so a missing Python must not count as a failure.
        "copilot": {
            "version": 1,
            "hooks": {
                "preToolUse": [
                    {
                        "type": "command",
                        "bash": guard_command(fw_prefix, "python3") + " || true",
                        "powershell": command + "; exit 0",
                        "timeoutSec": 30,
                    }
                ]
            },
        },
        "antigravity": {
            "aief-guard": {
                "enabled": True,
                "PreToolUse": [{"matcher": "run_command", "hooks": [{"type": "command", "command": command, "timeout": 30}]}],
            }
        },
    }


# Loaded by Claude Code only when it works on a matching file, so it costs nothing in the other sessions.
UI_FILE_GLOB = "**/*.{css,scss,sass,less,html,jsx,tsx,vue,svelte}"


def render_claude_ui_rule(active_skills: Set[str]) -> str:
    skills = [f"`{s}`" for s in ("web-ui-standards", "anti-slop") if s in active_skills]
    lines = [
        "- `DESIGN.md`, if present, decides colors, type, spacing, and components; otherwise the existing interface does. Use its tokens; do not add new values in the file you are editing.",
        *([f"- Read {' and '.join(skills)} before the first UI edit of the session."] if skills else []),
        "- Check the result in a real browser, desktop (1440 px) and mobile (390 px), as in `browser-verification`.",
    ]
    return f'---\npaths:\n  - "{UI_FILE_GLOB}"\n---\n# UI files\n\n' + "\n".join(lines) + "\n"


def split_rule_paths(rule_markdown: str) -> Tuple[List[str], str]:
    """Return the `paths` globs of a project rule and its text without frontmatter."""
    match = FRONTMATTER_RE.match(rule_markdown)
    if not match:
        return [], rule_markdown
    block = re.search(r"^paths:[ \t]*(.*(?:\n[ \t]*-[ \t]+.*)*)", match.group(1), re.MULTILINE)
    if not block:
        return [], rule_markdown
    raw = block.group(1)
    globs = re.findall(r"^[ \t]*-[ \t]+(.+)$", raw, re.MULTILINE)  # one glob per line
    if not globs:  # ["a", "b"] or a single value; a comma may belong to {ts,tsx}, so only quotes separate
        globs = [a or b for a, b in re.findall(r"\"([^\"]+)\"|'([^']+)'", raw)] or [raw.strip(" []")]
    return [g.strip(" \"'") for g in globs if g.strip(" \"'")], rule_markdown[match.end() :].strip()


def load_project_overlay(target_dir: Path, overlay_rel: str) -> Dict[str, object]:
    """Load consumer-owned rules, skills, agents, prompts, and MCP servers from overlay_rel."""
    overlay_root = target_dir / Path(overlay_rel)
    if overlay_root.exists() and is_reparse_or_symlink(overlay_root):
        raise BootstrapSecurityError(f"Symlink or reparse point rejected at {overlay_rel}")

    instruction_sections: List[Tuple[str, str]] = []
    scoped_rules: List[Tuple[str, List[str], str]] = []
    if overlay_root.exists():
        main_inst = overlay_root / "instructions.md"
        if is_reparse_or_symlink(main_inst):
            raise BootstrapSecurityError(f"Symlink or reparse point rejected at {overlay_rel}/instructions.md")
        if main_inst.exists():
            raw_inst = main_inst.read_text(encoding="utf-8").replace("\r\n", "\n")
            if not _is_placeholder_instructions(raw_inst):
                instruction_sections.append((f"{overlay_rel}/instructions.md", raw_inst.strip()))

        for sub_name in ("imported", "rules"):
            sub_dir = overlay_root / sub_name
            if sub_dir.exists() and is_reparse_or_symlink(sub_dir):
                raise BootstrapSecurityError(f"Symlink or reparse point rejected at {sub_dir.relative_to(target_dir).as_posix()}")
            if sub_dir.exists() and sub_dir.is_dir():
                for md in sorted(sub_dir.glob("*.md")):
                    if is_reparse_or_symlink(md):
                        raise BootstrapSecurityError(f"Symlink or reparse point rejected at {md.relative_to(target_dir).as_posix()}")
                    if md.is_file():
                        txt = md.read_text(encoding="utf-8").replace("\r\n", "\n").strip()
                        if txt and not _is_placeholder_instructions(txt):
                            globs, rule_body = split_rule_paths(txt)
                            if globs and rule_body:
                                scoped_rules.append((md.relative_to(target_dir).as_posix(), globs, rule_body))
                            else:
                                instruction_sections.append((md.relative_to(target_dir).as_posix(), txt))

    custom_skills: Dict[str, Dict[str, object]] = {}
    skills_dir = overlay_root / "skills"
    if skills_dir.exists() and is_reparse_or_symlink(skills_dir):
        raise BootstrapSecurityError(f"Symlink or reparse point rejected at {skills_dir.relative_to(target_dir).as_posix()}")
    if skills_dir.exists() and skills_dir.is_dir():
        for child in sorted(skills_dir.iterdir()):
            if is_reparse_or_symlink(child):
                raise BootstrapSecurityError(f"Symlink or reparse point rejected at {child.relative_to(target_dir).as_posix()}")
            if not child.is_dir():
                continue
            skill_md = child / "SKILL.md"
            if is_reparse_or_symlink(skill_md):
                raise BootstrapSecurityError(f"Symlink or reparse point rejected at {skill_md.relative_to(target_dir).as_posix()}")
            if not skill_md.is_file():
                continue
            skill_folder = validate_safe_rel_path(child.name, label="custom skill folder")
            raw_md = skill_md.read_text(encoding="utf-8").replace("\r\n", "\n")
            meta, _ = parse_simple_frontmatter(raw_md)
            skill_name = validate_safe_rel_path(str(meta.get("name") or skill_folder), label="custom skill name")
            if "/" in skill_name:
                raise BootstrapSecurityError(f"Nested custom skill name rejected: {skill_name}")
            desc = str(meta.get("description") or "Project-specific custom skill").strip()
            files: List[Tuple[str, Path]] = []
            for item in sorted(child.rglob("*")):
                if is_reparse_or_symlink(item):
                    raise BootstrapSecurityError(
                        f"Symlink/reparse rejected inside custom skill: {item.relative_to(target_dir).as_posix()}"
                    )
                if item.is_file() and "__pycache__" not in item.parts and item.suffix != ".pyc":
                    files.append((item.relative_to(child).as_posix(), item))
            custom_skills[skill_name] = {
                "name": skill_name,
                "description": desc,
                "source_dir": child,
                "rel_dir": child.relative_to(target_dir).as_posix(),
                "files": files,
                "meta": meta,
            }

    agent_overrides: Dict[str, Dict[str, object]] = {}
    agent_appends: Dict[str, str] = {}
    agents_dir = overlay_root / "agents"
    if agents_dir.exists() and is_reparse_or_symlink(agents_dir):
        raise BootstrapSecurityError(f"Symlink or reparse point rejected at {agents_dir.relative_to(target_dir).as_posix()}")
    if agents_dir.exists() and agents_dir.is_dir():
        for md in sorted(agents_dir.glob("*.md")):
            if is_reparse_or_symlink(md):
                raise BootstrapSecurityError(f"Symlink or reparse point rejected at {md.relative_to(target_dir).as_posix()}")
            if not md.is_file():
                continue
            raw_txt = md.read_text(encoding="utf-8").replace("\r\n", "\n")
            if md.name.endswith(".append.md"):
                role_name = validate_safe_rel_path(md.name[: -len(".append.md")], label="custom agent name")
                if raw_txt.strip():
                    agent_appends[role_name] = raw_txt.strip()
            else:
                meta, body = parse_simple_frontmatter(raw_txt)
                role_name = validate_safe_rel_path(str(meta.get("name") or md.stem), label="custom agent name")
                if "/" in role_name:
                    raise BootstrapSecurityError(f"Nested custom agent name rejected: {role_name}")
                agent_overrides[role_name] = {
                    "name": role_name,
                    "title": str(meta.get("title") or role_name.replace("-", " ").title()),
                    "description": str(meta.get("description") or f"Custom project role ({role_name})"),
                    "phases": meta.get("phases", [9]),
                    "allowed_tools": meta.get("allowed_tools", ["read_file", "write_file", "edit_file", "run_command"]),
                    "required_skills": meta.get("required_skills", []),
                    "on_demand_skills": meta.get("on_demand_skills", []),
                    "raw_text": raw_txt,
                    "body": body.strip(),
                    "rel_path": md.relative_to(target_dir).as_posix(),
                }

    custom_prompts: Dict[str, Dict[str, object]] = {}
    prompts_dir = overlay_root / "prompts"
    if prompts_dir.exists() and is_reparse_or_symlink(prompts_dir):
        raise BootstrapSecurityError(f"Symlink or reparse point rejected at {prompts_dir.relative_to(target_dir).as_posix()}")
    if prompts_dir.exists() and prompts_dir.is_dir():
        for md in sorted(prompts_dir.glob("*.md")):
            if is_reparse_or_symlink(md):
                raise BootstrapSecurityError(f"Symlink or reparse point rejected at {md.relative_to(target_dir).as_posix()}")
            if not md.is_file():
                continue
            slug = validate_safe_rel_path(md.stem, label="custom prompt slug")
            if "/" in slug or not MCP_SAFE_NAME_RE.match(slug):
                raise BootstrapSecurityError(f"Invalid custom prompt slug: {slug}")
            if slug in RESERVED_PROMPT_SLUGS:
                raise BootstrapSecurityError(f"Custom prompt slug collides with built-in framework command: {slug}")
            raw_txt = md.read_text(encoding="utf-8").replace("\r\n", "\n")
            _scan_for_secrets(raw_txt, md.relative_to(target_dir).as_posix())
            meta, body = parse_simple_frontmatter(raw_txt)
            prompt_body = body.strip() if meta else raw_txt.strip()
            if not prompt_body:
                continue
            desc = str(meta.get("description") or f"Custom project prompt ({slug})").strip()
            custom_prompts[slug] = {
                "slug": slug,
                "description": desc,
                "body": prompt_body,
                "rel_path": md.relative_to(target_dir).as_posix(),
            }

    custom_mcp: Dict[str, Dict[str, object]] = {}
    mcp_path = overlay_root / "mcp.json"
    if mcp_path.exists() and is_reparse_or_symlink(mcp_path):
        raise BootstrapSecurityError(f"Symlink or reparse point rejected at {mcp_path.relative_to(target_dir).as_posix()}")
    if mcp_path.exists() and mcp_path.is_file():
        mcp_rel = mcp_path.relative_to(target_dir).as_posix()
        raw_mcp_text = mcp_path.read_text(encoding="utf-8").replace("\r\n", "\n")
        _scan_for_secrets(raw_mcp_text, mcp_rel)
        try:
            mcp_payload = json.loads(raw_mcp_text)
        except Exception as exc:
            raise ValueError(f"Invalid JSON in {mcp_rel}: {exc}") from exc
        if not isinstance(mcp_payload, dict):
            raise ValueError(f"{mcp_rel} root must be a JSON object")
        raw_servers = mcp_payload.get("mcpServers", {})
        if not isinstance(raw_servers, dict):
            raise ValueError(f"{mcp_rel} 'mcpServers' must be a JSON object")
        for srv_name_raw, srv_cfg in sorted(raw_servers.items()):
            srv_name = str(srv_name_raw).strip()
            if not srv_name or not MCP_SAFE_NAME_RE.match(srv_name):
                raise BootstrapSecurityError(f"Unsafe or invalid MCP server name in {mcp_rel}: {srv_name_raw!r}")
            if not isinstance(srv_cfg, dict):
                raise ValueError(f"{mcp_rel} mcpServers['{srv_name}'] must be an object")
            if srv_cfg.get("disabled") is True:
                continue
            clean_cfg: Dict[str, object] = {}
            for key in ("command", "args", "env", "url", "headers", "cwd", "type"):
                if key in srv_cfg and srv_cfg[key] is not None:
                    clean_cfg[key] = srv_cfg[key]
            if "command" not in clean_cfg and "url" not in clean_cfg:
                raise ValueError(f"{mcp_rel} mcpServers['{srv_name}'] requires either 'command' or 'url'")
            custom_mcp[srv_name] = clean_cfg

    return {
        "overlay_rel": overlay_rel,
        "instruction_sections": instruction_sections,
        "scoped_rules": scoped_rules,
        "custom_skills": custom_skills,
        "agent_overrides": agent_overrides,
        "agent_appends": agent_appends,
        "custom_prompts": custom_prompts,
        "custom_mcp": custom_mcp,
    }


def _format_overlay_section(
    overlay: Dict[str, object],
    mode: str,
    inline_max_bytes: int,
    compose_cmd: str = "python .aief/scripts/compose.py",
) -> str:
    sections: List[Tuple[str, str]] = overlay["instruction_sections"]  # type: ignore[assignment]
    overlay_rel = str(overlay["overlay_rel"])
    scoped = "".join(
        f"\n- Before working on files that match {', '.join(f'`{g}`' for g in globs)}, read `{rel_src}`."
        for rel_src, globs, _ in overlay.get("scoped_rules", [])  # type: ignore[attr-defined]
    )
    if not sections and scoped:
        return f"## Project Custom Instructions (`{overlay_rel}/`)" + scoped
    if not sections:
        return (
            f"## Project Custom Instructions (`{overlay_rel}/`)\n"
            f"- No project-specific instructions added yet. Edit `{overlay_rel}/instructions.md` "
            f"or add `{overlay_rel}/rules/*.md`, then run `{compose_cmd}`."
        )

    if mode == "reference":
        lines = [f"## Project Custom Instructions (`{overlay_rel}/`)"]
        for rel_src, _ in sections:
            lines.append(f"- Read `{rel_src}` before executing project changes.")
        return "\n".join(lines) + scoped

    chunks: List[str] = []
    used = 0
    truncated = False
    for rel_src, content in sections:
        block = f"### Source: `{rel_src}`\n{content}"
        encoded_len = len(block.encode("utf-8"))
        if used + encoded_len > inline_max_bytes:
            remaining = max(0, inline_max_bytes - used)
            if remaining > 120:
                clipped = block.encode("utf-8")[:remaining].decode("utf-8", errors="ignore").rsplit("\n", 1)[0]
                chunks.append(clipped)
            truncated = True
            break
        chunks.append(block)
        used += encoded_len

    header = f"## Project Custom Instructions (Loaded Inline from `{overlay_rel}/`)"
    body = "\n\n".join(chunks)
    if truncated:
        body += f"\n\n*(Inline budget `{inline_max_bytes}` bytes reached; read remaining files directly under `{overlay_rel}/`.)*"
    return f"{header}{scoped}\n\n{body}"


def filter_agent_skills(agent_markdown: str, active_skills: Set[str]) -> str:
    """Keep only the active skills in the required_skills and on_demand_skills of a role file."""

    def _replace(match: re.Match[str]) -> str:
        prefix, inner, suffix = match.group(1), match.group(2), match.group(3)
        items = [part.strip().strip('"').strip("'") for part in inner.split(",") if part.strip()]
        kept = [item for item in items if item in active_skills]
        return f"{prefix}{', '.join(kept)}{suffix}"

    return ROLE_SKILLS_LINE_RE.sub(_replace, agent_markdown)


def _compute_local_digest(root: Path) -> str:
    hasher = hashlib.sha256()
    for pattern in ("core/rules/*.md", "agents/*.md", "workflows/*.md", "skills/registry.json"):
        for path in sorted(root.glob(pattern)):
            rel = path.relative_to(root).as_posix()
            content = path.read_text(encoding="utf-8").replace("\r\n", "\n")
            if rel.startswith("agents/") and rel.endswith(".md"):
                content = re.sub(
                    r"\n+## Project-Specific Rules \([^\n]+\)\n.*\Z",
                    "",
                    content,
                    flags=re.DOTALL,
                ).rstrip() + "\n"
            hasher.update(f"{rel}:{len(content)}\n".encode("utf-8"))
            hasher.update(content.encode("utf-8"))
    return hasher.hexdigest()[:16]


def _translate_tools_for_claude(raw_tools: object) -> str:
    """Translate canonical tool IDs into Claude Code subagent frontmatter tools."""
    mapping = {
        "read_file": "Read, Glob, Grep",
        "write_file": "Write",
        "edit_file": "Edit",
        "run_command": "Bash",
        "search_web": "WebSearch",
        "invoke_subagent": "Agent",
    }
    ignored_meta = {"ask_question", "manage_task", "run_workflow", "swarm"}
    tools = raw_tools if isinstance(raw_tools, list) else []
    ordered: List[str] = []
    for t in tools:
        key = str(t).strip()
        if not key or key in ignored_meta:
            continue
        mapped = mapping.get(key, key)
        for part in [p.strip() for p in mapped.split(",") if p.strip()]:
            if part not in ordered:
                ordered.append(part)
    return ", ".join(ordered) if ordered else "Read, Glob, Grep"


def _translate_tools_for_copilot(raw_tools: object) -> List[str]:
    """Translate canonical tool IDs into GitHub Copilot .agent.md frontmatter tools."""
    mapping = {
        "read_file": ["read", "search"],
        "write_file": ["edit"],
        "edit_file": ["edit"],
        "run_command": ["execute"],
        "search_web": ["web"],
        "invoke_subagent": ["agent"],
    }
    ignored_meta = {"ask_question", "manage_task", "run_workflow", "swarm"}
    tools = raw_tools if isinstance(raw_tools, list) else []
    ordered: List[str] = []
    for t in tools:
        key = str(t).strip()
        if not key or key in ignored_meta:
            continue
        for item in mapping.get(key, [key]):
            if item not in ordered:
                ordered.append(item)
    return ordered or ["read", "search"]


GEMINI_TOOLS: Dict[str, List[str]] = {
    "read_file": ["read_file", "read_many_files", "list_directory", "glob", "grep_search"],
    "write_file": ["write_file"],
    "edit_file": ["replace"],
    "run_command": ["run_shell_command"],
    "search_web": ["google_web_search", "web_fetch"],
}


def _translate_tools_for_gemini(raw_tools: object) -> List[str]:
    """Translate canonical tool IDs into Gemini CLI tools. Gemini subagents cannot start other subagents."""
    ordered: List[str] = []
    for tool in raw_tools if isinstance(raw_tools, list) else []:
        ordered += [name for name in GEMINI_TOOLS.get(str(tool).strip(), []) if name not in ordered]
    return ordered or list(GEMINI_TOOLS["read_file"])


PLATFORM_TITLES: Dict[str, str] = {
    "antigravity": "Antigravity",
    "copilot": "Copilot",
    "claude-code": "Claude Code",
    "codex": "Codex",
    "gemini-cli": "Gemini CLI",
}

# Where each platform reads its agent files.
AGENT_FILE_PATHS: Dict[str, str] = {
    "claude-code": ".claude/agents/{name}.md",
    "copilot": ".github/agents/{name}.agent.md",
    "codex": ".codex/agents/{name}.toml",
    "gemini-cli": ".gemini/agents/{name}.md",
}


def _toml_text(value: str) -> str:
    """Multi-line TOML literal when possible, so that the generated file stays readable."""
    return _toml_str(value) if "'''" in value else f"'''\n{value}'''"


def format_agent_file(
    platform: str, name: str, description: str, body: str, tools: object, skills: Iterable[str] = (), read_only: bool = False
) -> str:
    """Write one agent in the format of the platform."""
    desc = " ".join(description.split()).replace('"', "'")
    body = body.strip() + "\n"
    if platform == "codex":
        # Codex agents inherit tools and sandbox from the session; an agent file cannot restrict them.
        return f"name = {_toml_str(name)}\ndescription = {_toml_str(desc)}\ndeveloper_instructions = {_toml_text(body)}\n"
    head = [f'description: "{desc}"']
    canonical: object = ["read_file"] if read_only else tools
    if platform == "copilot":
        head.append(f"tools: {json.dumps(_translate_tools_for_copilot(canonical))}")
    elif platform == "gemini-cli":
        head = [f"name: {name}", *head, f"tools: {json.dumps(_translate_tools_for_gemini(canonical))}"]
    else:
        head = [f"name: {name}", *head, f"tools: {_translate_tools_for_claude(canonical)}"]
        if read_only:
            head.append("disallowedTools: Write, Edit, Bash")
        if skills:
            head.append(f"skills: [{', '.join(skills)}]")
    return "---\n" + "\n".join(head) + f"\n---\n{body}"


def render_platform_agent_files(
    role_name: str,
    title: str,
    description: str,
    allowed_tools: object,
    phases: object = None,
    fw_prefix: str = "",
    append_rules: str = "",
    required_skills: object = None,
    on_demand_skills: object = None,
    state_rel: str = LEGACY_STATE_REL,
) -> Dict[str, Tuple[str, str]]:
    """Render a canonical role as {platform: (agent name, file content)}.

    Claude Code loads `required_skills` at every start of the subagent, so each role keeps one or two of them.
    """
    append_block = f"\n\nProject-Specific Role Rules ({role_name}):\n{append_rules.strip()}" if append_rules.strip() else ""
    skills, on_demand = (
        [str(s).strip() for s in raw if str(s).strip()] if isinstance(raw, list) else [] for raw in (required_skills, on_demand_skills)
    )
    is_reviewer = role_name == "code-reviewer"
    phases_list = [str(p) for p in phases] if isinstance(phases, list) else []
    phase_note = f" (Phases {', '.join(phases_list)})" if phases_list else ""

    def skill_lines(platform: str) -> str:
        lines = ""
        if skills:
            listed = ", ".join(f"`{s}`" for s in skills)
            lines = (
                "Your `skills` are already loaded: follow them.\n"
                if platform == "claude-code"
                else f"Before editing, read the `SKILL.md` of {listed}.\n"
            )
        if on_demand:
            lines += f"Only if the task needs them, open {', '.join(f'`{s}`' for s in on_demand)}.\n"
        return lines + "Read any other skill named in the task assignment.\n"

    result: Dict[str, Tuple[str, str]] = {}
    for platform in AGENT_FILE_PATHS:
        name = "framework-code-reviewer" if is_reviewer and platform == "claude-code" else role_name
        if is_reviewer:
            desc = "Independent Phase 10 Code Reviewer enforcing spec traceability, ADRs, and the review rubric"
            slop = ""
            if "anti-slop" in skills:
                slop = "Apply `anti-slop` (prose + UI slop rules), already loaded.\n" if platform == "claude-code" else "Read `anti-slop` (prose + UI slop rules).\n"
            body = (
                f"Follow `{fw_prefix}agents/code-reviewer.md` and `{fw_prefix}quality/code-review-rubric.md`.\n"
                f"{slop}"
                f"Read the changes from `{state_rel}/review/changes.diff`, prepared by the calling agent; open source files only where the diff is not enough.\n"
                "Do not modify any file. Return the verdict and the findings as your final message."
            )
        else:
            desc = str(description or title or role_name)
            body = (
                f"Act as `{role_name}`{phase_note} per `{fw_prefix}agents/{role_name}.md` and `{fw_prefix}core/rules/engineering-principles.md`.\n"
                f"{skill_lines(platform)}"
                "Execute strictly within assigned task scope, spec acceptance criteria, and disjoint file ownership."
            )
        result[platform] = (name, format_agent_file(platform, name, desc, body + append_block, allowed_tools, skills, is_reviewer))
    return result


def _active_gates(disabled_gates: Set[str], profile: str = "full") -> List[str]:
    return [g for g in VALID_GATES if g in PROFILE_GATES[profile] and g not in disabled_gates]


def _active_stage_lines(disabled_phases: Set[int], fw_prefix: str = "", profile: str = "full") -> List[Tuple[str, str]]:
    stages = [
        ((1, 2, 3), "Stage 1 (Phases 1-3)", f"{fw_prefix}workflows/01-discovery-and-grill-me.md"),
        ((4, 5), "Stage 2 (Phases 4-5)", f"{fw_prefix}workflows/02-specification-and-adr.md"),
        ((6, 7, 8), "Stage 3 (Phases 6-8)", f"{fw_prefix}workflows/03-planning-and-decomposition.md"),
        ((9,), "Stage 4 (Phase 9)", f"{fw_prefix}workflows/04-tdd-and-implementation.md"),
        ((10, 11, 12), "Stage 5 (Phases 10-12)", f"{fw_prefix}workflows/05-review-qa-and-security.md"),
        ((13, 14, 15), "Stage 6 (Phases 13-15)", f"{fw_prefix}workflows/06-release-and-retrospective.md"),
    ]
    out: List[Tuple[str, str]] = []
    for phase_nums, label, rel_path in stages:
        remaining = [p for p in phase_nums if p in PROFILE_PHASES[profile] and p not in disabled_phases]
        if remaining:
            out.append((f"{label} [active: {','.join(str(p) for p in remaining)}]", rel_path))
    return out


TESTS_RULE = (
    "- **Tests:** Read `tdd-cycle` before changing logic. Write the failing test first for logic, contracts between modules, and bugs. "
    "Interface logic counts too: URL and state handling, saved data, validation. No tests for layout, style, or markup: check those in the browser. Extend an existing test file before creating a new one."
)


def profile_rule(profile: str, link: str, spec: bool = True) -> str:
    """One-line process for the configured profile."""
    steps = {
        "hotfix": "reproduce the bug, write one regression test, fix it, run the final checks. No spec documents, implementation subagents, or handoffs",
        "standard": (
            ("one short spec with its plan, approved together; " if spec else "")
            + "implementation; one review; final checks. A small change (look or text, or one behavior in up to about 100 lines without tests; two behaviors are never small) skips the spec: code, a test if it has logic, final checks"
        ),
        "full": "every active phase, with its gates and handoffs",
    }[profile]
    return f"- **Workflow Profile `{profile}` ({link}):** {steps[0].upper()}{steps[1:]}. Risk areas: {RISK_AREAS}."


def visual_spike_rule(link: str) -> str:
    return (
        f"- **Visual Spike ({link}):** For a new or redesigned UI, first ask the visual brief and propose three different directions; "
        "then build one representative screen of the chosen one with fake data, alone and without tests, "
        "and show desktop and mobile screenshots. Nothing else starts until the user approves it at `Gate-Design`. Small UI changes skip this."
    )


DESIGN_RULE = (
    "- **UI Changes:** If `DESIGN.md` exists in the project root, read it before any UI change and follow it. If not, use the colors, type, spacing, and components the interface already has. Ask the user before departing from them."
)


def review_rule(profile: str, diff_cmd: str, rubric: str) -> str:
    when = {
        "hotfix": "Only if the change touches a risk area",
        "standard": "None for a small change outside the risk areas. Otherwise once",
        "full": "Once per milestone",
    }[profile]
    return (
        f"- **Independent Code Review:** {when}, as soon as the code works: run `{diff_cmd}` and pass the file it writes and the user's request to a read-only `code-reviewer` subagent "
        f"with {rubric}. Quick review; deep only for a larger change in a risk area. Meanwhile, check the UI in the browser, then fix what both found in one round. "
        "Only for serious findings in a risk area, one second look at the fixes. Report its verdict, or why there was no review."
    )


def final_checks_rule(profile: str) -> str:
    separate = "" if profile == "full" else "No separate `qa-engineer` or `security-engineer`. "
    return (
        "- **Final Checks:** While working, run only the tests involved; run the full suite, build, and validation once, after the fixes. "
        f"{separate}Unless the user asks, do not break the code on purpose to test the tests and do not build simulators. "
        "If a check hangs or fails for a reason unrelated to the change, stop it, tell the user it did not pass, and go on."
    )


def delegation_rule(role_path: str, skills: List[str]) -> str:
    skills_clause = f" ({', '.join(skills)})" if skills else ""
    return (
        "- **Delegation:** Work in one session by default. Delegate implementation only when the parts are independent "
        "(separate files, shared contracts already fixed) and each is large enough to repay a subagent that starts from zero; "
        "the number of files alone is not a reason. "
        f"Give each subagent its files and `{role_path}`: it reads the role's `required_skills`{skills_clause} BEFORE editing. "
        "Name another stack or UI skill only if its task needs it. Report each verdict."
    )


def subagent_line(platform: str, fw_prefix: str = "", review: bool = True, delegation: bool = True) -> str:
    """How one platform starts the subagents of the rules above. Each platform reads only its own line."""
    if not (review or delegation):
        return ""
    reviewer = "framework-code-reviewer" if platform == "claude-code" else "code-reviewer"
    name = "<role>" if delegation else reviewer
    path = AGENT_FILE_PATHS.get(platform, f"{fw_prefix}agents/{{name}}.md").format(name=name)
    text = {
        "antigravity": f"`invoke_subagent` with `TypeName=\"self\"` (`\"research\"` for read-only work), told to read `{path}` (`code-reviewer` for the review). Report its `conversationId` and verdict",
        "claude-code": f"the `Agent` tool; roles are in `{path}`",
        "copilot": f"`runSubagent`; roles are in `{path}`",
        "codex": f"`spawn_agent`; roles are in `{path}`",
        "gemini-cli": f"`@{name}`; roles are in `{path}`",
    }[platform]
    if review and delegation and platform in {"claude-code", "copilot"}:
        text += f" (review: `{path.replace(name, reviewer)}`)"
    return f"- **Subagents on {PLATFORM_TITLES[platform]}:** {text}."


GRAPHIFY_RULE = (
    "- **Graphify First:** If `graphify-out/graph.json` exists, run `graphify query \"<question>\"` before broad searches; the command is enough, "
    "no need to open the `graphify` skill. If it is missing or blocked, use normal search. "
    "Never read `graph.json` or the whole `GRAPH_REPORT.md`: they cost up to a million tokens."
)


def _render_inline_rules_bullets(
    profile: str,
    disabled: Dict[str, object],
    prefix_rel: str = ".",
    fw_prefix: str = "",
    config_rel: str = ISOLATED_CONFIG_REL,
    state_rel: str = ISOLATED_STATE_REL,
    validate_cmd: str = "python .aief/scripts/validate.py --mode consumer",
    active_skill_names: Set[str] | None = None,
    subagent_platforms: Iterable[str] = (),
    cfg: Dict[str, object] | None = None,
    compose_cmd: str = "python .aief/scripts/compose.py",
) -> List[str]:
    disabled_mechs: Set[str] = disabled["mechanisms"]  # type: ignore[assignment]
    disabled_phases: Set[int] = disabled["phases"]  # type: ignore[assignment]
    disabled_gates: Set[str] = disabled["gates"]  # type: ignore[assignment]
    disabled_agents: Set[str] = disabled.get("agents", set())  # type: ignore[assignment]
    fw_link_base = f"{prefix_rel}/{fw_prefix.rstrip('/')}" if fw_prefix else prefix_rel
    skills_set = active_skill_names or set()
    spec_enabled = 2 not in disabled_phases and 3 not in disabled_phases
    tdd_enabled = "tdd" not in disabled_mechs and 9 not in disabled_phases
    bullets = [
        profile_rule(
            profile,
            link=f"[`{fw_prefix}core/rules/workflow-profiles.md`]({fw_link_base}/core/rules/workflow-profiles.md)",
            spec=spec_enabled,
        ),
        _language_bullet(cfg or {}, config_rel, compose_cmd),
    ]
    if spec_enabled and profile == "full":
        bullets.append(
            f"- **Spec First ([`{fw_prefix}core/rules/engineering-principles.md`]({fw_link_base}/core/rules/engineering-principles.md)):** "
            "Clarify edge cases and lock testable acceptance criteria before production code."
        )
    if "Gate-Design" in _active_gates(disabled_gates, profile):
        bullets.append(visual_spike_rule(f"[`{fw_prefix}workflows/visual-spike.md`]({fw_link_base}/workflows/visual-spike.md)"))
    bullets.append(DESIGN_RULE)
    if tdd_enabled:
        bullets.append(TESTS_RULE)
    else:
        bullets.append(f"- **TDD Requirement:** Disabled by `{config_rel}` (`disabled.mechanisms: tdd`).")

    if "graphify" not in disabled_mechs:
        bullets.append(GRAPHIFY_RULE)

    if "rtk-cli" in skills_set:
        bullets.append(
            "- **CLI Token Optimization (`rtk-cli`):** When `rtk` is available, prefix repetitive `git`, `npm`, `test`, and directory commands with `rtk`."
        )

    if "handoffs" in disabled_mechs:
        bullets.append(f"- **Filesystem Handoffs:** Disabled by `{config_rel}` (`disabled.mechanisms: handoffs`).")
    elif profile != "hotfix":
        when = "At the end of each phase" if profile == "full" else "Only when another agent or session continues the work"
        bullets.append(
            f"- **Filesystem Handoffs ([`{fw_prefix}core/rules/context-handoff-protocol.md`]({fw_link_base}/core/rules/context-handoff-protocol.md)):** "
            f"{when}, run `python {fw_prefix}scripts/handoff.py` (`--help` lists the options): it writes "
            f"`{state_rel}/handoffs/phase-<NN>-handoff.json` with real file hashes and updates `{state_rel}/manifest.json`. "
            "Never write these files by hand. Whoever receives the work runs it with `--check` first."
        )

    review_enabled = (
        ("code-review" not in disabled_mechs)
        and (10 not in disabled_phases)
        and ("code-reviewer" not in disabled_agents)
    )
    delegation_enabled = "delegation" not in disabled_mechs and profile != "hotfix"

    anti_slop_active = "anti-slop" in skills_set
    if review_enabled:
        bullets.append(
            review_rule(
                profile,
                diff_cmd=f"python {fw_prefix}scripts/review_diff.py",
                rubric=f"`{fw_prefix}quality/code-review-rubric.md`" + (" and `anti-slop`" if anti_slop_active else ""),
            )
        )
    else:
        bullets.append(f"- **Independent Code Review:** Disabled by `{config_rel}` (`code-review` / Phase 10 / `code-reviewer`).")
    bullets.append(final_checks_rule(profile))

    if delegation_enabled:
        active_prop_skills = [
            f"`{s}`"
            for s, active in (("tdd-cycle", tdd_enabled and "tdd-cycle" in skills_set), ("anti-slop", anti_slop_active))
            if active
        ]
        bullets.append(
            delegation_rule(
                role_path=f"{fw_prefix}agents/<role>.md",
                skills=active_prop_skills,
            )
        )
    elif profile == "hotfix":
        bullets.append("- **Delegation:** None in this profile. Work in one session, without implementation subagents.")
    else:
        bullets.append(
            f"- **Delegation:** Disabled by `{config_rel}` (`disabled.mechanisms: delegation`). Work in one session, without implementation subagents."
        )

    for plat in subagent_platforms:
        line = subagent_line(plat, fw_prefix, review_enabled, delegation_enabled)
        if line:
            bullets.append(line)

    active_gates = _active_gates(disabled_gates, profile)
    gates_str = ", ".join(f"`{g}`" for g in active_gates) if active_gates else f"None (explicitly disabled in `{config_rel}`)"
    bullets.append(
        f"- **Active Approval Gates ([`{fw_prefix}core/rules/human-approval-gates.md`]({fw_link_base}/core/rules/human-approval-gates.md)):** {gates_str}."
    )
    bullets.append(
        f"- **Security Guardrails ([`{fw_prefix}core/rules/security-guardrails.md`]({fw_link_base}/core/rules/security-guardrails.md)):** "
        f"Never commit or echo secrets/tokens/keys; run `{validate_cmd}` before finishing."
        + ("" if "hooks" in disabled_mechs else " When the `AIEF guard` hook stops a command, do not work around it: explain it to the user.")
    )
    return bullets


def _resolve_skill_source_dir(
    skill_entry: Dict[str, object],
    assets_root: Path,
    target_dir: Path,
    canon_source_rel: str,
    proj_roots: List[str],
    external_source_root: Path | None = None,
) -> Path:
    """Resolve canonical or projected skill directory without duplicating skills inside .aief/skills/."""
    candidate = assets_root / Path(canon_source_rel)
    if candidate.is_file():
        return candidate.parent

    if external_source_root is not None:
        ext_cand = external_source_root / Path(canon_source_rel)
        if ext_cand.is_file():
            return ext_cand.parent

    env_fw = os.environ.get("AIEF_FRAMEWORK_ROOT", "").strip()
    if env_fw:
        env_cand = Path(env_fw) / Path(canon_source_rel)
        if env_cand.is_file():
            return env_cand.parent

    if (SCRIPT_DIR.parent / "skills" / "core").is_dir():
        repo_cand = SCRIPT_DIR.parent / Path(canon_source_rel)
        if repo_cand.is_file():
            return repo_cand.parent

    skill_name = str(skill_entry.get("name", ""))
    cur_rel = str(skill_entry.get("path", "")).replace("\\", "/")
    if cur_rel:
        cur_path = target_dir / Path(cur_rel)
        if cur_path.is_file():
            return cur_path.parent
    for proot in proj_roots:
        proj_cand = target_dir / Path(proot) / skill_name / "SKILL.md"
        if proj_cand.is_file():
            return proj_cand.parent

    cache_root = Path.home() / ".cache" / "aief"
    if cache_root.is_dir():
        for bundle_dir in sorted(cache_root.iterdir(), reverse=True):
            if bundle_dir.is_dir() and not bundle_dir.name.startswith(".tmp-"):
                cache_cand = bundle_dir / Path(canon_source_rel)
                if cache_cand.is_file():
                    return cache_cand.parent

    raise FileNotFoundError(
        f"Skill directory missing for '{skill_name}' ({canon_source_rel}); "
        "run 'aief compose .' or 'aief update .' to restore disabled skills from bundle cache."
    )


@dataclass(frozen=True)
class ComposeContext:
    """Settings shared by the functions that render a consumer project."""

    layout: Dict[str, str]
    platforms: List[str]
    profile: str
    cfg: Dict[str, object]
    overlay: Dict[str, object]
    disabled: Dict[str, object]
    customizations: Dict[str, object]
    digest: str
    state_rel: str
    active_skills: Set[str]
    root_to_platforms: Dict[str, List[str]]
    primary_proj_root: str

    @property
    def fw_prefix(self) -> str:
        return self.layout["fw_prefix"]

    @property
    def is_isolated(self) -> bool:
        return self.layout["mode"] == "isolated"

    @property
    def overlay_rel(self) -> str:
        return str(self.customizations["overlayDir"])

    @property
    def custom_skills(self) -> Dict[str, Dict[str, object]]:
        return self.overlay["custom_skills"]  # type: ignore[return-value]

    @property
    def custom_prompts(self) -> Dict[str, Dict[str, object]]:
        return dict(self.overlay.get("custom_prompts") or {})  # type: ignore[call-overload]

    @property
    def custom_mcp(self) -> Dict[str, Dict[str, object]]:
        return dict(self.overlay.get("custom_mcp") or {})  # type: ignore[call-overload]

    def is_disabled(self, kind: str, value: object) -> bool:
        return value in self.disabled[kind]  # type: ignore[operator]

    @property
    def review_enabled(self) -> bool:
        return not (
            self.is_disabled("mechanisms", "code-review") or self.is_disabled("phases", 10) or self.is_disabled("agents", "code-reviewer")
        )


def _select_framework_skills(
    full_reg: Dict[str, object],
    allowed_prefixes: List[str],
    fw_prefix: str,
    is_isolated: bool,
    primary_proj_root: str,
    disabled_skills: Set[str],
    custom_skills_map: Dict[str, Dict[str, object]],
) -> Tuple[List[Dict[str, object]], List[Dict[str, object]]]:
    """Return the skills of the selected packs, and those among them that are enabled."""
    registry_skills: List[Dict[str, object]] = []
    active_framework_skills: List[Dict[str, object]] = []

    for skill in full_reg.get("skills", []):
        raw_src_path = str(skill.get("source_path") or skill.get("path") or "").replace("\\", "/")
        canon_rel = (
            raw_src_path[len(fw_prefix) :]
            if (fw_prefix and raw_src_path.startswith(fw_prefix))
            else raw_src_path
        )
        if not any(canon_rel.startswith(pref) for pref in allowed_prefixes):
            continue
        skill_copy = dict(skill)
        sname = str(skill_copy["name"])
        skill_copy["source_path"] = canon_rel
        if is_isolated:
            skill_copy["path"] = f"{primary_proj_root}/{sname}/SKILL.md"
            skill_copy["upstream_preserved_path"] = None
        else:
            skill_copy["path"] = canon_rel
        is_enabled = (sname not in disabled_skills) and (sname not in custom_skills_map)
        if not is_enabled:
            skill_copy["enabled"] = False
        else:
            skill_copy.pop("enabled", None)
            active_framework_skills.append(skill_copy)
        registry_skills.append(skill_copy)
    return registry_skills, active_framework_skills


def _compose_agent_roles(
    assets_root: Path, overlay: Dict[str, object], disabled_agents: Set[str], active_skill_names: Set[str], fw_prefix: str, state_rel: str
) -> Tuple[List[Dict[str, object]], Dict[str, bytes], List[Dict[str, object]]]:
    """Return the active roles, the role files to write, and the roles that exist only in the project overlay."""
    agent_overrides: Dict[str, Dict[str, object]] = overlay["agent_overrides"]  # type: ignore[assignment]
    agent_appends: Dict[str, str] = overlay["agent_appends"]  # type: ignore[assignment]

    composed_agents_meta: List[Dict[str, object]] = []
    composed_agent_files: Dict[str, bytes] = {}
    canonical_agent_names: Set[str] = set()

    for agent_path in sorted((assets_root / "agents").glob("*.md")):
        raw_text = agent_path.read_text(encoding="utf-8").replace("\r\n", "\n")
        meta, _ = parse_simple_frontmatter(raw_text)
        name = str(meta.get("name") or agent_path.stem)
        canonical_agent_names.add(name)
        is_disabled = name in disabled_agents
        if name in agent_overrides:
            ov = agent_overrides[name]
            if not is_disabled:
                composed_agents_meta.append(
                    {
                        "name": name,
                        "title": ov["title"],
                        "phases": ov["phases"],
                        "path": ov["rel_path"],
                        "source_type": "custom_override",
                        "meta": ov,
                    }
                )
            composed_agent_files[f"{fw_prefix}agents/{agent_path.name}"] = str(ov["raw_text"]).rstrip() + "\n"
            continue

        append_pattern = re.compile(rf"\n+## Project-Specific Rules \({re.escape(name)}\)\n.*\Z", re.DOTALL)
        base_text = append_pattern.sub("", raw_text).rstrip()
        filtered_text = filter_agent_skills(base_text, active_skill_names) + "\n"
        if name in agent_appends:
            filtered_text = filtered_text.rstrip() + f"\n\n## Project-Specific Rules ({name})\n{agent_appends[name]}\n"
        if not is_disabled:
            composed_agents_meta.append(
                {
                    "name": name,
                    "title": meta.get("title", name),
                    "phases": meta.get("phases", []),
                    "path": f"{fw_prefix}agents/{agent_path.name}",
                    "source_type": "framework",
                    "meta": meta,
                }
            )
        composed_agent_files[f"{fw_prefix}agents/{agent_path.name}"] = filtered_text.encode("utf-8")

    # Convert byte entries to bytes uniformly and rewrite consumer state/asset refs
    for key, val in list(composed_agent_files.items()):
        text_val = val.decode("utf-8") if isinstance(val, bytes) else str(val)
        if fw_prefix or state_rel != LEGACY_STATE_REL:
            text_val = rewrite_consumer_state_and_asset_refs(text_val, state_rel=state_rel, fw_prefix=fw_prefix)
        composed_agent_files[key] = text_val.encode("utf-8")

    # Add purely custom agents from overlay
    pure_custom_agents: List[Dict[str, object]] = []
    for role_name, ov in sorted(agent_overrides.items()):
        if role_name not in canonical_agent_names and role_name not in disabled_agents:
            pure_custom_agents.append(ov)
            composed_agents_meta.append(
                {
                    "name": role_name,
                    "title": ov["title"],
                    "phases": ov["phases"],
                    "path": ov["rel_path"],
                    "source_type": "custom",
                    "meta": ov,
                }
            )
    return composed_agents_meta, composed_agent_files, pure_custom_agents


def _render_rules(ctx: ComposeContext, subagent_platforms: Iterable[str]) -> str:
    """Rule bullets of one instruction file, with the subagent commands of the platforms that read it."""
    return "\n".join(
        _render_inline_rules_bullets(
            ctx.profile,
            ctx.disabled,
            fw_prefix=ctx.fw_prefix,
            config_rel=ctx.layout["config_rel"],
            state_rel=ctx.state_rel,
            validate_cmd=ctx.layout["validate_cmd"],
            active_skill_names=ctx.active_skills,
            subagent_platforms=subagent_platforms,
            cfg=ctx.cfg,
            compose_cmd=ctx.layout["compose_cmd"],
        )
    )


def _render_agents_md(
    ctx: ComposeContext, composed_agents_meta: List[Dict[str, object]], active_framework_skills: List[Dict[str, object]]
) -> Tuple[str, str]:
    """Return AGENTS.md and the section with the project's own instructions.

    Every platform except Claude Code reads AGENTS.md, so it holds the common rules. Codex has no other file:
    its subagent command is here, while the other platforms have theirs in their own file.
    """
    fw_prefix, config_rel, overlay, disabled = ctx.fw_prefix, ctx.layout["config_rel"], ctx.overlay, ctx.disabled
    compose_cmd, platforms, profile, resolved_digest = ctx.layout["compose_cmd"], ctx.platforms, ctx.profile, ctx.digest
    custom_skills_map, customizations, root_to_platforms = ctx.custom_skills, ctx.customizations, ctx.root_to_platforms
    disabled_skills: Set[str] = disabled["skills"]  # type: ignore[assignment]
    disabled_phases: Set[int] = disabled["phases"]  # type: ignore[assignment]
    agents_table_lines = ["| Role | Title | Phases |", "| :--- | :--- | :--- |"]
    for a in composed_agents_meta:
        p_val = a["phases"]
        p_str = ", ".join(str(x) for x in p_val) if isinstance(p_val, list) else str(p_val)
        own_file = "" if a["source_type"] == "framework" else f" ([`{a['path']}`](./{a['path']}))"
        agents_table_lines.append(f"| `{a['name']}` | {a['title']}{own_file} | {p_str} |")
    agents_table = "\n".join(agents_table_lines)

    names_by_pack: Dict[str, List[str]] = {}
    for sk in active_framework_skills:
        names_by_pack.setdefault(str(sk["source_path"]).split("/")[-3], []).append(f"`{sk['name']}`")
    skills_list = [f"- **{pack}:** {', '.join(names)}" for pack, names in names_by_pack.items()]
    for cname in sorted(set(custom_skills_map) - disabled_skills):
        rel_sk = f"{custom_skills_map[cname]['rel_dir']}/SKILL.md"
        skills_list.append(f"- **project:** `{cname}` ([`{rel_sk}`](./{rel_sk}))")
    skills_md = "\n".join(skills_list)
    skills_where = f"`{ctx.primary_proj_root}/<name>/SKILL.md`" if ctx.is_isolated else f"the paths in `{fw_prefix}skills/registry.json`"

    inj_mode = str(customizations["promptInjectionMode"])
    max_bytes = int(customizations["inlineMaxBytes"])
    overlay_rel_eff = str(customizations["overlayDir"])
    overlay_section = _format_overlay_section(overlay, inj_mode, max_bytes, compose_cmd=compose_cmd)
    stage_lines = _active_stage_lines(disabled_phases, fw_prefix=fw_prefix, profile=profile)
    stages_md = "\n".join(f"- **{lbl}:** [`{p}`](./{p})" for lbl, p in stage_lines) or f"- *All workflow stages disabled in `{config_rel}`.*"

    custom_prompts_map: Dict[str, Dict[str, object]] = dict(overlay.get("custom_prompts") or {})  # type: ignore[arg-type]
    custom_mcp_map: Dict[str, Dict[str, object]] = dict(overlay.get("custom_mcp") or {})  # type: ignore[arg-type]

    custom_extras_parts: List[str] = []
    if custom_prompts_map:
        prompt_rows = [
            "| Prompt Slug | Description | Source |",
            "| :--- | :--- | :--- |",
        ]
        for slug in sorted(custom_prompts_map.keys()):
            pr = custom_prompts_map[slug]
            prompt_rows.append(f"| `/{slug}` | {pr['description']} | [`{pr['rel_path']}`](./{pr['rel_path']}) |")
        custom_extras_parts.append(f"## Custom Prompts (`{overlay_rel_eff}/prompts/`)\n" + "\n".join(prompt_rows))
    if custom_mcp_map:
        mcp_list = ", ".join(f"`{k}`" for k in sorted(custom_mcp_map.keys()))
        custom_extras_parts.append(
            f"## Custom MCP Servers (`{overlay_rel_eff}/mcp.json`)\n"
            f"- Active MCP servers: {mcp_list} (already in the settings of each platform)."
        )
    custom_extras_md = ("\n\n" + "\n\n".join(custom_extras_parts)) if custom_extras_parts else ""

    root_rules = _render_rules(ctx, ["codex"] if "codex" in platforms else [])
    readers = [p for p in platforms if p != "claude-code"] or ["claude-code"]
    generated_dirs = [f"`{'.claude/skills' if readers == ['claude-code'] else '.agents/skills'}/`"]
    generated_dirs += [f"`{posixpath.dirname(AGENT_FILE_PATHS[p])}/`" for p in readers if p in AGENT_FILE_PATHS]
    agents_md_text = (
        f"<!-- AUTO-GENERATED CONSUMER ADAPTER | Canonical Digest: {resolved_digest} -->\n"
        "# AI Engineering Framework — Universal Agent Instructions (`AGENTS.md`)\n\n"
        "This repository is governed by the **AI Engineering Framework** and project-specific rules.\n"
        "Follow these active instructions automatically without requiring per-turn file reminders.\n\n"
        "## 1. Active Engineering Rules & Gates\n"
        f"{root_rules}\n"
        f"- **Project Customizations:** Put them in `{overlay_rel_eff}/`: `rules/*.md`, `skills/<name>/SKILL.md`, `agents/`, `prompts/*.md`, `mcp.json`. "
        f"Never edit the generated files in {', '.join(generated_dirs)}. After a change there or in `{config_rel}`, "
        f"run `{compose_cmd}`: it regenerates and validates.\n\n"
        f"{overlay_section}{custom_extras_md}\n\n"
        f"## 2. Active Stage Runbooks (`{fw_prefix}workflows/`)\n"
        f"{stages_md}\n\n"
        "## 3. Active Agent Roles\n"
        f"Full text of a role: `{fw_prefix}agents/<role>.md`.\n\n"
        f"{agents_table}\n\n"
        "## 4. Active Skills\n"
        f"Full text: {skills_where}. Open one only when the task needs it. "
        f"Never edit or recreate official skills; their links are under `upstream` in `{fw_prefix}skills/registry.json`.\n\n"
        f"{skills_md}\n\n"
        "## 5. Consumer Command\n"
        "```bash\n"
        f"{compose_cmd}   # Re-compose inline instructions + validate consumer workspace in one command\n"
        "```\n"
    )

    excess = len(agents_md_text.encode("utf-8")) - CODEX_DOC_MAX_BYTES
    if "codex" in platforms and excess > 0 and overlay_section in agents_md_text:
        room = len(overlay_section.encode("utf-8")) - excess - 512  # 512: section title and the note on what is left out
        fitted = _format_overlay_section(overlay, inj_mode if room > 1024 else "reference", max(room, 0), compose_cmd=compose_cmd)
        agents_md_text = agents_md_text.replace(overlay_section, fitted, 1)
    return agents_md_text, overlay_section


def _antigravity_skill_entries(ctx: ComposeContext, active_framework_skills: List[Dict[str, object]]) -> List[Dict[str, str]]:
    """Folders listed in .agents/skills.json."""
    fw_prefix, is_isolated, custom_skills_map = ctx.fw_prefix, ctx.is_isolated, ctx.custom_skills
    disabled_skills: Set[str] = ctx.disabled["skills"]  # type: ignore[assignment]
    sorted_proj_roots = sorted(ctx.root_to_platforms)
    agy_entries: List[Dict[str, str]] = []
    seen_agy_dirs: Set[str] = set()
    if is_isolated:
        if (active_framework_skills or any(c not in disabled_skills for c in custom_skills_map)) and ".agents/skills" in sorted_proj_roots:
            agy_entries.append({"path": ".agents/skills"})
            seen_agy_dirs.add(".agents/skills")
    else:
        for sk in active_framework_skills:
            raw_sk = str(sk["path"]).replace("\\", "/")
            canon_sk = raw_sk[len(fw_prefix) :] if (fw_prefix and raw_sk.startswith(fw_prefix)) else raw_sk
            p_dir = posixpath.dirname(posixpath.dirname(canon_sk))
            mapped_dir = f"{fw_prefix}{p_dir}" if p_dir else ""
            if mapped_dir and mapped_dir not in seen_agy_dirs:
                seen_agy_dirs.add(mapped_dir)
                agy_entries.append({"path": mapped_dir})
        for cname in sorted(custom_skills_map.keys()):
            if cname not in disabled_skills and ".agents/skills" not in seen_agy_dirs:
                seen_agy_dirs.add(".agents/skills")
                agy_entries.append({"path": ".agents/skills"})
                break
    return agy_entries


def _render_platform_files(
    ctx: ComposeContext, agents_md_text: str, overlay_section: str, agy_entries: List[Dict[str, str]], hook_files: Dict[str, Dict[str, object]]
) -> Dict[str, str]:
    """Render the instruction, settings, and command files of every platform."""
    fw_prefix, config_rel, state_rel, disabled = ctx.fw_prefix, ctx.layout["config_rel"], ctx.state_rel, ctx.disabled
    compose_cmd, validate_cmd, agy_skills_rel = ctx.layout["compose_cmd"], ctx.layout["validate_cmd"], ctx.layout["agy_skills_rel"]
    resolved_digest, overlay_rel_eff, custom_mcp_map, profile = ctx.digest, ctx.overlay_rel, ctx.custom_mcp, ctx.profile
    disabled_mechs: Set[str] = disabled["mechanisms"]  # type: ignore[assignment]
    fw_rel_from_two = f"../../{fw_prefix.rstrip('/')}" if fw_prefix else "../.."
    compose_cmd_script = f"{fw_prefix}scripts/compose.py"
    validate_cmd_script = f"{fw_prefix}scripts/validate.py"

    delegation = not ctx.is_disabled("mechanisms", "delegation") and profile != "hotfix"
    reviewer_off = "" if ctx.review_enabled else f"- **Independent Code Review:** Disabled (`code-reviewer` disabled by `{config_rel}`).\n"

    def subagents(plat: str) -> str:
        line = subagent_line(plat, fw_prefix, ctx.review_enabled, delegation)
        return reviewer_off + (f"{line}\n" if line else "")

    gemini_notes = ""
    if "antigravity" in ctx.platforms:
        gemini_notes += (
            "- **Google Antigravity:** Rules in `.agents/rules/`, skills in `.agents/skills/`; "
            "delegate isolated research to `research` and UI checks to `browser` (`Model=\"flash\"`).\n"
        )
    if "gemini-cli" in ctx.platforms:
        gemini_notes += "- **Gemini CLI:** Stage commands in `.gemini/commands/workflow.toml`, skills in `.agents/skills/`.\n" + subagents("gemini-cli")

    # Build platform-specific entry files without duplicating AGENTS.md inline body on Antigravity/Gemini/Copilot
    platform_files: Dict[str, str] = {
        "AGENTS.md": agents_md_text,
        ".agents/skills.json": json.dumps({"entries": agy_entries}, indent=2) + "\n",
        agy_skills_rel: json.dumps({"entries": agy_entries}, indent=2) + "\n",
        "CLAUDE.md": (
            f"<!-- AUTO-GENERATED CONSUMER ADAPTER (AI Engineering Framework) | Canonical Digest: {resolved_digest} -->\n"
            "# Claude Code Instructions (`CLAUDE.md`)\n\n"
            "Apply all active framework and project rules automatically at session start.\n\n"
            "## Active Rules & Gates\n"
            f"{_render_rules(ctx, ['claude-code'])}\n\n"
            f"{overlay_section}\n\n"
            "## Claude Code Workspace Layout\n"
            "- **Skills, subagents, commands, rules for some files:** `.claude/skills/`, `.claude/agents/`, `.claude/commands/`, `.claude/rules/`. They load by themselves: never edit them.\n"
            "- **Index of stages, roles, and skills:** [`AGENTS.md`](./AGENTS.md), only when you need it\n"
            f"- **Project Customizations:** Rules, skills, agents, prompts, and MCP servers go in `{overlay_rel_eff}/`. After a change there or in `{config_rel}`, run `{compose_cmd}`: it regenerates and validates.\n"
        ),
        "GEMINI.md": (
            f"<!-- AUTO-GENERATED CONSUMER ADAPTER (AI Engineering Framework) | Canonical Digest: {resolved_digest} -->\n"
            "# Google Antigravity & Gemini CLI Instructions (`GEMINI.md`)\n\n"
            "Follow [`AGENTS.md`](./AGENTS.md) for all active framework rules, gates, stage runbooks, and project customizations.\n\n"
            "## Platform Integration Notes\n"
            f"{gemini_notes}"
            f"- **Auto-Sync Rule:** Add project customizations under `{overlay_rel_eff}/` (never edit `.agents/skills/` directly); run `{compose_cmd}` automatically after editing `{overlay_rel_eff}/` or `{config_rel}`.\n"
        ),
        ".github/copilot-instructions.md": (
            f"<!-- AUTO-GENERATED CONSUMER ADAPTER (AI Engineering Framework) | Canonical Digest: {resolved_digest} -->\n"
            "# GitHub Copilot Workspace Instructions\n\n"
            "Follow [`AGENTS.md`](../AGENTS.md) for all active framework rules, gates, stage runbooks, and project customizations.\n\n"
            f"{subagents('copilot')}"
            f"- **Customizations & Compose:** Add project rules/skills/agents/prompts/MCP under `{overlay_rel_eff}/` (never edit `.agents/skills/` or `.github/agents/` directly); run `{compose_cmd}` after editing `{overlay_rel_eff}/` or `{config_rel}` (or `{validate_cmd}`).\n"
        ),
        ".github/instructions/framework.instructions.md": (
            "---\n"
            'applyTo: "**/*"\n'
            'description: "AI Engineering Framework active rules and project customizations for GitHub Copilot"\n'
            "---\n"
            f"<!-- AUTO-GENERATED CONSUMER ADAPTER (AI Engineering Framework) | Canonical Digest: {resolved_digest} -->\n"
            f"Follow [`AGENTS.md`](../../AGENTS.md), [`{fw_prefix}core/rules/engineering-principles.md`]({fw_rel_from_two}/core/rules/engineering-principles.md), "
            f"and [`{fw_prefix}core/rules/security-guardrails.md`]({fw_rel_from_two}/core/rules/security-guardrails.md).\n"
        ),
        ".agents/rules/framework-core.md": (
            "---\n"
            "trigger: always_on\n"
            "---\n"
            f"<!-- AUTO-GENERATED CONSUMER ADAPTER (AI Engineering Framework) | Canonical Digest: {resolved_digest} -->\n"
            "# Antigravity Workspace Rule — AI Engineering Framework\n\n"
            f"Follow [`AGENTS.md`](../../AGENTS.md) and [`{fw_prefix}core/rules/engineering-principles.md`]({fw_rel_from_two}/core/rules/engineering-principles.md).\n"
            f"- Run `{compose_cmd}` after editing `{overlay_rel_eff}/` or `{config_rel}`.\n"
            f"{subagents('antigravity')}"
            f"- Run `{validate_cmd}` before finishing implementation or release steps.\n"
        ),
        ".claude/settings.json": json.dumps(
            {
                "permissions": {
                    "allow": [
                        f"Bash(python {validate_cmd_script}*)",
                        f"Bash(python {compose_cmd_script}*)",
                        f"Bash(python {fw_prefix}scripts/review_diff.py*)",
                        f"Bash(python {fw_prefix}scripts/handoff.py*)",
                        "Bash(graphify *)",
                    ],
                    "deny": [
                        "Bash(git push --force*)",
                        "Bash(rm -rf /*)",
                    ],
                },
                **({"hooks": hook_files["claude-code"]} if hook_files else {}),
            },
            indent=2,
        )
        + "\n",
        ".claude/commands/validate-framework.md": (
            "---\n"
            'description: "Run AI Engineering Framework consumer workspace validation"\n'
            "---\n"
            f"Execute `{validate_cmd}`. Report the exact exit code and validation results.\n"
        ),
        ".gemini/commands/workflow.toml": (
            f"# AUTO-GENERATED CONSUMER ADAPTER | Canonical Digest: {resolved_digest}\n"
            'description = "Execute active AI Engineering Framework workflow stage"\n'
            'prompt = """\n'
            f"Read AGENTS.md, follow active {fw_prefix}workflows/ stage runbooks, and check {state_rel}/manifest.json (handoffs disabled: {'handoffs' in disabled_mechs}).\n"
            f"Respect active gates: {', '.join(_active_gates(disabled['gates'], profile)) or 'None'}.\n"  # type: ignore[arg-type]
            '"""\n'
        ),
        ".codex/config.toml": _build_codex_config_toml(resolved_digest, custom_mcp_map),
        ".gemini/settings.json": (
            json.dumps(
                {
                    "context": {"fileName": ["GEMINI.md", "AGENTS.md"]},
                    **({"hooks": hook_files["gemini-cli"]} if hook_files else {}),
                    **({"mcpServers": _mcp_servers_for("gemini-cli", custom_mcp_map)} if custom_mcp_map else {}),
                },
                indent=2,
            )
            + "\n"
        ),
    }
    return platform_files


def _render_platform_extras(ctx: ComposeContext, hook_files: Dict[str, Dict[str, object]]) -> Dict[str, Tuple[str, str]]:
    """Files that only one platform reads: {path: (content, platform)}."""
    active_skill_names, overlay, hooks_rel = ctx.active_skills, ctx.overlay, ctx.layout["hooks_rel"]
    platform_extras: Dict[str, Tuple[str, str]] = {
        ".claude/rules/aief-ui.md": (render_claude_ui_rule(active_skill_names), "claude-code"),
    }
    for rel_src, globs, rule_body in overlay.get("scoped_rules", []):  # type: ignore[attr-defined]
        scope = "\n".join(f"  - {json.dumps(g, ensure_ascii=False)}" for g in globs)
        platform_extras[f".claude/rules/project-{Path(rel_src).name}"] = (
            f"---\npaths:\n{scope}\n---\n<!-- AUTO-GENERATED from `{rel_src}` -->\n{rule_body}\n",
            "claude-code",
        )
    if hook_files:
        for hook_path, plat in ((".codex/hooks.json", "codex"), (".github/hooks/aief-guard.json", "copilot"), (hooks_rel, "antigravity")):
            platform_extras[hook_path] = (json.dumps(hook_files[plat], indent=2) + "\n", plat)
    return platform_extras


def _render_custom_prompts(ctx: ComposeContext) -> Dict[str, Dict[str, Tuple[bytes, str]]]:
    """Project <overlayDir>/prompts/*.md as commands: {platform: {path: (content, ownership)}}."""
    custom_prompts_map, resolved_digest = ctx.custom_prompts, ctx.digest
    copilot_prompt_entries: Dict[str, Tuple[bytes, str]] = {}
    claude_prompt_entries: Dict[str, Tuple[bytes, str]] = {}
    gemini_prompt_entries: Dict[str, Tuple[bytes, str]] = {}
    for slug in sorted(custom_prompts_map.keys()):
        pr = custom_prompts_map[slug]
        desc_safe = str(pr["description"]).replace('"', "'")
        body_txt = str(pr["body"])
        copilot_prompt_entries[f".github/prompts/{slug}.prompt.md"] = (
            f"---\ndescription: \"{desc_safe}\"\n---\n{body_txt}\n".encode("utf-8"),
            "consumer_custom_prompt",
        )
        claude_prompt_entries[f".claude/commands/{slug}.md"] = (
            f"---\ndescription: \"{desc_safe}\"\n---\n{body_txt}\n".encode("utf-8"),
            "consumer_custom_prompt",
        )
        gemini_prompt_entries[f".gemini/commands/{slug}.toml"] = (
            (
                f"# AUTO-GENERATED CONSUMER CUSTOM PROMPT | Canonical Digest: {resolved_digest}\n"
                f"description = {_toml_str(str(pr['description']))}\n"
                f"prompt = {_toml_str(body_txt)}\n"
            ).encode("utf-8"),
            "consumer_custom_prompt",
        )
    return {"copilot": copilot_prompt_entries, "claude-code": claude_prompt_entries, "gemini-cli": gemini_prompt_entries}


def _render_mcp_entries(ctx: ComposeContext) -> Dict[str, Tuple[bytes, str, List[str]]]:
    """Project <overlayDir>/mcp.json; Codex and Gemini CLI receive it inside their settings files instead."""
    custom_mcp_map, agy_mcp_rel = ctx.custom_mcp, ctx.layout["agy_mcp_rel"]
    mcp_entries: Dict[str, Tuple[bytes, str, List[str]]] = {}
    if custom_mcp_map:
        mcp_entries[".mcp.json"] = (
            _build_mcp_json("claude-code", custom_mcp_map).encode("utf-8"),
            "consumer_custom_mcp",
            ["claude-code"],
        )
        mcp_entries[".vscode/mcp.json"] = (
            _build_mcp_json("copilot", custom_mcp_map).encode("utf-8"),
            "consumer_custom_mcp",
            ["copilot"],
        )
        mcp_entries[agy_mcp_rel] = (
            _build_mcp_json("antigravity", custom_mcp_map).encode("utf-8"),
            "consumer_custom_mcp",
            ["antigravity"],
        )
    return mcp_entries


def _render_agent_entries(
    ctx: ComposeContext, composed_agents_meta: List[Dict[str, object]], pure_custom_agents: List[Dict[str, object]]
) -> Dict[str, Dict[str, Tuple[bytes, str]]]:
    """Write every active role in the agent folder of each platform: {platform: {path: (content, ownership)}}."""
    fw_prefix, state_rel, active_skill_names = ctx.fw_prefix, ctx.state_rel, ctx.active_skills
    agent_appends: Dict[str, str] = ctx.overlay["agent_appends"]  # type: ignore[assignment]
    disabled_mechs: Set[str] = ctx.disabled["mechanisms"]  # type: ignore[assignment]
    disabled_phases: Set[int] = ctx.disabled["phases"]  # type: ignore[assignment]
    agent_entries: Dict[str, Dict[str, Tuple[bytes, str]]] = {plat: {} for plat in AGENT_FILE_PATHS}
    for agent_meta_row in composed_agents_meta:
        src_type = str(agent_meta_row.get("source_type", ""))
        if src_type not in {"framework", "custom_override"}:
            continue
        rname = str(agent_meta_row["name"])
        if rname == "code-reviewer" and (("code-review" in disabled_mechs) or (10 in disabled_phases)):
            continue
        rmeta: Dict[str, object] = dict(agent_meta_row.get("meta") or {})  # type: ignore[arg-type]
        role_skills = {
            key: [
                str(s).strip()
                for s in (rmeta[key] if isinstance(rmeta.get(key), list) else [])  # type: ignore[union-attr]
                if str(s).strip() in active_skill_names
                and (str(s).strip() != "tdd-cycle" or ("tdd" not in disabled_mechs and 9 not in disabled_phases))
            ]
            for key in ("required_skills", "on_demand_skills")
        }
        rendered = render_platform_agent_files(
            role_name=rname,
            title=str(agent_meta_row.get("title", rname)),
            description=str(rmeta.get("description", agent_meta_row.get("title", rname))),
            allowed_tools=rmeta.get("allowed_tools", []),
            phases=agent_meta_row.get("phases", []),
            fw_prefix=fw_prefix,
            append_rules=agent_appends.get(rname, ""),
            state_rel=state_rel,
            **role_skills,
        )
        ownership = "consumer_custom_agent" if src_type == "custom_override" else "framework_managed"
        for plat, (file_name, content) in rendered.items():
            agent_entries[plat][AGENT_FILE_PATHS[plat].format(name=file_name)] = (content.encode("utf-8"), ownership)

    for ca in pure_custom_agents:
        cname = str(ca["name"])
        c_body = str(ca["body"]) or f"Follow {ca['rel_path']}."
        for plat, pattern in AGENT_FILE_PATHS.items():
            content = format_agent_file(
                plat, cname, str(ca["description"]), c_body, ca.get("allowed_tools"), read_only="reviewer" in cname
            )
            agent_entries[plat][pattern.format(name=cname)] = (content.encode("utf-8"), "consumer_custom_agent")
    return agent_entries


def _project_skills(
    ctx: ComposeContext,
    active_framework_skills: List[Dict[str, object]],
    assets_root: Path,
    target_dir: Path,
    external_source_root: Path | None,
) -> Tuple[Dict[str, Dict[str, object]], List[Tuple[str, str]], Dict[str, str]]:
    """Copy the active skills into each platform's folder. Return the files, the Markdown to check, and {source: folder}."""
    fw_prefix, is_isolated, primary_proj_root = ctx.fw_prefix, ctx.is_isolated, ctx.primary_proj_root
    root_to_platforms, custom_skills_map = ctx.root_to_platforms, ctx.custom_skills
    disabled_skills: Set[str] = ctx.disabled["skills"]  # type: ignore[assignment]
    sorted_proj_roots = sorted(root_to_platforms)
    projected_files: Dict[str, Dict[str, object]] = {}
    projected_md_checks: List[Tuple[str, str]] = []
    skill_dir_map: Dict[str, str] = {}
    if is_isolated:
        for sk in active_framework_skills:
            sname_m = str(sk["name"])
            canon_src_m = str(sk.get("source_path") or sk["path"]).replace("\\", "/")
            if fw_prefix and canon_src_m.startswith(fw_prefix):
                canon_src_m = canon_src_m[len(fw_prefix) :]
            skill_dir_map[posixpath.dirname(canon_src_m)] = f"{primary_proj_root}/{sname_m}"

    for proj_root, owner_pids in sorted(root_to_platforms.items()):
        # Framework active skills
        for sk in active_framework_skills:
            skill_name = validate_safe_rel_path(str(sk["name"]), label="skill name")
            if "/" in skill_name:
                raise BootstrapSecurityError(f"Nested skill name rejected: {skill_name}")
            canon_source_rel = validate_safe_rel_path(
                str(sk.get("source_path") or sk["path"]), label="skill source path"
            )
            if fw_prefix and canon_source_rel.startswith(fw_prefix):
                canon_source_rel = canon_source_rel[len(fw_prefix) :]
            canon_skill_dir = posixpath.dirname(canon_source_rel)
            per_skill_map = dict(skill_dir_map)
            per_skill_map[canon_skill_dir] = f"{proj_root}/{skill_name}"
            skill_src_dir = _resolve_skill_source_dir(
                sk,
                assets_root,
                target_dir,
                canon_source_rel,
                sorted_proj_roots,
                external_source_root=external_source_root,
            )
            using_existing_projection = any(
                skill_src_dir.is_relative_to(target_dir / Path(proot))
                for proot in sorted_proj_roots
            )
            for src in sorted(skill_src_dir.rglob("*")):
                if not src.is_file() or "__pycache__" in src.parts or src.suffix == ".pyc" or src.name == "UPSTREAM_SKILL.md":
                    continue
                rel_inside = src.relative_to(skill_src_dir).as_posix()
                src_rel_canon = f"{canon_skill_dir}/{rel_inside}"
                consumer_src_rel = str(sk["path"]) if rel_inside == "SKILL.md" else f"{posixpath.dirname(str(sk['path']))}/{rel_inside}"
                dst_rel = validate_safe_rel_path(f"{proj_root}/{skill_name}/{rel_inside}", label="projection")
                if src.suffix.lower() == ".md" and sk.get("origin_type") != "official":
                    raw_src_md = src.read_text(encoding="utf-8")
                    if using_existing_projection:
                        src_cur_rel = src.relative_to(target_dir).as_posix()
                        src_skill_root_rel = skill_src_dir.relative_to(target_dir).as_posix()
                        rewritten = rewrite_markdown_relative_links(
                            raw_src_md,
                            src_cur_rel,
                            dst_rel,
                            fw_prefix="",
                            skill_dir_map={src_skill_root_rel: f"{proj_root}/{skill_name}"},
                            strip_upstream_snapshot_links=is_isolated,
                        )
                    else:
                        rewritten = rewrite_markdown_relative_links(
                            raw_src_md,
                            src_rel_canon,
                            dst_rel,
                            fw_prefix=fw_prefix,
                            skill_dir_map=per_skill_map if is_isolated else None,
                            strip_upstream_snapshot_links=is_isolated,
                        )
                    data = rewritten.encode("utf-8")
                    projected_md_checks.append((dst_rel, rewritten))
                else:
                    data = read_normalized_text_bytes(src)
                projected_files[dst_rel] = {
                    "bytes": data,
                    "ownership": "platform_projected_skill",
                    "source": consumer_src_rel,
                    "skill": skill_name,
                    "platforms": sorted(owner_pids),
                }

        # Consumer custom skills (<overlayDir>/skills/<name>/)
        for cname in sorted(custom_skills_map.keys()):
            if cname in disabled_skills:
                continue
            csk = custom_skills_map[cname]
            src_dir: Path = csk["source_dir"]  # type: ignore[assignment]
            for rel_inside, src in csk["files"]:  # type: ignore[attr-defined]
                src_rel = src.relative_to(target_dir).as_posix()
                dst_rel = validate_safe_rel_path(f"{proj_root}/{cname}/{rel_inside}", label="custom projection")
                if src.suffix.lower() == ".md":
                    rewritten = rewrite_markdown_relative_links(src.read_text(encoding="utf-8"), src_rel, dst_rel)
                    data = rewritten.encode("utf-8")
                else:
                    data = read_normalized_text_bytes(src)
                projected_files[dst_rel] = {
                    "bytes": data,
                    "ownership": "consumer_custom_skill",
                    "source": src_rel,
                    "skill": cname,
                    "platforms": sorted(owner_pids),
                }
    return projected_files, projected_md_checks, skill_dir_map


def compose_consumer_artifacts(
    source_root: Path,
    target_dir: Path,
    platforms: List[str],
    profile: str,
    optional_packs: List[str],
    config_data: Dict[str, object],
    overlay: Dict[str, object],
    digest: str | None = None,
    layout: Dict[str, str] | None = None,
) -> Dict[str, object]:
    """Compose all filtered/customized consumer files without upstream-only references."""
    active_layout = layout or resolve_consumer_layout(target_dir)
    fw_prefix = active_layout["fw_prefix"]
    is_isolated = active_layout["mode"] == "isolated"
    config_rel = active_layout["config_rel"]
    state_rel = resolve_configured_state_dir(config_data, default_state_dir=active_layout["state_rel"])

    assets_root = (
        source_root / AIEF_DIR
        if (is_isolated and (source_root / AIEF_DIR / "skills" / "registry.json").exists())
        else source_root
    )
    external_source_root = source_root if (source_root / "skills" / "core").is_dir() else None

    controls = normalize_project_controls(config_data, default_overlay_dir=active_layout["overlay_default"])
    disabled = controls["disabled"]
    disabled_skills: Set[str] = disabled["skills"]  # type: ignore[assignment]
    custom_skills_map: Dict[str, Dict[str, object]] = overlay["custom_skills"]  # type: ignore[assignment]
    root_to_platforms, platform_to_root = resolve_platform_projection_roots(assets_root, platforms)
    primary_proj_root = ".agents/skills" if ".agents/skills" in root_to_platforms or not root_to_platforms else min(root_to_platforms)

    full_reg = json.loads((assets_root / "skills" / "registry.json").read_text(encoding="utf-8"))
    allowed_prefixes = ["skills/core/"] + [f"{OPTIONAL_PACK_DIRS[p]}/" for p in optional_packs if p in OPTIONAL_PACK_DIRS]
    registry_skills, active_framework_skills = _select_framework_skills(
        full_reg, allowed_prefixes, fw_prefix, is_isolated, primary_proj_root, disabled_skills, custom_skills_map
    )
    consumer_registry = {
        "schema_version": full_reg.get("schema_version", "2.0.0"),
        "framework_version": full_reg.get("framework_version", FRAMEWORK_VERSION),
        "description": "Filtered consumer skill registry generated by AI Engineering Framework",
        "total_skills": len(registry_skills),
        "skills": registry_skills,
    }
    ctx = ComposeContext(
        layout=active_layout,
        platforms=platforms,
        profile=profile if profile in PROFILE_PHASES else "standard",
        cfg=config_data,
        overlay=overlay,
        disabled=disabled,  # type: ignore[arg-type]
        customizations=controls["customizations"],  # type: ignore[arg-type]
        digest=digest or _compute_local_digest(assets_root),
        state_rel=state_rel,
        active_skills={str(s["name"]) for s in active_framework_skills} | set(custom_skills_map),
        root_to_platforms=root_to_platforms,
        primary_proj_root=primary_proj_root,
    )

    composed_agents_meta, composed_agent_files, pure_custom_agents = _compose_agent_roles(
        assets_root, overlay, disabled["agents"], ctx.active_skills, fw_prefix, state_rel  # type: ignore[index]
    )
    agents_md_text, overlay_section = _render_agents_md(ctx, composed_agents_meta, active_framework_skills)
    hook_files = {} if ctx.is_disabled("mechanisms", "hooks") else render_hook_files(fw_prefix)
    projected_files, projected_md_checks, skill_dir_map = _project_skills(
        ctx, active_framework_skills, assets_root, target_dir, external_source_root
    )
    projected_skills_summary: Dict[str, Dict[str, object]] = {}
    all_projected_names = sorted(
        {str(s["name"]) for s in active_framework_skills}
        | {k for k in custom_skills_map if k not in disabled_skills}
    )
    for pid in sorted(platform_to_root.keys()):
        projected_skills_summary[pid] = {
            "projection_root": platform_to_root[pid],
            "skills": list(all_projected_names),
        }

    return {
        "digest": ctx.digest,
        "consumer_registry": consumer_registry,
        "composed_agent_files": composed_agent_files,
        "platform_files": _render_platform_files(
            ctx, agents_md_text, overlay_section, _antigravity_skill_entries(ctx, active_framework_skills), hook_files
        ),
        "agent_entries": _render_agent_entries(ctx, composed_agents_meta, pure_custom_agents),
        "platform_extras": _render_platform_extras(ctx, hook_files),
        "prompt_entries": _render_custom_prompts(ctx),
        "mcp_entries": _render_mcp_entries(ctx),
        "projected_files": projected_files,
        "projected_skills_summary": projected_skills_summary,
        "projected_md_checks": projected_md_checks,
        "skill_dir_map": skill_dir_map,
        "active_custom_skills": sorted(k for k in custom_skills_map if k not in disabled_skills),
        "active_custom_prompts": sorted(ctx.custom_prompts),
        "active_custom_mcp": sorted(ctx.custom_mcp),
    }


# Entry files per platform: (source path in the framework repository, path in the project).
PLATFORM_ADAPTER_MAPPINGS: Dict[str, List[Tuple[str, str]]] = {
    "antigravity": [
        ("GEMINI.md", "GEMINI.md"),
        ("AGENTS.md", "AGENTS.md"),
        ("adapters/antigravity/rules/framework-core.md", ".agents/rules/framework-core.md"),
        ("adapters/antigravity/skills.json", ".agents/skills.json"),
    ],
    "copilot": [
        ("AGENTS.md", "AGENTS.md"),
        (".github/copilot-instructions.md", ".github/copilot-instructions.md"),
        ("adapters/copilot/framework.instructions.md", ".github/instructions/framework.instructions.md"),
        ("adapters/copilot/grill-me.prompt.md", ".github/prompts/grill-me.prompt.md"),
    ],
    "claude-code": [
        ("CLAUDE.md", "CLAUDE.md"),
        ("AGENTS.md", "AGENTS.md"),
        ("adapters/claude-code/settings.json", ".claude/settings.json"),
        ("adapters/claude-code/commands/grill-me.md", ".claude/commands/grill-me.md"),
        ("adapters/claude-code/commands/validate-framework.md", ".claude/commands/validate-framework.md"),
    ],
    "codex": [
        ("AGENTS.md", "AGENTS.md"),
        ("adapters/codex/config.toml", ".codex/config.toml"),
    ],
    "gemini-cli": [
        ("GEMINI.md", "GEMINI.md"),
        ("AGENTS.md", "AGENTS.md"),
        ("adapters/gemini-cli/settings.json", ".gemini/settings.json"),
        ("adapters/gemini-cli/commands/workflow.toml", ".gemini/commands/workflow.toml"),
    ],
}


def composed_entries(comp: Dict[str, object], platforms: List[str], fw_prefix: str) -> Dict[str, Dict[str, object]]:
    """Return {path: entry} for everything composed for these platforms, before it is written and recorded in the lock."""
    entries: Dict[str, Dict[str, object]] = {}

    def put(rel: str, data: bytes, ownership: str, source: str, owners: List[str]) -> None:
        safe_rel = validate_safe_rel_path(rel, label="managed destination")
        known = entries.get(safe_rel, {"platforms": []})
        entries[safe_rel] = {
            "bytes": data,
            "ownership": ownership,
            "source": source,
            "skill": None,
            "platforms": sorted(set(known["platforms"]) | set(owners)),  # type: ignore[call-overload]
        }

    registry_bytes = (json.dumps(comp["consumer_registry"], indent=2) + "\n").encode("utf-8")
    put(f"{fw_prefix}skills/registry.json", registry_bytes, "framework_managed", "skills/registry.json", ["core"])
    for rel, data in comp["composed_agent_files"].items():  # type: ignore[attr-defined]
        put(rel, data, "framework_managed", rel, ["core"])

    platform_files: Dict[str, str] = comp["platform_files"]  # type: ignore[assignment]
    for plat in platforms:
        for src_rel, dst_rel in PLATFORM_ADAPTER_MAPPINGS.get(plat, []):
            if dst_rel in platform_files:
                put(dst_rel, platform_files[dst_rel].encode("utf-8"), "framework_managed", src_rel, [plat])
        for kind in ("prompt_entries", "agent_entries"):
            for rel, (data, ownership) in comp[kind].get(plat, {}).items():  # type: ignore[attr-defined]
                put(rel, data, ownership, rel, [plat])
    for rel, (text, plat) in comp["platform_extras"].items():  # type: ignore[attr-defined]
        if plat in platforms:
            put(rel, text.encode("utf-8"), "framework_managed", rel, [plat])
    for rel, (data, ownership, owners) in comp["mcp_entries"].items():  # type: ignore[attr-defined]
        active_owners = [p for p in owners if p in platforms]
        if active_owners:
            put(rel, data, ownership, rel, active_owners)
    entries.update(comp["projected_files"])  # type: ignore[arg-type]
    return entries


def _collect_composed_plan_entries(
    target_dir: Path,
    platforms: List[str],
    optional_packs: List[str],
    cfg: Dict[str, object],
    digest: str | None = None,
    layout: Dict[str, str] | None = None,
) -> Tuple[Dict[str, Dict[str, object]], Dict[str, Dict[str, object]], List[str], List[str], List[str], str]:
    active_layout = layout or resolve_consumer_layout(target_dir)
    fw_prefix = active_layout["fw_prefix"]

    controls = normalize_project_controls(cfg, default_overlay_dir=active_layout["overlay_default"])
    overlay_rel = str(controls["customizations"]["overlayDir"])
    overlay = load_project_overlay(target_dir, overlay_rel)
    comp = compose_consumer_artifacts(
        source_root=target_dir,
        target_dir=target_dir,
        platforms=platforms,
        profile=str(cfg.get("workflowProfile", "standard")),
        optional_packs=optional_packs,
        config_data=cfg,
        overlay=overlay,
        digest=digest,
        layout=active_layout,
    )

    entries = composed_entries(comp, platforms, fw_prefix)
    check_case_collisions(entries.keys())
    return (
        entries,
        comp["projected_skills_summary"],
        comp["active_custom_skills"],
        comp["active_custom_prompts"],
        comp["active_custom_mcp"],
        str(comp["digest"]),
    )  # type: ignore[return-value]


def compose_consumer(target_dir: Path, dry_run: bool = False) -> Dict[str, object]:
    """Re-compose a bootstrapped consumer workspace standalone from config + overlay."""
    target_dir = target_dir.resolve()
    layout = resolve_consumer_layout(target_dir)
    cfg_path = target_dir / layout["config_rel"]
    lock_path = target_dir / layout["lock_rel"]
    if not cfg_path.exists():
        raise FileNotFoundError(f"Missing {layout['config_rel']} in {target_dir}")
    if not lock_path.exists():
        raise LockfileError(f"Missing {layout['lock_rel']} in {target_dir}; run bootstrap.py / aief init first.")

    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    raw_lock = json.loads(lock_path.read_text(encoding="utf-8"))
    if raw_lock.get("schema_version") != LOCKFILE_SCHEMA_VERSION:
        raise LockfileError("compose.py requires Lockfile v2.0.0; migrate via bootstrap.py --update first.")

    platforms = [str(p) for p in cfg.get("enabledPlatforms", raw_lock.get("enabled_platforms", []))]
    optional_packs = [str(p) for p in raw_lock.get("optional_packs", [])]
    stacks = [str(s) for s in cfg.get("stacks", raw_lock.get("stacks", []))]
    state_rel = resolve_configured_state_dir(cfg, default_state_dir=layout["state_rel"])
    assert_safe_target_path(target_dir, state_rel, label="paths.stateDir")
    prev_managed: Dict[str, Dict[str, object]] = dict(raw_lock.get("managed_files", {}))
    locked_digest = str((raw_lock.get("projection_state") or {}).get("canonical_digest") or "").strip() or None

    desired_entries, projected_skills_summary, custom_skills, custom_prompts, custom_mcp, resolved_digest = _collect_composed_plan_entries(
        target_dir, platforms, optional_packs, cfg, digest=locked_digest, layout=layout
    )

    # Preserve non-composed framework_managed entries (core/, workflows/, templates/, scripts/, skills/*)
    new_managed_files: Dict[str, Dict[str, object]] = {}
    prunable_prefixes = (
        ".agents/skills/", ".claude/skills/", ".claude/agents/", ".claude/rules/", ".github/agents/", ".github/hooks/",
        ".codex/agents/", ".codex/hooks.json", ".gemini/agents/", ".agents/hooks.json",
    )  # fmt: skip
    agy_mcp_rel = layout["agy_mcp_rel"]
    created: List[str] = []
    updated: List[str] = []
    unchanged: List[str] = []
    skipped_modified: List[str] = []
    pruned: List[str] = []
    writes: List[Tuple[str, bytes]] = []
    prunes: List[str] = []

    for old_rel, old_meta in sorted(prev_managed.items()):
        if old_rel in desired_entries:
            continue
        old_path = assert_safe_target_path(target_dir, old_rel, label="locked compose path")
        own = str(old_meta.get("ownership", ""))
        is_dynamic_agent_or_proj = (
            old_rel.startswith(prunable_prefixes)
            and own
            in {
                "platform_projected_skill",
                "consumer_custom_skill",
                "framework_managed",
                "consumer_custom_agent",
            }
        ) or (
            old_rel.startswith((".github/prompts/", ".claude/commands/", ".gemini/commands/"))
            and own == "consumer_custom_prompt"
        ) or (
            old_rel in {".mcp.json", ".vscode/mcp.json", agy_mcp_rel}
            and own == "consumer_custom_mcp"
        )
        if is_dynamic_agent_or_proj and old_path.exists():
            if file_matches_locked_hash(old_path, old_meta.get("sha256")):
                pruned.append(old_rel)
                prunes.append(old_rel)
            else:
                skipped_modified.append(old_rel)
                preserved = dict(old_meta)
                preserved["ownership"] = "consumer_customized_generated"
                new_managed_files[old_rel] = preserved
        else:
            new_managed_files[old_rel] = dict(old_meta)

    for rel, meta in sorted(desired_entries.items()):
        dst = assert_safe_target_path(target_dir, rel, label="compose write path")
        src_bytes = bytes(meta["bytes"])
        src_hash = sha256_bytes(src_bytes)
        entry = {
            "ownership": meta["ownership"],
            "source": meta.get("source"),
            "sha256": src_hash,
            "platforms": sorted(str(p) for p in meta.get("platforms", [])),
        }
        if meta.get("skill") is not None:
            entry["skill"] = str(meta["skill"])

        prev_meta = prev_managed.get(rel)
        if prev_meta and prev_meta.get("ownership") == entry["ownership"] == "framework_managed":
            # The installer records the framework source path; keep it so composing alone never rewrites the lock.
            entry["source"] = prev_meta.get("source")

        if not dst.exists():
            created.append(rel)
            writes.append((rel, src_bytes))
            new_managed_files[rel] = entry
        else:
            if file_matches_locked_hash(dst, src_hash):
                unchanged.append(rel)
                new_managed_files[rel] = entry
            elif prev_meta and file_matches_locked_hash(dst, prev_meta.get("sha256")):
                updated.append(rel)
                writes.append((rel, src_bytes))
                new_managed_files[rel] = entry
            else:
                skipped_modified.append(rel)
                new_managed_files[rel] = dict(prev_meta) if prev_meta else entry

    if not dry_run:
        for rel, data in writes:
            dst = assert_safe_target_path(target_dir, rel, label="compose write")
            atomic_write_bytes(dst, data)
        for old_rel in prunes:
            old_path = assert_safe_target_path(target_dir, old_rel, label="compose prune")
            if old_path.exists() and not is_reparse_or_symlink(old_path):
                old_path.unlink()
        for base_rel in (".agents/skills", ".claude/skills"):
            base = target_dir / Path(base_rel)
            if base.exists() and not is_reparse_or_symlink(base):
                for sub in sorted(base.rglob("*"), key=lambda p: len(p.parts), reverse=True):
                    if sub.is_dir() and not is_reparse_or_symlink(sub):
                        try:
                            next(sub.iterdir())
                        except StopIteration:
                            sub.rmdir()

        skill_names: Set[str] = set()
        for pdata in projected_skills_summary.values():
            skill_names.update(str(s) for s in pdata.get("skills", []))
        proj_file_count = sum(
            1 for v in new_managed_files.values() if v.get("ownership") in {"platform_projected_skill", "consumer_custom_skill"}
        )
        new_lock = dict(raw_lock)
        new_lock["enabled_platforms"] = sorted(set(platforms))
        new_lock["stacks"] = stacks
        new_lock["projected_skills"] = {k: projected_skills_summary[k] for k in sorted(projected_skills_summary.keys())}
        new_lock["managed_files"] = {k: new_managed_files[k] for k in sorted(new_managed_files.keys())}
        new_lock["projection_state"] = {
            "status": "completed",
            "canonical_digest": resolved_digest,
            "last_successful_projection": {
                "framework_version": str(cfg.get("frameworkVersion", raw_lock.get("framework_version", FRAMEWORK_VERSION))),
                "enabled_platforms": sorted(set(platforms)),
                "projected_skill_count": len(skill_names),
                "projected_file_count": proj_file_count,
            },
            "pending_entries": {},
        }
        if new_lock != json.loads(lock_path.read_text(encoding="utf-8")):
            atomic_write_bytes(lock_path, (json.dumps(new_lock, indent=2) + "\n").encode("utf-8"))

    state_initialized = ensure_consumer_state(
        target_dir,
        state_rel=state_rel,
        is_isolated=(layout["mode"] == "isolated"),
        cfg=cfg,
        raw_lock=raw_lock,
        dry_run=dry_run,
    )

    return {
        "created": created,
        "updated": updated,
        "unchanged": unchanged,
        "pruned": pruned,
        "skipped_modified": skipped_modified,
        "state_initialized": state_initialized,
        "custom_skills": custom_skills,
        "custom_prompts": custom_prompts,
        "custom_mcp": custom_mcp,
        "platforms": platforms,
    }


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Re-compose consumer instructions, toggles, and custom skills, then validate automatically."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=_default_repo_root(),
        help="Consumer repository root (defaults to consumer root when invoked from .aief/scripts/)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Preview composition changes without writing")
    parser.add_argument("--no-validate", action="store_true", help="Skip automatic post-compose consumer validation")
    args = parser.parse_args(argv)

    try:
        summary = compose_consumer(args.root, dry_run=args.dry_run)
    except (ValueError, LockfileError, FileNotFoundError) as exc:
        print(f"COMPOSE_ERROR: {exc}", file=sys.stderr)
        return 2

    mode_lbl = "COMPOSE DRY-RUN" if args.dry_run else "COMPOSE"
    print(f"=== AI Engineering Framework {mode_lbl} ({args.root.resolve()}) ===")
    print(f"  Created:          {len(summary['created'])}")
    print(f"  Updated:          {len(summary['updated'])}")
    print(f"  Unchanged:        {len(summary['unchanged'])}")
    print(f"  Pruned:           {len(summary['pruned'])}")
    print(f"  Skipped/Modified: {len(summary['skipped_modified'])}")
    if summary.get("state_initialized"):
        print(f"  State Init:       {', '.join(summary['state_initialized'])}")
    print(f"  Custom Skills:    {', '.join(summary['custom_skills']) if summary['custom_skills'] else 'none'}")
    print(f"  Custom Prompts:   {', '.join(summary['custom_prompts']) if summary['custom_prompts'] else 'none'}")
    print(f"  Custom MCP:       {', '.join(summary['custom_mcp']) if summary['custom_mcp'] else 'none'}")

    if not args.dry_run and not args.no_validate and (SCRIPT_DIR / "validate.py").exists():
        import validate  # noqa: E402

        passed, report, warnings, _ = validate.run_validation_full(args.root.resolve(), mode="consumer")
        total_errors = sum(len(v) for v in report.values())
        print(f"  Validation:       {'PASS' if passed else 'FAIL'} ({total_errors} error(s), {len(warnings)} warning(s))")
        if not passed:
            for check_name, errs in report.items():
                for err in errs:
                    print(f"      - [{check_name}] {err}", file=sys.stderr)
            return 1
    print_change_notes(summary, summary["platforms"], args.dry_run)  # type: ignore[arg-type]
    return 0


if __name__ == "__main__":
    sys.exit(main())
