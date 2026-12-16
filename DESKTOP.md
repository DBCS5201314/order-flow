# 在 Windows 上管理 Linux 和 Mac 测试版

现有 Windows 构建入口保持不变。Linux 和 macOS 工作流在 GitHub 提供的对应系统上分别打包，无需本机安装虚拟机。这里的 Mac 版面向 macOS 桌面，不包括 iPhone 和 iPad。

## 从 GitHub 网页构建

1. 解压源码包，将 OrderFlow 目录内的文件提交到 GitHub 仓库的候选分支。确认仓库根目录能看到 main.py 和 .github/workflows/desktop.yml。只上传源码 ZIP 不会启用工作流。
2. 在仓库打开 Actions，选择 Linux and macOS，点击 Run workflow 并选定分支。推送 v 开头的版本标签也会触发构建。私有仓库请先查看 Actions 的可用额度和计费设置。
3. 分别检查 Ubuntu 24.04 x86_64、macOS 15 arm64 和 macOS 15 Intel 三个任务。每个任务运行回归测试，构建后解压，再检查界面与本机 TLS 联机。若运行器标签已停用，需在工作流改用 GitHub 当前提供的同架构镜像。
4. 在该次运行页面底部下载成功任务的 OrderFlow 制品。先解开 GitHub 外层 ZIP，再分发里面的 .tar.gz 或 .zip。checks 制品包含检查记录。工作流不自动发布 Release，制品会过期。

## 给试用者

Linux 用户解压 .tar.gz 后保留整个 Order Flow 目录。从解压位置在终端执行下列命令。程序包含 Python 和 Qt，仍需要兼容的系统图形库、字体和桌面环境。Debian 13 本地构建与 Ubuntu 云端构建分别验证，不保证在较旧发行版上运行。

```sh
"./Order Flow/Order Flow"
```

Mac 用户从苹果菜单打开“关于本机”。M 系列选择 arm64，Intel 选择 x86_64。解压内部 ZIP 得到 Order Flow.app，拖入“应用程序”。当前配置没有 Apple Developer ID 签名和公证，下载后的应用可能被 Gatekeeper 阻止。正式公开分发前应完成签名、公证并在另一台 Mac 验证。macOS 首次联机时可能请求本地网络权限。

## 实机反馈

请试用者用示例文档验证首次启动、中英文输入、拖动、保存重开、导出和高分屏显示。再和 Windows 房主互连，检查权限切换、卡片锁、F8 浮框和断线草稿。Mac 按键设置可能需要 Fn + F8。反馈时提供系统版本、处理器、应用版本和复现步骤，截图请隐去私人正文和邀请链接。
