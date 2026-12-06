# Cross-entry knowledge editing

The isolated Windows desktop sample used a private knowledge collection with a tracked term, question and frontier. The board opened the question editor directly. Changing its prompt on the board, approving the change and reopening the entry from the knowledge panel returned the saved text “白板与知识库联合验收问题？” ([reopened](verify-reopened.png)).

| View | Before | After |
|---|---|---|
| Board | [Baseline](before-board.png) | [Updated](after-board.png) |
| Question from board | [Baseline](before-question.png) | [Updated](after-question.png) |
| Term editor | [Baseline](before-term.png) | [Updated](after-term.png) |
| Narrow board | [Baseline](before-narrow.png) | [Updated](after-narrow.png) |
| Wide board | [Baseline](before-wide.png) | [Updated](after-wide.png) |

At requested window sizes 760×900 and 1600×900, the frontier/question/term grids reported 3/3/4 and 4/4/6 columns respectively. Baseline measurements were 4/4/4 and 6/6/6. The paired renderer replay used the shared-dialog build from ticket 478 with the same desktop sample. The issue began at ecebd47.

At 650×850 the [baseline board](before-long-board.png) had 3/3/3 columns and the [integrated board](after-long-board.png) had 2/2/3. The long question wrapped within its card. The [baseline editor](before-long-editor.png) and [integrated editor](after-long-editor.png) retained the linked term and text selection on the focused prompt. Neither contained a visible empty paragraph. The desktop measurements are in [before](before-extended.json) and [after](after-extended.json).
