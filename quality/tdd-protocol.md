# Test-Driven Development Protocol (`quality/tdd-protocol.md`)

**Applies To:** Phase 9 (`implementation-engineer`) and Phase 11 (`qa-engineer`)  

---

## 1. What to Test

| Test | Do not test |
| :--- | :--- |
| Business logic and calculations | Layout, style, markup, static text |
| Interface logic: URL and state handling, saved data, validation | Components that only display what they receive |
| Contracts between modules, APIs, persistence | Framework or library behavior |
| Every fixed bug, with one regression test | Trivial getters, mappings, and pass-through code |

- One test per behavior that can break, not per function or per file. Add boundary and invalid-input cases only where the code handles them differently.
- Extend the existing test file for that module. Create a new file only for a module that has none.
- No component test runner in the project? Move the interface logic into a plain function and test that; do not add a runner for it.
- Visual results are checked in the browser against the approved screenshots.

## 2. The Red-Green-Refactor Loop

1. **RED — Write the Failing Test First:**
   - Every task with logic in `docs/plans/07-task-backlog.json` references one or more acceptance criteria (`AC-xx`) from `docs/specs/03-specification.md`.
   - Write an automated test that exercises the target interface and asserts the `Then` postcondition of `AC-xx`.
   - Execute the test runner and observe the test fail.
2. **GREEN — Minimal Implementation:**
   - Write only the production code required to satisfy the failing test.
   - Re-run the test suite and verify the test passes.
3. **REFACTOR — Structural Cleanliness:**
   - Eliminate code duplication, extract clear helper functions, verify strict type annotations, and run linters.
   - Re-run the full test suite to verify zero regressions.

---

## 3. Test Quality Rules

- **Determinism:** Unit tests must not depend on wall-clock sleep timers, live external internet endpoints, or execution order.
- **No Self-Mocking:** Never mock the specific function or class under test. Use temporary directories (`tempfile.TemporaryDirectory`) for filesystem tests rather than brittle mocks.
