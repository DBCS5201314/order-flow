# Order Flow 2.2.1

[English](README.en.md) · [GPL-3.0-only](LICENSE) · [问题反馈](https://github.com/DBCS5201314/order-flow/issues)

条理条例免费使用。赞助完全自愿，目前尚未开放收款。项目由 [DBCS5201314](https://github.com/DBCS5201314) 提出需求并参与测试和反馈，代码由 AI 生成。第三方组件沿用[各自的许可证](THIRD_PARTY_NOTICES.md)。

简体中文界面的顶部名称为 **条理条例**，英文界面显示 **Order Flow**，随语言设置即时切换。

默认离线的 Windows 三栏卡片编辑器：条例组织层级，文本卡片保存正文，便签保存独立记录。支持多文件标签页、英语/简体中文、主题设置、备份恢复，以及可选的局域网协作与只读分享。

Linux 和 Mac 测试版的构建、下载与试用步骤见 [跨平台说明](DESKTOP.md)。

## 使用

- 第一次启动默认英语并打开可编辑教程。按 **F1** 再次打开；内置教程只能另存为练习副本。
- 在设置菜单切换语言、主题、字体、三栏布局和保存选项。设置保存在本机，不翻译用户正文。
- 双击卡片名称或按 F2 重命名；加号添加，右键加号删除；左侧六点手柄拖动排序，条例仅同级拖动。
- 正文自动换行、按内容撑开；手动缩小时可内部纵向滚动，双击高度手柄恢复自动高度。
- Ctrl+N/O 新建/打开，Ctrl+S 保存，Ctrl+Shift+S 另存为，Ctrl+W 关闭当前标签，Ctrl+Z/Y 撤销/重做。
- 编写时长只计算当前标签且应用在前台的时间；默认恢复上次退出时的标签页。

| 文件 | 用途 |
| --- | --- |
| `.ofd` | 原生项目，保留层级、布局、颜色等，内部为 UTF-8 TOML |
| `.md` | 面向阅读和 AI 的精简导出，Ctrl+Shift+E |
| `.toml` | 配置导出，自动识别值类型，不改变原项目布局 |

仅 `.ofd` 可作为项目打开；旧版项目由用户手动改名，不自动迁移普通 TOML。导出不会代替正式保存。默认新文件位于“文档/Order Flow”，配置、备份和恢复数据在 Qt 本地应用数据目录；不要把个人文档长期放在软件安装目录。

## Windows 构建

构建机需要 **普通 CPython 3.11–3.14、Windows AMD64 64 位**，不支持 free-threaded、32 位或 ARM64 构建。EXE 使用者无需安装 Python。

1. 解压源码，在项目目录双击 `scripts\build_windows.cmd`。
2. 脚本检查/创建虚拟环境，自动安装 `requirements-lock.txt`，运行测试、生成图标、打包及离线/联机冒烟检查。
3. 完成后使用 `dist/Order Flow.exe`。目录式版本为 `dist/Order Flow/`，必须保留整个目录。

也可运行 `scripts/build_windows.ps1`。默认创建当前用户桌面快捷方式，可在“设置 → 偏好设置 → 保存”关闭；已有手工快捷方式不覆盖。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m pytest -q
```

GitHub Actions 的 **Windows EXE** 工作流保留一个，验证 Python 3.12/3.14。详细实机检查见 [WINDOWS_ACCEPTANCE.md](WINDOWS_ACCEPTANCE.md)。当前工作区的自动验证来自 Linux，不能代替 Windows 实机验收。

## 联机

单击 **联机 / Connect** 管理房间；按住 F8 查看标题下方居中的状态浮框，松手收起。联机界面含创建、加入、成员、聊天和指南。每个房间只分享一个项目，其他标签私有；房主和管理员可调整结构及颜色，编辑成员按卡片取得名称和正文的编辑权。支持只读分享、成员定位、未读修改和会话内聊天。房主可在成员列表下方选人、选择管理员/编辑/只读并点击“应用权限”；列表显示当前有效权限，进入后也可随时调整。

“修改已同步”表示房主已收到；“房主已保存到磁盘”才表示正式存档。联机标签（包括断线副本）在本机暂停自动保存，由房主 Ctrl+S 手动确认；私人标签及异常恢复仍按原设置工作。结束共享后恢复原自动保存偏好，从新间隔开始。断线后先保存草稿副本，再手动重新加入。协议版本 3，项目格式版本 1。管理员在只读分享时仍可编辑，但不能管理成员或代替房主保存正式项目；所有人仍遵守卡片锁。2.2.0 的房主和成员必须一起升级。完整操作和边界见 [LAN.md](LAN.md)。

## 开发和交付

- 依赖以 `requirements-lock.txt` 为准；不把 `.venv`、`build` 或 `dist` 放进源码包。
- 图标来自 `design/icons/order-flow-master.png`；`scripts/make_icon.py` 原子生成 PNG、七种 ICO 尺寸及内嵌 PNG 的 SVG 容器，不重画图稿。
- 生成精简源码包：`python scripts/package_source.py`。默认只打包当前源码、必要资源/许可、使用文档及最新验证摘要。
- 历史截图、旧测试日志、旧图标底稿和已完成的设计恢复流程已移入独立历史归档，不随日常源码包重复发送。
- 当前验证见 [reports/README.md](reports/README.md)，后续状态只更新 [TASKS.md](TASKS.md)，版本结果记入 [CHANGELOG.md](CHANGELOG.md)。

## 文档索引

[English](README.en.md) · [教程](TUTORIAL.md) · [标签页](TABS.md) · [Markdown](MARKDOWN_EXPORT.md) · [TOML 配置](CONFIG_EXPORT.md) · [联机](LAN.md) · [架构](ARCHITECTURE.md) · [界面约定](DESIGN_UPDATES.md) · [第三方许可](THIRD_PARTY_NOTICES.md)

[SPEC.md](SPEC.md) 保留原始需求；当前功能及用户后续约定以现有实现、本说明和工程约定为准。
