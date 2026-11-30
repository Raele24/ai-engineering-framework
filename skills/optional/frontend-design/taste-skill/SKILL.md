---
name: taste-skill
description: "High-craft frontend art direction skill (brief inference, variance/motion/density dials, authentic typography, anti-template layout) for landing pages and modern UI redesigns."
version: "1.0.0"
source: "https://github.com/leonxlnx/taste-skill"
license: "MIT"
category: "ui-ux-design"
tier: "optional-frontend"
platforms: [antigravity, copilot, claude-code, codex, gemini-cli]
requires_tools: [read_file, write_file, edit_file]
dependencies: []
security_scope: "workspace-write"
---

# Design Taste Frontend (`taste-skill`)

## 1. Purpose
Inject intentional **art direction** and layout craft into modern UIs and landing pages without falling back to generic AI SaaS templates.

## 2. Core Workflow (Keep Concise)
1. **Brief Inference:** Before styling, infer product domain, target audience, and visual mood from `docs/specs/03-specification.md` and `docs/design/05-design-spec.md`.
2. **Tune 3 Design Dials:**
   - **Variance (`low` / `medium` / `high`):** Control grid asymmetry and section rhythm (use `low` for dense dashboards, `medium`/`high` for editorial/landing pages).
   - **Motion (`subtle` / `expressive`):** Prefer GPU-composited `transform`/`opacity` micro-transitions; always honor `prefers-reduced-motion`.
   - **Density (`compact` / `balanced` / `airy`):** Match information density to user task (compact for data tables, airy for hero/showcase).
3. **Typography & Real Composition:** Pair expressive display headings with readable body sans/mono; use real imagery/ratios and consistent spacing scales rather than repetitive equal-height 3-column icon cards.
4. **Pre-Flight Check:** Verify mobile breakpoints, contrast (`>= 4.5:1`), and zero `anti-slop` violations (no unrequested status banners, obvious subtitles, or template helper boxes).

## 3. Routing Boundary
- Use `taste-skill` for **art direction, layout rhythm, and motion/density dials**.
- Use `ui-ux-pro-max` for concrete color tokens, font pairings, and stack rules (`angular`/`react`).
- Use `modern-web-guidance` for native HTML/CSS Baseline primitives (`<dialog>`, Popover).
