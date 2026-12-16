# 第三方组件许可

运行时：Python 3.11–3.14（随实际构建解释器而定，PSF 许可）、PySide6 / Shiboken6 6.10.1 与 Qt 6.10.1（LGPL v3 / GPL v3 / 商业许可的可选条款；本项目按 LGPL v3 动态链接使用）、tomlkit 0.13.3（MIT）。

构建和测试：PyInstaller 6.17.0（GPL v2，含允许打包应用的运行时例外）、pytest（MIT）、pytest-qt（MIT）、Pillow（HPND）。这些构建工具无需最终用户安装。

应用没有使用 Qt WebEngine、Qt Charts 等额外模块，不包含第三方图标或在线字体。图标由 scripts/make_icon.py 根据项目 PNG 母版导出，使用系统字体。

完整许可文本位于 LICENSES/。PySide6 wheel 含 Qt 库、插件和相应第三方代码，构建时须保留其授权信息。官方来源与对应源码：

- Python：https://www.python.org/downloads/source/
- PySide6 6.10.1：https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.10.1-src/
- Qt 6.10.1：https://download.qt.io/archive/qt/6.10/6.10.1/single/
- Qt 第三方组件说明：https://doc.qt.io/qt-6/licenses-used-in-qt.html
- tomlkit：https://github.com/python-poetry/tomlkit/tree/0.13.3
- PyInstaller：https://pyinstaller.org/en/stable/license.html

保留目录式分发以便检查、调试和替换动态库；完整应用源码、依赖版本和构建脚本随本项目提供，用户可以自行重建。未对用户调试、替换 LGPL 库或为这些目的进行逆向工程添加限制。正式分发时，应随二进制一起提供本通知、对应许可和可获得的对应源代码。

Order Flow 的项目代码采用 GNU GPL 第 3 版（GPL-3.0-only），详见 LICENSE。第三方组件沿用各自许可证。

2.0 新增运行时依赖：cryptography 46.0.3（Apache 2.0 / BSD 双许可）、cffi 2.0.0（MIT No Attribution）、pycparser 2.23（BSD）。cryptography wheel 内含 OpenSSL（Apache 2.0）；本次 Linux 验证为 OpenSSL 3.5.4。对应许可/声明位于 LICENSES/cryptography、cffi、pycparser、OpenSSL；Qt 的 TLS 后端随平台而定（Windows 可用 Schannel）。
