# Developer builds, compatibility probes and release tooling

| File | Responsibility |
|---|---|
| [build_initial_theme_sample.py](build_initial_theme_sample.py) | Build the draft initial-build sample for the evaluation-credibility theme. |
| [build_theme_inventory.py](build_theme_inventory.py) | Cluster the PDF manifest into initial-build themes. |
| [build_update_card_samples.py](build_update_card_samples.py) | Regenerate the update-question card samples under tests/fixtures/update-cards/. |
| [demo.py](demo.py) | Offline end-to-end demo: the current pipeline, file contracts only. |
| [install-desktop.ps1](install-desktop.ps1) | install desktop (Developer builds, compatibility probes and release tooling). |
| [migrate_drop_test_push_refs.py](migrate_drop_test_push_refs.py) | One-time migration: drop references to test-phase pushes (ADR 0003, Q13). |
| [prepare_browser.py](prepare_browser.py) | Install official pinned Chromium into an explicit package directory, inventory all bytes. |
| [register_backend.py](register_backend.py) | Register backend source paths in the Horizon virtual environment. |

## Subdirectories

- [licenses](licenses/AGENTS.md) — Third-party license notices for Node.js and Pi.

## Verification

Start with [build_initial_theme_sample.py](build_initial_theme_sample.py) to inspect developer builds, compatibility probes and release tooling.
