# Shared dialog comparisons

Replayed the official Windows desktop sample launcher in isolated code and data directories. Baseline 390e440, #478 build b7cb4fb. Full renderer capture 1802 × 1178 physical pixels, 125% display scaling. Each pair uses the same navigation and sample.

| Entry | Baseline | Updated |
| --- | --- | --- |
| Options → Model settings | [Before](before-model.png) | [After](after-model.png) |
| Automatic tasks → New | [Before](before-schedule-create.png) | [After](after-schedule-create.png) |
| Automatic tasks → Edit first task | [Before](before-schedule-edit.png) | [After](after-schedule-edit.png) |
| Knowledge → New collection | [Before](before-create-pedia.png) | [After](after-create-pedia.png) |

The replay opened each dialog and closed it using the header control. Geometry changes include the approved width and centering. The sample's collection selector had no registered collections, so the knowledge item editors, rename, and collection transfer require a populated catalog. The remaining shared entry points still need paired evidence.
