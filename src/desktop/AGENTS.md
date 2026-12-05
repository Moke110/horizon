# Electron application and renderer build configuration

| File | Responsibility |
|---|---|
| [check-palette.mjs](check-palette.mjs) | Checks renderer and native desktop source for literal colors before building. |
| [build.mjs](build.mjs) | build (Electron application and renderer build configuration). |
| [package-lock.json](package-lock.json) | Pins the resolved Node dependency graph. |
| [package.json](package.json) | Declares Node dependencies and build commands. |
| [smoke-panel-icons.cjs](smoke-panel-icons.cjs) | Verifies painted navigation and heading icons in Electron for both themes. |
| [smoke-question.cjs](smoke-question.cjs) | Verifies the question editor and whole-entry term references in Electron. |
| [smoke-term.cjs](smoke-term.cjs) | Verifies the term editor, child drafts and confirmed saves in Electron. |
| [smoke.cjs](smoke.cjs) | smoke (Electron application and renderer build configuration). |
| [tsconfig.json](tsconfig.json) | Stores tsconfig fields including compilerOptions, include. |

## Subdirectories

- [src](src/AGENTS.md) — Windows desktop window, IPC, workbench panels and PDF viewer.

## Verification

Start with [package.json](package.json) to inspect electron application and renderer build configuration.
