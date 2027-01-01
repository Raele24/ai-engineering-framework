# Changelog

All notable changes to the **AI Engineering Framework** are documented in this file.
The format follows [Semantic Versioning 2.0.0](https://semver.org/) ([`docs/CONTRIBUTING.md`](./docs/CONTRIBUTING.md#3-semantic-versioning-semver-200--stability)).

---

## [0.8.1] - 2027-01-01

**A shorter final phase on large, delicate changes.** When a change touched stored data, 0.8.0 could review, fix, and review again until the last rare case. Version 0.8.1 reviews once, in full, while the agent checks the app in the browser, then fixes what matters in one round. Small changes and simple features take about as long as with 0.8.0.

### Measured on real projects

The same requests from the same starting code, in real Claude Code sessions:

| Task | 0.8.0 | 0.8.1 | Difference |
| :--- | ---: | ---: | ---: |
| Large change with a database migration, time | 21.6 min | 13.3 min | **-38%** |
| of which after the code worked | 14 min | 5.5 min | **-61%** |
| same task, usage | 2,472,000 | 1,841,000 | **-26%** |
| Feature without risk areas, time | 6.6 min | 5.1 min | within normal variation |
| same task, usage | 725,000 | 719,000 | same |
| One-value change, time | 1.3 min | 1.4 min | same |

The large change adds a bank to the imports of a personal finance app. In 0.8.1 the single review found five serious problems, all fixed. We then ran 14 import sequences on both results: every sequence using one file format gave the right balance and movements in both versions. Mixing the bank's two formats, with equal amounts a few days apart, failed in 3 cases with 0.8.1 and in 2 with 0.8.0, which also warned in one of them: the extra reviews did buy some precision on rare cases. To keep them, ask for a second review or use the `full` profile.

Usage is tokens weighted by cost, with one run per case: a tendency, not a guarantee. Changes that only save new data, where the rules also differ, were not measured.

### What changes

- **Process by size.** In `standard`, a small change skips the spec, and has no reviewer outside the risk areas. Larger changes get one quick review; only larger changes in a risk area get a deep one. Two behaviors are never a small change, even in a few lines.
- **A clearer review.** The reviewer receives the user's request and checks that the change does what was asked, is correct, breaks nothing else, is secure, simple, and consistent with the project. Problems are fixed in one round. If there was no review, the agent says why.
- **Consistent at any size.** Even the smallest change follows `DESIGN.md` or the existing look, the ADRs, and the code conventions. The agent asks before departing from them.
- **Less waiting.** The review runs during the browser check. The full suite, build, and validation run once, at the end. A check that hangs is stopped and reported.
- **No duplicate checks.** Outside `full`, the review also covers security: `security-engineer` no longer runs on top of it.
- **Narrower risk areas.** Saving new data is no longer one by itself; migrating or deleting stored data is.

### How to update

Run `pipx upgrade ai-engineering-framework`, then `aief update .` in each project, and restart your tools: open sessions keep using the old instructions. Your customizations are kept. To keep the complete process, with separate QA and security, use the `full` profile.

---

## [0.8.0] - 2026-12-29

**The same work for about half the usage.** Version 0.8.0 rethinks how much process an AI agent really needs: small fixes stay small, reviews go where the risk is, and a new interface starts from your taste instead of the model's habits.

### Lighter on your credits

We ran the same tasks with both versions, in real Claude Code sessions on the same small project:

| Task | 0.7.3 | 0.8.0 | Usage | Time |
| :--- | ---: | ---: | ---: | :--- |
| Small fix | 296,000 | 108,000 | **-64%** | 0.9 → 0.4 min |
| Feature across interface and API | 770,000 | 353,000 | **-54%** | 3.0 → 1.6 min |

Both versions delivered the same working result. Usage is tokens weighted by cost, with one run per case: a tendency, not a guarantee. [Method and limits](https://github.com/Raele24/ai-engineering-framework/blob/v0.8.0/docs/TOKEN_OPTIMIZATION.md#5-measurements-for-080).

### What is new

- **Process that fits the task.** `hotfix`, `standard`, and `full` now really change what happens. A one-line fix no longer calls two reviewers; authentication, data, payments, security, and public APIs always get a deep review.
- **Design starts with you.** For a new interface, the agent asks four questions, proposes three different directions, and builds one screen. Nothing else starts until you approve real desktop and mobile screenshots. The approved look is saved in `DESIGN.md`, which every agent follows.
- **Official skills, untouched.** 31 skills are now exact copies of their official repositories, pinned and verified file by file. Eleven had been rewritten or summarized in earlier versions.
- **A safety net for commands.** Before an agent runs a destructive command, you are asked to confirm (Codex and Gemini CLI refuse it instead). Commits containing keys or `.env` files are stopped.
- **Native agents on Codex and Gemini CLI.** Every role now has its own agent file there too, as already on Claude Code and Copilot.
- **Only what your project needs.** Skill packs follow your stack: a Python project installs 1.6 MB instead of 6.7. Projects with an interface install more (12 MB), because the official design skills bring their data.
- **Your language.** The agent asks once which languages to use for interface, code, and documents, then respects them.
- **Fewer, better tests.** Logic, contracts, and regressions are tested. Layout and style are checked in the browser.

### Before you update

1. Upgrade the package with `pipx upgrade ai-engineering-framework`, then run `aief update .` in each project. Your customizations and installed skill packs are kept.
2. Restart your tools: open sessions keep using the old instructions.
3. On Codex, type `/hooks` once and approve the command guard.
4. To switch to the packs your stack needs, run `aief update . --optional-packs auto`.

Some skills have new names: `taste-skill` → `design-taste-frontend`, `brand-strategy` → `brand`, `grill-me` → `requirements-interview`, `agent-browser` → `browser-verification`, `web-design-guidelines` → `web-ui-standards`, `canvas-design` → `design-tokens`. The `/grill-me` command and your existing `disabled.skills` entries keep working.

**Not tested yet:** the command guard and native agents were checked with each platform's documented formats, not inside every application. If something does not work in yours, please [open an issue](https://github.com/Raele24/ai-engineering-framework/issues).

<details>
<summary><strong>Full list of changes</strong></summary>

### Changed
- **Official skills restored from their repositories:** 31 skills are now unmodified copies pinned to a commit or release. Eleven of them had been rewritten or summarized (`ponytail`, `graphify`, `find-skills`, `seo-audit`, `ai-seo`, `content-strategy`, `pricing`, `video-lens`, `video-use`, `modern-web-guidance`, `taste-skill`).
- **Renamed to the official names:** `taste-skill` is now `design-taste-frontend`, `brand-strategy` is now `brand`.
- **Framework skills that shared a name with a different official skill were renamed:** `grill-me` is now `requirements-interview`, `agent-browser` is now `browser-verification`, `web-design-guidelines` is now `web-ui-standards`, `canvas-design` is now `design-tokens`. The `/grill-me` command is unchanged. Existing `disabled.skills` entries keep working.
- `graphify` is no longer required reading for five roles: the official skill is 52 KB and the query commands are already in the core rules. It stays available on demand.
- `anti-slop` and `session-handoff` are now labelled as adaptations.
- **Workflow profiles change the process:** `hotfix` is one regression test and automatic checks, `standard` one approval and one final review, `full` every phase. Rules, risk areas, and review depth are in `core/rules/workflow-profiles.md`, installed in every project.
- **Lighter review:** one review at the end instead of one per change, deep only for authentication, data, payments, security, and public APIs. The reviewer has one required skill instead of three.
- **Delegation is no longer triggered by file count:** one session is the default; subagents are used for independent and large enough parts. `disabled.mechanisms: ["delegation"]` turns them off.
- **Fewer tests:** logic (including URL, state, and saved data in the interface), contracts, and regressions only. No tests for layout, style, or markup, and existing test files are extended first.
- `DESIGN.md` in the project root replaces `docs/design/05-design-spec.md`.
- **`ui-ux-pro-max` is a catalog, not required reading:** it is queried for one specific doubt and no longer chooses the look. `design-taste-frontend` is the main guide for art direction.
- `anti-slop` asks for one distinctive choice per screen that comes from the product, realistic content, and lists the default looks to avoid.
- **Native subagents on Codex and Gemini CLI:** every role is written to `.codex/agents/*.toml` and `.gemini/agents/*.md`, as already done for Claude Code and Copilot.
- **Claude Code subagents start with their required skills loaded** (`skills` in the agent file).
- **Playwright CLI replaces Playwright MCP** for visual checks: screenshots go to files instead of the context.
- **GitHub MCP template uses GitHub's official server**, read-only by default, instead of the unsupported `@modelcontextprotocol/server-github`.
- With Codex enabled, `AGENTS.md` stays within 32 KiB, beyond which Codex cuts it.
- The code reviewer reads a prepared diff (`scripts/review_diff.py`) and returns its findings; it no longer receives instructions its read-only tools cannot follow.
- **Instructions for one platform each:** `CLAUDE.md` no longer contains the commands of the other tools; `AGENTS.md` holds the common rules, and each platform finds its subagent command in its own file. `AGENTS.md` is about 45% smaller, because it no longer repeats the path of every skill and role.
- **One or two required skills per role.** The others are in the new `on_demand_skills` key of the role file. Required reading for the 13 roles together went from about 127,600 tokens in 0.7.3 to 18,700. Measurements in `docs/TOKEN_OPTIMIZATION.md`.
- **Skill packs follow the stack:** `--optional-packs auto` is the new default; `auto,<name>` adds a pack and `all` installs everything as before. Updates keep the installed packs and say when they differ. The Angular skills are installed only in Angular projects once the stack is known.
- **Graphify:** agents run `graphify query` or use normal search. They never read `graph.json` or the whole report, which can cost up to a million tokens.
- **Secret scan:** only changed and new files locally, the whole repository in CI or with `validate.py --full-scan`. Files ignored by Git and build folders are skipped.
- The framework repository no longer tracks its own `graphify-out/`: after cloning, `graphify .` builds it.
- `scripts/run_tests.py` runs tests in parallel (`--jobs`), including the test files that its list did not name.
- `bootstrap.py` and `compose.py` share one copy of the functions they had in common, and their two longest functions are split.
- `minimumTestCoveragePercent`, `enforcePreCommitSecretScan` and `allowActiveSecurityTesting` were removed from the generated config: no script enforced them. Existing configs stay valid.

- Documents aligned with 0.8.0. Test counts are no longer written in them, and a test checks their version.

### Fixed
- Secret checks also recognize EC, DSA, encrypted, and generic private keys.
- Antigravity hooks and MCP servers are written to `.agents/hooks.json` and `.agents/mcp_config.json`, the files Antigravity reads. The previous ones under `.aief/adapters/antigravity/` were read by nothing and are removed.
- MCP servers: Codex received `${VAR}` as literal text instead of the value, and Gemini CLI opened HTTP servers with the wrong transport.
- Copilot: agents name the current tools (`execute`, `web`, `agent`) and prompts use `agent` instead of `mode`. Gemini CLI settings use `context.fileName`.
- Handoff packets naming missing files or made-up hashes no longer pass validation.
- `aief update --profile` is applied instead of ignored.
- `.aief/state/` and script caches no longer show up as untracked files after switching to a branch without the framework.
- Files such as `.cs`, `.html` and `LICENSE` checked out with Windows line endings are no longer mistaken for customized files, which blocked their updates.
- `compose` no longer rewrites `.aief/lock.json` when nothing changed.
- `.gitignore` rules now exist for every detected stack, plus secrets, editors and operating systems. `--merge-gitignore` adds the missing ones to an existing file.
- `aief init` no longer starts the wizard on the Windows `NUL` device, and a cancelled setup exits with code 1.
- `init`, `update` and `compose` name the files they left untouched, list the Claude Code permissions missing from an existing `settings.json`, and say which tools must be restarted.
- `uvx ai-engineering-framework` works: the package now has an executable with its own name.

### Added
- **Command guard:** before an agent runs a shell command, `scripts/guard.py` asks for confirmation of destructive ones and refuses commits that contain keys or `.env` files, on all five platforms. Codex needs one approval with `/hooks`. `disabled.mechanisms: ["hooks"]` turns it off. See `docs/SECURITY.md`.
- **Rules for some files only:** `paths` in `.aief/custom/rules/*.md` keeps a rule out of the instructions loaded at every session.
- **Visual Spike and `Gate-Design`:** for new or redesigned UI, one screen with fake data is approved from real screenshots before planning, delegation, and tests (`workflows/visual-spike.md`).
- **Visual brief and directions:** the Visual Spike starts with four questions and three different directions, with typefaces chosen from the references rather than from a generator's defaults, and the agent corrects its own screenshot once before showing it.
- **`DESIGN.md` in Google's open format**, written after approval and read by every agent before a UI change.
- **Project language:** `language` in the config (interface, code, documents), asked by the setup wizard, set with `--language`, or asked by the agent before the first change.
- `multilingual-ui` skill, installed only when the project has more than one interface language.
- `scripts/handoff.py` writes and checks handoff packets with real file hashes.
- Copy-and-paste installation prompt for AI agents in the README.
- `stop-slop`, the unmodified original behind `anti-slop` (41 skills in total).
- `skills/sources.json`, `scripts/sync_skills.py` (`--check`, `--outdated`, `--update`, `--fetch`) and `docs/SKILL_SOURCES.md`. Framework validation fails if an official skill differs from its original.
- Release checklist step and non-blocking release warning for official skills with a newer version.
- Upstream license files next to each official skill, when the official repository has one.

</details>

---

## [0.7.3] - 2026-11-30

### Added
- **Frontend Design Pack Expansion (`37 -> 39` Skills):**
  - Integrated **`modern-web-guidance`** (`skills/optional/frontend-design/modern-web-guidance/SKILL.md`, Apache-2.0): token-efficient query-on-demand CLI bridge (`npx modern-web-guidance@latest search/retrieve`) for native Baseline HTML/CSS/Web APIs (`<dialog>`, Popover API, CSS Anchor Positioning, INP/LCP, CSP/WebAuthn).
  - Integrated **`taste-skill`** (`skills/optional/frontend-design/taste-skill/SKILL.md`, MIT): compact art direction, variance/motion/density dials, and anti-template layout rules.
- **Zero-Token-Waste Frontend Skill Routing (`agents/ui-ux-designer.md`, `agents/frontend-engineer.md`):** Separated `ui-ux-pro-max` (tokens/palettes/stack), `taste-skill` (art direction/motion), `modern-web-guidance` (native browser APIs on demand), and `anti-slop` (restraint), with all `91/91` automated tests passing.

---

## [0.7.2] - 2026-11-30

### Added & Fixed
- **Mandatory Subagent Skill Propagation & UI Anti-Slop (`anti-slop/SKILL.md`, `compose.py`, `sync_adapters.py`, `agents/*.md`, `test_22`):** Expanded `skills/core/anti-slop/SKILL.md` with explicit **Banned UI & Interface Slop Patterns** (forbidding unrequested colored status banners, obvious explanatory subtitles, and template callout boxes); required parent orchestrators to pass `<role>.md` and active `required_skills` `SKILL.md` paths (`tdd-cycle`, `anti-slop`, UI/stack skills) inside every subagent prompt before editing; filtered `render_platform_agent_files()` per role and `disabled.*` controls; fixed `_resolve_skill_source_dir()` so standalone `compose.py` preserves fresh projected skills instead of overwriting them from stale `~/.cache/aief` bundles (`91/91` automated tests passing).
- **PyPI Package Release Notes & Migration Guide (`.github/workflows/release-on-version-bump.yml`):** GitHub Releases now render the matching `CHANGELOG.md` section plus PyPI install/upgrade commands.

### Migration Guide (Git -> PyPI Package)
If you previously installed `aief` from GitHub (`pipx install git+https://github.com/Raele24/ai-engineering-framework.git`):
1. **One-time switch to PyPI:**
   ```bash
   pipx install --force ai-engineering-framework
   ```
2. **All future CLI upgrades:**
   ```bash
   pipx upgrade ai-engineering-framework
   ```
3. **Update each consumer project (non-destructive, preserves `.aief/custom/` & `config.json`):**
   ```bash
   aief update .
   ```
*(Zero-install option: `uvx ai-engineering-framework init .` or `uvx ai-engineering-framework update .`.)*

---

## [0.7.1] - 2026-11-24

### Fixed
- **Decoupled Independent `code-reviewer` Gate & Copilot/Multi-Platform Subagent Alignment (`316962a`, `test_21`):** Separated `Independent Code Review (HARD GATE)` from the `>=3` files / `>=2` layers threshold in `AGENTS.md`, `.github/copilot-instructions.md`, `.agents/rules/framework-core.md`, and `workflows/05-review-qa-and-security.md` so review runs on every code, UI, or config change regardless of file count; scoped Antigravity-only runtime terms (`invoke_subagent`, `define_subagent`, `TypeName=`, `conversationId`) out of non-Antigravity consumer workspaces and generalized shared `workflows/` (`03`, `04`, `05`) and `agents/` (`qa-engineer`, `ui-ux-designer`, `software-architect`), bringing the suite to `90/90` automated tests.
- **Clearer Consumer Custom-Overlay Path Guidance (`311d11d`, `test_20`):** Updated generated `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`, and `_format_overlay_section` to state exact `.aief/custom/{rules,skills,agents,prompts,mcp.json}` paths, `python .aief/scripts/compose.py`, and the prohibition on editing generated `.agents/skills/` / `.claude/skills/` / `.github/agents/` (`89/89` automated tests passing).
- **Consumer Validation for `.NET`/App JSON Configs & Disabled-Skill Workflow Links (`scripts/validate.py`, `704e00f`, `test_19`):** Scoped `check_json_files(..., mode="consumer")` to framework, platform, and root build/IDE configuration JSON files (with UTF-8 BOM `utf-8-sig` decoding), avoiding false positives on `.NET` `appsettings*.json` JSONC files or test fixtures; skipped broken-link errors in `.aief/workflows/` and `.aief/agents/` when targeting skills explicitly disabled in `disabled.skills` (`88/88` automated tests passing).

### Documentation
- **Upgraded Install & IDE Reload Documentation (`481d40f`, `ff1c8d3`):** Updated release installation guidance to `pipx install --force` / `uvx --refresh` and added IDE window reload / new-chat cache-refresh notes after `init`, `update`, and `compose`.

---

## [0.7.0] - 2026-11-24

### Added
- **Curated Skill Additions (`33 -> 37` Skills across `6` Optional Packs):**
  - Integrated MIT-licensed `prompt-master` (`nidhinjs/prompt-master` `v1.8.2`, with `UPSTREAM_SKILL.md`, `LICENSE`, `references/patterns.md`, and `references/templates.md`) under `skills/optional/communication/prompt-master/` (`default_enabled: false`, `security_scope: "read-only"`).
  - Integrated MIT / Apache-2.0 (`LICENSE.txt`) `ui-styling` (`claudekit`) under `skills/optional/frontend-design/ui-styling/` (`default_enabled: false`).
  - Added the new `backend-dotnet` optional pack (CLI alias `dotnet`) with MIT-licensed `dotnet-backend-patterns` (`wshobson/agents`) and `dotnet-best-practices` (`github/awesome-copilot`) under `skills/optional/backend-dotnet/` (`default_enabled: false`).

### Changed
- **Backward-Compatible Schema, CLI, Composition & Sync Extensions:**
  - Extended `core/schemas/skill-frontmatter.schema.json` with `backend-engineering` (`category`) and `optional-backend` (`tier`), and added optional `backendDotnet` to `core/schemas/framework-config.schema.json` (preserving compatibility with `v0.3.x`–`v0.6.x` configs lacking `backendDotnet`).
  - Updated `scripts/bootstrap.py` (`dotnet` alias and interactive TUI wizard pack index `6` for `backend-dotnet`), `scripts/compose.py`, `scripts/validate.py`, synced platform adapters (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`, `.agents/skills.json`, etc.), and automated tests (`87/87` tests passing at tag `v0.7.0`).

---

## [0.6.0] - 2026-11-22

### Added
- **Interactive Arrow-Key TUI Discovery & Migration Wizard (`scripts/bootstrap.py`, `aief_cli/cli.py`):** On interactive TTY fresh installs (`aief init`), performs read-only discovery before writing files, detects identical/duplicate legacy entry files (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`), provides a `↑`/`↓`/`Space`/`a`/`Enter`/`Esc` multi-select/select TUI (with clean `Ctrl+C`/`Esc` abort and ASCII fallback on non-TTY pipes) for target platforms, optional skill packs, per-file legacy migration actions (`copy`, `move` to `.aief/custom/rules/` with optional custom rule filename & old-file cleanup, `skip`, or `delete`), and external skill/rule unification, then outputs an explicit action receipt. Added `--yes` (`-y`), `--interactive` (`-i`), and `--no-import` CLI flags (`test_18_interactive_wizard_discovery_duplicates_and_actions`, bringing suite coverage to `87/87` automated checks).

### Fixed
- **Sub-Second Monorepo `pnpm` Validation (`scripts/validate.py`):** Replaced full-tree `Path.rglob()` scans in `check_json_files` and `check_secrets` with `_iter_workspace_files()` using `os.walk` directory pruning (`node_modules/`, `.git/`, `.angular/`, `dist/`, `.venv/`), cutting validation on large `pnpm` / Angular workspaces from minutes to `<1s`.
- **`.aief/.gitignore` Python Bytecode Hygiene & Nested Monorepo JSONC:** Added `__pycache__/` and `*.py[cod]` to `.aief/.gitignore` (auto-upgrading unmodified defaults on `aief update`) and enabled nested `.vscode/*.json` / `.devcontainer/*.json` JSONC support (`apps/web/.vscode/*.json`).
- **Sandbox-Safe Consumer Validation & Mandatory Subagent Gate:** Handled host-sandbox `PermissionError` (`[WinError 5]`) cleanly in `inspect_host_global_skill_visibility()`, added Windows sandbox fallback to `graphify`, and enforced a non-skippable `HARD GATE` on `>=3` modified/created files or `>=2` layers across `AGENTS.md`, `CLAUDE.md`, `.agents/rules/framework-core.md`, `adapters/antigravity/rules/framework-core.md`, `docs/WORKFLOW.md`, `workflows/04-tdd-and-implementation.md`, and `workflows/05-review-qa-and-security.md` (requiring layer delegation via `invoke_subagent`/`define_subagent` and independent `code-reviewer` execution reporting each `conversationId` + verdict when review is enabled).

---

## [0.5.0] - 2026-11-20

### Added
- **Isolated Consumer Layout (`.aief/`):** New consumer installations isolate all framework-managed runtime assets inside `.aief/` (`config.json`, `lock.json`, `state/`, `custom/`, `core/`, `agents/`, `skills/registry.json`, `workflows/`, `templates/`, `quality/`, `security/`, `scripts/`, `adapters/antigravity/`, `.aief/.gitignore`, `.aief/ENVIRONMENT_PREFLIGHT.md`, `.aief/gitignore.recommended`). Skill directories live solely in native platform paths (`.agents/skills/` and `.claude/skills/`) without duplicating skill files under `.aief/skills/`.
- **Single-Copy Rule & Overlay Injection (Zero `3x` Duplication):** Full inline rules, active gates, and `.aief/custom/` overlays live once in `AGENTS.md` (plus `CLAUDE.md` for Claude Code), while `GEMINI.md`, `.agents/rules/framework-core.md`, `.github/copilot-instructions.md`, and `.github/instructions/framework.instructions.md` emit slim platform-specific pointers to `AGENTS.md`.
- **Zero-Collision Brownfield Discovery (`scripts/validate.py` & `scripts/bootstrap.py`):** Consumer validation scans strictly `<skills_root>/core/` and `<skills_root>/optional/`, ensuring pre-existing host-app skills (`skills/<project>/SKILL.md`), custom rules (`.agents/rules/*.md`), and project `docs/` remain untouched and never trigger registry errors. Added brownfield regression test `test_17_vintgen_brownfield_isolation_no_skills_collision` (`86/86` automated checks green).
- **Short-Path Bundle Extraction (`aief_cli`, `setup.py`):** Packages framework assets into `aief_cli/bundle.zip` extracted to `~/.cache/aief/<version>-<hash>/` with zip-slip protection, eliminating Windows `WinError 206` (`MAX_PATH`) failures during `pipx`/`uvx` installation.
- **13 Canonical Specialist Roles & Subagent-First Orchestration (`agents/`, `compose.py`, `sync_adapters.py`):** Added `ui-ux-designer`, `data-engineer` (DB & Big Data), `backend-engineer`, `frontend-engineer`, and `ai-engineer`, expanded `devops-release-engineer` to `[9, 13]` (CI/CD pipelines, containers, deploy & rollback), added `Subagent-First Delegation` rules across `AGENTS.md` and stage runbooks (`workflows/02..06`), and expanded native `.claude/agents/*.md` and `.github/agents/*.agent.md` projection to cover every active role (preserving read-only reviewer guards and selective `disabled.agents` pruning).

### Changed
- Preserved full automatic **legacy layout detection (`"legacy"`)** in `compose.py`, `bootstrap.py`, `validate.py`, `preflight.py`, `aief_cli`, and `session-handoff` scripts for existing `v0.3.x` / `v0.4.x` consumer workspaces using root `project.framework.json` / `.framework-lock.json` / `.framework-state/`.

---

## [0.4.0] - 2026-11-19

### Added
- **Standalone Consumer Composition Engine (`scripts/compose.py`):** Shipped into every bootstrapped consumer repository so teams can edit `.framework-custom/` or `project.framework.json` and run `python scripts/compose.py` locally without upstream dependencies or custom changes being clobbered on framework updates.
- **Inline Auto-Loading Across All 5 Platforms:** Generated consumer entry points (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.agents/rules/framework-core.md`, `.github/copilot-instructions.md`, `.github/instructions/framework.instructions.md`) now embed active framework rules, active gates, and `.framework-custom/` instructions/rules directly inline (configurable via `customizations.promptInjectionMode` and `inlineMaxBytes`).
- **Consumer Custom Overlay Architecture (`.framework-custom/`):** Consumer-owned Tier 3 workspace overlay supporting custom project instructions (`instructions.md`, `rules/*.md`), custom native-projected skills (`skills/<name>/SKILL.md`, tracked as `consumer_custom_skill`), agent rule appends (`agents/<role>.append.md`), agent overrides or custom agents (`agents/<name>.md`, tracked as `consumer_custom_agent` with read-only reviewer enforcement), custom reusable slash prompts (`prompts/*.md`, tracked as `consumer_custom_prompt` across Copilot/Claude/Gemini CLI), custom MCP servers (`mcp.json`, tracked as `consumer_custom_mcp` with secret rejection across Claude/Copilot/Codex/Gemini CLI/Antigravity), and first-run brownfield auto-import (`imported/`).
- **Curated Skill Additions (`30 -> 33` Skills):** Added MIT-licensed `session-handoff` (`softaworks/agent-toolkit`, harmonized to `.framework-state/session-handoffs/`) under `skills/optional/context-engineering/`, plus `i-have-adhd` (`ayghri/i-have-adhd`) and `humanizer` (`blader/humanizer`, complementing core `anti-slop`) under `skills/optional/communication/`.
- **Granular Feature Toggles (`disabled.*`):** Backward-compatible `project.framework.json` schema (`core/schemas/framework-config.schema.json`) supporting `disabled.skills`, `disabled.agents`, `disabled.phases`, `disabled.gates`, and `disabled.mechanisms` (`tdd`, `handoffs`, `graphify`, `code-review`). Disabled skills/agents remain intact on disk under `skills/` and `agents/` for offline re-enabling while being pruned from native projections/subagents.
- **Standard PEP 517 Packaging (`pyproject.toml`, `aief` CLI) & Auto-Deploy Workflow ([`.github/workflows/release-on-version-bump.yml`](./.github/workflows/release-on-version-bump.yml)):** Installs directly via `uvx` / `pipx` / `pip` exposing `aief` (`init`, `update`, `compose`, `validate`, `preflight`, `check-sync`). On every push to `main` where `pyproject.toml` introduces a new version, CI verifies version parity + full suite, builds & smoke-tests the wheel, creates the GitHub tag + Release + SHA-256 checksums, and optionally publishes to PyPI via OIDC (`PYPI_PUBLISH_ENABLED=true`).
- **Tier E Automated Test Suite (`tests/test_m10_custom_composition.py`):** Added `16` deterministic tests covering inline composition, custom skills/agents/prompts/MCP, secret rejection, feature toggles, zero-flag CLI bootstrap, brownfield auto-import, JSONC validation, `pnpm` preflight detection, `session-handoff`/`i-have-adhd`/`humanizer`, packaging version parity + `aief` CLI, Graphify CLI detection/reporting, and safety guards (raising total suite coverage to `84/84` across Baseline + Tiers A–E).
- **Documentation Consolidation (`docs/README.md`, `docs/GETTING_STARTED.md`, `docs/CUSTOMIZATION_GUIDE.md`, `docs/CONFIGURATION.md`, `docs/INSTALLATION.md`, `docs/CONTRIBUTING.md`, `docs/SKILL_COMPATIBILITY_MATRIX.md`, `adapters/compatibility-matrix.md`):** Consolidated overlapping guides cleanly to `12` active docs for `v0.4.0`.

### Changed
- Integrated `scripts/compose.py` into `scripts/bootstrap.py`, preserving backward compatibility with Lockfile `v2.0.0`, legacy `v0.3.0` lockfiles, and `v0.3.x` `project.framework.json` configs lacking `disabled`/`customizations` keys.
- Updated `scripts/validate.py` in consumer mode to verify `.framework-custom/` safety, `consumer_custom_skill` / `consumer_custom_agent` ownership classes, disabled skill/agent pruning parity, and read-only reviewer constraints.

---

## [0.3.1] - 2026-11-19 (Release Candidate — Pending `Gate-04`)

### Added
- Canonical declarative capability model (`core/platform-capabilities.json` + stdlib `scripts/platform_capabilities.py`) tracking evidence states across Antigravity, GitHub Copilot, Claude Code, OpenAI Codex CLI, and Gemini CLI without over-claiming runtime verification.
- Native skill directory projection during consumer bootstrap (`.agents/skills/<name>/` and `.claude/skills/<name>/`) backed by Lockfile `v2.0.0` (`schema_version: "2.0.0"`) with ownership classes, two-phase atomic writes, safe pruning, relative Markdown link rewriting, and case-insensitive / traversal / NTFS reparse-point safety guards.
- Bounded stdlib HTTP/dev-server startup readiness helper (`scripts/readiness.py`) with angular/package endpoint derivation, fast build/`EADDRINUSE` failure detection, and strict child-PID-only cleanup.
- Deterministic 4-tier offline test runner (`scripts/run_tests.py`) consolidating `68` stdlib tests across Baseline (`13`), Tier A (`18`), Tier B (`18`), Tier C (`10`), and Tier D (`9`).
- Read-only host-global skill directory visibility (`INFO`) alongside three-tier validation severity reporting (`ERROR` / `WARNING` / `INFO`) in `scripts/validate.py`.

### Changed
- Parameterized `scripts/sync_adapters.py` and `scripts/bootstrap.py` to generate consumer-safe adapter references (`python scripts/validate.py --mode consumer`, `workflows/`, `core/rules/`) without upstream-only paths while keeping upstream framework CI intact.
- Dynamically derived upstream `.agents/skills.json` and `adapters/antigravity/skills.json` from `skills/registry.json` (`30/30` skills across `6` directories incl. `skills/optional/growth-media`).
- Aligned `adapters/claude-code/agents/code-reviewer.md` and `adapters/copilot/code-reviewer.agent.md` with platform-native read-only tool IDs, removed unsupported `subagent`/`mainAgent` frontmatter keys and top-level settings `"description"` keys, and refactored `adapters/antigravity/hooks.json` to schema-valid `"enabled": false` opt-in format.
- Updated `workflows/05-review-qa-and-security.md`, `docs/CONFIGURATION.md`, `docs/INSTALLATION.md`, and `adapters/compatibility-matrix.md` with Windows PowerShell `5.1` conventions and platform contract schemas.
- Preserved full backward compatibility and safe backup migration (`.framework-state/lock-backups/framework-lock-v0.3.0.json`) for legacy `v0.3.0` consumers.

---

## [0.3.0] - 2026-11-16

### Added
- Consumer vs. framework validation modes (`--mode auto|framework|consumer`) in `scripts/validate.py`.
- Optional skill pack filtering (`--optional-packs`) in `scripts/bootstrap.py`.
- Stack `.gitignore` templates (`--stacks dotnet,node/angular,python`) and Windows SDK preflight (`scripts/preflight.py`).

---

## [0.1.0] - 2026-11-16

### Added
- Canonical 15-phase SDLC specification (`docs/WORKFLOW.md`), 4 core rules (`core/rules/`), 4 JSON schemas (`core/schemas/`), 8 canonical agent roles (`agents/`), modular skills (`skills/`), 6 stage runbooks (`workflows/`), 5 platform adapter packages (`adapters/`), quality/security rubrics, and core CLI scripts.
