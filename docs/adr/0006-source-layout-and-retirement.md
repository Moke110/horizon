# 源码模块、角色身份与部署收尾

Horizon 的桌面界面位于 `electron/`。基于 Pi 的通用执行能力位于 `harness/base/`，角色定义位于 `harness/characters/`。角色目录使用 `main`、`retriever`、`editor`、`writer`、`reviewer`、`librarian`。产品运行时仅接受对应的六个带 `char-` 前缀的标识。桌面、定时任务和派发入口共用这份角色声明及其权限。

清除所有已退役角色的运行入口、白名单、提示词、专用工具、实现、文件和现行文档引用，包括旧 `editor`、`keeper`、`development_reader` 和 `development_summarizer`。仍有效的图书馆确认流程归 `char-librarian`。测试所需的替身放在测试夹具中。历史任务保留当时的角色身份，旧 `editor` 的结果不能作为 `char-editor` 的交付。

图书馆、信息源、自动任务和缓存各占一个一级源码目录。`library/` 下设 `archive/`、`pedia/` 和 `writer-reference/`。写作参照沿用图书馆的读写权限。数据模块可以共用 SQLite，原件仍可存于文件系统。源码目录调整沿用已登记内容的身份和引用。

当前产品统一使用 Horizon 项目名。Frontier 仅指 Pedia 中的前沿实体。清理旧项目名、旧检索范围模型及其他已退役设计时，逐项核对源码、文件名、配置、测试、文档和调用方。保留百科前沿及其进展、永久 ID 和引用。

Horizon 从集成后的源码构建，通过 `Horizon.cmd` 启动。历次安装部署试验、安装包构建、升级、回滚和相应发布链路退出当前交付范围。清理涵盖源码、配置、测试、文档、引用及可确认属于试验的本地产物。Git 历史、历史 Issues、标签和已发布的 GitHub Releases 留作历史记录。现用工作区、资料库、凭据和用户原件须保留。
