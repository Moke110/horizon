# 快速开始

准备一个你熟悉的目录，里面既有能用来建库的材料，也有你能够亲自判断正误的内容。再准备一份相关但有新意的外部文件，留到第 6 步使用。

## 安装并启动

### 使用 Windows 安装包（推荐）

从 [GitHub Releases](https://github.com/Moke110/horizon/releases) 下载安装包，运行安装程序，然后启动 Horizon。

### 从源码构建

支持 Windows 10 或 11 x64。准备 Git、uv、Node.js 22.19 或更高版本和 npm，在 PowerShell 中执行：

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

再次启动时，在同一项目目录运行 `Horizon.cmd`。

## 七步接入已有工作

| 操作 | 研究人员 | 软件工程师 |
| --- | --- | --- |
| 1. 配置模型 | 打开「选项」，选择提供商并输入 API 密钥。自定义 OpenAI 兼容服务还需填写 API 地址。刷新列表并选定模型。 | 打开「选项」，选择提供商并输入 API 密钥。自定义 OpenAI 兼容服务还需填写 API 地址。刷新列表并选定模型。 |
| 2. 创建工作区 | 选择已有的学术文献文件夹，勾选为工作区创建知识库。 | 选择正在维护的软件项目目录，勾选同一选项。 |
| 3. 初始化术语库 | 在输入栏发送 `/init-term`，确认目标知识库和作为资料的文献。 | 发送 `/init-term`，确认目标知识库和要使用的代码、项目文档。 |
| 4. 检查术语 | 打开「知识库」，挑一个熟悉的术语，对照论文检查释义和适用条件。 | 在「知识库」挑一个模块或函数，对照代码检查它的职责和用途。 |
| 5. 用已有术语提问 | 在此工作区开启新会话，选「认真模式」或「严格模式」。用 `@` 引用刚才的术语，问「这些论文对它的定义一致吗？」 | 同样新建会话并选模式，用 `@` 引用术语，问「请用项目中的一处实际调用说明它负责什么。」 |
| 6. 读一份外部文件 | 用输入栏的「+」添加一篇方法与已有文献差异较大的论文。切到「严格模式」，发送「请读取、分析并讲解这份文件」。 | 添加一份工作区外的新组件设计文档，用严格模式提出相同请求。两种场景都观察：它是否调查并解释了库中没有的术语？是否对相关条目给出了更新建议？ |
| 7. 创建定时任务 | 在「自动任务」面板绑定当前工作区，例如每周查询一个学术方向的最新报道，结合已有文献解读并附上来源。 | 在同一面板设置每日检查当前项目仓库的新 PR，概括改动目的、分析影响的模块并附链接。填写仓库地址并确认能读取其 PR。 |

`/init-term` 只初始化术语库。检查结果时请查看术语与依据；问答可以随之后的讨论逐步积累。定时任务首次运行后，在它新建的会话中打开来源链接，检查结果是否覆盖指定时间和仓库或研究方向。[继续了解产品构成](components.md)
