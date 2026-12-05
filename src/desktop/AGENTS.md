# Electron application and renderer build configuration

| File | Responsibility |
|---|---|
| [check-palette.mjs](check-palette.mjs) | Checks renderer and native desktop source for literal colors before building. |
| [build.mjs](build.mjs) | build (Electron application and renderer build configuration). |
| [package-lock.json](package-lock.json) | Pins the resolved Node dependency graph. |
| [package.json](package.json) | Declares Node dependencies and build commands. |
| [smoke-dom.cjs](smoke-dom.cjs) | Shared driver for focused Electron renderer checks. |
| [smoke-frontier.cjs](smoke-frontier.cjs) | Checks Frontier details, editing and progress. |
| [smoke-knowledge-cards.cjs](smoke-knowledge-cards.cjs) | Checks Knowledge card typography and responsive grids. |
| [smoke-library.cjs](smoke-library.cjs) | Checks Knowledge and Archive dialogs, legacy material snapshots and focus restoration. |
| [smoke-panel-icons.cjs](smoke-panel-icons.cjs) | Verifies painted navigation and heading icons in Electron for both themes. |
| [smoke-pedia-scopes.cjs](smoke-pedia-scopes.cjs) | Checks Knowledge collection filtering, foreign records and entry creation. |
| [smoke-question.cjs](smoke-question.cjs) | Verifies the question editor and whole-entry term references in Electron. |
| [smoke-schedules.cjs](smoke-schedules.cjs) | Checks information source and schedule cards, editing and workspace selection. |
| [smoke-term.cjs](smoke-term.cjs) | Verifies the term editor, child drafts and confirmed saves in Electron. |
| [smoke.cjs](smoke.cjs) | smoke (Electron application and renderer build configuration). |
| [tsconfig.json](tsconfig.json) | Stores tsconfig fields including compilerOptions, include. |

## Subdirectories

- [src](src/AGENTS.md) — Windows desktop window, IPC, workbench panels and PDF viewer.

## Verification

Start with [package.json](package.json) to inspect electron application and renderer build configuration.
