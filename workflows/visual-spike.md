# Runbook: Visual Spike (`Gate-Design`)

**When:** the first screen of a new UI, a redesign, or a screen the approved `DESIGN.md` does not cover. Skip it for small UI changes.  
**Position:** after the clarifications, before the full specification, the plan, and any delegation.  
**Who:** one agent in the current session, following [`agents/ui-ux-designer.md`](../agents/ui-ux-designer.md).  

**Shortcuts:**
- The user supplies a finished design or brand rules: skip sections 1 and 2 and follow them.
- An existing product has no `DESIGN.md` and keeps its look: write `DESIGN.md` from the current UI (section 7), ask the user to confirm it, and skip the rest.

---

## 1. Ask the Visual Brief
Ask these four questions in one message, together with the Phase 2 questions if those are still open. Skip what the user already answered. Add a recommended answer where the product suggests one.

1. **Audience and context:** who uses it, where, on which device, and in what state of mind?
2. **Character:** three adjectives, and one thing it must not feel like.
3. **References:** two or three products, sites, or objects they love, and what they like in each.
4. **Avoid:** colors, styles, or competitors it must not resemble.

If the user has no references, propose three real ones that fit the product, at least one from outside software (print, signage, instruments, packaging), and say what to borrow from each. Open them when you can; say so when you are working from memory.

Save the answers in `docs/design/brief.md`, in about ten lines.

## 2. Propose Three Directions
Write each one in at most six lines:
- **Idea:** a name and the fact about this product it comes from.
- **Composition:** what dominates the screen and how the rest is arranged.
- **Typography:** named typefaces and their roles, chosen from the brief and the references, not from the fonts a generator happens to include. If one must be downloaded, name it here with its source and license.
- **Color:** the main values and where they come from.
- **Reference:** what it borrows from the brief.
- **Cost:** what it makes harder.

Two directions that share composition, typography, or color are one direction. If a description would also fit a different product, rewrite it. Recommend one, then **stop and wait** for the user's choice, which can also be a mix. If the recommended typefaces need a download, ask for permission in the same message; if the user refuses, name the closest available alternative. Add the choice to `docs/design/brief.md`.

### Which design skill to read
Use only those installed. Read one guide, not all of them.

| Skill | Use it for |
| :--- | :--- |
| `design-taste-frontend` | **The guide** for directions and for building the screen. This runbook decides the steps, the number of screens, and the stops |
| `ui-ux-pro-max` | A catalog to query for one specific doubt: `python <skill>/scripts/search.py "<terms>" --domain <ux\|chart\|icons\|typography>` or `--stack <stack>`. Do not read its whole `SKILL.md`. Do not use `--design-system` to choose the look, or `--persist`: `DESIGN.md` is the only design source |
| `ui-styling` | Only in projects that use shadcn/ui or Tailwind, to build components |
| `design-tokens` | Turning `DESIGN.md` into CSS variables |
| `web-ui-standards` | Accessibility, responsive layout, and interface states |

What a script or catalog returns is raw material. Drop anything that contradicts the brief: a landing-page structure for an application, a style meant for another audience, a typeface chosen only because it was the default.

## 3. Build One Screen
1. Pick the screen that best represents the product: usually the one people use most, not the login.
2. Build it in the project's real stack, with realistic fake data in the project's interface language: plausible names, amounts, dates, long texts, and an awkward case.
3. Give it one distinctive choice that comes from the product (`anti-slop`, section 4).
4. Do not add authentication, real data, backend calls, other screens, tests, subagents, handoff packets, or a code review.

## 4. Look at It Before the User Does
1. Take real screenshots: desktop (1440 px wide) and mobile (390 px wide).
   - With `design-taste-frontend`, Node 22+, and Chrome or Edge: `node <skill>/scripts/look.mjs <localhost URL or HTML file> --quick` writes `desktop.jpg` and `phone.jpg` in `.taste-skill/look/`.
   - Otherwise use [`skills/core/browser-verification/SKILL.md`](../skills/core/browser-verification/SKILL.md).
   - No browser available: say so and ask the user to open the page. Never describe a screen you have not seen.
2. Fix what is broken: overflow, clipped text, missing fonts, low contrast.
3. Open the images and compare them with the brief, the chosen direction, and the references. Answer in one line each:
   - Is the chosen idea visible at first glance?
   - With the logo and the text removed, could this be any other product?
   - What is the weakest point?
4. Make **one** targeted correction, on the weakest point, and take new screenshots. Do not start a second round on your own: the user's opinion is worth more.

## 5. Show It
Show both screenshots, the distinctive choice with its reason, and what you corrected. Change it and take new screenshots until the user approves.

## 6. `Gate-Design`
**STOP.** Only the user's explicit approval of the screenshots opens this gate. Until then: no plan, no delegation, no other screens.

## 7. Freeze the Design
1. Save the approved screenshots as `docs/design/approved/<screen>-desktop.png` and `<screen>-mobile.png` (or `.jpg`).
2. Write `DESIGN.md` in the project root with the outline below. Describe what was approved, with the values used in the code; add nothing new.
3. Continue with the specification. The screen becomes the starting point: real data, authentication, tests, and the other screens come now.

From here every agent reads `DESIGN.md` before touching the UI and compares its screens with the approved screenshots. A different look needs a new spike.

### `DESIGN.md` outline
It follows the open [DESIGN.md format](https://github.com/google-labs-code/design.md): tokens in the front matter are the exact values, the text explains how to use them. Keep the section order, leave out sections that do not apply, and write in the project's document language (headings stay in English).

```markdown
---
version: alpha
name: <product>
colors:
  primary: "#......"
  surface: "#......"
  on-surface: "#......"
  error: "#......"
typography:
  headline-lg: { fontFamily: <name>, fontSize: 32px, fontWeight: 600, lineHeight: 1.15 }
  body-md: { fontFamily: <name>, fontSize: 16px, fontWeight: 400, lineHeight: 1.5 }
spacing: { sm: 8px, md: 16px, lg: 32px }
rounded: { sm: 4px }
components:
  button-primary: { backgroundColor: "{colors.primary}", textColor: "{colors.surface}", rounded: "{rounded.sm}" }
---

## Overview
Audience, character, the chosen direction, and the distinctive choice with its reason.
Approved screens: `@docs/design/approved/<screen>-desktop.png`, `@docs/design/approved/<screen>-mobile.png`.

## Colors
## Typography
## Layout
## Elevation & Depth
## Shapes
## Motion
## Voice & Content Strategy
## Components
Include the loading, empty, error, and disabled states.

## Do's and Don'ts
Include what the user asked to avoid.
```
