---
name: modern-web-guidance
description: "Query-on-demand Google Chrome Modern Web Guidance for Baseline HTML/CSS/Web APIs (<dialog>, Popover API, CSS Anchor Positioning, INP/LCP, CSP/WebAuthn) without legacy JS hacks."
version: "1.0.0"
source: "https://developer.chrome.com/docs/modern-web-guidance"
license: "Apache-2.0"
category: "ui-ux-design"
tier: "optional-frontend"
platforms: [antigravity, copilot, claude-code, codex, gemini-cli]
requires_tools: [read_file, run_command]
dependencies: []
security_scope: "read-only"
---

# Modern Web Guidance (`modern-web-guidance`)

## 1. Purpose & Token-Efficient Usage
Use Google Chrome's **Modern Web Guidance** **on demand** when building or refactoring browser UI primitives so agents use native Baseline HTML/CSS/Web APIs instead of legacy JS hacks (`z-index` battles, manual focus-traps, custom scroll/position listeners).

**Rule:** Never dump entire docs into context. Query only the specific pattern you need via CLI when `npx` is available:
```bash
npx modern-web-guidance@latest search "<topic>"
npx modern-web-guidance@latest retrieve "<slug>"
```

## 2. When to Trigger
- **Modals, drawers & top-layer UI:** Prefer native `<dialog>` (`showModal()`) and `::backdrop` over custom portal + focus-trap boilerplate.
- **Popovers, menus & tooltips:** Prefer HTML `popover` attribute + CSS Anchor Positioning (`anchor-name`, `position-anchor`) over manual bounding-rect JS listeners.
- **Performance & Core Web Vitals:** Check INP (yield long tasks, avoid layout thrashing) and LCP (`fetchpriority="high"`, responsive `srcset`, font loading).
- **Web Security & Auth:** Prefer WebAuthn/passkeys and strict CSP patterns where applicable.

## 3. Routing Boundary
- Use `modern-web-guidance` for **HTML/CSS/Browser Baseline APIs**.
- Use `ui-ux-pro-max` for design tokens, palettes, and stack conventions (`angular`/`react`).
- Use `taste-skill` for art direction, layout variance, and motion dials.
- Use `anti-slop` for visual/copy restraint.
