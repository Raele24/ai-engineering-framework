# Skills Catalog, Installation & Compatibility Matrix (`SKILL_COMPATIBILITY_MATRIX.md`)

**Version:** `0.8.0`

---

## 1. Installation Policy & Optional Packs

Canonical skills live under `skills/` (`41` skills across `core/` and `6` `optional/` packs, indexed by [`skills/registry.json`](../skills/registry.json)). Consumer workspaces store `.aief/skills/registry.json` and project native skill folders once under `.agents/skills/<name>/SKILL.md` (and `.claude/skills/<name>/SKILL.md` when `claude-code` is enabled), plus custom project skills from `.aief/custom/skills/<name>/`.

- **Policy A (Repository-Local):** Markdown skills, offline CSV/reference datasets, and Python stdlib scripts under `skills/`. Installed via `aief init` / `bootstrap.py`.
- **Policy B (External CLI — User Approval Required):** Optional host binaries such as `rtk` (`rtk-ai/rtk`) or `graphify` (`graphifyy`). Never installed silently by framework scripts.
- **Policy C (Excluded References):** Overlapping packages kept out of runtime to prevent prompt bloat.

### Available `--optional-packs` Values
`aief init` and `scripts/bootstrap.py` default to `auto`: the packs for the detected stack ([rules](./INSTALLATION.md#42-optional-skill-pack-filtering)). Pass `--optional-packs` to choose others, or disable individual skills anytime in `.aief/config.json` (`disabled.skills`):

| Pack ID | Skills Included | Count |
| :--- | :--- | :---: |
| *(Core — Always Installed)* | `requirements-interview`, `tdd-cycle`, `ponytail`, `adr-writer`, `graphify`, `browser-verification`, `find-skills`, `anti-slop`; `multilingual-ui` only with more than one interface language | `9` |
| `communication` | `caveman`, `rtk-cli`, `i-have-adhd`, `humanizer`, `stop-slop`, `prompt-master` | `6` |
| `context-engineering` | `context-optimization`, `context-compression`, `filesystem-context`, `memory-systems`, `session-handoff` | `5` |
| `agent-architecture` | `multi-agent-patterns`, `tool-design`, `evaluation`, `self-improvement-loops` | `4` |
| `frontend-design` *(alias `design-ui`)* | `ui-ux-pro-max` (BM25 `search.py` + CSV data), `angular-developer` (guides), `angular-new-app`, `web-ui-standards`, `design-tokens`, `ui-styling` (`shadcn/ui` + Tailwind CSS + helper scripts), `modern-web-guidance`, `design-taste-frontend` | `8` |
| `growth-media` | `seo-audit`, `ai-seo`, `content-strategy`, `pricing`, `brand`, `video-lens`, `video-use` | `7` |
| `backend-dotnet` *(alias `dotnet`)* | `dotnet-backend-patterns`, `dotnet-best-practices` | `2` |
| `none` / `all` | Core-only (`9`) or full catalog (`41`) | — |

### Optional External CLIs (Policy B)
- **RTK (`rtk-ai/rtk`):** Compresses terminal output (`git`, `pytest`, `npm`, `cargo`). Install with `winget install -e --id rtk-ai.rtk --accept-source-agreements --accept-package-agreements`. Without it, `rtk-cli` falls back to compact CLI flags.
- **Graphify (`graphifyy`):** Builds AST/concept graphs (`graphify-out/`) for repos with $\ge 15$ files (or $> 2,000$ LOC). Install with `pipx install graphifyy`. If missing, `bootstrap.py`, `validate.py`, and Phase 1 report it explicitly without blocking work.

---

## 2. Platform Skill Discovery Paths

| Platform | Support | Native Skill Discovery Path | Bundled Scripts & `references/` Support |
| :--- | :---: | :--- | :--- |
| **1. Google Antigravity** | **`SUPPORTED`** | `.agents/skills.json` + `.agents/skills/<name>/SKILL.md` (workspace); `~/.gemini/config/skills/` (host-global) | `read_file` for `references/*.md`; shell execution for `scripts/*.py` |
| **2. OpenAI Codex CLI** | **`SUPPORTED`** | `.agents/skills/<name>/SKILL.md` (workspace) & `~/.codex/skills/` + `AGENTS.md` | Supported under `workspace-write` sandbox |
| **3. Claude Code** | **`SUPPORTED`** | `.claude/skills/<name>/SKILL.md` (workspace) & `~/.claude/skills/` | Supported via `Read` / `Bash` |
| **4. GitHub Copilot** | **`SUPPORTED`** | `.agents/skills/<name>/SKILL.md` (VS Code Agent Mode) + `.github/prompts/*.prompt.md` | Supported in VS Code Agent Mode |
| **5. Gemini CLI** | **`SUPPORTED`** | `.agents/skills/<name>/SKILL.md` + `GEMINI.md` + `.gemini/commands/*.toml` | Supported in trusted workspaces |

---

## 3. Per-Skill Activation (All 41 Registered Skills)

Origin, pinned version, and license of each skill: [`SKILL_SOURCES.md`](./SKILL_SOURCES.md).

| Skill Name | Tier | Activation |
| :--- | :--- | :--- |
| `requirements-interview` | `core` | `.github/prompts/grill-me.prompt.md`, `.claude/commands/grill-me.md`; Phase 2 / `/grill-me` |
| `tdd-cycle` | `core` | `AGENTS.md`; Phase 9 & 11 |
| `ponytail` | `core` | `AGENTS.md`; Phase 5, 9, 10 |
| `adr-writer` | `core` | `AGENTS.md`; Phase 5 |
| `graphify` | `core` | `AGENTS.md`, `GEMINI.md`; repos $\ge 15$ files |
| `browser-verification` | `core` | `AGENTS.md`; Phase 4 & 11 UI checks |
| `find-skills` | `core` | `AGENTS.md`; on-demand discovery |
| `anti-slop` | `core` | `AGENTS.md`; Phase 3, 5, 10, 14 |
| `multilingual-ui` | `core` | Projects with more than one interface language |
| `caveman` | `optional-communication` | `AGENTS.md`; `/caveman` or User Rule |
| `rtk-cli` | `optional-communication` | `integrations/rtk/`; auto when `rtk` in `PATH` |
| `i-have-adhd` | `optional-communication` | `AGENTS.md`; short structured updates |
| `humanizer` | `optional-communication` | `AGENTS.md`; prose editing alongside `anti-slop` |
| `prompt-master` | `optional-communication` | `AGENTS.md`; explicit prompt-engineering requests |
| `context-optimization` | `optional-context` | `AGENTS.md`; context $>60\%$ or large outputs |
| `context-compression` | `optional-context` | `AGENTS.md`; long trajectories / handoffs |
| `filesystem-context` | `optional-context` | `AGENTS.md`; outputs $>2000$ chars |
| `memory-systems` | `optional-context` | `AGENTS.md`; cross-session entity memory |
| `session-handoff` | `optional-context` | `AGENTS.md`; chat switches (`.aief/state/session-handoffs/`, legacy `.framework-state/session-handoffs/`) |
| `multi-agent-patterns` | `optional-agent-architecture` | `AGENTS.md`; Phase 8 (`planner-orchestrator`) |
| `tool-design` | `optional-agent-architecture` | `AGENTS.md`; CLI/MCP design |
| `evaluation` | `optional-agent-architecture` | `AGENTS.md`; Phase 10 & 11 |
| `self-improvement-loops` | `optional-agent-architecture` | `AGENTS.md`; Phase 15 |
| `ui-ux-pro-max` | `optional-frontend` | On demand: a search for one specific doubt. Does not choose the look |
| `angular-developer` | `optional-frontend` | `AGENTS.md`; Angular apps |
| `angular-new-app` | `optional-frontend` | `AGENTS.md`; scaffolding Angular workspaces |
| `web-ui-standards` | `optional-frontend` | `AGENTS.md`; web UI implementation & QA |
| `design-tokens` | `optional-frontend` | Turning `DESIGN.md` into CSS variables |
| `ui-styling` | `optional-frontend` | `AGENTS.md`; Phase 5, 9, 10, 11 (`shadcn/ui` + Tailwind CSS) |
| `seo-audit` | `optional-growth` | Public websites (toggle via `disabled.skills`) |
| `ai-seo` | `optional-growth` | `llms.txt` & GEO |
| `content-strategy` | `optional-growth` | On-demand |
| `pricing` | `optional-growth` | On-demand |
| `brand` | `optional-growth` | On-demand |
| `video-lens` | `optional-growth` | Video analysis |
| `video-use` | `optional-growth` | Video editing/demos |
| `dotnet-backend-patterns` | `optional-backend` | `AGENTS.md`; Phase 5, 9, 10 (C#/.NET APIs, EF Core, Dapper, xUnit) |
| `dotnet-best-practices` | `optional-backend` | `AGENTS.md`; Phase 9 & 10 (C#/.NET DI, primary constructors, MSTest/Moq) |
| `modern-web-guidance` | `optional-frontend` | HTML/CSS and client-side JS tasks (retrieves guides through `npx`) |
| `design-taste-frontend` | `optional-frontend` | `ui-ux-designer`; main guide for new or redesigned UI, with a browser check (Node 22+, Chrome/Edge) |
| `stop-slop` | `optional-communication` | Prose editing |

---

## 4. Curation & Deduplication Notes

1. **`RTK` vs. `Headroom`:** Selected `RTK` (`rtk-ai/rtk`, $<10\text{ms}$ Rust binary) instead of `Headroom` (`OPENAI_BASE_URL` proxy unsupported by IDE OAuth sessions).
2. **`ui-ux-pro-max` & `ui-styling` vs. `design` packs:** Retained `ui-ux-pro-max` + `angular-developer` + `web-ui-standards` + `design-tokens` + `ui-styling` (`shadcn/ui` + Tailwind CSS with helper scripts), avoiding `591 KB` of overlapping `design` pack markdown.
3. **`Agent-Skills-for-Context-Engineering`:** Included the 8 operational skills and skipped the 5 conceptual background essays (~`250 KB` saved).
4. **`anti-slop`, `stop-slop` & `humanizer`:** `stop-slop` is the unmodified original that `anti-slop` adapts and extends with UI rules. Lightweight `anti-slop` stays in `core` for automatic Phase 3/5/10/14 code/spec hygiene, while `humanizer` (`optional-communication`) handles detailed 24-pattern Wikipedia prose editing and can be disabled anytime via `disabled.skills`.
5. **`backend-dotnet` pack:** Pairs `dotnet-backend-patterns` (architecture, EF Core/Dapper, caching, xUnit) with `dotnet-best-practices` (XML docs, primary constructors, `ResourceManager`, MSTest/Moq, security) as an opt-in pack (`default_enabled: false`) so non-.NET repos carry zero `.NET` guidance overhead.
