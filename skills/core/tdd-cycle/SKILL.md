---
name: tdd-cycle
description: "Red-Green-Refactor development for logic, contracts, and bug fixes during Phase 9, with specification traceability and circuit-breaker recovery."
version: "1.0.0"
source: "first-party"
license: "Apache-2.0"
category: "core-sdlc"
tier: "core"
platforms: [antigravity, copilot, claude-code, codex, gemini-cli]
requires_tools: [read_file, write_file, edit_file, run_command]
dependencies: []
security_scope: "workspace-write"
---

# TDD Cycle — Red-Green-Refactor Protocol

## 1. Purpose
Prove the logic, contracts, and bug fixes written in **Phase 9** with a small number of tests mapped to an approved acceptance criterion (`AC-xx` in `docs/specs/03-specification.md`).

**In scope:** business logic, interface logic (URL and state handling, saved data, validation), contracts between modules, every fixed bug (one regression test).
**Out of scope:** layout, style, markup, static text, library behavior. Check visual results in the browser.
**Fewer files:** extend the test file of the module you are changing; create a new one only if there is none.

## 2. Execution Protocol

### Step 1: RED (Write a Failing Test First)
1. Select the target acceptance criterion (`AC-xx`) from `docs/specs/03-specification.md` and task from `docs/plans/07-task-backlog.json`.
2. Write a focused unit or integration test asserting the expected `Given / When / Then` behavior.
3. Run the test runner and verify the test **fails for the expected reason** (not due to syntax or import errors).

### Step 2: GREEN (Make the Test Pass Minimalistically)
1. Write the minimum production code necessary to make the failing test pass.
2. Do not add speculative abstractions or unrequested features.
3. Run the tests of that module and confirm the new and existing ones pass.

### Step 3: REFACTOR (Clean Up Safely)
1. Remove duplication, improve naming, enforce strict typing, and satisfy linter rules.
2. Re-run the tests of that module. Run the full suite once, when the work is finished.

## 3. Circuit-Breaker Rule
If 3 consecutive attempts fail to turn a RED test GREEN:
1. Stop modifying production files immediately.
2. Revert broken uncommitted edits (`git checkout -- <file>`).
3. Document the blocker in `.framework-state/` and escalate to `software-architect` or the user.

## 4. Validation Criteria
- Test runner exits `0` with 100% passing assertions.
- Zero disabled/skipped tests (`@skip`, `xit`, `test.skip`) introduced to bypass failures.
