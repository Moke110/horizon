# Shared dialog comparisons

Replayed the official Windows desktop sample launcher in isolated code and data directories. Baseline 390e440, #478 build b7cb4fb. Full renderer capture 1802 × 1178 physical pixels, 125% display scaling. Each pair uses the same navigation and sample.

| Entry | Baseline | Updated |
| --- | --- | --- |
| Options → Model settings | [Before](before-model.png) | [After](after-model.png) |
| Automatic tasks → New | [Before](before-schedule-create.png) | [After](after-schedule-create.png) |
| Automatic tasks → Edit first task | [Before](before-schedule-edit.png) | [After](after-schedule-edit.png) |
| Knowledge → New collection | [Before](before-create-pedia.png) | [After](after-create-pedia.png) |
| skills | [Before](before-skills.png) | [After](after-skills.png) |
| pedia-store | [Before](before-pedia-store.png) | [After](after-pedia-store.png) |
| term | [Before](before-term.png) | [After](after-term.png) |
| question | [Before](before-question.png) | [After](after-question.png) |
| frontier | [Before](before-frontier.png) | [After](after-frontier.png) |
| frontier-edit | [Before](before-frontier-edit.png) | [After](after-frontier-edit.png) |
| import | [Before](before-import.png) | [After](after-import.png) |
| rename | [Before](before-rename.png) | [After](after-rename.png) |
| copy | [Before](before-copy.png) | [After](after-copy.png) |
| progress | [Before](before-progress.png) | [After](after-progress.png) |

The populated fixture used a private collection, tracked term, linked question and frontier created with the desktop domain operations. The workspace-copy prompt used a detached copy of the sample workspace bearing the same identity. Each photographed control opened the corresponding dialog and permitted dismissal. The archive-directory dialog has no opening action at this revision. The production-only storage upgrade gate is skipped by the official isolated sample. A historical paste fixture and its archive link were registered in each sample, but the library list filters rows without a document SHA-256 in both builds; no list capture exists for this historical package.
