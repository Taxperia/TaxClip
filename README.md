<div align="center">

<img src="assets/icons/logo_256.png" alt="TaxClip logo" width="128" height="128">

# TaxClip

**A modern clipboard manager for Windows.**
Every copy saved, searchable and one shortcut away — plus notes, reminders, snippets, lists and drawings.

[![Latest release](https://img.shields.io/github/v/release/Taxperia/TaxClip?style=flat-square&color=22c55e&label=release)](https://github.com/Taxperia/TaxClip/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/Taxperia/TaxClip/total?style=flat-square&color=0ea5e9)](https://github.com/Taxperia/TaxClip/releases)
[![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4?style=flat-square&logo=windows&logoColor=white)](#requirements)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](#run-from-source)
[![PySide6](https://img.shields.io/badge/Qt-PySide6-41CD52?style=flat-square&logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)

[**Download**](https://github.com/Taxperia/TaxClip/releases/latest) ·
[Features](#features) ·
[Screenshots](#screenshots) ·
[Shortcuts](#keyboard-shortcuts) ·
[Security](SECURITY.md)

<br>

<img src="docs/images/demo.gif" alt="TaxClip demo" width="880">

<sub>▶ <a href="docs/media/taxclip-demo.mp4">Watch the demo in HD (MP4, 40 s)</a></sub>

</div>

---

## Features

<table>
<tr>
<td width="50%" valign="top">

### 📋 Clipboard history
Text, HTML, images and copied files are saved to a local database the moment you copy them. Smart cards recognise links, colors, JSON, code, e-mail addresses, phone numbers, Markdown and Base64 and offer matching actions.

</td>
<td width="50%" valign="top">

### ⚡ Quick paste
Hold <kbd>Ctrl</kbd>+<kbd>Alt</kbd> and tap <kbd>V</kbd> to step back through recent copies — release to paste. <kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>V</kbd> opens a picker next to the text cursor with arrow keys, mouse, <kbd>1</kbd>–<kbd>9</kbd> and type-to-search.

</td>
</tr>
<tr>
<td valign="top">

### 🗂️ More than a clipboard
Notes, reminders with snooze and repeat, code snippets with syntax highlighting, to-do lists, drawings and screen recording — all in the same window.

</td>
<td valign="top">

### 🔍 Find anything
Fuzzy search, filters by type, tag and source app, favorites, grid and list views, and OCR to pull text out of images and screen regions.

</td>
</tr>
<tr>
<td valign="top">

### 🎨 21 themes, any font
Dark, light and colorful themes chosen from live previews, a custom title bar with an always-on-top pin, and any installed font for the whole interface.

</td>
<td valign="top">

### 🔒 Private by default
Optional AES-256-GCM encryption, sensitive-data masking, ignored apps (password managers by default), auto-clear, secret mode, Windows Hello and TOTP lock.

</td>
</tr>
</table>

## Screenshots

<p align="center">
  <img src="docs/images/hero.png" alt="TaxClip main window" width="900">
</p>

<details open>
<summary><b>Quick paste — cycle and picker</b></summary>
<br>
<p align="center"><img src="docs/images/quick-paste.png" alt="Quick paste cycle and picker" width="900"></p>
</details>

<details open>
<summary><b>Notes, reminders, snippets and lists</b></summary>
<br>
<p align="center"><img src="docs/images/sections.png" alt="Notes, reminders, snippets and lists" width="900"></p>
</details>

<details>
<summary><b>Themes</b></summary>
<br>
<p align="center"><img src="docs/images/themes.png" alt="TaxClip themes" width="900"></p>
<p align="center"><img src="docs/images/light-theme.png" alt="Light theme" width="760"></p>
</details>

<details>
<summary><b>List view, preview and reminder pop-up</b></summary>
<br>
<p align="center"><img src="docs/images/list-view.png" alt="List view" width="760"></p>
<p align="center"><img src="docs/images/preview.png" alt="Preview window" width="640"></p>
<p align="center"><img src="docs/images/reminder-popup.png" alt="Reminder pop-up" width="560"></p>
</details>

<details>
<summary><b>Settings</b></summary>
<br>
<p align="center"><img src="docs/images/settings-appearance.png" alt="Appearance settings" width="760"></p>
</details>

## Download

| File | Description |
|------|-------------|
| `TaxClip-vX.Y.Z-setup-x64.exe` | **Recommended.** Installer in English or Turkish — the app starts in the language you pick. No administrator rights needed. |
| `TaxClip-vX.Y.Z-windows-x64.zip` | Portable version. Extract and run `TaxClip.exe`; it follows the Windows display language. |

Get both from the **[latest release](https://github.com/Taxperia/TaxClip/releases/latest)**. Every file has a `.sha256` checksum next to it.

Your history lives in `%AppData%\TaxClip` and is kept when you update or uninstall.

### Requirements

- Windows 10 or 11 (64-bit)
- Optional: [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) for text recognition

## Keyboard shortcuts

| Shortcut | Action |
|----------|--------|
| <kbd>Win</kbd>+<kbd>V</kbd> | Open TaxClip (falls back to <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>V</kbd> if Windows reserves it) |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>V</kbd> (hold, tap <kbd>V</kbd>) | Cycle through recent copies, release to paste |
| <kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>V</kbd> | Quick paste picker next to the cursor |
| <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>S</kbd> | Screenshot |
| <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>T</kbd> | OCR from a screen region |

Inside the window: <kbd>↑</kbd>/<kbd>↓</kbd> select · <kbd>Enter</kbd> copy · <kbd>Ctrl</kbd>+<kbd>Enter</kbd> paste · <kbd>Ctrl</kbd>+<kbd>F</kbd> / <kbd>Ctrl</kbd>+<kbd>K</kbd> search · <kbd>Ctrl</kbd>+<kbd>P</kbd> pin · <kbd>Delete</kbd> delete · <kbd>Alt</kbd>+<kbd>1</kbd>–<kbd>9</kbd> quick pick · <kbd>Esc</kbd> close.

Every global shortcut can be changed in **Settings › General**.

## Run from source

```bash
git clone https://github.com/Taxperia/TaxClip.git
cd TaxClip
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Python 3.10 or newer is required.

### Build the executable and installer

```bash
pip install pyinstaller
pyinstaller TaxClip.spec --noconfirm
```

The app is written to `dist\TaxClip\`. To build the installer, install [Inno Setup 6](https://jrsoftware.org/isinfo.php) and run:

```bash
ISCC.exe /DAppVersion=1.2.5 installer\TaxClip.iss
```

## Data and privacy

| Data | Location |
|------|----------|
| Database | `%AppData%\TaxClip\taxclip.db` |
| Settings | `%AppData%\TaxClip\settings.json` |
| Protected secrets | `%AppData%\TaxClip\settings.secrets` (Windows DPAPI) |
| Start with Windows | `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` → `TaxClip` |

TaxClip works offline. Nothing leaves your computer unless you turn on Google Drive sync or share an item yourself. See [SECURITY.md](SECURITY.md) for the security model and how to report a vulnerability.

## Contributing

Bug reports and ideas are welcome — please use the [issue templates](https://github.com/Taxperia/TaxClip/issues/new/choose). Read [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md) first.

## License

TaxClip is source-available under the [Miyotu Software License](LICENSE.md): free for personal and educational use; commercial use, resale and re-licensing are not permitted. Attribution to Miyotu is required.

<div align="center">
<br>
<img src="assets/icons/logo_256.png" alt="" width="40"><br>
<sub>Made by <a href="https://miyotu.com">Miyotu</a></sub>
</div>
