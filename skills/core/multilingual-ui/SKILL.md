---
name: multilingual-ui
description: "Rules for interfaces in more than one language: message keys, plurals, dates and numbers, missing translations. Use when writing or changing interface text in a multilingual project."
version: "1.0.0"
source: "first-party"
license: "Apache-2.0"
category: "core-sdlc"
tier: "core"
platforms: [antigravity, copilot, claude-code, codex, gemini-cli]
requires_tools: [read_file, write_file, edit_file]
dependencies: []
security_scope: "workspace-write"
---

# Multilingual Interfaces

Installed only when `language.interface` in the project configuration lists more than one language. The first is the main one.

1. **Library:** Use the translation library the project already has, or the one its framework provides. A new library is a new dependency and needs `Gate-02`.
2. **No text in the code:** Every visible string goes in the message files, including `aria-label`, `alt`, page titles, form errors, emails, and notifications.
3. **Keys describe the place, not the text:** `checkout.payment.submit`, not `pay_now` or the sentence itself. Reuse a key only where the meaning is the same.
4. **Whole sentences:** Never join translated pieces. Use named placeholders: `Hello {name}`.
5. **Plurals and gender:** Use the library's plural forms (ICU or equivalent), never `count === 1 ? a : b`. Languages differ: Italian and English have `one` and `other`, Polish and Arabic have more.
6. **Dates, numbers, currencies:** Format them with `Intl` or the framework equivalent, passing the active locale. Store dates in UTC and currency as an amount plus a code.
7. **Complete translations:** Add each key in every configured language in the same change. If you are unsure of a translation, write it and list it for the user to check; never leave the key empty.
8. **Missing text:** Fall back to the main language, never to a raw key. Log the missing key in development.
9. **Layout:** Leave room for text about 30% longer. Do not set fixed widths on buttons or labels. For right-to-left languages use logical CSS properties (`margin-inline-start`).
10. **Language choice:** Set `lang` on `<html>`, remember the user's choice, and keep it when they move to another page.

**Check before finishing:** one automated test that all message files have the same keys; the changed screens opened in the main language and in the one with the longest text.
