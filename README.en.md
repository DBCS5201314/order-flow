<p align="center"><img src="assets/icons/order-flow.png" width="76" alt=""></p>

<h1 align="center">Order Flow · 条理条例</h1>

<p align="center">A free, open-source writing app. Outline on the left, draft in the middle, keep notes on the right.<br>
Work offline without an account. Share one project over your local network when you want to write together.</p>

**[Download stable](https://github.com/DBCS5201314/order-flow/releases/latest)** · [简体中文](README.md) · [Changelog](CHANGELOG.md) · [Report an issue](https://github.com/DBCS5201314/order-flow/issues) · [GPL-3.0-only](LICENSE)

![Fog Harbor with The midnight ferry selected, three scene cards in the center, and timeline and research notes on the right.](design/preview/en.png)

## Try 3.0 RC 6

Outline chapters on the left, arrange text, images and tables in the center, and keep notes on the right. Use **Versions** to save a snapshot, compare drafts or restore a separate copy. Optional encryption covers the project and its history.

- **Reuse a chapter.** Click an order title and press Ctrl+C. Switch tabs and paste with Ctrl+V for a sibling or Ctrl+Shift+V for a child.
- **Work with AI.** Press Ctrl+Shift+I to import a [Markdown example](examples/OrderFlow3.md). Use the [English prompt](assets/order-flow-en/SKILL.md) to generate compatible content.
- **Write together.** A table locks as one card during editing. All participants should use the same build. The host saves the shared project.

**Back up before testing.** Version 3 can open 2.x projects. Version 2 cannot read the new format. Use Ctrl+Shift+S to save a separate copy first. Lost passwords cannot be recovered. Markdown and TOML exports are unencrypted.

[Release notes](RELEASE_NOTES.md) · [Build guide](PREVIEW-3.md) · [Benchmarks](PERFORMANCE.md) · [Roadmap](ROADMAP.md)

## Stable · Download and run · [v2.2.4](https://github.com/DBCS5201314/order-flow/releases/tag/v2.2.4)

| Platform | Direct download | Launch |
| --- | --- | --- |
| Windows x64 | [EXE](https://github.com/DBCS5201314/order-flow/releases/download/v2.2.4/OrderFlow-2.2.4-Windows-x64.exe) | Run the single file. No Python installation needed. |
| Linux x86_64 · Beta | [tar.gz](https://github.com/DBCS5201314/order-flow/releases/download/v2.2.4/OrderFlow-Linux-x86_64.tar.gz) | Extract the full folder and run `Order Flow` inside it. |
| macOS Apple Silicon · Beta | [ZIP](https://github.com/DBCS5201314/order-flow/releases/download/v2.2.4/OrderFlow-macOS-arm64.zip) | For M-series Macs. Unzip and open the app. |
| macOS Intel · Beta | [ZIP](https://github.com/DBCS5201314/order-flow/releases/download/v2.2.4/OrderFlow-macOS-x86_64.zip) | For Intel Macs. Unzip and open the app. |

The macOS betas lack Apple Developer ID signing and notarization. macOS may block them. See the [platform notes in Chinese](DESKTOP.md).

## Try a scene from Fog Harbor

1. [Download the sample project](https://raw.githubusercontent.com/DBCS5201314/order-flow/main/examples/Fog%20Harbor.ofd) and open it with **Ctrl+O**. The first launch opens an English tutorial. Press **F1** to revisit it or change the language in **Settings**.
2. Select **The midnight ferry**, add a line to **Dialogue**, then switch to **The last crossing**. The middle panel changes with the scene while the timeline stays in view.
3. Save your own copy with **Ctrl+Shift+S**. Press **Ctrl+Shift+E** to export Markdown. [Read the sample export](examples/Fog%20Harbor.md).

| Goal | Format |
| --- | --- |
| Keep editing | **Ctrl+S** saves an `.ofd` project with its outline, cards, images and snapshots in the OFD 2 container |
| Share with readers or AI | [Markdown](MARKDOWN_EXPORT.md) keeps headings, text and notes and omits IDs and timers. Color markers are optional |
| Generate configuration files | [TOML export](CONFIG_EXPORT.md) detects value types automatically. [See an example](examples/configuration-demo.toml) |

Only `.ofd` files reopen as projects. Exporting leaves unsaved edits unsaved. New projects default to Documents/Order Flow. Settings, backups and recovery files live in local application data.

## Write together on a local network

Open **Connect** to host a collaborative or read-only room. Verify the certificate fingerprint over a trusted channel and send the password separately. Only one project is shared. Other tabs stay private. Hold **F8** for room status.

**The host must press Ctrl+S to save synced changes.** Autosave pauses for shared tabs and disconnected copies. Save a draft before rejoining. Hosts can change roles at any time. Administrators can edit even in read-only rooms. People can work on different cards simultaneously, with one editor per card. [Room guide in Chinese](LAN.md)

<details>
<summary>Editing tips and shortcuts</summary>

- Double-click a name or press F2 to rename. Click + to add or right-click + to delete. Drag the six-dot grip to reorder siblings.
- Double-click the height handle to restore automatic sizing. Adjust themes, fonts and layout in Settings.
- Use Ctrl+N/O/W to create, open or close tabs and Ctrl+Z/Y to undo or redo. Only the active foreground tab counts writing time. Previous tabs reopen by default.

</details>

## Run and build from source

On Windows, install **regular CPython 3.11–3.14 AMD64 x64** and run `scripts/build_windows.cmd`. It creates/checks the virtual environment, installs locked dependencies, runs tests, generates icons, builds both forms, and runs GUI/LAN smoke checks. Free-threaded, 32-bit and ARM64 builds are unsupported.

Use `dist/Order Flow.exe` by itself, or keep the entire `dist/Order Flow/` directory for the folder form. End users need no Python. Automatic desktop shortcut creation can be disabled in Preferences → Save.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m pytest -q
```

Create a compact source archive with `python scripts/package_source.py`. [GitHub Actions](https://github.com/DBCS5201314/order-flow/actions) · [Linux & macOS](DESKTOP.md)

[Tutorial](TUTORIAL.md) · [Tabs](TABS.md) · [Architecture](ARCHITECTURE.md) · [Windows checks](WINDOWS_ACCEPTANCE.md) · [Chinese documentation](README.md)

## License and credits

[GPL-3.0-only](LICENSE) · Order Flow is free to use. Donations are optional and currently unavailable. [DBCS5201314](https://github.com/DBCS5201314) directed the project, tested it and provided feedback. AI generated the project code. [Third-party licenses](THIRD_PARTY_NOTICES.md) apply to the respective components.
