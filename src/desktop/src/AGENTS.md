# Windows desktop application

- [main](main/) owns native windows, bridge IPC, tray, appearance and PDF resource access.
- [preload](preload/) exposes the approved renderer IPC bridge.
- [renderer](renderer/) contains navigation and visual styles.
- [encyclopedia](renderer/encyclopedia/) contains the knowledge workbench, frontier, theme, question and card views.
- [library](renderer/library/) contains the library, original readers, reports and retained snapshots.
- [settings](renderer/settings/) contains source, schedule, setup and delivery controls.
- [common](renderer/common/) contains shared UI elements, search, headings and result cards.

The palette is shared by the native window and renderer. Verify with the desktop package type check and build, then launch through Horizon.cmd.
