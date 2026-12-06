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

The second capture pass created a private collection, tracked term, linked question, and active frontier in each isolated sample using the desktop catalog and domain operations. Open and close were replayed for each reachable entry. The archive directory dialog has no opening action at this revision. Workspace copy detection, historical material packages and the upgrade prompt require special fixtures.
