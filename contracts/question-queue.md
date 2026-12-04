# 遗留推送反馈迁移

推送评分、推送更新审批及统一问题队列已经退役。原有命令和状态机保留在 Git 历史中。当前会话提问和知识库逐卡授权由 [Agent 服务](agent-service.md) 与 [会话工作流决策](../docs/adr/0014-conversation-queries-and-knowledge.md) 管理。

- 本地启动迁移只处理退役记录。正式知识库、已发布推送及其文件发送回执保留。旧知识初始化确认在清理前可用于恢复控制台的就绪状态。
- 单独的 `hostrun.cli install retire-feedback` 默认只预览已识别的遗留飞书记录。显式 `--apply` 才删除经存储身份核对的匹配行。保留正式知识记录与不明记录。
- `publisher send` 仅发送推送文件。检索与推送调度无需等待会话问答。
