---
name: init-terms
description: 从已确认材料归纳并初建有证据支持的新术语。
---

# /init-terms

使用 write-horizon-term 的字段规范。固定资料目录和目标库后，按宿主要求确认已有内容的知识库。开始后将 Reviewer 精确引文支持的新增、修订连同各自 evidence_id 提交给 propose_knowledge。新建使用 Reviewer 提供的术语标题；修订使用被复核条目的 id。以 depends_on 标明新建条目依赖的修订。按 committed_count 报告实际写入数，列出遗漏和失败，提供会话变更入口。

分批复核时，先提交本批 evidence_id 对应的变更。没有可提交变更时提交空列表以记录决定。只要 has_more 为真，再用相同范围调用 review，继续至末批。恢复时沿用已固定的范围和确认；从宿主读取已提交数与文件覆盖。
