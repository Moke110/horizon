# Embedded Horizon Agent

Horizon owns the Agent lifecycle. The TypeScript implementation in `src/agent/pi/`
embeds the pinned Pi SDK and loads `src/agent/skills/horizon-run/SKILL.md` from the Horizon code directory. Python modules retain business rules, validation, storage, rendering and PDF extraction.

The source checkout runs `src/agent/pi/dist/main.js` using Node. The console passes the runtime
directory and task kind, and supplies its own Python interpreter through
`HORIZON_PYTHON`. Model keys never appear in argv. Pi resources are isolated
from global Pi settings and development AGENTS.md.

Configuration is local at `.horizon/agent/model.json`: `provider`, `model`,
`apiKey`, and optional `baseUrl` for an OpenAI-compatible endpoint. It is a
credential file, not an artifact or an installation-report field. Protect it
with the same account permissions as other local credentials.

Tool policies:

| Task kind | Tools |
|---|---|
| `intent_judgement` | none; JSON classification only |
| `kb_read` | `read_file`; extracted source text only, no mutations |
| Legacy business runs without a persisted desktop turn ID | `read_file`, `write_file`, `horizon_cli`, `delegate` |
| Persisted desktop Explorer turn or scheduled turn | `char-main` starts the task. Each role receives the tools declared in its `src/agent/characters/<name>/role.json`. Main delegates to Executor and Reviewer. Executor requests explicit Knowledge or Archive writes. Reviewer receives only the assigned candidate and Pedia context. |

`horizon_cli` spawns an allowlisted business module with argv, without a shell.
The Python validators and user-review gates remain authoritative. File tools
reject credential directories and writes outside the home/outbox directory.
This is an application tool boundary, not an operating-system sandbox.

The Knowledge and Archive tools use the owning Python desktop session and stable request IDs. Reads return committed records. Explicit domain write tools return a confirmation card. The Strict delivery runtime applies eligible automatic Pedia updates and approved necessary updates together. A settle operation can return a stable failure receipt when a reviewed change no longer applies. The Agent may not confirm its own cards. Use `testData: true` when creating development test content, and use `test_data_cleanup` to preview marked records and request a confirmed cleanup.

Executor obtains a shared task-cache `file_path` from a successful original download and provides it to `archive_source(create)` with the title, summary and optional `source_address` (the original webpage or file address). The host verifies the file against the cache's stored bytes
and submits it to the same Archive confirmation operation as the desktop file
picker. Confirmation returns the permanent `d-` ID and publishes the original.
URLs, raw text, metadata-only JSON and paths outside the shared cache cannot
create documents. Use `archive_source(cache)` to obtain a `file_id` for
hash-matched restoration of an existing document.

`restore` takes the existing sourceId, `expected_version` and `file_id`. The cached file's hash must equal the entry's
SHA-256. Restoration requires Explorer confirmation.

For `archive_report`, `stage` caches the HTML in the current task and returns
its `draft_id`. `create` takes `draft_id`, `title`, `summary`, and nonempty
`covered_docs` containing the documents actually discussed in the report.
`import` takes a `report` entry with the original `report_id`, `sha256`,
`title`, `summary`, and ordered `covered_docs`. Retain an existing
`replaces_report_id` as provenance. If its HTML is available,
also provide a `draft_id` from `stage` with the same SHA-256. The Explorer
confirms both actions. Import retains each known document ID even if its file
is offline, and replaces each missing entry at its original position with
`d-unknown`. Those positions remain fixed after confirmation.

To correct an existing report, start a separate task. `replace` takes all
`create` fields plus `replaces_report_id`. After Explorer confirmation and
successful publication, Archive retires the old entry and deletes its HTML.
Reads of that ID return `report_deleted`, including after restart. A retained
Frontier reference displays the deletion without opening a different report.

`assess` takes the existing `reportId` and fields `decision`, `basis`,
`reason`, and `evidence`. A `questionable` or `invalid` decision requires
`methodology`, `integrity`, or `interpretation` as its basis. `completed`
uses `correction` to record a mistaken assessment. The Explorer confirms
the decision. Reads include the current `assessment` when present, and the
registered report and original remain immutable.

For `frontier_tracking` progress, `source_ids` can contain both document `d-`
and report `r-` IDs in reference order. Open evidence through `archive_source`
or `archive_report`. Progress references point to separately registered
Archive entries, which remain readable after progress is deleted.
In the Archive storage layout, these IDs are bound to the originating Archive.
Read responses include `disconnected_source_ids` when a different Archive is
selected. Those IDs remain in the progress and resolve again after reconnecting.

The NDJSON stream contains `session`, `text`, `tool_call`, `tool_result`, `final`,
`status` and `error`. The existing runner keeps logs, cancellation, timeouts,
single-flight locking and executor leases. Intent judgement and knowledge reads
retain their existing separate concurrency behavior. Pi automatic retries are disabled.

The source checkout builds the Pi Agent through npm. Both manual and scheduled desktop tasks use this compiled Agent and the configured Python runtime.
