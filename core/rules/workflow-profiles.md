# Core Rule: Workflow Profiles (`workflow-profiles.md`)

**Rule ID:** `CORE-RULE-05`  
**Scope:** Always-On Across All Platforms  
**Source of Truth:** `core/rules/workflow-profiles.md`  

---

`workflowProfile` in the project configuration decides how much process a task gets.

| | `hotfix` | `standard` | `full` |
| :--- | :--- | :--- | :--- |
| **Use for** | Isolated bugs and small patches | Everyday features | New products, major features |
| **Before coding** | Reproduce the bug | One short spec with its plan | Phases 1-8 |
| **Approvals** | `Gate-04` | `Gate-01b` for spec and plan together, `Gate-04` | All gates |
| **Tests** | One regression test | Logic, contracts, regressions | The same, plus the main user journeys |
| **Implementation subagents** | None | Only if section 3 allows it | Assigned in Phase 8, following section 3 |
| **Review** | Automatic checks only | One, at the end | One per milestone, then QA and security phases |
| **Handoff packets** | None | Only when another agent or session continues | At the end of each phase |

In every profile:
- `Gate-02`, `Gate-Sec`, and `Gate-05` apply whenever their trigger occurs.
- `Gate-Design` applies to new or redesigned UI ([`workflows/visual-spike.md`](../../workflows/visual-spike.md)). That work is never a `hotfix`.
- A change to a risk area gets a deep review.

In `standard`, a small isolated fix outside the risk areas follows the `hotfix` column. In `full`, the user chose the complete process: do not shorten it without asking.

## 1. Risk Areas
Authentication or permissions; stored or personal data (schemas, migrations, deletion); payments; security (secrets, cryptography, untrusted input); public APIs.

## 2. Review Depth
- **Quick:** the reviewer reads the diff and the rubric. It opens a source file only when the diff is not enough.
- **Deep:** it also reads the affected acceptance criteria, ADRs, callers, and error paths, and tries to break the change.
- Fix `BLOCKER` and `MAJOR` findings and confirm with the tests. Review again only if one of them was in a risk area.
- For UI, check the screens in the browser before asking for the review.

## 3. When to Delegate Implementation
One session is the default. Delegate only if both are true:
1. **Independent:** each part has its own files, and the contracts between parts (API, schema, `DESIGN.md`) are already fixed.
2. **Worth it:** each part is large enough to repay a subagent that starts from zero and rereads the project.

The number of files or layers alone is not a reason. A risk area calls for a separate reviewer, not for more implementers. `disabled.mechanisms: ["delegation"]` turns implementation subagents off; reviews are controlled separately by `code-review`.
