# Model service options

Baseline ecebd47. Both versions were launched with Horizon.cmd --sample in the ticket checkout and opened through the sidebar options button. The isolated sample used its default theme and the same desktop display. The surrounding sidebar, workspace content and application frame remained visible.

| Interaction | Baseline | Acceptance |
|---|---|---|
| Open options | [Previous options](before-options.png) | [Appearance and collapsed service list](save-options.png) |
| Open model configuration | [Previous single-provider form](before-model.png) | [Expanded list](save-expanded.png), [provider selection and address](save-filter.png) |
| Test and save | [Previous single-provider form](before-model.png) | [Authenticated connection](save-tested-0.png), [two saved services after updating Alpha](save-saved-2.png) |
| Reopen the official sample | | [Both services after restart](restart-restored.png) |
| Press Enter in the key field | | [Failed authentication response following blur](blur-failed.png) |

Two independent loopback OpenAI-compatible HTTP endpoints required a test bearer key and returned a model list over the network. The sample created Alpha and Beta, changed Alpha's address and successfully connected again. Both entries appeared after a cold restart. A separate endpoint rejected credentials with HTTP 401; pressing Enter in the password field triggered the failed connection feedback. Only test keys were used.

The Windows integration test saves two services, updates one, checks the public list shape and confirms that the configured key decrypts under the current Windows user while the on-disk file has no test key in plaintext. The backend provider snapshot records its Models.dev source and retrieval date.
