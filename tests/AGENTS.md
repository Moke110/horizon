# Behavioral, compatibility and integration checks

- [agent](agent/) — Embedded Agent, task delivery, retries, scheduling, and role communication.
- [archive](archive/) — Archival and source records, editing, writing, reviewing, and publishing.
- [desktop](desktop/) — Desktop, Windows installation and process ownership.
- [host](host/) — Host CLI, workspace, initialization, console, and Lark integration.
- [integration](integration/) — End-to-end pipeline, queue, and trigger checks.
- [knowledge](knowledge/) — Pedia, frontiers, knowledge operations, and initial construction.
- [library](library/) — Library, Librarian, material lifecycle, and PDF handling.
- [retrieval](retrieval/) — Retriever, providers, and source registry.
- [support](support/) — Shared test helpers.
- [fixtures](fixtures/AGENTS.md) — Offline examples, historical writing, and migration data.

Run pytest from the checkout root. Run the role communication checks with `node --test tests/agent/role-communication.test.mjs`.
