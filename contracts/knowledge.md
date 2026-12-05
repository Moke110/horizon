# Knowledge and Archive operations

`hostrun.domain_operations` exposes `KnowledgeOperations` and `ArchiveOperations`. KnowledgeOperations provides the entry point for terms, questions and frontiers. Terms preserve committed Knowledge Card IDs and versions. Each Hpedia question has a prompt, an answer and a question-level `term_ids` list that references at least one active term. The Bulletin Board derives links from the tracking choice of each active term, question and frontier. Terms and questions expose independent `validity` and `tracked` fields. Questionable entries always remain tracked. The legacy `convergence` field projects these states for compatible callers. Frontiers retain their resolution record independently of tracking. Archive independently persists original source documents and the completed HTML reports submitted through ArchiveOperations.

Question writes accept `term_ids` for the entire record. Duplicate IDs are collapsed in selection order, and updates use the supplied list as the complete set of references. Legacy inline `[[term:ID]]` markers supply references for older writes without an explicit list. Reading a legacy question combines its stored references and markers from both fields. Saving converts markers in the question text to term labels and stores its references in `term_ids`. Authorization, active-term validation and expected-version checks apply to both formats.

Knowledge and Archive reads return committed content immediately. A write request is validated on a reversible transaction and returns a persisted pending card in its originating Agent conversation or the desktop. Existing entities involved in a pending card remain readable and are locked against competing writes until feedback or 72 hours after review. Confirmation applies the reviewed fields atomically. A domain error during confirmation rolls back the entire write, releases its locks and records a terminal `returned` receipt with an error code and message. Rejection and expiration release locks without writing. Replaying a decision returns the original receipt. Each domain checks both origin and entity before accepting a decision. Existing IDs, references, history, locks and receipts retain their original ownership. A legacy pending receipt without an entity belongs to the term domain. The desktop and Agent continue to use the original operation ID when settling a pending change.


The Archive registers exactly one original per new document ID. Imported entries can retain their original ID and SHA-256 while the file is offline. Recovery requires a file matching that hash. Historical source records can still open their recorded HTTP(S) URLs. Frontier progress can reference an ordered list of document and report IDs. Document and report records remain independently accessible after deleting progress. The [report contract](editor-reports.md) defines publication, credibility and replacement.

Agent-created development records explicitly flagged as tests carry the `测试` label. Cleanup previews the marked records, derived links and retained references. Genuine inbound references, including completed reports that cover a test document, block removal of the item they still use. A cleanup confirmation revalidates its preview and never includes unmarked records.

## Pedia transfer

A version 1 transfer package contains entries with stable IDs. The desktop can scope transfer requests and pending review events to a Pedia using its `owner` identity. An ordinary import preflights prospective new or edited text and reports invalid fields under each item's `writing_issues`. An explicit desktop backup restore preserves historical text and detached question sources. Both modes require confirmation against the same current Pedia state. Review never updates a committed entry.

## Local knowledge workbench search

The authenticated read-only desktop action `knowledge_search` searches persisted records owned by the Card, Theme and Frontier services in one database snapshot. The response event has the same name and echoes the supplied `operation_id`. It includes `results`, `total`, `offset` and `limit`. Each result has `kind`, `id`, `title`, `summary`, `status` and `version`. Selecting a result reads the complete committed record from its owner before it can be edited. Saves and citation reads retain each owner's version and operation checks.

The optional `kind` narrows the search to `card`, `theme` or `frontier`. `scope=active`, the default, returns active known Cards and Themes and following Frontiers. `scope=inactive` returns archived Cards and Themes and paused, resolved or deleted Frontiers. The workbench searches committed records. Pending confirmations are read separately. A known Card marked questionable or awaiting a source remains active. An optional `related_to` containing `kind` and `id` filters to direct relations in either direction. An array of typed targets matches any direct neighbor, counting each result once before pagination; an empty array leaves results unfiltered. This includes Card-to-Card and Theme-to-Card relationships. There are no Frontier relations at this stage.

Search is local and lexical. Unicode compatibility normalization and case folding allow different forms of the same letters and digits to match. One-character, two-character and longer Chinese text matches as a substring, including when it is mixed with English. An empty or whitespace-only query lists the chosen scope. Results are paged using a zero-based `offset` and a bounded `limit`. The workbench supports `kind=card` and `all_terms=true` at offset zero for a full term snapshot. Hpedia searches the selected entry type and retains the query across type changes.

## Version history and undo

The authenticated desktop actions `knowledge_history`, `knowledge_undo_preview` and `knowledge_undo` emit events of the same name. Each takes `schema_version: 1`, `kind`, `id` and `operation_id`. The last two accept `target_version`, which identifies the version produced by the edit being undone. The history response carries `current_version`, `total`, `offset`, `limit` and newest-first `entries`. Each entry shows its committed version, action, Explorer, time, optional reason, and the complete snapshots before and after. The first version has no previous snapshot. Theme and Frontier mutation commands accept an optional `reason` of up to 500 UTF-8 bytes. Older edits without a recorded reason remain readable.

Term history reads only legacy receipts, with the newest historical version in `current_version` or `null` when no legacy version exists. Legacy snapshots and reasons remain readable. Term writes use the internal `expected_version` revision guard and idempotent operation receipts. New Term writes discard legacy `reason` inputs and do not extend the history. Term history preview and undo return `undo_not_supported` for historical entries. Conversation-level knowledge change receipts retain their separate contract.

Theme and Frontier history reads the same immutable operation receipts as before an upgrade. Undo preview shows the selected edit's original field values, current values, proposed values, and any overlap with later changes. A later change to the same field blocks undo even if it subsequently returned to the value set by the selected edit. Fields already at their original value are skipped. The Frontier owner validates changes to its question, description, status and relations. Evidence and relation lists are compared as units. Theme relationships restored by undo must still pass the owner's relation checks.

`knowledge_undo` requires the previewed `expected_version` and `preview_token` issued by the current desktop bridge process. Under one write transaction the service rechecks the current version, current source availability, proposed changes and owner validation. A stale or conflicting preview yields an error and makes no change. Undoing an edit or an earlier undo creates a new version only when values change. It leaves historical versions intact, preserves unrelated later edits, and commits the new state, operation receipt and event together. Undo returns the committed record and an identical retry returns that same receipt. Historical and current reads project the removed status of saved source references, including for an old receipt whose source was later deleted. Archived Cards and Themes and deleted Frontiers keep readable history. Creation, archival and deletion cannot be undone through this action.

When a Frontier undo would restore its summary, its preview includes `writing.description` with the proposed token count and limit. A summary that fails current writing rules must be corrected through `corrections.description` before confirming. The preview token is bound to the Pedia for Pedia-owned entries. Corrections create a new version and leave the historical summary intact.

## Entity and validation

A committed Frontier carries `schema_version: 1`, the `operation_id` that produced the current committed version, `frontier_id`, integer `version`, `question`, `status`, `description`, `relations`, `created_at` and `updated_at`.

- `question` is nonempty and at most 1000 UTF-8 bytes.
- `description` contains optional notes, limited to 65,536 UTF-8 bytes. Existing user-entered search text remains readable as notes.
- `status` is `following`, `paused`, `resolved` or `deleted`. Creation defaults to `following`. `deleted` is terminal and is reached through `delete`, not through an edit.
- `relations` must be a list; K1 accepts the empty list. Later slices may add typed relations.

## Commands, replay and concurrency

Every mutation requires `schema_version: 1` and a nonempty `operation_id`; after creation it also requires `frontier_id` and integer `expected_version`.

- `frontier_create` accepts a question and optional notes, tracking choice or status. Confirmation commits version 1.
- The Bulletin Board link projection includes the source definition or answer in `summary` and the linked term IDs in `term_ids`. The board displays tracked links in Frontier, Question and Term sections. Each section shows its own empty state.
- `frontier_open` reads the full committed Frontier. The list projection truncates `description` for display; it is never an edit source.
- `frontier_list` returns bounded summaries: id, version, question, status, truncated notes and update time.
- `frontier_update` changes supplied fields, increments `version` exactly once and rejects stale `expected_version` with `version_conflict`. A deleted Frontier rejects edits with `invalid_transition`.
- `frontier_delete` marks the Frontier `deleted`, increments the version and keeps the row, its earlier progress and evidence references intact.

An identical operation replay returns its original committed result before version checks. Reusing an operation ID with different content fails with `operation_conflict`. Other stable errors include `invalid_scope`, `invalid_status` and `not_found`. Mutations commit the Frontier, its operation receipt and its event together.

The desktop bridge exposes `frontier_create`, `frontier_open`, `frontier_list`, `frontier_update`, `frontier_delete` and `frontier_confirm`. Writes return `frontier_confirmation`; a confirmed write or open also returns the committed `frontier_view`. `frontier_tracking` includes progress for that Frontier.

For a Frontier command error, the bridge's `command_error` carries the failed `operation_id` together with its `code` and `message`. It includes no committed view; an error is never a successful save and must not clear an edit draft.

## Frontier desktop editing behavior

- Opening an edit requests and uses the full committed view only. List summaries are never written into the form.
- The edit is pinned to the version it loaded. Background refreshes do not rebase the draft; saving after a newer commit fails with `version_conflict`, and the draft remains for review.
- A draft is cleared only after a successful `frontier_view` whose `operation_id` matches the save operation. Errors keep the draft.
- Status can be chosen while creating or editing among following, paused and resolved. Explicit pause, resolve, re-follow and delete controls remain available from the list.
- Deleted Frontiers show no edit action. Deleting while an edit is open exits the edit and keeps the history message.
- Frontier and progress saves go through a Knowledge confirmation.

## Knowledge Cards

Cards have a stable ID, committed version, operation ID, manual origin and timestamps. Each requires title and content. Aliases allow 32 entries of up to 256 UTF-8 bytes. Relations contain at most 32 existing card IDs. Self-relations are rejected.

The independent `questionable` flag records doubt. Archival excludes a card from the active known set and leaves its history readable. Reading, rating and retrieval leave known state unchanged. Legacy term source fields are ignored on write and omitted from reads, exports and version differences. Earlier operation receipts remain readable. Materials and Frontier progress sources have their own access paths.

### Commands and queries

- Following confirmation, `card_create` commits version 1, `card_update` changes supplied editable fields and `card_delete` removes the selected term after confirmation. Mutations require schema version 1 and an operation ID. Update and deletion also require the card ID and integer expected version.
- `card_open` reads the full committed card. It echoes a supplied read operation as `read_operation_id`. `card_list` and desktop state `cards` contain active and historical archived summaries. Historical archive records remain read-only. New archive requests are rejected.
- `card_query` calls the authenticated Knowledge term query. It returns active known cards with committed versions by default. Callers may pass a bounded `card_ids` selection or opt in to archived records with `include_archived`.

A card mutation, its receipt and its event commit together. An identical replay returns the original committed result. Reusing its operation ID for a different command fails.

A stale edit returns `version_conflict` with the operation ID, expected and current versions, current card, submitted fields and differing field names. The desktop retains the draft and shows differences. The Explorer can explicitly adopt the latest version as a new base or discard the draft.

## Themes

K3 adds locally maintained Themes (命题): an Explorer's evidence-backed judgement across sources. A committed Theme carries `schema_version: 1`, the `operation_id` that produced it, `theme_id`, integer `version`, `judgement`, `conditions`, `related_cards`, `evidence`, derived `evidence_sufficiency`, `known`, `origin: "manual"`, `status`, `created_at` and `updated_at`.

- `judgement` is nonempty and at most 4000 UTF-8 bytes. `conditions` holds at most 16 bounded strings of up to 2000 bytes each.
- `related_cards` holds at most 32 entries shaped `{card_id, version}`. A caller may supply a card ID alone or a pinned version.
- `evidence` holds at most 64 entries shaped `{evidence_id, stance, reason, source}`. `stance` is `supports` or `opposes`; `reason` is nonempty and at most 4000 bytes. The service assigns `evidence_id` on creation and preserves it on update. Source input is `{material_id, locator, excerpt, material_version?}`. The desktop pins the saved material version. The material service verifies that the excerpt belongs to the selected snapshot page or paragraph and records the material version, digest, snapshot identity and exact character range. A locator such as `第 2 页` or `p6` disambiguates repeated text. Editing a reason or direction alone preserves its pinned source.
- `evidence_sufficiency` is derived from recorded stances, never from caller input: `unsupported` with no evidence, `single_sided` with only one stance, and `balanced` when support and opposition coexist. There is no minimum number of related cards or evidence entries; a single-sided Theme is saved and stays readable as insufficient.
- Support and opposition coexist. Adding evidence never rewrites `judgement`; only an explicit update with the expected version changes it. A newer source does not automatically replace an older judgement or an earlier pinned citation.

### Theme commands and citations

- `theme_create` commits version 1. `theme_update` changes supplied editable fields. `theme_archive` makes a Theme read-only and increments its version. Mutations require schema version 1 and an operation ID; update and archive also require the Theme ID and integer expected version. `status` is not an edit field.
- `theme_open` reads the full committed Theme and echoes a supplied read operation as `read_operation_id`. `theme_list` and desktop state `themes` contain active and historical archived summaries. Historical archive records remain read-only. New archive requests are rejected. `theme_query` calls authenticated `KnowledgeThemeService.query` for the active known set by default, with a bounded `theme_ids` selection or explicit `include_archived`.
- `theme_source` calls `KnowledgeThemeService.open_evidence` for one evidence entry. The desktop sends `theme_id`, `evidence_id`, `expected_version` and a matching `operation_id` for the read. The service checks the displayed Theme version and re-reads the pinned snapshot binding and returns `status` (`available` or `removed`), material and snapshot identity, the pinned title and source, the Explorer's locator and excerpt, and for available snapshots an `anchor` plus the actual `segment`. The anchor identifies the pinned PDF page or saved paragraph. Long segments show a bounded excerpt context. Evidence uses `source` for citations, with `Report` reserved for the explanation.
- Opening a citation never depends on the material still being live. After permanent removal the view reports `removed` and keeps the historical citation. Theme citation owners appear in material deletion impact as `theme:<theme_id>:<content_hash>`.

### Relations, errors and concurrency

Related cards are resolved through `KnowledgeCardService.read_in_transaction` on the same transaction as the Theme write. An unknown card fails with `not_found`; an archived card fails with `invalid_relation`; a stale pinned version fails with `version_conflict` whose details have `kind: "related_card"`, the card ID, expected/current versions and the current card. A Theme mutation, its receipt, new citation bindings and its event commit together, so a failed relation or evidence check leaves no Theme, no relation and no material binding behind.

A stale Theme edit returns `version_conflict` with `kind: "theme"`, expected and current versions, current Theme, submitted fields and differing field names. An archived Theme rejects edits with `invalid_transition`. Other stable errors include `invalid_theme`, `invalid_query`, `invalid_relation`, `invalid_status` and `not_found`. An identical replay returns the original committed result before version checks; reusing an operation ID with different content fails with `operation_conflict`.

The desktop bridge exposes `theme_create`, `theme_update`, `theme_archive`, `theme_open`, `theme_list`, `theme_query` and `theme_source`. It emits `theme_view` after a mutation or open, `theme_list` for listings, `theme_query` for reads and `theme_source` for citation opening. State carries `themes`, and a committed mutation emits `theme_changed` so the desktop can refresh.

## Acceptance boundary

This contract defines service and desktop behavior. Automated checks do not establish live source or cloud Base acceptance; that evidence belongs in `docs/acceptance/` and GitHub Issues.
