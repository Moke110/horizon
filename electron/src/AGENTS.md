# Windows desktop window, IPC, workbench panels and PDF viewer

| File | Responsibility |
|---|---|
| [ArchiveReportsPanel.tsx](ArchiveReportsPanel.tsx) | Displays a published report, its original HTML and covered documents. |
| [ArchiveSourcesPanel.tsx](ArchiveSourcesPanel.tsx) | Opens Archive document originals and restores access to offline documents. |
| [app.tsx](app.tsx) | Routes the renderer between task, knowledge and material workspaces. |
| [DeliveryPanel.tsx](DeliveryPanel.tsx) | Shows delivery attempts and guides recovery when the outcome is unknown. |
| [EditorFeedbackPreview.tsx](EditorFeedbackPreview.tsx) | Report feedback shown with its original task, version and paragraph at the owning workflow. |
| [EditorPreferences.tsx](EditorPreferences.tsx) | Writing style selection, saved preferences and feedback candidates. |
| [FrontierTracking.tsx](FrontierTracking.tsx) | Displays Bulletin Board frontiers, progress and sources. |
| [FeishuSetup.tsx](FeishuSetup.tsx) | Optional Feishu CLI install and bot setup panel. |
| [EditorReports.tsx](EditorReports.tsx) | Selects report sources and reads saved reports, citations and pinned snapshots. |
| [index.html](index.html) | Desktop renderer document. |
| [KnowledgeCardPanel.tsx](KnowledgeCardPanel.tsx) | Creates and edits versioned knowledge cards. |
| [KnowledgeHistoryPanel.tsx](KnowledgeHistoryPanel.tsx) | Displays knowledge history, differences and undo controls. |
| [KnowledgePanel.tsx](KnowledgePanel.tsx) | Creates and changes Frontier scope and status. |
| [KnowledgeWorkbench.tsx](KnowledgeWorkbench.tsx) | Searches and filters local knowledge and opens the selected record. |
| [main.ts](main.ts) | Owns native windows, tray behavior, IPC and shutdown. |
| [LibraryPanel.tsx](LibraryPanel.tsx) | Selects a local original for review and searches document and report cards. |
| [MaterialsPanel.tsx](MaterialsPanel.tsx) | Reads retained material snapshots opened through references. |
| [pdfProtocol.ts](pdfProtocol.ts) | Resolves approved PDF resources for the Electron reader. |
| [PdfReader.tsx](PdfReader.tsx) | Displays the selected PDF snapshot and evidence page. |
| [preload.ts](preload.ts) | Exposes the approved IPC bridge to the renderer. |
| [SchedulePanel.tsx](SchedulePanel.tsx) | Edits retrieval schedules and shows their running state. |
| [style.css](style.css) | Desktop layout and control styles. |
| [TestCleanupPanel.tsx](TestCleanupPanel.tsx) | Previews test content cleanup and displays affected references. |
| [ThemePanel.tsx](ThemePanel.tsx) | Edits Theme judgments, conditions and supporting or opposing evidence. |
| [ReferenceCodes.tsx](ReferenceCodes.tsx) | Edits plain-text writing requirements and their Frontier scope. |
| [WritingReferencePanel.tsx](WritingReferencePanel.tsx) | Maintains independent writing reference documents through the Librarian. |
| [window-caption.css](window-caption.css) | Styles the in-window title bar and native window controls. |

## Verification

Start with [main.ts](main.ts) for window creation and [app.tsx](app.tsx) for navigation to the individual panels.
