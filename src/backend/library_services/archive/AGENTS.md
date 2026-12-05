# Read and migrate the local research archive

| File | Responsibility |
|---|---|
| [__init__.py](__init__.py) | Python package initialization. |
| [cli.py](cli.py) | Archive commands for issuers, sources and publication records. |
| [migrate.py](migrate.py) | One-shot v1 → v2 migration for the knowledge store. |
| [store.py](store.py) | Shared persistence used by domain commands. |

## Verification

Start with [cli.py](cli.py) to inspect read and migrate the local research archive.
