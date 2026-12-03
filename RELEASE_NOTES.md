# TaxClip v1.2.5

Quick paste, a redesigned window chrome, a new theme system with 21 themes, a unified dialog design, a new logo, and a Windows installer.

## Highlights

- **Quick paste:** press `Ctrl+Alt+V` and keep `Ctrl+Alt` held — every extra `V` steps back through your recent copies, and releasing the keys pastes the selected one (`Esc` cancels). `Alt+Shift+V` opens a picker next to the text cursor: arrow keys, mouse, `1`–`9` or type-to-search through the last 100 items. Both shortcuts and the number of items (2–20) are configurable in Settings.
- **Custom title bar:** the Windows caption is replaced with a theme-aware bar showing the current section (for example "TaxClip › Text"), an always-on-top pin, and minimize / maximize / close buttons. Dragging, edge resizing, Aero Snap, double-click maximize and the window shadow still work natively.
- **Theme picker with 21 themes:** themes are chosen from large preview tiles. A new **More themes** window adds 12 themes — Midnight Blue, Forest, Espresso, Wine, Lavender Night, Amber, Glacier, Coral, Olive (dark) and Sand, Mint, Dusty Rose (light) — plus a new **Graphite** (#151515) theme. Theme names no longer contain emoji.
- **Font selection:** pick any installed font for the whole interface (Settings › Appearance).
- **Unified dialog design:** Preview, Edit Note, Edit Reminder, Snippet, List and Drawing windows share one rounded, shadowed, theme-colored design with a custom header (icon, title, live subtitle, actions and a working X), drag-to-move, corner resize and `Esc` to close.
- **Redesigned reminder pop-up:** rounded card with an X and snooze chips. Choose where it appears (7 screen positions or a custom position you drag it to) and its entrance animation (slide, fade, pop, bounce or none), with a Preview button in Settings. Multiple reminders stack instead of overlapping and no longer block the app.
- **New logo** for the app window, taskbar, Start menu, startup shortcut, sidebar, About page and the executable.
- **Windows installer:** a setup wizard (Turkish/English) with Start menu and optional desktop shortcuts and a clean uninstaller.
- **English by default for non-Turkish users:** on first launch the app starts in the language chosen in the installer. The portable version follows the Windows display language (Turkish → Turkish, anything else → English). An existing language setting is never changed, and it can still be switched in Settings.

## Themes and appearance

- Theme switching no longer freezes the app: it took 1.5–3 s (the theme was applied twice and Settings' ~700 widgets were restyled) and now takes about 0.2 s; an unchanged theme is skipped entirely.
- Light themes are fully readable: monochrome icons now follow the theme color and update live on theme change; the search box text, the selected sidebar item, filter chips, view-mode buttons, sidebar count badges and the Settings navigation hover were fixed.
- Pop-ups, dialogs, the reminder card and toasts use the app's own background color for every theme (including Sunset's gradient).
- Removed the Ocean and Retro themes; anyone using them is moved to Default automatically.
- The loading skeleton cards follow the theme instead of a fixed navy blue.
- Code highlighting uses a light color scheme on light themes so keywords stay visible.
- Toast notifications ("Copied to clipboard" etc.) were redrawn as theme-colored pills with a status icon (success / delete / error) and a slide-and-fade animation.

## Settings

- Tray icon selection is a grid of icon cards instead of a drop-down; a "Custom icon" card picks your own file.
- Drop-downs show a down arrow; number fields have frameless, theme-colored arrows.
- "…" browse buttons were replaced by folder buttons aligned with their text fields; the hotkey clear buttons show only the round X.
- Toggle switches are visible on dark themes (they were white on white).
- Footer buttons are Turkish ("Varsayılana dön", "Tamam") when Turkish is selected.
- "Tray & Notifications" is renamed to **System Tray** (the `&` was being swallowed as a keyboard mnemonic, showing "Tepsi  Bildirim").
- New Behavior icon; the Bulk delete button matches the 2FA button size; the font list no longer shows a sample line.

## Cards and lists

- Notes, snippets and drawings now open a proper drop-down from the three-dot button (copy, edit, favorite, delete, copy drawing as image); right-click opens the same menu. Previously the button only opened the editor.
- List view: action icons no longer shrink to ~13 px, the type icon is aligned with the title, and image items show a small full thumbnail instead of a cropped strip.
- Edit dialogs use drawn line icons instead of emoji; the drawing editor uses the app's standard buttons and tool toggles (pen, eraser, stroke eraser, color, undo/redo with `Ctrl+Z`/`Ctrl+Y`, clear).

## Fixes

- **Opening Settings flashed about 127 small windows:** row labels were made visible before being attached to the dialog. They are now created inside their row; no stray windows remain.
- **Paste-last / paste-and-hide did not send `Ctrl+V` on 64-bit Windows** (the input structure had the wrong size). Fixed, and modifier keys still held from the shortcut are released first.
- Quick-paste writes to the clipboard are not added back to history as duplicates; held shortcuts no longer auto-repeat.
- Tooltip styling now runs only when a tooltip is shown instead of on every UI event.
- Images used by the stylesheets are generated as PNG, so they appear even where Qt's SVG image plugin is unavailable.
- The custom tray icon is no longer recolored by the light theme.

## Also included since v1.2.4

- **Mono (Black)** monochrome theme.
- Refreshed reminder cards and dialog with calendar, clock and repeat icons.

## Install

- **Installer:** download `TaxClip-v1.2.5-setup-x64.exe` and run it. Pick English or Turkish on the first screen; the app opens in the same language. It installs for the current user without administrator rights (all-users install is offered in the wizard). Your clipboard history in `%APPDATA%\TaxClip` is kept on update and uninstall.
- **Portable:** download `TaxClip-v1.2.5-windows-x64.zip`, extract it, and run `TaxClip.exe`.
- SHA-256 checksums are attached for both files.

For source installation:

```bash
pip install -r requirements.txt
python main.py
```

**Full Changelog:** https://github.com/Taxperia/TaxClip/compare/v1.2.4...v1.2.5
