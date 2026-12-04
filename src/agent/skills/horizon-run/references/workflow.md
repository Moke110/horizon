# 内置 Agent 工具映射

> 实现范围：本文保留现有模块的字段、命令、校验和业务流程。产品定位与交互以[已确认决策](../../../../../docs/adr/0001-product-direction.md)为准；论文专用字段、飞书适配与现有确认门禁不构成新产品的全局限制。执行现有模块时仍遵守其校验，不据此绕过门禁。

此工作流中的 `python -m MODULE ...` 使用 `horizon_cli` 工具调用：`module` 为 MODULE，
`args` 为后面的参数列表，不经过 shell。所有中间任务和 outbox 路径使用运行时目录
`.horizon/` 内的绝对路径；不得向程序源码目录写入产物。读取和写入 JSON 使用
`read_file`、`write_file`。不要读取开发 AGENTS.md 或模型凭据。

# horizon 检索、写作与知识更新参考

由 [horizon 运行时入口](../SKILL.md) 按需加载的完整流程参考；命令以**代码目录**为工作目录执行。agent 负责**排序（editor）与写作（writer）**；脚本负责取数、校验、入队、落盘。所有知识库写入都经过 archive / `KnowledgeStore`，agent 不直接改存储。

使用源码检出的 Python 私有环境执行下文的模块命令，具体准备步骤见根目录 README。

文中的 Phase 标签表示能力来源，不能作为当前安装或云端切换已通过的证据。运行前检查安装报告与实际知识库状态；同步由控制台每 10 分钟的有界轮询承担，不单独安装系统定时器。真实验收限制见 [验收记录](../../../../../docs/acceptance/)。

## 1. 前置条件、目录与运行前提

1. 已按 [安装参考](installation.md) 验证本地宿主、源码环境、飞书 CLI 和知识库；定时运行由控制台计时，不再依赖宿主内置调度。
2. `lark-cli` 装在代码目录的运行目录并已登录；登录状态由 `hostrun install` 的 `identity` 步骤验证，不靠 `command -v` 猜。
3. 常驻的只有探索者可见、关闭即停的控制台：它按每日时刻启动一次 agent 运行、消费飞书消息与卡片回调、每 5 分钟反馈轮询、每 10 分钟 `knowledge.cli pull`。agent 运行是「一次有界运行 → 退出」，不挂会话。不装 systemd、不写持久环境变量。
4. 目录拆分：代码、运行时或私有环境、配置、运行状态、日志与资料登记在**代码目录**（`<code>`，运行时区 `<code>/.horizon/`）。源码私有环境位于仓库的 `.venv/`。原文 `originals/` 与推送件 `pushes/` 在**资料目录**（`<archive>`），资料目录里没有台账。

所有模块命令显式传入 `--code <代码目录>` 与 `--archive <资料目录>`（旧 `--home` 已移除；安装锁与安装记录里保存两者的绝对路径）：

```powershell
python -m hostrun.cli --code <code> --archive <archive> install status
python -m hostrun.cli --code <code> --archive <archive> status
```

```powershell
# 通过安装检查验证身份，只报告就绪状态，不打印原始 auth 输出
<code>\runtime\python.exe -c "import yaml"
```

## 2. 领域模型

### 知识卡片

`id / label / ontology / annotation`，外加可选布尔 `under_review`。卡片不存任何链接；连接只存在于命题的 `related_knowledge`。

- `ontology` 驱动召回；`annotation` 驱动精确性（定义、排除项、易混项）。
- id 形如 `card_hmbs`；语义 slug，冲突追加 `_2`。
- `under_review: true` 表示探索者保留但暂不启用：不参与检索计划、排序与写作上下文；仍同步 Base、仍计数、仍占配额。对应探索者在多维表格里取消「待复核」勾选后经 pull 清除。

### 命题

`id / title / review / related_knowledge / evidence / changelog / evidence_updates_since_review`，外加可选布尔 `under_review`。

- `related_knowledge` 至少 2 张已存在卡片。
- **新建命题必须带 ≥2 条 evidence**；没有证据的命题不入库。
- `review` 是综述；`evidence` 是证据条目；`changelog` 只记 title / review / related_knowledge 的变更。
- `under_review` 的命题不进写作上下文；它关联的正常卡片照常使用。
- 旧 `history[].evidence` 在迁移时拆成 evidence 条目，标 `migrated_from_v2`。

### 证据条目

```json
{
  "id": "ev_virtual_cell_perturbation_01",
  "stance": "supports | contradicts",
  "conclusion": "≤200 字，只概括方向一致的报道结论",
  "papers": [
    {
      "paper_id": "arxiv_2610.25021v1",
      "push_id": "2026-10-20_card_virtual_cell_02",
      "page": 4,
      "quote": "原文引文，8–500 字",
      "added_at": "2026-10-20T09:00:00+08:00"
    }
  ],
  "created_at": "…",
  "updated_at": "…"
}
```

- 一条 evidence 内**只放方向一致的报道**；同一命题下可以存在互相矛盾的 evidence。
- `stance` 相对命题标题：`supports` = 支持，`contradicts` = 反证。
- 新报道与某条 evidence 同立场且结论同向 → 并入该条（追加 `papers[]`、可改写 `conclusion`、更新 `updated_at`）；异向 → 新建一条。

### 综述 review

- ≤2000 字，固定四节：**结论 / 支持证据 / 反证与边界 / 待验证**；每节 1–3 段。
- 基于当前全部 evidence，不引入 evidence 之外的新事实。
- 每采纳 10 条证据更新自动重写一次；被拒后保留计数，下一条证据被采纳时重试。

### 变更日志 changelog

只记非证据变更：`at / action / field / before / after / rationale / source`。review 的上一版从 changelog 取，用于生成 diff。`under_review` 的切换不写 changelog。

## 3. 主循环

只有运行时入口的 daily 闸门允许后才开始以下正向链路。使用当前安装的入口（源码检出的私有解释器），日期由控制台按探索者时区生成，所有模块命令显式传 `--code`/`--archive`；下列示例省略该重复参数。先处理已提交反馈，未答问题挡住新推送。

### 3.1 检索计划

```bash
python -m horizon.cli validate
python -m horizon.cli plan --date <YYYY-MM-DD> --days 7 --out plan.json
```

每张卡片必须有 `id / label / ontology / annotation`；`under_review` 的卡片与命题在计划与写作上下文中被过滤。

### 3.2 取原文并入档

```bash
python -m retriever.cli fetch --plan plan.json --out candidates.jsonl --source live
# 离线：--source fixture --fixtures tests/fixtures/papers
```

逐条 `python -m archive.cli add-paper --file <json>`；`add-paper` 按 `source:source_id` 去重。

### 3.3 排序（agent 亲自做）

```bash
python -m editor.cli task --candidates candidates.jsonl --date <YYYY-MM-DD> \
  --limit 1 --per-checkpoint 1 --out editor-task.json
```

读 `editor-task.json`，按 `instructions` 写 `selection.json`：

- 只用 candidates 里有的论文；
- 每条给 `checkpoint_id` / `paper.paper_id` / `score`(0–1) / `rationale`；
- 不超过 `limits`。

```bash
python -m editor.cli check --task editor-task.json --selection selection.json
```

不通过就修正，**不要绕过**。

### 3.4 写作与推送（agent 亲自写）

```bash
python -m writer.cli task --selection selection.json --out writer-task.json
python -m writer.cli figures --selection selection.json --out outbox
```

为每个 item 写 `outbox/pushes/<push_id>.json`：

- 七段：`takeaway / background / methods / results / why / limits / sources`；
- `body_html` 是正文片段，图片用 `<figure data-asset="fig-1"></figure>` 占位；
- `assets` 用 `figures.json` 的结果；原文图标 `paper`，生成图标 `generated`；
- `why` 必须引用 `context`（卡片摘要、命题、归档篇数至少其一）；
- 推送只交付文章、引用和素材。

Phase 3 起渲染为**自包含 HTML**（不再是 PDF）：

```bash
python -m writer.cli check --task writer-task.json --outbox outbox
python -m writer.cli render --push outbox/pushes/<push_id>.json --out outbox/<push_id>.html
python -m archive.cli add-push --file outbox/pushes/<push_id>.json
python -m library.cli ensure-source --paper <push 里的 paper_id>
```

`ensure-source` 把原文 PDF 传进云盘「原文」库并在 Base 登记；付费墙拿不到 PDF 时记 `无原件`，不阻断推送。推送件在 `publisher send` 成功后自动入库。

### 3.5 发送

```bash
python -m publisher.cli send --push outbox/pushes/<push_id>.json --html outbox/<push_id>.html --to ou_xxx
```

发送时遵循已确认的收件人、文件和条数范围。用 `--dry-run` 验证本地投递记录。待推请求仍按运行租约串行执行。

## 4. 会话中的知识库修订

知识库新增、修改及删除由主智能体通过 `conversation_questions` 提议。逐卡展示前后版本，只有获准版本可以写入。严格档先审核引用、改动及影响，再让用户决定。版本冲突时整轮不写入，用户确认其他编辑已停止后重新读取。

## 5. 历史兼容

推送评分、飞书采纳卡片、自动拉取及旧问题队列已退役。归档推送可以保留原有兼容字段，当前写作和发送流程不处理旧提议。遗留记录迁移见文件契约。

## 8. 探索者偏好与硬规则

- 中文、克制、具体；不写空话套话。
- **不编造**：论文只来自 candidates；证据、别名、命题必须可追溯。
- 知识库修订使用会话中的逐卡授权。
- 先 `check` 再入库；校验失败就修，不改校验器。
- 发送遵循已确认的收件人、文件与条数范围；预览使用 `--dry-run`。
- 结论 ≤200 字、综述 ≤2000 字是硬上限。
- HTML 排版：正文 `clamp(16px, 1.1vw + 12px, 20px)`、行高 1.85、最大宽 40em、系统字体、跟随深色模式；图片 100% 宽；表格可横向滚动。

## 9. 故障排查

| 现象 | 处理 |
|---|---|
| 飞书命令没反应 | 控制台窗口关闭时不消费任何消息；重新启动控制台后可接收新指令 |
| 发卡报 `missing scope` | 按 `missing_scope` 重新授权 |
| 卡片只显示 header | 客户端 < 7.20，升级飞书 |
| `lark-cli --file` 报 `unsafe file path` | 只传当前工作目录下的相对路径 |
| agent 运行没有产出 | 看 `/horizon-logs` 与 `<code>/.horizon/logs/agent-<run_id>.log`；确认内置 Pi 运行时与模型配置可用 |

## 10. 参考

- `contracts/README.md`：模块文件契约。
- `contracts/agent-tasks.md`：editor / writer 任务包与校验规则。
- `contracts/question-queue.md`：已退役推送反馈记录的迁移边界。
- `docs/adr/0001-product-direction.md`：已确认的产品方向。
- `tests/fixtures/`：离线运行时区与论文。
