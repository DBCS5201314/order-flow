<p align="center"><img src="assets/icons/order-flow.png" width="76" alt=""></p>

<h1 align="center">条理条例 · Order Flow</h1>

<p align="center">一款免费开源的三栏写作工具。左边排章节，中间写正文，右边随手记。<br>
默认离线，无需账号。需要一起写时，可在局域网共享当前项目。</p>

**[下载稳定版](https://github.com/DBCS5201314/order-flow/releases/latest)** · [English](README.en.md) · [更新记录](CHANGELOG.md) · [反馈问题](https://github.com/DBCS5201314/order-flow/issues) · [GPL-3.0-only](LICENSE)

![《雾港》写作界面。左侧选择凌晨的渡口，中间分卡片写开场、对话和伏笔，右侧保留时间线与待查资料。](design/preview/zh_CN.png)

## 试用 3.0 RC 5

用左栏规划章节，中栏排列正文、图片与表格，右栏保留跨章节的线索。用 **版本** 给当前稿留一份快照，之后可以对比修改或恢复到新标签页。项目和历史可一起加密。

- **整理资料**　单击条例标题，按 Ctrl+C 复制整棵树。切换标签后按 Ctrl+V 插入同级，或按 Ctrl+Shift+V 插入子级。
- **与 AI 交换内容**　按 Ctrl+Shift+I 导入[示例 Markdown](examples/OrderFlow3.md)。在导入与导出窗口复制[中文提示词](assets/order-flow/SKILL.md)，让 AI 按同一格式组织内容。
- **多人协作**　为表格增加整卡编辑锁。使用同一版本联机，房主负责保存项目。

**升级前请备份。** 3.0 能打开 2.x 项目。保存到新格式后，2.x 无法读取。首次试用建议用 Ctrl+Shift+S 另存新文件。密码丢失无法恢复，导出的 Markdown 和 TOML 是明文。

[候选版说明](RELEASE_NOTES.md) · [从源码构建](PREVIEW-3.md) · [性能测试](PERFORMANCE.md) · [后续规划](ROADMAP.md)

## 稳定版下载与运行 · [v2.2.4](https://github.com/DBCS5201314/order-flow/releases/tag/v2.2.4)

| 平台 | 直接下载 | 如何启动 |
| --- | --- | --- |
| Windows x64 | [EXE](https://github.com/DBCS5201314/order-flow/releases/download/v2.2.4/OrderFlow-2.2.4-Windows-x64.exe) | 双击运行，无需安装 Python |
| Linux x86_64 · Beta | [tar.gz](https://github.com/DBCS5201314/order-flow/releases/download/v2.2.4/OrderFlow-Linux-x86_64.tar.gz) | 解压并保留整个目录，运行其中的 `Order Flow` |
| macOS Apple Silicon · Beta | [ZIP](https://github.com/DBCS5201314/order-flow/releases/download/v2.2.4/OrderFlow-macOS-arm64.zip) | M 系列芯片，解压后打开应用 |
| macOS Intel · Beta | [ZIP](https://github.com/DBCS5201314/order-flow/releases/download/v2.2.4/OrderFlow-macOS-x86_64.zip) | Intel 处理器，解压后打开应用 |

macOS 测试版未经 Apple 开发者签名和公证，系统可能阻止打开。详见[跨平台说明](DESKTOP.md)。

## 用《雾港》试写一个场景

1. [下载示例项目](https://raw.githubusercontent.com/DBCS5201314/order-flow/main/examples/雾港.ofd)，按 **Ctrl+O** 打开。首次启动默认英文，可在 **Settings** 切换到简体中文。按 **F1** 随时重开教程。
2. 选中左侧的「凌晨的渡口」，给「对话」续写一句，再切换到「最后一班船」。中间会换成新场景的卡片，右边的时间线仍在原处。
3. 按 **Ctrl+Shift+S** 另存一份自己的项目，再按 **Ctrl+Shift+E** 导出 Markdown。[看看导出效果](examples/雾港.md)。

| 想做什么 | 选择什么格式 |
| --- | --- |
| 下次继续编辑 | **Ctrl+S** 保存 `.ofd` 项目，保留层级、卡片、图片和手动版本。3.0 使用 OFD 2 容器 |
| 给别人或 AI 阅读 | [Markdown](MARKDOWN_EXPORT.md) 保留标题、正文与便签，可选颜色标记，省去内部 ID 和计时信息 |
| 生成程序配置 | [TOML 配置](CONFIG_EXPORT.md) 自动识别值类型，[查看示例](examples/configuration-demo.toml) |

只有 `.ofd` 可以作为项目重新打开。导出不会替你保存项目。新项目默认保存在「文档/Order Flow」，配置、备份和恢复记录存放在本机应用数据目录。

## 和同事一起写

点击 **联机**，选择协作编辑或只读分享。通过可信渠道核对证书指纹，另行发送密码。房间只共享一个项目，其他标签页保持私密。按住 **F8** 查看成员状态，松开收起。

**同步后仍需房主按 Ctrl+S 保存。** 联机标签和断线副本暂停自动保存。断线后先另存草稿，再重新加入。房主可随时调整权限，管理员在只读模式下仍可编辑。多人可同时写不同卡片，同一卡片一次只允许一人编辑。[查看权限、聊天和连接指南](LAN.md)

<details>
<summary>编辑技巧与快捷键</summary>

- 在设置菜单切换语言、主题、字体、三栏布局和保存选项。设置保存在本机，不翻译用户正文。
- 双击卡片名称或按 F2 重命名；加号添加，右键加号删除；左侧六点手柄拖动排序，条例仅同级拖动。
- 正文自动换行、按内容撑开；手动缩小时可内部纵向滚动，双击高度手柄恢复自动高度。
- Ctrl+N/O 新建/打开，Ctrl+S 保存，Ctrl+Shift+S 另存为，Ctrl+W 关闭当前标签，Ctrl+Z/Y 撤销/重做。
- 编写时长只计算当前标签且应用在前台的时间；默认恢复上次退出时的标签页。

</details>

## 从源码运行与构建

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

生成精简源码包可运行 `python scripts/package_source.py`。 [GitHub Actions](https://github.com/DBCS5201314/order-flow/actions) · [Linux & macOS](DESKTOP.md)

[教程](TUTORIAL.md) · [标签页](TABS.md) · [架构](ARCHITECTURE.md) · [界面约定](DESIGN_UPDATES.md) · [原始需求](SPEC.md) · [Windows 验收](WINDOWS_ACCEPTANCE.md)

## 许可与致谢

[GPL-3.0-only](LICENSE) · 条理条例免费使用。赞助完全自愿，目前尚未开放收款。项目由 [DBCS5201314](https://github.com/DBCS5201314) 提出需求并参与测试和反馈，代码由 AI 生成。第三方组件沿用[各自的许可证](THIRD_PARTY_NOTICES.md)。
