# Order Flow 2.2.2

[简体中文](README.md) · [GPL-3.0-only](LICENSE) · [Issues](https://github.com/DBCS5201314/order-flow/issues)

Order Flow is free to use. Donations are optional and currently unavailable. [DBCS5201314](https://github.com/DBCS5201314) directed the project, tested it and provided feedback. AI generated the project code. [Third-party licenses](THIRD_PARTY_NOTICES.md) apply to the respective components.

A Windows three-panel editor for hierarchical orders, text cards and notes. Works offline by default, with multiple document tabs, English/Simplified Chinese, themes, backups/recovery and optional LAN collaboration or read-only sharing.

## Run and build

The first launch opens an editable English tutorial. Press **F1** to reopen it. Change language under Settings. Rename with a double-click/F2, add with +, right-click + to delete, and use the six-dot grip for dragging. Order dragging stays within siblings. Text wraps automatically; manually shortened editors scroll vertically.

Projects use `.ofd` (UTF-8 TOML internally). Markdown export is for reading/AI; TOML export creates ordinary configurations without changing the project. Neither replaces saving the `.ofd`. Editing time accrues only for the active tab while the application is foreground. Previous tabs reopen by default.

On Windows, install **regular CPython 3.11–3.14 AMD64 x64** and run `scripts/build_windows.cmd`. It creates/checks the virtual environment, installs locked dependencies, runs tests, generates icons, builds both forms, and runs GUI/LAN smoke checks. Free-threaded, 32-bit and ARM64 builds are unsupported.

Use `dist/Order Flow.exe` by itself, or keep the entire `dist/Order Flow/` directory for the folder form. End users need no Python. Automatic desktop shortcut creation can be disabled in Preferences → Save.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m pytest -q
```

The single Windows EXE GitHub workflow checks Python 3.12/3.14. Current workspace verification is Linux-based; actual Windows desktop behavior still requires Windows validation.

## LAN

Click Connect to manage a room; hold F8 to view the centered status peek beneath the title and release to dismiss. Five tabs cover creation, joining, members, chat and a connection guide. Only one chosen project is shared; private tabs stay private. Hosts and administrators manage structure and colors. Administrators can also edit in read-only rooms. Card locks apply to everyone. Position navigation, unread changes and session-only chat are available. Below the member list, the host can select a member and grant Administrator, Editor or Viewer access at any time. The list displays effective access under the current room mode.

Changes synced and Host has saved to disk are separate states. Local autosave is paused for shared tabs and disconnected copies; the host manually saves with Ctrl+S. Private tabs and recovery keep their existing settings. Ending sharing restores the host tab’s autosave preference with a fresh interval. Save a draft copy before manually rejoining after disconnects. Project format is 1 and LAN protocol is 3. See [LAN.md](LAN.md) for details.

## Source distribution

Run `python scripts/package_source.py` to create a compact source archive. It includes current code, tests, build inputs, licenses, guides and latest validation, excluding environments, build outputs and historical evidence. Historical screenshots, logs and retired design workflows have a separate archive.

The approved icon master is `design/icons/order-flow-master.png`. Its exporter preserves the artwork; the SVG embeds PNG rather than tracing new vector shapes. Native projects, tutorials, translations and license notices remain included.

[Chinese documentation](README.md) · [Current status](TASKS.md) · [Validation](reports/README.md) · [Architecture](ARCHITECTURE.md) · [Tutorial](TUTORIAL.md) · [Tabs](TABS.md) · [Markdown](MARKDOWN_EXPORT.md) · [TOML configuration](CONFIG_EXPORT.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)
