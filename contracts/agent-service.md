# Agent application service

The Agent owns tasks and their messages in `agent_tasks`, operation receipts in
`agent_operations`, and events in `agent_events`. Consumers call `AgentService`
commands and queries; they do not update these tables directly. These tables use
one SQLite database at the stable product data home, independent of installation.
The default is `%LOCALAPPDATA%/Horizon/data`; `HORIZON_DATA_HOME` must be absolute.
Initialization creates an empty store and does not import historical workspaces.

## Commands and queries

Commands use `schema_version: 1` and a nonempty `operation_id`.
`create_task` takes a nonempty `title` and returns a generated `task_id` (also
`entity_id`), a stable `session_id`, `version: 1`, title and messages. Creation has no existing entity
version to compare. `append_message` takes `task_id`, integer `expected_version`,
role (`You` or `Horizon`) and text; it increments the task version exactly once.
Each task has one independent Pi session identity, preserved across turns and application restarts. Existing tasks receive a session identity without changing their messages or version. Snapshots remain reserved for later slices.

Every public operation requires the current launch token. Queries `list_tasks`
and `events` expose committed state only. Task responses carry schema version,
operation ID, entity ID and current version. Events identify their operation and
task. A command result, operation receipt and event commit in one owner transaction.
An identical replay returns its original committed result before checking the
current entity version. Reusing an operation ID with different command content
fails. A failed command does not leave an event or partial task.

## Errors and concurrency

Authentication fails with `PermissionError`. Invalid commands raise `CommandError`
(a `ValueError`) with stable `code`: `unsupported_schema`, `invalid_command`,
`operation_conflict`, `not_found`, or `version_conflict`. Diagnostic messages are
not a machine protocol. A stale or missing message `expected_version` fails with
`version_conflict`; callers reload before issuing a new operation. Retries retain
all original command fields, including the original expected version.

The bridge authenticates before accessing the service. Model file tools must not
write the business database, snapshots or credentials. Model session files are
not the authoritative business ledger. Package/real GUI acceptance remains
tracked in GitHub and `docs/acceptance/`, separately from this protocol.

Generic model file writes are limited to `home/outbox/` artifacts. All other
home paths and archive paths are read-only through that tool, including future
business snapshots. Authenticated external send commands must supply their own
operation ID and expected version. Rejected commands refresh state and preserve
the submitted text for correction and retry.

Pi conversation JSONL is stored privately below the data home agent directory. The bridge sends only the new user message and the task session identity. JSONL restores model context; it never establishes a committed business operation. Model configuration belongs to the same stable data home and is not imported from legacy workspaces.

For an existing task without a Pi transcript, the desktop supplies committed prior messages once to initialize model context. Subsequent turns restore the Pi transcript without replaying that bootstrap. The temporary bootstrap file stays under the private agent directory and is removed when the worker exits.

### Model discovery

The authenticated desktop bridge queries provider model catalogs in the backend. Renderer state contains provider choices, model identifiers and the selected model, never credentials. Configuration is replaced only after successful discovery. Selection must belong to the saved catalog. Refresh uses the saved credential without returning it. Catalog visibility is not proof of inference permission or available quota.

### Child sessions

`start_child` accepts schema_version, operation_id, parent task_id, input_version, bounded input_text and a whitelisted role from the role manifest or a bounded development role. `finish_child` requires the child expected_version and commits status succeeded/failed, result and error under a new operation_id. Child identity, parent session, role, input version and stable agent-child:<child_id> artifact reference remain in the Agent-owned SQLite ledger. `list_children(task_id)` returns only that task's committed children. Operation replay never replaces successful sibling results.

The primary Pi delegate tool sends a structured request to its trusted Python owner; the owner invokes these public commands and starts an independent Pi session. Children cannot delegate or access the generic business CLI, credentials, databases or sibling transcripts. Executor can use role-bound business mutation tools. Development roles expose development-only read tools. Child JSONL is model context, not business completion evidence. Full cancellation/lifecycle acceptance remains in #133.


Delegation operation identities are scoped by parent task, committed input version and provider tool-call identity. Repeating a call in one turn returns its existing child result; reusing a provider call identifier in a later turn creates a separate child.


### Recoverable desktop turns

`begin_turn` commits the user message and running turn together. A first submission can supply `draft: true` with no task ID and `expected_version: 1`. The same transaction creates the session, records its initial serious-mode setting and saves the turn. A failed save leaves the draft unpersisted. Replaying that first submission with its original operation ID and payload returns the initial turn and session identity. `commit_turn` checks expected_version and commits the completed response with the assistant message; failed, cancelled and recovery_required states do not append a success response. Operation receipts precede version checks on replay. `recoverable_turns` returns running work after process loss. Pi restores the original persisted tool calls and their parameters after the turn marker; existing tool results are retained. Only SQLite commits establish business completion. A completed Pi response is a pending owner result until the turn transaction commits.

Desktop recoverable turns expose `read_file` and role-scoped `delegate`. Legacy mutating horizon_cli/write_file tools remain available to legacy host workflows, not this replay path. Child operations use parent input version plus persistent assistant-entry and tool-call identity. Repeated identical calls within one turn remain distinct; recovery reuses the original call identity and parameters and returns committed owner results. Unknown legacy effects are never automatically replayed.

`attempt_turn` records fresh context version query results. The Stage-B provider is explicitly development_empty, available=false, schema/version 1 for knowledge and preferences; it is not production knowledge or preferences. Each new or resumed unfinished child records the current attempt snapshots; previously committed child artifacts retain theirs on recovery. Execution, material waiting, proposals and delivery are distinct GUI categories; later module tickets supply the currently absent waiting items.

### Desktop lifecycle

`transition_turn` authenticates schema_version, operation_id, turn_id, expected_version and action pause/resume/cancel. Pause changes running to paused; resume restores paused to running; cancel freezes active child records and the turn. Completed child results remain intact. Owner completion and new-child commands reject non-running parent turns. Explicit exit pauses all running turns before stopping processes; window close only hides to tray.

Recoverable error records retain category, retry metadata and the diagnostic message on the turn. Manual resume reuses the same turn identity, retains completed child artifacts, and reopens only failed child work. Each child finish and incomplete-turn receipt is scoped to the current lifecycle version, preventing a later retry from conflicting with its earlier failure receipt. Automatic retry eligibility is separate from the user's ability to continue after fixing credentials or quota.
# Turn serialization

A task permits one unfinished turn. `begin_turn` rejects running, paused, failed,
or recovery-required work with `unfinished_turn`; the user must continue or abandon
that turn first. Resume rejects a turn when its task history has advanced or a
later/concurrent turn exists. Receipt replay still precedes these guards. Abandon
retains successful child artifacts and permits a new turn.

## Business role assignments

The role and type manifest is shared between the desktop owner and the embedded Pi communication tools. A main session may dispatch multiple assignments with the same prompt. Each persisted parent tool-call identity owns a separate child session and receipt. The desktop owner may return completed receipts out of order within the configured child capacity.

An assignment carries a prompt, ordered typed instances, and optional required return types. The receiving role validates the instances against its declared types. A child submits typed results through its delivery tool. Successful completion requires the declared return types. The parent can select an original value by inbox index and path when forming another assignment. The receiving tool checks the selected value against its destination type.

See the [role manifest](../src/agent/skills/horizon-run/communication.json) and [communication tool guide](../src/agent/skills/horizon-run/references/communication.md).

## Role-bound business tools

The desktop owner binds each tool request to the role of the session it launched. A role field supplied in a tool payload cannot grant access. Main coordinates the session, reads existing entries and maintains the plan. Executor handles retrieval, drafting, and authorized writes. Reviewer can read only the assigned candidate and encyclopedia context. Explicit Library edits use the target module’s validation and confirmation rules.

Task artifacts use `cache:` references. Executor can store content, page through an artifact and share the reference. Main can page through assigned artifacts. Clearing the cache expires task artifacts and staging data. Archive originals and report registrations remain available. Executor can request source registration from its cache reference.

### Information sources

The desktop owner binds `retriever_operation` to the caller's role. Executor may list registered sources and probe or search an enabled adapter by ID. Explorer sets source switches and credentials in the Retriever panel. Main preserves the Explorer’s requested sources when it delegates. Probing from a role leaves the enabled state unchanged.

A search accepts up to five queries. Outcomes retain query order and associate each candidate with its title and URL. A downloaded original includes a temporary `cache_ref`, a shared `file_path` for Library intake, and its `sha256`. An unavailable original yields `download_failed`, an empty result yields `not_found`, and a failed adapter yields `search_failed`. Other queries and candidates can still succeed.

### Writing references

Each reference-doc has its own identity, title, summary, HTML body and version. The writing reference starts with an empty reference-doc collection when opening a workspace with legacy examples. An Explorer can copy a report's original HTML from the Archive, supply a summary and independently edit the copy. This leaves the Archive record and original intact.

The desktop panel writes through the Librarian. The role tool exposes `save_doc` and `delete_doc` to Executor. Edits and deletions require the reference ID and expected version. The operation ID makes successful writes replayable. Main and Executor can list reference summaries and page through the independent HTML with `open_example` using character offsets. Report coverage accepts Archive source IDs only.

The same panel and role tool expose reference-code entries. Each entry has a permanent ID, version, plain text and optional Frontier ID. Multiple entries can share a scope. An omitted Frontier applies globally. The Librarian validates the selected Frontier on save and enforces expected versions on edits and deletes. Scoped codes bind the Frontier ID to the source Pedia library. A disconnected scope remains readable as `scope_disconnected`, is excluded from new writing versions, and reconnects when that Pedia is selected again. Existing writing-version snapshots are unchanged. Legacy structured preferences and rating-derived candidates are retired when opening the updated writing reference.

## Assigned report comparison

A `report-reconciliation-request` binds an Executor child to one published Archive report. Its context exposes the verified report original and a read-only snapshot of Hpedia questions and frontiers, paged independently. The owner rejects other business calls for that child. Its `report-reconciliation` return must identify the assigned report. Each match contains the candidate kind and ID, a quotation found in the report's visible text and an answer or progress finding. An empty match set carries the explicit outcome `no_match`. Unavailable report originals fail the assignment. Publication and import do not launch a comparison.

## Article selection and drafting

A `material-list` assigned to Executor binds the available source IDs and cache references. Each `article-selection` includes a distinct topic and an ordered list of materials with selection reasons and summaries. The same original may appear in different articles. A drafting Executor receives one complete selection and can open its originals, frozen examples and instructions, plus named published references. PDF originals support indexed page text reads.

Each drafting Executor starts an article version and takes one database snapshot of every reference document (including HTML) and the global and assigned writing-frontier instructions. Recovery of that child reopens the same version. The draft cache reference binds Reviewer to this version, including any Explorer decisions. An older draft without a stored basis has an empty reference set. Later versions sample the current Library.

A Frontier instruction overrides conflicting global instructions. All compatible instructions still apply. Executor identifies semantic conflicts within a scope and calls request_choice with the applicable IDs. Main presents the returned reference-conflict to the Explorer and resumes the original selection using reference-choice. On the next turn main calls writer_reference resolve_choice to recover the frozen selection and verified choice from the host. A reply can resolve one pending question in that task. When several questions share an option, the Explorer uses the version-qualified option printed in the question. The selected option and its alternatives persist with the version.

Executor stages HTML in TaskCache with indices identifying the source materials actually used. The resulting `article-draft` contains its topic, cache reference and covered material references in the recorded order. Examples and earlier reports used for style do not enter coverage. The alternate `evidence-gap` return sends a question to the main agent. An Executor assignment has no delegation tool. Drafting and material readiness are scoped to the individual article.

Strict report registration and corrections require approved same-version review evidence. The owner records the immutable HTML digest and ordered material identities when the candidate is approved, including approval after a necessary encyclopedia update. Casual and Serious drafts proceed without automated review. Archive IDs match by identity and cache materials by the digest of their registered original. Importing an existing report retains the original identity and digest without this prerequisite.

## Conversation file attachments

The authenticated desktop main process binds native file selections to draft IDs. A send resolves only these selections. Removing a draft file revokes its selection. Image capability is checked before the service creates the turn. A rejected send leaves the draft available for editing or model selection.

An accepted turn may contain an `attachments` SHA-256 digest. The service stores the immutable manifest in its workspace under `agent/attachments/<digest>.json`. Pi reads the manifest for the same turn on execution and recovery. It sends the original image bytes and includes the selected document contents. A historical document link resolves its selection ID against manifests belonging to the displayed task. Library registration remains an explicit operation.


## Session precision and delivery

The task stores `precision` as `casual`, `serious`, or `strict`. New conversations default to Serious. Legacy strict-switch values true and false migrate to Strict and Casual. Each accepted turn stores its own precision snapshot. Changing the session setting does not change the snapshot of a running or recovering turn.

Child final messages are `[candidate, result]`. A true boolean marks an Executor candidate. Reviewer always returns false. A Serious or Strict final work receipt requires an observed successful Pedia read from Executor. Casual can read Pedia as needed. Main handles conversation and coordinates new work.

Strict candidates retain immutable UTF-8 bytes and a digest. A named target also retains its initial fingerprint. The runtime checks the same immutable bytes against the Term and QnA collections, including QnA's related Terms. Pending explicit Pedia edits block candidate completion and review. Both directions pin the reviewed Pedia versions. A changed review basis requires fresh review and invalidates associated pending decisions.

An independent Executor verifies all findings against the pinned Pedia before the runtime classifies each difference. Necessary updates are displayed as version-bound previews. Approval and automatic updates take effect together. A declined or rejected version makes no Pedia changes. Applied updates are included as structured `pedia_updates` on the final assistant message. New-term suggestions remain optional and appear after delivery. The owner releases the approved candidate bytes and pauses if the target has changed.
