# Core Rule: Engineering Principles (`engineering-principles.md`)

**Rule ID:** `CORE-RULE-01`  
**Scope:** Always-On Across All Platforms  
**Source of Truth:** `core/rules/engineering-principles.md`  

---

## 1. Specification Before Implementation
1. Never write production application code for a new feature or architectural change before clarifying ambiguities (`Phase 2: Grill Me`) and documenting testable acceptance criteria (`Phase 3: Specification Creation`). Two exceptions: a `hotfix` or small change ([`workflow-profiles.md`](./workflow-profiles.md)), and the single screen of a Visual Spike ([`workflows/visual-spike.md`](../../workflows/visual-spike.md)).
2. Every functional requirement must map to a deterministic `Given / When / Then` acceptance criterion (`AC-xx`).
3. Use the languages set in the project configuration (`language`) for interface text, code, and documents. If they are not set, ask the user before the first change.

## 2. Architectural Reduction & Simplicity
1. Prefer standard library primitives and existing repository conventions over adding new third-party dependencies.
2. Document every consequential architectural choice in an Architecture Decision Record (`docs/adr/ADR-xxxx.md`) before implementation.
3. When `graphify-out/graph.json` is present, query it (`graphify query "<question>"`, `graphify path`) before broad file-tree scans. If the command is missing or blocked, use normal search. Never read `graph.json` or the whole `GRAPH_REPORT.md`.

## 3. Test-Driven Development (TDD)
1. For logic, contracts between modules, and bugs, follow **Red $\rightarrow$ Green $\rightarrow$ Refactor** in `Phase 9`:
   - **RED:** Write an automated test that reproduces the bug or verifies the target `AC-xx`, and confirm it fails.
   - **GREEN:** Write the minimal production code required to pass the test.
   - **REFACTOR:** Clean up duplication, types, and naming while keeping all tests green.
2. Never delete, weaken, or skip an existing test solely to make a build pass.
3. Interface logic (URL and state handling, saved data, validation) is logic: test it. Do not test layout, style, or markup: check them in the browser. Extend an existing test file before creating a new one ([`quality/tdd-protocol.md`](../../quality/tdd-protocol.md)).

## 4. Delegation & Independent Review
1. **Delegation:** Work in one session by default. Delegate implementation only when the parts are independent and large enough ([`workflow-profiles.md`](./workflow-profiles.md), section 4). Give each subagent its own `target_files`, its `agents/<role>.md`, and only the `SKILL.md` files its task needs, to read BEFORE editing (at most 3–5 at a time).
2. **Independent review:** The reviewer never wrote the code it reviews: it runs in a fresh, read-only subagent and judges the actual diff. Whether it runs, and how deeply, depends on the size of the change and on the risk areas ([`workflow-profiles.md`](./workflow-profiles.md), sections 1 and 2).
3. **Circuit Breaker:** If an implementation fails the same test 3 consecutive times, stop mutating code, revert broken uncommitted edits, and report the root cause.

## 5. High-Signal, Anti-Slop Communication
1. Keep all technical documentation, commit messages, PR descriptions, code comments, and UI copy/templates concise, minimalist, and free of AI prose filler or gratuitous UI slop (`skills/core/anti-slop/SKILL.md`).
2. Never alter exact file paths, CLI flags, code identifiers, error messages, or negations (`not`, `never`, `only`).
