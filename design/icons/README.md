# 图标母版

`order-flow-master.png` 是用户确认底稿经授权像素位移恢复的最终图稿，不得在构建时重新生成或重画。

运行 `python scripts/make_icon.py`，导出 assets/icons 下的 PNG、七种尺寸 ICO 与内嵌 PNG 的 SVG 容器。此目录为源码构建输入，不打入 EXE 运行时资源。

已完成的原始底稿、位移脚本和逐次设计过程移到独立历史归档；日常构建不需要它们。
