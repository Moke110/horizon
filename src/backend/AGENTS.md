# Python backend

- [runtime/hostrun](runtime/hostrun/AGENTS.md) — Desktop bridge, Agent tasks, Librarian confirmations and workspace services.
- [runtime/automation](runtime/automation/AGENTS.md) and [runtime/cache](runtime/cache/AGENTS.md) — Persistent schedules and temporary artifacts.
- [research](research/) — Research orchestration, [sources](research/information_sources/AGENTS.md), [retrieval](research/retriever/AGENTS.md), [PDF ingest](research/pdf_ingest/AGENTS.md) and [triggers](research/trigger/AGENTS.md).
- [library_services](library_services/) — [Archive](library_services/archive/AGENTS.md), [library](library_services/library/AGENTS.md), [knowledge](library_services/knowledge/AGENTS.md) and [initial build](library_services/initial_build/AGENTS.md).
- [publishing](publishing/) — [Editing](publishing/editor/AGENTS.md), [writing](publishing/writer/AGENTS.md), [publication](publishing/publisher/AGENTS.md) and the [question queue](publishing/question_queue/AGENTS.md).

[common.py](common.py) contains shared path and data helpers. Register the checkout with the project interpreter using `scripts/register_backend.py` from the repository root.
