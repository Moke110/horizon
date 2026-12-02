# Desktop bridge, Agent tasks, trusted source retrieval, local knowledge and Librarian confirmations

| File | Responsibility |
|---|---|
| [__init__.py](__init__.py) | Host-owned execution layer for horizon. |
| [agent_capacity.py](agent/agent_capacity.py) | Process-local execution slots shared by all contained desktop workers. |
| [agent_delivery.py](agent/agent_delivery.py) | Agent-owned durable delivery ledger; channels never own task state. |
| [agent_run.py](agent/agent_run.py) | Run the bundled Horizon Pi agent with bounded execution, events and leases. |
| [agent_service.py](agent/agent_service.py) | Agent-owned persistent commands and queries for authenticated desktop clients. |
| [writing_basis.py](library_services/writing_basis.py) | Bind writing references and Explorer choices to a draft version. |
| [article_work.py](agent/article_work.py) | Bind Editor selections and Writer drafts to assigned source materials. |
| [audit.py](setup/audit.py) | Existing-data audit: compare the cloud libraries with the migration baseline. |
| [base.py](base.py) | Config, Base-client factory and executable resolution for host runs. |
| [cli.py](cli.py) | Horizon CLI entry points used by the launchers and internal runtime. |
| [console.py](console_services/console.py) | Console shell: the single resident foreground program (ADR 0009 §1/§3). |
| [console_events.py](console_services/console_events.py) | The Console's Feishu event surface (ADR 0009 §1/§4). |
| [console_gate.py](console_services/console_gate.py) | The knowledge-base gate for the daily push (ADR 0009 §6, #87). |
| [console_init.py](console_services/console_init.py) | Console ``/horizon-init`` step machine (ADR 0009 §7). |
| [console_service.py](console_services/console_service.py) | Console service lifecycle: scheduling, pause/resume, control file and shutdown. |
| [context_versions.py](agent/context_versions.py) | Stage-B read-only context version interface; no production knowledge claimed. |
| [desktop.py](desktop_services/desktop.py) | Single Electron desktop entry point; Python owns the process job. |
| [desktop_bridge.py](desktop_services/desktop_bridge.py) | Authenticated loopback bridge; Python owns the Windows job and GUI lifetime. |
| [desktop_processes.py](desktop_services/desktop_processes.py) | Windows desktop process boundary. Install before starting any worker. |
| [desktop_runtime.py](desktop_services/desktop_runtime.py) | Cache the source checkout’s Electron runtime for launch. |
| [desktop_worker.py](desktop_services/desktop_worker.py) | Headless console and agent worker for the TypeScript desktop. |
| [diagnostics.py](desktop_services/diagnostics.py) | Local, allowlisted diagnostics. Never copies configuration or conversation files. |
| [editor_reports.py](library_services/editor_reports.py) | Editor source context, report persistence and citation reading. |
| [embedded_agent.py](embedded_agent.py) | Horizon-owned Pi runtime and model configuration (no external agent). |
| [executor.py](console_services/executor.py) | Single-executor lease: one host drives one knowledge base at a time. |
| [facilities.py](setup/facilities.py) | Create or attach the Feishu facilities horizon needs, by confirmed names. |
| [feedback.py](console_services/feedback.py) | Persistent feedback in Feishu: questions, submissions, results, corrections. |
| [library_cleanup.py](library_services/library_cleanup.py) | Previews removal of marked Library records and affected references. |
| [library_tags.py](library_services/library_tags.py) | Defines the marker stored on Agent-generated development records. |
| [initialize.py](setup/initialize.py) | Formal knowledge initialization from literature, requirements and a draft. |
| [install.py](setup/install.py) | Installation: capability probes, resumable progress, honest report. |
| [intent_judgement.py](agent/intent_judgement.py) | Intent judgement and the one-time confirmation card (ADR 0009 §4, #83). |
| [intents.py](agent/intents.py) | Bounded host runs: one intent, one process, then exit. |
| [kb.py](library_services/kb.py) | Knowledge base: create an empty one, or attach an existing one by link. |
| [knowledge_history.py](library_services/knowledge_history.py) | Cross-owner knowledge history, undo preview and non-covering undo. |
| [knowledge_themes.py](library_services/knowledge_themes.py) | Local Themes (命题) with applicability conditions and directional evidence. |
| [knowledge_workbench.py](library_services/knowledge_workbench.py) | Read-only search across the local Knowledge Workbench. |
| [lark_adapter.py](feishu/lark_adapter.py) | Install and diagnose the pinned optional Feishu CLI in the desktop data home. |
| [lark.py](feishu/lark.py) | Lark CLI: discover or privately install it, then check identity and access. |
| [launcher.py](desktop_services/launcher.py) | Pure generators for the launchers an installation runs. |
| [layout.py](layout.py) | One resolution of the two top-level locations: code directory and archive. |
| [managed_database.py](library_services/managed_database.py) | SQLite connections for the source workspace. |
| [managed_desktop.py](desktop_services/managed_desktop.py) | Desktop ownership lock and one-shot activation signals. |
| [migration.py](setup/migration.py) | One-time migration from the legacy single data root to code + archive. |
| [model_catalog.py](agent/model_catalog.py) | Authenticated provider model discovery; credentials never leave backend state. |
| [model_config.py](agent/model_config.py) | Private pipe endpoint for the bundled Node agent's configuration reader. |
| [operations.py](operations.py) | The two whitelists: the operation registry and the instruction whitelist. |
| [pdf_worker.py](pdf_worker.py) | Bounded PDF extraction child; never returns executable PDF content. |
| [role_communication.py](agent/role_communication.py) | Validate role assignments, typed deliveries and bound contexts. |
| [update_kb.py](library_services/update_kb.py) | ``/horizon-update-kb`` read side: copy, shard, read and report (ADR 0009 §8). |
| [update_kb_review.py](library_services/update_kb_review.py) | ``/horizon-update-kb`` review side: one key per candidate, then write (ADR 0009 §8). |
| [windows_cleanup.py](desktop_services/windows_cleanup.py) | Delete through pinned Windows handles, never a re-resolved pathname. |
| [windows_protection.py](desktop_services/windows_protection.py) | Current-user Windows DPAPI integrity protection; never enables machine scope. |
| [workspace.py](setup/workspace.py) | Installation workspace: code, data root, private uv/Python and the run skill. |
| [report_reconciliation.py](library_services/report_reconciliation.py) | Compare an assigned published report with encyclopedia questions and frontiers. |
| [report_review.py](library_services/report_review.py) | Validate Reviewer findings and bind publication to the reviewed original. |

## Verification

Verify the desktop owner, library and Retriever at their public seams with the relevant tests under `tests/`.
