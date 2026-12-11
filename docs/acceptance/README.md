# Desktop acceptance

## 2026-12-10 Spec 47 controlled term initialization

Windows Electron submitted `/init-terms` to an isolated collection containing one term. After one confirmation, the real Reviewer cited `input/source.txt`, and the host revised 相位锁定 and created 锁相环. The report identified the unreadable binary and recorded two committed changes. Both Diff entries retained the source quotation and current-session attribution. [Controlled desktop acceptance](https://github.com/Moke110/horizon/issues/531)

In a separate Windows Electron run, `/update-terms` proposed a sourced revision, showed an empty conversation Diff before approval and recorded one change after approval. Activating a second collection twice and deactivating it twice during the run produced exactly two membership notices. A controlled empty-collection run reopened after its first reviewed batch, resumed the same turn with a new host and Pi process, reused the first receipt once, completed ten batches and saved four changes. [Desktop acceptance](https://github.com/Moke110/horizon/issues/534)

### Original 109-paper run

Windows Electron finished the historical 109-paper manifest in a fresh collection. All 1,759 pages yielded text. The host recorded 1,744 reviewed pages, 16 complete papers and 93 partially reviewed papers. The report opened 966 committed term Diffs, all with source quotations. Elapsed time was 7,521 seconds including staged restarts and diagnosis. The ledger counted 1,254 Reviewer launches and 1,253 Reviewer model calls. The main Agent trace recorded 746 model starts.

The same turn resumed after a controlled process interruption and after a truncated model response. The first restart preserved 408 successful Reviewer response hashes, 109 finding IDs and 38 committed Diffs. Rechecking 93 failed batches against the stored responses yielded 485 additional verified findings and 177 committed Diffs with no repeat request for a previously successful response. [Historical manifest acceptance](https://github.com/Moke110/horizon/issues/534)

### Full 162-paper run

Windows Electron completed the original turn in the second independent collection. The report opened 1,984 committed Diffs with quotations. Every quotation matched its recorded source and physical PDF pages. The run reviewed 2,949 of 3,046 pages. Text extraction covered 2,981 pages. Fourteen papers had complete coverage and 148 had partial coverage. The ledger recorded 2,139 Reviewer launches, 2,122 Reviewer model calls and 5,439 Reviewer seconds. The main Agent recorded 1,236 model starts. Elapsed time was 47,084 seconds including interruptions and the wait for account credit.

After the balance was restored, recovery preserved 1,335 successful receipts, 2,386 finding IDs and 1,224 committed Diffs. Batch 1,345 retained its single call and unknown service error. Of the 53 previously omitted papers, one had complete coverage and 52 had partial coverage. The host reviewed 1,208 of their 1,287 pages and committed 795 Diffs. The per-file accounting is available locally at `tmp/tests/s534/issue-evidence.md`. [Final desktop evidence](https://github.com/Moke110/horizon/issues/534#issuecomment-7608216090)

## 2026-12-09 Spec 46 desktop selectors

Windows Electron opened settings from the unconfigured model button and displayed the model selector in the configured state. The composer selectors had visible indicators and zero-width borders. At a 640 CSS-pixel viewport, the settings selector retained its border and indicator. Its short option measured 135 px under a 400 px trigger. A 480-character test name wrapped to 187 px high within a 631 px option without horizontal overflow. [Selection controls](https://github.com/Moke110/horizon/issues/525)

At 720 CSS pixels, Windows Electron opened the application and collection action menus without trigger indicators. Both menus sized to their short labels and wrapped an unbroken 630-character action label inside the viewport. The collection menu aligned with the ellipsis at the padded right edge of the heading and displayed all four collection actions. [Action menus](https://github.com/Moke110/horizon/issues/526)

## 2026-12-09 Spec 45 desktop warnings and collection menus

Windows Electron displayed two distinct warnings in order when the bridge sent three command errors for one operation, including a duplicate. In a separate run with the production bridge, the missing-database warning identified the registered path. Removing the disposable registration returned to all collections. A fresh process retained the other collection, showed no warning, and the original directory still contained its preserved SQLite file. Four Python cases covered file preservation, workspace references, linked databases and uninspectable paths. [Warnings](https://github.com/Moke110/horizon/issues/521) · [Recovery](https://github.com/Moke110/horizon/issues/522)

The title menu offered four borderless actions for the selected collection and opened the rename form with its existing name. The selector centered its create action. Focused Electron acceptance, the desktop build and typecheck passed. The broader integrated desktop script still fails in the term editor when it reads an absent code element. An independent run reproduced that failure on the pre-Spec 45 baseline at `2e01299`. [Menu](https://github.com/Moke110/horizon/issues/523)

## 2026-12-08 Spec 44 knowledge collections

Windows Electron exercised the title-bar options against two disposable collections. With all collections selected, the button displayed the selection prompt. With a single collection selected, opening its location succeeded for each of two distinct SQLite directories. The production import path rejected an invalid file, imported four independent entries, and offered five conflict pairs. After two confirmations, the exit dialog reported two confirmed and three remaining. Continuing and then abandoning preserved both confirmations. The harness supplied the file-picker result. [Desktop options](https://github.com/Moke110/horizon/issues/514) · [Import](https://github.com/Moke110/horizon/issues/516) · [Conflict review](https://github.com/Moke110/horizon/issues/517)

After canceling and then confirming deletion of a collection active in two workspaces, a fresh Electron process showed the surviving collection. Reopened SQLite data retained the independent term ID, both imported question-to-term links, two replacement IDs, three original conflict IDs and all three historical turn records. The source copy retained its SHA-256 digest. The deleted file was absent and both workspaces had cleared its activation. A focused Electron run verified recommendations for active and inactive workspaces and after changing panel browse scope. These runs covered Windows. [Deletion](https://github.com/Moke110/horizon/issues/515) · [Recommendations](https://github.com/Moke110/horizon/issues/518) · [Integrated acceptance](https://github.com/Moke110/horizon/issues/519)

On December 9, the Windows Electron import, partial merge, deletion and fresh-process readback passed again after the reference and Frontier progress fixes. The desktop build and typecheck passed. The full Python suite reported 1,266 passed, five skipped and two warnings.

## 2026-12-07 Spec 43 desktop options

Electron checks at 1280px and 720px verified dialog geometry, provider editing and connection feedback. An isolated Windows run exercised Electron, the production Python bridge and a loopback model endpoint. After saving two providers and rotating a key, restarting both processes restored the active provider and reused the rotated credential. [Desktop options](https://github.com/Moke110/horizon/issues/512)

## 2026-12-07 Spec 40 conversation references

On Windows, isolated Electron sessions with one, two and three suggestions rendered three equal columns. Every add button contained an SVG plus and had the same measured width as its card, with a rounded border. Rendering seven candidates produced three suggestions. Both recommendation and completion entries inserted bold term, question and frontier links. For all six combinations, clicking opened an editor, closing restored the insertion point, typing preserved adjacent text and Backspace removed the whole link. [Cards](https://github.com/Moke110/horizon/issues/498) · [Editable references](https://github.com/Moke110/horizon/issues/500)

The focused Electron run verified default selection, arrow-key navigation, scrolling across both ends of a long list with editor focus retained, Enter selection, click insertion and draft-question restoration. A bare @ listed terms, questions and frontiers in order. Synthetic composition and composing-key events preserved IME precedence. The user confirmed that selecting a candidate with a Windows Chinese input method preserved the composition in the editor. [Completion](https://github.com/Moke110/horizon/issues/499)

The editor rendered 100 distinct assigned colors. Destination 101 used the draft foreground, retained it after a color was released and kept it on repeat insertion. A new destination received the released color. All 100 theme slots met the specified HSV bounds and a measured 4.5:1 minimum contrast against the input background in both themes. Switching conversations restored the saved assignment for that draft. The Python workspace-copy test verified persisted draft colors. [Draft colors](https://github.com/Moke110/horizon/issues/501)

The embedded Pi exposed the renamed initialization skills in its system prompts to a loopback HTTP model. A live DeepSeek session retrieved the official Python 3.13.1 release report. The selected frontier had one progress entry before the proposal and one while approval was pending. After the user confirmed the addition, readback showed two entries. The new entry recorded the December 3, 2024 release date and linked the registered official source. A fresh DeepSeek session reviewed the same source using list, view and open operations. It reported no new progress. Readback still showed two entries and zero pending approvals. [Python 3.13.1 release](https://www.python.org/downloads/release/python-3131/) [Initialization commands](https://github.com/Moke110/horizon/issues/502) · [Frontier updates](https://github.com/Moke110/horizon/issues/503)

The Windows Python suite reported 1,250 passed and five skipped. The integrated desktop TypeScript check and build passed. [Spec 40](https://github.com/Moke110/horizon/issues/497)

## 2026-12-07 Spec 39 desktop acceptance

In an isolated Windows library, a material card opened its editor directly. The editor opened the current HTTP and local HTML addresses. For a missing file, the Windows file picker filled in the replacement path. Dismissing the editor retained the prior address, and saving and confirming persisted the replacement. The service tests covered migration retries and preservation of the cached original. [Material editing](https://github.com/Moke110/horizon/issues/493#issuecomment-7461547772)

The desktop displayed the deletion impact before confirmation. Canceling preserved the material. Confirming removed its card and managed HTML copy, and the imported source file still opened. The term, question and frontier windows displayed equal-width delete and save buttons in the same order. Each saved edit survived reopening, and confirming deletion removed the selected entry. [Material deletion](https://github.com/Moke110/horizon/issues/494) · [Knowledge editors](https://github.com/Moke110/horizon/issues/495#issuecomment-7461583494)

Real Windows sessions at 1350, 750 and 640 CSS pixels showed four equal-height suggestion cards with a separately centered add button under each card. The narrowest window wrapped to four rows. Opening a card and returning preserved the draft. Selecting an add button added its entry. [New-session cards](https://github.com/Moke110/horizon/issues/496)

At `64ba549` the Windows Python suite passed with 1,248 tests, five skips and two warnings. TypeScript checks and the desktop build passed. A subsequent real desktop check confirmed that changing frontier tracking preserves an unsaved description through confirmation, saving and reopening. The broad historical desktop runner stopped at a retired term ID display. Retrying with the ID from the public card list exposed an existing error in the knowledge-history command. That runner did not reach its restart phase. [Spec 39](https://github.com/Moke110/horizon/issues/492)

## 2026-12-06 Spec 38 desktop acceptance

Windows Electron runs with isolated data verified the [conversation knowledge menu and task list](488/), [material cards and linked documents](489/README.md), [question certainty and appearance controls](490/), and [application menu, version dialog and detached developer tools](491/README.md). Each group includes before-and-after screenshots.

The integrated Windows Python suite finished with 1,244 passed, five skipped and two warnings. The desktop build, TypeScript check, full Electron smoke and library smoke all passed. Two focused smoke scenarios failed on both the baseline and the integrated build. The panel-icons-only scenario failed its welcome-page assertion, and the question-only scenario could not locate its confirmation control. [Spec 38](https://github.com/Moke110/horizon/issues/487)

## 2026-12-06 Spec 37 desktop acceptance

Windows desktop evidence covers [shared dialogs](478/shared-dialogs.md), [mode Logo transitions](479/), [knowledge edits from both entry points](480/README.md), [scheduled session precision](482/README.md), [model-service storage and connection tests](483/README.md), [task-list states](484/) and [change review](485/README.md).

The frontier workspace chooser opened a real session. On the authorized retry, the agent submitted a progress proposal with the registered source. After approval, reopening the frontier showed the saved progress and its source link opened the matching archive record. [Frontier execution record](481/README.md)

The complete Windows Python suite passed at `b4fb09e` with 1,244 passed and five skipped. An earlier run encountered a transient Windows read-sharing error in the parallel prompt staging test. The final run used a fresh test directory. The full Electron smoke test passed twice after the review fixes and fixture updates at `a780818`. [Spec 37](https://github.com/Moke110/horizon/issues/477)

## 2026-12-06 Windows test workspace recovery

The production workspace registry and historical task records identified two workspaces. Both were copied to the desktop test workspace root, with original directories retained. Two knowledge-base directories and a source-document collection were excluded. After restarting through Horizon.cmd, all 13 historical sessions opened with their original IDs, including one archived session whose archived flag was restored after inspection. The original active workspace and both remembered session selections were restored. Both workspaces also reopened while their original paths were temporarily unavailable.

The two conflicting records were distinct archived task lists for the same session. Their items, order and multiplicity were preserved, along with plans and command receipts. The eight draft-version links and ten writing versions matched the source. There were no pending strict-delivery candidates or workspace-specific knowledge-base activations in the original data. Both application database versions were retained and a repeat migration verified the same task and session identities. [#474](https://github.com/Moke110/horizon/issues/474)

## 2026-12-06 Windows desktop controls and restart

The integrated desktop started through `Horizon.cmd` with the existing Windows user profile and loaded the workspace after the C: to E: Archive initialization fix. Exiting through Options released all six observed owner and descendant processes. A second launch reopened the workspace with a new Electron process and no new desktop error. [#471](https://github.com/Moke110/horizon/issues/471)

The official window exposed a 37 × 37 physical-pixel Send button. An isolated Electron click delivered the entered text to its test bridge with a measured 28.8 × 28.8 CSS-pixel border box and 50% radius. Computed styles verified 18px bold card and board headings, 16px controls, 14px summaries and the existing brand and panel heading sizes. [#475](https://github.com/Moke110/horizon/issues/475)

Windows accessibility measured the Options menu at 1443 physical pixels in a 1802-pixel viewport, with all five actions reachable. Electron display emulation exercised the viewport, display and narrow-window branches at 800, 900 and 700 CSS pixels. Library dialogs retained Escape, backdrop and Close handling and restored focus. [#476](https://github.com/Moke110/horizon/issues/476)

## 2026-12-06 Managed archive originals

An isolated Windows Electron profile opened the selected HTML original and rendered its saved body. After the original directory was moved aside, the restarted desktop rendered the same body and reopened a historical Library reference. The archive tests also verified that an offline external-only record retains its identity and resumes migration when the original returns. [#472](https://github.com/Moke110/horizon/issues/472)

## 2026-12-06 Shared storage configuration

Windows Electron reopened two sample knowledge bases after their original directories were moved aside. A separate CLI process returned the same selected database ID under the changed root. Embedded Pi loaded a registered skill from a separate custom skills root and used the selected home's loopback model configuration. The scheduled trigger wrote its dry-run request to that home. Two independent CLI processes using an isolated C: profile created and reopened the same Archive database on E: with an unchanged identity. These checks used an isolated Windows profile. [#471](https://github.com/Moke110/horizon/issues/471)

## 2026-12-06 Windows development profile follow-up

The two registered test knowledge bases were copied under their stable IDs in the configured Windows knowledge-base root. Both databases matched their sources byte for byte at publication. The selected ID and private visibility were preserved. All 22 historical question-to-term references resolved across the combined catalog. The source catalog contained no workspace activations. After a normal exit and restart through Horizon.cmd, the official desktop showed both requested names and reopened an existing question with its linked term from each library. Both source copies and both application databases were retained. [#473](https://github.com/Moke110/horizon/issues/473)

## 2026-12-06 Spec 35 domain operations

Windows Electron and the Python bridge wrote and reopened Knowledge entries in an isolated profile, retained historical references after restart, and opened an Archive original. Embedded Pi called the dictionary and Archive source tools in one Executor conversation using a deterministic loopback provider. Both calls reached the desktop worker. The domain tests also replayed a pending approval from the prior schema after restart and rejected a decision in the wrong domain. [#468](https://github.com/Moke110/horizon/issues/468) · [#469](https://github.com/Moke110/horizon/issues/469)

GitHub Pages deployed the guide. Headless Chrome and the ChatGPT browser verified production styling, navigation and direct anchor entry. [#467](https://github.com/Moke110/horizon/issues/467#issuecomment-7443834105)

## 2026-12-06 Spec 34 storage, recovery and skills

Windows 10 x64 build 19045, CPython 3.13.13, Node 24.16.0 and Electron 45.2.3 were used for this acceptance. The regular source `Horizon.cmd` CLI resolved the default application home from an isolated Windows user directory. An explicit absolute `HORIZON_HOME` containing Chinese text and a space resolved a separate Pedia location and returned the same identity after a second launch. The Electron check runners used Horizon's Windows process owner, Electron main, renderer and Python bridge with isolated profiles. Embedded Pi called a deterministic loopback model.

| Windows workflow | Observed behavior and evidence |
| --- | --- |
| Application, workspace and Pedia paths | Default and custom CLI paths survived process restart. Windows Electron wrote and reopened a custom home, rejected a workspace whose data directory resolved to the application home, and created stable Pedia directories for standalone and workspace creation. Renames retained the original ID. [#453](https://github.com/Moke110/horizon/issues/453) · [#454](https://github.com/Moke110/horizon/issues/454) |
| Root migration and reconnect | Settings migrated and verified existing Pedias, previewed another root, resolved two copies of one ID, kept both copies and restored references after restart. The acceptance runner supplied the selected directory to the Electron dialog callback. [#455](https://github.com/Moke110/horizon/issues/455) |
| Prior data migration | Startup preview and exit left source data intact. Explicit confirmation migrated available items, including pending Librarian approvals. Disconnected Archive, Pedia and workspace entries remained listed. Reconnection and retry after restart preserved the original Archive ID, records, task state and references. The resumed Librarian approval completed once. [#458](https://github.com/Moke110/horizon/issues/458) |
| Workspace recovery | Opening a moved workspace retained its original identity. An independent fork received a new identity and recovered history, plans and pending drafts. Formal outputs stayed absent while drafts awaited review. The check used a fresh application profile to simulate another installation and reconnected the original Pedia identity. [#456](https://github.com/Moke110/horizon/issues/456) · [#457](https://github.com/Moke110/horizon/issues/457) |
| Strict release | A real Pi run sent a dependent file group to Reviewer. Reviewer returned the first version before either file was written. The revised bytes passed review and both files reached their formal paths. A separate knowledge change awaited explicit approval. [#456](https://github.com/Moke110/horizon/issues/456) |
| Skills and approvals | The native directory picker changed the root. External skill discovery displayed a duplicate-name conflict, registered a chosen skill and passed its file and arguments through the composer to Pi. The seven bundled maintenance routes loaded their matching writing rules, and dependent additions remained pending until approval. [#459](https://github.com/Moke110/horizon/issues/459) · [#463](https://github.com/Moke110/horizon/issues/463) |
| Writing and historical values | Term (100/101 tokens), QnA (500/501 tokens), Frontier summary (100/101 tokens) and the 12,000-byte progress limit exercised validation and corrected writes. Foreign Pedia import showed field errors and accepted corrections. Explicit backup restore preserved old wording and empty summaries. Frontier undo let the user correct a value before saving. [#460](https://github.com/Moke110/horizon/issues/460) · [#461](https://github.com/Moke110/horizon/issues/461) · [#462](https://github.com/Moke110/horizon/issues/462) · [#464](https://github.com/Moke110/horizon/issues/464) |

Integrated Windows receipts are under `tmp/tests/s34465/`, including the CLI, maintenance, import/restore/undo, and Strict release runs. The final migration and reconnect receipts are under `tmp/tests/s34re/live/`. The integrated Python suite passed 1,226 tests with five skips and two dependency warnings. Electron type checking, the Electron build and the Pi build passed. The linked tickets contain the per-workflow acceptance records. The [English guide](../../README.md) and [简体中文指南](../../README.zh-CN.md) document configuration, registration, switching and recovery.

### Deferred macOS and Linux acceptance

| Platform | Pending native checks |
| --- | --- |
| macOS | Default and custom GUI and CLI paths, migration, reconnect and offline retry, workspace transfer and recovery, composer skill registration and invocation, name conflicts, writing boundaries and Strict-mode draft review with embedded Pi. A native host and a production desktop launcher that satisfies the process ownership and cleanup contract are needed. |
| Linux | The same native GUI, CLI and Pi workflows remain pending. Prior WSL CLI observations only cover path resolution. A production Linux desktop launcher and process ownership and cleanup verification are still needed. |

The user approved reporting Windows acceptance and deferring both platform rows. [#465](https://github.com/Moke110/horizon/issues/465#issuecomment-7440757674)

## 2026-12-05 Spec 33 desktop integration

Windows Electron with the production Python bridge verified the conversation home and navigation, shared inputs and dialogs, owning-Pedia editing and deletion, inline aliases and related Terms, and read-only legacy Term history. The integrated write and restart checks read back Term edits and separated inline and leading QnA sources from the answer while preserving source text on save. The Term tests also covered a retired history receipt after deletion. Evidence is under `tmp/tests/t446-live5/` and `tmp/tests/t33fix-live2/`. [Spec 33](https://github.com/Moke110/horizon/issues/445)

The native workspace exercise used the real Windows directory picker to cancel, reject an occupied destination and retry, and activate two existing Pedias plus a new same-name Pedia. A locked workspace registry triggered rollback before a successful retry. Restart retained the name, directory identity, active scope and legacy workspaces. Automated storage checks covered interruptions before and after the registry commit, and deferred rollback while both files were unavailable. Evidence is under `tmp/tests/t33fix-native/`. [Ticket 33-6](https://github.com/Moke110/horizon/issues/451)

## 2026-12-05 desktop GUI integration

The [GUI design](../GUI.md) incorporates 40 annotations from the local HTML preview. The integrated Windows Electron checks exercised navigation and both themes, shared dialogs, populated and empty Pedia scopes, the three entry types, responsive card widths, and shared source and schedule cards. The compatibility tests covered retired Term sources, legacy QnA references, and historical pending schedule runs. [Annotation-by-annotation evidence](https://github.com/Moke110/horizon/issues/444)

The isolated acceptance runner in `tests/desktop/run_integrated_desktop.py` used the production Python bridge and Electron main/renderer. It opened a saved Library original, Term and legacy QnA reference, added Frontier progress with a Library source, and saved and paused a schedule with a far-future execution date. After explicit exit and restart, the runner reopened the progress, source reference and paused schedule with the saved workspace, local date and interval. The sample Pedia, archive, workspace and schedule were isolated under checkout `tmp/`. This desktop exercise did not trigger a schedule. The scheduling regression suite separately exercised worker execution and legacy run ledgers.

## 2026-12-05 composer references and single-Pedia maintenance

Isolated Windows sessions exercised sandboxed Electron, the Python desktop bridge and embedded Pi. Maintenance runs used a deterministic loopback model and independently read back the stored state after exit. These runs verify the desktop and runtime behavior for the recorded model responses.

- Native Windows Chinese IME composition kept the reference menu closed during phonetic input. Committing “知” opened the “知识库” match. Selecting it inserted the reference and restored the saved draft and second question. The desktop smoke also covered unmatched text, explicit `@` and slash menu precedence. [Ticket 31-1 evidence](https://github.com/Moke110/horizon/issues/430#issuecomment-7422718384)
- `/update-term` exercised command and target clarification, directory confirmation, explicit continuation with missing material, scoped review, feedback, refusal and approval. Deactivating a bound Pedia preserved the target, an unavailable target stopped writes, and a concurrent change blocked approval. [Ticket 31-2 evidence](https://github.com/Moke110/horizon/issues/431#issuecomment-7422201481)
- Update runs covered QnA, Frontier and all entry types, including progress additions, edits and removals, resolution, reopening and suspending tracking. [Ticket 31-3 evidence](https://github.com/Moke110/horizon/issues/432#issuecomment-7422546967)
- Term initiation wrote independent additions automatically and held dependent additions until the existing Term changes were approved. Refusal and stale-version conflict preserved the state awaiting approval. The missing-material run exercised cancellation. [Ticket 31-4 evidence](https://github.com/Moke110/horizon/issues/433#issuecomment-7422500895)
- At `80d83ea`, four QnA and Frontier initiation runs covered sufficient proposals and shortfalls, including the checkpoints before approval. The database readback confirmed the new entries, the separately approved QnA revision and the separately approved progress on an existing Frontier. Local evidence is under `tmp/acceptance/spec31-434-{qna,frontier}-{1,2}-r2/`. [Ticket 31-5](https://github.com/Moke110/horizon/issues/434)

At `2406775`, Windows desktop and embedded Pi reruns passed for Term approval, an empty proposal, and the QnA and Frontier shortfall paths. Each run passed its independent database readback. The local evidence is under `tmp/acceptance/spec31-review-{term,empty,qna-2,frontier-2}/`. The focused suite passed 269 tests with one skip. Desktop and Pi builds and desktop type checking passed.

At `8bff8d0`, Windows desktop and embedded Pi reruns covered cancelling a shortfall and supplying additional material. Both passed a pre-approval checkpoint and independent database readback after exit. The local evidence is under `tmp/acceptance/spec31-final-cancel/` and `tmp/acceptance/spec31-final-supplement3/`. The full Python suite passed 1,178 tests with five skips and two warnings.

## 2026-12-04 multiple Pedias

Isolated Windows source sessions exercised Electron, the Python desktop bridge and the embedded Pi. Where a model response was needed, the sessions used a deterministic loopback provider.

- The Windows source sample now contains private **生物信息学/人工智能** (100 Terms, 10 QnAs, 10 Frontiers) and **Horizon开发** (27 Terms, 10 QnAs, the specified comparison Frontier). All 158 entries were read back with traceable Archive references. The 22 source records include two byte-identical test-workspace PDFs, ten source-checkout snapshots and ten official web reference records with verified URLs. The two workspaces returned separate searches and four tracked home cards each, while the global board displayed all 21 tracked entries. The canonical sample path `tmp/development-sample/` was absent before creation. The normal runtime, the checkout Library, and original PDFs were preserved. Local evidence is under `tmp/acceptance/spec28-412/`. [Ticket 28-8](https://github.com/Moke110/horizon/issues/412)
- Created two private local Pedias with the native folder chooser and reopened them after restart. Historical links opened existing original entries and showed an unavailable message for retired entries. [Ticket 28-1](https://github.com/Moke110/horizon/issues/405)
- Verified the activation picker, shared selection across sessions, workspace isolation, persistence across restart and active-only composer reference candidates. [Ticket 28-2](https://github.com/Moke110/horizon/issues/406)
- Switched active Pedias during a real Pi call and verified that the next context included the change and retrieval used the new scope. Strict reviewers checked the active Pedia, and Serious and Strict completed with a notice when there were no active Pedias. [Ticket 28-3](https://github.com/Moke110/horizon/issues/407)
- The global board displayed followed entries across three Pedias. Two workspaces showed distinct sets of four stable, unique cards, and an empty scope hid the home section. [Ticket 28-4](https://github.com/Moke110/horizon/issues/408)
- The Pedia Changes tab displayed its empty state and pending cards. Zero active Pedias disabled approval, one preselected the target, and multiple required a choice. Confirmations wrote new entries to the chosen targets and revised an existing entry in its owning Pedia. [Ticket 28-5](https://github.com/Moke110/horizon/issues/409)
- Verified the visible logo across all three precision levels and when switching sessions. [Ticket 28-6](https://github.com/Moke110/horizon/issues/410)
- Verified that an original archived report opened and the Writing Reference panel was absent. A Windows Pi writing task read fixture materials and delivered a validated draft through the production bridge. Review, archiving and reopening also passed. [Ticket 28-7](https://github.com/Moke110/horizon/issues/411)

## 2026-12-04 precision and encyclopedia delivery

At `b0a8049`, isolated Windows sessions used the sandboxed Electron renderer, authenticated Python desktop bridge and embedded Pi. A deterministic loopback provider supplied model responses. The checks exercised the real process, tool, storage and file boundaries with a repeatable model transcript.

Legacy switch-on and switch-off conversations restored as Strict and Casual. The legacy Term and QnA records retained their IDs, tracking selections and QnA-to-Term references. Valid entries read as probable and the questionable Term read as open. Casual turn `2e986d09-34e4-4598-bb47-09ead00726cf` delivered without a Pedia read. Serious turn `56e0a757-f6ec-4c96-918c-b772c28e9bb4` delegated the Pedia read to Executor and denied Main's attempted dictionary write. Neither turn dispatched a Reviewer. Executor had no delegation tool and the independent strict reviewers received no action tools.

In Strict turn `029dc03c-19c3-41d2-80b3-18eae97ad495`, candidate `4473d913-e99a-4f78-9099-d53f1d6468ee` went through Term review, QnA review and an independent Executor audit that read the immutable cache reference. The conversation card opened Encyclopedia Updates. The target remained unchanged while the required update awaited approval. Approval applied the required and automatic updates together. The written file and reviewed candidate both had SHA-256 `e688fa0e40bda243d6ebcf2ed2004cf3950ffe6bd05322f4524cb3fa18488611`. Both Pedia entries advanced exactly one version.

- Mixed turn `54c224df-0205-4772-9836-04141b0cd787` confirmed the explicitly requested Pedia edit before preparing the work. The later audit captured the edited Term at version 2. The approved Pedia updates left the Term at version 3 and the automatic item at version 2. The output matched the reviewed candidate.
- Turning down the necessary update in turn `68b4056d-6593-43b0-bc5e-1e05cf183a70` superseded the candidate and left both Pedia entries at version 1. Main dispatched a replacement. Both reviewers checked the replacement and the file matched that version, with SHA-256 `31e1fb625b77306168e5933df977903eabedf7297fe0672591514c20cdd6c155`.
- An external target edit in turn `6764fd5e-0562-482b-b197-ac0e16107729` was preserved and blocked delivery. Restoring the original target and retrying the same approval wrote the same reviewed bytes. Both Pedia entries advanced once.

The local run retained the model transcript, post-exit checks, audit ledger and file hashes under `tmp/tests/s279/`. [Ticket 27-9](https://github.com/Moke110/horizon/issues/403)

The Windows checks passed again at `975efca` after review corrections. Serious and Strict candidates made successful Dictionary and QnA reads, including the replacement after refusal. The final run repeated migration, all three precision settings, Main write denial, mixed edits, approval, refusal and stale-file retry. The confirmed file from turn `dc6d8fb2-0adf-4b03-abe1-587e0d1f2ca9` retained SHA-256 `e688fa0e40bda243d6ebcf2ed2004cf3950ffe6bd05322f4524cb3fa18488611`.

- In turn `c416b966-8c4c-4c5c-97c7-89f7a0a8b4af`, an external edit changed a Term to definite while approval was pending. The attempted approval triggered fresh Term and QnA reviews of the original bytes and a second independent audit. The original candidate was superseded. The user-edited definition survived, the automatic item stayed at its original version, and the replacement matched the separately reviewed file hash `31e1fb625b77306168e5933df977903eabedf7297fe0672591514c20cdd6c155`.
- A seeded reviewed HTML draft completed through the actual Windows approval page. The production receipt lookup returned draft `27418e3e-fbca-466f-9ebd-b5658ae334f9`, its original cache reference, source coverage and the unchanged HTML SHA-256 `4057e8f4b5430c8cbcccb1b3b0ed608ec8cebbd3f76dc0519cf45a8d98679f32`. This check ended at receipt creation.

The rerun evidence is under `tmp/tests/s279r/`, including `verified.json` and `report2/verified-receipt.json`.

## 2026-12-04 Pi session plans

On Windows, the east coastal sample session `0d21307a-5c6c-4717-8e0c-09f3dc9cdad4` delegated multiplication to Writer and its inverse check to Reviewer. Both completed on their first attempt with separate reports and acceptance evidence. The stored summary retained both outcomes after the current plan cleared.

A second plan in that session asked for an integer strictly between five and six. Two pending items survived explicit desktop exit and restart through `Horizon.cmd`. The requested integer failed acceptance on four attempts. A Reviewer then proved the interval contained no integer. The downstream check ran after its dependency changed to that proof. The final summary retained the failed item and both completed checks, with reports and evidence for all three. The current plan was empty.

At `f370fdc`, both runtime builds passed, the Python suite passed 1,166 tests with five skips, and all three Pi plan tests passed. Those tests exercised owner-only writes, rejected cross-session and child writes, dependency cycles, premature dispatch, report binding, retry exhaustion and terminal summaries.

Windows UI Automation subsequently confirmed that the restored desktop displayed acceptance criteria, executor, attempt number and named prerequisites. In strict session 636f3ca6-bd55-4287-b43e-52711e108406, independent terminology review requested evidence, researched supplemental definitions and rejected revised coastal drafts whose claims remained unsupported. No draft was delivered. The operator declined the separate proposal to add the fictional term to the Library.

After rebuilding Pi and Electron at 2ef15d6, Horizon restarted through Horizon.cmd. In Windows session f9983719-44d3-49a3-9ae6-e29094c23dfb, Writer returned a strict receipt and the independent Reviewer returned approval. Both items completed on their first attempt. The archived summary contained both reports and acceptance evidence, the current list was empty, and the final reply delivered the requested sentence “今天下雨了，请带伞。” [Ticket 26-5](https://github.com/Moke110/horizon/issues/393)

## 2026-12-03 workspace conversations and Writer terminology review

On Windows the development upgrade cleared one legacy schedule, 16 conversations and two cached artifacts, then prepared east and west coastal sample directories under `test-workspace/`. The migration regression preserved a registered Library original and the user's source file after a retry. The prior application data home and Library locations were reused. A real CPython README download of 8,920 bytes survived Library registration and session-cache cleanup with SHA-256 `c13615d8d9d4e8f3ac29b4f15817677279d89f181aa80e42699329edcd7053f2`.

The integrated Electron and Pi builds ran through `Horizon.cmd`. Windows UI Automation restored and re-archived a coastal session, opened the plan tab and switched to the west workspace. Selecting the local `观测记录.txt` from the grouped composer candidates attached the west file. The real model returned **1.8 米** on turn `afcd70de-2a7b-4edc-af32-4a9d9f88aed6`. The east file with the same name contains 2.4 metres. While west was selected, the timer completed east-workspace turn `92efd61d-81d6-52aa-a880-acd62d6df339`. The test timer was paused after its run.

The embedded Pi declined to compact a short conversation. In session `bb1a47fd-e9c0-4171-8740-4c27dbf1445e`, real model turns processed two longer synthetic tide series. Typing `保留草稿 /cp` and confirming the candidate preserved the draft and produced Pi compaction entry `8e8c7fe6` with 46,500 tokens before compaction. Submitting the remaining draft with a follow-up question returned the original marker **BLUE25** on turn `fa3535ad-7cc5-4ed7-8ac8-1ad31f19cd0f`.

The final upgrade recorded migration versions 1 and 2. The real profile had no orphaned Writer versions. Repeating the upgrade preserved four full table digests and nine file digests across the active Archive, Pedia, Writer Reference and sample workspace directories. A native file picker selected the west observation file. Switching to east cleared its draft attachment. After rebuilding both runtimes, the final `Horizon.cmd` restart restored the east Writer sample with its introductory definition and archived conversation list.

## 2026-12-03 strict Writer terminology review

The Windows desktop worker ran the configured DeepSeek Flash model with a synthetic glossary. A Writer submitted “该观测目标是一颗热木星。” A fresh Retriever searched arXiv. The independent reviewer checked the revised article and compared the term across its definition and the body. The delivered article began with a definition of 热木星 as a gas giant with a short orbital period, citing the [public arXiv source](https://arxiv.org/abs/2611.28207v1). The stored Writer and Retriever children both succeeded. In a separate Europe PMC run, insufficient evidence sent the quoted sentence back to Writer, and the revised sentence passed full review. [Ticket 25-9](https://github.com/Moke110/horizon/issues/386)

## 2026-12-02 desktop GUI integration

The Windows Electron smoke run verified encyclopedia filtering, direct card editing, all three bulletin board detail links, writing reference forms, and keyboard dismissal of the shared header menu. Desktop type checking and the renderer build passed. The Python suite passed 1,136 tests with five skips, including schedule admission and legacy term history coverage.

## Source layout and retired distribution files

The source-checkout workflow and retirement decision are recorded in
[ADR 0006](../adr/0006-source-layout-and-retirement.md). The package manifest
schema from [#92](https://github.com/Moke110/horizon/issues/92) and
[#93](https://github.com/Moke110/horizon/issues/93), along with its inactive
wrapper generator, had no checkout callers after package build retirement.
The earlier package and cleanup evidence below records the versions and
environments tested at the time.
[\[Ticket 20-6\] 清理已退役发行契约和重复导航](https://github.com/Moke110/horizon/issues/351)

| Entry reviewed | Existing path or reason to retain it |
| --- | --- |
| PowerShell shortcut script | An operator can generate a direct, console-free `pythonw.exe -m hostrun.desktop` shortcut. The current source startup guide uses `Horizon.cmd`. The script remains available for explicit shortcut creation. |
| DeliveryPanel | This panel currently stands alone as a renderer export. It defines the confirmation UI for delivery commands still handled by the bridge and delivery ledger. An earlier recovery test is recorded under [#190](https://github.com/Moke110/horizon/issues/190). |
| HpediaTransfer | This panel currently stands alone as a renderer export. Its library import and export commands still have bridge handlers, Librarian implementations and regression tests. Historical transfer and database migration paths remain available. |

Clean-checkout Windows launch, real Agent dispatch and the three registered
libraries remain tracked in
[\[Ticket 20-7\] 验收五目录布局与 Windows 真实启动链](https://github.com/Moke110/horizon/issues/352).

## Earlier desktop and distribution checks

The source-checkout launcher opens `hostrun.desktop` using pythonw. Native Tk widgets integrate the existing Console reader/output seams and the embedded Pi event stream. No release tag was published; packaged CPython still needs Tkinter before desktop distribution can be supported.

Validation: 49 focused tests passed, including native Tk widget creation, session persistence, streamed event rendering, sidebar toggling, Console initialization and embedded Pi integration. The sandbox full suite had 923 passed, 82 failed, 3 skipped; failures include missing platform architecture in distribution compatibility checks. The unrestricted Windows full suite subsequently passed: 1007 passed, 3 skipped, with two cache-write warnings.

Live acceptance remains pending: automated window inventory did not expose the launched Horizon window. Actual model-provider conversation and interactive Feishu workflows were not exercised. Do not interpret source deployment or focused tests as live acceptance.


Startup recovery: removed the two confirmed desktop test processes left running on an inaccessible desktop. The Explorer-launched window was observed through Windows UI Automation as `Horizon — Research Agent`. Repeated launches now request deiconify/lift/focus via an activation file; a Tk regression test verifies restoration from a withdrawn window. Actual model-provider and Feishu acceptance remain pending.

## Windows desktop process lifecycle — 2026-11-07

- Terminated the identified pre-existing Horizon GUI tree (34728 / 36608 and children), plus all diagnostic GUI instances created during this change.
- Installed local Horizon.lnk entries in checkout, parent folder and current-user Start Menu. They target pythonw directly, with no shell wrapper. No global security policy was changed; file-level Unblock-File applied only to launcher/runtime targets.
- 52 focused tests passed: desktop, real Windows normal/forced job cleanup, child GetConsoleWindow == 0, Console, initialization and embedded Agent. Pytest cache emitted one permissions warning.
- Interactive desktop shortcut launch/close acceptance remains pending: Explorer automation had unreliable focus; no successful visible GUI launch was observed in this verification. Do not treat process startup alone as visible GUI acceptance.
- Native .cmd is retained for CLI compatibility and may flash its own console; the supported zero-console entry is Horizon.lnk / Start Menu Horizon.


### TypeScript desktop migration — 2026-11-07

React/Electron assets build and typecheck. The desktop worker, process ownership, agent, distribution and release checks pass (102 tests). The Tkinter desktop and preview routing have been removed. Only `<code>/Horizon.lnk` is generated; outer and Start Menu shortcuts were removed from the local installation.

Live acceptance remains blocked: Electron 45.2.3 aborts before application JavaScript with `0x80000003`. Native debugging captured sandbox initialization return value 12 (`SBOX_ERROR_CANNOT_CREATE_WINSTATION`); both direct and desktop-helper launch failed. No sandbox or Windows security settings were changed. Rendering, live model interaction, and complete GUI shutdown acceptance remain unverified. Resident business services now wait for the renderer ready handshake.

### Electron startup repair — 2026-11-07

The earlier startup blocker is resolved locally. The same Electron 45.2.3 payload failed with 0x80000003 on the E: workspace volume but passed normal sandboxed startup from the user's C: local application directory. The launcher now atomically caches the bundled runtime under LOCALAPPDATA/Horizon/desktop-runtime, keyed by all runtime file contents. No sandbox or Windows security policy is disabled.

Two additional startup defects were fixed: a console-free Electron process treated stdin as EOF and quit before displaying its window; the generic child policy applied SW_HIDE to the GUI. The bridge now uses a per-launch token-authenticated loopback socket, and the visible GUI child retains CREATE_NO_WINDOW and Windows job containment without SW_HIDE.

Live checks: the outer `启动 Horizon.lnk` opened a visible Horizon window, and launching it twice retained the same main-window PID. Accessibility inspection confirmed the welcome screen and controls; an Electron renderer smoke test exercised settings, cancel and Console and captured `.horizon/smoke.png`. Alt+F4 closed the actual shortcut-launched GUI, and a subsequent process inspection found no Horizon Electron or desktop Python processes. Nine focused desktop tests passed, including real normal/forced Windows job cleanup. Live provider and Feishu acceptance remain outside this startup repair.

Remote fetch was rejected by automatic approval review; this repair remains local and has not been pushed.

Extended verification: 77 related tests passed together; the remaining real-checkout distribution test passed separately using a shorter temporary path (the initial failure exceeded Windows path limits). Desktop typecheck and build both passed. A final visible GUI was reopened for the user.

Integration follow-up: the maintainer explicitly authorized merging and pushing to main. Fetch succeeded with dev and origin/main at the same baseline. Pre-merge desktop, release and documentation checks passed (99 tests), along with desktop typecheck and build.

### Agent task service — 2026-11-08 ([#128](https://github.com/Moke110/horizon/issues/128))

The authenticated desktop bridge now uses the Agent application service and a stable, installation-independent SQLite home. Task results, operation receipts and events commit together. Review fixes restrict generic file writes to outbox, require operation IDs and expected versions on external sends, and reload state while restoring input after a command conflict.

Validation: 26 related tests and 8 desktop tests passed; Agent and desktop TypeScript builds/typechecks passed. Two distribution builds produced SHA-256 `d3c5f8672083ae95eddabbefda503b156bd53f029d7ef55278a4e83b62cd2c72`; `ci_install_smoke` passed. Full suite: 1029 passed, 3 skipped, 1 warning in 231.52 seconds with PROCESSOR_ARCHITECTURE=AMD64 set only for the test process; the initial 81 distribution failures were caused by the missing environment value.

Live packaged GUI acceptance remains pending: computer-use window-state text and screenshot requests hung or timed out, preventing reliable visual/interactive verification. Diagnostic process cleanup found zero remaining task-owned processes. These package and offline checks do not establish live GUI acceptance; #128 remains open. No release tag was published.

Recovery follow-up: rebuilt the current source twice; both packages have SHA-256 `84f93fa9096a9878ff904378586b9c1b184a3ba933ebf70f15596353c02a6103`. All 17,557 package entries with corresponding source files matched byte for byte before this evidence update; `ci_install_smoke` passed. The dirty source correctly records `built_from_commit: unknown`. This supersedes the earlier package digest for the current implementation.

Resetting the Computer Use JavaScript session restored sky window enumeration. The current installed package exposed real window 197688, but screenshot acquisition hung again for 125.9 seconds. Creating a task, normal close/reopen persistence, and zero-console launch remain pending. The identified test owner PID 2144 and Electron PIDs 10708, 13444, 17012 and 2100 were precisely cleaned up; all were confirmed exited. The computer-use skill directs all Computer Use actions through node_repl and @oai/sky and supplies no alternative UI automation path. This is partial startup evidence, not completed GUI acceptance. #128 remains open; implementation changes remain uncommitted and unpushed, and no release tag was published.
### Packaged service and GUI recovery follow-up — 2026-11-08

Using the installed package's runtime/python.exe and hostrun.agent_service from the current smoke installation (artifact SHA-256 84f93fa9096a9878ff904378586b9c1b184a3ba933ebf70f15596353c02a6103), public-service checks passed against isolated temporary SQLite homes: wrong-token writes were rejected; before-commit fault injection left neither task nor event; after-commit fault injection preserved both; retries returned the original result without duplicate events. Message persistence and replay also passed after recreating the service with a new launch token. Both fault phases passed, exit code 0; temporary homes were removed. These are packaged service checks with exception injection, not GUI acceptance or abrupt-process-crash recovery evidence.

A separate GUI attempt used the isolated horizon-gui-128-recovery3 home. Window enumeration and lookup found Horizon window 590898, but the standalone activate_window call hung for 108.6 seconds and was interrupted before any window-state request or task creation. Cleanup stopped only the identified owner PID 22548; three seconds later the owner and Electron descendants 23948, 10668, 3060 and 17248 were all absent. This establishes descendant cleanup for this forced owner exit, not normal GUI shutdown or visual zero-console acceptance.

GUI task creation, normal close/reopen persistence and visual zero-console startup remain pending. #128 stays open with downstream blockers unchanged. Existing user changes are retained; nothing was committed or pushed and no release tag was published.

Recovery attempt 4 (2026-11-08): the installed package launched with isolated horizon-gui-128-recovery4 data. Window 395022 was enumerated and activation succeeded. Accessibility returned only empty containers; screenshot attempts failed with 'FrameArrived timed out: timed out waiting on channel' and, after fresh selection/activation, 'window capture timed out: timed out waiting on channel'. No task input was attempted. Owner PID 24900 was stopped; a subsequent process check found neither it, Electron PID 24688, nor children of 24688. GUI creation, normal close/reopen persistence and visual zero-console acceptance remain pending. Focused agent_service/desktop/embedded_agent tests passed (26 tests). No ticket was closed, commit pushed or tag published.

### Replay correction and renderer diagnosis — 2026-11-08

The bridge now selects the task_id returned by create_task on operation replay instead of always selecting the newest task. A regression through the authenticated socket failed before the fix and passed afterward: creating A/B then replaying A selects A without adding a task or event. The desktop, agent-service and embedded-agent checks passed together (26 passed in 11.90s); diff whitespace checks passed.

The existing installed-package Electron renderer smoke passed (exit 0): welcome, settings, cancel and Console. Electron capturePage produced a complete rendered interface, inspected at %TEMP%/horizon-render-diag/render.png. This narrows the earlier capture failure to the external Windows observation path; it does not establish live task creation, normal desktop close/reopen persistence or zero-console acceptance. The smoke used a diagnostic authenticated socket, not the production Python service. The diagnostic owner and Electron exited under Job containment. The installed package predates this replay correction and must be rebuilt before final acceptance. #128 remains open; no commit, push or release tag.

### User-assisted packaged task persistence — 2026-11-08

The user manually created one new conversation in the recovery5 isolated home and reported closing the window. The original owner PID 31248 was absent. Public service readback returned exactly one task (654010a4-d576-4c22-86be-c6a28e88ff77), one creation event and no messages. Reopening the same installed package and home with owner PID 25888 exposed window 395682; its live accessibility tree contained a saved New conversation button in the sidebar, absent before creation. This establishes user-assisted GUI task creation and close/reopen persistence for artifact 84f93fa9096a9878ff904378586b9c1b184a3ba933ebf70f15596353c02a6103.

The reopened verification owner was stopped after observation. Another pythonw PID 14744 was observed with a separate invocation and no direct children; its provenance is unconfirmed, so it was not terminated and no global zero-orphan claim is made. Visual zero-console acceptance and acceptance of a rebuilt package containing the subsequent replay-selection correction remain pending. #128 remains open.

### Rebuilt package and installation relocation — 2026-11-08

Two builds containing the replay-selection fix produced identical SHA-256 3c806aff8a9362fc726f3c6e8ee8e04eec95f2117526f0a0f4f30f7118c1f882 (dist-final1 and dist-final2 under the temporary horizon-package-128-prep directory). Clean installation into smoke-final passed ci_install_smoke including the minimal-PATH wrapper check. Real Windows normal/forced Job cleanup tests passed (2 tests); the child console probe returned zero. Pytest reported only a cache-directory permission warning.

The new installed code was launched with the existing recovery5 home (owner 14084). Live window 133268 exposed the smoke-final file URL and the saved conversation in its sidebar. This verifies GUI readback after changing installation directory to the rebuilt package. Visual zero-console startup observation and normal closure of this new launch remain pending user confirmation. The window is left open for that check. Existing user changes remain uncommitted; no push or tag.

### Rebuilt-package startup and normal close confirmation — 2026-11-08

The user explicitly confirmed that only the Horizon main window appeared, with no black console window, and then closed it normally. After closure, owner PID 14084 and its direct children were absent; a separate filtered process check found no electron.exe/pythonw.exe invocation for smoke-final. Public-service readback retained exactly one task and one event. This completes the user-observed zero-console startup and normal-close checks for the rebuilt artifact 3c806aff8a9362fc726f3c6e8ee8e04eec95f2117526f0a0f4f30f7118c1f882, alongside the previously observed same-home readback from the new installation directory. The earlier unrelated PID 14744 is outside this scoped cleanup claim.

These results supersede the pending visual startup/normal closure items for this launch. They do not establish later-ticket real Pi/model or Feishu acceptance. Repository review and integration remain outstanding; #128 is not closed by this evidence update. No commit, push or release tag was performed.

### Integration review — 2026-11-08

Standards and spec reviews found malformed command error handling and stale desktop documentation; both were corrected. Public-service regression tests now reject non-object commands, boolean schema versions and invalid task IDs with stable errors. English/Chinese guides and the confirmed SQLite ADR were synchronized. The rename review verified all six historical GitHub release assets: their original frontier filenames were restored in the index, with narrow reader compatibility while new builds remain horizon-named. Six regressions failed before and passed after the correction; release-related checks passed (102 tests). Desktop TypeScript typecheck and Agent TypeScript build passed.

The prior full suite passed 1029 tests with 3 skipped. The final expanded suite passed 1038 tests with 3 skipped; its one real-checkout packaging test exceeded the Windows path limit and is being rechecked under a shorter temporary path. Earlier live GUI evidence applies to the UI/persistence path; subsequent changes are input validation, release-index compatibility and documentation. No additional user UI confirmation is required for those changes.

The final real-checkout packaging test passed under the shorter path (1 passed in 57.39s). Combined final coverage is 1039 passed and 3 skipped; remaining warnings concern deprecated fitz imports and pytest cache permissions.

### Persistent Pi session implementation — 2026-11-08

Issue #129 now assigns each task a durable session identity and restores Pi context from its private per-session JSONL directory. The authenticated desktop bridge sends only the new message with that identity; configuration and session storage use the stable product data home. Existing task messages and versions survive the identity migration. SQLite remains authoritative for business commits.

The new service identity and migration tests failed before implementation and passed afterward. Public-service and authenticated socket checks passed (22 tests), including completed-task follow-up and duplicate-send suppression. Desktop process and existing agent-run regression checks passed (15 tests). The Pi runtime build and separate-process context/isolation test passed against the real SDK with a local provider substitute. Real model and GUI acceptance remains pending and is not replaced by those tests; #129 remains open until that evidence is recorded.

Review follow-up for #129: prior task messages initialize an empty Pi session once; subsequent turns do not duplicate them. Provider text and error messages are redacted before JSONL persistence. Streaming redaction retains possible key-prefix tails so split chunks cannot reconstruct a key in the GUI. Regression tests reproduced these failures before fixes. The complete suite passed 1043 tests with 3 skipped; the final streaming fix then passed all 12 embedded-agent tests and the TypeScript build. Warnings were deprecated fitz imports and pytest cache permissions. Package and real-model GUI verification are still pending.

### Provider discovery and review completion — 2026-11-08

The user requested provider selection and API-key model discovery during #129 acceptance. The desktop now offers provider choices, authenticated backend discovery, a conversation model selector and refresh. Failed discovery preserves configuration; queries run in the background with configuration mutation guards. Credentials are normalized before authentication and response filtering. DeepSeek, OpenAI, Groq, Mistral, OpenRouter and custom OpenAI-compatible services are supported; catalog visibility does not prove inference permission or quota.

Final affected checks passed: 36 tests, desktop typecheck/build and diff whitespace checks. Earlier #129 full-suite evidence remains 1043 passed and 3 skipped. Standards and spec reviews were completed and identified persistence redaction, history migration, split-stream redaction, normalized-key filtering and synchronous discovery defects were corrected.

Live evidence: the user configured DeepSeek through the root Horizon launcher. Authenticated discovery returned deepseek-flash and deepseek-v4-pro; the live GUI exposed the model-selection combobox. This verifies discovery and selector presentation, not completed real-model conversation, follow-up, restart recovery or new-task context isolation. Those acceptance items remain pending and #129 stays open. The earlier session-only d4/d5 packages matched SHA-256 6305ac1055ca4f2206b2d14a606c811f43fb7011623c7299078da90434a20ae6; they predate this provider-discovery addition. No release tag was published.

### Real-model continuation acceptance — 2026-11-08

The user confirmed GUI operation and model discovery. Live DeepSeek runs through AgentService and DesktopWorker preserved token A2-b6ffe72346b64747ad99c343f60d7c92 across the initial response, completed-turn follow-up and recreated service/worker with separate Node/Pi processes. Task 39f84793-9daa-438b-82d2-bfca6babf35b retained session 77aa2b32-d6f8-434c-92d2-e0568fb40627. A separate task used a different session and did not receive that context. SQLite held 6/2 messages respectively with matching events; duplicate operation replay returned the original result. Outputs, task records and both transcripts contained no configured credential.

The user then closed and reopened Horizon, selected the acceptance conversation and confirmed that a GUI follow-up returned the exact same token. This completes the previously pending real-model continuation, restart and isolation acceptance for #129. External computer-use capture remained unavailable; the GUI restart/follow-up evidence is explicitly user-observed. No release tag was published.

### Restricted child-session acceptance — 2026-11-08

Issue #130 persists parent/child session identities, development roles, bounded input/version, success/failure and stable artifact references through AgentService transactions and GUI trace cards. Children expose only developer_context and restricted reference reads. Review findings about completion versions and cross-turn tool-call ID collisions were corrected. Verification: 1052 passed, 3 skipped; Agent/desktop builds and desktop typecheck passed. The later read-only cache reuse fix passed 15 focused tests and review.

Installed-package live DeepSeek task c940343f-db64-41aa-aad2-85eb6b19568d dispatched two independent children with synthetic input. Both invoked developer_context, succeeded and returned distinct stable artifact references to the parent; credential scans and service-recreation readback passed. The user confirmed both successful child cards, parent/child identities, input versions and artifact references in the GUI, then closed/reopened the installed application and confirmed the cards remained.

Two builds from facfdfe match SHA-256 d02b8522c26e384463613bb21ad80595cc959651c5394fef22efb48888bc1b64. Clean install/minimal-PATH wrapper smoke passed, and all 17,730 manifest files matched in the user's normal extraction at E:/Horizon-acceptance. Local sandbox extraction had inherited Windows Low integrity labels, preventing Electron startup; normal user extraction resolved that environment limitation without changing ACLs, labels or security policy. Existing published runtime caches are now reused without requiring an installation write lock. Evidence was collected on Windows 10.0.19045; it does not establish #131's clean Windows 11 acceptance. No release tag was published.


### Recoverable turns and installer verification — 2026-11-08

Issue #132 now persists original pending Pi tool calls and owner operation receipts, resumes the same task, and refreshes unfinished-step interface snapshots while retaining completed results. Knowledge/preferences remain explicitly unavailable development_empty providers under the agreed Agent-stage boundary; this is not live knowledge integration. Standards/spec review findings were corrected. Integrated checks passed 1071 tests with 3 skipped; Agent/desktop builds and desktop typecheck passed. The subsequent upgrade-journal schema checks passed 9 tests.

Two packages from a0e2303 (0.0.0-local.131.2) match SHA-256 d790fe5060df374aff06b27ae59f0816e08d72cec056085977a751ca4dec30ee. All 17,736 manifest files matched in an isolated normal Temp extraction. Real DeepSeek execution used only that package's Python/Node/service, synthetic input and developer_context. After owner termination immediately following the first child commit, a new owner resumed task c6a9edf1-aec8-4ca5-b1d1-7b3fdc046913 to completion: one user message, one final answer and two successful children. The first child identity, transcript hash and v1 snapshots were unchanged; the second used v2. Scoped owner/Node process cleanup passed. The package GUI accessibility tree showed the restored conversation and both artifact references. After the user opened Trace, live accessibility confirmed execution completed, separate material-wait/proposal/delivery labels and both succeeded child cards. This completes the recovery GUI check; coordinate input itself remains unavailable in the automation environment.

Issue #131 provides fixed-version runtime/license inventory and an external-runtime installer/upgrader with backups and atomic versioned journals. Actual Windows 10 testing exposed unclosed SQLite backup handles and Windows long-path backup failures; fixes 7563812/e70e68e passed 77 related tests. Two clean-source builds of 0.0.0-local.131.4 from e70e68ed6257b9240395318ebfb9b7cf75812814 match SHA-256 d3b1a34f52f56b2144ce08e23887f2fbb3ea9fa2ba6ba0750f02e4baf0f38631. Compared with the live-recovery package, only the upgrader and acceptance document differ; Agent/GUI/model runtime files are unchanged.

The final package passed minimal-PATH installed-runtime checks: 131.1 to 131.4 upgrade, running-lock rejection, injected schema failure recovery, unchanged session/configuration, manifest and atomic version marker. Actual Inno installation, upgrade and uninstall passed on Windows 10; unknown files and the independent data home survived uninstall while owned program files were removed. Final setup SHA-256: 10d1d81e657110214e8ddffe3fd254b8f1a0c2c466fefc208f501b8a5ee14622. Baseline/final installers and concise steps were handed to the user for clean Windows 11 x64 live main/child conversation and upgrade-continuation acceptance. That requirement remains pending and #131 stays open. #132 was integrated in main b1b80bb and closed after the package/GUI evidence above. No release tag was published.


### Tray, bounded retry and offline diagnostics handoff — 2026-11-08

Issues #133/#135 are implemented and reviewed. Corrections limit cancellation to the selected task, serialize unfinished turns and acknowledge explicit Exit despite concurrent completion. Package 0.0.0-local.135 from 061d304 reproduced SHA-256 c781850a2215f860cb77b6befef033be67e0aad6cdc7bc67a3fba661f003011b; all 17,738 manifest entries matched. Real packaged Python/Node/Pi with a controlled local provider verified active main/child pause, zero new requests after restart while paused, same-child resume, cancellation and late-result rejection. Forced owner termination removed its descendants and preserved an unrelated sentinel. Controlled SDK HTTP 429/503 requests were bounded at three, authentication/quota at one; retry cancellation and failed-call identity recovery passed. Actual GUI tray/restore/explicit-exit observation and error-card interaction remain pending, so #133/#135 remain open.

The user deferred Windows 11 while preparing an offline VM and requested a consolidated diagnostic folder. Local logs now contain bounded allowlisted lifecycle/task/child/retry/upgrade metadata; exports use a read-only database snapshot and exclude configuration, credentials, titles, conversation/document bodies and Pi transcripts. Rollback preserves diagnostic evidence. Review corrected raw-event copying in the fallback collector and ensured Windows hard exit records its event first; malformed metadata cannot abort report creation. The final full suite passed 1099 tests with 3 skipped; the separately added Windows collector privacy/minimal-PATH regression also passed.

Clean-source diagnostic builds from 7baaefe: baseline 0.0.0-local.131.5 package SHA-256 32e74950ff2d80847da793a112c732f27a46af9b0b757272ac28668aaed229bd; two 0.0.0-local.131.6 builds matched 6c50701cdba1992ba4344df3d2a69f4aa935ec0076d3d1b5157d95755596cf71. Setup SHA-256 values are 21e9f7c3ad777ebeed3f388ed95d99d163832cbbd50a921ecf84acf297d75c39 (baseline) and c9b7d0d7c85afaaff9cf5fd021b5b54a525a0571a664ac37a2ef4b7dd4743dab (upgrade). Actual Windows 10 Inno install/upgrade, bundled-runtime report export and final uninstall passed (exit 0); program files/registration were removed and the independent data home retained: version 131.6, ten upgrade events, retained synthetic task and no seeded secret/title/body/result in reports. The numbered scripts and instructions are assembled under installer/output/Windows11-diagnostics; install/upgrade wrappers save Inno logs and the collector produces one report folder, including an installation-only fallback with no app runtime.

Clean Windows 11 and outstanding GUI acceptance remain pending. The user requested pausing after this delivery; no further issue work is started and no public release tag is published.

### Windows isolated cleanup — 2026-11-11

[#230](https://github.com/Moke110/horizon/issues/230) remains **open**. The current independent Windows tool supports prepare/install, preview, retained diagnostics, confirmed keep-data/full cleanup, compatible-schema upgrade and explicit interrupted-upgrade recovery. It bundles pinned CPython 3.13.7 and PyYAML 6.0.2, and runs with minimal PATH and invalid developer PYTHONHOME/PYTHONPATH. These are development results, not final-kit delivery or physical Windows 11 acceptance. The [cleanup contract for that version](https://github.com/Moke110/horizon/blob/5cb261ff12584fdc097786d328041e20d85bcefc/contracts/windows-test-cleanup.md) records its original scope; intermediate results remain in the issue and Git history.

Ownership and safety: current-user DPAPI registrations contain canonical paths and filesystem identities. Native handles pin ancestors and owned entries through writes/deletion; unknown files and same-name replacements are retained. Reports are outside the removable instance and exported before process termination. Exact recorded owner identity plus Windows Job containment stops the instance; an unrelated real-process sentinel survives. The reported process snapshot count is not a complete Job enumeration. Failed diagnostics prevent process stopping/deletion, and an exclusive entrance gate prevents concurrent startup/upgrade.

Managed data coverage includes transactional model credentials, persistent Pi sessions, SQLite database/journal, fixed rotating diagnostics, desktop lock/activation, installed code/dependencies and enrolled upgrade backups/version state. Node receives credentials and initial history through private pipes; model credentials remain in enrolled configuration and transaction files, while Pi’s credential store stays in memory. Diagnostics are bounded best-effort logs: busy writes can be dropped and interrupted rotation can duplicate entries. Unknown caches and uncommitted installation files are not inferred to belong to the instance.

Verified development evidence:

- Full suite at `40d7173`: **1,262 passed, 4 skipped** (325.27 seconds). Later install fix at `64e8c61`: **75 related tests passed**, plus both review axes without blockers; the full suite has not yet been rerun at that commit.
- Native regression checks cover junction/path replacement, altered receipts, unknown content, busy handles, diagnostics failure, credential write interruptions, SQLite commit interruptions, pipe EOF/blocked writes, process ownership and repeat cleanup. Real Pi localhost-provider sessions verify continuation; these do not establish external-supplier or visible GUI acceptance.
- Upgrade fault checks exercise code move failures, target-schema exceptions and process termination at backup/code/schema/version boundaries. Independent recovery preserves original version/code identity, credentials and tasks; failed recovery keeps startup blocked. Partial snapshots are never restored over data. Target initialization validates the current compatible pure-SQL/stdlib schema interface in the tool runtime; it is not arbitrary-code isolation or proof of every target runtime/dependency combination.
- The independently bundled tool completed minimal compatible-package install → task → upgrade → schema process exit → recovery → retained report → confirmed cleanup. Development zip `install/cleanup-tool-dev-public-2026-11-11-reviewed.zip` has SHA-256 `28f804f2cc14d64b676c59fcdfa80b347958c7d2c8ddc5947d14b41bd1e15f19`; tool-manifest SHA-256 is `1d6c71409fa2a8f5b0b6becf0734fe076eacf86b614d0c17e9ae904a8b38ca56`. Manifests support verification, not runtime tamper resistance.
- Full distribution installation initially failed at a deep SDK staging path. The public managed-install regression now passes with extended IO paths and unchanged canonical registrations. A fresh instance installed **17,465 files / 732 MB** in **125.66 seconds** using the independent bundled tool. The earlier incomplete instance remains retained. Packaged Python/Node/Pi then completed a localhost model turn; full-package upgrade exposed a separate old-code long-path check failure and safely restored the original state. The subsequent deep-code IO fix passed 66 related tests and both review axes; full-chain rerun remains pending. One initial hard-exit test returned after controlled rollback before its injection point; eight isolated fault cases and the 66-test rerun passed, but the original cause remains unknown. The test now prints only sanitized status/reason/recovery on unexpected return.

Supported Python launch entries now pass `-B`. With pinned runtime inputs and the complete package enabled, 44 related tests passed (110.92 seconds), including seven real no-new-bytecode boundaries, and TypeScript build/type checks passed. Coverage includes the tool/package/console wrappers, Node configuration/guardian/business children, generated shortcut target arguments, independent collector and package smoke. This also disables bytecode caching for ordinary supported launches. Existing unknown caches remain retained; arbitrary direct interpreter commands and source-toolchain repair commands are outside this guarantee. Shortcut target execution does not establish Shell double-click or visible GUI acceptance. Both review axes found no blockers.

Full-package upgrade remains incomplete: the pre-batching tool staging 17,468 files requires at least 87,340 full registration writes. A single in-memory sample measured 7.07 MB JSON and about 405 ms encryption; compression reduced the payload to 1.26 MB, but no full-run speedup has been established. A proposed exact-process interruption/recovery test was rejected by automatic approval review and remains pending explicit authorization; the running isolated transaction has not been terminated.

Bounded forward upgrade batches now register at most 32 empty files before writing payloads, and persist same-direction rename aliases before moving files. A 65-extra-file public upgrade fixture reduced registration writes from 435 to 55, bytes from 22,859,823 to 2,364,095, and measured time from 5.628 to 1.778 seconds; full-package performance remains unverified. Real exit tests cover old/new moves at positions 1/16/32, replacements, recovery interrupted again and receipt failure. Both review axes found no blockers. Two related runs each reported 77 passed / 1 failed: first, managed schema-exit recovery initially blocked then recovered on explicit retry with unknown cause; second, all 66 managed checks passed but an unchanged ordinary rollback rename raised WinError 5. That ordinary case passed once in a targeted rerun. Neither whole run is recorded as fully green. Diagnostic assertions now expose only fixed exception categories/error codes. Pre-receipt process death can leave up to 32 unknown empty files; they remain preserved, and directory registration/rollback are still individual operations.

New managed first installations use protocol 1: native-created directories/files receive persistent identity receipts before content writes, and pending installation blocks startup after lease acquisition. Real partial-write exits clean enrolled contents; replacements and pre-receipt empty objects remain preserved with partial status. Legacy two-field journals remain unchanged and are not adopted. Initial/directory/file/final receipt failures, invalid package zero writes and clean/reinitialize/reinstall checks pass. The related suite passed **203 tests, 1 skipped** in 305.91 seconds with the pinned standalone runtime enabled, including its install/upgrade/schema-exit/recovery/report/cleanup chain. The skip was the separately opt-in complete-package smoke test; two final native interruption cases passed after removing an unused test hook. Both review axes found no blockers. This new installation protocol still requires full-package performance validation; the earlier 125.66-second installation timing does not apply. The previously unexplained failures remain historical evidence despite this passing related run.

Installation now also batches at most 32 empty-file receipts before content writes, leaving directory receipts individual. Twenty interruption/failure checks passed, followed by 34 related tests / 1 opt-in full-package-smoke skip with the real standalone tool chain enabled. In the 65-extra-file fixture, receipt writes fell from 88 to 13 and bytes from 502,324 to 68,013; measured time increased from 1.085 to 2.230 seconds, so this is not a demonstrated speedup. Cross-batch partial writes and replacement preservation pass; pre-receipt exits can leave up to 32 unknown empty files, retained with partial status.

The independent tool now creates a fixed instance shortcut from in-memory native ShellLink bytes, then enrolls its FileID and digest before writing. Explicit managed-home startup rejects mismatched bindings and poisoned inherited home. Native interruption/replacement checks, upgrade retention, both cleanup modes and full-cleanup/reinstall pass; the related suite passed **47 tests, 1 skipped** (47.57 seconds), with pinned standalone runtime tests enabled. The skip was the optional complete-package bytecode smoke input. Both review axes found no blockers. One earlier fixture installation failed at registration replace with WinError 5 before COM execution; its cause remains unknown. Native link fields and controlled startup actors are evidence, not Shell double-click or visible GUI acceptance. The keep-data app-container gap was subsequently fixed: after complete package validation, public install can exclusively recreate an absent registered app while preserving data/archive identities and contents; replacements, junctions and pending upgrades are refused. The real bundled CLI performs keep-data cleanup → install → shortcut without manual initialization. The related suite passed 58 tests / 1 opt-in full-package-smoke skip in 69.67 seconds, and both review axes found no code blockers. Pre-receipt death leaves an unknown app container that blocks reuse rather than being adopted; full-package lifecycle acceptance remains pending.

Cleanup reports now add per-item deleted/already-absent/preserved/failed outcomes, process evidence, final content verification and a conservative next action. Unknown top-level names are hashed, including enumeration-failure paths; reports do not recursively claim unknown contents. Verification and cleanup.json publication remain under the entrance gate/exclusive lease, and retained containers must exist with original identities while their native handles stay held through report writing. Missing/already-exited owner evidence does not authorize a next-round readiness claim. The related run passed **227 tests, 1 skipped** (342.36 seconds), with real standalone runtime enabled; that process loaded the helper before the final retained-container fix. The final missing/dangling/replacement and handle-lifetime fixes separately passed **11 targeted checks**. Both review axes cleared the final source. Full latest-helper suite coverage is not claimed by combining those results.

The standalone CLI now exposes upgrade by validated instance ID, package and digest, resolving code/home internally. Its precheck refuses invalid artifacts before service diagnostics; the service still rechecks, and pending operations require explicit recovery. Twelve related tests passed / one opt-in full-package-smoke skip (29.26 seconds), including the actual bundled runtime upgrade/schema-exit/pending-refusal/recovery chain and invalid-input zero-write checks. Both review axes found no blockers.

A source-frozen full run at `d4df9a1` reported **1,333 passed, 3 skipped, 2 failed** (566.15 seconds): an outdated migration launcher expectation omitted `-B`, and a registration replacement raised WinError 5. The migration expectation was corrected (14 tests passed). Native experiments reproduced replacement contention with an open reader, but the original failing handle holder remains unknown. Registration-only publication now uses a native-created/flushed source handle and FileRenameInfoEx replacement with shared snapshot reads; ordinary content rename semantics are unchanged. Tests on Windows build 19045/NTFS verify old/new complete snapshots, publication-boundary process exits and refusal of external non-delete-sharing readers, read-only targets and unsupported operations. No retry, readonly override or power-loss guarantee is introduced; Windows 11 live remains pending. The related group reported **252 passed, 1 skipped, 1 failed** (353.30 seconds): a legacy model-flush injection hit the newly native registration write too early. Restoring that injection to its original body boundary passed all **3 targeted stages**. Both final review axes cleared the change. The fresh frozen run at `8906e39` passed **1,344 tests, 3 skipped** in 606.17 seconds with pinned standalone-runtime inputs and the complete-package bytecode smoke fixture enabled. Skips were optional legacy WeasyPrint rendering, an unavailable sample PDF, and a POSIX-only process-group test. Warnings were the existing PyMuPDF API deprecation and pytest cache write permissions. This passing run does not identify the earlier unknown handle holder or establish full-package lifecycle/GUI acceptance.

Managed Agent write_file outputs under data/outbox now use a fixed Python pipe bridge and native creation receipts. Matching owned files may be updated in place; interrupted updates can leave partial content, as before, and are not claimed atomic. Unknown objects, replacements, hardlinks and junctions are refused; keep-data retains outputs, full cleanup removes matching identities, and variable names/content are excluded from reports. Real local Pi write/read and standalone-runtime artifact → upgrade → hard-exit/recovery → cleanup checks pass. The related suite passed **240 tests, 1 skipped** in 429.81 seconds with pinned runtime inputs enabled; the skip was the separately supplied full-package bytecode smoke. Node build/type checks and both review axes passed. This covers the existing write_file tool, not other business writers or archive copies.

Existing managed local-material imports now enroll copies and the archive-index ledger. Copies publish only after content verification; ledger updates use identity-checked old/new recovery journals. Business indexing still does not confer cleanup ownership, upload callbacks retain their behavior outside the inventory lock, and external originals remain read-only. Reserved staging names are excluded from business indexing and refused as formal import names. Native interruption/replacement/retry tests and the actual standalone-runtime import/upgrade/recovery/cleanup chain pass. Both review axes cleared the final source. The related run reported **277 passed, 1 skipped, 1 failed** in 363.25 seconds; the failure was a collector fixture directory rename with WinError 5 before collector execution. Its targeted rerun passed once (2.09 seconds), without explaining the original holder. The skip was optional complete-package bytecode smoke. Other archive writers and upload side effects remain outside this slice; unknown or pre-receipt residues remain preserved.

Forward upgrade now batches directory receipts before publishing file contents or moving files. On Windows with real DPAPI and NTFS, the public 65-directory upgrade fixture reduced protected registration publications from 185 to 34 and total published bytes from 12,203,125 to 2,354,494. The single fixture timings were 3.219 and 3.584 seconds respectively. The focused native upgrade and recovery group passed 36 tests. An exit before receipt publication can leave up to 32 unregistered directory entries without file payloads, which cleanup preserves as unknown. Rollback directory receipts still publish individually.

On 2026-11-23, the independent tool built from the forward directory batching change tested preserved full P5 packages on Windows 10 build 19045, x64/NTFS. The fresh isolated install of 0.1.0-p5.3 took 235.54 seconds and enrolled a 17,469-file, 681,864,340-byte payload. Upgrade without a database correctly returned schema_database_snapshot_unavailable. After initializing a test task through AgentService, the tool upgraded to 0.1.0-p5.4 in 1,999.23 seconds, preserved the task and SQLite FileID, and cleared the pending marker. The independent report collected successfully. The inputs were two versions built from the same historical f895342 commit. This establishes successful full-volume code publication and schema initialization, with a 33-minute upgrade duration. Latest-source package verification, scale acceptance, and full-volume cleanup followed by reinstall remain pending.

Forward rename batches now retire their previous source aliases in the next required receipt, or in the final commit, while keeping the durable pre-rename receipt through each move. In a new 65-directory fixture comparison, registration publications dropped from 37 to 28 and total published bytes from 2,408,313 to 1,830,628. Single-run times were 2.345 and 2.495 seconds respectively. The 36-test native upgrade group passed. Two additional native process-exit cases immediately after the first rename of the next old or new batch also passed, restoring the original file identities. Full-volume timing with this change remains pending.

A five-sample native profile of the 16,556,165-byte full-volume protected snapshot measured median 36.2 ms for JSON encoding, 596.1 ms for DPAPI protection, 57.4 ms for envelope encoding and 24.5 ms for durable publication. Forward and reverse code moves now group up to 256 already-enrolled identities in one direction, while creation keeps its 32-entry bounds. A 320-directory upgrade reduced publications from 71 to 50 and bytes from 20,548,639 to 13,536,038. Single-run times were 9.165 and 9.911 seconds respectively. Forward batching alone exposed the existing 15-second recovery test guard for new-direction hard exits at moves 256 and 257. With reverse batching, all 43 focused native checks passed, including those exits, original FileID restoration, replacement refusal and a second recovery interruption.

The 2026-11-23 isolated Windows 10 build 19045 x64/NTFS run rebuilt the desktop renderer and Pi from source using matching retained locks and packaged Windows runtime inputs. The baseline and target used commits 679d06b and ba1c20e and each contained 21,197 payload files. The ZIP SHA-256 digests were `ee6eea74dd73b60c13886fee85c84b5a987b23be45417ca5b2fd51b4e897859a` and `d965aea68a6bc87dffbbecd884a9b3fb21462e25fcac2efd7eef551d30b05492`. Fresh baseline install took 291.121 seconds. A native tool process exited with code 77 after data-snapshot enrollment and before code staging. The pending marker refused a repeated upgrade; explicit recovery restored the baseline and preserved the SQLite FileID and seeded task. Recovery took 7.428 seconds. The target upgrade then succeeded in 1,073.157 seconds, task and FileID readback passed, and the independent report collected in 4.966 seconds. A read-only observer saw old-file moves start around minute 10 and new publication around minute 15, at approximately 25-second resolution. Independent cleanup exported its report but hit its 180-second guard. Readback found 42,379 of 42,400 enrolled application paths still present. There was no final cleanup record; reinstall was not started. Native recovery interrupted again after reverse moves 256 and 257 also passed in the separate fixture suite. The full-size injected interruption covered the pre-publication phase.

On 2026-11-24, the independent cleanup tool from 2141424 resumed that same partially cleaned instance. Its tool-manifest SHA-256 was `098206bc088c95f24fedcfec8e3dfcfc7a1bf08d67a74ec6486e1e2420767c1e`. Under the gate and exclusive lease it held the validated DPAPI receipt read-only and rechecked each deletion target and pinned registered ancestor. The tool finished in 230.109 seconds against an eight-minute guard. It reported 48,386 deleted entries, 21 already absent, zero residuals and a verified final cleanup report. The original report copies remained. This retry exceeds the first tool's three-minute guard, so the two results describe different tools, limits and starting progress. The tool reinitialized the same now-empty registration and reinstalled the pinned ba1c20e target in 264.056 seconds. Both the independent tool and the reinstalled package's Python verified a fresh database with no prior tasks or model configuration. The package's Node imported Pi 1.5.0. The cleanup report truthfully records unknown process evidence because no desktop owner was running in that round. A separate startup of the reinstalled desktop through the normal Python entry registered the real owner and spawned an Electron descendant. The production exact-owner stop primitive verified both observed processes exited in 33 ms. A combined full-package CLI cleanup test then attempted to start that same packaged desktop. The first attempt registered the owner but Electron exited with 0x80000003 before the bridge connected, triggering the normal startup timeout. No deletion occurred on that attempt. An unchanged retry detected the registered owner with a live Electron descendant and ran independent cleanup. In 56.545 seconds the tool collected the diagnostic report, confirmed both Job processes exited in 33 ms, preserved an unrelated Python sentinel and verified zero controlled residuals. The final report marked the instance ready to reinstall. These are CLI and process observations. Visible desktop behavior remains pending, and the intermittent Electron startup failure remains recorded. The final Windows cleanup, protected-registration and independent-tool regression with the full-package bytecode check enabled passed 230 tests in 402.55 seconds.

Read-only check of the full-volume packaged run found a newly created digest-named Electron binary cache outside the managed instance. It retained 73 files and 374,135,075 bytes after verified instance cleanup. Managed installed launches now verify and run their bundled Electron files in place without a second binary cache. The Windows native group passed 15 tests, including normal bridge routing, pinned target mutation, a second registered instance, legacy shared cache preservation and cleanup. The follow-up native group passed 21 tests, including rejection of implicit managed homes with another instance or developer checkout and acceptance of equivalent extended-length path spellings. The diagnostic and renderer process checks used a package installed into the matching managed instance. A separate 85-file registered fixture with actual Electron binaries launched successfully with the native runtime pins held from a default-like C volume path and cleaned with zero controlled residue. The fixture SHA-256 was `b4fc2b3af78cfe9aaf916f25080f6abd18ed591ba17fb7daa161746dd1075929`. Both direct and copied Electron failed pre-handshake on the E volume probe and authenticated on the C volume probe. A separate managed fixture with a 248-character executable path exited early with and without pins. The cause of that long-path failure was not determined.

Mutable profile ownership remains unresolved. An actual Electron BrowserWindow with a non-persistent session reported that session as non-persistent and still generated 34 files in its isolated userData/sessionData after a clean exit. Those files were not enrolled as immutable application files. The production managed launch does not assign a protected per-instance profile, and no existing shared or roaming profile was adopted or cleaned. An approved mutable-profile boundary and failure-safe creation evidence are required before including those files in cleanup authority.

Outstanding acceptance: end-to-end scaling, Windows 11 and visible desktop testing, repeated desktop startup reliability, mutable Electron profile ownership and complete interruption cleanup across pre-receipt unknown gaps. The current scope omits a Windows test kit. Snapshot/cleanup and installation have long-path regressions, but this is not a claim that every runtime path supports arbitrary length. No final Windows/Mac kit or new Notion manual has been delivered, and no release tag was pushed.

## Spec 1 Agent acceptance — 2026-11-16

A1–A3 are closed with linked evidence in [Spec 1](https://github.com/Moke110/horizon/issues/181). The user observed tray restoration, durable exit/pause, Continue/Abandon, configuration/authentication/quota/transient errors, schedule create/edit/pause/restart, and matching consecutive run results without selection drift. Controlled delivery observations covered success, unknown lookup, explicit risk authorization and resend. No external recipient was contacted; production delivery remains unconfigured by default.

Frozen runtime commit `463b5d0` passed **1,410 tests, 3 skipped** in 515.47 seconds with pinned standalone-runtime and complete-package bytecode inputs. The existing fitz deprecation was the only warning. The final native cleanup/process group passed **202 tests**, including cross-process admission, exclusive-gate interoperability, pending-upgrade checks and fault injection. Both review axes cleared the changes. Recovery now retains failed-session context correctly; missing configuration remains visible; task selection follows identity. Runtime admission uses shared native gates, cleanup/upgrade retain exclusive gates, and the stable native OVERLAPPED type supports nested bindings.

A4 candidate `0.1.0-a4.3`, built from `463b5d0`, reproduced twice with SHA-256 `719da9f7b7d1c66baae1d2063da436fab372230e27fd8627c8c5bc8f0960fdc0` (292,882,232 bytes); all 17,769 manifest files were verified. Pinned components are Python 3.13.7, Node 24.16.0, Electron 45.2.3 and Pi 1.5.0. On Windows 10 build 19045 x64, the fresh managed installation completed in 214.01 seconds. Actual installed-runtime checks under minimal PATH passed: main session plus two distinct Pi children and tool results, 401/manual Continue, two concurrent schedules and offline cursor coalescing (234.61 seconds), separate-process restart retaining original context/tools/children (38.84 seconds), and pause/continue/cancel/late-result rejection (97.60 seconds). No Feishu configuration was required. Installed-runtime native probes verified zero console, normal/forced descendant cleanup and external-sentinel survival.

The same artifact passed public ordinary installation and verification under a fresh Windows local-application directory (59.79 seconds). Its bundled Python 3.13.7 launched the packaged Electron UI under minimal PATH; the user confirmed the acceptance task/message was visible without an extra console, then explicitly exited. The recorded owner and all four Electron processes were absent afterward. Development-interpreter control windows were excluded and stopped. Startup probes varying STARTUPINFO, handles and creation flags did not resolve the workspace-hosted failure; identical Python/helper bytes ran successfully from C instead of the E workspace. This isolates an execution-context difference without identifying the OS mechanism. No product workaround, runtime-pin change or sandbox disabling was applied; C-hosted helper preparation also passed.

[A4 evidence](https://github.com/Moke110/horizon/issues/191) preserves earlier failed candidates, the unsafe port-10080 fixture failure and corrected high-port tests, and native binding regressions. The additional full-package upgrade attempt failed at its 600-second guard during staging before original code moved. Supported recovery succeeded in 288.45 seconds and retained original database identity, sessions and child associations with no pending operation. This is not a successful latest-package upgrade or a performance acceptance claim; staging scalability remains under [P5 / Spec 6](https://github.com/Moke110/horizon/issues/230). A4 reuses the previously completed #129/#130/#132 real-provider/session evidence and #131 Windows 10 installation/upgrade/rollback/uninstall evidence. Windows 11, real Feishu integration and final platform kits remain outside this acceptance. No release or tag was published.


## Voyager V1/V7 acceptance — 2026-11-16

[V1 #192](https://github.com/Moke110/horizon/issues/192) and [V7 #198](https://github.com/Moke110/horizon/issues/198) passed development-machine acceptance at frozen implementation `9b0a0c0`. The full suite passed **1,449 tests, 5 skipped** in 475.43 seconds (one existing fitz deprecation warning); related checks passed **56 tests, 2 skipped**, and frontend typecheck/build and both final review axes passed. Two native symlink cases lack host privilege; hardlink and directory-junction refusal were verified.

Candidate `0.1.0-voyager.1` reproduced twice with SHA-256 `0f2f6c8050103e9f8ab616ec64ca6ae1d362e4593801af69f403480922ebad8a` (292,905,319 bytes, 17,775 manifest files). Windows 10 build 19045 x64 used Python 3.13.7, Node 24.16.0, Electron 45.2.3 and Pi 1.5.0. Public C-hosted installation and full verification passed in 62.47 seconds, retaining the A4 isolated data home and original task. Actual bundled services completed four controlled localhost queries with budget stops and explicit continuation, deduplication and replay without extra calls. Another bundled-interpreter process read back the same results and offline original. Actual bundled Pi attempted write_file against an independently registered snapshot; the tool refused and its original remained unchanged. These are controlled local proofs, not external-source acceptance.

The user registered text through the installed GUI and confirmed literal original text, source/time/hash/extraction metadata and a separate absent-summary section. The user also submitted a bilingual explicit scope with must/exclude/source constraints and default budgets; the GUI correctly showed unavailable sources and gaps. Post-exit public-service readback retained exact original/hash and constraints, four unconfigured query plans, four gaps and zero source calls; no success cursor was fabricated. The user confirmed no extra console and explicit Exit; recorded owner/descendants and the unique acceptance invocation were absent afterward.

External connectors/live source evidence remain with V2–V5; the rest of [Spec 2](https://github.com/Moke110/horizon/issues/182) remains open. No release or tag was published.

## Voyager academic discovery — 2026-11-20

At `50cf2c2`, the desktop command probe searched arXiv and Europe PMC for photometry in the 2020 UTC publication window. Each source returned two distinct candidates over separate execution segments. The probe verified the publication bounds, recorded source requests and identical results after reopening the service. The arXiv IDs were 2012.15177v1 and 2012.15166v1; the Europe PMC IDs were MED:33385438 and MED:33068635. The first frozen run reported an arXiv source failure; the repeat passed both sources. The development machine ran Windows 10 build 19045 and Python 3.13.13. The relevant service and source suite passed 36 tests. Desktop typecheck and build passed. Candidate 0.1.0-voyager.2 from 9724ba7 (SHA-256 116091d98c19ec3e50561bed6b9d026e8efb0db24cc0203df734beb80402760d) passed full installed verification. The Explorer confirmed both groups matched in the GUI, no extra console appeared and they selected Exit. The recorded pythonw owner and all four Electron processes were absent afterward. See [V2](https://github.com/Moke110/horizon/issues/193).

## Voyager subscriptions and PDF reader — 2026-11-20

Candidate 0.1.0-voyager.3 from c907cbf passed installed verification (SHA-256 a7728fb5c8b8dddf64fb43d44cfd2cea27f013e79b92c8fba9bdf00517ebb518). The installed runtime observed RSS 27 → 0, Atom 15 → 0 and a site section 290 → 0 over two refreshes. It also verified the original three-page PDF hash and page-specific extracted text. The Explorer confirmed both the subscription display and the three-page reader check were correct, with no extra console. The recorded pythonw owner and four Electron processes were absent after the check. [Subscription evidence](https://github.com/Moke110/horizon/issues/196#issuecomment-7041659067) and [PDF evidence](https://github.com/Moke110/horizon/issues/199#issuecomment-7041659691).

## Voyager V9 webpage acceptance — 2026-11-20

At frozen source `7ba07a7`, Windows 10 x64 and CPython 3.13.13 ran
`python -m scripts.probe_voyager_web` with Trafilatura 2.3.1. The public
Materials service captured four live pages, replayed each operation, reopened
its saved material, verified the text digest and resolved every paragraph
anchor. NASA's Hubble news article yielded 14 paragraphs (5,773 bytes),
the Python Insider release blog 35 (3,352), IANA's Example Domains page
10 (739), and Python's bisect documentation 150 (8,369). All 15 Windows
CPython 3.13 release-wheel versions matched their downloaded metadata.

The Windows x64 local candidate `0.1.0-voyager.5` from `bf7b87f` installed
in a fresh C-hosted directory and verified all 20,597 manifest files. The ZIP
SHA-256 was `b88f7ff59f094d771ded1ad3d765224210f228972101ede8f72d5f53d3a9df82`.
Bundled Python 3.13.7 used Playwright 1.65.2 and Chromium 159.0.8154.6
(revision 1255). The Chromium executable's SHA-256 was
`9b5b0b9d91b08bc432f53ddf9946aaec7ab100b3f887819656c2ee63cde1757e`.
At the frozen commit, the full Python suite passed 1,485 tests with 15 skipped.
Desktop typecheck and build passed.

The installed Materials service captured 10 paragraphs from the public Quotes
to Scrape JavaScript page, with Albert Einstein in anchors `p1`, `p3`, and
`p6`. The initial response lacked the marker in visible text. Same-operation
replay used the stored result, and a new service instance verified the snapshot
and reopened the same anchors and text digest. A live 404 preserved the original
link and reason with empty original text. Earlier attempts reported capture
failure and are retained. The previous candidate timed out at serial resource
fetching. The passing probe observes the actual initial response without sending
an extra preflight request.

Native installed-runtime probes observed Chromium, Playwright Node, Python, and
console-host descendants. Cancellation and a navigation timeout both left no
observed descendants or per-capture temporary directories. The probes supplied
invalid external driver and browser locations and still observed the bundled
browser. On November 21, the Explorer confirmed the installed desktop showed
numbered paragraphs containing Albert Einstein, with no extra console during
capture, and explicitly exited from the tray. Installed-service readback after
exit verified the same 10 paragraphs, anchor IDs, and text digest. The recorded
Python owner and four Electron processes were gone, and no matching candidate
process remained. See the [V9 ticket](https://github.com/Moke110/horizon/issues/200).

## Voyager DOI and source settings — 2026-11-21

Windows x64 candidate `0.1.0-voyager.7` from `0d4c4dd` installed and
verified all 20,598 files. The ZIP SHA-256 was
`b194fa90871e853e2237b3ec0257742b547b0fd03fb5d5a9cb36c8c0fbb81f2f`.
Desktop typecheck and build passed. The related Python suite passed 284 tests.
The installed command confirmed the Tavily allowance persisted after reopening,
cleared on key rotation, and returned only the setting state and limit.

The original candidate received two OpenAlex pages and reopened both. It also
rejected a later page containing pre-1970 publications. The revised installed
runtime retained six publications dated before 1970 in a discovery-time window,
and fetched and reopened two distinct Crossref pages with score ordering. Both
sources retained DOI `10.1016/j.nuclphysa.2016.02.011`. OpenAlex listed 45
references and reported 45. Crossref listed 40 and reported 45. See
[V3](https://github.com/Moke110/horizon/issues/194).

Tavily authenticated and reported free Researcher plan credits and zero PAYG
usage. Its usage response returned null for both the key and PAYG caps. The
Explorer verified their Tavily dashboard settings, then saved the PAYG
confirmation and monthly limit in the new candidate. Its installed runtime
ran one Search basic request in 2.95 seconds, recorded one credit and its
receipt, and reopened five metadata-only results. The candidate cap stopped
the retrieval segment with the partial result retained. See
[V4](https://github.com/Moke110/horizon/issues/195).

## Voyager selection and full text — 2026-11-21

Windows x64 candidate `0.1.0-voyager.8` from `4208ba0` installed and
verified all 20,600 files. ZIP SHA-256
`1876f151805bc11e230dda93ac8e38c072d785d110afd45bfb6b2cd0ae37f33c`.
Desktop typecheck and build passed. The related Python suite ran 100 passing
tests with two skips. In the installed runtime, a real Crossref request
retained eight new candidates with scope terms and source receipts, preserved
the remaining search gap at the query limit, and reopened the same view.
Repeated discovery, scope linkage and repost treatment are covered by
controlled tests. See [V6](https://github.com/Moke110/horizon/issues/197).

Using controlled discovery metadata and real network bodies, the installed
full-text service captured an arXiv PDF, NCBI JATS XML and PLOS HTML. It
reopened each snapshot and retained the XML and HTML as separate versions of
the same DOI. A real HTTP 404 reopened as awaiting full text with no original
body. A source-environment run also recovered a usable PDF from an OpenAlex
open location after a publisher XML redirect failed. The installed Unpaywall
settings passed save, reopen and removal without returning the contact.
After the Explorer saved their contact and explicitly authorized one query,
the installed Unpaywall locator returned HTTP 200 and two open-location
links for DOI `10.1371/journal.pcbi.1003285`. The contact was absent from
the locator receipt and diagnostic output. See
[V10](https://github.com/Moke110/horizon/issues/201).

## Voyager waiting materials and archives — 2026-11-21

Windows x64 candidate `0.1.0-voyager.9` from `a45f0b2` installed and
verified all 20,604 files. ZIP SHA-256
`4d9d85e8f9edb2017cf6b383f6176d0765499704a0444bc4c6f6527130b02876`.
Desktop typecheck and build passed. The related Python suite passed 112
tests with two skips.

With isolated test materials, the installed runtime bound abstract consent
to the original task, extracted a supplied PDF as a new readable version,
preserved the earlier record, and reopened an abandoned material. The
schedule regression tests exercised paused plans, existing work and a
coverage-neutral late-full-text turn. See
[V11](https://github.com/Moke110/horizon/issues/202).

The installed runtime reopened an archived snapshot and its registered
citation, rejected a mismatched deletion confirmation and preserved a removed
citation marker. It retained text shared by a second material and collected
the blob only after its final owner was removed. The reference tests use
file-backed snapshots and precede Editor integration. See
[V12](https://github.com/Moke110/horizon/issues/203).

## Voyager five-channel package verification — 2026-11-21

Windows x64 candidate `0.1.0-voyager.11` from `4659167ee7ece6c7c6e24e0057441803108f81f8`
was built twice with matching ZIP and manifest hashes. The clean AppData
install verified all 21,175 files and the bundled Node loaded Pi 1.5.0.
ZIP SHA-256 `6ba542db2e46fbf211fe4aa77729c2eae4247ffca0c7953affc8cca2f7d8ff04` and
manifest SHA-256 `79cd91cbd953559c03fa91cc5faf8a25a2467e696c7de6c2b4adbe9d73a2f936`.
The inventory reported 258 entries and each referenced license notice was
present. Pi declares MIT and supplies no separate notice path. Two Windows Job
cleanup tests passed. The full Python run before the renderer adjustment
passed 1,514 tests with 15 skips. The targeted run with the renderer adjustment
passed 22 tests, including the role, web and process checks. Agent and desktop
builds passed, including desktop typecheck.

- Installed `.10` arXiv returned four dated, in-window Kepler-1625b candidates
  and a receipt. Reopening preserved the same response. The one-query budget
  persisted partial coverage and pending pagination. Installed `.9` captured
  results from Crossref, OpenAlex and Europe PMC, including a saved public
  OpenAlex PDF. See the earlier source, DOI and full-text entries for their
  relationships, fallbacks and limitations.
- Installed `.9` captured the IANA Example Domains URL as 739 text bytes with
  ten anchors and retained original HTML. Isolated user text reopened with
  all 36 bytes intact. Live RSS, Atom and section refreshes returned 27, 15
  and 290 entries respectively, then zero new entries for all three. A fresh
  service reopen retained the timestamps and results with no gaps.
- Installed `.11` captured the public JavaScript-rendered Quotes to Scrape
  page from the clean C-volume AppData install with a minimal PATH and
  intentionally invalid external Playwright overrides. It stored 1,121 text
  bytes, ten anchors and the rendered HTML hash. Reopen verified the
  snapshot, and same-operation replay returned the same result. A separate
  E-volume smoke install verified its files, but its Chromium driver failed
  at launch with `0x80000003`. The default AppData install completed the live
  capture.
- React markup fixtures exercised full-text supplement, abandonment and
  task-bound abstract consent, partial coverage, no-new status and Tavily
  budget status and controls. The 15 focused Tavily tests covered the
  free-budget stop and unknown allowance. These checks used rendered markup
  and service state.

- Installed `.11` (`%LOCALAPPDATA%/Horizon-V11-4659167e/code`)
  completed a real Pi-to-Voyager delegation with the saved model, exit code 0
  and no additional Unpaywall contact. Parent turn
  `02bd87c8-958e-4309-adc5-85f9b25541da` had exactly one successful Voyager
  child, `b99386e4-8c1c-4744-854c-f9c4677af9ed`, with an independent session,
  nonempty analysis and an exact match to the stored evidence projection,
  including its evidence limitations.
  The explicit temporary OpenAlex request `5cc5820f-5719-470e-987d-aba99cc402b5`
  returned four candidates and one coverage gap. Material
  `8dd57d99-8327-43f5-b2ce-16d561222558` had a verified snapshot ID and hash,
  four anchors and a selection reason.

The installed AppData candidate started interactively without a console. The
C-volume Python GUI owner (PID 68492) launched Electron (PID 70544), which
owned the sole Horizon application window. The Explorer selected
`Use delegate with role v` and opened `轨迹`. They confirmed that
exactly one Voyager child displayed `succeeded` and showed its analysis.

The first interactive tray exit, `退出 Horizon（暂停任务）`, recorded
`desktop_exit`. The Python owner (PID 68492), Electron main process (PID
70544) and all three tracked descendants were absent after exit. The verified
C-volume AppData install relaunched without a console using an isolated,
credential-free offline fixture with its own archive. The fixture made no
live provider requests.

In `204 Acceptance - Pending Materials`, the Explorer supplemented `Solar
Fixture - Supplement` v2 with a PDF. Extraction completed and stored snapshot
`98de6c79-38e3-463f-9dae-32387defa607`. The Explorer abandoned the separate
`Solar Fixture - Abandon` v2 and authorized `Solar Fixture - Abstract Consent`,
which persisted one consent for that task. A screenshot of `204 Acceptance -
Scope Control` showed the same material still marked `待全文`, with no
task-specific abstract authorization or interpretation controls.

The Explorer confirmed three retrieval details in the installed `.11` GUI.
The partial-coverage result displayed an OpenAlex source failure in its gaps.
`solar · 无新增` showed completion without a stop reason. The offline
`fixture Tavily hard stop · 执行失败` displayed the gap
`tavily · 来源额度未知`. The matching offline provider check called usage,
search, then usage, and blocked the second search before dispatch. The earlier
live `.7` check consumed one free credit. The hard-stop scenario used the
offline fixture. See [V13](https://github.com/Moke110/horizon/issues/204).

## K5 knowledge history and undo — 2026-11-22

The Windows x64 candidate `0.1.0-k5.1` built twice from `f446cbb` with ZIP
SHA-256 `7341e10ab5b36033494650f01da122087c5308c7f1022035392ac3876c024078`
and a matching 21,186-file manifest. Fresh installation and the minimal-PATH
wrapper passed. A real `0.1.0-voyager.11` → `0.1.0-k5.1` upgrade in the same
data home retained the earlier conversation, IANA source snapshot and Crossref
retrieval. The upgraded knowledge base was empty before the GUI walkthrough.

The Explorer confirmed the full GUI sequence. Two supplied screenshots show
the undo preview against v2 and the completed v3 with v1 and v2 still visible.
Database readback confirmed the Frontier and Theme links, the restored card
content and the unchanged prior conversation and retrieval. Explicit desktop
exit returned 0 with no remaining processes for the instance.

The installed service preserved unrelated changes, rejected a stale or
overlapping undo and replayed the original receipt. Live Crossref queries
changed from Kepler-1625b to TRAPPIST-1 after the Frontier edit, returning six
qualifying candidates each, with different receipts and unchanged prior
results. The workflow used no Feishu adapter. The candidate's Windows suite
passed 1,587 tests with 15 skips and two dependency warnings. [K5 acceptance evidence](https://github.com/Moke110/horizon/issues/209)

## K6 Keeper review and confirmation cards — 2026-11-22

The Windows x64 candidate `0.1.0-k6.1` built twice from `fe36ed0` with ZIP
SHA-256 `3c0649bdd9b100347b1c56c09ca4351d9dece73f68d9f891809fa8eeaa0fdfa5`
and a matching 21,190-file manifest. The real seven-stage installation and the
distribution wrapper passed. The installed runtime captured IANA Example
Domains paragraphs `p3` and `p6` and ran a bounded Keeper subprocess on the
same task as a completed, explicitly labeled pre-Editor test report.

Keeper split unrelated create, update and delete changes into three pending
cards and returned a separate request with missing evidence. Pin, role,
source and replay checks passed. Pending cards left committed knowledge
unchanged and a new plan obtained the only execution slot.

The Explorer confirmed the GUI sequence. Their screenshot shows the read-only
update diff, report version, task version and Keeper child association. SQLite
readback matched all three pending cards and confirmed no knowledge writes.
Explicit desktop exit returned 0 with no remaining processes for the instance.
The candidate's Windows suite passed 1,619 tests with 15 skips and two
dependency warnings. [K6 acceptance evidence](https://github.com/Moke110/horizon/issues/210)

## K7 atomic Keeper decisions — 2026-11-22

The Windows x64 candidate `0.1.0-k7.1` built twice from `98c9c5b` with ZIP
SHA-256 `b175b681f757647f4926334aa77a54817e410d41d7bc134ce4e18d0500f8c04d`
and a matching 21,192-file manifest. The seven-stage installation and the
distribution wrapper passed. Independent Windows clients returned the same
receipt when they submitted one operation concurrently. An injected failure
on the second write, a stale version and an unauthorized actor left knowledge
and audit unchanged. An approved group could not be applied again.

The installed runtime applied a mixed Card and Theme group atomically and
left rejected knowledge unchanged. A repeated rejected change was suppressed
with the same evidence even when an explanation was added. With new RFC 2606
evidence and an explanation, the changed request returned to pending.

The Explorer confirmed the GUI sequence, including restart. SQLite readback
found one approval that advanced both targets to v2 and one rejection that left
its target at v1. Each decision had one Explorer audit entry with the bound
proposal, revision, operation and target versions. Both desktop exits returned
0 with no remaining instance processes. The candidate's Windows suite passed
1,655 tests with 15 skips and two dependency warnings. [K7 acceptance evidence](https://github.com/Moke110/horizon/issues/211)

## K8 Keeper revisions after conflicts and feedback — 2026-11-22

The Windows x64 candidate `0.1.0-k8.2` built twice from `0cff027` with ZIP
SHA-256 `3870bf91dc22b295e50134160cd0f68bc3d90918e933cda95fb0dd38d9aa6ba7`
and a matching 21,193-file manifest. The seven-stage installation and
distribution wrapper passed. The first GUI run on `0.1.0-k8.1` returned both
proposals at v1 without writing knowledge. The reused embedded Pythonw searched
its own installation for the worker and exited with a module import error.
The corrected desktop launches the worker from the selected package and shows
a new revision only after one is published. Both attempts then succeeded when
retried through the installed bridge on a copy of the failed instance data.

The Explorer confirmed both GUI retest paths. SQLite readback showed that
the old approval wrote nothing, a real Keeper child reviewed against current
knowledge, and explicit approval of proposal v2 advanced the target to v3
while preserving the manual edit. A separate adjustment kept one of two
changes pending, preserved the feedback in the original task's Keeper child,
and wrote no knowledge. The desktop exited with code 0 and left no instance
processes. Installed checks with IANA source snapshots covered concurrent
edits, stale approvals, repeated operations and cancellation. The Windows
suite passed 1,671 tests with 15 skips and two dependency warnings. Both
renderer regression tests passed. [K8 acceptance evidence](https://github.com/Moke110/horizon/issues/212)

## K9 Keeper merges, opposing evidence and group undo — 2026-11-23

The Windows x64 candidate `0.1.0-k9.1` built twice from `d6df854` with ZIP
SHA-256 `b07ae675206ff0e71885120f37113ea4f30e96167d9c211d70de1e64676e80cf`
and a matching 21,196-file manifest. The seven-stage installation and
distribution wrapper passed. The installed runtime used saved WHATWG and W3C
snapshots to verify exact duplicate supplementation, preservation of opposing
citations, and an explicit two-card merge with inbound relation changes. A
similar-name Card stayed independent. A failure on the second undo write left
the group unchanged. A later manual edit blocked undo, and repeating the same
operation returned its existing receipt.

The Explorer confirmed the GUI sequence. Three screenshots showed the merge,
the opposing sources and the independent approval and undo receipts. SQLite
readback found all four owners at versions 1, 2 and 3, with the old approval
preserved. The approved Theme relation kept the reviewed survivor at v1. The
undo pinned the restored donor at v3. A separate readback and undo using a
copy of the earlier K8.2 accepted data restored a v3 record to v4 while keeping
the manual body and the original approval. Explicit desktop exit returned 0
with no remaining instance processes. The Windows suite passed 1,695 tests
with 15 skips and two dependency warnings. All 12 renderer tests passed.
[K9 acceptance evidence](https://github.com/Moke110/horizon/issues/213)

Spec 3 closes the local knowledge and Keeper stage. The Windows evidence
uses the installed desktop and explicitly marked pre-Editor requests attached
to completed Agent tasks. The local workbench and knowledge changes require
no Feishu account. Physical Mac testing and the Mac test suite and handbook
are tracked in the final delivery phase. [Spec 3 evidence](https://github.com/Moke110/horizon/issues/183)

## Closed-spec source audit (#239)

A fresh worktree of `617a2b4` on Windows on 2026-11-23 contained the three completed numbered specifications (#181–183). GitHub recorded the superseded #120–127 as closed without implementation. The following index connects the approved ticket criteria and the historical live evidence above to the tracked source entry points. Paths in the last column are relative to the checkout.

| Spec and tickets | Behavior | Source entry points |
|---|---|---|
| #181 / #188 | Tray, exit, recoverable failure | `desktop/src/main.ts`, `agent/src/main.ts`, `hostrun/desktop_worker.py` |
| #189 | Concurrent schedules, offline catch-up and coverage | `hostrun/agent_scheduling.py` |
| #190 | Delivery receipts and unknown-result recovery | `hostrun/agent_delivery.py` |
| #191 | Integrated Agent behavior | `hostrun/agent_service.py`, `agent/src/main.ts` |
| #182 / #192 | Scope, exclusions and query budget | `hostrun/voyager_service.py` |
| #193, #194 | arXiv/Europe PMC and DOI discovery | `hostrun/voyager_sources.py`, `hostrun/voyager_doi_sources.py` |
| #195, #196 | Web budget and incremental subscriptions | `hostrun/voyager_tavily.py`, `hostrun/voyager_subscriptions.py` |
| #197 | Relevance, counterevidence and coverage | `hostrun/voyager_relevance.py` |
| #198, #199 | Text snapshots, PDF extraction and reader | `hostrun/voyager_materials.py`, `hostrun/pdf_worker.py`, `desktop/src/PdfReader.tsx` |
| #200, #201 | Web snapshots and versioned full text | `hostrun/voyager_web.py`, `hostrun/voyager_web_renderer.py`, `hostrun/voyager_fulltext.py` |
| #202, #203 | Waiting for full text, archive and reclamation | `hostrun/voyager_pending.py`, `hostrun/voyager_late_fulltext.py`, `hostrun/voyager_material_lifecycle.py` |
| #204 | Integrated discovery and child evidence | `hostrun/voyager_service.py`, `hostrun/voyager_child.py` |
| #183 / #205 | Frontier creation and real scope provider | `hostrun/frontier.py`, `hostrun/voyager_service.py` |
| #206, #207 | Manual cards, conditions and opposing evidence | `hostrun/knowledge_cards.py`, `hostrun/knowledge_themes.py` |
| #208, #209 | Workbench search, version history and undo | `hostrun/knowledge_workbench.py`, `hostrun/knowledge_history.py` |
| #210, #211 | Sourced proposals and atomic decisions | `hostrun/keeper.py`, `hostrun/keeper_decisions.py` |
| #212, #213 | Conflict revisions, merge and group undo | `hostrun/keeper_revisions.py`, `hostrun/keeper_merge.py`, `hostrun/keeper_group_undo.py` |

Built Agent from its lockfile with `npm ci` and `npm run build` in `agent/`. The packaged-code entry point `npm run check` reported horizon-pi 1.5.0. Built desktop renderer/main from its lockfile with lifecycle scripts disabled for dependency installation. The clean checkout ran 12 Keeper renderer tests and the Python Agent, Frontier, Knowledge, Keeper and Voyager test modules (352 passed, two skipped). The Python environment supplied dependencies only. This run covered source behavior. It did not exercise provider credentials, interactive desktop visuals, installation or release state.

All local Spec 2/3 ticket branch tips were ancestors of this checkout. The eight modified tracked files and untracked Voyager child module in the old #204 worktree matched Git blobs in ancestor `9cb5052` individually. The old #205 worktree had no tracked changes or extra implementation files under the Agent, desktop or host runtime source directories. No code transplant was required for these worktrees.

### Acceptance checklist lookup

Numbers below are the one-based checkbox positions under each original ticket’s Acceptance Criteria. Each row follows those positions from left to right. Named panels and readers are tracked under `desktop/src/`, Python modules under `hostrun/`. “Evidence” refers to the dated section above and the original ticket’s acceptance comments. For #189–190 and #192–213, item 6 is the behavioral verification record in that ticket and its matching `tests/test_*.py` suite. Item 7 is the ticket’s delivery record, the changed module contract in `contracts/`, and `README.md` / `README.zh-CN.md`. Package-specific items reference historical verification only.

| Ticket | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| #188 | Tray and exit: main.ts, desktop_worker.py | Retry presentation: app.tsx and agent/src/main.ts | Developer-machine evidence | — | — |
| #189 | SchedulePanel.tsx | agent_capacity.py | agent_scheduling.py serialization | agent_scheduling.py catch-up | tests/test_agent_scheduling.py |
| #190 | agent_delivery.py enqueue | agent_delivery.py unknown outcome | DeliveryPanel.tsx recovery | agent_delivery.py cancellation | tests/test_agent_delivery.py |
| #191 | AgentService and desktop_worker.py | Historical #131, #129, #130, #132 evidence | Package and Windows evidence in #191 | — | — |
| #192 | voyager_service.py planning | voyager_service.py budgets | voyager_service.py cursor | VoyagerPanel.tsx | tests/test_voyager_service.py |
| #193 | voyager_sources.py connectors | voyager_sources.py candidate normalization | voyager_sources.py rate control | voyager_service.py partial result | #193 live evidence and tests/test_voyager_sources.py |
| #194 | voyager_doi_sources.py discovery | voyager_doi_sources.py relation metadata | voyager_doi_sources.py quota | voyager_service.py candidate merge | #194 evidence and tests/test_voyager_doi_sources.py |
| #195 | voyager_tavily.py search | voyager_tavily.py budget | voyager_tavily.py metadata | VoyagerSourceSettings.tsx | #195 evidence and tests/test_voyager_tavily.py |
| #196 | voyager_subscriptions.py feed discovery | voyager_subscriptions.py column discovery | voyager_subscriptions.py incremental state | SubscriptionPanel.tsx | #196 evidence and tests/test_voyager_subscriptions.py |
| #197 | voyager_relevance.py selection | voyager_relevance.py counterevidence | voyager_service.py material identity | voyager_service.py empty selection | voyager_service.py partial coverage |
| #198 | voyager_materials.py import | voyager_materials.py snapshot | voyager_materials.py idempotency | MaterialsPanel.tsx | voyager_material_lifecycle.py |
| #199 | pdf_worker.py and PdfReader.tsx | tests/test_voyager_pdf.py page cases | pdf_worker.py extraction status | Historical package dependency evidence in #199 | #199 packaged PDF evidence |
| #200 | voyager_web.py static fetch | voyager_web_renderer.py rendering | voyager_materials.py snapshots | voyager_web.py restrictions | voyager_web_renderer.py child cleanup |
| #201 | voyager_fulltext.py retrieval | voyager_fulltext.py content checks | voyager_materials.py identity | voyager_service.py selection | #201 evidence and tests/test_voyager_fulltext.py |
| #202 | PendingMaterialActions.tsx | voyager_pending.py authorization | voyager_pending.py abandon | voyager_late_fulltext.py enqueue | voyager_late_fulltext.py task state |
| #203 | voyager_material_lifecycle.py archive | voyager_material_lifecycle.py reference policy | voyager_material_lifecycle.py reclaim | tests/test_voyager_archive.py | MaterialsPanel.tsx |
| #204 | VoyagerPanel.tsx and #204 source traces | MaterialsPanel.tsx and #204 material traces | desktop_worker.py and voyager_child.py | Historical independent-install evidence in #204 | VoyagerPanel.tsx scope |
| #205 | KnowledgePanel.tsx | frontier.py scope provider | tests/test_frontier.py versioned queries | frontier.py status transitions | KnowledgePanel.tsx edit |
| #206 | knowledge_cards.py versions | knowledge_cards.py source status | knowledge_cards.py confirmed knowledge | knowledge_cards.py edit guards | KnowledgeCardPanel.tsx |
| #207 | knowledge_themes.py conditions | knowledge_themes.py evidence direction | ThemePanel.tsx source opening | knowledge_themes.py reference validation | tests/test_knowledge_themes.py |
| #208 | knowledge_workbench.py normalized search | knowledge_workbench.py filters | knowledge_workbench.py state filters | KnowledgeWorkbench.tsx | #208 desktop evidence |
| #209 | knowledge_history.py audit | knowledge_history.py undo | KnowledgeWorkbench.tsx and #209 evidence | Historical upgrade evidence in #209 | #209 independent-home evidence |
| #210 | keeper.py request | keeper_worker.py | KeeperProposalPanel.tsx | tests/test_keeper.py request boundary | keeper.py pending state |
| #211 | keeper_decisions.py version binding | keeper_decisions.py transaction | keeper_decisions.py rejection | keeper_decisions.py suppression | tests/test_keeper_decisions.py |
| #212 | keeper_revisions.py stale version | KeeperProposalPanel.tsx | keeper_revisions.py adjustment | keeper_decisions.py decision guards | tests/test_keeper_revisions.py |
| #213 | keeper_merge.py | keeper_evidence_policy.py | keeper_group_undo.py | tests/test_keeper_group_undo.py | KeeperGroupUndoPanel.tsx and #213 desktop evidence |

## Development scratch relocation (#240)

On 2026-11-23 the maintainer checkout retained old test runs and staging archives in `tmp/legacy-240/` under their original basenames. Of 766 selected root entries, 493 moved completely and 273 old test directories encountered Windows access denials. Each of those 273 has both a root path and a destination; inspect both before further cleanup. Eight additional historical build/reproduction directories moved by atomic rename. Seventeen other pytest/process-test directories refused rename. No ownership, ACL or junction changes were made. Only the reproducible root CPython cache file for `common.py` was deleted.

The build-only dependency directories `cleanup-tool-inputs`, `v9-static-wheels` and `v9-browser-wheels` now live under `tmp/legacy-240/install/`. Historical path mentions in acceptance evidence describe where the original run occurred. Cleanup-tool assembly now stages its wheels in a unique directory under the checkout's `tmp/`. The General Software Development Workflow in Notion records this rule for relocatable development material; the saved rule was read back.

Before any further removal, review the remaining root test paths and `.pytest_cache/` with their Windows owner. Preserve registered Git worktrees and review detached source copies, older `.a*`/short-named directories, candidate/acceptance homes, `.horizon/`, the shortcut, archives, PDFs, and the runtime state directories with the maintainer. In `install/`, the remaining candidate builds can contain registrations, data homes and evidence. The `return/` and `win_test_2026-11-09/` folders may be user handoffs. The old paths and their contents are not evidence of permission to remove them.

A second, elevated-shell pass used only same-volume atomic directory renames with distinct destinations under `tmp/legacy-240/remainders/`. Two residual directories moved (`.tmp-p5-full-8906e39` and `.tmp-voyager-final-9b0a0c0`). Windows denied the remaining 288 attempts with HRESULT 0x80070005, including 271 partially relocated paths and 17 rename-only paths. Per-path outcomes are in that directory’s `outcomes.csv`. All ten registered worktrees still resolved to their own top level. The moved cleanup-tool inputs, original user-return directory and Windows test handoff remained accessible.

## Spec 4 desktop review (#243–245)

The maintainer verified the main conversation controls, session selection, hover and focus, normal and narrow layouts, options and tray menus. The final navigation shows the conversation title and tabs only within a selected conversation. The sidebar options menu opens to the upper right. Knowledge, themes, Voyager, schedules, Console, trace and model settings passed the requested visual checks. Remaining per-page keyboard traversal and narrow-width checks were waived by the maintainer.

The former PDF reader showed page one alongside a format error and lacked visible controls. The maintainer then requested an empty Materials section and confirmed it after rebuild. Issue #246 tracks the future reference manager and former reader observation. Stored materials were retained.

The maintainer verified Windows caption controls, drag, double-click, native snapping, tray restoration and the native file chooser before the global caption was separated from conversation navigation.
After separating the caption, the maintainer confirmed dragging the global bar. The final conversation navigation contains Chat and an empty Trace tab, verified after rebuild. Issue #247 tracks the Trace redesign. The maintainer confirmed that the global bar, native caption controls and sidebar share the same color and that the lower divider is absent.

## Editor single-source report (#214) — 2026-11-23

- Passed on Windows source commit `b985b0f`: the real Editor child used DeepSeek `deepseek-flash` and a captured [IANA Example Domains page](https://www.iana.org/help/example-domains) to save report `4c8123bc-4c54-4509-94cc-d80f52f6d154` v1. The source snapshot SHA-256 was `ba3e46bd30c2ab5d120ae677a4c455073f5e05491d3fb20cd8089103a49ec457`. The saved report contained 11 Chinese claims and the `editor-default` v1 preference provenance. Each of the 21 citations reopened its exact excerpt, and the full pinned text opened through the source-reading interface.
- The user confirmed the visible Electron reading flow in the isolated fixture. They opened the **Editor 引用验收** conversation and report **4c8123bc** v1, followed a citation, and opened the original snapshot. The live model generation evidence came from the desktop worker probe.
- The 81 focused Python checks passed, along with the Agent and Electron source builds and TypeScript checks. Long sources supply a located prefix with a 42 KB budget and a displayed coverage limitation. The full pinned snapshot remains available through paged reading.

## Editor question-led synthesis (#215) — 2026-11-24

- A live Windows Editor child used DeepSeek and two RFC Editor public captures. The RFC 2026 extract SHA-256 was `6078fa55c57045bed488fd8165e0c801434945d96004a8551430c9456115ac29`. The RFC 6410 extract SHA-256 was `e754729bc0882c1352687b2c27360c19957e5432a308414cc11365cf6d129ab9`.
- Compared three saved reports on the same question. The baseline `7c7de827` had no confirmed background. After accepting a sourced Knowledge Card, `40ad3b39` recorded the exact card version and omitted expanded background. Explicit expansion `326a043e` displayed the versioned card as known background. Across the three reports, all 44 citations reopened and matched the excerpts. The documents differ on the number of maturity levels because RFC 6410 updates RFC 2026. Each report disclosed the limits of its source prefixes.
- Passed 98 focused checks, the Agent and Electron source builds, and the desktop TypeScript check. Earlier provider truncation and wrong-locator responses produced no saved report. The passing rerun covered short output and uniquely matched excerpts within the original selected source. The synthesis source context has a 14 KB total budget across readable inputs. The user confirmed visible Electron reading of all three saved reports, the different maturity levels, the expanded known-background label and citation passage opening for both RFCs. Model generation was verified through the desktop worker probe.

- A follow-up review check passed for automatically surfacing a rate-limited retrieval source from selected material provenance and suppressing that retrieval's gaps in another task. The focused report, Voyager and desktop regression run passed 57 checks.

## Editor report feedback and revisions (#216)

Windows development-machine model check: configured DeepSeek Flash used the captured IANA Example Domains page. The follow-up rejected the transfer premise against the source and marked the alleged fee and future date as unsupported, proposing official sources for further retrieval. The same report ID retained its original v1 claims and rating, v2 had no inherited rating, and all 14 v2 citations reopened their exact excerpts. The model key was removed from the isolated test home.

Related source tests: 44 passed, including late full text, replay, rating withdrawal, stale feedback and report conflicts, old-version reads, private desktop worker, scheduling and process behavior. Agent and desktop builds and desktop typecheck passed. The user used the isolated Windows Electron shortcut and confirmed version-specific rating save, the independence of v2 feedback from v1, and rating withdrawal. This visible rating check used prepared reports. Model-driven rewrites were verified separately through the desktop worker.

Scheduled supplement check: DeepSeek Flash revised a stored summary from a supplied fixture PDF in the original plan's task. The plan queue completed only after v2 was stored under the original report ID. Both v2 citations reopened the PDF passage. The plan's coverage and scheduling state were unchanged. The PDF and catalog record were test fixtures; the model call and queue were real.

Integrated synthesis rewrite: DeepSeek Flash compared the two RFC Editor snapshots recorded above and corrected the three-to-two maturity-level change in report `90107b06` v2. The original question, selected material IDs, and v1 remained unchanged. All 19 v2 citations reopened the correct snapshot (5 from RFC 2026 and 14 from RFC 6410). The isolated model credentials were removed after the run.

After combining the final synthesis coverage fix with report versioning, 101 related Python checks passed. The Agent and Electron source builds and desktop TypeScript check also passed.

## Editor writing preferences (#217) — 2026-11-24

- A real DeepSeek Editor used the same IANA Example Domains snapshot for four saved reports. The default report `742b1463` contained 6 claims and 439 prose characters. After explicit adoption of the feedback suggestion, global concise `be68ed2d` contained 4 claims and 286 characters. Frontier detailed `ae35d1d5` contained 7 claims and 666 characters. Single-request concise and conclusion-first `96461778` contained 4 claims and 404 characters. All 41 cited passages reopened and matched their excerpts. The single-request choice left the Frontier preference intact, and the original report retained its default preference provenance.
- An earlier single-request model response with an invalid locator failed validation. The successful rerun instructed Editor to preserve coherent quotations even when shortening the report prose. The probe reused the configured credentials in memory, and the GUI fixture contains only the database and source snapshots.
- The 106 focused Python checks passed, along with the Agent and Electron builds and desktop TypeScript checks. A desktop fixture was prepared for candidate adoption and preference scope display. The maintainer removed manual acceptance from this delivery, so those interactions were not executed.

- Follow-up checks passed for an inherited Frontier rewrite followed by an explicit global rewrite, a stale scope reset preserving a concurrent preference, and task-scoped Agent handoff drafts carrying feedback text, citation paragraph and Frontier version. The 76 focused checks and desktop type check passed.

- Owner routing now presents authenticated drafts in the existing Voyager scope form and Knowledge Workbench, and opens the versioned Frontier record for Explorer review. The draft initiates no provider execution or knowledge mutation. Production Keeper proposal intake is outside this preference handoff.

## Production Editor and Keeper loop (#218) — 2026-11-24

- A real Windows Editor using DeepSeek captured the [IANA Example Domains page](https://www.iana.org/help/example-domains) with extracted SHA-256 `ba3e46bd30c2ab5d120ae677a4c455073f5e05491d3fb20cd8089103a49ec457`. Task `c69ae745` kept report `a5facfe8` across v1–v4. Five Keeper children in the same task recorded the embedded-model review path after deterministic evidence checks.
- Authenticated Explorer commands approved a proposed card, rejected another while leaving knowledge unchanged, and requested an adjustment that returned revision 2 to pending. The next Editor report v3 read approved card `97da6272` v1 and displayed it as confirmed background. A v4 proposal to update that card encountered an independently saved alias edit. The stale approval applied zero changes. The real Keeper rechecked the conflict, and a new explicit approval advanced the card to v3 while retaining the manual alias.
- Source builds and TypeScript checks passed. The 77-check Editor, desktop and Keeper run passed, and separate production authority and Frontier confirmation checks passed. Scope and preference changes remain with their owning workflows. Tests used authenticated APIs and persisted state reads. The live probe did not use Computer Use.

- Review recovery passed 40 focused checks, including terminal child replay before the request receipt, idempotent explicit retry and production-only startup selection. A real revision cancelled before dispatch stayed recoverable; an authenticated explicit retry used model child `43acbc51` and published proposal revision 2. It did not apply the proposed change.


## Installed Windows Editor distribution (#219)

- On Windows 10 build 19045 x64, current-source version `0.1.0-editor.219.1` built twice from `08d2b43`. Both 21,207-file packages passed artifact verification and matched byte for byte. ZIP SHA-256 `b8aa9fefcbf84d01e93b73bf45371c9878e8532c34551bf16d3f4689511ecc67`. Manifest SHA-256 `b0c11dceb6964000c66a2306def9f154d0d405db67b889754e650211906aad54`.
- The package pinned Python 3.13.7, Node 24.16.0, Electron 45.2.3, Pi 1.5.0 and Playwright 1.65.2 with Chromium 159.0.8154.6 revision 1255. Packaging now verifies and includes Pi's [upstream MIT notice](https://github.com/earendil-works/pi/blob/v1.5.0/LICENSE), SHA-256 `0457f5bcec3b3b211605dfb5d1a49042fd638f3686a410fe099c24a25af13c48`. Nine runtime inventory and installer smoke tests passed. Compared with the earlier business verification artifact from `8247e8d`, the final manifest has exactly three differing payload paths, the build inventory module, the component inventory, and the new notice. All application and bundled runtime paths are byte-identical.
- The supported developer installation passed package install, verification, console preparation, bundled wrapper startup, post-wrapper verification and report under a minimum System32/SystemRoot PATH. The licensed package installed into a separate code directory and reused the original isolated data home. On two real launches, the packaged Python owner and Electron established their local bridge and neither had an attached console. Each captured four descendants. The registered Job owner and all captured descendants exited in 181 ms and 178 ms. The original SQLite FileID and seeded task survived both restarts and the change of code directory.

- Machine-observed production Electron sent its authenticated React readiness event after the renderer's startup path created the tray and menu and loaded the window. This is process and protocol evidence, not an observation of the tray's visual placement or a physical tray gesture. The workflow used no configured Feishu delivery.
- Live arXiv discovery returned eight candidates, recorded a one-query budget stop with one coverage gap and acquired a real source snapshot. Two Editor attempts on that source correctly required recovery rather than persisting unsupported excerpts. The same installed application used an independently captured IANA Example Domains source for a production report and exact citation readback, v1 score 4, rewrite v2, real Keeper approval and v3 with one known claim tied to the approved card. A subsequent real arXiv lookup carried the saved Frontier and returned eight candidates. A planned Voyager request cancelled at zero queries. A real due schedule launched and was paused. These checks do not assert a change in candidate ranking or that the scheduled report finished.
- The licensed application reopened the same business home and verified task `67a6938c`, report `14b5bb8b` v1–v3 with v1 score 4, approved proposal `810a7a57`, original arXiv request `9472793d` and one schedule, with delivery still disabled. The first full live run used the prior package with identical product files, including the normal Electron renderer and authenticated backend. A follow-up on the licensed application completed the direct arXiv discovery-to-report transition. The two real discovery requests `9472793d` and `afb484ed` supplied two acquired PDF snapshots, `d32dd6c2` and `1ca1896a`. The real Editor saved synthesis `141e0c11` v1 with three claims and two citations, one from each snapshot, and both citations reopened the exact page extract. The snapshot SHA-256 values were `fa2a3812f0067b3c2718e052b289ec37f6943aa5d74551c04e50dbcbf0f901e3` and `5b0670f9f1aac631f93e118c2b33feced9d002c5ebf3ee2a31570f4a2f1931fb`. The same academic report retained v1 score 4, was rewritten to v2, and produced an approved proposal `0f3fe9df` through real Keeper child `e1b14d9e`. Its v3 contained an existing-knowledge claim tied to the newly approved card `e95541a9`. A final licensed restart reopened the same task, both report identities with v1–v3 and exact v1 score 4, both approved proposals, original discovery receipts and the persisted paused schedule. Delivery remained disabled and isolated model configuration was absent. The earlier single-PDF responses that failed excerpt validation remain recorded as failed attempts.

- An additional licensed-package pause and continuation check completed the same live turn `fcf0c575` across two attempts. The durable turn moved from paused v2 to completed v4 with the same task, session, input and prompt hash. Closing the relay after the pause produced WinError 10053 after the pause was already durable. The resumed answer covered the requested subject but did not include the probe's optional synthetic sentinel. The successful continuation assertion covers the preserved turn and its state transition.

## Optional Feishu CLI setup (#220)

- Windows x64 development verification of `14c5930` started with a new isolated data home and an empty tool PATH. The setup service fetched the fixed official npm package and the pinned release archive and verified both before publication. The ZIP SHA-256 was `1b43cb63ff533ee067db45d93a862074d147df5a0d05f95c2d2a7c70c3f97375`. It used Node 24.16.0 from the #219 packaged runtime. The CLI reported 1.0.99. No existing CLI or credential directory was used.
- Windows process-handle checks confirmed the Node and lark-cli processes were members of the original Horizon Job. Windows also associated console-host processes with the same Job. An operating-system visibility check observed zero visible child windows. The standard desktop-process tests passed.
- The official CLI generated a PNG for the developer console URL. A non-secret fixture exercised current-user DPAPI storage and the official CLI bot-only credential projection through a dry run. The stored bytes and public status omitted the fixture secret. This did not verify a real tenant identity, permission grant, message subscription, card callback or private-chat binding.
- The 48 focused Python checks, Agent and desktop builds, and desktop TypeScript check passed. Bridge tests confirmed the sanitized setup state and validation errors. Manual acceptance was removed from this delivery scope.

The setup review follow-up distinguished file integrity from the current launch check. Windows native checks refused writes and renames to the pinned Node verifier and the staged CLI during their launch boundary. A simulated pointer publication interruption preserved the previous selected bytes and a subsequent retry installed the verified generation. The official-assets retest with the final manifest and handle checks used a new data home and completed in 1.42 seconds. It verified the packaged Node and CLI Job memberships, zero visible child windows, DPAPI and QR output with the same non-secret fixture.

The final native-path review verified no-follow directory and file creation, competing installation refusal, an unchanged external hard-linked lock sentinel, and failed attempts to rename the owned root or generation during staged file writes. The launch recheck and pointer interruption cases continued to pass. The source tests passed for the adapter, desktop bridge, and Job, with native shared-lease regressions rerun in the Windows user context. A fresh official-assets probe completed in 1.49 seconds and confirmed CLI 1.0.99, protected fixture credentials, QR output, original Job membership, and zero visible child windows.

## Library and Librarian desktop acceptance (#259)

- Windows Electron with isolated data verified native window controls, collapsible navigation, resizable details, and opening HTML, PDF, and saved reports. The migration retained legacy terms and materials, cleared temporary propositions, and allowed the first Hpedia question to be confirmed from an empty view. Bulletin Board links appeared and disappeared with term and question convergence, and opened the original records.
- The actual Pi Agent and desktop both confirmed writes in their originating interface with a deterministic local model. Verification covered confirmation buttons, durable receipts, the shared Editor/GUI lock, and releasing it when approval failed because source evidence was removed. Automated checks exercised the 72-hour deadline and repeated decisions.
- Windows Voyager received a live arXiv response and persisted its history before a deliberate stop. An isolated provider fixture covered full two-phase pagination. The desktop displayed two linked Archive sources, opened the associated PDF, retained the Frontier after deleting the final progress, and removed only the Agent-created test progress during a confirmed cleanup.
- The integrated Windows suite passed 1,770 checks across the full run and a separate short-path packaging rerun, with 15 skips. Desktop typecheck and build, and the Agent build and runtime check, passed.

The [Spec 8 issue](https://github.com/Moke110/horizon/issues/259) links the individual acceptance records.

## Term editing and shared desktop controls (#260)

- The renderer audit found the fixed input, select, checkbox, file input, disclosure and table markup in `desktop/src/gui/elements`. Both PDF chooser entry points use the shared file row and retain native Electron selection and import. The Windows smoke failed on the old PDF picker UI and passed after migration, including the selected basename and the unchanged PDF bytes sent through the bridge.
- The Windows smoke ran the built renderer in an actual BrowserWindow using the installed Electron runtime, an isolated profile and `--disable-gpu`. It exercised the six-line definition input, the three Term lists, draft and cancellation rules, keyboard and mouse, Library navigation and review, file controls, workzone resizing, native caption overlay, PDF canvas, saved HTML and report controls. The smoke uses local fixture responses for the desktop bridge and a deterministic PDF chooser return value. The operating system's chooser dialog and unrelated external services were outside that check.
- The complete Windows Python suite passed 1,770 tests with 15 skips. Desktop TypeScript checking, the desktop and Agent builds, and 12 Keeper renderer tests also passed. The Term tests cover reading records created with the retired field, alias search, and preserving the existing update, history and Librarian rules.

## Encyclopedia and whiteboard acceptance — 2026-11-26

Windows Electron checks on the integrated desktop verified question and term browsing, frontier tracking and resolution, cross-type creation, filter restoration, card status indicators and navigation from whiteboard links. Creation checks used isolated data and the Python librarian to confirm writes and read back saved entries. The card indicator checks verified computed colors, hover text and accessible descriptions. [Creation evidence](https://github.com/Moke110/horizon/issues/270#issuecomment-7186616887) · [Filter and indicator evidence](https://github.com/Moke110/horizon/issues/271#issuecomment-7186618521)

The integrated whiteboard and frontier service checks passed (7 tests), alongside desktop type checking, build and Electron smoke. Synthesis tests verified citation eligibility for tracked valid terms and exclusion of questionable terms and terms with inadequate sources. [Whiteboard evidence](https://github.com/Moke110/horizon/issues/272#issuecomment-7186833573) · [Synthesis evidence](https://github.com/Moke110/horizon/issues/273#issuecomment-7186134686)

## Hpedia ID creation and lookup — 2026-11-27 (#275)

In an isolated Windows workspace, the Librarian confirmed one term, question and frontier. A fresh Electron desktop opened each persisted entry through the Hpedia search field using its full ID, uppercase ID and hyphenated UUID. All nine detail views copied the expected canonical ID to the Windows clipboard.

## Legacy Hpedia reference review — 2026-11-27 (#276)

A real Windows Electron session opened a migrated workspace containing a question that referred to two same-name terms. The review showed both definitions and IDs. Deferring collapsed the card. Reopening it and selecting a candidate resolved the review and retained the question in Hpedia.

## Cross-workspace Hpedia transfer (#277)

An isolated Windows Electron desktop imported a JSON file from a second workspace. Its confirmation displayed the local and incoming titles for the same ID plus an independent entry. Selecting the incoming version and confirming persisted both original identities. The desktop exported a JSON file with both verified titles and IDs. The probe supplied the file input and save-dialog destination; both data paths used the actual Librarian and SQLite store.

## Deleted Hpedia IDs and restoration (#278)

In an isolated Windows Electron session, the desktop deleted a term, question and frontier from their detail panels through three Librarian confirmations. Searching each full ID displayed “条目已删除”. An import of the prior export displayed three unchecked “恢复此条目” choices. Each ID still showed the deletion notice while the review was pending. Selecting all three and confirming restored the entries. Searching each original ID opened its detail panel again.

## Integrated Hpedia acceptance — 2026-11-27 (#274)

The full Windows Python suite at `9123b86` passed 1,774 tests, skipped 15 and reported two dependency warnings. Desktop type checking and the renderer build passed.

In the Windows Electron desktop, opening a deleted term from a question showed its original ID and deletion notice. Export identified a question with an unresolved legacy reference and listed its ID among the exclusions in the saved JSON. Import identified an unavailable material citation, and confirming the batch added only the independent entry to SQLite. The probe supplied the file input and save destination.

## Spec 12 Retriever — 2026-11-27

The active catalog contains 14 source cards and per-source Agent tools. The approved scope excludes SearXNG. Existing local configuration and historical Voyager records remain readable. [Provider inventory](https://github.com/Moke110/horizon/issues/281#issuecomment-7213957833) · [Final web-source scope](https://github.com/Moke110/horizon/issues/285)

| Source | Live retrieval evidence |
| --- | --- |
| OpenAlex | Five results from an embedded Agent search for spectral graph theory, including work W1578099820. [Evidence](https://github.com/Moke110/horizon/issues/280#issuecomment-7214433595) |
| arXiv | Five from the official API through the worker, including 2611.34929v1. [Evidence](https://github.com/Moke110/horizon/issues/284#issuecomment-7214848819) |
| Crossref | Five, including DOI 10.36227/techrxiv.174889082.28798268/v2. [Evidence](https://github.com/Moke110/horizon/issues/284#issuecomment-7214848819) |
| Europe PMC | Five, including MED:43008770. [Evidence](https://github.com/Moke110/horizon/issues/284#issuecomment-7214848819) |
| PubMed | Five citation records, including PMID 43098893. [Evidence](https://github.com/Moke110/horizon/issues/284#issuecomment-7214848819) |
| PubMed Central | Five full-text archive records, including PMC13811541. [Evidence](https://github.com/Moke110/horizon/issues/284#issuecomment-7214848819) |
| Semantic Scholar | Five works from both the card test and embedded Agent after a rate-limited first attempt. [Evidence](https://github.com/Moke110/horizon/issues/284#issuecomment-7216327057) |
| SerpApi Google Scholar | Five traceable results through the embedded Agent with the shared key. [Evidence](https://github.com/Moke110/horizon/issues/284#issuecomment-7216128792) |
| Tavily | Five from the card test and five traceable links for SQLite write ahead logging through the embedded Agent after the free budget was confirmed. [Evidence](https://github.com/Moke110/horizon/issues/285#issuecomment-7216304681) |
| Brave Search | Five traceable web results. [Evidence](https://github.com/Moke110/horizon/issues/285#issuecomment-7216129629) |
| Exa | Five traceable web results. [Evidence](https://github.com/Moke110/horizon/issues/285#issuecomment-7216129629) |
| SerpApi Google | Five traceable web results. [Evidence](https://github.com/Moke110/horizon/issues/285#issuecomment-7216129629) |
| SerpApi DuckDuckGo | Five traceable web results. [Evidence](https://github.com/Moke110/horizon/issues/285#issuecomment-7216129629) |
| SerpApi Bing | Five on an isolated retry. The other sources completed during the earlier mixed run in which Bing timed out. [Evidence](https://github.com/Moke110/horizon/issues/285#issuecomment-7216129629) |

The live embedded model used OpenAlex through both manual and scheduled entry points and revised its query after each first result set. Controlled providers exercised selection defaults, explicit disabled-source selection, sources without credentials, and continuation after partial failure through those same entry points. An isolated Electron check used the production renderer, authenticated persisted-retrieval view and actual Pi and DesktopWorker with controlled localhost model responses and a fixture bridge. Launching from a Frontier showed five live arXiv results without creating a plan. The desktop opened a prior persisted plan and displayed its Frontier association, saved scope and source reference. [Manual and scheduled searches](https://github.com/Moke110/horizon/issues/283#issuecomment-7214685500) · [Frontier and history checks](https://github.com/Moke110/horizon/issues/286#issuecomment-7216153339)

Automated checks covered all-source refresh including disabled sources, first successful enablement, persistence of manual choices after refresh and restart, removal from the catalog, and single-source failure. A controlled renderer check confirmed scroll retention on a regular refresh and a return to the top when a source was added. The integrated suite recorded 1,801 passes and 15 skips at `545cd1c`, followed by 130 focused passes at `75e8d57` and 34 focused passes on the SearXNG removal branch. [Refresh evidence](https://github.com/Moke110/horizon/issues/282#issuecomment-7214644135)

Spec 12 acceptance covers Horizon’s embedded Pi runtime. The Explorer removed the external host requirement from the acceptance scope.

At `745498f`, the desktop type check and build passed. An isolated run through the checkout’s `Horizon.cmd` started the Python desktop owner and an Electron main window. The test used a temporary data home and left the live profile and source switches untouched.

## Spec 13 Archive and immutable reports — 2026-11-28

The production Windows Electron desktop, embedded Pi Agent, and Librarian ran against isolated data with deterministic localhost model responses. The desktop confirmed writes, shut down, and reopened the same originals and entries. [Spec 13](https://github.com/Moke110/horizon/issues/288)

- The Agent downloaded public IANA HTML and rejected attempts to register zero or multiple originals. Two deliberate registrations of identical bytes received distinct IDs. An offline import kept its existing ID and SHA-256, and the desktop restored access when the matching file was supplied. [Registration](https://github.com/Moke110/horizon/issues/289#issuecomment-7221521968) · [Offline restoration](https://github.com/Moke110/horizon/issues/290#issuecomment-7221866708)
- Completed reports opened with their original HTML and SHA-256. Stopping a turn before publication left no report entry. Offline import preserved the ordered missing, present, missing document references. A reliability reassessment left the report bytes and coverage intact. [Publication](https://github.com/Moke110/horizon/issues/291#issuecomment-7221954244) · [Offline import](https://github.com/Moke110/horizon/issues/292#issuecomment-7222246917) · [Reliability](https://github.com/Moke110/horizon/issues/293#issuecomment-7222685922)
- A Frontier progress entry opened both Archive originals by ID. Deleting the progress left both originals accessible. Failed replacement left the old report readable. Successful replacement created a new ID and left a deletion notice at the old reference. [Frontier references](https://github.com/Moke110/horizon/issues/294#issuecomment-7222358129) · [Replacement](https://github.com/Moke110/horizon/issues/295#issuecomment-7222797144)

The scheduled late-full-text check seeded a PDF and confirmed registration in Archive without creating legacy Editor rows. Review regressions covered the replacement journal, offline import, cleanup, and Archive ownership. A forced operating-system termination can leave a hidden `.pending-*` staging file without registering a partial report.

The reviewed integration at `cbf3d0a` passed 1,786 Windows Python tests with 15 skips and two pre-existing warnings. Desktop type checking and build passed, along with the embedded Agent build and runtime check.

## Role assignments in Electron — 2026-11-29

Accepted [Ticket 14-1](https://github.com/Moke110/horizon/issues/297) on candidate `0b20ddb` using Electron and the configured DeepSeek Flash model. Task `2019302d-b68f-45d5-9a5c-44ad23a727fd` dispatched two Retriever sessions for `ORBIT297`. Events 22 and 24 started the assignments. Events 26 and 27 recorded the second and first returns respectively. Both receipts preserved the ordered material-list and evidence-gap instances belonging to their own assignment (SECOND297 and FIRST297). Event 28 committed the parent turn.

The Pi integration checks also exercised text-only completion, refusal of text when a typed return was required, restricted child tools, and forwarding whole instances and nested values with the original ID order.

## Role access to the library and cache — 2026-11-29

[Ticket 14-2](https://github.com/Moke110/horizon/issues/298) passed on Windows Electron with an isolated database, synthetic records and a loopback model. The renderer completed the parent turn. Pi child session `0ffc896a-da51-457e-9672-09634fcab827` recorded eight tool results. The Writer read the tracked encyclopedia term from the board, wrote and read a draft, received `role_forbidden` on a writing-reference mutation, cleared the cache, received `cache_unavailable` on the expired reference, and reopened the registered document and report.

Service checks exercised all six roles, rejected role impersonation, checked invalid Librarian inputs and verified successful Librarian writes to each library module. Replaying an acknowledged cache clear preserved later artifacts.

## Trusted information sources, 2026-11-29

The candidate Electron Retriever panel saved a synthetic Brave API key and granted trust in an isolated Windows desktop profile. After exit the trust setting persisted and exactly one profile file contained the key. A real Pi runtime exercised manual and scheduled desktop-owner turns with a scripted model and provider. Model requests, tool replies and failure messages excluded the synthetic source key. Downloaded originals returned readable temporary cache references. The same retrieval reported an unavailable original, an empty query and a failed source separately. The Retriever probe left source selection unchanged. The final cross-module live-source run is tracked in #306.

## Scheduled main-agent sessions — 2026-11-29

[Ticket 14-4](https://github.com/Moke110/horizon/issues/300) passed in Windows Electron with an isolated database and a loopback model. The GUI created schedule `aab69786-d5c2-489f-b7a3-7e09cf992136`. Its first session `d79c0f50-bf50-50d4-b6b4-135c9bcd9460` edited the task. Six seconds later, session `5b190090-7f02-54fc-b5e0-7d89bc881bc7` received the updated prompt and paused the schedule. Both turns completed without a chat submission or child-agent start. The renderer displayed the paused state. Service tests checked main-only maintenance, simultaneous sessions up to the configured limit and versioned edits.

## Independent writing references, 2026-11-29

An isolated Windows Electron session used the embedded Pi runtime with a scripted model. Librarian saved a writing example and a length preference. After modifying the Archive original and clearing the task cache, Writer and Reviewer each listed the same example ID and preference and opened the original example text. The renderer finished the task and all three child sessions succeeded. Desktop-owner tests also verified registration replay after cache cleanup and rejected a reference ID used as report coverage.

## Published report reconciliation — 2026-11-29

[Ticket 14-8](https://github.com/Moke110/horizon/issues/304) passed in Windows Electron with an isolated workspace and a loopback model. Publishing two synthetic reports created no Agent task. Desktop task `31592017-0386-4c8d-9061-af6f825ce245` explicitly dispatched both comparisons. Child `ee738bd2-c176-4a55-b82e-7eaa430ab728` returned a question and a frontier, each with its ID, original quotation and finding. Child `900fcd50-7d71-44ca-b423-c38bc2c370e6` returned `no_match` and an empty list for the unrelated report. The renderer completed the parent turn. Reopening the encyclopedia records confirmed their contents and versions matched the pre-run snapshots.

## Per-article drafting — 2026-11-29

[Ticket 14-6](https://github.com/Moke110/horizon/issues/302) passed in Windows Electron with the embedded Pi and an isolated loopback model. Task `14817431-038e-48be-ace6-011472ad23c0` returned two selections with distinct topics, reasons and summaries, sharing one original. The first Writer opened that original, the saved preference, a writing example and a prior published report. The independent Retriever was still awaiting a result when the Writer staged the HTML. Cache reference `cache:b33bb601b6854b429df0a16eaaafc79f` reopened with the expected content and the recorded coverage contained only the selected source. The other Writer returned an evidence gap to the main role. The library still contained only the original reference report.

## Spec 14 reviewed publication (#303)

On 2026-11-29, isolated Windows Electron task `43afe33f-3085-4e0b-a685-ba8cd7295668` ran the embedded Pi with a scripted loopback provider. Reviewer child `5d31b6d8-ee91-4d99-bc9a-35336df299db` returned quoted fact, wording and style findings, one explained term and a paired encyclopedia definition. Librarian requested registration with the successful review receipt. Explorer confirmed through the renderer and Archive wrote `r-b120fb796a395f3495162616ea023b08` with the reviewed HTML and its single covered document. Regression checks also cover importing an existing report and rejecting an unreviewed new draft.
## Voyager retirement, 2026-11-29

A previous checkout populated an isolated Windows workspace with an Archive original, an immutable report covering it, a Pedia entry and a private Voyager material. The new Electron application returned the same document, report, coverage and term IDs. It displayed the Retriever without legacy search navigation. A SQLite authorizer observed zero attempts to access any Voyager table during startup, rendering, scheduling and exit. Post-exit inspection found the private material still on disk and the registered original byte-for-byte intact.

## Spec 14 scheduled desktop research (#306)

On 2026-11-29, Windows Electron created an isolated scheduled task about JWST galaxy observations. Plan `d9a36e1e-3a2a-46f0-a860-45add8c7b19c` started task `9481dd52-0f43-5a3a-a2fa-ee2be31987d0` and turn `a7aeb6a4-fb82-5893-91de-163b34734f3a` with the configured model and embedded Pi. Crossref and arXiv returned six files. Four Crossref downloads failed and five downloaded files were off-topic. Retriever returned the file references and an evidence gap. A source-less search was rejected. After confirmation in Electron, Librarian registered the relevant original as `d-ca7520122ead57189479157e4aea2527`.

Editor split the source into two article assignments. Writer produced distinct 22,252- and 23,304-byte HTML originals; both covered the registered document. Reviewers issued 11 and 13 comments. Writers returned revisions of 19,408 and 16,541 bytes. Reopening the scheduled task retained the registered source, completed children and cached files. The navigation and the isolated database showed no Voyager entry or tables. The earlier retirement run above independently verifies preservation of pre-existing Archive and Pedia records, original bytes and private storage.

The acceptance harness used the product's configuration pipe with the configured provider and isolated the business data, sessions, source trust, cache and Archive. Windows regression at `5665f8f` passed 1,765 tests. The follow-up assignment validation at `22afa3b` passed 33 Python and three Node tests. [Live retrieval and initial drafts](https://github.com/Moke110/horizon/issues/306#issuecomment-7250907576)

The final live run used a fresh desktop with the fixes for bound output types at `df94e27` (36 Python and four Node tests). Plan `ef57a724-b86d-4a43-aca2-f9afb556e734` triggered task `031f3523-def6-590a-956a-554f4f5f3710`, turn `e42643b7-b582-515f-89a9-03a37a49ca01`. Retriever downloaded real arXiv sources. Electron confirmations registered two originals, then approved the two independently written and reviewed articles.

| Published report | Covered original | HTML bytes | SHA-256 prefix |
| --- | --- | ---: | --- |
| `r-355f693f4ec4571183b9de478fd23401` | `d-65e618f680455f089c9f27bba04d6729` | 280 | `81f7179bb1195e13` |
| `r-045ad0960bdd5495b495cb1811cdb4b7` | `d-b183699499f351838e040d6065548f04` | 310 | `2f3561e443e9582a` |

After the task completed, both Archive originals were byte-identical to the files referenced by the Writer and Reviewer. An independent check also verified each full digest and covered document ID. Assigned Librarian child `bf68684a-ca97-4589-b12a-6f1223b8290c` reconciled the second published report against the empty fixture Hpedia and returned `no_match` with zero matches. Scheduled coverage advanced. [Final live audit](https://github.com/Moke110/horizon/issues/306#issuecomment-7251288260)

## Source checkout and desktop startup (#315)

On 2026-11-29 a separate Windows desktop clone at 6d648ab created a new CPython 3.13 virtual environment with uv, installed requirements.txt, and ran npm ci and build in both harness/base and electron. Electron used a local copy of its official ZIP verified against the package SHA-256. Horizon.cmd opened the real desktop with isolated data. Windows UI Automation opened the Library and found the sources, document registration and reports sections. The desktop exited through its own menu. The full Windows regression had 1115 passes, 5 skips and 3 warnings. On this host, nested temporary worktrees built successfully but their newly created interpreters failed to start the renderer. The separate desktop clone used its own interpreter successfully.

## Spec 15 local deployment cleanup and workspace continuity

On 2026-11-29, ticket #316 inventoried historical install staging, candidate packages, acceptance workspaces, external deployment copies and untracked checkout entries. Removed three verified A4 helper/runtime test roots, seven individual archive/checksum files and two superseded build trees. The next fixed inventory removed 67 empty release staging directories, five cleanup-tool packages and two lifecycle evidence directories. The final 59 entries comprised 15 generated ZIPs with their 15 digest files, 12 expanded distributions, 13 single-ZIP staging directories and four isolated GUI acceptance-log directories. Verified every expanded distribution file against its release SHA-256 and checked every approved deletion for absence.

Retained live data, original PDFs, credentials and runtime dependencies. Mixed deployment copies with extra configuration, data or archives, active locks, unreadable paths, Git worktrees and unclassified local artifacts remain in place. The local inventory records their classifications. The integrated GUI reopened the existing task history and Library. A separate GUI opened a previously registered report, its covered original and a Pedia term with their existing permanent IDs under #310.

## Spec 15 source checkout and research workflow (#307, #317)

On 2026-11-29, a manually submitted Windows Electron task used the configured Pi and explicitly selected OpenAlex to research surface passivation in perovskite solar cells. Retriever returned readable originals and evidence gaps, including duplicate results and subscription previews. Editor selected one article. Writer and Reviewer revised the report against the visible abstract and figure captions. Librarian proposed the reviewed source bytes and the report in separate confirmation cards. Both were confirmed in the isolated GUI. The subscription preview limits the report to abstract-level numerical claims.

| Archived item | Permanent ID | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| Publisher HTML original | `d-4b75eff43c2c5b51b5feea7f406164ca` | 346,470 | `4d5fac17be6b91f766692db01fd28ffe6d57cdecc945e64448cdf1ad1e2d9643` |
| Reviewed HTML report | `r-f9a7e3a5755f5de29bc62061842e706d` | 9,108 | `c325e51498d13f73845f986e04e60c2479fbb7e50df8aefc0e8303b97921c8de` |

The registered report covers exactly the original above. Reviewer receipt `913930f8-f620-4c40-8764-20c3cc72fc41` pins both byte sequences. Reopening the isolated workspace through Horizon.cmd showed the report body and publisher page in the Library. One launch displayed a blank window. A subsequent standard launch recovered the same records. The earlier failed registration exposed an unnormalized default Archive path and prompted the launcher fix. Librarian now receives explicit instructions to register the reviewed task-cache bytes, since the publisher returned different HTML on a second download. OpenAlex trust and selection were restored and the temporary model and source credentials removed. A check of 18 task, session and diagnostic files found zero credential matches.

A separate due-time run in this workspace created one main turn and one successful Retriever child for the same question, with one trigger and one binding. The test timer was paused. The primary workspace also restarted before a persisted timer came due, and its single main turn and Retriever child completed. Earlier continuity checks reopened the pre-change Frontier, progress, document and report IDs and verified original bytes and coverage after clearing task cache. [Timer restart](https://github.com/Moke110/horizon/issues/313#issuecomment-7253135112)

The retirement audit reviewed 487 tracked paths, six runtime roles, their tool permissions, documentation links, retired product names and deployment references. The approved cleanup preserved mixed or unreadable untracked directories. Windows regression at 9ee09a2 passed 1,113 Python tests with five skips and two warnings. Four Node tests, Pi build and runtime check, Electron typecheck, build and smoke also passed. [Retirement audit](https://github.com/Moke110/horizon/issues/317#issuecomment-7253331200) · [Windows regression](https://github.com/Moke110/horizon/issues/317#issuecomment-7253375525)

## Desktop appearance — 2026-11-29 (#319)

On Windows, the installed Horizon Electron runtime ran the worktree's built app with an isolated smoke profile. Three launches covered a new profile (system), a saved dark selection and a saved light selection. The smoke checked the native window background, renderer background, appearance choices, retained session search and Esc focus return, followed by the existing navigation and PDF checks. The appearance control is reachable via navigation → options → appearance → mode. Typecheck and build passed.

The Explorer confirmed the cold-start first frame and caption symbols and the live Windows appearance change in system and fixed modes.

After the palette revision, a Windows Electron regression first reproduced the incorrect dark canvas and the history/composer fill mismatch. The passing run verified the revised canvas, two distinct control fills, suggestion and placeholder text in both themes using computed colors on the visible controls. The window, navigation and PDF checks also passed.

## Encyclopedia and bulletin disclosure — 2026-11-29 (#320)

The Windows Electron smoke exercised an isolated fixture profile in explicit light and dark modes and at 920 × 760. The encyclopedia list shows text validity for questions and terms; tracked entries additionally show a bookmark and tracking text. Frontiers omit validity. The run checked filtering, keyboard focus, linked articles, all three bulletin detail paths, and actual search, draft-field and option colors in both themes.

From navigation (1), the encyclopedia list (2) opens a term draft (3). Source, alias or related-term actions open their editors directly (4). Existing/new selection, fields and save/cancel share that editor. The smoke exercised missing material, empty deletion, alias Enter/Esc, draft retention and confirmation from the detail. Creation buttons share the list level. Question editing has a direct list action; frontier progress fields share the frontier detail. Import/export and import confirmation were exercised through the Windows renderer and file transport with fixture data and an isolated save destination. The smoke uses a fixture Librarian response for confirmations.

### Library and reader appearance (#321)

The installed Windows Electron runtime ran the ticket build in isolated light and dark profiles. Each run registered a PDF through the picker, rendered a PDF page and formatted HTML, opened a historical report, resized the details pane and closed it. A regression first reproduced keyboard focus loss after closing the PDF and the dark file-picker fill in light mode. Both runs checked the computed picker fill and returned focus to the original PDF launcher. Typecheck and build passed. A separate run of the existing alias picker intermittently timed out during consecutive launches; independent launches passed.

The source/document and report lists open their details at level three. Open document metadata at level four or open a report's covered document directly from its detail. File paths and hashes are in the metadata disclosure. With an isolated real desktop bridge and Librarian store, Windows Electron registered and confirmed a new document, reopened its original HTML, opened a stored report and followed its covered document to the original. Opening a source URL delivered its stored address to the Electron external-browser handoff. The acceptance driver selected the fixture file and captured the outgoing URL. All 35 archive/source/report tests passed.

### Retriever and automatic tasks (#322)

In independent light and dark Windows sessions at 860 × 720, the installed Electron runtime used an isolated real desktop bridge. Retriever → source card → configuration exposed the credential field and Tavily budget together. The run saved a disposable credential and budget, observed the saved state and removed the credential. Automatic tasks → new or edit → fields exposed name, task, first time and interval together. The run created a plan, edited its title, returned to the list, changed both execution limits under the single limits disclosure and reopened the module to verify persistence. These paths have at most three levels, including navigation. The Electron regression also checks Escape returns keyboard focus to the new-plan button. Typecheck, build, desktop smoke and 27 Retriever and scheduler regression tests passed.

## Conversation and desktop options — 2026-11-29 (#323)

On the real Windows desktop bridge with isolated data, light and dark 960 × 760 windows retained an unsent message while model settings were opened and cancelled, returned focus to Options, showed the current session trace, displayed the Feishu adapter and retrieved the empty cleanup preview. The real-host check reproduced the wrong Feishu credential input color before the fix and verified both palettes afterwards. It used no external account credentials or deliveries. The Electron smoke additionally exercised history, feedback, file pickers and the native caption. The build checks desktop source for literal colors and color mixing; the palette supplies native and renderer colors.

## Integrated desktop appearance and disclosure (#324)

The installed Windows Electron binary loaded the integrated source build with isolated profiles and real desktop bridge data. The 960 × 760 audit ran in both themes across conversation, library, encyclopedia, board, Retriever, automatic tasks, collapsed navigation, Options, appearance, model settings, Feishu and cleanup. For each visible application control, the audit inspected computed foreground, background and visible top-border colors against the active palette. The Chromium accessibility tree exposed names for every visible button, textbox, combobox, checkbox, slider and disclosure in those snapshots. File content, PDF canvas pixels and Windows-owned dialogs were outside the palette check. Keyboard focus and tracking were simultaneously identifiable in the encyclopedia smoke. The earlier Windows first-frame, caption and live system-change observations are recorded under #319.

| Entry from navigation (level 1) | Deepest direct route checked | Evidence |
|---|---|---|
| Library | Library list (2), document/report/material (3), metadata, covered document or permanent-deletion impact/confirmation (4) | Real registration, Librarian confirmation, stored HTML, report-to-original and URL handoff; PDF, extraction anchor, archive filter, resize and focus return in Electron. The active/archived filter switches peer lists. |
| Encyclopedia and board | Result list (2), term or question draft/frontier detail (3), source/alias/relation editor or confirmation (4) | Electron draft save/cancel, Enter/Escape, missing source, question confirmation, track/validity text, imports/exports and board links. |
| Retriever | Source list (2), source configuration (3) | Real credential save/removal and Tavily budget in both themes. Connection controls, enable and trust share the card level. |
| Automatic tasks | Schedule list (2), create/edit form or limits (3) | Real schedule create/edit and persisted execution limits at 860 × 720. Escape returns to the launcher. |
| Conversation and trace | Conversation (2), historical reports (3), report and feedback fields (4) | Report preview, feedback form, draft retention, model cancellation and trace. The trace also exposes the report list expanded so citations and snapshots have a direct four-level route. |
| Knowledge and versions | Workbench results (2), row's version history (3), change details or undo preview/confirmation (4) | Direct history action on a result row. History, undo and authorization contracts covered by automated regressions. |
| Options and maintenance | Options (2), appearance/model/adapter/cleanup (3), setting or required confirmation (4) | Real model cancellation/focus restoration, Feishu credential colors and empty cleanup preview. Diagnostics and exit retain the host's existing operations. |

The integration pass reproduced light text on a cyan primary action in dark mode and a fifth disclosure before historical report feedback. The smoke now asserts dark primary labels in both themes, direct feedback fields and switching archived materials at the list level. Explicit light and dark Electron smoke passed, alongside the palette guard, TypeScript and build. The Python suite passed 1,114 tests with five skips and two warnings. A run concurrent with other window activity missed a native picker hover; separate full smoke runs passed in each theme. The checks used the accessibility API for screen-reader state; they did not exercise spoken output or send messages to external accounts.

Final review verification used the installed Electron runtime and isolated real bridge data. Clicking outside an alias editor or pressing Enter saved the draft, Escape preserved its previous value, and existing aliases, sources and relations could be removed directly. An invalid schedule date and a stale edit each kept the draft available; an accepted retry closed the editor. The Electron conflict regression, typecheck, build and 17 scheduler tests passed.

### Desktop controls ([#326](https://github.com/Moke110/horizon/issues/326)) — 2026-11-29

The Windows Electron renderer passed the desktop smoke at normal and narrow widths using isolated fixture data. Mouse and Tab input in light and dark themes verified the composer outline transfers to the model selector, and the related-term input draws its outline on the containing field. The encyclopedia type, status, tracking, search, submit and empty related-term controls each measured 36 CSS pixels. The search box and adjacent button had an 8-pixel gap. The navigation hover and selected fills matched in both themes. Eight screenshots of the conversation and encyclopedia and the measured colors and sizes are in the checkout's local `tmp/tests/s17-326/`.

### Library search and detail cards — 2026-11-29 ([#327](https://github.com/Moke110/horizon/issues/327))

The source-built Windows Electron app connected to the normal desktop bridge with an isolated Library containing a document and report both titled “Source” plus a legacy URL record. The default list showed exactly two cards. Filtering by type opened the document's HTML evidence and the report's distinct HTML original. With the report filter active, searching its title retained the report and an unmatched keyword showed the empty state. The same check on the pre-change build found the old separate lists and no type filter.

### Local document intake ([#328](https://github.com/Moke110/horizon/issues/328)) — 2026-11-29

A source-built Windows Electron app and the desktop bridge opened five native file dialogs against an isolated Library. Cancelling the picker, cancelling the metadata form, declining confirmation and moving the original before submission produced zero document cards and zero published originals. The accepted file remained unpublished during review. After confirmation, the card opened the original. Reopening the Library returned one document and one file with the selected title, summary, citation and SHA-256 `21e695d6b0ef8672551f1e27e5024d444435333e3f9422dce3aefba8dc48c10a`. Screenshots and structured results are in the checkout’s local `tmp/tests/s17-328-native/a1/`. The 35 focused Library and report checks passed, including hash-matched restoration.

### Agent file handoff ([#329](https://github.com/Moke110/horizon/issues/329)) — 2026-11-29

Two isolated Windows Electron conversations ran the embedded Pi agent. Main delegated the search to Retriever, passed the downloaded local path and metadata to Librarian, and displayed the Library confirmation in the originating conversation. Declining left zero documents and published files. Confirming yielded one card with readable original content, and reopening the database returned the expected file SHA-256 `7498f1859ee6bbf3b80c3fb9e20014fe0bc9c584f026f86fe42b5026cef2461b`. Both turns completed. The model used a scripted loopback endpoint and the trusted OpenAlex search/download used fixture responses. Role dispatch, file handoff, confirmation and persistence used the normal runtime. Screenshots and readback are in the checkout's local `tmp/tests/s17-329-pi/r2/`.

### Retired material operations ([#330](https://github.com/Moke110/horizon/issues/330)) — 2026-11-29

An isolated database seeded by the previous implementation contained active and archived paste registrations, an available PDF, an offline PDF, ambiguous history with a shared snapshot and a conflicting original-file reference. The read-only preview selected the two unreferenced paste registrations. Applying it removed those two records and their generated aliases. Four material records, five Archive sources, six references, both formal documents and the report retained their identities and contents. The shared snapshot remained readable. Repeating the migration changed nothing. The operation targets database records and leaves files in place. Evidence is in `tmp/tests/s17-330-mixed/final/`.

Six retired desktop material actions were rejected. The desktop and role tool no longer expose source import. The rebuilt Electron app again passed actual native chooser cancellation, rejection, missing-file and confirmed readback. Two real Pi tasks confirmed and declined source publication through the same Library intake using the fixture-backed model and search service. Results are in `tmp/tests/s17-328-native/s330a/` and `tmp/tests/s17-329-pi/s330a/`.

### Integrated desktop and Library acceptance ([#331](https://github.com/Moke110/horizon/issues/331)) — 2026-11-29

At integrated commit `2c800ac`, the Windows Electron app passed light and dark checks at actual widths of 1361 and 902 DIP. Keyboard and mouse checks covered the composite focus outline, navigation states, single-line control heights of 36 CSS pixels and the 8-pixel gap. The Library showed two same-title results of different types, opened each correct detail, and handled combined filters and empty results. Measurements, eight screenshots and the two smoke results are in `tmp/tests/s17-331-live/`.

Five native file dialogs exercised cancellation, rejection, missing input and confirmation. A confirmed card reopened the selected original (SHA-256 `21e695d6b0ef8672551f1e27e5024d444435333e3f9422dce3aefba8dc48c10a`). Two separate embedded Pi conversations declined and confirmed a Retriever-to-Librarian handoff. The published original matched the downloaded file's SHA-256 (`7498f1859ee6bbf3b80c3fb9e20014fe0bc9c584f026f86fe42b5026cef2461b`). The model ran against a scripted loopback endpoint and the trusted OpenAlex search/download used fixture responses. Readback evidence is in `tmp/tests/s17-328-native/s331/` and `tmp/tests/s17-329-pi/s331/`.

The isolated historical database lost exactly two proven paste-only registrations. Four materials, five sources, six bindings, both formal documents (one offline) and the report remained. Preview and a second application changed nothing. Six retired operations were inaccessible. See `tmp/tests/s17-330-mixed/s331/`. A separate read-only preview found zero candidates in the user's database.

After rebuilding from the integrated checkout, `Horizon.cmd` opened the visible desktop using the existing data directory. Windows UI Automation opened the Library and read back its add, type and search controls. The existing seven conversations remained available. Launch and UI evidence are in `tmp/tests/s17-331-live/deployed.json` and `deployed-ui.json`. The bilingual guides, GUI specification, embedded tool contract and runtime instructions were checked against the exercised flows.

The full Windows Python suite passed 1,118 tests in 196 seconds, with five skips and two dependency warnings (`tmp/tests/i17/results.xml`). Two skips require native symlink privilege. The other three require optional WeasyPrint, an external reference PDF, and POSIX process groups, respectively. The embedded Pi and Electron builds and Electron typecheck passed.

#### Review follow-up

The real Electron window at 1361 and 902 DIP now keeps the Library type label on one line, within 0.4 CSS pixels of the select's vertical center. Both controls stayed 36 pixels high and the confirmation buttons were 8 pixels apart. After a missing-file error, selecting a readable file cleared the intake warning and preserved an unrelated notice. The confirmed original reopened with its expected SHA-256. Measurements and screenshots are in `tmp/tests/s17-review-gui/{before,after}/`.

Regression checks preserved a legacy source cited directly by frontier progress and replayed both confirmed and rejected Agent receipts after clearing temporary originals. In an isolated Windows cache, clearing two originals while one was held open immediately revoked both paths. Replaying the clear after closing the handle removed the file, returned the original count and preserved a new cache entry. See `tmp/tests/r17f/windows-cache.json`.

The full Windows suite passed 1,122 tests in 202 seconds, with five skips and two dependency warnings (`tmp/tests/r17f/results.xml`). The Electron typecheck, Electron build and embedded Pi build passed.

## Light appearance and new chat — 2026-11-30

On Windows, the Electron window opened with a white native background. Both themes passed with the navigation expanded and collapsed. Tab focused the cyan new-chat button, Enter sent one new-chat request, and the busy state disabled it. The Library preserved colored text and image pixels in document and report HTML, and preserved the color of a rendered PDF. Measurements and seven screenshots are in `tmp/tests/s18-live/r6/`. A separate Electron smoke run loaded the Writer HTML template and verified the source badge and generated-figure badge against their original foreground and background colors. The web template also passed in light and dark Electron windows. The kicker text and masthead divider matched the template’s colors for each mode. The Writing Reference panel was subsequently verified in the December 1 desktop run below.

## Writing Reference and desktop report history — 2026-12-01

Windows Electron measurements covered eight primary views in both themes with navigation expanded and collapsed. The Writing Reference and Pedia headings matched in height (57 px), title position, font, size (18 px) and weight (600). The Writing Reference preview preserved the original purple text in all four combinations. See [desktop appearance](https://github.com/Moke110/horizon/issues/333) and [headings](https://github.com/Moke110/horizon/issues/334).

In an isolated workspace with legacy data, the Explorer copied a report from the Archive, pasted colored rich text into its independent copy, edited both kinds of reference, cancelled and confirmed deletions, and reopened saved entries after restart. The new collection started empty despite the existing legacy references. The Archive still opened the original source, report HTML and historical Editor versions. See [reference documents](https://github.com/Moke110/horizon/issues/335), [scoped instructions](https://github.com/Moke110/horizon/issues/336) and [report history](https://github.com/Moke110/horizon/issues/338).

Two real-model versions of a short report used the same synthetic source. During the first review the Explorer changed the numeral rule and deleted the example. The Writer and Reviewer still read matching frozen references and produced the reviewed text “12 metres”. The next version used the updated rule and produced “twelve metres”. A separate normal desktop request identified the document and Frontier by name. The main agent relayed two conflicting headings, and a reply of “2” resumed the original assignment. Writer and Reviewer used the selected heading “Field note” and the scoped metric rule. The Python host's draft digests matched the review receipts. See [version acceptance](https://github.com/Moke110/horizon/issues/337). Local evidence includes the two-version audit in `tmp/tests/s18real/run2/verified.json` and the normal chat in `tmp/tests/s18real/run4/normal-proof.json`.

The final Windows Python suite passed 1,122 tests in 189 seconds with five skips and two dependency warnings (`tmp/tests/s18-final/results.xml`). Electron typecheck, Electron and Pi builds, protocol checks and the Electron smoke suite passed. Targeted tests also covered ambiguous replies across two reports, recovery after a second conflict, editing an instruction whose Frontier was deleted, and scoped colors from child and sibling selectors.

## Independent Library storage — 2026-12-01

A freshly built Windows Electron desktop first opened Archive, Pedia and Writer Reference in three separate project-local SQLite files. Actual settings controls switched all three libraries, initialized an empty destination, reopened existing destinations, and rejected a directory outside the project without creating it. The CLI read each selection immediately and after explicit exit and restart. A pending Librarian confirmation blocked switching and preserved the current selection. The original sibling Archive directory and the shared desktop database kept the same file fingerprints across the final switch and restart sequence. Git ignored the default data paths and continued to track the Library source.

Switching into libraries deliberately seeded with the same Archive document and Pedia Frontier IDs displayed “来源库未连接” while the owning records remained readable. Switching back restored the original references and the saved report snapshot matched throughout. See [Windows acceptance](https://github.com/Moke110/horizon/issues/344). Local evidence is in `tmp/tests/s19-live/f344/run2/spec19-proof.json`.

## Source layout and compatibility — 2026-12-02

[Spec 20](https://github.com/Moke110/horizon/issues/345) and [acceptance ticket](https://github.com/Moke110/horizon/issues/352) were checked on Windows from the clean linked checkout at `d18aa54`. Git tracked exactly `contracts/`, `docs/`, `scripts/`, `src/` and `tests/` at the root. Product code was under `src/agent/`, `src/backend/` and `src/desktop/`. Compared with `1ea40d4`, direct tracked files fell from 97 to 3 in `tests/`, 63 to 8 in the Python host and 47 to 2 in the Electron source directory. The new source indexes link to the relocated ownership guides.

Both installation guides give the same commands. In the clean checkout, uv created the Python 3.13 environment, installed the complete requirements, and registered the source with the project interpreter. Fresh npm installs, Pi build and self-check, Electron typecheck and build, and the five Node role communication tests passed. Windows pytest passed 1,136 tests with five skips and two dependency warnings in 239 seconds. All 1,138 baseline pytest identities (including parameter IDs) were preserved, and three resource-access tests were added. The standalone Electron smoke passed.

From outside the checkout, its registered project interpreter displayed help for all 13 existing Python module entry points. A real Pi process with a local fixture model invoked `horizon.cli` through `horizon_cli` and received exit 0. The Windows suite exercised real Retriever dispatch, tool results and session recovery with the local model fixture.

The prior isolated [three-library fixture](https://github.com/Moke110/horizon/issues/344) was copied into the acceptance checkout. The location CLI reported the original three library identities. The Archive document ID and original SHA-256, the Pedia frontier and progress IDs, and the Writer Reference ID matched. Pedia progress still referenced the Archive original and the Writer Reference still pointed to the owning Pedia identity and frontier. Two separate processes using the project interpreter reopened the original through the Librarian and resolved both links through the Pedia and Writer Reference services. Both returned identical record IDs. The source fixture was read only.

[Ticket 20-3](https://github.com/Moke110/horizon/issues/348#issuecomment-7335247142) recorded a visible `Horizon.cmd` launch from the identical Electron build, navigation to Library, Pedia and Settings, explicit exit code 0, and zero remaining processes from the sampled owner and four descendants. The same isolated desktop then reopened the copied fixture in two visible launches. Both displayed the registered Archive document, the Pedia progress link to the Archive original, the Writer Reference scope linked to the Pedia frontier, and Settings. Both used the existing exit command and left no owner or sampled descendants. On the fresh acceptance checkout, Electron smoke passed using the same system cache. Its `Horizon.cmd` launch still produced a native Electron breakpoint (`0x80000003`) before the Python loopback handshake. Freshly installing Python and both npm dependency trees directly in the previously successful checkout reproduced the breakpoint with and without explicit Python source paths. The two environments used the same system Electron executable, isolated app data and fixtures. With a provisioned Python environment and the fresh npm trees, the desktop reopened the three libraries and exited normally with no sampled processes remaining. With the fresh Python environment and the provisioned npm trees, the breakpoint recurred before the handshake. The same fresh Python environment also failed when staged separately and reached through a junction, while the Python launcher files matched byte-for-byte. These tests isolated the difference to the Python launch environment.

A controlled retry kept the Windows session (1, `WinSta0\Default`), non-elevated launch context, command, working directory, cached Electron executable and isolated data constant. Before Horizon's process setup, the successful Python owner had medium integrity (`0x2000`) and the failing owner had low integrity (`0x1000`). A read-only file-label query found explicit medium integrity on the provisioned `pythonw.exe` and inherited low integrity on the byte-identical launcher created under the test worktree. Windows creates a process at the lower of the caller's and executable file's integrity levels. [Microsoft Mandatory Integrity Control](https://learn.microsoft.com/en-us/windows/win32/secauthz/mandatory-integrity-control)

Final Windows acceptance passed from a fresh checkout in a location with standard medium integrity, at source revision `1a607ac`. Both Python and npm dependencies were installed from the guides. Both true `Horizon.cmd` launches ran with a medium-integrity Python owner (`0x2000`) and the standard Chromium sandbox. Library, Pedia and Settings opened in both runs. The Archive document, Pedia progress link to Archive and Writer Reference link to its Pedia frontier remained visible after restart. The three library identities, record IDs, cross-links and original SHA-256 matched before and after. Each explicit exit returned code 0 and all four observed descendants stopped.

From outside the checkout, the new project interpreter resolved the 13 original business CLI modules with `PYTHONPATH` unset. Real Pi used a loopback model fixture to run `horizon.cli` through `horizon_cli` and received exit 0. The library CLI independently read all three fixture identities. Pi and Electron builds, Electron type checking, Pi self-check and all five Node role tests passed. Final integrated Windows pytest also passed 1,136 tests with five skips, with the default collection matching all 1,141 explicit test identities. Sanitized launch, restart and library comparisons are recorded under `tmp/tests/spec20final/evidence/`.

## Spec 21 — Material identity and desktop conversation input

On December 3, 2026, Windows Electron opened an isolated development workspace through the authenticated desktop bridge. Two same-title legacy records initially lacked a stored Horizon ID. The old report ID and new material ID opened the same original report, and its coverage link opened the correct document under its distinct material ID. The desktop registered a static image through the native file picker, saved an IANA webpage snapshot, reopened it with network fetching disabled, and preserved multiline plain text. Reconnecting a moved original restored its path and judgment while preserving its material ID. [Spec 21](https://github.com/Moke110/horizon/issues/353)

All six navigation panels reused their SVG at a larger heading size. The homepage kept its four distinct whiteboard cards after closing previews with Escape, the backdrop and the close button. The editor accepted a pasted URL, formatted text, a card, a local document and an image. A text-only model rejected the image and kept the full draft. After switching models, the embedded Pi sent the document text, current card content, formatting, URL and original image to an isolated OpenAI-compatible loopback endpoint. The captured PNG matched the selected file byte for byte (SHA-256 `ddca9bf60ea7d84dcb94c93b28a23e53498537b1cadb060b8267e2eff482a48a`). After restart, the conversation retained the reply and the webpage, card and document link targets. Renaming the card in the Pedia and clicking the saved conversation link opened the updated entry. [Windows acceptance](https://github.com/Moke110/horizon/issues/363)

The final integrated Windows suite passed 1,143 tests with five skips. Desktop type checking, Electron and Pi builds, the Pi self-check, five role tests and Electron smoke passed. A second isolated run on the reviewed build repeated the native file selection, text-only rejection, provider request capture, conversation restart, legacy coverage, offline webpage reading, card rename, file reconnection and panel checks.

A follow-up pixel check found that the desktop protocol returned HTTP 404 for the packaged panel SVGs. The earlier check verified mask URLs and element dimensions. Comparing screenshots from the original and corrected protocol found zero contrasting pixels in each of 32 icon regions before the correction. Afterwards, all nine SVGs returned HTTP 200 with the SVG media type. Each theme covered seven navigation icons and nine headings. Light-theme regions contained 121–387 contrasting pixels, and dark-theme regions contained 123–388. The Electron smoke test now checks the painted regions, including the session icon in the collapsed sidebar.

- 2026-12-03 · #365 · Windows Electron：单行及五行输入时，附件按钮左边缘与页脚左边缘对齐，中心点命中按钮。通过原生鼠标事件逐一悬停输入区、附件、模型和发送按钮，背景保持原色，仅目标按钮变色。

- 2026-12-03 · #366 · Windows Electron 打开检索器后，实测免 Key 卡片两栏宽度占 70% 和 30%，连接与配置状态点生效，点击启用开关后读回停用状态。该桌面检查使用固定来源回包；Python 通过实际角色入口验证旧配置中仅启用、未授权的信息源可以检索，停用后拒绝检索。
- 2026-12-03 · #367 · Windows Electron（隔离事件输入）：四次工具调用滚动至最近三行，同一调用结束时原位更新，首段回答到达后收成已完成，历史完成、停止与失败轮次各保留状态。AgentService 持久化回归 37 项通过。

- 2026-12-03 · #368 · Windows Electron 用二十轮会话验证直接打开定位最新记录、三条时间轨道、搜索已折叠子调用、查看其结果与 15 ms 耗时、原生鼠标拖选时间范围，以及向上滚动后收到新行为仍保持位置。服务端测试通过重新打开 SQLite 验证按会话持久化，并通过真实 Pi 进程与本地测试模型检查父子调用归属。
2026-12-03 · #367 · Windows Electron 通过真实 Python 桥接、嵌入式 Pi 和本机受控模型执行三轮聊天。第一轮四次调用 workspace_view，模型收到四项工具结果，聊天显示最近三行，再显示最终回答。第二轮点击停止，第三轮收到模型认证失败，历史状态依次为已完成、已停止、运行失败。
2026-12-03 · #369 · Windows Electron 通过真实 Python 桥接、Pi 和本机受控模型形成完成、停止、失败三轮。逐一点按聊天状态，轨迹页将对应轮次移入可见范围；从对话直接点轨迹标签则滚动至最新记录。Electron 回归同时验证三个历史入口的键盘焦点分别落在对应轮次。

## 2026-12-03 · Spec 23 · Session Serious Mode

Windows Electron used a separate Horizon workspace, the real desktop bridge and Pi, and a local model fixture. A historical session with the field removed loaded with its switch off. Switching before the first message left the new session empty. Switching during four tool calls left the answer, activity row and message count intact. After exiting and restarting the same workspace, the two sessions retained different settings. Both historical and new assistant responses retained their contents without an author row.

Light and dark renderer captures show the four supplied sidebar variants. Chromium animation samples increased on enable and decreased on disable; the reduced-motion media setting suppressed animation. The persistence and desktop tests passed (82 tests), as did the desktop type check and build.

The review regression exercised a first-session change, immediately navigated to a different disabled session during the animation, and rejected a later write. The destination retained its persisted setting. The complete Windows Electron smoke suite passed with exclusive foreground input.

The final installer was exercised in Windows Explorer under both light and dark system themes. The installed shortcut, taskbar button, native window icon and notification overflow tray each showed the approved black H on its white rounded background. Paired captures are in the local acceptance run under `tmp/tests/s23shell/` (`explorer-link`, `taskbar`, `window`, and `overflow`, each with `-1.png` and `-0.png`). The integrated Python suite passed 1,146 tests with five skips.

## Spec 24 — Navigation, draft conversations, inline traces and information sources

The integrated Windows build passed 1,147 Python tests with five skips. Desktop type checking and bundling passed. Normal and narrow Electron smoke runs exercised the updated renderer. The composer checks cover transparency, focus, deletion to empty and placeholder restoration. The sidebar and source settings checks cover the navigation artwork and source switches.

A separate Electron window used the Python bridge, embedded Pi, a loopback model provider and the native Windows file chooser. Opening a new draft cleared a staged attachment. Opening two empty drafts left the history count unchanged. An injected first-save error retained the text and created no history row. Resubmitting added one session before the provider answered. After the provider rejected the reply, retrying completed the same turn in the same session. Submitting an attachment alone from a new draft added exactly one further session. Local evidence is in `tmp/tests/s24draft/fifth/result.json`.

The real Electron renderer displayed fixture transcripts with and without persisted message turn IDs. Two replies expanded independently, each showed its own fifteen trace events, and the last event was reachable by scrolling. Live activity remained visible. The focused check used the normal cached Windows Electron runtime. The integrated suite log is in `tmp/tests/s24final/suite.log`.

## Windows test Pedia deployment

On 2026-12-04 the specified `install/v9-candidate-789c9941/build-5/horizon-0.1.0-voyager.5-prerelease/bin/horizon.cmd` opened the normal Windows desktop twice with the installation-local `s29` application and profile. The original package interpreter and an installation-local replacement both reached the desktop owner but hit the Chromium breakpoint `0x80000003` before the renderer handshake. The desktop launcher therefore uses the checkout's provisioned `.venv` interpreter and runs the application from `s29`. Electron used the normal Chromium sandbox. CLI arguments still run through the original package CLI.

The catalog reopened **生物信息学/人工智能** from `test-workspace/生物信息学与人工智能/` (100 Terms, 10 QnAs, 10 Frontiers) and **Horizon开发** from `test-workspace/Horizon开发/` (27 Terms, 10 QnAs, 1 Frontier). Both databases and all 23 Archive files, including the Archive database, matched the verified #412 sample byte for byte. A term from each Pedia showed its linked Archive ID on both launches. The catalog retained two distinct identities and the same routes. Copies used exclusive creation for the target Pedia databases to preserve later edits. After the joint acceptance added six entries, rerunning initial staging returned “Overlay already exists.” The two database hashes, the catalog hash and all 23 Archive file hashes remained identical across the retry. The installation-local profile kept the primary desktop profile and Archive separate. Restore `tmp/spec29-414/original-horizon.cmd` to the specified launcher path to roll back the entry point. The installed overlay and copied data can stay in place. [Ticket 29-1](https://github.com/Moke110/horizon/issues/414)

After integrating scoped search and creation, the same launcher restarted with the same installation-local profile and both original catalog paths. The desktop defaulted to All Pedias and displayed Type, Pedia and Search in that order. Searches for one original Term, QnA and Frontier from each Pedia showed the owner in All Pedias, matched in the owning scope, excluded the other scope and opened the original source-bearing details.

The Add Entry menu exposed all three types in both scopes. Cancelling target selection for each type created no record. The six `Spec29-20261204-*` acceptance entries reopened after restart. The All Pedias flow wrote to the chosen **Horizon开发**, and the single-Pedia flow wrote to **生物信息学/人工智能**. A read-only comparison confirmed all 158 original rows and their citations, all 23 Archive files, and exactly one added Term, QnA and Frontier in each original registered directory. [Ticket 29-4](https://github.com/Moke110/horizon/issues/417)

## Spec 30 — Questions, Knowledge, task plans and Strict review

Windows Electron, the Python desktop bridge and embedded Pi ran the integrated `96fa873` build against disposable workspaces and a local OpenAI-compatible model fixture. The final reruns are under `tmp/acceptance/spec30-428-96fa873/`. Evidence from the preceding integration build `ff10e56` is under `tmp/acceptance/spec30-428-fixtures/`.

- A model-created question accepted preset and custom answers, guarded empty submission and restored the pending question and draft after an Electron restart. Collapsing the question exposed ordinary chat. Returning to the question allowed one combined submission. A separate round was withdrawn. Normal and narrow windows verified that the shared `@` and slash popovers restored the in-progress question and draft after dismissal or selection.
- Knowledge displayed its English and Simplified Chinese headings and opened an older card reference. A conflict in a two-card approval applied zero changes. The refreshed round applied only the selected change once and preserved the other card's manual edit. The review history showed net differences, linked back to the submitted answer and excluded unrelated changes. Reverting to the original baseline produced no net difference.
- The task plan reopened with per-plan expansion state on Windows. The Pi run recorded low- and high-context checkpoints, then exercised a failed independent review, a repair, removal of an obsolete checkpoint and independent review of the final goal.
- Strict review withheld unreviewed chat text, kept a rejected dependent group off disk and released the exact reviewed file versions after approval. A proposed Knowledge revision displayed the source, change and impact before explicit approval, then persisted the approved revision. The recorded chat trace contained no unreviewed draft.

Two earlier isolated Windows startups at `d703ba2` each removed the eight retired question and rating artifacts and kept the active collection and its card. The integrated checkout additionally retired the standalone Console feedback route and the desktop's legacy review entry. [Retirement verification](https://github.com/Moke110/horizon/issues/422#issuecomment-7418771388)

After the previous desktop exited gracefully, `Horizon.cmd` opened the rebuilt Horizon window at 01:54 on December 5, 2026. The normal launcher used the integrated source, the existing `%LOCALAPPDATA%/Horizon/data` profile and the selected `test-workspace/甲湾东岸` workspace. The reopened Electron window and the startup log confirmed the launch. The workflow exercises above used disposable data and the loopback model. No new prompt was sent from the existing profile.

The Pi build, desktop type check and desktop build passed. Both Node recovery tests passed. Full Python verification reported 1,170 passed and five skipped, with one failure in `test_identical_parallel_large_prompts_publish_one_complete_file`. The same Windows prompt-staging race was reproduced on the baseline. [Integration acceptance](https://github.com/Moke110/horizon/issues/428)

## Spec 41 installer downloads

[Windows Actions run 47695634597](https://github.com/Moke110/horizon/actions/runs/47695634597) produced a 320,633,641-byte installer downloaded to `artifacts/20261206T200726Z/Horizon-windows-x64.exe`.

The local command built commit `35a72e85eef82853bf7b02e8e6e30a22f6c47b3d` on three hosted runners and exited successfully after downloading all three installers to `artifacts/20261206T203544Z/`. The directory's run marker matched `47698611376`. [Three-platform Actions run](https://github.com/Moke110/horizon/actions/runs/47698611376)

| Installer | Downloaded bytes |
| --- | ---: |
| Horizon-windows-x64.exe | 320,632,947 |
| Horizon-macos-arm64.pkg | 340,913,079 |
| Horizon-linux-amd64.deb | 355,151,162 |

## Spec 42 Windows installer and application identity

The combined Windows x64 installer was 348,722,606 bytes (SHA-256 `7c97ed8c0dcf652219b3bf2aa632facb8ec89b3e5db2385b47a59b9fa163a669`). Windows Explorer displayed the Horizon logo on the installer. All nine embedded icon images matched the canonical ICO in both the installer and the staged application executable. [Installer icon acceptance](https://github.com/Moke110/horizon/issues/509)

Eight Windows integration checks passed, including the compiled GUI host PID, worker interpreter selection and descendant cleanup on normal and forced exit. The real installer extracted its payload to an isolated directory, then rolled back when Windows denied writing the Start menu shortcut and the per-user uninstall registry key. The staged host and a control using the original pythonw entry both reported Electron exit 0x80000003 before displaying the window in this session. On December 7, 2026, the user confirmed that installation acceptance passed in their Windows session. [Desktop entry acceptance](https://github.com/Moke110/horizon/issues/510)
