# Horizon（地平线）


**English** | [简体中文](README.zh-CN.md)

**A source discovery, knowledge management and personalized explanation assistant for people who keep learning across industries.**

Horizon (地平线) calls each person using the software an **Explorer (探索者)**. Its **Knowledge Base (知识库)** contains **Knowledge Cards (知识卡片)** and **Themes (命题)**.

Horizon has four parts: retrieving original sources (papers, news, posts and blogs); managing its own Knowledge Base with automatic and manual Knowledge Card and Theme updates; writing explanations grounded in what the Explorer already knows; and an Agent that schedules retrieval, writing and delivery.

Use the Horizon desktop to read archived reports and discuss interpretations and knowledge updates in a conversation. Feishu is an optional external interaction and delivery channel. Collecting a source does not mean the Explorer has mastered its knowledge.


## Modular architecture

```mermaid
flowchart LR
    UI[Desktop interface] --> Bridge[Authenticated local bridge]
    Bridge --> Agent[Main · tasks and scheduling]
    Agent --> Executor[Executor · retrieval, drafting and edits]
    Bridge --> Librarian[Librarian · Library access and confirmation]
    Librarian --> Knowledge[Knowledge · Terms, QnAs and Frontiers]
    Librarian --> Archive[Archive · source documents and reports]
    Agent --> Reviewer[Reviewer · Strict Knowledge compliance]
    Executor --> Librarian
```

The desktop services share a local SQLite database. Knowledge holds Terms, QnAs and Frontiers. The Archive keeps original source files and completed reports. The Library presents requested writes for Explorer confirmation.

## Run from source

On Windows 10 or 11 x64, install Git, uv and Node.js 22.19 or newer with npm. In PowerShell, run

```powershell
git clone https://github.com/Moke110/horizon.git
cd horizon
uv venv --python 3.13 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\python.exe scripts\register_backend.py
npm ci --prefix src/agent/pi
npm --prefix src/agent/pi run build
npm ci --prefix src/desktop
npm --prefix src/desktop run build
.\Horizon.cmd
```

## Desktop interface

Open Settings to configure the provider, model and API key. The desktop and CLI use `~/.horizon` for application settings and registrations. To use another absolute directory, set `$env:HORIZON_HOME = 'D:\Horizon Data'` in PowerShell before starting either entry point.

On first launch, the bundled Electron runtime is copied to `%LOCALAPPDATA%/Horizon/desktop-runtime/` to avoid Windows sandbox startup failures on workspace disks. Code, configuration and archives stay in their original locations; the renderer sandbox stays enabled. Closing the window keeps the application running in the tray. Use Exit Horizon to stop its workers.

Choose a local directory from the top of the sidebar. Your first message creates a conversation there. The workspace's `.horizon/` directory holds conversations, task plans, review state and pending Strict-mode drafts. Returning to a workspace restores the last conversation you viewed. Archive a conversation from the sidebar and restore it under **已归档会话**.

### Storage, upgrade and recovery

Knowledge bases default to `horizon-knowledge-bases/` inside the application data directory. Name a new knowledge base and Horizon assigns its directory a stable ID. Renaming the knowledge base keeps that directory. In Settings, use **迁移知识库** to copy and verify registered knowledge bases before switching roots, or **连接已有知识库根目录** to preview and connect a root you already have. Review missing bases and choose the desired copy if the same ID appears with different content.

When Horizon discovers old data, review the sources and destinations in the startup upgrade dialog before confirming migration. The old files remain available. Reconnect locations marked **等待连接** and use **重试未完成项** to resume. The Archive's original documents stay in their original locations.

Move or copy the entire workspace, including its hidden `.horizon/` directory. Opening it after a move recovers its identity. If both copies are available, choose whether to switch to the new location or open it as an independent workspace. Pending drafts still need approval and interrupted tasks can be retried explicitly. If a knowledge base is unavailable, reconnect the original base by its stable ID to restore its links.

### Skills and knowledge writing

Skills Settings discovers external skill files under `~/.agents/skills/<name>/SKILL.md` by default. You can change the skill root, rediscover skills, and register the ones you want to use. Resolve duplicate names before registering. Bundled skills remain available after changing the root. Type `/` in the composer, filter by name or description, then select a skill and add any arguments before sending. `/compact` compacts the current session.

The bundled `write-horizon-term`, `write-horizon-qna` and `write-horizon-frontier` skills define the rules used by the editors and maintenance commands. Use `/update-term`, `/update-qna`, `/update-frontier` or `/update-knowledge` to maintain existing knowledge, or `/initiate-term`, `/initiate-qna` and `/initiate-frontier` to initialize it. Review pending changes when prompted.

Term definitions and Frontier summaries allow 100 tokens. QnA answers allow 500 tokens and require at least one valid Term link. Frontier progress allows 12,000 UTF-8 bytes and up to 32 ordered Archive links. The editor shows limits and keeps a draft when a check fails. Use **导入百科文件** to preview and correct new imports, or **恢复百科备份** and confirm to preserve historical wording. When an undo would restore an over-limit value, edit that value in the preview before saving.

### Questions, Knowledge changes and to-dos

The main Agent can ask one round of questions in a conversation. Answer single-choice, multiple-choice or text questions in the panel above the composer. Use **上一题** or **下一题** to review your answers. The last question submits the entire round as one message. Collapse the panel to keep chatting while work that needs your answers waits. The current question and draft answers return when you switch conversations or reopen Horizon.

Type `@` at the start of a line or after a space to reference a Knowledge entry, Library material or workspace file. Enter `/cp` and choose `/compact` to compact a conversation with sufficient history. Both menus temporarily use the question panel. Choose a candidate or press Esc to return to the same question and draft or the previous collapsed state.

Open **Knowledge** or **知识库** to view the collections and activate the ones you want the current workspace to use. When the Agent proposes a Knowledge edit, compare the complete card before and after, then approve, decline or write feedback for that card. Feedback asks the Agent to propose a revision. If any approved card has changed since the question was asked, the entire round writes nothing. Confirm when other edits have stopped so the Agent can reread the affected entries. Open **知识库变更** or the link in your answer message to see the changes actually applied in the conversation. Neutral markers identify changes made manually or in other conversations.

Open **To-do List** or **待办清单** to inspect tasks, their goals and sub-tasks, named Executors and acceptance criteria. Starting the first sub-task locks the goal. The Agent can add repair work or change unstarted items on an open task. An Executor can accept its own result with up to 25% context use. Another Executor checks results above that threshold or with no reading, and a fresh Executor verifies the goal after all sub-tasks end. Active items expand by default. Closing or opening an item stays in effect when you switch conversations.

Open Automatic tasks to create, edit, pause or resume a plan. New plans use the current workspace by default. Choose another registered workspace in the plan editor to change where future runs start. Supply an explicit task scope and interval; these development scopes are separate from Knowledge Base Frontiers. Each enabled plan starts when due, including while other plans are running. Each timer occurrence opens its own session. Coverage-based work from one plan runs serially, and paused work blocks that plan until continued or abandoned. Missed triggers merge into one run; declared execution coverage is retained across restarts. It is not proof of source retrieval. Missing or invalid coverage declarations hold the run for review; abandon that run to pause the plan without advancing its covered range.

In **资料库 → 添加资料**, select a local file, webpage or plain text. Edit the suggested title, summary and trust status, then submit and confirm. Webpages retain a readable snapshot. If a local file moves, open the material and select its matching original to reconnect it with the same Horizon ID.

Use **+** beside the conversation input to select documents or images. Remove individual files before sending. A board card’s **+** inserts a reference to the card. Chat attachments enter the Library only when you explicitly request registration.

Ask the Agent in a conversation to research and write a report. Confirm registration of the selected originals. Executor selects materials, drafts the HTML and requests registration with the covered document IDs. In Strict, Horizon reviews the candidate before release. Confirm publication in the originating conversation. Open published reports from **资料库 → 报道** to read the original HTML, covered documents and current assessment.



In **资料库**, search by title to find historical Editor versions. Select a version to read its original claims and pinned citations.

For an older workspace, `python -m library.archive.retire_pasted --home "<data directory>"` previews legacy text-only records eligible for cleanup. Add `--apply` to remove the listed database records. Each run checks their original registration and reference history.

To correct an Archive report, open its detail and start a separate task. Confirm the new report before the old original is retired. The replacement has its own ID and names the old report. Earlier references to the retired ID show **报道已删除**. A credibility reassessment records its evidence and reason separately from the report content.

For a scheduled research run, name the question and any required sources in the plan scope. Enable those sources in **检索器**. The main agent can assign retrieval, split the selected evidence into separate article drafts, and send Strict candidates for review. In the originating conversation, check the covered document IDs and confirm each final article for Archive. To check a published article later, identify the report and the question to investigate so the main agent can assign reconciliation.


Configure a delivery channel, then prepare and send the completed result explicitly. Uncertain delivery requires a lookup first; sending again requires acknowledging the risk of duplicate delivery. An unconfigured channel shows its status and does not send.

Choose **Casual**, **Serious**, or **Strict** beside the attachment button. New conversations use Serious. Executor reads relevant Knowledge entries in Serious and Strict. Changes to this setting apply to the next task.

In Strict, a `[Reviewer]` checks Knowledge compliance before the Agent releases substantive chat replies, interim conclusions, Knowledge proposals or files. Clarifying questions and progress can appear immediately. Files are staged under `tmp/<task>/` in the workspace. Independent files can be released separately. Related files are reviewed and released as a group. Editing a reviewed version requires another review. The Agent sends an intentional Knowledge revision for your approval after reviewing its references, changes and impact.

### Desktop development

Run `Horizon.cmd --sample` to open the development workspace with fictional coastal observations. It keeps its libraries, conversations, timers and desktop profile under `tmp/development-sample/`. Reopening it preserves your sample edits. The missing chart can be reconnected to `originals/recovered-chart.html` in that workspace.

Choose **Exit Horizon** before updating your source checkout. Follow the setup commands above to refresh dependencies and rebuild, then open `Horizon.cmd` with your existing data home.

Run `npm ci`, `npm run typecheck` and `npm run build` in `src/desktop/`, then run `Horizon.cmd` or run `python -m hostrun.desktop --code <code> --archive <archive>`. Python owns a token-authenticated loopback bridge and the Windows process job. Startup errors are recorded in `.horizon/desktop-error.log`; Electron logs are in `<data-home>/desktop-electron.log`.

Desktop conversations retain their model context when you continue a completed task or reopen Horizon. Start a new conversation for separate context. Configure your model in Horizon settings; credentials remain in the backend data home.

Model setup: choose a provider and enter its API key. Horizon queries the provider for models visible to that credential; choose a model in the lower-right conversation menu. Refresh reloads the list without re-entering the key. An advertised model may still require account permissions or quota. Custom OpenAI-compatible services additionally require their API base URL.

Main can assign retrieval to Executor. Enable the source on the source card in the Retriever panel.

After an unexpected process exit, Horizon recovers unfinished turns, reuses committed child results and shows pending work in the conversation.

Closing the window keeps Horizon running in the tray. Choose Exit Horizon to stop.

Temporary model failures use bounded retries.

Use **Export diagnostics** in the desktop header to create a local report folder. It contains bounded lifecycle/task/error metadata, versions and task-state summaries. It excludes API keys, configuration files, conversation and document text, databases and Pi transcripts; nothing is uploaded automatically. Reports are stored under the data home’s `diagnostics/reports/` directory. If the GUI cannot start, the checkout interpreter can export with `.venv/Scripts/python.exe -m hostrun.diagnostics --code . --output <report-directory>`.

### Knowledge workbench

Open **知识库** in the desktop app. The left pane searches local knowledge and the right pane opens the selected record for reading, editing, or inspecting evidence. Search accepts single Chinese characters, longer Chinese phrases, and mixed Chinese and English. Full-width Latin letters and case match their ordinary forms. An empty search lists the selected set.

**当前有效** shows active Knowledge Cards and Themes and following Frontiers. Use the type filter to narrow the list, and the related-record filter to find records directly linked to a specific card or Theme. Choose **归档与停用** for archived Cards and Themes or paused, resolved, and deleted Frontiers. **待确认** is a separate view. Select a Theme and use **打开来源** in its evidence to open the cited portion of the saved snapshot without leaving the workbench.

Select a record and open **版本历史** to see what changed, who changed it, when, and any reason supplied. To undo an edit, open its preview and check the proposed changes against the current version before confirming. An undo creates a new version, preserves earlier versions and leaves later changes to unrelated fields in place. If a later edit changed the same field, the preview shows the conflict and Horizon leaves the record as it is. History remains readable for archived or deleted records. The workbench uses local data and requires no Feishu account.



For a proposed Card merge, check the Card that will remain active, the content and sources it will retain, and the relationship changes before approving the group. A Theme proposal can keep both supporting and opposing evidence and explain where the judgement applies. To reverse an approved proposal, open it under **已批准** and choose **预览整组撤销**. Check the current versions and the proposed restoration before confirming. If anyone has since edited a target, the preview shows the differences and the group stays unchanged.

### Knowledge Frontiers

Open **知识库 → 前沿** to create a question, record progress and link its supporting documents or reports. Tracked Frontiers appear on **白板**. Opening a board entry returns to the same permanent Knowledge record. Stop tracking or mark it resolved to remove it from the board. Its progress, original references and resolution history stay accessible in Knowledge.

### Knowledge Cards

Open **知识库 → 知识卡片** and enter a title and content. Add aliases or related cards as needed. To cite material, select a saved item, enter a locator and copy an excerpt from its text. Horizon records the source snapshot and version. A card without a verified citation from captured public web or academic material shows **用户陈述 · 来源待补充**. Mark uncertainty with **存疑**.

**编辑（读取完整版本）** pins the draft to a committed version. If another edit was saved first, the panel keeps your draft and shows its differences from the latest version. Review the changes before reapplying the draft or discarding it. Archived cards stay readable and leave the active known set. Reopening Horizon restores committed cards and their versions. Reading a card leaves its saved knowledge unchanged.

### Knowledge Themes

In **知识库**, select **命题** or create a new one to record a judgement and its applicability conditions. Add related cards and evidence as needed. Each supporting or opposing entry records a reason, a saved material, a locator and an excerpt. Themes with one direction or no evidence show **证据不足**. Adding a source leaves the judgement and earlier evidence as recorded.

Choose **打开来源** to read the pinned page or paragraph. Use an exact locator such as **第 2 页** or **p6** when the same excerpt appears in multiple places. Archived Themes remain readable and leave the active known set.

### Retriever

Open **检索器** and choose **刷新并测试连接** to test every source, including disabled ones. Configure required API keys on their cards and enable the sources Executor may use. A source is enabled after its first successful test. Later tests preserve your switches. Horizon stores configuration and switches locally.

Ask Agent to search from a conversation or in the scope of an **自动任务**. By default it searches the enabled sources. To search only certain sources, name them in the request, for example “Use OpenAlex and Crossref to search for graph Laplacians.” Enable a disabled source before requesting it. Agent can refine the query after reading results, and reports source failures or gaps while continuing with the other sources.

Academic sources include OpenAlex, arXiv, Europe PMC, Crossref, PubMed, PubMed Central, Semantic Scholar, and Google Scholar via SerpApi. PubMed searches the citation index, while PubMed Central searches its full-text archive. Web sources include Tavily, Brave Search, Exa, and Google, DuckDuckGo and Bing via SerpApi. The SerpApi cards share one local key and the provider’s quota. For Tavily, use the free plan with PAYG disabled and set **Tavily 免费预算** on its card if the service does not return the limits.

### Optional desktop Feishu setup

Choose **选项 → 飞书适配器** in the installed Windows desktop. Install or verify the pinned official CLI, then enter the App ID and App Secret for your Feishu custom app. Use the displayed developer console link or QR code to grant the listed permissions and publish the app. The setup panel gives separate instructions for message subscription, card callbacks and private-chat binding. The bot identity check is read-only.

## Using the console and Feishu

The following commands apply to the console and its Feishu integration.

- **Console** (existing command interface): the foreground window shows scheduled runs,
  Feishu messages and card clicks, agent-run summaries and errors; the input line at the
  bottom takes the commands below.
- **Feishu direct message** while the console is open: send one of the listed phrases.

| Console command | What it does |
|---|---|
| `/horizon-init` | first-run setup; also resumes an interrupted setup |
| `/horizon-start` | start the service again after a pause |
| `/horizon-stop` | pause pushes and Feishu replies; the console stays open |
| `/horizon-status` | current state, last run, last failure |
| `/horizon-push` | request one more report now |
| `/horizon-logs` | recent console and agent-run logs |
| `/horizon-help` | command help |
| `/exit` | stop the console (and with it the whole service) |

| Feishu direct message | Meaning |
|---|---|
| `推一篇` | push one report now |
| `状态` | current status |
| `暂停` | pause the service |
| `恢复` | resume the service |
| `测试飞书消息` | send a test message to yourself |

Only your own direct messages are accepted; groups and other people are ignored. While the
service is paused, only `恢复` gets through and every other message is answered with a pause
notice. Two commands need arguments — changing the push time and changing the archive
directory — so horizon first runs a read-only intent check, and only a confirmation card
you click executes the change.


The console sends one push per day at your chosen time, 08:00 by default. Missed days can merge into one catch-up run. The optional Feishu integration still syncs text edits and under-review flags every ten minutes.

### Initial Knowledge setup and upgrading older feedback data

Use `/horizon-init` in the Console to start or resume formal Knowledge initialization. Choose a source folder and review the candidate cards and Themes. Press Enter to accept, Backspace to discard or Tab to keep a candidate under review. You can clear that flag in the configured Feishu Base. Use a desktop conversation for later Knowledge proposals.

An upgraded source launch clears retired local push ratings, update proposals and question records. Existing Knowledge collections, entries and identifiers remain available. If an older runtime had a Feishu Base, `Horizon.cmd install retire-feedback --from "<legacy runtime>"` previews removal of records belonging to the old feedback workflow. Add `--apply` to delete the matched records and verify the result.
