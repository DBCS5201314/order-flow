# Order Flow 3.0 RC 7 · 条理条例

**预发布版 · v3.0.0-rc.7**　建议先用副本试用。需要稳定版的用户可继续使用 [v2.2.4](https://github.com/DBCS5201314/order-flow/releases/tag/v2.2.4)。

RC 7 在偏好设置中滚动页面时保留字体、字号、语言等选项的值。展开下拉列表后仍可滚动浏览。

RC 6 在点击文件列表空白处、编辑文件名或切换目录时取消旧选择，防止误操作。

RC 5 修复打开和保存窗口的表头与重命名输入框文字下沿被裁切的问题。支持将文件夹移到回收站。

RC 4 更新打开和保存窗口，显示完整路径，支持将未打开的项目移到回收站。Windows 短暂拒绝替换文件时会自动重试。若仍失败，请先另存为。

RC 3 修复移动或删除条例时条例栏偶尔跳回顶部的问题。阅读版 Markdown 保留原题。导入旧文件时，可选「移除旧版条例和便签编号」。

## 从 2.x 升级

打开旧项目不会改写原文件。第一次试用请先按 **Ctrl+Shift+S**，将副本保存到新路径。保存、创建版本或启用加密会写入新容器，**2.x 无法读取新版文件**。请保留原件。3.0 候选版使用独立于 2.x 的配置目录。

## 值得试试的功能

- **恢复旧稿**　点击「联机」右侧的「版本」创建快照，比较两稿或将旧稿恢复到新标签。图片、正文与手动版本一起存进一个 .ofd。
- **整理项目**　从文本栏加入图片和表格。点击图片查看原图，按 F11 全屏。表格支持从 Excel、WPS 粘贴区域。
- **复用章节**　点击条例标题按 Ctrl+C，切到目标标签，按 Ctrl+V 粘贴为同级，或按 Ctrl+Shift+V 粘贴为子级。跨项目剪切后请先保存目标，再保存来源。
- **导入与导出**　按 Ctrl+Shift+I 导入 Markdown 或 TOML。Ctrl+Shift+E 打开导出。可选择图片处理方式，也可复制 AI 提示词。
- **一起编辑**　表格按整张卡片加锁。请所有成员使用同一版本。联机项目暂停自动保存，房主按 Ctrl+S 保存。
- **偏好与性能**　新增「应用」按钮，减少重复刷新。优化大型条例树、标签切换与表格编辑。按 F1 打开新版中英文教程。

## 试用注意事项

密码丢失无法恢复。加密不会处理已有的明文副本、旧备份或导出文件。Markdown 和 TOML 导出为明文。敏感文件请谨慎分享。单张图片最多 6 MiB、2,400 万像素。图片添加和替换仅限离线项目。联机项目同步上限为 2 MiB，大图可能超限。

[反馈问题](https://github.com/DBCS5201314/order-flow/issues)时请附系统版本、复现步骤和预期结果，隐去个人内容、密码及房间邀请信息。

---

## English · Release candidate

RC 7 lets you scroll over preferences without changing fonts, sizes, language or other values. Open dropdown lists still scroll independently.

RC 6 clears stale file selections on blank clicks, filename edits and folder changes.

RC 5 fixes clipped column headings and inline filename editors in the Open and Save dialogs. Folders can now be moved to the trash with confirmation.

RC 4 adds a full path preview, folder shortcuts and a confirmed Move to Trash action for closed projects. Windows file replacement retries transient access errors. Choose Save As if access remains blocked.

RC 3 keeps the order pane scrolled in place after moving or deleting orders. It preserves original headings in reading exports. Markdown import can optionally remove legacy order and note numbers.

**Back up before testing.** Opening a 2.x project leaves it untouched. Use **Ctrl+Shift+S** to save a separate copy first. Saving, creating a snapshot or enabling encryption writes a new container that 2.x cannot open. Keep the original. This candidate uses separate settings from 2.x.

- Store snapshots, images and text together in one .ofd. Compare revisions or restore a separate copy. Optional password encryption covers the project and its embedded history.
- Add images and tables from the Text panel. Press F11 for a full-screen image preview. Paste rectangular selections from spreadsheets.
- Click an order title and press Ctrl+C to copy a branch. Paste across tabs with Ctrl+V for siblings or Ctrl+Shift+V for children. After a move, save the destination before the source.
- Import Markdown or TOML with Ctrl+Shift+I. Use Ctrl+Shift+E to export, choose how to handle images or copy a prompt for an AI assistant.
- Each shared table locks as a single card. Use the same version for everyone. The host must save manually with Ctrl+S.
- Apply preferences without closing the dialog. Large outlines, tab switching and table edits have been optimized. Press F1 for hands-on examples.

Lost passwords cannot be recovered. Earlier copies, backups and plain-text exports remain unencrypted. Images can be added or replaced offline and are limited to 6 MiB and 24 megapixels each. Shared projects are limited to 2 MiB. Use [v2.2.4](https://github.com/DBCS5201314/order-flow/releases/tag/v2.2.4) for the stable release.
