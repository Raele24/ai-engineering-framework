# Core Rule: Workflow Profiles (`workflow-profiles.md`)

**Rule ID:** `CORE-RULE-05`  
**Scope:** Always-On Across All Platforms  
**Source of Truth:** `core/rules/workflow-profiles.md`  

---

`workflowProfile` in the project configuration decides how much process a task gets.

| | `hotfix` | `standard` | `full` |
| :--- | :--- | :--- | :--- |
| **Use for** | Isolated bugs and small patches | Everyday features | New products, major features |
| **Before coding** | Reproduce the bug, if it is one | One short spec with its plan | Phases 1-8 |
| **Approvals** | `Gate-04` | `Gate-01b` for spec and plan together, `Gate-04` | All gates |
| **Tests** | One regression test per bug, and any new logic | Logic, contracts, regressions | The same, plus the main user journeys |
| **Implementation subagents** | None | Only if section 4 allows it | Assigned in Phase 8, following section 4 |
| **Review** | By size and risk (section 2) | By size and risk (section 2) | One per milestone, quick or deep by risk |
| **Separate `qa-engineer` and `security-engineer`** | None | None | Phases 11 and 12 |
| **Handoff packets** | None | Only when another agent or session continues | At the end of each phase |

In every profile:
- `Gate-02`, `Gate-Sec`, and `Gate-05` apply whenever their trigger occurs.
- `Gate-Design` applies to new or redesigned UI ([`workflows/visual-spike.md`](../../workflows/visual-spike.md)). That work is never a `hotfix`.
- Every change, however small, follows what the project has already decided: `DESIGN.md` or the existing look, the ADRs, and the code conventions. If the request goes against one of them, ask the user first. Before finishing, the author rereads the diff for this.

In `standard`, a small change (section 2) follows the `hotfix` column. In `full`, the user chose the complete process: do not shorten it without asking.

## 1. Risk Areas
Authentication, permissions, or exposure of personal data; migration or deletion of stored data; payments; security (secrets, cryptography, untrusted input); public APIs. Saving new data, or adding a table or an optional field, is not a risk area by itself.

## 2. Size and Review
**Small** means look or text only, or one behavior in up to about 100 changed lines, tests excluded. Two behaviors are never small, even in a few lines.

| Change | Outside the risk areas | In a risk area |
| :--- | :--- | :--- |
| **Small** | No reviewer | Quick review |
| **Larger** | Quick review | Deep review |

What the reviewer checks, and how far each depth goes, is in [`quality/code-review-rubric.md`](../../quality/code-review-rubric.md).

1. Ask for the review as soon as the code works and its tests pass. Give the reviewer the user's request along with the diff.
2. While it runs, check the screens in the browser.
3. Fix what both found in one round, with a test if it is logic.
4. Only if a `BLOCKER` or `MAJOR` finding was in a risk area, the same reviewer looks once more, at the fixes alone.

## 3. Final Checks
- While working, run only the tests of the code you are changing. Run the full suite, the build, and the validation once, after the fixes. If one fails, fix it, then repeat that one and the tests involved.
- Unless the user asks, do not break the code on purpose to test the tests, and do not build simulators.
- If a check hangs, or fails for a reason unrelated to the change, stop it, tell the user it did not pass, and go on. Do not investigate it inside this task.

## 4. When to Delegate Implementation
One session is the default. Delegate only if both are true:
1. **Independent:** each part has its own files, and the contracts between parts (API, schema, `DESIGN.md`) are already fixed.
2. **Worth it:** each part is large enough to repay a subagent that starts from zero and rereads the project.

The number of files or layers alone is not a reason. A risk area calls for a separate reviewer, not for more implementers. `disabled.mechanisms: ["delegation"]` turns implementation subagents off; reviews are controlled separately by `code-review`.
