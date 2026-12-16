# TOML 配置导出 / TOML Configuration Export

选择 **文件 → 导入与导出 → 导出当前项目 → TOML / File → Import and export → Export current project → TOML**，另选一个输出路径。无需先保存项目，导出当前标签页的全部内容，包括折叠卡片和子条例。

这是一份独立配置文件：不改变三栏布局、卡片正文、项目路径、保存状态、撤销历史或其他标签。原来的 Ctrl+S 仍保存完整 .ofd 项目。默认输出名为 `项目名.toml`，禁止覆盖任何已打开项目或内置教程。已有其他配置由文件选择框确认覆盖；写入失败保留旧文件。

按 Ctrl+Shift+I 并选择 TOML，可将配置导入新标签页。Ctrl+Shift+E 直接进入导出模式。导出时请检查便签和图片选项，图片默认略过。

## 映射规则

- 条例名称 → TOML 表名；父子条例 → 嵌套表。
- 条例直接关联的文本框名称 → 键名；正文 → 自动识别类型的值。
- 便签 → 固定的顶层 `[notes]` 表，便签名称为键。无便签时省略。
- 名称中的点、空格、中文和引号作为名称本身处理，自动正确转义；例如 `证书.路径` 是一个键，不会拆成两级。
- 省略内部 UUID、元信息、颜色、展开状态、编辑器高度和计时。界面语言不改变配置名称或值。
- 同一表内重名键、同一父级下重名条例、键和子表同名，以及顶层 `notes` 条例与便签表冲突时，中止导出并显示冲突路径。不会自动改名、合并或覆盖数据。

## 自动识别值

整段正文能解析为一个合法 TOML 值时，使用对应类型：整数、浮点数、布尔、数组、内联表、日期、时间、日期时间或显式引号字符串。否则将完整正文保存为字符串，保留空白、换行、Emoji 等原始内容。

| 正文 | 导出类型 |
|---|---|
| `8080` | 整数 |
| `true` | 布尔值（必须小写） |
| `[1, 2, 3]` | 数组 |
| `{ host = "localhost", port = 8080 }` | 内联表 |
| `2026-12-10` | 日期 |
| `"8080"` | 字符串 `8080` |
| `00123` | 字符串，保留前导零 |
| 普通文字或多行说明 | 字符串 |

不会从正文中截取一部分值；`1` 后另起一行写 `other = 2` 会整体成为字符串，不会新增配置键。要强制数字、布尔或日期为字符串，请使用 TOML 引号，例如 `"true"`。TOML 允许的数值后注释按 TOML 语法解析。格式不合法的值会按字符串导出，不会猜测修复。

例：根条例 `server` 下两个文本框 `host` / `port` 的正文为 `localhost` / `8080`，子条例 `tls` 下 `enabled` 为 `true`：

```toml
[server]
host = "localhost"
port = 8080

[server.tls]
enabled = true
```

导出结果为 UTF-8 标准 TOML，可交给其他程序使用；它不是 Order Flow 项目存档，不能通过普通“打开”恢复为卡片。目标程序仍决定支持哪些键和值类型。

## English

Use **File → Import and export → Export current project → TOML**. Orders become nested tables, text card titles become literal keys, and bodies become values. Notes use the reserved top-level `[notes]` table. Duplicate keys, duplicate sibling tables and key/table collisions stop the export with a path; nothing is silently overwritten.

A body that parses as exactly one TOML value keeps that type. Otherwise its complete text becomes a string. Write `"8080"` to force a string; `00123` also stays a string because it is not a valid TOML integer. Additional assignments or table declarations inside a body are never executed as configuration structure.

Collapsed cards are included. Check the notes and image options before exporting. Images are skipped by default. Press Ctrl+Shift+I and select TOML to import into a new tab. Layout, colors, IDs, timestamps and editing duration are omitted. The UTF-8 export is atomic and does not change the project, tabs, layout, undo history or save state. Ctrl+S still saves the original project. Ordinary exported configurations cannot be opened as Order Flow project files.
