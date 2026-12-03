# Security Policy

TaxClip sees everything you copy — passwords, tokens, personal messages. We treat security reports as the highest-priority work on the project.

## Supported versions

Only the latest release receives security fixes. Please update before reporting.

| Version | Supported |
|---------|-----------|
| 1.2.x (latest) | ✅ |
| 1.1.x and older | ❌ |

## Reporting a vulnerability

**Please do not open a public issue for security problems.** Report privately through either channel:

1. **GitHub private report (preferred):** [Report a vulnerability](https://github.com/Taxperia/TaxClip/security/advisories/new) on the repository's *Security* tab.
2. **E-mail:** taxperia@miyotu.com, with the subject line `TaxClip security`.

Include as much of the following as you can:

- TaxClip version (Settings › About) and Windows version
- Installer, portable or source build
- What the issue is and what an attacker could achieve with it
- Step-by-step reproduction, a proof of concept, or a sample file
- Any suggested fix

### What happens next

| Step | Target time |
|------|-------------|
| Acknowledgement of your report | within 3 days |
| First assessment and severity | within 7 days |
| Fix released for critical / high issues | within 30 days |

We will keep you updated, credit you in the release notes if you wish, and coordinate the disclosure date with you. Please give us a reasonable time to ship a fix before publishing details, and do not access, modify or delete other people's data while testing.

## Scope

**In scope**

- The TaxClip application, installer and portable package published in [Releases](https://github.com/Taxperia/TaxClip/releases)
- Source code in this repository
- Handling of clipboard data, the local database, settings and secrets
- Encryption, lock (Windows Hello / TOTP), sensitive-data detection and secret mode
- The update check, Google Drive sync and item sharing

**Out of scope**

- Attacks that need an attacker who is already running code as your Windows user or as administrator (they can read the clipboard directly)
- Vulnerabilities in third-party services (Google Drive, GitHub) themselves
- Social engineering and physical access to an unlocked computer
- Missing hardening with no demonstrated impact

## How TaxClip protects your data

- **Local first.** History, notes and settings are stored only in `%AppData%\TaxClip`. Nothing is sent anywhere unless you enable Google Drive sync or share an item yourself.
- **Encryption at rest (optional).** Clip contents can be encrypted with AES-256-GCM; the key is derived from your password with PBKDF2-HMAC-SHA256 (210,000 iterations). Only a verifier is stored, never the password.
- **Protected secrets.** API keys and OAuth secrets are kept out of `settings.json` and stored with Windows DPAPI, tied to your Windows account.
- **Sensitive data.** Passwords, credit card numbers, IBANs, API tokens and similar content are detected and masked. Password managers (KeePass, KeePassXC, 1Password, Bitwarden, LastPass) are ignored by default, and the clipboard can be cleared automatically.
- **Secret mode.** Capture can be paused for 5, 15 or 30 minutes or until restart.
- **App lock.** The window and sensitive items can be locked behind Windows Hello or a TOTP authenticator.
- **Safe updates.** Downloaded updates are verified against a published SHA-256 checksum before they are used.
- **Safe code paths.** No `shell=True`, `eval`, `exec` or `pickle`; all SQL queries are parameterised.

## Dependencies and code scanning

- All Python dependencies are pinned in [`requirements.txt`](requirements.txt). They are reviewed and upgraded manually when security advisories are published.
- [CodeQL](https://github.com/Taxperia/TaxClip/actions/workflows/codeql.yml) scans the code on every push to `main` and weekly.
- Every release download is published with a `.sha256` file. Verify a download in PowerShell with:

  ```powershell
  Get-FileHash .\TaxClip-v1.2.5-setup-x64.exe -Algorithm SHA256
  ```

  The hash must match the matching `.sha256` file on the release page.

Thank you for helping keep TaxClip and its users safe.
