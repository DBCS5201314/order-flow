# 当前验证

本目录只保留最新有效摘要与全量回归 XML，不保存历史截图、构建缓存或逐次过程日志。

- [VALIDATION.json](VALIDATION.json)：当前版本的来源、测试/冒烟、图标资源校验和未验证边界。
- [test-results.xml](test-results.xml)：最近完整回归，数量与结果以当前摘要为准。

现有验证来自 Linux。Windows EXE 与真实多电脑 LAN 仍需在 Windows 构建后检查。此前历史证据已独立归档，不属于日常源码包；新截图默认写到临时目录，`scripts/package_source.py` 也不会收集额外 reports 文件。
