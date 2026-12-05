# Research PDF library management, reconciliation and search

| File | Responsibility |
|---|---|
| [__init__.py](__init__.py) | Lark library: source PDFs and push artifacts live in Drive, registered in Base. |
| [admin.py](admin.py) | Administrative lark-cli calls that do not belong to one Base yet. |
| [base.py](base.py) | Thin lark-cli wrappers for the archive tables and Drive folders. |
| [Archive source CLI](../archive/source_cli.py) | Archive source CLI: Drive blobs, Base registration, quota, reconcile, cleanup. |
| [config.py](config.py) | Runtime settings: Base 「配置」 row is the only source of truth. |
| [drive.py](drive.py) | Drive abstraction: a real lark-cli drive and an in-memory fixture. |
| [offline.py](offline.py) | Persisted offline Drive + Base for ``--offline`` and local demos. |
| [Archive source storage](../archive/_source_store.py) | Archive source service: source PDFs and push artifacts in Drive, registered in Base. |
| [setup.py](setup.py) | Create the 原文 / 推送日志 / 决定 / 配置 tables and the two Drive folders. |

## Verification

Start with [Archive source CLI](../archive/source_cli.py) to inspect research PDF library management, reconciliation and search.

## Desktop data stores

KnowledgeOperations and ArchiveOperations own reads, writes and approvals for their respective domains. Directory validation and persistence live in [locations.py](locations.py).

[storage.py](storage.py) provides shared transaction plumbing for Archive and Pedia. [confirmations.py](confirmations.py) binds confirmation receipts and locks to their owning stores.

### archive

- [archive_documents.py](archive/archive_documents.py)
- [archive_index.py](archive/archive_index.py)
- [archive_reports.py](archive/archive_reports.py)
- [archive_sources.py](archive/archive_sources.py)
- [library_material_lifecycle.py](archive/library_material_lifecycle.py)
- [library_materials.py](archive/library_materials.py)

### pedia

- [database.py](pedia/database.py) — Pedia schema initialization and attached SQLite connections.
- [frontier.py](pedia/frontier.py) — Frontier identity, tracking and resolution history.
- [frontier_progress.py](pedia/frontier_progress.py) — Progress and Archive evidence references.

- [knowledge_cards.py](pedia/knowledge_cards.py) — Term storage, revisions and queries.
- [hpedia.py](pedia/hpedia.py)
- [hpedia_identity.py](pedia/hpedia_identity.py)
- [hpedia_migration.py](pedia/hpedia_migration.py)
- [hpedia_transfer.py](pedia/hpedia_transfer.py)
