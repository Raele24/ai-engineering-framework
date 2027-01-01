# Stage 3 Runbook: Planning, Decomposition & Delegation (Phases 6–8)

**Canonical Reference:** [`AGENTS.md`](../AGENTS.md) & [`core/rules/engineering-principles.md`](../core/rules/engineering-principles.md) (Phases 6, 7, 8)  
**Responsible Role:** [`agents/planner-orchestrator.md`](../agents/planner-orchestrator.md)  
**Required Skills:** [`find-skills`](../skills/core/find-skills/SKILL.md), [`anti-slop`](../skills/core/anti-slop/SKILL.md)  
**Profiles:** what each profile keeps of this stage is in [`core/rules/workflow-profiles.md`](../core/rules/workflow-profiles.md)  
**Human Approval Gates:** `Gate-03` (Implementation Plan Approval)  

---

## Step 1: Phase 6 — Project Planning
1. For new or redesigned UI, confirm that `Gate-Design` is approved ([`visual-spike.md`](./visual-spike.md)); otherwise stop.
2. Read `docs/specs/03-specification.md` and `docs/adr/ADR-*.md`.
3. Author `docs/plans/06-implementation-plan.md` defining milestones, dependency order, rollback points, and the **Category A / B / C** task classification matrix.
4. Pause at **`Gate-03`** for human approval of the implementation plan.

## Step 2: Phase 7 — Atomic Task Decomposition
1. Break the approved plan into atomic TDD tasks in `docs/plans/07-task-backlog.json`.
2. Every task must specify: `task_id`, `title`, `spec_ac_refs`, `target_files`, `verification_command`, and `dependencies`.
3. Add `test_files` only to tasks with logic, contracts, or a bug to fix, naming the existing file to extend when there is one. Layout and style tasks are verified in the browser.
4. Ensure parallel tasks have strictly disjoint `target_files`.

## Step 3: Phase 8 — Agent Assignment & Delegation
1. Decide whether to delegate with section 4 of [`workflow-profiles.md`](../core/rules/workflow-profiles.md). If not, implement the tasks in order in this session and skip this step.
2. Write `.framework-state/08-assignments.json` assigning each task to its specialist role (`backend-engineer`, `frontend-engineer`, `data-engineer`, `ai-engineer`, `devops-release-engineer`, or `implementation-engineer` for shared/CLI tasks) and listing the exact `SKILL.md` files to load.
3. Spawn isolated role subagents using your platform's subagent mechanism (Antigravity: `invoke_subagent`; Copilot: `runSubagent` / `.github/agents/<role>.agent.md`; Claude Code: `Agent` / `.claude/agents/`; Codex: `spawn_agent`); run up to 3–5 workers in parallel only when `target_files` are strictly disjoint.
4. Write the handoff packet if the profile requires it (`python scripts/handoff.py --phase 8 --from <role> --to <role> --output <file>`).
