# Code Review Rubric (`quality/code-review-rubric.md`)

**Applies To:** Phase 10 (`code-reviewer`)  

---

## 1. Severity Classification

| Severity | Definition | Action Required |
| :--- | :--- | :--- |
| **`BLOCKER`** | Security vulnerability, leaked secret, failing test, missing `AC-xx` implementation, data-loss bug, or broken build | **Blocks Phase 11/13.** Must be fixed. |
| **`MAJOR`** | Wrong result in normal use, existing feature broken, architectural boundary violation (`ADR` breach), missing error handling, untested logic, contract, or bug fix, or circular dependency | **Blocks Phase 11/13.** Must be fixed or explicitly waived by human user. |
| **`MINOR`** | Problem that is rare or has a limited effect, needless complexity or duplication, redundant test, misleading name, comment, or document | Fix in the same round as the others. |
| **`NIT`** | Purely stylistic preference not covered by automated formatter | Do not report. |

---

## 2. Depth

- **Quick:** the diff, the code directly connected to it, and the project decisions it touches. About 10 file reads or searches.
- **Deep:** also every caller and error path involved. Try to break the change. About 25 file reads or searches.

At the limit, return what you found and say what you did not cover.

## 3. Checklist

Every finding says what is wrong, where, and what it causes.

1. **What Was Asked:** Does the change do what the user asked, completely and without unrequested extras? Is every `AC-xx` it touches in `docs/specs/03-specification.md` implemented and checked: a test for logic (interface logic included) and contracts, a browser check for visual results? Missing tests for layout, style, or markup are not a finding.
2. **Correctness:** Is the logic right, in normal use and in the unusual cases that can really happen? Are errors handled explicitly, with useful messages?
3. **Nothing Else Broken:** Do the callers, the saved data, and the features that share this code still work?
4. **Security:** Are external inputs and file paths validated? Can anyone see or change what they should not? Are there no secrets or tokens?
5. **Simplicity:** Is it the simplest solution that works, reusing what the project already has, without duplication or dead code?
6. **Project Decisions:** Does it follow `DESIGN.md` (or the existing look), the ADRs in `docs/adr/`, and the code conventions, without circular imports?
7. **Anti-Slop:** Are comments, documents, and interface text free of filler and unrequested elements (`skills/core/anti-slop/SKILL.md`)?
