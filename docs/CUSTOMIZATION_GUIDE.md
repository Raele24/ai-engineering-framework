# Consumer Customization & Auto-Loading Guide (`CUSTOMIZATION_GUIDE.md`)

**Version:** `0.8.1`  

---

## 1. Why `.aief/custom/` + `.aief/scripts/compose.py` Exist

AI coding platforms do **not** read [`.aief/config.json`](../templates/project.framework.json) or `.aief/custom/` directly on their own:

| Platform | Files Loaded Automatically on Startup | Composed From |
| :--- | :--- | :--- |
| **Google Antigravity** | `GEMINI.md`, `AGENTS.md`, `.agents/rules/framework-core.md`, `.agents/skills.json`, `.agents/skills/`, `.agents/hooks.json` | Framework core + `.aief/custom/` + `disabled.*` |
| **Claude Code** | `CLAUDE.md`, `AGENTS.md`, `.claude/skills/`, `.claude/agents/`, `.claude/commands/`, `.claude/rules/`, `.claude/settings.json` | Framework core + `.aief/custom/` + `disabled.*` |
| **GitHub Copilot** | `.github/copilot-instructions.md`, `.github/instructions/framework.instructions.md`, `AGENTS.md`, `.github/agents/`, `.github/hooks/` | Framework core + `.aief/custom/` + `disabled.*` |
| **OpenAI Codex** | `AGENTS.md`, `.agents/skills/`, `.codex/config.toml`, `.codex/agents/`, `.codex/hooks.json` | Framework core + `.aief/custom/` + `disabled.*` |
| **Gemini CLI** | `GEMINI.md`, `AGENTS.md`, `.agents/skills/`, `.gemini/commands/workflow.toml`, `.gemini/agents/`, `.gemini/settings.json` | Framework core + `.aief/custom/` + `disabled.*` |

Instead of editing generated entry files in five places (which would freeze updates or drift between platforms), place every project customization inside **`.aief/custom/`** (auto-discovered dynamically with zero registry registration) and toggle settings inside **`.aief/config.json`**.  
Then **`.aief/scripts/compose.py`** (`aief compose .`) acts as a zero-dependency local compiler inside your repository:
1. Combines active framework rules + gates + your `.aief/custom/` overlay inline in `AGENTS.md` (and `CLAUDE.md` when `claude-code` is enabled), while keeping `GEMINI.md`, `.agents/rules/framework-core.md`, and `.github/` pointers lightweight to avoid `3x` token duplication.
2. Applies `disabled.*` exclusions and projects custom skills/agents/prompts/MCPs automatically.
3. Validates the resulting consumer workspace automatically in the same command.

> [!TIP]
> **Minimal Daily Friction:** Generated entry files instruct AI agents to run `python .aief/scripts/compose.py` automatically whenever they edit `.aief/custom/` or `.aief/config.json`. Run it manually only after editing those files directly. Afterward, open a **new chat** or reload your IDE window (`Developer: Reload Window` in VS Code) so cached agent instructions refresh.

---

## 2. Quick Install, Brownfield Auto-Import & Updates

### Clean Zero-Flag Bootstrap
From [`ai-engineering-framework`](../README.md), install everything with one command (or `aief init .`):

```powershell
python /path/to/ai-engineering-framework/scripts/bootstrap.py /path/to/my-project
# Or with packaged CLI: aief init /path/to/my-project
```

Defaults applied automatically when flags are omitted:
- **Platforms:** all `5` (`antigravity`, `copilot`, `claude-code`, `codex`, `gemini-cli`).
- **Skills:** `auto`, the packs for the detected stack ([rules](./INSTALLATION.md#42-optional-skill-pack-filtering)); disable unwanted ones in `.aief/config.json`.
- **Profile:** `standard`.
- **Stacks (`auto`):** detects `dotnet` (`*.sln`/`*.csproj`/`*.fsproj`), `node-angular` (`angular.json`/`@angular/core`), `node-react` (`react`/`next`), `node-vue` (`vue`/`nuxt`), `node-web` (other `package.json`), `python` (`pyproject.toml`/`requirements.txt`/`setup.py`), `rust` (`Cargo.toml`), `go` (`go.mod`), and `java-kotlin` (`pom.xml`/`build.gradle*`) automatically.
- **Brownfield Auto-Import:** if the repository has no `.aief/lock.json` yet and already contains pre-existing `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, or `.github/copilot-instructions.md` (without `AUTO-GENERATED`), `bootstrap.py` backs them up under `.aief/custom/imported/` and composes their rules inline into every platform entry point so nothing is lost. Existing host `skills/` and custom `.agents/rules/*.md` stay untouched.

### Updating Later Without Losing Customizations
```powershell
python /path/to/ai-engineering-framework/scripts/bootstrap.py /path/to/my-project --update
# Or upgrade global `aief` CLI from PyPI (one-time switch from git+https://: `pipx install --force ai-engineering-framework`):
pipx upgrade ai-engineering-framework
aief update /path/to/my-project
```
- Preserves `.aief/custom/` and `.aief/config.json` (`disabled.*`, `customizations.*`).
- Preserves your saved `enabledPlatforms`, `workflowProfile`, `optionalSkillPacks`, and `stacks` automatically when flags are omitted.
- Updates unmodified framework files (`.aief/core/`, `.aief/workflows/`, `.aief/skills/`, `.aief/scripts/`) and **re-composes** all inline entry files with your latest `.aief/custom/` content.
- **IDE Cache Refresh:** After `aief update` or `aief compose`, open a **new chat** or reload/restart your IDE (`Developer: Reload Window` in VS Code) if an active session still follows cached instructions.

---

## 3. Overlay Structure (`.aief/custom/`)

```text
.aief/custom/                      # Consumer-owned (Tier 3) — NEVER overwritten by --update
├── instructions.md                # Main project rules loaded inline into all 5 platforms
├── rules/                         # Topic-specific Markdown rules (loaded inline alphabetically)
│   ├── database.md
│   └── api-conventions.md
├── imported/                      # Auto-archived pre-existing root instructions (brownfield)
│   └── CLAUDE.md
├── skills/                        # Project-specific Agent Skills (auto-discovered, no registry edits)
│   └── billing-invariants/
│       ├── SKILL.md
│       └── checklist.md
├── agents/                        # Canonical role extensions or custom project subagents
│   ├── implementation-engineer.append.md
│   ├── code-reviewer.append.md
│   └── db-migrator.md
├── prompts/                       # Custom reusable slash prompts (Copilot/Claude/Gemini CLI)
│   └── api-audit.md
└── mcp.json                       # Custom MCP servers (${ENV_VAR} placeholders only; secret scan enforced)
```

---

## 4. Practical Customization Recipes

### Recipe 1 — Add Project Rules Loaded Automatically on Turn 1
Edit `.aief/custom/instructions.md` or add focused files under `.aief/custom/rules/*.md`:

```markdown
# Project Engineering Rules
- Always use `PostgreSQL` UTC timestamps (`timestamptz`) and explicit Alembic migrations.
- Backend APIs live in `src/Api/`; frontend Angular workspace lives in `src/Web/`.
- Run `pytest -q` and `npm test -- --watch=false` before finishing any implementation task.
```

*(Note: an untouched placeholder `.aief/custom/instructions.md` containing only comments is ignored automatically.)*

Apply and verify in one command:
```powershell
python .aief/scripts/compose.py
```

Result:
- Your rules appear inline in `AGENTS.md` and, with Claude Code, in `CLAUDE.md`. The entry files of the other platforms point to `AGENTS.md`.

**Rules for some files only.** Add `paths` to a file in `.aief/custom/rules/` to keep it out of the instructions loaded at every session:

```markdown
---
paths:
  - "src/Api/**/*.cs"
---
- Every endpoint validates its input and returns RFC 9457 errors.
```

Claude Code loads it by itself when it works on a matching file (`.claude/rules/`). The other platforms get one line in `AGENTS.md` that says when to read it.

---

### Recipe 2 — Add a Project-Specific Custom Skill
Create `.aief/custom/skills/<skill-name>/SKILL.md` (folder names must be single-segment, without `/`, `..`, or symlinks):

```markdown
---
name: billing-invariants
description: Enforces decimal ledger rounding, idempotency keys, and audit log invariants
---

# Billing Invariants

- Never use IEEE-754 floats for monetary amounts; always store integer minor units or `DECIMAL(18,4)`.
- Every charge/refund mutation requires an idempotency key header verified before state write.
- See [checklist](./checklist.md).
```

Run `python .aief/scripts/compose.py` (or `aief compose .`):
- Copies `.aief/custom/skills/billing-invariants/` into `.agents/skills/billing-invariants/` and `.claude/skills/billing-invariants/`.
- Tracks files in `.aief/lock.json` under `"ownership": "consumer_custom_skill"` (zero warnings from `validate.py`).
- Registers `billing-invariants` inside `AGENTS.md` Section 4 (`Active Skills`).
- Removing the folder or adding `"billing-invariants"` to `disabled.skills` prunes projections automatically.

---

### Recipe 3 — Extend Canonical Agents or Define Custom Agents

#### Option A: Append rules to an existing framework role (`*.append.md`)
Create `.aief/custom/agents/implementation-engineer.append.md` or `.aief/custom/agents/code-reviewer.append.md`:

```markdown
- Always validate EF Core migration down-scripts for reversibility.
- Reject endpoints missing authorization attributes or rate-limit policies.
```

- `implementation-engineer.append.md` appends to `.aief/agents/implementation-engineer.md`, `.claude/agents/implementation-engineer.md`, and `.github/agents/implementation-engineer.agent.md`.
- `code-reviewer.append.md` appends to `.aief/agents/code-reviewer.md`, `.claude/agents/framework-code-reviewer.md` (canonical `code-reviewer` uses the `framework-code-reviewer.md` prefix on Claude Code, whereas other canonical roles project to `.claude/agents/<role>.md`), and `.github/agents/code-reviewer.agent.md`.

#### Option B: Override an existing role or create a new custom subagent (`<name>.md`)
Create `.aief/custom/agents/db-migrator.md`:

```markdown
---
name: db-migrator
title: Database Migration Specialist
description: Authors and verifies reversible SQL schema migrations safely
phases: [9]
allowed_tools: [read_file, write_file, edit_file, run_command]
required_skills: [tdd-cycle]
on_demand_skills: [tool-design]
---

Follow safe expand-and-contract zero-downtime migrations.
```

When the file overrides an existing role, `required_skills` are read at every start (keep one or two) and `on_demand_skills` only when the task needs them.

Tool mapping and projection behavior in `.aief/scripts/compose.py`:
- Canonical `read_file`, `write_file`, `edit_file`, `run_command` are automatically translated to Claude Code tools (`Read, Glob, Grep`, `Write`, `Edit`, `Bash`) in `.claude/agents/db-migrator.md` and Copilot tools (`read`, `search`, `edit`, `terminal`) in `.github/agents/db-migrator.agent.md`.
- Custom `<name>.md` agents project to `.claude/agents/<name>.md` and `.github/agents/<name>.agent.md` (canonical roles also project to `.claude/agents/<role>.md`, except `code-reviewer` which projects to `.claude/agents/framework-code-reviewer.md`).
- Any custom agent whose name contains **`reviewer`** (e.g. `sql-reviewer`) is **forced read-only** in generated Claude/Copilot configs (`tools: Read, Glob, Grep` + `disallowedTools: Write, Edit, Bash` / `["read", "search"]`).

---

### Recipe 4 — Disable Any Unwanted Skills, Agents, Phases, Gates, or Mechanisms
Edit `.aief/config.json` (or legacy `project.framework.json`):

```json
{
  "disabled": {
    "skills": ["caveman", "seo-audit", "ai-seo"],
    "agents": ["code-reviewer"],
    "phases": [2, 3, 10],
    "gates": ["Gate-02"],
    "mechanisms": ["tdd", "handoffs"]
  }
}
```

Valid keys and behavior ([`core/schemas/framework-config.schema.json`](../core/schemas/framework-config.schema.json)):
- **`disabled.skills`:** Removes listed framework/custom skills from `.agents/skills/`, `.claude/skills/`, and `AGENTS.md`, marking `"enabled": false` in `.aief/skills/registry.json`. Custom skill sources stay intact under `.aief/custom/skills/` and framework skills can be re-enabled offline from the `aief` bundle cache (`~/.cache/aief/`) by removing their name and running `python .aief/scripts/compose.py` (or `aief compose .`).
- **`disabled.agents`:** Omits listed roles from `AGENTS.md` and prunes generated subagents (`.claude/agents/framework-code-reviewer.md`, `.claude/agents/<role>.md`, `.github/agents/<role>.agent.md`, etc.) while keeping `.aief/agents/<role>.md` intact on disk for offline re-enabling and intact `.aief/workflows/` links.
- **`disabled.phases` (`1..15`):** Excludes those phases from inline stage runbook bullets and rules (disabling `2`/`3` omits Spec-First bullets; disabling `9` disables TDD rule injection; disabling `10` disables code-reviewer subagent generation).
- **`disabled.gates` (`Gate-01a`, `Gate-01b`, `Gate-Design`, `Gate-02`, `Gate-03`, `Gate-Sec`, `Gate-04`, `Gate-05`):** Omits specified human approval gates from inline gate lists.
- **`disabled.mechanisms` (`"tdd"`, `"handoffs"`, `"graphify"`, `"code-review"`, `"delegation"`, `"hooks"`):** Disables core workflow behaviors cleanly (`qualityGates` booleans `requireTddRedGreen: false`, `requireIndependentCodeReview: false`, `requireGraphifyCheck: false` also toggle the matching mechanism if set to `false`).

---

### Recipe 5 — Control Inline Token Budget or Reference Mode
Configure `customizations` inside `.aief/config.json`:

```json
"customizations": {
  "overlayDir": ".aief/custom",
  "promptInjectionMode": "inline",
  "inlineMaxBytes": 16384
}
```

- **`overlayDir`:** Relative path inside the consumer repo (default `.aief/custom`). Traversal (`..`), absolute paths, or symlinks fail closed.
- **`promptInjectionMode`:**
  - `"inline"` *(default)*: embeds all non-empty overlay markdown blocks directly into platform entry files.
  - `"reference"`: keeps entry files minimal and lists paths (`Read .aief/custom/...`) instead of inlining content.
- **`inlineMaxBytes` (`1024..65536`):** UTF-8 cap for inline overlay content; if exceeded, appends an explicit truncation note pointing agents to remaining files under `overlayDir`. With Codex enabled the space can be smaller: Codex cuts `AGENTS.md` at 32 KiB, so the composed file stays within it.

---

### Recipe 6 — Add Custom Slash Prompts Across Platforms (`.aief/custom/prompts/*.md`)
Create `.aief/custom/prompts/api-audit.md` (single-segment slug, cannot override built-in `requirements-interview`, `validate-framework`, or `workflow`):

```markdown
---
description: "Audit API endpoints against OpenAPI and auth rules"
---
Inspect all changed controllers and schemas for missing auth checks or breaking contract changes.
```

Run `python .aief/scripts/compose.py`:
- Projects `.github/prompts/api-audit.prompt.md` (**Copilot**), `.claude/commands/api-audit.md` (**Claude Code**), `.gemini/commands/api-audit.toml` (**Gemini CLI**), and indexes `/api-audit` inside `AGENTS.md`.
- Tracked under `"ownership": "consumer_custom_prompt"`; deleting the source file prunes unmodified generated prompts automatically.

---

### Recipe 7 — Configure Custom MCP Servers Across Platforms (`.aief/custom/mcp.json`)
Create `.aief/custom/mcp.json` using standard `"mcpServers"` format (`"disabled": true` skips an entry cleanly; **never** embed literal API keys — always use `${ENV_VAR}` placeholders):

```json
{
  "mcpServers": {
    "github": {
      "type": "http",
      "url": "https://api.githubcopilot.com/mcp/readonly",
      "headers": {
        "Authorization": "Bearer ${GITHUB_PERSONAL_ACCESS_TOKEN}"
      }
    }
  }
}
```

This is GitHub's official server in read-only mode; remove `/readonly` from the URL to allow writes. It replaces `@modelcontextprotocol/server-github`, which is no longer supported.

Run `python .aief/scripts/compose.py`:
- Generates `.mcp.json` (**Claude Code**), `.vscode/mcp.json` (**GitHub Copilot** `"servers"` schema), `[mcp_servers.*]` blocks inside `.codex/config.toml` (**Codex**), `"mcpServers"` inside `.gemini/settings.json` (**Gemini CLI**), and `.agents/mcp_config.json` (**Antigravity**).
- Writes `${VAR}` the way each platform expects: `${env:VAR}` for Copilot in VS Code, `bearer_token_env_var` / `env_vars` / `env_http_headers` for Codex (which does not expand `${VAR}`), unchanged elsewhere. Antigravity does not document `${VAR}`: check that the server connects there.
- Rejects hardcoded tokens/keys fail-closed (`BootstrapSecurityError`), and deleting `.aief/custom/mcp.json` prunes/reverts generated MCP configs automatically.

---

## 5. Letting Your AI Agent Manage Customizations For You

Because entry files include the self-maintenance rule (`run python .aief/scripts/compose.py automatically after editing .aief/custom/ or .aief/config.json`), you can customize via natural language in chat:
- *"Add a project rule under `.aief/custom/rules/testing.md` requiring Playwright traces on failure, and apply it."*
- *"Create a custom skill `.aief/custom/skills/api-errors/SKILL.md` documenting our RFC 9457 error envelope and re-compose."*
- *"Disable `caveman` and `tdd` in `.aief/config.json` and run `python .aief/scripts/compose.py`."*

---

## 6. Security Guards & Known Boundaries

1. **Path & Symlink Fail-Closed Guards:** `bootstrap.py`, `compose.py`, and `validate.py` reject `..` traversal, drive/absolute paths, Windows case-insensitive collisions (e.g., `my-skill` vs `My-Skill`), and symlinks or NTFS reparse points inside `overlayDir` or custom skills/agents.
2. **Untracked Protection:** Keep customizations inside `.aief/custom/`; direct edits to generated root files are preserved (`skipped_modified`) on `--update` and skip future automatic framework rule updates on those files until reconciled.
3. **Platform Coverage:** Inline composition, schemas, custom prompts/MCP, isolated `.aief/` layout, interactive brownfield wizard, and native skill projections are tested offline for all **5 platforms**. See [`adapters/compatibility-matrix.md`](../adapters/compatibility-matrix.md) for per-platform asset layouts and prerequisites.
