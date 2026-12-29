# Core Rule: Context Handoff Protocol (`context-handoff-protocol.md`)

**Rule ID:** `CORE-RULE-02`  
**Scope:** Always-On Across All Platforms  
**Source of Truth:** `core/rules/context-handoff-protocol.md`  

---

## 1. Filesystem as State Machine
Agents must never rely solely on conversational chat history to transfer requirements, architecture constraints, or review findings between workflow phases.

## 2. When to Write a Packet
- `hotfix`: never.
- `standard`: only when another agent or session continues the work.
- `full`: at the end of each phase.

## 3. How to Write It
1. Write the deliverable on disk first (`docs/specs/`, `docs/adr/`, `docs/plans/`, source code, or report).
2. Run `scripts/handoff.py`. It calculates the file hashes, writes `.framework-state/handoffs/phase-<NN>-handoff.json` in the format of `core/schemas/handoff-packet.schema.json`, and updates `.framework-state/manifest.json`:
   ```bash
   python scripts/handoff.py --phase 9 --from backend-engineer --to code-reviewer --output src/api.py --decision "Keep the v1 routes"
   ```
3. Never write or edit a packet, a hash, or the manifest by hand. If a file changes before the next role starts, run the command again.

## 4. How to Receive It
1. Run `python scripts/handoff.py --check`. It fails if a file is missing, has no real hash, or changed after the handoff. `scripts/validate.py` also reports a broken latest packet.
2. Read the packet and the files it lists. Treat `decisions_locked` as non-negotiable constraints.
3. If the check fails, or an artifact is missing or marked `"awaiting_human_approval"`, stop and request the missing approval or artifact before proceeding.
