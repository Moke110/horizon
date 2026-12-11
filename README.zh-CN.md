# Horizon（地平线）

[English](README.md)

**从知识库中来，到知识库中去**

Horizon 是一个上手即用的知识库增强 Agent，适合在工作和学习中持续吸收大量专业知识的人。从手头的材料建立结构化知识库，在提问时引用它，再让新的理解回到库中。条目为你和智能体提供共同参照，掌握程度由你自己判断。

## 主要功能

- 从项目文档或论文中提取术语，在知识库中核对定义和适用范围。
- 在对话中用 `@` 引用已有条目，让 Agent 结合原始材料解释概念。
- 将定时任务绑定到工作区，持续跟进研究进展或代码变更。

## 安装并启动

### 使用 Windows 安装包（推荐）

从 [GitHub Releases](https://github.com/Moke110/horizon/releases) 下载安装包，运行安装程序，然后启动 Horizon。

### 从源码构建

在 Windows 10 或 11 x64 上准备 Git、uv、Node.js 22.19 或更高版本及 npm，在 PowerShell 中运行：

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

登录 GitHub CLI 后，运行 `python scripts/download_installers.py` 将从 main 构建安装包，并把成功生成的包下载到 `artifacts/`。追加 `--run-id ID` 可重新下载指定运行的安装包。

## 把 Horizon 接入已有工作

| 操作 | 研究人员 | 软件工程师 |
| --- | --- | --- |
| 1. 配置模型 | 打开「选项」，选择提供商并输入 API 密钥。自定义 OpenAI 兼容服务还需填写 API 地址。刷新列表并选定模型。 | 打开「选项」，选择提供商并输入 API 密钥。自定义 OpenAI 兼容服务还需填写 API 地址。刷新列表并选定模型。 |
| 2. 创建工作区 | 选择已有的学术文献文件夹，勾选为工作区创建知识库。 | 选择正在维护的软件项目目录，勾选同一选项。 |
| 3. 初始化术语库 | 发送 `/init-terms`，指定文献目录和目标知识库。 | 发送 `/init-terms`，指定项目文档目录和目标知识库。 |
| 4. 检查术语 | 打开「知识库」，挑一个熟悉的术语，对照论文检查释义和适用条件。 | 在「知识库」挑一个模块或函数，对照代码检查它的职责和用途。 |
| 5. 用已有术语提问 | 在此工作区开启新会话，选「认真模式」或「严格模式」。用 `@` 引用刚才的术语，问「这些论文对它的定义一致吗？」 | 同样新建会话并选模式，用 `@` 引用术语，问「请用项目中的一处实际调用说明它负责什么。」 |
| 6. 读一份外部文件 | 用输入栏的「+」添加一篇方法与已有文献差异较大的论文。切到「严格模式」，发送「请读取、分析并讲解这份文件」。 | 添加一份工作区外的新组件设计文档，用严格模式提出相同请求。两种场景都观察：它是否调查并解释了库中没有的术语？是否对相关条目给出了更新建议？ |
| 7. 创建定时任务 | 在「自动任务」面板绑定当前工作区，例如每周查询一个学术方向的最新报道，结合已有文献解读并附上来源。 | 在同一面板设置每日检查当前项目仓库的新 PR，概括改动目的、分析影响的模块并附链接。填写仓库地址并确认能读取其 PR。 |

## 初始化或人工审核术语

例如，发送 `/init-terms 使用 papers/ 目录和当前知识库`。当前只激活一个匹配的库时，Horizon 会直接绑定它。目录或目标库不明确时，Horizon 会在一轮内询问缺失的信息。空库可直接开始。库中已有术语、问答或前沿时，开始前确认一次。

Horizon 逐页读取 PDF 中可提取的文字，分批复核资料并自动保存有证据支持的新增和修订。若运行中断，在同一会话使用恢复操作继续。报告列出覆盖情况、跳过的资料和实际写入数。点击报告中的变更入口，可查看每项术语修改前后的差异和原文引文。对于无法提取文字的扫描页，可提供文字版。

使用 `/update-terms` 可复核已有术语并逐项批准变更。单数别名 `/init-term` 和 `/update-term` 仍可使用。

## Horizon 不做什么

- Horizon 不取代传统的知识库与检索增强生成（RAG）方案，也不用于为企业海量原始资料搭建知识库或 RAG 系统。
- Horizon 不面向对术语、规则或一致性没有显著要求的一般办公和创意创作，例如制作演示文稿、设计或绘图。

## 使用文档

工作区设置、知识库管理和日常操作详见[中文产品指南](https://moke110.github.io/horizon/)。

## 反馈与贡献

在 [GitHub Issues](https://github.com/Moke110/horizon/issues) 搜索已有讨论或提出改进建议。报告问题时，请附上 Windows 版本、复现步骤、预期结果和实际结果。参与开发前请阅读[项目协作指南](AGENTS.md)。

## 作者

Chang Wang

## 许可证

Horizon 采用 [MIT 许可证](LICENSE)。
