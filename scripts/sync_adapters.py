#!/usr/bin/env python3
"""Synchronize thin platform adapters from canonical AI Engineering Framework sources.

Single Source of Truth:
- core/rules/*.md
- docs/WORKFLOW.md & workflows/*.md
- agents/*.md
- skills/registry.json & skills/*/*/SKILL.md
- integrations/mcp/mcp.template.json

Generated / Synchronized Outputs:
- Root entry points: AGENTS.md, CLAUDE.md, GEMINI.md, .github/copilot-instructions.md
- Platform adapter suites under adapters/{copilot,antigravity,claude-code,codex,gemini-cli}/

Usage:
    python scripts/sync_adapters.py           # Write/update all adapter files
    python scripts/sync_adapters.py --check   # Verify zero drift (exits 1 if out of sync)
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import posixpath
import sys
from typing import Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import compose  # noqa: E402
import platform_capabilities  # noqa: E402

def load_canonical_metadata(root: Path) -> Tuple[List[Dict[str, object]], Dict[str, object]]:
    """Load canonical agents and skill registry metadata."""
    agents_dir = root / "agents"
    agents: List[Dict[str, object]] = []
    for agent_path in sorted(agents_dir.glob("*.md")):
        text = agent_path.read_text(encoding="utf-8")
        meta, _ = compose.parse_simple_frontmatter(text)
        meta["path"] = f"agents/{agent_path.name}"
        agents.append(meta)

    registry_path = root / "skills" / "registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    return agents, registry


def compute_canonical_digest(root: Path) -> str:
    """Compute a deterministic SHA-256 digest across canonical rule, role, and workflow sources."""
    hasher = hashlib.sha256()
    canonical_globs = [
        "core/rules/*.md",
        "agents/*.md",
        "workflows/*.md",
        "skills/registry.json",
    ]
    for pattern in canonical_globs:
        for path in sorted(root.glob(pattern)):
            rel = path.relative_to(root).as_posix()
            content = path.read_text(encoding="utf-8").replace("\r\n", "\n")
            hasher.update(f"{rel}:{len(content)}\n".encode("utf-8"))
            hasher.update(content.encode("utf-8"))
    return hasher.hexdigest()[:16]


def build_agents_table(agents: List[Dict[str, object]]) -> str:
    lines = ["| Role | Title | Phases |", "| :--- | :--- | :--- |"]
    for agent in agents:
        lines.append(f"| `{agent['name']}` | {agent['title']} | {', '.join(str(p) for p in agent['phases'])} |")  # type: ignore[attr-defined]
    return "\n".join(lines)


def build_skills_list(registry: Dict[str, object]) -> str:
    """One line per folder of skills/, so that every path can be derived from it."""
    names_by_dir: Dict[str, List[str]] = {}
    for skill in registry.get("skills", []):  # type: ignore[attr-defined]
        names_by_dir.setdefault(posixpath.dirname(posixpath.dirname(str(skill["path"]))), []).append(f"`{skill['name']}`")
    return "\n".join(f"- **`{folder}/`:** {', '.join(names)}" for folder, names in names_by_dir.items())


def build_antigravity_skills_entries(registry: Dict[str, object]) -> List[Dict[str, str]]:
    """Derive deterministic Antigravity skills.json directory entries from skills/registry.json."""
    entries: List[Dict[str, str]] = []
    seen: set[str] = set()
    for skill in registry.get("skills", []):
        skill_rel = str(skill.get("path", "")).replace("\\", "/").strip("/")
        if not skill_rel:
            continue
        pack_dir = posixpath.dirname(posixpath.dirname(skill_rel))
        if pack_dir and pack_dir not in seen:
            seen.add(pack_dir)
            entries.append({"path": pack_dir})
    return entries


def generate_expected_files(root: Path) -> Dict[str, str]:
    """Generate all adapter files in memory mapped by repo-relative POSIX path."""
    agents, registry = load_canonical_metadata(root)
    cap_path = root / "core" / "platform-capabilities.json"
    if cap_path.exists():
        platform_capabilities.load_platform_capabilities(cap_path)
    digest = compute_canonical_digest(root)
    agents_table = build_agents_table(agents)
    skills_list = build_skills_list(registry)

    files: Dict[str, str] = {}

    # Process rules shared with consumer projects, so that the two never diverge.
    process_rules = "\n".join(
        [
            compose.profile_rule("standard", link="[`core/rules/workflow-profiles.md`](./core/rules/workflow-profiles.md)"),
            compose.visual_spike_rule("[`workflows/visual-spike.md`](./workflows/visual-spike.md)"),
            compose.DESIGN_RULE,
            compose.TESTS_RULE,
            compose.review_rule(
                "standard",
                diff_cmd="python scripts/review_diff.py",
                rubric="`quality/code-review-rubric.md` and `anti-slop`",
            ),
            compose.final_checks_rule("standard"),
            compose.delegation_rule(role_path="agents/<role>.md", skills=["`tdd-cycle`", "`anti-slop`"]),
            compose.GRAPHIFY_RULE,
        ]
    )

    # 1. Universal AGENTS.md (OpenAI Codex, Google Antigravity, GitHub Copilot, Cursor)
    files["AGENTS.md"] = f"""<!-- AUTO-GENERATED BY scripts/sync_adapters.py | Canonical Digest: {digest} -->
# AI Engineering Framework — Universal Agent Instructions (`AGENTS.md`)

This repository is governed by the **AI Engineering Framework**. Do not improvise ad-hoc workflows.
All instructions below derive from the canonical source of truth in `core/rules/` and `docs/WORKFLOW.md`.

## 1. Non-Negotiable Core Rules
1. **Engineering Principles ([`core/rules/engineering-principles.md`](./core/rules/engineering-principles.md)):**
   - Clarify ambiguities (`Phase 2: Grill Me`) and lock testable `Given / When / Then` acceptance criteria (`Phase 3`) before writing production code.
2. **Filesystem Context Handoff ([`core/rules/context-handoff-protocol.md`](./core/rules/context-handoff-protocol.md)):**
   - Keep deliverables in `docs/specs/`, `docs/adr/`, `docs/plans/`. Write handoff packets only with `python scripts/handoff.py`.
3. **Human Approval Gates ([`core/rules/human-approval-gates.md`](./core/rules/human-approval-gates.md)):**
   - Pause for explicit human approval at `Gate-01a` (Clarifications), `Gate-01b` (Spec), `Gate-Design` (Visual Spike), `Gate-02` (Architecture/ADR), `Gate-03` (Plan), `Gate-Sec` (Active Security/Strix), `Gate-04` (Release/Push), and `Gate-05` (Rule Evolution).
4. **Security Guardrails ([`core/rules/security-guardrails.md`](./core/rules/security-guardrails.md)):**
   - Never commit or echo secrets, tokens, or private keys. Never run active security scans without `Gate-Sec` approval.

### Process
{process_rules}

## 2. Canonical Stage Runbooks (`workflows/`)
- **Stage 1 (Phases 1–3):** [`workflows/01-discovery-and-grill-me.md`](./workflows/01-discovery-and-grill-me.md)
- **Stage 2 (Phases 4–5):** [`workflows/02-specification-and-adr.md`](./workflows/02-specification-and-adr.md)
- **Visual Spike (new or redesigned UI, before Stage 3):** [`workflows/visual-spike.md`](./workflows/visual-spike.md)
- **Stage 3 (Phases 6–8):** [`workflows/03-planning-and-decomposition.md`](./workflows/03-planning-and-decomposition.md)
- **Stage 4 (Phase 9):** [`workflows/04-tdd-and-implementation.md`](./workflows/04-tdd-and-implementation.md)
- **Stage 5 (Phases 10–12):** [`workflows/05-review-qa-and-security.md`](./workflows/05-review-qa-and-security.md)
- **Stage 6 (Phases 13–15):** [`workflows/06-release-and-retrospective.md`](./workflows/06-release-and-retrospective.md)

## 3. Canonical Agent Roles (`agents/<role>.md`)
{agents_table}

## 4. Registered Skills (`skills/registry.json`)
Open `<folder>/<name>/SKILL.md` only when the task needs it. Official skills are verbatim copies: never edit or recreate them. Sources and updates: [`docs/SKILL_SOURCES.md`](./docs/SKILL_SOURCES.md).

{skills_list}

## 5. Verification Commands
```bash
python scripts/sync_adapters.py --check
python scripts/validate.py
python scripts/run_tests.py
```
"""

    # 2. Root CLAUDE.md (Claude Code)
    files["CLAUDE.md"] = f"""<!-- AUTO-GENERATED BY scripts/sync_adapters.py | Canonical Digest: {digest} -->
# Claude Code Instructions (`CLAUDE.md`)

This project uses the **AI Engineering Framework**.
Read and follow [`AGENTS.md`](./AGENTS.md) and [`core/rules/engineering-principles.md`](./core/rules/engineering-principles.md) as the single canonical source of truth.

## Quick Routing for Claude Code
- **Core Rules:** [`core/rules/engineering-principles.md`](./core/rules/engineering-principles.md), [`core/rules/human-approval-gates.md`](./core/rules/human-approval-gates.md), [`core/rules/security-guardrails.md`](./core/rules/security-guardrails.md)
- **Claude Subagents:** Configured in `adapters/claude-code/agents/` (installed into `.claude/agents/` via `bootstrap.py`)
- **Claude Slash Commands:** Configured in `adapters/claude-code/commands/` (installed into `.claude/commands/`)
- **Validation Command:** `python scripts/validate.py`
"""

    # 3. Root GEMINI.md (Google Antigravity & Gemini CLI)
    files["GEMINI.md"] = f"""<!-- AUTO-GENERATED BY scripts/sync_adapters.py | Canonical Digest: {digest} -->
# Google Antigravity & Gemini CLI Instructions (`GEMINI.md`)

This repository is governed by the **AI Engineering Framework**.
Follow [`AGENTS.md`](./AGENTS.md) and [`core/rules/engineering-principles.md`](./core/rules/engineering-principles.md) as the canonical source of truth.

## Platform Integration Notes
- **Google Antigravity:**
  - Delegate isolated research to the `research` subagent and UI verification to the `browser` subagent (`Model="flash"`).
  - Respect all human approval gates (`Gate-01a` through `Gate-05`) defined in [`core/rules/human-approval-gates.md`](./core/rules/human-approval-gates.md).
- **Gemini CLI:**
  - Stage workflow commands are available in `adapters/gemini-cli/commands/workflow.toml` (installed into `.gemini/commands/workflow.toml`).
- **Validation Command:** `python scripts/validate.py`
"""

    # 4. GitHub Copilot (.github/copilot-instructions.md & adapters/copilot/*)
    files[".github/copilot-instructions.md"] = f"""<!-- AUTO-GENERATED BY scripts/sync_adapters.py | Canonical Digest: {digest} -->
# GitHub Copilot Workspace Instructions

Follow [`AGENTS.md`](../AGENTS.md) and [`core/rules/engineering-principles.md`](../core/rules/engineering-principles.md) as the canonical engineering workflow for this repository.

## Mandatory Guardrails
1. **Spec & ADR First:** Do not generate feature implementation code until `docs/specs/03-specification.md` and required ADRs (`docs/adr/`) exist and are approved.
2. **TDD Cycle:** For logic, contracts, and bugs, write the failing test first (`Phase 9`), then minimal passing code, then refactor.
3. **Human Gates:** Pause for user approval before adding dependencies (`Gate-02`), running active security scans (`Gate-Sec`), or publishing releases (`Gate-04`).
4. **Zero Secrets:** Never emit hardcoded credentials, tokens, or private keys.
5. **Review, Tests & Delegation:** Follow **Process** in `AGENTS.md`; review with `.github/agents/code-reviewer.agent.md` (`runSubagent`).
6. **Validation:** Run `python scripts/validate.py` and `python scripts/run_tests.py` before completing changes.
"""

    files["adapters/copilot/framework.instructions.md"] = f"""---
applyTo: "**/*"
description: "AI Engineering Framework canonical rules for GitHub Copilot"
---
<!-- AUTO-GENERATED BY scripts/sync_adapters.py | Canonical Digest: {digest} -->
Follow all rules in [`AGENTS.md`](../../AGENTS.md), [`core/rules/engineering-principles.md`](../../core/rules/engineering-principles.md), and [`core/rules/security-guardrails.md`](../../core/rules/security-guardrails.md).
"""

    files["adapters/copilot/grill-me.prompt.md"] = """---
agent: "agent"
description: "Execute Phase 1 & Phase 2 (Grill Me) requirement clarification"
---
Read `workflows/01-discovery-and-grill-me.md` and `skills/core/requirements-interview/SKILL.md`.
Create `docs/specs/01-discovery-brief.md` and ask 3-5 batched clarifying questions with `(Recommended)` defaults before writing any code.
"""

    # 5. Google Antigravity Adapter (adapters/antigravity/* and root .agents/*)
    agy_rule_content = f"""---
trigger: always_on
---
<!-- AUTO-GENERATED BY scripts/sync_adapters.py | Canonical Digest: {digest} -->
# Antigravity Workspace Rule — AI Engineering Framework

Follow [`AGENTS.md`](../../../AGENTS.md) and [`core/rules/engineering-principles.md`](../../../core/rules/engineering-principles.md).
- Enforce `Gate-01a`, `Gate-01b`, `Gate-Design`, `Gate-02`, `Gate-03`, `Gate-Sec`, `Gate-04`, and `Gate-05` from [`core/rules/human-approval-gates.md`](../../../core/rules/human-approval-gates.md).
- Write handoff packets with `python scripts/handoff.py` per [`core/rules/context-handoff-protocol.md`](../../../core/rules/context-handoff-protocol.md).
{compose.subagent_line("antigravity")}
- Validate changes with `python scripts/validate.py`.
"""
    files["adapters/antigravity/rules/framework-core.md"] = agy_rule_content
    files[".agents/rules/framework-core.md"] = agy_rule_content.replace("../../../", "../../")

    agy_skills_json = json.dumps(
        {"entries": build_antigravity_skills_entries(registry)},
        indent=2,
    ) + "\n"
    files["adapters/antigravity/skills.json"] = agy_skills_json
    files[".agents/skills.json"] = agy_skills_json

    hooks = compose.render_hook_files("")
    files["adapters/antigravity/hooks.json"] = json.dumps(hooks["antigravity"], indent=2) + "\n"
    files["adapters/codex/hooks.json"] = json.dumps(hooks["codex"], indent=2) + "\n"
    files["adapters/copilot/aief-guard.json"] = json.dumps(hooks["copilot"], indent=2) + "\n"

    # 6. Claude Code Adapter (adapters/claude-code/*)
    files["adapters/claude-code/settings.json"] = json.dumps(
        {
            "permissions": {
                "allow": [
                    "Bash(python scripts/validate.py*)",
                    "Bash(python scripts/review_diff.py*)",
                    "Bash(python scripts/handoff.py*)",
                    "Bash(python scripts/sync_adapters.py*)",
                    "Bash(python scripts/run_tests.py*)",
                    "Bash(python -m unittest*)",
                    "Bash(graphify *)",
                ],
                "deny": [
                    "Bash(git push --force*)",
                    "Bash(rm -rf /*)",
                ],
            },
            "hooks": hooks["claude-code"],
        },
        indent=2,
    ) + "\n"

    files["adapters/claude-code/commands/grill-me.md"] = """---
description: "Run Phase 1 & Phase 2 (Grill Me) requirement clarification"
---
Follow `workflows/01-discovery-and-grill-me.md` and `skills/core/requirements-interview/SKILL.md`.
Apply this to the user's feature request and pause at `Gate-01a` for answers.
"""

    files["adapters/claude-code/commands/validate-framework.md"] = """---
description: "Run AI Engineering Framework validation, adapter sync check, and unit tests"
---
Execute `python scripts/sync_adapters.py --check`, `python scripts/validate.py`, and `python scripts/run_tests.py`. Report the exact exit codes and results.
"""

    files["adapters/claude-code/rules/aief-ui.md"] = compose.render_claude_ui_rule({"web-ui-standards", "anti-slop"})

    # Project every canonical role as a native subagent of each platform
    agent_templates = {
        "claude-code": "adapters/claude-code/agents/{name}.md",
        "copilot": "adapters/copilot/{name}.agent.md",
        "codex": "adapters/codex/agents/{name}.toml",
        "gemini-cli": "adapters/gemini-cli/agents/{name}.md",
    }
    for agent in agents:
        role_name = str(agent.get("name", "")).strip()
        if not role_name:
            continue
        rendered = compose.render_platform_agent_files(
            role_name=role_name,
            title=str(agent.get("title", role_name)),
            description=str(agent.get("description", agent.get("title", role_name))),
            allowed_tools=agent.get("allowed_tools", []),
            phases=agent.get("phases", []),
            required_skills=agent.get("required_skills", []),
            on_demand_skills=agent.get("on_demand_skills", []),
        )
        for plat, (_, content) in rendered.items():
            files[agent_templates[plat].format(name=role_name)] = content

    # 7. OpenAI Codex Adapter (adapters/codex/*)
    files["adapters/codex/config.toml"] = f"""# AUTO-GENERATED BY scripts/sync_adapters.py | Canonical Digest: {digest}
# OpenAI Codex workspace configuration template (.codex/config.toml)

approval_policy = "on-request"
sandbox_mode = "workspace-write"

# Optional MCP servers. Codex reads secrets from environment variables, by name:
# [mcp_servers.github]
# url = "https://api.githubcopilot.com/mcp/readonly"
# bearer_token_env_var = "GITHUB_PERSONAL_ACCESS_TOKEN"
"""

    # 8. Gemini CLI Adapter (adapters/gemini-cli/*)
    files["adapters/gemini-cli/settings.json"] = json.dumps(
        {
            "context": {"fileName": ["GEMINI.md", "AGENTS.md"]},
            "hooks": hooks["gemini-cli"],
        },
        indent=2,
    ) + "\n"

    files["adapters/gemini-cli/commands/workflow.toml"] = f"""# AUTO-GENERATED BY scripts/sync_adapters.py | Canonical Digest: {digest}
description = "Execute the canonical AI Engineering Framework workflow stage"
prompt = \"\"\"
Read AGENTS.md and docs/WORKFLOW.md.
Check .framework-state/manifest.json (if present) to identify the current phase, execute the corresponding runbook in workflows/, and pause at any required Human Approval Gate (Gate-01a through Gate-05).
\"\"\"
"""

    return files


def sync_adapters(root: Path, check_only: bool = False) -> Tuple[bool, List[str]]:
    """Synchronize or check adapter files against canonical sources."""
    expected = generate_expected_files(root)
    drifted: List[str] = []
    updated: List[str] = []

    for rel_path, expected_content in sorted(expected.items()):
        target = root / Path(rel_path)
        normalized_expected = expected_content.replace("\r\n", "\n")
        if target.exists():
            current_content = target.read_text(encoding="utf-8").replace("\r\n", "\n")
            if current_content == normalized_expected:
                continue
        drifted.append(rel_path)
        if not check_only:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(normalized_expected, encoding="utf-8", newline="\n")
            updated.append(rel_path)

    if check_only:
        return (len(drifted) == 0), drifted
    return True, updated


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Synchronize platform adapters from canonical sources.")
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help="Framework repository root path")
    parser.add_argument("--check", action="store_true", help="Check if adapters are in sync without modifying files")
    args = parser.parse_args(argv)

    root = args.root.resolve()
    ok, paths = sync_adapters(root, check_only=args.check)
    if args.check:
        if ok:
            print("SYNC_CHECK: PASS (All platform adapters match canonical sources)")
            return 0
        print("SYNC_CHECK: FAIL (Drifted or missing adapter files):")
        for p in paths:
            print(f"  - {p}")
        return 1

    print(f"SYNC_WRITE: PASS ({len(paths)} adapter file(s) written/updated)")
    for p in paths:
        print(f"  + {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
