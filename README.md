# Horizon

[简体中文](README.zh-CN.md)

**Horizon: A ready-to-use, knowledge base-augmented agent.**

*From the knowledge base, back to the knowledge base.* Build a structured vocabulary from the work already on your desk. Refer to it when asking questions, then use what you learn to refine it. A saved definition gives you and the agent a common reference. You decide how well you understand it.

## Features

- Build a vocabulary from project documents or papers and review each term’s definition and scope.
- Reference entries with `@` in a conversation to ask the agent how a concept applies to your sources.
- Schedule follow-up research or code reviews in the workspace that holds the relevant material.

## Install and launch

### Install the Windows package (recommended)

Download the Windows installer from [GitHub Releases](https://github.com/Moke110/horizon/releases), run it, then launch Horizon.

### Build from source

On Windows 10 or 11 (x64), install Git, uv, Node.js 22.19 or later and npm. Run in PowerShell:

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

Run `python scripts/download_installers.py` with an authenticated GitHub CLI to build installers from main and download successful packages into `artifacts/`. Use `--run-id ID` to download a previous run.

## Try it with your own work

| Step | Researcher | Software engineer |
| --- | --- | --- |
| 1. Configure the model | In Options, choose a provider and enter its API key. For a custom OpenAI-compatible service, enter its endpoint. Refresh the list and select a model. | In Options, choose a provider and enter its API key. For a custom OpenAI-compatible service, enter its endpoint. Refresh the list and select a model. |
| 2. Create a workspace | Select your existing literature folder and choose to create a knowledge base for it. | Select your project directory and choose the same option. |
| 3. Initialize terms | Send `/init-terms` with the papers directory and target collection. | Send `/init-terms` with the documentation directory and target collection. |
| 4. Check a term | Open the knowledge base. Compare a familiar definition and its scope with the paper. | Pick a module or function and check its stated responsibility against the code. |
| 5. Ask a grounded question | Start a new chat in this workspace in Serious or Strict mode. Reference the term with `@` and ask “Do these papers use the same definition?” | In a new Serious or Strict chat, reference a term with `@` and ask “Show me a call site that illustrates its role.” |
| 6. Read something unfamiliar | Attach an outside paper that uses a different method with the **+** button. In Strict mode, ask Horizon to read, analyze and explain it. | Attach an unfamiliar external component design and make the same request in Strict mode. In either case, look for background research on unfamiliar terms and proposed updates to related entries. |
| 7. Schedule follow-up | In the scheduled tasks panel, bind a weekly task to this workspace to find and explain recent reports in your field, with sources. | Bind a daily task to this workspace to find new pull requests, summarize their purpose and analyze affected modules. Supply the repository URL and check access to its PRs. |

## Initialize or review terms

For example, send `/init-terms Use the papers/ directory and the current collection`. If one active collection matches, Horizon binds it to the run. It asks for missing or ambiguous scope details together. An empty collection can start immediately. If the collection already contains terms, Q&A entries or frontiers, confirm once before initialization.

Horizon reads the available text on each PDF page and reviews the sources in batches. It saves supported additions and revisions automatically. To resume an interrupted run, continue the same conversation using its recovery control. The report lists coverage, skipped material and the number of changes actually saved. Select the report’s change link to see each term’s before-and-after Diff and source quotation. Scanned pages without extractable text require a text version.

Use `/update-terms` to review existing terms and approve proposed changes individually. The singular commands `/init-term` and `/update-term` remain available.

## What Horizon doesn't do

- Horizon does not replace conventional knowledge bases or retrieval-augmented generation (RAG) systems, or build such systems for massive enterprise collections of source material.
- Horizon does not target general office or creative tasks that have few requirements for consistent terminology or adherence to rules, such as making slide decks, designing graphics or drawing illustrations.

## Documentation

See the [product guide (Chinese)](https://moke110.github.io/horizon/) for workspace setup, knowledge base management and everyday workflows.

## Feedback and contributing

Search [GitHub Issues](https://github.com/Moke110/horizon/issues) for an existing discussion or suggest an improvement. For bug reports, include your Windows version, steps to reproduce, expected behavior and actual result. For development contributions, start with the [repository guidelines](AGENTS.md).

## Author

Chang Wang

## License

Horizon is distributed under the [MIT license](LICENSE).
