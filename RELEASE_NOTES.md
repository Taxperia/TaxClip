# TaxClip v1.2.6

A rebuilt drawing editor, a new snippet editor, compact reminders, a complete English interface, and stronger protection for sensitive data.

## Highlights

- **New drawing editor:** seven pens (pen, pencil, marker, highlighter, brush, spray, dashed), ten shapes (line, arrow, rectangle, rounded rectangle, ellipse, triangle, diamond, star, heart, speech bubble), text, shape fill, quick colors and a thickness slider. Hold `Shift` to keep proportions.
- **New snippet editor:** a large title, tag chips, and a code area with line numbers, syntax highlighting, line wrap and one-click copy. `Ctrl+S` saves.
- **Compact reminders:** shorter cards in two columns, 12 per page, sorted by reminder time.
- **Complete English interface:** menus, dialogs, tooltips and messages that were still in Turkish are now translated.
- **Microsoft Store support:** TaxClip can now be packaged as an MSIX. In the Store version, Windows startup is off by default and updates come from the Store.

## Security and privacy

- Copies made by password managers, and copies marked as private by the source app, are no longer saved to history, even if another window is in front.
- Masking now covers IBANs with spaces, passwords with several words, private keys, and GitHub, GitLab, AWS, Google, Slack, Stripe and JWT tokens.
- Automatic clipboard clearing also works for text that was masked or blocked.
- With encryption on, card names, tags and collection names are encrypted too. Nothing is stored in plain text if the encryption key is missing.
- A damaged settings file no longer turns off encryption or 2FA. Settings are written safely and restored from a backup copy.
- The idle lock now works with 2FA or the encryption password.
- TaxClip warns before exporting or uploading an unencrypted backup.
- The Windows Hello option was removed because it did not provide real verification. Use 2FA or the encryption password instead.

## Fixes

- **Erase stroke works again,** including on drawings that were saved and reopened. In drawings from older versions, lines that touch each other are erased together.
- Drawing previews fill the card instead of showing a tiny image.
- The most recently added favorite always appears first.
- Instant Replay clips no longer end with a corrupted frame.
- Sidebar counters use a larger, more readable font.
- Page counts for notes and reminders update after adding or deleting items.
- The updater picks the checksum that belongs to the installer.

## Known limitations

- The installer is not code-signed yet, so the built-in updater does not install updates automatically. Download new versions from the Releases page.
- Video recording and Instant Replay need FFmpeg, and OCR needs Tesseract.

## Install

- **Installer:** download `TaxClip-v1.2.6-setup-x64.exe` and run it. Your clipboard history in `%APPDATA%\TaxClip` is kept on update and uninstall.
- **Portable:** download `TaxClip-v1.2.6-windows-x64.zip`, extract it, and run `TaxClip.exe`.

For source installation:

```bash
pip install -r requirements.txt
python main.py
```

**Full Changelog:** https://github.com/Taxperia/TaxClip/compare/v1.2.5...v1.2.6
