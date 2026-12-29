# Stage 4 Runbook: Test-Driven Development & Implementation (Phase 9)

**Canonical Reference:** [`AGENTS.md`](../AGENTS.md) & [`core/rules/engineering-principles.md`](../core/rules/engineering-principles.md) (Phase 9)  
**Responsible Roles:** [`backend-engineer`](../agents/backend-engineer.md), [`frontend-engineer`](../agents/frontend-engineer.md), [`data-engineer`](../agents/data-engineer.md), [`ai-engineer`](../agents/ai-engineer.md), [`devops-release-engineer`](../agents/devops-release-engineer.md), [`implementation-engineer`](../agents/implementation-engineer.md)  
**Required Skills:** [`tdd-cycle`](../skills/core/tdd-cycle/SKILL.md), [`anti-slop`](../skills/core/anti-slop/SKILL.md), plus task-specific domain skills  
**Profiles:** what each profile keeps of this stage is in [`core/rules/workflow-profiles.md`](../core/rules/workflow-profiles.md)  

---

## Step 1: Load Clean Context
1. Read `docs/specs/03-specification.md`, `docs/adr/ADR-*.md`, the assigned task in `docs/plans/07-task-backlog.json`, and `DESIGN.md` for UI work (those that exist).
2. Load [`skills/core/tdd-cycle/SKILL.md`](../skills/core/tdd-cycle/SKILL.md), [`skills/core/anti-slop/SKILL.md`](../skills/core/anti-slop/SKILL.md), and any assigned domain skills (e.g., `web-ui-standards`, `angular-developer`).
3. Work in this session unless section 3 of [`workflow-profiles.md`](../core/rules/workflow-profiles.md) calls for delegation. When it does, give each subagent its `target_files`, `agents/<role>.md`, and only the `SKILL.md` files its task needs, to read BEFORE editing.

## Step 2: Execute Red-Green-Refactor Loop
For each task with logic, contracts, or a bug to fix ([`quality/tdd-protocol.md`](../quality/tdd-protocol.md)):
1. **RED:** Write the automated unit/component test in `test_files` verifying the target `AC-xx`. Run `verification_command` and confirm it fails as expected.
2. **GREEN:** Implement the minimal production logic in `target_files` to make the test pass.
3. **REFACTOR:** Clean up code structure, typing, and lint warnings while keeping all tests green.

For layout and style, skip the test: build it, then compare it in the browser with `DESIGN.md` and the approved screenshots.

## Step 3: Circuit Breaker & Handoff
1. If any test fails 3 consecutive fix attempts, stop immediately, revert uncommitted broken mutations, and escalate.
2. Once tests and linters pass, write the handoff packet if the profile requires it (`python scripts/handoff.py --phase 9 --from <role> --to <role> --output <file>`) and continue with Stage 5 (`05-review-qa-and-security.md`).
