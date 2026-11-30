---
name: anti-slop
description: "Eliminates predictable AI writing patterns, promotional filler, vague adjectives, and bloated boilerplate from documentation, specs, and UI copy."
version: "1.0.0"
source: "https://hvpandya.com/stop-slop"
license: "MIT"
category: "token-optimization"
tier: "core"
platforms: [antigravity, copilot, claude-code, codex, gemini-cli]
requires_tools: [read_file, edit_file]
dependencies: []
security_scope: "workspace-write"
---

# Anti-AI Slop — High-Signal Technical Prose & UI Skill

## 1. Purpose
Enforce clear, direct, minimalist output across specifications (`Phase 3`), ADRs (`Phase 5`), code comments & UI copy/templates (`Phase 9`), review reports (`Phase 10`), and documentation (`Phase 14`).

## 2. Banned AI Prose Slop Patterns
1. **Banned Promotional Filler Words:** Never use *delve, tapestry, testament, realm, symphony, beacon, landscape, pivotal, underscore, harness, leverage (as filler verb), seamless, cutting-edge, game-changing, robust (without metric), comprehensive (without scope list)*.
2. **Banned Negative Parallelisms:** Avoid formulaic *"It's not just X — it's Y"* or *"More than a tool, it is a paradigm."* State what the component does directly.
3. **Banned Superficial Participles:** Avoid trailing clauses like *"...ensuring seamless integration and fostering scalability."* Replace with concrete mechanics or delete.
4. **Banned Empty Hedging:** Remove *"It is important to note that"*, *"In conclusion"*, *"Needless to say"*.

## 3. Banned UI & Interface Slop Patterns
1. **Gratuitous Status & Telemetry Banners:** Never add unrequested colored alert, gradient, or info banners (e.g., green/blue *"Ready!"*, *"All systems synced"*, *"Live AI"* strips) unless explicitly specified in `docs/specs/03-specification.md` or `docs/design/05-design-spec.md`.
2. **Obvious Explanatory Subtitles & Helper Copy:** Never repeat a page title, section heading, or widget label in a generic subtitle (e.g., *"Manage your settings below"*, *"View and track your activity here"*). Delete microcopy that adds zero operational information.
3. **Template Callout & Padding Boxes:** Never pad minimalist screens with unrequested explanatory boxes, fake onboarding checklists, SaaS marketing cards, or redundant nested card wrappers.
4. **Visual Restraint Hierarchy:** Every badge, border, background tint, and container must justify a distinct data boundary or user action; prefer whitespace and direct typography over decorative template chrome.

## 4. Positive Engineering Style Rules
- **Active Voice & Imperative Verbs:** `"Run python scripts/validate.py"` instead of `"Validation can be performed by running..."`.
- **Quantified Claims:** Replace `"fast startup"` with `"cold start < 50ms"`; replace `"minimal dependencies"` with `"zero third-party pip packages (Python 3.10+ stdlib only)"`.
- **Exact Identifiers:** Always wrap file paths, CLI flags, environment variables, and function names in backticks.

## 5. Validation Criteria
- Zero banned filler phrases in generated markdown files, comments, or UI labels.
- Zero unrequested decorative banners, obvious subtitles, or template explanatory boxes in React/Angular/HTML/LESS views. Every element communicates concrete state, data, or user action.
