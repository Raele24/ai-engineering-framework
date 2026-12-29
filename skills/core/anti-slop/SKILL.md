---
name: anti-slop
description: "Eliminates predictable AI writing patterns, promotional filler, and bloated boilerplate from documentation, specs, and UI copy, and keeps interfaces from looking generic."
version: "1.0.0"
source: "https://github.com/hardikpandya/stop-slop"
license: "MIT"
category: "token-optimization"
tier: "core"
platforms: [antigravity, copilot, claude-code, codex, gemini-cli]
requires_tools: [read_file, edit_file]
dependencies: []
security_scope: "workspace-write"
---

# Anti-AI Slop — High-Signal Technical Prose & UI Skill

> Framework adaptation of [`hardikpandya/stop-slop`](https://github.com/hardikpandya/stop-slop) (MIT, Hardik Pandya) with added UI rules. The unmodified original is the `stop-slop` skill.

## 1. Purpose
Enforce clear, direct, minimalist output across specifications (`Phase 3`), ADRs (`Phase 5`), code comments & UI copy/templates (`Phase 9`), review reports (`Phase 10`), and documentation (`Phase 14`).

## 2. Banned AI Prose Slop Patterns
1. **Banned Promotional Filler Words:** Never use *delve, tapestry, testament, realm, symphony, beacon, landscape, pivotal, underscore, harness, leverage (as filler verb), seamless, cutting-edge, game-changing, robust (without metric), comprehensive (without scope list)*.
2. **Banned Negative Parallelisms:** Avoid formulaic *"It's not just X — it's Y"* or *"More than a tool, it is a paradigm."* State what the component does directly.
3. **Banned Superficial Participles:** Avoid trailing clauses like *"...ensuring seamless integration and fostering scalability."* Replace with concrete mechanics or delete.
4. **Banned Empty Hedging:** Remove *"It is important to note that"*, *"In conclusion"*, *"Needless to say"*.

## 3. Banned UI & Interface Slop Patterns
1. **Gratuitous Status & Telemetry Banners:** Never add unrequested colored alert, gradient, or info banners (e.g., green/blue *"Ready!"*, *"All systems synced"*, *"Live AI"* strips) unless explicitly specified in `docs/specs/03-specification.md` or `DESIGN.md`.
2. **Obvious Explanatory Subtitles & Helper Copy:** Never repeat a page title, section heading, or widget label in a generic subtitle (e.g., *"Manage your settings below"*, *"View and track your activity here"*). Delete microcopy that adds zero operational information.
3. **Template Callout & Padding Boxes:** Never pad minimalist screens with unrequested explanatory boxes, fake onboarding checklists, SaaS marketing cards, or redundant nested card wrappers.
4. **Visual Restraint Hierarchy:** Every badge, border, background tint, and container must justify a distinct data boundary or user action; remove decorative template chrome. Removing is not a style: an empty, neutral screen is as generic as a crowded one (section 4).

## 4. Distinctive UI
1. **One Distinctive Choice per Screen:** A composition, a type treatment, a way to show the data, or a color use that comes from what this product does. Write its reason in one line; "clean", "modern", and "minimal" are not reasons. Inside an approved `DESIGN.md`, apply its choice instead of inventing another.
2. **Realistic Content:** Plausible names, amounts, dates, long texts, and awkward cases in the interface language. No *Lorem ipsum*, *John Doe*, *Acme*, round numbers, or invented metrics and testimonials.
3. **Default Look to Avoid** unless the brief or `DESIGN.md` asks for it:
   - Grids of identical cards, and three cards with icon, title, and one line.
   - Purple or blue-violet gradients, glows, and glass panels.
   - Inter, Roboto, or a system font picked by default everywhere.
   - Centered hero with badge, large title, subtitle, and two buttons.
   - The same radius, shadow, and border on every element.
   - Icons in tinted squares, emoji as icons, small uppercase labels above every heading.
   - A row of number tiles on top of every dashboard.

   Swapping one item for another default (cream background with a serif, black with neon green) is the same mistake.

## 5. Positive Engineering Style Rules
- **Active Voice & Imperative Verbs:** `"Run python scripts/validate.py"` instead of `"Validation can be performed by running..."`.
- **Quantified Claims:** Replace `"fast startup"` with `"cold start < 50ms"`; replace `"minimal dependencies"` with `"zero third-party pip packages (Python 3.10+ stdlib only)"`.
- **Exact Identifiers:** Always wrap file paths, CLI flags, environment variables, and function names in backticks.

## 6. Validation Criteria
- Zero banned filler phrases in generated markdown files, comments, or UI labels.
- Zero unrequested decorative banners, obvious subtitles, or template explanatory boxes in React/Angular/HTML/LESS views. Every element communicates concrete state, data, or user action.
- New or redesigned screens: the distinctive choice can be named and explained by the product.
