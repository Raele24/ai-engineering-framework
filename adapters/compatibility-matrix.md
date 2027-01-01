# Platform Compatibility Matrix (`compatibility-matrix.md`)

**Version:** `0.8.1`  
**Source of Truth:** Canonical rules in `core/rules/`, roles in `agents/`, skills in `skills/`, [`scripts/compose.py`](../scripts/compose.py), and [`core/platform-capabilities.json`](../core/platform-capabilities.json)  

---

## 1. Configuration & Capability Mapping Across Supported Platforms

| Capability | Canonical Source | 1. GitHub Copilot | 2. Google Antigravity | 3. Claude Code | 4. OpenAI Codex | 5. Gemini CLI |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Root Instruction Entry** | `core/rules/*.md` | `.github/copilot-instructions.md` & `AGENTS.md` | `GEMINI.md` & `AGENTS.md` | `CLAUDE.md` | `AGENTS.md` | `GEMINI.md` |
| **Scoped / Hierarchical Rules** | `core/rules/*.md` | `.github/instructions/*.instructions.md` (`applyTo` globs) | `.agents/rules/*.md` (`trigger: always_on \| glob \| model_decision`) | `.claude/rules/*.md` (`paths` globs) & nested `CLAUDE.md` | Nested `AGENTS.md` files | Nested `GEMINI.md` files |
| **Custom Agent Roles** | `agents/*.md` | `.github/agents/*.agent.md` | `.agents/agents/*.md` + `invoke_subagent` | `.claude/agents/*.md` | `.codex/agents/*.toml` | `.gemini/agents/*.md` |
| **Portable Agent Skills** | `skills/*/*/SKILL.md` | `.agents/skills/` + `.github/prompts/*.prompt.md` | `.agents/skills/<name>/SKILL.md` (Native) | `.claude/skills/<name>/SKILL.md` (Native) | `.agents/skills/<name>/SKILL.md` (Native) | `.agents/skills/<name>/SKILL.md` |
| **Slash Commands / Stage Prompts** | `workflows/*.md` | `.github/prompts/*.prompt.md` | Built-in commands + `.agents/skills/` | `.claude/commands/*.md` | `~/.codex/prompts/*.md` or skills | `.gemini/commands/*.toml` |
| **MCP Server Config** | `integrations/mcp/mcp.template.json` | `.vscode/mcp.json` | `.agents/mcp_config.json` | `.mcp.json` | `.codex/config.toml` (`[mcp_servers.*]`) | `.gemini/settings.json` (`mcpServers`) |
| **Lifecycle Hooks** | `core/rules/human-approval-gates.md` | `.github/hooks/*.json` | `.agents/hooks.json` | `.claude/settings.json` (`hooks`) | `.codex/hooks.json` (approve with `/hooks`) | `.gemini/settings.json` (`hooks`) |
| **Browser Automation** | `skills/core/browser-verification/` | Playwright CLI | Native `browser` subagent | Playwright CLI | Playwright CLI | Playwright CLI |
| **Multi-Agent Parallelism** | `agents/planner-orchestrator.md` | Subagent calls in VS Code Agent Mode | Native `invoke_subagent`, `run_workflow`, `swarm` | Native `.claude/agents/` subagent tool | `spawn_agent` with `.codex/agents/` | Subagents from `.gemini/agents/`; they cannot start others |

---

## 2. Unsupported or Partially Supported Platform Features & Fallbacks

1. **OpenAI Codex Agents Cannot Be Read-Only:**
   - *Limitation:* Codex agents (`.codex/agents/*.toml`) inherit tools, sandbox, and approvals from the session.
   - *Fallback:* `code-reviewer` is read-only by instruction on Codex, by tool list on the other platforms.
2. **Gemini CLI Availability:**
   - *Limitation:* Since June 2026 Antigravity CLI replaces Gemini CLI for free and Google One accounts. Gemini CLI remains for paid API keys and business plans.
   - *Fallback:* Both are supported; with a personal account choose `antigravity`.
3. **Hook Syntax Differences:**
   - *Limitation:* Every platform has its own hook file, input, and answer format. Codex and Gemini CLI cannot ask the user from a hook, they can only refuse.
   - *Fallback:* One script, [`scripts/guard.py`](../scripts/guard.py), recognizes the caller and answers in its format ([`docs/SECURITY.md`](../docs/SECURITY.md)). `python scripts/validate.py` stays the platform-independent check.
4. **Consumer Skill Isolation & Host-Global Discovery:**
   - *Design Note:* Some CLI runtimes scan host-global directories (`$HOME/.agents/skills/`, `$HOME/.gemini/config/skills/`, `$HOME/.claude/skills/`, `$HOME/.codex/skills/`) alongside workspace skill directories.
   - *Boundary:* `scripts/validate.py --mode consumer` enforces lockfile-backed workspace boundaries inside `.agents/skills/` and `.claude/skills/` (`ERROR`/`WARNING`) and reports host-global skill folders as `INFO` only without touching user-global files.
5. **Current Compatibility Summary:**
   - **All 5 Platforms (Adapter & Schema Level):** Full inline entry composition (`.aief/scripts/compose.py`), native skill projection (`.agents/skills/` and `.claude/skills/`), read-only reviewer enforcement, and schema contracts are **`SUPPORTED & CONTRACT_VALIDATED`** by the offline test suite. Behavior inside each application is not covered by automated tests.

---

## 3. Platform Capabilities & Prerequisites

| Platform | Adapter Contracts | Generated Workspace Assets | User Prerequisites |
| :--- | :---: | :--- | :--- |
| **Google Antigravity** | **`SUPPORTED`** | `GEMINI.md`, `AGENTS.md`, `.agents/rules/`, `.agents/skills.json`, `.agents/skills/`, `.agents/hooks.json` | Antigravity IDE or `agy` CLI |
| **OpenAI Codex CLI** | **`SUPPORTED`** | `AGENTS.md`, `.codex/config.toml`, `.codex/agents/*.toml`, `.codex/hooks.json`, `.agents/skills/` | OpenAI Codex CLI + sandbox write policy |
| **Anthropic Claude Code** | **`SUPPORTED`** | `CLAUDE.md`, `AGENTS.md`, `.claude/skills/`, `.claude/agents/*.md`, `.claude/commands/`, `.claude/rules/`, `.claude/settings.json` | Claude Code CLI + active Anthropic plan |
| **GitHub Copilot** | **`SUPPORTED`** | `.github/copilot-instructions.md`, `.instructions.md`, `.prompt.md`, `.agent.md`, `.github/hooks/`, `.agents/skills/`, `AGENTS.md` | VS Code Copilot extension or Copilot CLI |
| **Google Gemini CLI** | **`SUPPORTED`** | `GEMINI.md`, `AGENTS.md`, `.gemini/settings.json`, `.gemini/commands/*.toml`, `.gemini/agents/*.md`, `.agents/skills/` | Gemini CLI + eligible Google account |
