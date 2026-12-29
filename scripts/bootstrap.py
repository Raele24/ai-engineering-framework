#!/usr/bin/env python3
"""Bootstrap or non-destructively update the AI Engineering Framework in a target project.

Key Guarantees:
1. Tier 3 Consumer-Owned Files (project.framework.json, .framework-state/manifest.json, .gitignore,
   docs/specs/, docs/adr/, docs/plans/, README.md) are NEVER overwritten if they already exist.
2. Tier 1 & Tier 2 Framework-Managed Files (core/, agents/, skills/, workflows/, platform adapters)
   and Native Platform Skill Projections (.agents/skills/, .claude/skills/) are tailored to the
   consumer's selected platforms and optional packs and tracked in `.framework-lock.json` (v2.0.0).
3. Ownership, hash integrity, atomic two-phase lockfile commits, and path-safety guards prevent
   overwriting locally customized files, deleting untracked files, or following symlinks/junctions.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import shutil
import sys
from typing import Dict, Iterable, List, Set, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import compose  # noqa: E402
import platform_capabilities  # noqa: E402
import preflight  # noqa: E402
import sync_adapters  # noqa: E402
from compose import (  # noqa: E402
    FRAMEWORK_VERSION,
    LOCKFILE_SCHEMA_VERSION,
    OPTIONAL_PACK_DIRS,
    SHA256_HEX_RE,
    VALID_OWNERSHIP_CLASSES,
    BootstrapSecurityError,
    LockfileError,
    assert_safe_target_path,
    atomic_write_bytes,
    check_case_collisions,
    read_normalized_text_bytes,
    sha256_bytes,
    validate_safe_rel_path,
    verify_projected_markdown_links,
)

FRAMEWORK_ROOT = SCRIPT_DIR.parent

LEGACY_INSTRUCTION_SOURCES: Tuple[Tuple[str, str], ...] = (
    ("AGENTS.md", "AGENTS.md"),
    ("CLAUDE.md", "CLAUDE.md"),
    ("GEMINI.md", "GEMINI.md"),
    (".github/copilot-instructions.md", "copilot-instructions.md"),
)

ALL_PLATFORMS: List[str] = list(
    platform_capabilities.load_platform_capabilities()["platform_ids"]
)

CORE_MANAGED_GLOBS = [
    "core/rules/*.md",
    "core/schemas/*.json",
    "core/platform-capabilities.json",
    "agents/*.md",
    "workflows/*.md",
    "quality/*.md",
    "security/*.md",
    "security/*.yaml",
    "templates/*.md",
    "templates/*.json",
    "templates/stacks/*.gitignore",
    "scripts/compose.py",
    "scripts/validate.py",
    "scripts/preflight.py",
    "scripts/platform_capabilities.py",
    "scripts/readiness.py",
    "scripts/review_diff.py",
    "scripts/handoff.py",
    "scripts/guard.py",
]

OPTIONAL_PACK_ALIASES: Dict[str, str] = {
    "communication": "communication",
    "context-engineering": "context-engineering",
    "agent-architecture": "agent-architecture",
    "frontend-design": "frontend-design",
    "design-ui": "frontend-design",
    "growth-media": "growth-media",
    "backend-dotnet": "backend-dotnet",
    "dotnet": "backend-dotnet",
}


CONSUMER_OWNED_EXACT: Set[str] = {
    ".aief/config.json",
    ".aief/.gitignore",
    ".aief/gitignore.recommended",
    ".aief/ENVIRONMENT_PREFLIGHT.md",
    "project.framework.json",
    ".gitignore",
    ".gitignore.framework-recommended",
    "README.md",
}
CONSUMER_OWNED_PREFIXES: Tuple[str, ...] = (
    "docs/",
    ".aief/state/",
    ".aief/custom/",
    ".framework-state/",
    ".framework-custom/",
)
ALLOWED_SKILL_PRUNE_ROOTS: Tuple[str, ...] = (
    ".agents/skills/",
    ".claude/skills/",
    ".aief/skills/core/",
    ".aief/skills/optional/",
    "skills/optional/",
)
ALLOWED_MANAGED_ADAPTER_PRUNE_EXACT: Set[str] = {
    "CLAUDE.md",
    "GEMINI.md",
    ".aief/adapters/antigravity/hooks.json",
    ".aief/adapters/antigravity/mcp_config.json",
    ".aief/adapters/antigravity/skills.json",
    "adapters/antigravity/hooks.json",
    "adapters/antigravity/mcp_config.json",
    ".agents/skills.json",
    ".agents/hooks.json",
    ".agents/mcp_config.json",
    ".mcp.json",
    ".vscode/mcp.json",
}
ALLOWED_MANAGED_ADAPTER_PRUNE_PREFIXES: Tuple[str, ...] = (
    ".agents/rules/",
    ".claude/agents/",
    ".claude/commands/",
    ".claude/rules/",
    ".claude/settings.json",
    ".github/agents/",
    ".github/hooks/",
    ".github/copilot-instructions.md",
    ".github/instructions/",
    ".github/prompts/",
    ".codex/",
    ".gemini/",
)


def _is_consumer_owned_path(rel_path: str) -> bool:
    return rel_path in CONSUMER_OWNED_EXACT or rel_path.startswith(CONSUMER_OWNED_PREFIXES)


def _is_prunable_path(rel_path: str, ownership: str) -> bool:
    if _is_consumer_owned_path(rel_path):
        return False
    if rel_path.startswith(ALLOWED_SKILL_PRUNE_ROOTS):
        return ownership in {"framework_managed", "platform_projected_skill", "consumer_custom_skill"}
    if ownership in {"framework_managed", "consumer_custom_agent", "consumer_custom_prompt", "consumer_custom_mcp"}:
        return (
            rel_path in ALLOWED_MANAGED_ADAPTER_PRUNE_EXACT
            or rel_path.startswith(ALLOWED_MANAGED_ADAPTER_PRUNE_PREFIXES)
        )
    return False


def recommended_packs(stacks: List[str]) -> List[str]:
    """Packs for the detected stacks. An empty project has no stack yet, so it also gets the UI pack."""
    packs = ["communication", "context-engineering", "agent-architecture"]
    if not stacks or any(s.startswith("node-") for s in stacks):
        packs.append("frontend-design")
    if "dotnet" in stacks:
        packs.append("backend-dotnet")
    return packs


def normalize_optional_packs(raw_packs: List[str], stacks: List[str] | None = None) -> List[str]:
    """Normalize optional pack names. 'auto' adds the packs recommended for the stacks; 'all' and 'none' are also accepted."""
    cleaned = [p.strip().lower() for p in raw_packs if p.strip()]
    if not cleaned or cleaned == ["none"]:
        return []
    if "all" in cleaned:
        return list(OPTIONAL_PACK_DIRS.keys())

    normalized: List[str] = []
    invalid: List[str] = []
    for item in cleaned:
        if item == "none":
            continue
        if item == "auto":
            normalized += [pack for pack in recommended_packs(stacks or []) if pack not in normalized]
            continue
        mapped = OPTIONAL_PACK_ALIASES.get(item)
        if not mapped:
            invalid.append(item)
        elif mapped not in normalized:
            normalized.append(mapped)
    if invalid:
        allowed = sorted(set(OPTIONAL_PACK_ALIASES.keys()) | {"auto", "none", "all"})
        raise ValueError(f"Invalid value(s) for --optional-packs: {invalid}. Allowed: {allowed}")
    return normalized


def _assert_overlay_safe(target_dir: Path, overlay_rel: str) -> None:
    """Validate overlay directory and every nested path are symlink/reparse safe."""
    assert_safe_target_path(target_dir, overlay_rel, label="overlayDir")
    overlay_root = target_dir / Path(overlay_rel)
    if compose.is_reparse_or_symlink(overlay_root):
        raise BootstrapSecurityError(f"Symlink or reparse point rejected at {overlay_rel}")
    if overlay_root.exists() and overlay_root.is_dir():
        for item in sorted(overlay_root.rglob("*")):
            if compose.is_reparse_or_symlink(item):
                raise BootstrapSecurityError(
                    f"Symlink or reparse point rejected at {item.relative_to(target_dir).as_posix()}"
                )


def collect_managed_plan_details(
    framework_root: Path,
    platforms: List[str],
    optional_packs: List[str],
    target_dir: Path | None = None,
    config_data: Dict[str, object] | None = None,
    profile: str = "standard",
    extra_imported: List[Tuple[str, str]] | None = None,
    layout: Dict[str, str] | None = None,
) -> Tuple[Dict[str, Dict[str, object]], Dict[str, Dict[str, object]]]:
    """Build deterministic detailed plan and projected_skills summary from canonical metadata."""
    entries: Dict[str, Dict[str, object]] = {}
    cfg = dict(config_data or {})
    active_layout = layout or (
        compose.resolve_consumer_layout(target_dir)
        if target_dir is not None
        else compose.resolve_consumer_layout(framework_root, force_layout="isolated")
    )
    fw_prefix = active_layout["fw_prefix"]
    state_rel = compose.resolve_configured_state_dir(cfg, default_state_dir=active_layout["state_rel"])
    controls = compose.normalize_project_controls(cfg, default_overlay_dir=active_layout["overlay_default"])
    overlay_rel = str(controls["customizations"]["overlayDir"])
    if target_dir is not None:
        _assert_overlay_safe(target_dir, overlay_rel)
        overlay = compose.load_project_overlay(target_dir, overlay_rel)
    else:
        overlay = {
            "overlay_rel": overlay_rel,
            "instruction_sections": [],
            "custom_skills": {},
            "agent_overrides": {},
            "agent_appends": {},
            "custom_prompts": {},
            "custom_mcp": {},
        }

    if extra_imported:
        existing_srcs = {src for src, _ in overlay["instruction_sections"]}  # type: ignore[attr-defined]
        for imp_rel, imp_text in extra_imported:
            if imp_rel not in existing_srcs and imp_text.strip():
                overlay["instruction_sections"].append((imp_rel, imp_text.strip()))  # type: ignore[attr-defined]

    digest = sync_adapters.compute_canonical_digest(framework_root)
    comp = compose.compose_consumer_artifacts(
        source_root=framework_root,
        target_dir=target_dir if target_dir is not None else framework_root,
        platforms=platforms,
        profile=profile,
        optional_packs=optional_packs,
        config_data=cfg,
        overlay=overlay,
        digest=digest,
        layout=active_layout,
    )

    def _add_managed(
        rel: str,
        data: bytes,
        source: str | None,
        owners: List[str],
        ownership: str = "framework_managed",
    ) -> None:
        safe_rel = validate_safe_rel_path(rel, label="managed destination")
        if safe_rel in entries:
            merged = sorted(set(entries[safe_rel]["platforms"]) | set(owners))
            entries[safe_rel]["platforms"] = merged
            entries[safe_rel]["bytes"] = data
            entries[safe_rel]["ownership"] = ownership
            if source is not None:
                entries[safe_rel]["source"] = source
            return
        entries[safe_rel] = {
            "bytes": data,
            "ownership": ownership,
            "source": source,
            "skill": None,
            "platforms": sorted(set(owners)),
        }

    # 1. Core framework managed globs (excluding dynamically composed agents/*.md)
    skill_dir_map = comp.get("skill_dir_map")  # type: ignore[assignment]
    for pattern in CORE_MANAGED_GLOBS:
        for src in sorted(framework_root.glob(pattern)):
            if src.is_file():
                rel = src.relative_to(framework_root).as_posix()
                if rel.startswith("agents/") and rel.endswith(".md"):
                    continue
                dst_rel = f"{fw_prefix}{rel}"
                if src.suffix.lower() == ".md":
                    raw_md = src.read_text(encoding="utf-8").replace("\r\n", "\n")
                    rendered_md = (
                        compose.rewrite_markdown_relative_links(
                            raw_md,
                            rel,
                            dst_rel,
                            fw_prefix=fw_prefix,
                            skill_dir_map=skill_dir_map,  # type: ignore[arg-type]
                            strip_upstream_snapshot_links=True,
                        )
                        if fw_prefix
                        else raw_md
                    )
                    if (fw_prefix or state_rel != compose.LEGACY_STATE_REL) and rel.startswith(
                        ("core/rules/", "workflows/", "agents/", "quality/")
                    ):
                        rendered_md = compose.rewrite_consumer_state_and_asset_refs(
                            rendered_md,
                            state_rel=state_rel,
                            fw_prefix=fw_prefix,
                        )
                    data_bytes = rendered_md.encode("utf-8")
                else:
                    data_bytes = read_normalized_text_bytes(src)
                _add_managed(dst_rel, data_bytes, rel, ["core"])

    # 2. Canonical skills subtree: only copied on disk for legacy root installs;
    # isolated (.aief/) consumers read directly from projected .agents/skills/ & .claude/skills/ + bundle cache.
    if not fw_prefix:
        core_skills_root = framework_root / "skills" / "core"
        if core_skills_root.exists():
            for src in sorted(core_skills_root.rglob("*")):
                if src.is_file() and "__pycache__" not in src.parts and src.suffix != ".pyc":
                    rel = src.relative_to(framework_root).as_posix()
                    _add_managed(rel, read_normalized_text_bytes(src), rel, ["core"])

    # Selected optional skill pack subtrees (legacy layout only)
    if not fw_prefix:
        for pack in optional_packs:
            pack_rel_dir = OPTIONAL_PACK_DIRS.get(pack)
            if pack_rel_dir:
                pack_dir = framework_root / Path(pack_rel_dir)
                if pack_dir.exists():
                    for src in sorted(pack_dir.rglob("*")):
                        if src.is_file() and "__pycache__" not in src.parts and src.suffix != ".pyc":
                            rel = src.relative_to(framework_root).as_posix()
                            _add_managed(rel, read_normalized_text_bytes(src), rel, ["core"])

    # 3. Everything composed for the enabled platforms, plus the commands that are copied as they are
    entries.update(compose.composed_entries(comp, platforms, fw_prefix))
    for plat in platforms:
        for src_rel, dst_rel in compose.PLATFORM_ADAPTER_MAPPINGS.get(plat, []):
            src = framework_root / Path(src_rel)
            if dst_rel in entries or not src.exists():
                continue
            text = src.read_text(encoding="utf-8").replace("\r\n", "\n")
            if dst_rel.endswith(".md"):
                text = compose.rewrite_markdown_relative_links(text, src_rel, dst_rel, fw_prefix=fw_prefix)
            _add_managed(dst_rel, text.encode("utf-8"), src_rel, [plat])
    projected_skills_summary: Dict[str, Dict[str, object]] = comp["projected_skills_summary"]  # type: ignore[assignment]

    # Verify Windows case-insensitive collisions across all planned paths
    check_case_collisions(entries.keys())

    # Verify every relocated link in projected Markdown resolves cleanly inside consumer workspace
    available_targets = set(entries.keys())
    for dst_rel, rewritten_text in comp["projected_md_checks"]:  # type: ignore[attr-defined]
        verify_projected_markdown_links(dst_rel, rewritten_text, available_targets)

    return entries, projected_skills_summary


GITIGNORE_HEADER = "# Generated by AI Engineering Framework"


def _compose_stack_gitignore(framework_root: Path, stacks: List[str], *, isolated: bool = True) -> str:
    lines: List[str] = [GITIGNORE_HEADER, ".aief/state/" if isolated else ".framework-state/scratch/", "graphify-out/"]
    seen = set(lines)
    for st in ["common", *stacks]:
        tpl_path = framework_root / "templates" / "stacks" / f"{st}.gitignore"
        if not tpl_path.exists():
            continue
        lines.append("")
        for line in tpl_path.read_text(encoding="utf-8").splitlines():
            if not line.strip() or line not in seen:
                lines.append(line)
                seen.add(line)
    return "\n".join(lines).rstrip() + "\n"


def _missing_gitignore_rules(current: str, recommended: str) -> List[str]:
    """Return recommended rules absent from a .gitignore, ignoring comments and leading/trailing slashes."""

    def key(line: str) -> str:
        return line.strip().removeprefix("/").removesuffix("/")

    present = {key(line) for line in current.splitlines()}
    return [ln for ln in recommended.splitlines() if ln.strip() and not ln.startswith("#") and key(ln) not in present]


def _merge_gitignore(current: bytes, missing: List[str]) -> bytes:
    """Put the missing rules above the project's own ones, so in case of conflict the project's rules win."""
    bom = b"\xef\xbb\xbf" if current.startswith(b"\xef\xbb\xbf") else b""
    newline = b"\r\n" if b"\r\n" in current else b"\n"
    block = ["# Added by AI Engineering Framework (the rules below this block take precedence)", *missing, "", ""]
    return bom + newline.join(ln.encode("utf-8") for ln in block) + current[len(bom):]


def _missing_claude_permissions(current: bytes, desired: bytes) -> List[str]:
    """Return framework permission rules and hooks that an existing .claude/settings.json does not contain."""
    try:
        current_settings, desired_settings = json.loads(current.decode("utf-8-sig")), json.loads(desired)
        have, want = current_settings.get("permissions") or {}, desired_settings.get("permissions") or {}
        missing = [f"{kind}: {rule}" for kind in ("allow", "deny") for rule in want.get(kind, []) if rule not in have.get(kind, [])]
        if desired_settings.get("hooks") and "scripts/guard.py" not in json.dumps(current_settings.get("hooks")):
            missing.append("hooks: " + json.dumps(desired_settings["hooks"], ensure_ascii=False))
        return missing
    except (ValueError, AttributeError, TypeError):
        return []


def _load_existing_lockfile(lock_path: Path) -> Dict[str, object]:
    """Load and validate an existing .framework-lock.json cleanly (fail-closed on corruption)."""
    empty_state: Dict[str, object] = {
        "exists": False,
        "version": None,
        "raw_bytes": b"",
        "raw": {},
        "managed_files": {},
        "projection_state": {"status": "none", "pending_entries": {}, "last_successful_projection": None},
    }
    if not lock_path.exists() and not compose.is_reparse_or_symlink(lock_path):
        return empty_state
    if compose.is_reparse_or_symlink(lock_path):
        raise LockfileError("Lockfile .framework-lock.json must not be a symlink or reparse point")

    raw_bytes = lock_path.read_bytes()
    try:
        raw_data = json.loads(raw_bytes.decode("utf-8"))
    except Exception as exc:
        raise LockfileError(
            f"Corrupted .framework-lock.json ({exc}). Resolve or restore backup before updating."
        ) from exc

    if not isinstance(raw_data, dict):
        raise LockfileError("Corrupted .framework-lock.json: root must be a JSON object")

    schema_version = raw_data.get("schema_version")
    if schema_version is None:
        # Legacy v0.3.0 lockfile format
        for req_key in ("framework_version", "platforms", "managed_files"):
            if req_key not in raw_data:
                raise LockfileError(f"Malformed legacy .framework-lock.json: missing key '{req_key}'")
        raw_managed = raw_data.get("managed_files")
        raw_platforms = raw_data.get("platforms")
        if not isinstance(raw_managed, dict) or not isinstance(raw_platforms, list):
            raise LockfileError("Malformed legacy .framework-lock.json: invalid managed_files/platforms types")
        normalized_managed: Dict[str, Dict[str, object]] = {}
        for raw_rel, raw_hash in raw_managed.items():
            try:
                safe_rel = validate_safe_rel_path(str(raw_rel), label="lockfile path")
            except BootstrapSecurityError as exc:
                raise LockfileError(f"Unsafe path in .framework-lock.json: {exc}") from exc
            if not isinstance(raw_hash, str) or not SHA256_HEX_RE.match(raw_hash):
                raise LockfileError(f"Malformed SHA-256 hash in .framework-lock.json for '{safe_rel}'")
            normalized_managed[safe_rel] = {
                "ownership": "framework_managed",
                "source": None,
                "sha256": raw_hash.lower(),
                "platforms": sorted(str(p) for p in raw_platforms),
            }
        return {
            "exists": True,
            "version": "0.3.0",
            "raw_bytes": raw_bytes,
            "raw": raw_data,
            "managed_files": normalized_managed,
            "projection_state": {"status": "completed", "pending_entries": {}, "last_successful_projection": None},
        }

    if schema_version != LOCKFILE_SCHEMA_VERSION:
        raise LockfileError(
            f"Unsupported .framework-lock.json schema_version '{schema_version}'. Expected '{LOCKFILE_SCHEMA_VERSION}'."
        )

    for req_key in ("framework_version", "enabled_platforms", "optional_packs", "projection_state", "projected_skills", "managed_files"):
        if req_key not in raw_data:
            raise LockfileError(f"Corrupted v2 .framework-lock.json: missing key '{req_key}'")

    proj_state = raw_data.get("projection_state")
    raw_managed = raw_data.get("managed_files")
    if not isinstance(proj_state, dict) or not isinstance(raw_managed, dict):
        raise LockfileError("Corrupted v2 .framework-lock.json: invalid projection_state/managed_files")
    if proj_state.get("status") not in {"in_progress", "completed"}:
        raise LockfileError(f"Corrupted v2 .framework-lock.json: invalid projection_state.status '{proj_state.get('status')}'")
    pending_raw = proj_state.get("pending_entries", {})
    if not isinstance(pending_raw, dict):
        raise LockfileError("Corrupted v2 .framework-lock.json: invalid pending_entries")

    def _normalize_v2_map(src_map: Dict[str, object]) -> Dict[str, Dict[str, object]]:
        out: Dict[str, Dict[str, object]] = {}
        for raw_rel, entry in src_map.items():
            try:
                safe_rel = validate_safe_rel_path(str(raw_rel), label="lockfile path")
            except BootstrapSecurityError as exc:
                raise LockfileError(f"Unsafe path in .framework-lock.json: {exc}") from exc
            if not isinstance(entry, dict):
                raise LockfileError(f"Malformed lockfile entry for '{safe_rel}'")
            ownership = entry.get("ownership")
            sha_val = entry.get("sha256")
            plats = entry.get("platforms")
            if ownership not in VALID_OWNERSHIP_CLASSES:
                raise LockfileError(f"Invalid ownership '{ownership}' in .framework-lock.json for '{safe_rel}'")
            if not isinstance(sha_val, str) or not SHA256_HEX_RE.match(sha_val):
                raise LockfileError(f"Invalid SHA-256 hash in .framework-lock.json for '{safe_rel}'")
            if not isinstance(plats, list):
                raise LockfileError(f"Invalid platforms list in .framework-lock.json for '{safe_rel}'")
            normalized_entry: Dict[str, object] = {
                "ownership": ownership,
                "source": entry.get("source"),
                "sha256": sha_val.lower(),
                "platforms": sorted(str(p) for p in plats),
            }
            if entry.get("skill") is not None:
                normalized_entry["skill"] = str(entry["skill"])
            out[safe_rel] = normalized_entry
        return out

    normalized_managed = _normalize_v2_map(raw_managed)
    normalized_pending = _normalize_v2_map(pending_raw)
    return {
        "exists": True,
        "version": LOCKFILE_SCHEMA_VERSION,
        "raw_bytes": raw_bytes,
        "raw": raw_data,
        "managed_files": normalized_managed,
        "projection_state": {
            "status": proj_state["status"],
            "pending_entries": normalized_pending,
            "last_successful_projection": proj_state.get("last_successful_projection"),
        },
    }


def _build_lockfile_entry(meta: Dict[str, object], data_hash: str | None = None) -> Dict[str, object]:
    entry: Dict[str, object] = {
        "ownership": meta["ownership"],
        "source": meta.get("source"),
        "sha256": data_hash if data_hash is not None else sha256_bytes(bytes(meta["bytes"])),
        "platforms": sorted(str(p) for p in meta.get("platforms", [])),
    }
    if meta.get("skill") is not None:
        entry["skill"] = str(meta["skill"])
    return entry


def _build_v2_lock_payload(
    platforms: List[str],
    canonical_packs: List[str],
    normalized_stacks: List[str],
    canonical_digest: str,
    status: str,
    projected_skills: Dict[str, Dict[str, object]],
    managed_files: Dict[str, Dict[str, object]],
    last_successful: Dict[str, object] | None,
    pending_entries: Dict[str, Dict[str, object]],
) -> Dict[str, object]:
    if status == "completed":
        skill_names: Set[str] = set()
        for pdata in projected_skills.values():
            skill_names.update(str(s) for s in pdata.get("skills", []))
        projected_file_count = sum(
            1
            for v in managed_files.values()
            if v.get("ownership") in {"platform_projected_skill", "consumer_custom_skill"}
        )
        effective_last = {
            "framework_version": FRAMEWORK_VERSION,
            "enabled_platforms": sorted(set(platforms)),
            "projected_skill_count": len(skill_names),
            "projected_file_count": projected_file_count,
        }
    else:
        effective_last = last_successful

    return {
        "schema_version": LOCKFILE_SCHEMA_VERSION,
        "framework_version": FRAMEWORK_VERSION,
        "enabled_platforms": sorted(set(platforms)),
        "optional_packs": list(canonical_packs),
        "stacks": list(normalized_stacks),
        "projection_state": {
            "status": status,
            "canonical_digest": canonical_digest,
            "last_successful_projection": effective_last,
            "pending_entries": {k: pending_entries[k] for k in sorted(pending_entries.keys())},
        },
        "projected_skills": {k: projected_skills[k] for k in sorted(projected_skills.keys())},
        "managed_files": {k: managed_files[k] for k in sorted(managed_files.keys())},
    }


def _cleanup_empty_dirs(target_dir: Path, pruned_paths: List[str] | None = None) -> None:
    """Prune empty subdirectories bottom-up strictly inside managed skill/adapter roots."""
    target_resolved = target_dir.resolve()
    for base_rel in (".agents/skills", ".claude/skills", ".aief/skills/core", ".aief/skills/optional", "skills/optional"):
        base = target_dir / Path(base_rel)
        if not base.exists() or compose.is_reparse_or_symlink(base):
            continue
        for sub in sorted(base.rglob("*"), key=lambda p: len(p.parts), reverse=True):
            if sub.is_dir() and not compose.is_reparse_or_symlink(sub):
                try:
                    next(sub.iterdir())
                except StopIteration:
                    sub.rmdir()
        try:
            next(base.iterdir())
        except StopIteration:
            base.rmdir()

    # Clean empty parent adapter directories left behind by pruned files (never target_dir itself)
    if pruned_paths:
        candidates: Set[Path] = set()
        for rel in pruned_paths:
            parent = (target_dir / Path(rel)).parent
            while parent != target_dir and parent.resolve(strict=False).is_relative_to(target_resolved):
                candidates.add(parent)
                parent = parent.parent
        for d in sorted(candidates, key=lambda p: len(p.parts), reverse=True):
            if d.exists() and d.is_dir() and not compose.is_reparse_or_symlink(d):
                try:
                    next(d.iterdir())
                except StopIteration:
                    d.rmdir()


def _normalize_rule_filename(raw_name: str, fallback: str) -> str:
    """Normalize a user-provided custom rule filename into a safe single .md filename."""
    cleaned = raw_name.strip().replace("\\", "/")
    if not cleaned:
        return fallback
    if "/" in cleaned or cleaned in {".", ".."}:
        raise ValueError(f"Unsafe rule filename '{raw_name}': subdirectories are not allowed")
    if not cleaned.lower().endswith(".md"):
        cleaned = f"{cleaned}.md"
    return validate_safe_rel_path(cleaned, label="moved rule filename")


# Keys of `optionalSkillPacks` in the project configuration.
PACK_CONFIG_KEYS: Dict[str, str] = {
    "communication": "communication",
    "context-engineering": "contextEngineering",
    "agent-architecture": "agentArchitecture",
    "frontend-design": "frontendDesign",
    "growth-media": "growthMedia",
    "backend-dotnet": "backendDotnet",
}


def _packs_for_config(framework_root: Path, canonical_packs: List[str]) -> Dict[str, List[str]]:
    """List the skills of each selected pack, as the registry defines them."""
    registry = json.loads((framework_root / "skills" / "registry.json").read_text(encoding="utf-8"))
    return {
        key: [s["name"] for s in registry["skills"] if pack in canonical_packs and s["path"].startswith(f"{OPTIONAL_PACK_DIRS[pack]}/")]
        for pack, key in PACK_CONFIG_KEYS.items()
    }


@dataclass
class InstallPlan:
    """What an installation or update will do. Nothing is written until `_apply_plan`."""

    created: List[str] = field(default_factory=list)
    updated: List[str] = field(default_factory=list)
    unchanged: List[str] = field(default_factory=list)
    skipped_modified: List[str] = field(default_factory=list)
    pruned: List[str] = field(default_factory=list)
    conflicts_preserved: List[str] = field(default_factory=list)
    unknown_preserved: List[str] = field(default_factory=list)
    recovered: List[str] = field(default_factory=list)
    imported_files: List[str] = field(default_factory=list)
    moved_files: List[str] = field(default_factory=list)
    deleted_legacy: List[str] = field(default_factory=list)
    skipped_legacy: List[str] = field(default_factory=list)
    copied_external_skills: List[str] = field(default_factory=list)
    gitignore_missing: List[str] = field(default_factory=list)
    legacy_deletes: List[str] = field(default_factory=list)
    imported_entries: Dict[str, str] = field(default_factory=dict)
    in_memory_imported: List[Tuple[str, str]] = field(default_factory=list)
    writes_to_apply: List[Tuple[str, bytes]] = field(default_factory=list)  # framework files, recorded in the lock
    tier3_writes: List[Tuple[str, bytes]] = field(default_factory=list)  # files that then belong to the project
    prunes_to_apply: List[str] = field(default_factory=list)
    pending_entries_payload: Dict[str, Dict[str, object]] = field(default_factory=dict)
    new_managed_files: Dict[str, Dict[str, object]] = field(default_factory=dict)


def _plan_legacy_import(
    plan: InstallPlan,
    target_dir: Path,
    overlay_rel: str,
    is_isolated: bool,
    dry_run: bool,
    legacy_actions: Dict[str, str] | None,
    legacy_move_names: Dict[str, str] | None,
    no_import: bool,
    unify_external_skills: bool,
    move_external_rules: bool,
) -> None:
    """First installation in an existing project: copy, move, skip, or delete the instructions it already has."""
    for entry_rel, imp_name in LEGACY_INSTRUCTION_SOURCES:
        entry_path = target_dir / Path(entry_rel)
        if entry_path.exists() and not compose.is_reparse_or_symlink(entry_path) and entry_path.is_file():
            raw_entry = entry_path.read_text(encoding="utf-8").replace("\r\n", "\n")
            if "AUTO-GENERATED" not in raw_entry and raw_entry.strip():
                default_act = "skip" if no_import else "copy"
                action = str((legacy_actions or {}).get(entry_rel, default_act)).strip().lower()
                if action == "skip":
                    plan.skipped_legacy.append(entry_rel)
                    continue
                if action == "delete":
                    plan.imported_entries[entry_rel] = ""
                    plan.deleted_legacy.append(entry_rel)
                    plan.legacy_deletes.append(entry_rel)
                    continue
                if action == "move":
                    default_slug = "project-instructions.md"
                    raw_custom_name = (legacy_move_names or {}).get(entry_rel, "")
                    base_slug = _normalize_rule_filename(raw_custom_name, default_slug)
                    cand_rel = validate_safe_rel_path(f"{overlay_rel}/rules/{base_slug}", label="moved instruction")
                    if cand_rel in {p for p, _ in plan.tier3_writes}:
                        cand_rel = validate_safe_rel_path(
                            f"{overlay_rel}/rules/{Path(imp_name).stem}.md", label="moved instruction"
                        )
                    imp_rel = cand_rel
                    assert_safe_target_path(target_dir, imp_rel, label="moved destination")
                    plan.imported_entries[entry_rel] = imp_rel
                    if not (target_dir / Path(imp_rel)).exists():
                        plan.tier3_writes.append((imp_rel, raw_entry.encode("utf-8")))
                        plan.created.append(imp_rel)
                    plan.moved_files.append(f"{entry_rel} -> {imp_rel}")
                    plan.in_memory_imported.append((imp_rel, raw_entry.strip()))
                    plan.legacy_deletes.append(entry_rel)
                    continue
                imp_rel = validate_safe_rel_path(f"{overlay_rel}/imported/{imp_name}", label="imported instruction")
                assert_safe_target_path(target_dir, imp_rel, label="imported destination")
                plan.imported_entries[entry_rel] = imp_rel
                if not (target_dir / Path(imp_rel)).exists():
                    plan.tier3_writes.append((imp_rel, raw_entry.encode("utf-8")))
                    plan.created.append(imp_rel)
                    plan.imported_files.append(imp_rel)
                    plan.in_memory_imported.append((imp_rel, raw_entry.strip()))

    # Optional user-requested migration of pre-existing external skills / .agents/rules/
    if unify_external_skills and is_isolated:
        root_skills_dir = target_dir / "skills"
        if root_skills_dir.exists() and not compose.is_reparse_or_symlink(root_skills_dir):
            for ext_skill in sorted(root_skills_dir.glob("*/SKILL.md")):
                if compose.is_reparse_or_symlink(ext_skill):
                    continue
                skill_folder = ext_skill.parent
                dst_skill_dir = validate_safe_rel_path(f"{overlay_rel}/skills/{skill_folder.name}", label="custom skill import")
                plan.copied_external_skills.append(f"{skill_folder.relative_to(target_dir).as_posix()} -> {dst_skill_dir}")
                for item in sorted(skill_folder.rglob("*")):
                    if item.is_file() and not compose.is_reparse_or_symlink(item):
                        dst_item_rel = f"{dst_skill_dir}/{item.relative_to(skill_folder).as_posix()}"
                        dst_item_path = assert_safe_target_path(target_dir, dst_item_rel, label="custom skill file")
                        if not dry_run and not dst_item_path.exists():
                            atomic_write_bytes(dst_item_path, read_normalized_text_bytes(item))
                            plan.created.append(dst_item_rel)

    if move_external_rules:
        ext_rules_dir = target_dir / ".agents" / "rules"
        if ext_rules_dir.exists() and not compose.is_reparse_or_symlink(ext_rules_dir):
            for ext_rule in sorted(ext_rules_dir.glob("*.md")):
                if ext_rule.name == "framework-core.md" or compose.is_reparse_or_symlink(ext_rule) or not ext_rule.is_file():
                    continue
                ext_rel = ext_rule.relative_to(target_dir).as_posix()
                raw_rule = ext_rule.read_text(encoding="utf-8").replace("\r\n", "\n")
                if raw_rule.strip():
                    dst_rule_rel = validate_safe_rel_path(f"{overlay_rel}/rules/{ext_rule.name}", label="moved rule")
                    assert_safe_target_path(target_dir, dst_rule_rel, label="moved rule destination")
                    if not (target_dir / Path(dst_rule_rel)).exists():
                        plan.tier3_writes.append((dst_rule_rel, raw_rule.encode("utf-8")))
                        plan.created.append(dst_rule_rel)
                    plan.moved_files.append(f"{ext_rel} -> {dst_rule_rel}")
                    plan.in_memory_imported.append((dst_rule_rel, raw_rule.strip()))
                    plan.legacy_deletes.append(ext_rel)


def _plan_managed_files(
    plan: InstallPlan,
    target_dir: Path,
    desired_entries: Dict[str, Dict[str, object]],
    prev_managed: Dict[str, Dict[str, object]],
    pending_recovery: Dict[str, Dict[str, object]],
    update_mode: bool,
) -> None:
    """Compare the framework files with the disk and the lock: a file changed by the project is never overwritten."""
    # Classify obsolete lockfile entries not in desired plan
    for old_rel, old_entry in sorted(prev_managed.items()):
        if old_rel in desired_entries:
            continue
        old_path = target_dir / Path(old_rel)
        if not old_path.exists():
            continue
        if _is_prunable_path(old_rel, str(old_entry["ownership"])):
            if compose.file_matches_locked_hash(old_path, old_entry.get("sha256")):
                plan.pruned.append(old_rel)
                plan.prunes_to_apply.append(old_rel)
            else:
                plan.conflicts_preserved.append(old_rel)
                plan.skipped_modified.append(old_rel)
                preserved_entry = dict(old_entry)
                preserved_entry["ownership"] = "consumer_customized_generated"
                preserved_entry["platforms"] = []
                plan.new_managed_files[old_rel] = preserved_entry
        else:
            plan.new_managed_files[old_rel] = dict(old_entry)

    # Classify desired entries
    for dst_rel, meta in sorted(desired_entries.items()):
        src_bytes = bytes(meta["bytes"])
        src_hash = sha256_bytes(src_bytes)
        dst_path = target_dir / Path(dst_rel)
        desired_lock_entry = _build_lockfile_entry(meta, data_hash=src_hash)

        if not dst_path.exists():
            plan.created.append(dst_rel)
            plan.writes_to_apply.append((dst_rel, src_bytes))
            plan.pending_entries_payload[dst_rel] = desired_lock_entry
            plan.new_managed_files[dst_rel] = desired_lock_entry
            continue

        prev_entry = prev_managed.get(dst_rel)
        rec_entry = pending_recovery.get(dst_rel)

        if compose.file_matches_locked_hash(dst_path, src_hash):
            plan.unchanged.append(dst_rel)
            if rec_entry and compose.file_matches_locked_hash(dst_path, rec_entry.get("sha256")) and not prev_entry:
                plan.recovered.append(dst_rel)
            plan.new_managed_files[dst_rel] = desired_lock_entry
            continue

        # Interrupted bootstrap recovery: file matches pending_entry or previous locked hash
        recovered_unmodified = bool(
            rec_entry
            and (
                compose.file_matches_locked_hash(dst_path, rec_entry.get("sha256"))
                or (prev_entry and compose.file_matches_locked_hash(dst_path, prev_entry.get("sha256")))
            )
        )
        can_update_existing = bool(
            (update_mode and prev_entry and compose.file_matches_locked_hash(dst_path, prev_entry.get("sha256")))
            or recovered_unmodified
        )

        if can_update_existing:
            plan.updated.append(dst_rel)
            if recovered_unmodified:
                plan.recovered.append(dst_rel)
            plan.writes_to_apply.append((dst_rel, src_bytes))
            plan.pending_entries_payload[dst_rel] = desired_lock_entry
            plan.new_managed_files[dst_rel] = desired_lock_entry
        elif prev_entry or rec_entry:
            plan.skipped_modified.append(dst_rel)
            plan.conflicts_preserved.append(dst_rel)
            plan.new_managed_files[dst_rel] = dict(prev_entry if prev_entry else rec_entry)
        elif dst_rel in plan.imported_entries:
            plan.updated.append(dst_rel)
            plan.writes_to_apply.append((dst_rel, src_bytes))
            plan.pending_entries_payload[dst_rel] = desired_lock_entry
            plan.new_managed_files[dst_rel] = desired_lock_entry
        else:
            # Exists on disk with no prior lock provenance -> unknown_untracked, never overwrite
            plan.skipped_modified.append(dst_rel)
            plan.unknown_preserved.append(dst_rel)


def _plan_config(
    plan: InstallPlan,
    config_path: Path,
    layout: Dict[str, str],
    state_rel: str,
    platforms: List[str],
    effective_profile: str,
    language: Dict[str, object] | None,
    normalized_stacks: List[str],
    optional_packs_payload: Dict[str, List[str]],
    update_mode: bool,
) -> None:
    """Create the project configuration, or on update refresh only the values that this run sets."""
    config_rel, fw_prefix, target_dir = layout["config_rel"], layout["fw_prefix"], config_path.parents[layout["config_rel"].count("/")]
    if not config_path.exists():
        plan.created.append(config_rel)
        config_payload = {
            "$schema": "./core/schemas/framework-config.schema.json",
            "frameworkVersion": FRAMEWORK_VERSION,
            "projectName": target_dir.name,
            "workflowProfile": effective_profile,
            **({"language": language} if language else {}),
            "enabledPlatforms": platforms,
            "stacks": normalized_stacks,
            "optionalSkillPacks": optional_packs_payload,
            "disabled": {
                "skills": [],
                "agents": [],
                "phases": [],
                "gates": [],
                "mechanisms": [],
            },
            "customizations": {
                "overlayDir": str(layout["overlay_default"]),
                "promptInjectionMode": "inline",
                "inlineMaxBytes": 16384,
            },
            "qualityGates": {
                "requireTddRedGreen": True,
                "requireIndependentCodeReview": True,
                "requireGraphifyCheck": True,
            },
            "security": {
                "strixProfilePath": f"{fw_prefix}security/strix-profile.yaml",
            },
            "paths": {
                "specsDir": "docs/specs",
                "adrDir": "docs/adr",
                "plansDir": "docs/plans",
                "retrospectivesDir": "docs/retrospectives",
                "stateDir": state_rel,
            },
        }
        plan.tier3_writes.append((config_rel, (json.dumps(config_payload, indent=2) + "\n").encode("utf-8")))
    elif update_mode:
        try:
            existing_cfg = json.loads(config_path.read_text(encoding="utf-8"))
            changed = False
            if existing_cfg.get("frameworkVersion") != FRAMEWORK_VERSION:
                existing_cfg["frameworkVersion"] = FRAMEWORK_VERSION
                changed = True
            if existing_cfg.get("enabledPlatforms") != platforms:
                existing_cfg["enabledPlatforms"] = list(platforms)
                changed = True
            if existing_cfg.get("optionalSkillPacks") != optional_packs_payload:
                existing_cfg["optionalSkillPacks"] = optional_packs_payload
                changed = True
            if existing_cfg.get("workflowProfile") != effective_profile:
                existing_cfg["workflowProfile"] = effective_profile
                changed = True
            if language is not None and existing_cfg.get("language") != language:
                existing_cfg["language"] = language
                changed = True
            if normalized_stacks and existing_cfg.get("stacks") != normalized_stacks:
                existing_cfg["stacks"] = normalized_stacks
                changed = True
            if changed:
                plan.updated.append(config_rel)
                plan.tier3_writes.append((config_rel, (json.dumps(existing_cfg, indent=2) + "\n").encode("utf-8")))
            else:
                plan.unchanged.append(config_rel)
        except Exception:
            plan.unchanged.append(config_rel)
    else:
        plan.unchanged.append(config_rel)


def _plan_gitignore(
    plan: InstallPlan,
    target_dir: Path,
    framework_root: Path,
    normalized_stacks: List[str],
    is_isolated: bool,
    update_mode: bool,
    merge_gitignore: bool,
) -> None:
    """Create .gitignore when absent; otherwise report the missing rules, and add them only with consent."""
    gitignore_path = target_dir / ".gitignore"
    if normalized_stacks or gitignore_path.exists() or not update_mode:
        gitignore_content = _compose_stack_gitignore(framework_root, normalized_stacks, isolated=is_isolated)
        rec_gitignore_rel = ".aief/gitignore.recommended" if is_isolated else ".gitignore.framework-recommended"
        rec_gitignore_path = target_dir / Path(rec_gitignore_rel)

        if not gitignore_path.exists():
            plan.created.append(".gitignore")
            plan.tier3_writes.append((".gitignore", gitignore_content.encode("utf-8")))
        else:
            current_gi = gitignore_path.read_bytes()
            plan.gitignore_missing = _missing_gitignore_rules(current_gi.decode("utf-8-sig", errors="replace"), gitignore_content)
            if plan.gitignore_missing and merge_gitignore:
                plan.updated.append(".gitignore")
                plan.tier3_writes.append((".gitignore", _merge_gitignore(current_gi, plan.gitignore_missing)))
                plan.gitignore_missing = []
            else:
                plan.unchanged.append(".gitignore")
            rec_bytes = gitignore_content.encode("utf-8")
            if not rec_gitignore_path.exists():
                if plan.gitignore_missing:
                    plan.created.append(rec_gitignore_rel)
                    plan.tier3_writes.append((rec_gitignore_rel, rec_bytes))
            else:
                rec_current = rec_gitignore_path.read_bytes().replace(b"\r\n", b"\n")
                if rec_current != rec_bytes and rec_current.startswith(GITIGNORE_HEADER.encode("utf-8")):
                    plan.updated.append(rec_gitignore_rel)
                    plan.tier3_writes.append((rec_gitignore_rel, rec_bytes))
                else:
                    plan.unchanged.append(rec_gitignore_rel)


def _plan_state_files(
    plan: InstallPlan,
    target_dir: Path,
    state_rel: str,
    overlay_rel: str,
    effective_profile: str,
    normalized_stacks: List[str],
    is_isolated: bool,
    update_mode: bool,
    dry_run: bool,
) -> None:
    """Create the local state, the environment report, and the file for the project's own instructions when absent."""
    manifest_rel = f"{state_rel}/manifest.json"
    manifest_path = assert_safe_target_path(target_dir, manifest_rel, label="consumer state manifest")
    if not manifest_path.exists():
        plan.created.append(manifest_rel)
        manifest_payload = compose.build_initial_manifest_payload(
            project_name=target_dir.name,
            framework_version=FRAMEWORK_VERSION,
            workflow_profile=effective_profile,
        )
        plan.tier3_writes.append((manifest_rel, (json.dumps(manifest_payload, indent=2) + "\n").encode("utf-8")))
    else:
        plan.unchanged.append(manifest_rel)

    if is_isolated:
        aief_gi_rel = ".aief/.gitignore"
        aief_gi_path = target_dir / Path(aief_gi_rel)
        legacy_aief_gi = b"# Ephemeral framework runtime state\nstate/\nlock.json.tmp\n"
        default_aief_gi = (
            b"# Ephemeral framework runtime state & Python bytecode\n"
            b"state/\n"
            b"lock.json.tmp\n"
            b"__pycache__/\n"
            b"*.py[cod]\n"
        )
        if not aief_gi_path.exists():
            plan.created.append(aief_gi_rel)
            plan.tier3_writes.append((aief_gi_rel, default_aief_gi))
        elif update_mode and aief_gi_path.read_bytes().replace(b"\r\n", b"\n") == legacy_aief_gi:
            plan.updated.append(aief_gi_rel)
            plan.tier3_writes.append((aief_gi_rel, default_aief_gi))
        else:
            plan.unchanged.append(aief_gi_rel)

    for self_ignore_rel in compose.missing_self_ignores(target_dir, state_rel) if is_isolated else []:
        plan.created.append(self_ignore_rel)
        plan.tier3_writes.append((self_ignore_rel, compose.SELF_IGNORING_GITIGNORE))

    if normalized_stacks:
        preflight_rel = ".aief/ENVIRONMENT_PREFLIGHT.md" if is_isolated else "docs/ENVIRONMENT_PREFLIGHT.md"
        preflight_path = target_dir / Path(preflight_rel)
        if not preflight_path.exists():
            plan.created.append(preflight_rel)
            if not dry_run:
                pf_report = preflight.run_preflight_checks(normalized_stacks, project_root=target_dir)
                pf_md = preflight.render_preflight_markdown(pf_report)
                plan.tier3_writes.append((preflight_rel, pf_md.encode("utf-8")))
        else:
            plan.unchanged.append(preflight_rel)

    custom_inst_rel = validate_safe_rel_path(f"{overlay_rel}/instructions.md", label="custom instructions")
    custom_inst_path = assert_safe_target_path(target_dir, custom_inst_rel, label="custom instructions")
    if not custom_inst_path.exists():
        plan.created.append(custom_inst_rel)
        plan.tier3_writes.append((custom_inst_rel, compose.DEFAULT_CUSTOM_INSTRUCTIONS_TEMPLATE.encode("utf-8")))
    else:
        plan.unchanged.append(custom_inst_rel)


def _apply_plan(
    plan: InstallPlan,
    target_dir: Path,
    layout: Dict[str, str],
    state_rel: str,
    overlay_rel: str,
    desired_entries: Dict[str, Dict[str, object]],
    existing_lock: Dict[str, object],
    pending_recovery: Dict[str, Dict[str, object]],
    migrated_from: str | None,
    lock_payload,
) -> None:
    """Write the plan in three phases, so that an interrupted run can be recovered from the lock."""
    is_isolated = layout["mode"] == "isolated"
    lock_path = target_dir / Path(layout["lock_rel"])
    lock_backup_rel = f"{state_rel}/lock-backups/framework-lock-v0.3.0.json"
    final_lock_bytes = (json.dumps(lock_payload("completed", plan.new_managed_files, {}), indent=2) + "\n").encode("utf-8")
    target_dir.mkdir(parents=True, exist_ok=True)
    init_dirs = (
        [
            f"{state_rel}/handoffs",
            f"{state_rel}/session-handoffs",
            f"{state_rel}/scratch",
            f"{overlay_rel}/rules",
            f"{overlay_rel}/skills",
            f"{overlay_rel}/prompts",
        ]
        if is_isolated
        else [
            "docs/specs",
            "docs/adr",
            "docs/plans",
            "docs/retrospectives",
            f"{state_rel}/handoffs",
            f"{state_rel}/scratch",
        ]
    )
    for sub in init_dirs:
        assert_safe_target_path(target_dir, sub, label="init directory").mkdir(parents=True, exist_ok=True)

    # Back up v0.3.0 lockfile cleanly before upgrading to v2.0.0
    if migrated_from == "0.3.0" and existing_lock["raw_bytes"]:
        backup_path = assert_safe_target_path(target_dir, lock_backup_rel, label="lockfile backup")
        if not backup_path.exists():
            atomic_write_bytes(backup_path, bytes(existing_lock["raw_bytes"]))

    need_lock_write = not lock_path.exists() or existing_lock["raw_bytes"] != final_lock_bytes
    if plan.writes_to_apply or plan.prunes_to_apply or pending_recovery:
        # Phase 1: Flush intent lockfile (status = in_progress, pending_entries)
        intent_payload = lock_payload("in_progress", existing_lock["managed_files"], plan.pending_entries_payload)
        atomic_write_bytes(lock_path, (json.dumps(intent_payload, indent=2) + "\n").encode("utf-8"))

        # Phase 2: Atomic per-file writes and safe pruning
        for rel, data in plan.writes_to_apply:
            dst = assert_safe_target_path(target_dir, rel, label="write destination")
            atomic_write_bytes(dst, data)

        for old_rel in plan.prunes_to_apply:
            old_path = assert_safe_target_path(target_dir, old_rel, label="prune destination")
            if old_path.exists() and not compose.is_reparse_or_symlink(old_path):
                old_path.unlink()
        if plan.prunes_to_apply:
            _cleanup_empty_dirs(target_dir, plan.prunes_to_apply)

    for t3_rel, t3_bytes in plan.tier3_writes:
        dst = assert_safe_target_path(target_dir, t3_rel, label="tier3 destination")
        atomic_write_bytes(dst, t3_bytes)

    for del_rel in plan.legacy_deletes:
        if del_rel in desired_entries:
            continue
        del_path = assert_safe_target_path(target_dir, del_rel, label="legacy cleanup destination")
        if del_path.exists() and not compose.is_reparse_or_symlink(del_path):
            del_path.unlink()

    # Phase 3: Commit final completed lockfile only if needed (zero-write when idempotent)
    if need_lock_write or plan.writes_to_apply or plan.prunes_to_apply or pending_recovery:
        atomic_write_bytes(lock_path, final_lock_bytes)

    if plan.copied_external_skills:
        compose.compose_consumer(target_dir, dry_run=False)


def bootstrap_project(
    target_dir: Path,
    platforms: List[str],
    profile: str | None = None,
    optional_packs: List[str] | None = None,
    stacks: List[str] | None = None,
    update_mode: bool = False,
    dry_run: bool = False,
    framework_root: Path = FRAMEWORK_ROOT,
    legacy_actions: Dict[str, str] | None = None,
    legacy_move_names: Dict[str, str] | None = None,
    no_import: bool = False,
    unify_external_skills: bool = False,
    move_external_rules: bool = False,
    merge_gitignore: bool = False,
    language: Dict[str, object] | None = None,
) -> Dict[str, object]:
    """Bootstrap or update the framework in target_dir non-destructively using Lockfile v2.

    On update, profile and language replace the configured values only when given.
    """
    normalized_stacks = preflight.normalize_stacks(stacks or [])
    canonical_packs = normalize_optional_packs(optional_packs if optional_packs is not None else ["auto"], normalized_stacks)
    target_dir = target_dir.resolve()
    layout = compose.resolve_consumer_layout(target_dir)
    is_isolated = layout["mode"] == "isolated"
    lock_rel = str(layout["lock_rel"])
    config_rel = str(layout["config_rel"])

    config_path = target_dir / Path(config_rel)
    existing_cfg_for_plan: Dict[str, object] = {}
    if config_path.exists() and not compose.is_reparse_or_symlink(config_path):
        try:
            loaded_cfg = json.loads(config_path.read_text(encoding="utf-8"))
            if isinstance(loaded_cfg, dict):
                existing_cfg_for_plan = loaded_cfg
        except Exception:
            existing_cfg_for_plan = {}

    state_rel = compose.resolve_configured_state_dir(existing_cfg_for_plan, default_state_dir=str(layout["state_rel"]))
    assert_safe_target_path(target_dir, state_rel, label="paths.stateDir")

    lock_path = target_dir / Path(lock_rel)
    existing_lock = _load_existing_lockfile(lock_path)
    prev_managed: Dict[str, Dict[str, object]] = dict(existing_lock["managed_files"])
    proj_state = dict(existing_lock["projection_state"])
    pending_recovery: Dict[str, Dict[str, object]] = (
        dict(proj_state.get("pending_entries", {})) if proj_state.get("status") == "in_progress" else {}
    )
    migrated_from = "0.3.0" if (existing_lock["version"] == "0.3.0" and update_mode) else None

    plan = InstallPlan()
    preserved_external: List[str] = []

    controls_pre = compose.normalize_project_controls(
        existing_cfg_for_plan,
        default_overlay_dir=str(layout["overlay_default"]),
    )
    overlay_rel = str(controls_pre["customizations"]["overlayDir"])
    _assert_overlay_safe(target_dir, overlay_rel)

    if not existing_lock["exists"] and not update_mode:
        _plan_legacy_import(
            plan, target_dir, overlay_rel, is_isolated, dry_run,
            legacy_actions, legacy_move_names, no_import, unify_external_skills, move_external_rules,
        )  # fmt: skip

    configured_profile = existing_cfg_for_plan.get("workflowProfile") if update_mode else None
    effective_profile = profile or str(configured_profile or "standard")
    if language is not None:
        existing_cfg_for_plan = {**existing_cfg_for_plan, "language": compose.normalize_language(language)}
    if normalized_stacks:
        existing_cfg_for_plan = {**existing_cfg_for_plan, "stacks": normalized_stacks}
    desired_entries, projected_skills_summary = collect_managed_plan_details(
        framework_root,
        platforms,
        canonical_packs,
        target_dir=target_dir,
        config_data=existing_cfg_for_plan,
        profile=effective_profile,
        extra_imported=plan.in_memory_imported,
        layout=layout,
    )
    if is_isolated:
        root_skills_dir = target_dir / "skills"
        if root_skills_dir.exists() and not compose.is_reparse_or_symlink(root_skills_dir):
            for ext_skill in sorted(root_skills_dir.glob("*/SKILL.md")):
                preserved_external.append(ext_skill.relative_to(target_dir).as_posix())
    agents_rules_dir = target_dir / ".agents" / "rules"
    if agents_rules_dir.exists() and not compose.is_reparse_or_symlink(agents_rules_dir):
        for ext_rule in sorted(agents_rules_dir.glob("*.md")):
            ext_rel = ext_rule.relative_to(target_dir).as_posix()
            if ext_rel not in desired_entries and ext_rel not in plan.legacy_deletes:
                preserved_external.append(ext_rel)
    canonical_digest = sync_adapters.compute_canonical_digest(framework_root)

    # Pre-validate safety on all desired paths and any existing lockfile paths
    for rel in desired_entries:
        assert_safe_target_path(target_dir, rel, label="planned destination")
    for rel in prev_managed:
        assert_safe_target_path(target_dir, rel, label="locked file")
    for rel in pending_recovery:
        assert_safe_target_path(target_dir, rel, label="pending recovery path")

    claude_permissions_missing: List[str] = []
    settings_entry, settings_path = desired_entries.get(".claude/settings.json"), target_dir / ".claude" / "settings.json"
    if settings_entry and settings_path.is_file():
        if not compose.file_matches_locked_hash(settings_path, prev_managed.get(".claude/settings.json", {}).get("sha256")):
            claude_permissions_missing = _missing_claude_permissions(settings_path.read_bytes(), bytes(settings_entry["bytes"]))

    _plan_managed_files(plan, target_dir, desired_entries, prev_managed, pending_recovery, update_mode)
    _plan_config(
        plan, config_path, layout, state_rel, platforms, effective_profile, language,
        normalized_stacks, _packs_for_config(framework_root, canonical_packs), update_mode,
    )  # fmt: skip
    _plan_state_files(
        plan, target_dir, state_rel, overlay_rel, effective_profile, normalized_stacks, is_isolated, update_mode, dry_run
    )
    _plan_gitignore(plan, target_dir, framework_root, normalized_stacks, is_isolated, update_mode, merge_gitignore)

    def lock_payload(status: str, managed: Dict[str, Dict[str, object]], pending: Dict[str, Dict[str, object]]) -> Dict[str, object]:
        return _build_v2_lock_payload(
            platforms=platforms,
            canonical_packs=canonical_packs,
            normalized_stacks=normalized_stacks,
            canonical_digest=canonical_digest,
            status=status,
            projected_skills=projected_skills_summary,
            managed_files=managed,
            last_successful=proj_state.get("last_successful_projection"),  # type: ignore[arg-type]
            pending_entries=pending,
        )

    if not dry_run:
        _apply_plan(
            plan, target_dir, layout, state_rel, overlay_rel, desired_entries, existing_lock, pending_recovery, migrated_from, lock_payload
        )

    return {
        "created": plan.created,
        "updated": plan.updated,
        "unchanged": plan.unchanged,
        "skipped_modified": plan.skipped_modified,
        "gitignore_missing": plan.gitignore_missing,
        "language_missing": language is None and not existing_cfg_for_plan.get("language"),
        "claude_permissions_missing": claude_permissions_missing,
        "pruned": plan.pruned,
        "conflicts_preserved": plan.conflicts_preserved,
        "unknown_preserved": plan.unknown_preserved,
        "recovered": plan.recovered,
        "imported": plan.imported_files,
        "moved": plan.moved_files,
        "deleted_legacy": plan.deleted_legacy,
        "skipped_legacy": plan.skipped_legacy,
        "copied_external_skills": plan.copied_external_skills,
        "preserved_external": preserved_external,
        "migrated_from": migrated_from,
        "layout": layout["mode"],
    }


def parse_csv_list(raw: str, allowed: Set[str], flag_name: str) -> List[str]:
    if not raw.strip():
        return []
    items = [p.strip() for p in raw.split(",") if p.strip()]
    invalid = [p for p in items if p not in allowed]
    if invalid:
        raise ValueError(f"Invalid value(s) for {flag_name}: {invalid}. Allowed: {sorted(allowed)}")
    return items


def detect_project_stacks(target_dir: Path) -> List[str]:
    """Auto-detect technology stacks (.NET, Node/Angular, Python) from repository files."""
    if not target_dir.exists():
        return []
    detected: List[str] = []
    skip_dirs = {".git", "node_modules", "bin", "obj", "dist", ".angular", "__pycache__"}

    # Check root and immediate child directories cleanly without deep scanning
    candidates: List[Path] = [target_dir]
    try:
        for child in sorted(target_dir.iterdir()):
            if child.is_dir() and child.name not in skip_dirs and not compose.is_reparse_or_symlink(child):
                candidates.append(child)
    except OSError:
        pass

    has_dotnet = False
    has_angular = False
    has_react = False
    has_vue = False
    has_node = False
    has_python = False
    has_rust = False
    has_go = False
    has_jvm = False
    for d in candidates:
        try:
            for item in d.iterdir():
                if not item.is_file():
                    continue
                if item.suffix.lower() in {".sln", ".csproj", ".fsproj"}:
                    has_dotnet = True
                elif item.name == "angular.json":
                    has_angular = True
                    has_node = True
                elif item.name == "package.json":
                    has_node = True
                    try:
                        pkg = json.loads(item.read_text(encoding="utf-8-sig"))
                        if isinstance(pkg, dict):
                            deps = {
                                **(pkg.get("dependencies") if isinstance(pkg.get("dependencies"), dict) else {}),
                                **(pkg.get("devDependencies") if isinstance(pkg.get("devDependencies"), dict) else {}),
                            }
                            if "@angular/core" in deps:
                                has_angular = True
                            if "react" in deps or "next" in deps:
                                has_react = True
                            if "vue" in deps or "nuxt" in deps:
                                has_vue = True
                    except (OSError, ValueError):
                        pass
                elif item.name in {"pyproject.toml", "requirements.txt", "setup.py"}:
                    has_python = True
                elif item.name == "Cargo.toml":
                    has_rust = True
                elif item.name == "go.mod":
                    has_go = True
                elif item.name in {"pom.xml", "build.gradle", "build.gradle.kts"}:
                    has_jvm = True
        except OSError:
            continue

    if has_dotnet:
        detected.append("dotnet")
    if has_angular:
        detected.append("node-angular")
    if has_react:
        detected.append("node-react")
    if has_vue:
        detected.append("node-vue")
    if has_node and not (has_angular or has_react or has_vue):
        detected.append("node-web")
    if has_python:
        detected.append("python")
    if has_rust:
        detected.append("rust")
    if has_go:
        detected.append("go")
    if has_jvm:
        detected.append("java-kotlin")
    return detected


def discover_workspace_context(target_dir: Path) -> Dict[str, object]:
    """Read-only pre-flight discovery of stacks, legacy AI entry files, and external skills/rules."""
    target_dir = target_dir.resolve()
    legacy_items: List[Dict[str, object]] = []
    seen_hashes: Dict[str, str] = {}

    for entry_rel, imp_name in LEGACY_INSTRUCTION_SOURCES:
        entry_path = target_dir / Path(entry_rel)
        if not entry_path.exists() or compose.is_reparse_or_symlink(entry_path) or not entry_path.is_file():
            continue
        raw_entry = entry_path.read_text(encoding="utf-8").replace("\r\n", "\n")
        if "AUTO-GENERATED" in raw_entry or not raw_entry.strip():
            continue
        digest = sha256_bytes(raw_entry.strip().encode("utf-8"))
        dup_of = seen_hashes.get(digest)
        if dup_of is None:
            seen_hashes[digest] = entry_rel
        legacy_items.append(
            {
                "rel": entry_rel,
                "imp_name": imp_name,
                "lines": len(raw_entry.strip().splitlines()),
                "sha256": digest,
                "duplicate_of": dup_of,
            }
        )

    external_skills: List[str] = []
    root_skills_dir = target_dir / "skills"
    if root_skills_dir.exists() and not compose.is_reparse_or_symlink(root_skills_dir):
        for ext_skill in sorted(root_skills_dir.glob("*/SKILL.md")):
            if not compose.is_reparse_or_symlink(ext_skill):
                external_skills.append(ext_skill.relative_to(target_dir).as_posix())

    external_rules: List[str] = []
    ext_rules_dir = target_dir / ".agents" / "rules"
    if ext_rules_dir.exists() and not compose.is_reparse_or_symlink(ext_rules_dir):
        for ext_rule in sorted(ext_rules_dir.glob("*.md")):
            if ext_rule.name != "framework-core.md" and not compose.is_reparse_or_symlink(ext_rule):
                external_rules.append(ext_rule.relative_to(target_dir).as_posix())

    return {
        "stacks": detect_project_stacks(target_dir),
        "legacy_instructions": legacy_items,
        "external_skills": external_skills,
        "external_rules": external_rules,
        "has_existing_install": (target_dir / ".aief" / "lock.json").exists()
        or (target_dir / ".framework-lock.json").exists(),
    }


def _parse_wizard_selection(
    raw_answer: str,
    ordered_choices: List[str],
    default_choices: List[str],
    *,
    allow_none: bool = False,
) -> List[str] | None:
    """Parse numbered ('1,5'), name ('antigravity,gemini-cli'), 'all', or 'none' CLI selections."""
    cleaned = raw_answer.strip().lower()
    if not cleaned:
        return list(default_choices)
    if cleaned == "all":
        return list(ordered_choices)
    if allow_none and cleaned == "none":
        return []
    selected: List[str] = []
    for token in [p.strip() for p in cleaned.split(",") if p.strip()]:
        if token.isdigit():
            idx = int(token) - 1
            if 0 <= idx < len(ordered_choices):
                val = ordered_choices[idx]
                if val not in selected:
                    selected.append(val)
                continue
            return None
        if token in ordered_choices:
            if token not in selected:
                selected.append(token)
            continue
        return None
    return selected if selected else None


def _stdin_is_terminal() -> bool:
    """Like sys.stdin.isatty(), but False for the Windows NUL device, which isatty() reports as a terminal."""
    if not sys.stdin or not sys.stdin.isatty():
        return False
    if os.name != "nt":
        return True
    try:
        import ctypes
        import msvcrt

        mode = ctypes.c_ulong()
        handle = ctypes.c_void_p(msvcrt.get_osfhandle(sys.stdin.fileno()))
        return bool(ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)))
    except (OSError, ValueError, AttributeError):
        return False


def _enable_windows_ansi() -> bool:
    """Best-effort enablement of VT100 ANSI escapes on Windows consoles."""
    if os.name != "nt":
        return True
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        if not (mode.value & 0x0004):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)
        return True
    except Exception:
        return bool(os.environ.get("WT_SESSION") or os.environ.get("TERM_PROGRAM"))


def _read_tui_key() -> str:
    """Read a single normalized navigation key (UP, DOWN, SPACE, ALL, ENTER, ESC, 1-9)."""
    if os.name == "nt":
        import msvcrt

        ch = msvcrt.getwch()  # type: ignore[attr-defined]
        if ch == "\x03":
            raise KeyboardInterrupt
        if ch in ("\x00", "\xe0"):
            nxt = msvcrt.getwch()  # type: ignore[attr-defined]
            return {"H": "UP", "P": "DOWN"}.get(nxt, "")
        if ch == "\x1b":
            if msvcrt.kbhit():  # type: ignore[attr-defined]
                seq = msvcrt.getwch()  # type: ignore[attr-defined]
                if seq in ("[", "O") and msvcrt.kbhit():  # type: ignore[attr-defined]
                    code = msvcrt.getwch()  # type: ignore[attr-defined]
                    return {"A": "UP", "B": "DOWN"}.get(code, "")
            return "ESC"
    else:
        import select
        import termios
        import tty

        fd = sys.stdin.fileno()
        old_attrs = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            ch = sys.stdin.read(1)
            if ch == "\x03":
                raise KeyboardInterrupt
            if ch == "\x1b":
                if select.select([sys.stdin], [], [], 0.05)[0]:
                    seq = sys.stdin.read(1)
                    if seq in ("[", "O") and select.select([sys.stdin], [], [], 0.05)[0]:
                        code = sys.stdin.read(1)
                        return {"A": "UP", "B": "DOWN"}.get(code, "")
                return "ESC"
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_attrs)

    if ch in ("\r", "\n"):
        return "ENTER"
    if ch == " ":
        return "SPACE"
    if ch in ("a", "A"):
        return "ALL"
    if "1" <= ch <= "9":
        return ch
    return ""


def _tui_render_lines(lines: List[str], prev_count: int, stream=None) -> int:
    """Redraw TUI option lines in-place cleanly without clearing scrollback."""
    out = stream if stream is not None else sys.stdout
    if prev_count > 0:
        out.write(f"\x1b[{prev_count}A\r\x1b[J")
    out.write("\n".join(lines) + "\n")
    out.flush()
    return len(lines)


def _tui_multiselect(
    title: str,
    choices: List[str],
    preselected: Set[str] | None = None,
    *,
    min_selected: int = 0,
    key_fn=None,
    stream=None,
) -> List[str] | None:
    """Interactive arrow-key checkbox selector returning chosen items, or None on cancel."""
    out = stream if stream is not None else sys.stdout
    selected = set(preselected) if preselected is not None else set(choices)
    cursor = 0
    hint = ""
    prev_lines = 0
    next_key = key_fn or _read_tui_key
    is_interactive_tty = key_fn is None and sys.stdout.isatty()
    if is_interactive_tty:
        out.write("\x1b[?25l")
        out.flush()
    try:
        while True:
            rows = [
                f"\x1b[1;36m?\x1b[0m \x1b[1m{title}\x1b[0m  \x1b[2m(↑/↓ move, Space toggle, a all/none, Enter confirm)\x1b[0m"
            ]
            for idx, item in enumerate(choices):
                pointer = "\x1b[36m❯\x1b[0m" if idx == cursor else " "
                checked = "\x1b[32m[x]\x1b[0m" if item in selected else "\x1b[2m[ ]\x1b[0m"
                label = f"\x1b[1m{item}\x1b[0m" if idx == cursor else item
                rows.append(f"  {pointer} {checked} {label}")
            if hint:
                rows.append(f"  \x1b[33m{hint}\x1b[0m")
            prev_lines = _tui_render_lines(rows, prev_lines, stream=out)

            k = next_key()
            hint = ""
            if k == "UP":
                cursor = (cursor - 1) % len(choices)
            elif k == "DOWN":
                cursor = (cursor + 1) % len(choices)
            elif k == "SPACE":
                cur_val = choices[cursor]
                if cur_val in selected:
                    selected.remove(cur_val)
                else:
                    selected.add(cur_val)
            elif k == "ALL":
                selected = set() if len(selected) == len(choices) else set(choices)
            elif k == "ENTER":
                ordered = [c for c in choices if c in selected]
                if len(ordered) < min_selected:
                    hint = f"Select at least {min_selected} option(s)."
                    continue
                summary = ", ".join(ordered) if ordered else "none"
                _tui_render_lines([f"\x1b[32m✓\x1b[0m \x1b[1m{title}:\x1b[0m \x1b[36m{summary}\x1b[0m"], prev_lines, stream=out)
                return ordered
            elif k == "ESC":
                _tui_render_lines([f"\x1b[31m✗\x1b[0m {title}: cancelled"], prev_lines, stream=out)
                return None
    except KeyboardInterrupt:
        _tui_render_lines([f"\x1b[31m✗\x1b[0m {title}: cancelled"], prev_lines, stream=out)
        return None
    finally:
        if is_interactive_tty:
            out.write("\x1b[?25h")
            out.flush()


def _tui_select(
    title: str,
    options: List[Tuple[str, str]],
    default_index: int = 0,
    *,
    key_fn=None,
    stream=None,
) -> str | None:
    """Interactive arrow-key single selector returning chosen value, or None on cancel."""
    out = stream if stream is not None else sys.stdout
    cursor = max(0, min(default_index, len(options) - 1))
    prev_lines = 0
    next_key = key_fn or _read_tui_key
    is_interactive_tty = key_fn is None and sys.stdout.isatty()
    if is_interactive_tty:
        out.write("\x1b[?25l")
        out.flush()
    try:
        while True:
            rows = [
                f"\x1b[1;36m?\x1b[0m \x1b[1m{title}\x1b[0m  \x1b[2m(↑/↓ move, Enter confirm)\x1b[0m"
            ]
            for idx, (_val, label) in enumerate(options):
                pointer = "\x1b[36m❯\x1b[0m" if idx == cursor else " "
                bullet = "\x1b[32m●\x1b[0m" if idx == cursor else "\x1b[2m○\x1b[0m"
                txt = f"\x1b[1m{label}\x1b[0m" if idx == cursor else label
                rows.append(f"  {pointer} {bullet} {txt}")
            prev_lines = _tui_render_lines(rows, prev_lines, stream=out)

            k = next_key()
            if k == "UP":
                cursor = (cursor - 1) % len(options)
            elif k == "DOWN":
                cursor = (cursor + 1) % len(options)
            elif k.isdigit() and 1 <= int(k) <= len(options):
                cursor = int(k) - 1
                chosen_val, chosen_lbl = options[cursor]
                _tui_render_lines([f"\x1b[32m✓\x1b[0m \x1b[1m{title}:\x1b[0m \x1b[36m{chosen_lbl}\x1b[0m"], prev_lines, stream=out)
                return chosen_val
            elif k == "ENTER":
                chosen_val, chosen_lbl = options[cursor]
                _tui_render_lines([f"\x1b[32m✓\x1b[0m \x1b[1m{title}:\x1b[0m \x1b[36m{chosen_lbl}\x1b[0m"], prev_lines, stream=out)
                return chosen_val
            elif k == "ESC":
                _tui_render_lines([f"\x1b[31m✗\x1b[0m {title}: cancelled"], prev_lines, stream=out)
                return None
    except KeyboardInterrupt:
        _tui_render_lines([f"\x1b[31m✗\x1b[0m {title}: cancelled"], prev_lines, stream=out)
        return None
    finally:
        if is_interactive_tty:
            out.write("\x1b[?25h")
            out.flush()


def parse_language_option(raw: str) -> Dict[str, object]:
    """Parse interface=it+en,code=en,docs=it; code defaults to en, docs to the main interface language."""
    parts = dict(part.split("=", 1) for part in raw.replace(" ", "").split(",") if "=" in part)
    if "interface" not in parts or set(parts) - {"interface", "code", "docs"}:
        raise ValueError("--language expects interface=<code>[+<code>...][,code=<code>][,docs=<code>], e.g. interface=it+en,code=en,docs=it")
    interface = list(dict.fromkeys(parts["interface"].split("+")))
    language = {"interface": interface, "code": parts.get("code", "en"), "docs": parts.get("docs", interface[0])}
    return compose.normalize_language(language)  # type: ignore[return-value]


def _ask_language(read_line, emit) -> Dict[str, object]:
    """Ask for the project languages until the answers are valid."""
    emit("\nProject languages (codes such as it, en, pt-BR):")
    while True:
        interface = read_line("  Interface, main one first; more than one makes the project multilingual (e.g. it or it,en): ").strip()
        main = interface.split(",")[0].strip()
        code = read_line("  Code and comments [en]: ").strip() or "en"
        docs = read_line(f"  Documents [{main}]: ").strip() or main
        try:
            return parse_language_option(f"interface={interface.replace(',', '+')},code={code},docs={docs}")
        except ValueError as exc:
            emit(f"  {exc}")


def run_interactive_init_wizard(
    target_dir: Path,
    *,
    cli_platforms: List[str] | None = None,
    cli_optional_packs: List[str] | None = None,
    cli_language: Dict[str, object] | None = None,
    no_import: bool = False,
    input_fn=None,
    output_fn=None,
    key_fn=None,
) -> Dict[str, object] | None:
    """Run an interactive pre-flight discovery & choice wizard for fresh `aief init`."""
    use_tui = (
        key_fn is not None
        or (input_fn is None and output_fn is None and sys.stdin.isatty() and sys.stdout.isatty() and _enable_windows_ansi())
    )
    read_line = input_fn if input_fn is not None else input
    emit = output_fn if output_fn is not None else print

    ctx = discover_workspace_context(target_dir)
    stacks: List[str] = list(ctx["stacks"])  # type: ignore[arg-type]
    legacy_items: List[Dict[str, object]] = list(ctx["legacy_instructions"])  # type: ignore[arg-type]
    external_skills: List[str] = list(ctx["external_skills"])  # type: ignore[arg-type]
    external_rules: List[str] = list(ctx["external_rules"])  # type: ignore[arg-type]

    emit(f"\n=== AI Engineering Framework Interactive Setup ({target_dir.resolve()}) ===")
    emit(f"  Stacks detected:      {', '.join(stacks) if stacks else 'none'}")
    emit(f"  Legacy instructions:  {len(legacy_items)} found")
    for item in legacy_items:
        dup_note = f" [DUPLICATE CONTENT of {item['duplicate_of']}]" if item["duplicate_of"] else ""
        emit(f"    - {item['rel']} ({item['lines']} lines){dup_note}")
    if external_skills:
        emit(f"  External skills:      {', '.join(external_skills)}")
    if external_rules:
        emit(f"  External .agents/rules: {', '.join(external_rules)}")
    emit("")

    if cli_platforms is not None:
        platforms = list(cli_platforms)
    elif use_tui:
        picked = _tui_multiselect(
            "Target platforms",
            list(ALL_PLATFORMS),
            preselected=set(ALL_PLATFORMS),
            min_selected=1,
            key_fn=key_fn,
        )
        if picked is None:
            return None
        platforms = picked
    else:
        emit("[1] Target platforms (comma numbers/names or 'all'; Enter = all):")
        for idx, pid in enumerate(ALL_PLATFORMS, start=1):
            emit(f"  {idx}. {pid}")
        while True:
            ans = read_line("  Select platforms [all]: ")
            picked = _parse_wizard_selection(ans, ALL_PLATFORMS, ALL_PLATFORMS)
            if picked is not None:
                platforms = picked
                break
            emit("  Invalid selection. Enter numbers (e.g. 1,5), names, or 'all'.")

    pack_order = [
        "communication",
        "context-engineering",
        "agent-architecture",
        "frontend-design",
        "growth-media",
        "backend-dotnet",
    ]
    recommended = recommended_packs(stacks)
    if cli_optional_packs is not None:
        optional_packs = list(cli_optional_packs)
    elif use_tui:
        picked = _tui_multiselect(
            "Optional skill packs (recommended ones are selected)",
            pack_order,
            preselected=set(recommended),
            min_selected=0,
            key_fn=key_fn,
        )
        if picked is None:
            return None
        optional_packs = picked
    else:
        emit("\n[2] Optional skill packs (comma numbers/names, 'all', or 'none'; Enter = recommended for this project):")
        for idx, pk in enumerate(pack_order, start=1):
            emit(f"  {idx}. {pk}{' (recommended)' if pk in recommended else ''}")
        while True:
            ans = read_line("  Select packs [recommended]: ")
            picked = _parse_wizard_selection(ans, pack_order, recommended, allow_none=True)
            if picked is not None:
                optional_packs = picked
                break
            emit("  Invalid selection. Enter numbers, pack names, 'all', or 'none'.")

    legacy_actions: Dict[str, str] = {}
    legacy_move_names: Dict[str, str] = {}
    used_move_names: Set[str] = set()
    if legacy_items and not no_import:
        if len(legacy_items) >= 2:
            emit("\nMultiple legacy instruction files detected — choose how to handle each:")
        legacy_opts = [
            ("copy", "Copy to .aief/custom/imported/ (keep original untouched)"),
            ("move", "Move to .aief/custom/rules/ and remove old file (single source)"),
            ("skip", "Skip / do not import"),
            ("delete", "Delete old file without importing"),
        ]
        action_map = {"1": "copy", "copy": "copy", "2": "move", "move": "move", "3": "skip", "skip": "skip", "4": "delete", "delete": "delete"}
        for item in legacy_items:
            rel = str(item["rel"])
            dup_hint = f" [duplicate of {item['duplicate_of']}]" if item["duplicate_of"] else ""
            if use_tui:
                def_idx = 2 if item["duplicate_of"] else 0
                chosen = _tui_select(
                    f"Action for {rel}{dup_hint}",
                    legacy_opts,
                    default_index=def_idx,
                    key_fn=key_fn,
                )
                if chosen is None:
                    return None
                legacy_actions[rel] = chosen
            else:
                default_choice = "3" if item["duplicate_of"] else "1"
                emit(f"\n  File: {rel}{dup_hint}")
                for idx, (_val, lbl) in enumerate(legacy_opts, start=1):
                    emit(f"    {idx}. {lbl}")
                while True:
                    ans = read_line(f"  Action for {rel} [{default_choice}]: ").strip().lower() or default_choice
                    if ans in action_map:
                        legacy_actions[rel] = action_map[ans]
                        break
                    emit("  Invalid choice. Enter 1, 2, 3, or 4.")

            if legacy_actions[rel] == "move":
                fallback_name = (
                    "project-instructions.md"
                    if "project-instructions.md" not in used_move_names
                    else f"{Path(str(item['imp_name'])).stem}.md"
                )
                while True:
                    raw_rename = read_line(f"  Rule filename in .aief/custom/rules/ [{fallback_name}]: ")
                    try:
                        chosen_name = _normalize_rule_filename(raw_rename, fallback_name)
                    except ValueError as exc:
                        emit(f"  {exc}")
                        continue
                    legacy_move_names[rel] = chosen_name
                    used_move_names.add(chosen_name)
                    break

    unify_external_skills = False
    if external_skills:
        if use_tui:
            chosen = _tui_select(
                "External skills in skills/",
                [
                    ("keep", "Keep untouched in skills/ (default)"),
                    ("unify", "Also copy into .aief/custom/skills/ for all enabled agents"),
                ],
                default_index=0,
                key_fn=key_fn,
            )
            if chosen is None:
                return None
            unify_external_skills = chosen == "unify"
        else:
            emit("\n[4] External project skills detected in skills/:")
            emit("    1. Keep untouched in skills/ (default)")
            emit("    2. Also copy into .aief/custom/skills/ so all enabled agents load them")
            ans = read_line("  Choice [1]: ").strip().lower() or "1"
            unify_external_skills = ans in {"2", "copy", "unify", "yes", "y"}

    move_external_rules = False
    if external_rules:
        if use_tui:
            chosen = _tui_select(
                "External rules in .agents/rules/",
                [
                    ("keep", "Keep untouched in .agents/rules/ (Antigravity-only, default)"),
                    ("move", "Move into .aief/custom/rules/ and remove old (all agents, no 2x)"),
                ],
                default_index=0,
                key_fn=key_fn,
            )
            if chosen is None:
                return None
            move_external_rules = chosen == "move"
        else:
            emit("\n[5] External .agents/rules/ files detected:")
            emit("    1. Keep untouched in .agents/rules/ (Antigravity-only, default)")
            emit("    2. Move into .aief/custom/rules/ and remove old (shared via AGENTS.md, no 2x)")
            ans = read_line("  Choice [1]: ").strip().lower() or "1"
            move_external_rules = ans in {"2", "move", "yes", "y"}

    merge_gitignore = False
    gitignore_path = target_dir / ".gitignore"
    if gitignore_path.is_file():
        missing_rules = _missing_gitignore_rules(
            gitignore_path.read_text(encoding="utf-8-sig", errors="replace"),
            _compose_stack_gitignore(SCRIPT_DIR.parent, stacks),
        )
        if missing_rules:
            emit(f"\n[6] Your .gitignore lacks {len(missing_rules)} recommended rule(s): {', '.join(missing_rules)}")
            if use_tui:
                chosen = _tui_select(
                    "Add them to your .gitignore? Your own rules keep priority.",
                    [("no", "No — leave .gitignore untouched"), ("yes", "Yes — add the missing rules")],
                    default_index=0,
                    key_fn=key_fn,
                )
                if chosen is None:
                    return None
                merge_gitignore = chosen == "yes"
            else:
                merge_gitignore = read_line("  Add them? Your own rules keep priority. [y/N]: ").strip().lower() in {"y", "yes"}

    language = cli_language or _ask_language(read_line, emit)

    emit("\n--- Setup Summary ---")
    emit(f"  Languages:            interface {', '.join(language['interface'])}; code {language['code']}; documents {language['docs']}")  # type: ignore[arg-type]
    emit(f"  Platforms:            {', '.join(platforms)}")
    emit(f"  Optional packs:       {', '.join(optional_packs) if optional_packs else 'none'}")
    if legacy_actions:
        actions_summary = ", ".join(
            f"{k}=move({legacy_move_names.get(k, 'project-instructions.md')})" if v == "move" else f"{k}={v}"
            for k, v in legacy_actions.items()
        )
        emit(f"  Legacy instructions:  {actions_summary}")
    if external_skills:
        emit(f"  External skills:      {'copy to .aief/custom/skills/' if unify_external_skills else 'keep untouched'}")
    if external_rules:
        emit(f"  External rules:       {'move to .aief/custom/rules/' if move_external_rules else 'keep untouched'}")

    if use_tui:
        confirm_val = _tui_select(
            "Proceed with installation?",
            [("yes", "Yes — apply configuration"), ("no", "No — cancel without modifying files")],
            default_index=0,
            key_fn=key_fn,
        )
        if confirm_val != "yes":
            return None
    else:
        confirm = read_line("Proceed with installation? [Y/n]: ").strip().lower()
        if confirm in {"n", "no"}:
            return None

    return {
        "platforms": platforms,
        "optional_packs": optional_packs,
        "legacy_actions": legacy_actions,
        "legacy_move_names": legacy_move_names,
        "unify_external_skills": unify_external_skills,
        "move_external_rules": move_external_rules,
        "merge_gitignore": merge_gitignore,
        "language": language,
    }


def _pack_note(packs: List[str], stacks: List[str], update_mode: bool) -> str:
    """Say which packs were left out, or on update how the installed ones differ from those the stack needs."""
    left_out = [p for p in OPTIONAL_PACK_DIRS if p not in packs]
    if not update_mode:
        return f"  Packs left out:     {', '.join(left_out)} (add one with --update --optional-packs auto,<name>)" if left_out else ""
    recommended = recommended_packs(stacks)
    missing = [p for p in recommended if p not in packs]
    unneeded = [p for p in packs if p not in recommended] if not left_out else []  # every pack: the default before 0.8.0
    if not (missing or unneeded):
        return ""
    parts = [f"missing {', '.join(missing)}"] * bool(missing) + [f"not needed {', '.join(unneeded)}"] * bool(unneeded)
    return f"  Packs for the stack: {'; '.join(parts)}. To apply: --update --optional-packs auto"


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Bootstrap or update AI Engineering Framework in a target repository."
    )
    parser.add_argument(
        "target_pos",
        nargs="?",
        type=Path,
        help="Target project directory (alternative to --target)",
    )
    parser.add_argument("--target", type=Path, dest="target_flag", help="Target project directory")
    parser.add_argument(
        "--platforms",
        type=str,
        default=None,
        help=f"Comma-separated platforms (default: all 5: {','.join(ALL_PLATFORMS)})",
    )
    parser.add_argument(
        "--profile",
        type=str,
        choices=["full", "standard", "hotfix"],
        default=None,
        help="Workflow profile: how much process each task gets (default: standard)",
    )
    parser.add_argument(
        "--language",
        type=str,
        default=None,
        help="Project languages, e.g. interface=it+en,code=en,docs=it (more than one interface language = multilingual)",
    )
    parser.add_argument(
        "--optional-packs",
        type=str,
        default=None,
        help="Comma-separated optional packs (default: auto = the packs for the detected stack; options: auto,none,all,communication,context-engineering,agent-architecture,frontend-design/design-ui,growth-media,backend-dotnet/dotnet)",
    )
    parser.add_argument(
        "--stacks",
        type=str,
        default=None,
        help="Technology stacks for .gitignore/preflight (default: auto; options: auto,none,dotnet,node/angular,python)",
    )
    parser.add_argument("--update", action="store_true", help="Update unmodified framework-managed files")
    parser.add_argument("--dry-run", action="store_true", help="Preview file operations without writing to disk")
    parser.add_argument("-y", "--yes", action="store_true", help="Skip interactive setup prompts and accept defaults")
    parser.add_argument("-i", "--interactive", action="store_true", help="Run interactive discovery and setup wizard")
    parser.add_argument(
        "--merge-gitignore",
        action="store_true",
        help="Add the missing recommended rules to an existing .gitignore (never done without this flag or your consent)",
    )
    parser.add_argument(
        "--no-import",
        action="store_true",
        help="Skip auto-importing legacy root AI instruction files during first init",
    )
    args = parser.parse_args(argv)

    target_arg = args.target_flag or args.target_pos
    if target_arg is None:
        parser.error("Target path required (e.g. `python scripts/bootstrap.py D:\\path\\to\\project`).")

    # Resolve existing consumer preferences automatically during --update when flags are omitted
    layout = compose.resolve_consumer_layout(target_arg)
    existing_cfg: Dict[str, object] = {}
    existing_lock_raw: Dict[str, object] = {}
    if args.update:
        cfg_file = target_arg / Path(str(layout["config_rel"]))
        lock_file = target_arg / Path(str(layout["lock_rel"]))
        if cfg_file.exists():
            try:
                loaded = json.loads(cfg_file.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    existing_cfg = loaded
            except Exception:
                pass
        if lock_file.exists():
            try:
                loaded_lk = json.loads(lock_file.read_text(encoding="utf-8"))
                if isinstance(loaded_lk, dict):
                    existing_lock_raw = loaded_lk
            except Exception:
                pass

    try:
        cli_platforms: List[str] | None = None
        if args.platforms is not None:
            cli_platforms = parse_csv_list(args.platforms, set(ALL_PLATFORMS), "--platforms")
            platforms = cli_platforms
        elif args.update and isinstance(existing_cfg.get("enabledPlatforms"), list):
            platforms = parse_csv_list(
                ",".join(str(p) for p in existing_cfg["enabledPlatforms"]),
                set(ALL_PLATFORMS),
                "project.framework.json enabledPlatforms",
            )
        else:
            platforms = list(ALL_PLATFORMS)

        profile = (
            args.profile
            or (str(existing_cfg["workflowProfile"]) if args.update and existing_cfg.get("workflowProfile") else "standard")
        )

        language = parse_language_option(args.language) if args.language is not None else None

        if args.stacks is not None:
            raw_stacks_str = args.stacks.strip()
            if raw_stacks_str.lower() == "none":
                stacks = []
            elif raw_stacks_str.lower() == "auto":
                stacks = detect_project_stacks(target_arg)
            else:
                raw_stacks = [s.strip() for s in raw_stacks_str.split(",") if s.strip()]
                stacks = preflight.normalize_stacks(raw_stacks)
        elif args.update and isinstance(existing_cfg.get("stacks"), list) and existing_cfg["stacks"]:
            stacks = preflight.normalize_stacks([str(s) for s in existing_cfg["stacks"]])
        else:
            stacks = detect_project_stacks(target_arg)

        cli_optional_packs: List[str] | None = None
        if args.optional_packs is not None:
            raw_packs = [p.strip() for p in args.optional_packs.split(",") if p.strip()]
            cli_optional_packs = normalize_optional_packs(raw_packs, stacks)
            optional_packs = cli_optional_packs
        elif args.update and isinstance(existing_lock_raw.get("optional_packs"), list):
            optional_packs = normalize_optional_packs([str(p) for p in existing_lock_raw["optional_packs"]])
        else:
            optional_packs = recommended_packs(stacks)

        legacy_actions: Dict[str, str] | None = None
        legacy_move_names: Dict[str, str] | None = None
        unify_external_skills = False
        move_external_rules = False
        should_wizard = (
            not args.update
            and not args.yes
            and (args.interactive or (not args.dry_run and _stdin_is_terminal()))
        )
        merge_gitignore = bool(args.merge_gitignore)
        if should_wizard:
            try:
                wiz = run_interactive_init_wizard(
                    target_arg,
                    cli_platforms=cli_platforms,
                    cli_optional_packs=cli_optional_packs,
                    cli_language=language,
                    no_import=args.no_import,
                )
            except EOFError:
                print("\nNOT INSTALLED: no interactive terminal. Run again with --yes to accept the defaults.", file=sys.stderr)
                return 1
            except KeyboardInterrupt:
                wiz = None
            if wiz is None:
                print("\nNOT INSTALLED: setup cancelled. No files modified.")
                return 1
            merge_gitignore = merge_gitignore or bool(wiz.get("merge_gitignore"))
            language = dict(wiz["language"])  # type: ignore[arg-type]
            platforms = list(wiz["platforms"])  # type: ignore[arg-type]
            optional_packs = list(wiz["optional_packs"])  # type: ignore[arg-type]
            legacy_actions = dict(wiz["legacy_actions"])  # type: ignore[arg-type]
            legacy_move_names = dict(wiz.get("legacy_move_names") or {})  # type: ignore[arg-type]
            unify_external_skills = bool(wiz["unify_external_skills"])
            move_external_rules = bool(wiz["move_external_rules"])

        summary = bootstrap_project(
            target_dir=target_arg,
            platforms=platforms,
            profile=profile,
            optional_packs=optional_packs,
            stacks=stacks,
            update_mode=args.update,
            dry_run=args.dry_run,
            legacy_actions=legacy_actions,
            legacy_move_names=legacy_move_names,
            no_import=args.no_import,
            unify_external_skills=unify_external_skills,
            move_external_rules=move_external_rules,
            merge_gitignore=merge_gitignore,
            language=language,
        )
    except (ValueError, LockfileError) as exc:
        print(f"BOOTSTRAP_ERROR: {exc}", file=sys.stderr)
        return 2

    mode_label = "DRY-RUN" if args.dry_run else ("UPDATE" if args.update else "BOOTSTRAP")
    print(f"=== AI Engineering Framework {mode_label} ({target_arg.resolve()}) ===")
    print(f"  Layout:             {summary['layout']} ({'.aief/' if summary['layout'] == 'isolated' else 'legacy root'})")
    print(f"  Platforms:          {', '.join(platforms)}")
    print(f"  Optional Packs:     {', '.join(optional_packs) if optional_packs else 'none (core-only)'}")
    if stacks:
        print(f"  Stacks (detected):  {', '.join(stacks)}")
    pack_note = _pack_note(optional_packs, stacks, args.update)
    if pack_note:
        print(pack_note)
    print(f"  Created:            {len(summary['created'])}")
    print(f"  Updated:            {len(summary['updated'])}")
    if summary.get("updated") and len(summary["updated"]) <= 15:
        print(f"  Updated Paths:      {', '.join(summary['updated'])}")
    print(f"  Unchanged:          {len(summary['unchanged'])}")
    print(f"  Pruned:             {len(summary['pruned'])}")
    print(f"  Skipped/Modified:   {len(summary['skipped_modified'])} (preserved)")
    if summary.get("imported"):
        print(f"  Imported Custom:    {', '.join(summary['imported'])}")
    if summary.get("moved"):
        print(f"  Moved Legacy:       {', '.join(summary['moved'])}")
    if summary.get("deleted_legacy"):
        print(f"  Deleted Legacy:     {', '.join(summary['deleted_legacy'])}")
    if summary.get("skipped_legacy"):
        print(f"  Skipped Legacy:     {', '.join(summary['skipped_legacy'])}")
    if summary.get("copied_external_skills"):
        print(f"  Unified Skills:     {', '.join(summary['copied_external_skills'])}")
    if summary.get("preserved_external"):
        print(f"  Preserved External: {', '.join(summary['preserved_external'])}")
    if summary.get("unknown_preserved"):
        print(f"  Unknown Preserved:  {len(summary['unknown_preserved'])}")
    if summary.get("recovered"):
        print(f"  Recovered Pending:  {len(summary['recovered'])}")
    if summary.get("migrated_from"):
        print(f"  Lockfile Migrated:  {summary['migrated_from']} -> {LOCKFILE_SCHEMA_VERSION}")
    if summary["language_missing"]:
        print("  Project Language:   NOT SET (your agent will ask; or run again with --language interface=it,code=en,docs=it)")
    if shutil.which("graphify") is None:
        print("  Graphify CLI:       NOT INSTALLED (optional AST graph; install with 'pipx install graphifyy' or 'pip install graphifyy')")
    else:
        print("  Graphify CLI:       AVAILABLE")
    if summary["gitignore_missing"]:
        print(f"\n  Your .gitignore lacks {len(summary['gitignore_missing'])} recommended rule(s): {', '.join(summary['gitignore_missing'])}")
        print("    To add them, run again with --merge-gitignore.")
    if summary["claude_permissions_missing"]:
        print("\n  Your .claude/settings.json was kept. Framework permissions and hooks it does not contain:")
        for rule in summary["claude_permissions_missing"]:
            print(f"    - {rule}")
    compose.print_change_notes(summary, platforms, args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
