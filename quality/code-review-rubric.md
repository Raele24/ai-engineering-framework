# Code Review Rubric (`quality/code-review-rubric.md`)

**Applies To:** Phase 10 (`code-reviewer`)  

---

## 1. Severity Classification

| Severity | Definition | Action Required |
| :--- | :--- | :--- |
| **`BLOCKER`** | Security vulnerability, leaked secret, failing test, missing `AC-xx` implementation, data-loss bug, or broken build | **Blocks Phase 11/13.** Must be fixed in Phase 9 and re-reviewed. |
| **`MAJOR`** | Architectural boundary violation (`ADR` breach), missing error handling, untested logic, contract, or bug fix, or circular dependency | **Blocks Phase 11/13.** Must be fixed or explicitly waived by human user. |
| **`MINOR`** | Suboptimal naming, minor duplication, or documentation clarity issue | Fix before release or track in backlog. |
| **`NIT`** | Purely stylistic preference not covered by automated formatter | Optional; never block progression on `NIT` items. |

---

## 2. Review Checklist

Quick review: read the diff and answer 1, 3, and 4. Deep review (risk areas in `core/rules/workflow-profiles.md`): answer all, opening the sources, callers, and ADRs involved.

1. **Specification Traceability:** Does every `AC-xx` in `docs/specs/03-specification.md` map to production code and to a check: an automated test for logic and contracts, a browser check for visual results? Interface logic (URL and state handling, saved data, validation) needs a test like any other logic. Missing tests for layout, style, or markup are not a finding; redundant tests are a `MINOR` one.
2. **ADR & Architecture Compliance:** Does the diff respect all active ADRs in `docs/adr/` without introducing god-nodes or circular imports?
3. **Security Hygiene:** Are all external inputs validated? Are file paths sanitized against traversal? Are zero secrets or tokens present?
4. **Error Handling:** Are exceptions handled explicitly with actionable error messages rather than bare `except: pass` blocks?
5. **Anti-Slop Check:** Are comments, docstrings, markdown changes, and UI components/copy free of AI prose filler and unrequested UI slop (gratuitous status banners, obvious subtitles, template helper boxes) per `skills/core/anti-slop/SKILL.md`?
