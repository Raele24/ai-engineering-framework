---
name: design-tokens
description: "Turns DESIGN.md or an existing palette into layered CSS variables (primitive -> semantic -> component). Does not choose the visual direction."
version: "1.0.0"
source: "first-party"
license: "Apache-2.0"
category: "ui-ux-design"
tier: "optional-frontend"
platforms: [antigravity, copilot, claude-code, codex, gemini-cli]
requires_tools: [read_file, write_file, edit_file]
dependencies: []
security_scope: "workspace-write"
---

# Design Tokens — Three-Layer CSS Variables

## 1. Purpose
Put the approved design into code as CSS variables, without hardcoded values. The values come from `DESIGN.md` when it exists: keep its token names (`colors.primary` becomes `--color-primary`) and never add colors or sizes it does not define.

## 2. Three-Layer Token Architecture
1. **Layer 1 — Primitive Tokens:** Raw palette values and scales (`--color-slate-900`, `--space-4`).
2. **Layer 2 — Semantic Tokens:** Intent-based aliases (`--surface-primary`, `--text-muted`, `--border-focus`) supporting light and dark themes.
3. **Layer 3 — Component Tokens:** Scoped component bindings (`--card-bg: var(--surface-primary)`).

## 3. Validation Criteria
- UI stylesheets reference semantic or component CSS variables rather than scattered hardcoded hex codes.
