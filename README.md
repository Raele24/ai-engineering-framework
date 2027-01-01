# AI Engineering Framework

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](./LICENSE)
[![Version](https://img.shields.io/badge/version-0.8.1-success.svg)](./docs/CONTRIBUTING.md#3-semantic-versioning-semver-200--stability)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](./docs/CONTRIBUTING.md)

**A vendor-neutral engineering workflow, role system, and skill library for AI coding agents.**

It keeps engineering rules, specs, ADRs, TDD checks, and platform configurations in one source of truth synced across **GitHub Copilot**, **Google Antigravity**, **Claude Code**, **OpenAI Codex**, and **Gemini CLI**.

---

## Core Design

Most multi-tool AI setups drift quickly: rules get copied across `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, and `.github/copilot-instructions.md`, and long agent chats drop edge cases between tasks.

The framework keeps three parts separate:
- **15-Phase Workflow ([docs/WORKFLOW.md](./docs/WORKFLOW.md)):** Explicit inputs, outputs, role ownership, and human approval gates (`Gate-01a`..`Gate-05`) before code, security scans, or releases. The profile (`hotfix`, `standard`, `full`) decides how much of it a task gets.
- **Filesystem Handoffs ([core/rules/context-handoff-protocol.md](./core/rules/context-handoff-protocol.md)):** Phase outputs live in `docs/` and `.aief/state/handoffs/` on disk rather than long chat summaries.
- **Platform Adapters ([adapters/](./adapters/)):** Maintain canonical rules, roles, and skills once; generate platform configs with `scripts/sync_adapters.py` (upstream) or `.aief/scripts/compose.py` (consumer repos).

---

## Architecture Overview

```mermaid
flowchart TB
    subgraph Tier1["Tier 1: Canonical Framework Core (Single Source of Truth)"]
        Rules["core/rules/ & core/schemas/"]
        Workflow["docs/WORKFLOW.md & workflows/"]
        Roles["agents/ (13 Canonical Roles)"]
        Skills["skills/core/ & skills/optional/ (SKILL.md)"]
    end

    subgraph Tier2["Tier 2: Thin Platform Adapters (scripts/sync_adapters.py)"]
        Copilot[".github/copilot-instructions.md & .github/agents/"]
        Antigravity["GEMINI.md & .agents/rules/ & .agents/hooks.json"]
        Claude["CLAUDE.md & .claude/agents/ & .claude/commands/"]
        Codex["AGENTS.md & .codex/"]
        GeminiCLI["GEMINI.md & .gemini/"]
    end

    subgraph Tier3["Tier 3: Consumer Project Artifacts (Never Overwritten on Update)"]
        ProjectCfg[".aief/config.json & .aief/custom/"]
        Specs["docs/specs/ & docs/adr/ & docs/plans/"]
    end

    subgraph Tier4["Tier 4: Runtime State (.aief/state/)"]
        Manifest[".aief/state/manifest.json"]
        Handoffs[".aief/state/handoffs/"]
        Graph["graphify-out/ (Knowledge Graph)"]
    end

    Tier1 --> Tier2
    Tier2 --> Tier3
    Tier3 --> Tier4
```

---

## Supported Platforms

All **5 platforms** ship complete inline entry files, adapters, native skill projections, custom prompts/MCP support, and schema contracts, all covered by the automated test suite:

| Platform | Entry Point | Adapter & Projection Layout | Status |
| :--- | :--- | :--- | :---: |
| **Google Antigravity** | [`GEMINI.md`](./GEMINI.md), [`AGENTS.md`](./AGENTS.md) | `.agents/rules/`, `.agents/skills/`, `.agents/hooks.json` | **`SUPPORTED`** |
| **Claude Code** | [`CLAUDE.md`](./CLAUDE.md), [`AGENTS.md`](./AGENTS.md) | `.claude/skills/`, `.claude/agents/`, `.claude/commands/`, `.claude/rules/`, `.claude/settings.json` | **`SUPPORTED`** |
| **GitHub Copilot** | [`.github/copilot-instructions.md`](./.github/copilot-instructions.md), [`AGENTS.md`](./AGENTS.md) | `.github/instructions/`, `.github/prompts/`, `.github/agents/`, `.github/hooks/`, `.agents/skills/` | **`SUPPORTED`** |
| **OpenAI Codex** | [`AGENTS.md`](./AGENTS.md) | `.agents/skills/*/SKILL.md`, `.codex/config.toml`, `.codex/agents/`, `.codex/hooks.json` | **`SUPPORTED`** |
| **Gemini CLI** | [`GEMINI.md`](./GEMINI.md), [`AGENTS.md`](./AGENTS.md) | `.gemini/commands/*.toml`, `.gemini/agents/`, `.gemini/settings.json`, `.agents/skills/` | **`SUPPORTED`** |

See [`adapters/compatibility-matrix.md`](./adapters/compatibility-matrix.md) and [`docs/README.md`](./docs/README.md) for full documentation navigation.

---

## Quick Start

### 1. Validate the Framework Repository
Requires **Python 3.11+** and **Git 2.30+** (zero external `pip` packages required for core scripts):

```bash
python scripts/sync_adapters.py --check
python scripts/validate.py --mode framework
python scripts/run_tests.py --fail-on-skip
```

### 2. Install with Your AI Agent (Copy and Paste)
Open your project in your agent and paste this prompt:

```text
Install the AI Engineering Framework in this project. Reply in the language I use.

1. Check that Python 3.11+ is available and show me `git status`. If there are uncommitted changes, ask me before continuing.
2. If `.aief/` already exists, this is an update: use `update` instead of `init` in every command and skip step 3.
3. Ask me, in one message:
   - which tools I use: claude-code, codex, copilot, antigravity, gemini-cli
   - which optional skill packs I want: `auto` (recommended: the ones for my stack), or names among communication, context-engineering, agent-architecture, frontend-design, growth-media, backend-dotnet, or none
   - which languages the project uses: interface (more than one makes it multilingual), code and comments, documents
   - if AGENTS.md, CLAUDE.md, GEMINI.md or .github/copilot-instructions.md exist: import their content (default) or not (--no-import)
4. Preview, without writing anything:
   uvx --from ai-engineering-framework aief init . --platforms <list> --optional-packs <auto|list> --language interface=<code>[+<code>],code=<code>,docs=<code> --dry-run
   Without uv, use: pipx run --spec ai-engineering-framework aief init . (same options)
   Summarise what would be created and wait for my OK.
5. Run the same command with --yes in place of --dry-run. It must exit with code 0.
6. If it lists rules missing from my .gitignore, show them to me. Only if I agree, run `aief update . --merge-gitignore` the same way.
7. Run `python .aief/scripts/validate.py` and report the result.
8. Tell me which files were kept as they were, and which tools I must restart, as printed by the command.

Do not commit, do not install anything else, and do not edit my existing files by hand.
```

### 3. Install into a New or Existing Project (Packaged `aief` CLI or Direct Python)
Install via standard Python packaging (`uvx` / `pipx`) or directly from source checkout without overwriting existing project files:

```bash
# Option A: Install/upgrade via PyPI (`pipx` / `uvx`) — interactive TUI wizard on TTY; --yes for defaults
pipx install ai-engineering-framework                   # First-time global install
pipx upgrade ai-engineering-framework                   # Future upgrades
pipx install --force ai-engineering-framework           # One-time migration from git+https://...
uvx --from ai-engineering-framework aief init /path/to/your-project # Zero-install run
# Fallback from GitHub main:
# pipx install --force git+https://github.com/Raele24/ai-engineering-framework.git

aief init /path/to/your-project --yes --no-import       # Zero-prompt bootstrap without legacy auto-import
aief init /path/to/your-project --interactive           # Force interactive discovery & legacy migration TUI
aief update /path/to/your-project                       # Upgrade an existing project non-destructively
aief update /path/to/your-project --merge-gitignore      # Also add missing recommended rules to .gitignore
aief compose /path/to/your-project

# Option B: Direct invocation from local framework clone
python scripts/bootstrap.py /path/to/your-project
python scripts/bootstrap.py /path/to/your-project --yes --no-import
python scripts/bootstrap.py /path/to/your-project --dry-run
python /path/to/your-project/.aief/scripts/compose.py
python /path/to/your-project/.aief/scripts/preflight.py --stacks dotnet,node/angular
```

> [!NOTE]
> **Reload IDE / New Chat After Changes:** IDE AI extensions (VS Code Copilot, Cursor, Antigravity, Claude Code) cache workspace instructions and skill paths per window or active session. After running `aief init`, `aief update`, or `aief compose`, open a **new chat** or reload/restart your IDE window (e.g., `Developer: Reload Window` in VS Code) so agents read the refreshed files. The command prints which tools need it.

### 4. Synchronize Platform Adapters After Editing Canonical Rules
```bash
python scripts/sync_adapters.py
python scripts/sync_adapters.py --check
```

---

## Repository Structure

| Path | Tier | Purpose |
| :--- | :--- | :--- |
| [`core/`](./core/) | Tier 1 | Canonical engineering rules (`core/rules/`), JSON schemas (`core/schemas/`), and `platform-capabilities.json` |
| [`agents/`](./agents/) | Tier 1 | 13 canonical agent role specifications (`ai-engineer` through `ui-ux-designer`) |
| [`skills/`](./skills/) | Tier 1 | Modular `SKILL.md` packages (`skills/core/` + opt-in `skills/optional/` packs), `skills/registry.json`, and `skills/sources.json` (official origins) |
| [`workflows/`](./workflows/) | Tier 1 | Step-by-step stage runbooks implementing the 15-phase canonical SDLC |
| [`templates/`](./templates/) | Tier 3 | Artifact templates (`PRD`, `SPEC`, `ADR`, `TEST_PLAN`, `HANDOFF_PACKET`, `project.framework.json`, stack `.gitignore` presets) |
| [`adapters/`](./adapters/) | Tier 2 | Platform-specific adapter configurations and [`compatibility-matrix.md`](./adapters/compatibility-matrix.md) |
| [`quality/`](./quality/) | Tier 1 | TDD protocol, code review rubric, Definition of Done, and tool classification matrix |
| [`security/`](./security/) | Tier 1 | Security authorization policy, secret prevention rules, and conditional Strix profile template |
| [`integrations/`](./integrations/) | Tier 1 | MCP server templates, Graphify knowledge graph runner, and optional orchestrator specs |
| [`aief_cli/`](./aief_cli/) | Tier 1 | Packaged `aief` CLI entrypoint (`init`, `update`, `compose`, `validate`, `preflight`, `check-sync`) and bundled assets |
| [`scripts/`](./scripts/) | Tier 1 | Pure-stdlib Python CLIs (`bootstrap.py`, `compose.py`, `validate.py`, `sync_adapters.py`, `preflight.py`, `platform_capabilities.py`, `readiness.py`, `guard.py`, `review_diff.py`, `handoff.py`, `sync_skills.py`, `run_tests.py`) |
| [`docs/`](./docs/) | Tier 1 | Complete documentation suite (Architecture, Workflow, Getting Started, Consumer Usage Guide, Installation, Security, Roadmap) |
| [`tests/`](./tests/) | Tier 1 | Automated offline regression suite (standard library only, run in parallel by `scripts/run_tests.py`) |

---

## Documentation Index (`docs/README.md`)

Start from **[`docs/README.md`](./docs/README.md)** for the full structured documentation map. Key guides:

- **[Project Charter](./PROJECT_CHARTER.md)** — Vision, scope, non-goals, principles, and milestones.
- **[Canonical Workflow (`docs/WORKFLOW.md`)](./docs/WORKFLOW.md)** — Complete 15-phase operational SDLC specification.
- **[Architecture Guide (`docs/ARCHITECTURE.md`)](./docs/ARCHITECTURE.md)** — 4-tier architecture, state handoffs, and Graphify integration.
- **[Getting Started & Consumer Usage (`docs/GETTING_STARTED.md`)](./docs/GETTING_STARTED.md)** — Install, first feature walkthrough, session handoffs, and bounded readiness.
- **[Customization & Auto-Loading Guide (`docs/CUSTOMIZATION_GUIDE.md`)](./docs/CUSTOMIZATION_GUIDE.md)** — Recipe guide for `.aief/custom/` (rules, skills, agents, prompts, MCP), `disabled.*` toggles, and `.aief/scripts/compose.py`.
- **[Platform Compatibility Matrix (`adapters/compatibility-matrix.md`)](./adapters/compatibility-matrix.md)** — Configuration mapping and platform support across all 5 platforms.
- **[Installation Guide (`docs/INSTALLATION.md`)](./docs/INSTALLATION.md)** — Prerequisites, `aief` CLI / `bootstrap.py` modes, and non-destructive updates.
- **[Configuration Reference (`docs/CONFIGURATION.md`)](./docs/CONFIGURATION.md)** — Configuring `.aief/config.json`, lockfile `v2.0.0`, ownership classes, and validation severities.
- **[Security Policy (`docs/SECURITY.md`)](./docs/SECURITY.md)** — Vulnerability reporting, secret prevention, and authorized security testing (Strix).
- **[Skills Catalog & Matrix (`docs/SKILL_COMPATIBILITY_MATRIX.md`)](./docs/SKILL_COMPATIBILITY_MATRIX.md)** — Packs, Policy A/B/C, external CLIs (`rtk`, `graphify`), and compatibility matrix for all 41 skills.
- **[Skill Sources (`docs/SKILL_SOURCES.md`)](./docs/SKILL_SOURCES.md)** — Official repository and pinned version of every skill, and how to update them.
- **[Token Optimization Guide (`docs/TOKEN_OPTIMIZATION.md`)](./docs/TOKEN_OPTIMIZATION.md)** — Progressive disclosure principles, Ponytail, Caveman, RTK, and filesystem context offloading.
- **[Changelog (`CHANGELOG.md`)](./CHANGELOG.md)** — Release history from `v0.1.0`.
- **[Contributing, Versioning & Release (`docs/CONTRIBUTING.md`)](./docs/CONTRIBUTING.md)** — Authoring rules, SemVer `2.0.0`, release checklist, and commit conventions.
- **[Roadmap (`docs/ROADMAP.md`)](./docs/ROADMAP.md)** — Release progression from `v0.1.0`.

---

## License & Rationale

This project is licensed under the **[Apache License, Version 2.0](./LICENSE)**.

**Why Apache 2.0?**
1. **Explicit Patent Grant (Section 3):** Protects individual developers and enterprise engineering teams adopting the framework and its scripts against contributor patent litigation.
2. **Clear Derivative Work Rules (Section 4):** Consumer projects can embed, customize, and redistribute framework templates and adapters in proprietary or open-source software without viral copyleft obligations.
3. **Trademark Protection (Section 6):** Preserves the integrity of the official `ai-engineering-framework` name while allowing unrestricted forking and adaptation.
4. **Ecosystem Compatibility:** Fully compatible with the Agent Skills open standard and MIT-licensed dependencies.
