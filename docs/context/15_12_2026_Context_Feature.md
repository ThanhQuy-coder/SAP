# SAP — Feature Context & Architecture Snapshot for AI Collaboration

* **Snapshot Date:** 2026-12-15 (`15_12_2026_Context_Feature.md`)
* **Project:** **SAP** — Local-First Multi-App Desktop Work Platform (`Notepad`, `Vault`, `Scratchpad`)
* **Target Platform:** **Windows 10 / Windows 11 (x64)** (`windows-latest` primary target)
* **Future Platforms (Out of Current Scope / Backlog):** macOS & Linux (`posix_clipboard.py` kept as dormant adapter stub; non-Windows CI release builds moved to Future Expansion)
* **Stack:** Python `3.12+`, `uv`, `PySide6-Essentials` (Qt6 + pure QSS, zero GPLv3 UI libs, zero `QtWebEngine`/`QtPdf`/`QtNetwork`), `cryptography`, `argon2-cffi`, `zxcvbn`, `markdown-it-py`, `openpyxl`, `msoffcrypto-tool`, `PyInstaller --onedir` (`< 60 MB` portable ZIP).

> **Purpose of this file:** Paste or attach this document to any AI LLM (browser or IDE) so it understands SAP's complete implemented feature set, strict Clean Architecture boundaries, security invariants, UI conventions, and Windows-only product focus when collaborating on future features or reviews.

---

## 1. Platform Scope & Architectural Invariants

### 1.1. Modular Hybrid Clean Architecture (`src/sap/`)
```text
main.py (Composition Root, CLI, Windows AppUserModelID, Single-Instance IPC)
  └── platform/ (MainShellWindow, ActivityRail, ModuleRegistry, CommandPalette, HelpDialog, Explorer, IPC)
        ├── Vault Module: presentation/ ──▶ application/ ──▶ core/ ◀── infrastructure/
        ├── apps/notepad: presentation/ ──▶ application/ ──▶ core/ ◀── infrastructure/
        └── apps/scratchpad: presentation/ ──▶ core/
```

### 1.2. Hard Invariants (Must Never Be Violated)
1. **Strict Zero-Bridge Isolation:**
   * `src/sap/apps/notepad/` and `src/sap/apps/scratchpad/` MUST NEVER import `sap.core.crypto`, `sap.core.password`, `sap.core.models`, `sap.application.auth_service`, `sap.application.entry_service`, `sap.application.session_state`, `sap.infrastructure.database`, `sap.infrastructure.os_clipboard`, `sap.infrastructure.os_security`, `sap.infrastructure.excel`, `sap.infrastructure.cloud`, or `sap.platform.vault_module`.
   * Vault lock events (`Win+L`, Sleep, `Ctrl+L`, `Ctrl+Alt+L`, idle timeout, minimize) ONLY wipe Vault RAM (`DEK`) and lock `VaultModule`; Notepad tabs, drafts, and Scratchpad buffers stay 100% intact.
2. **Pure Core Layers:** `src/sap/core/` and `src/sap/apps/*/core/` contain pure Python only (zero `PySide6`, `sqlite3`, `ctypes`, `openpyxl`, `msoffcrypto`, or OS I/O).
3. **Zero Plaintext Leak (Vault):** Never log or write `Master Password`, `Recovery Key`, `DEK`, `KEK`, entry secrets, or raw `.xlsx` to logs or `%TEMP%`.
4. **Bundle Budget & Toolchain:** `PySide6-Essentials` + PyInstaller `--onedir` portable ZIP must remain `< 60 MB` and pass `--smoke`. All UI text must use bilingual i18n keys (`vi.json` and `en.json` with 100% key parity).

---

## 2. Implemented Features by Module

### 2.1. Platform Shell (`src/sap/platform/` & `src/sap/presentation/`)
* **Unified Shell & Activity Rail:** Left vertical navigation rail switching between `Notepad`, `Vault`, and `Scratchpad` (`Ctrl+1`, `Ctrl+2`, `Ctrl+3`) without disturbing background state.
* **Windows Brand Identity & Icon:** Uses bundled `src/sap/assets/icons/app_sap.ico` for window/taskbar icon (`SetCurrentProcessExplicitAppUserModelID("SAP.WorkPlatform.Desktop")`), `MainShellWindow`, `SAP.exe` PE icon in `pyinstaller.spec`, and Windows Explorer `"Open with SAP Notepad"` context-menu `Icon` value (`SHChangeNotify` icon cache refresh).
* **Global Command Palette (`Ctrl+Shift+P`):** Fuzzy search across Shell commands and dynamic module commands.
* **Live Theme & Language Switching:** Instant toggle between Dark (`dark.qss`) and Light (`light.qss`) themes and Vietnamese (`vi`) / English (`en`) locales via `Translator` without restarting.
* **In-App Bilingual User Guide (`HelpDialog`, `F1` / `?` button):** 5-tab offline documentation (`Quick Start`, `Notepad & Markdown`, `Password Vault`, `Dev Scratchpad`, `Shortcuts & Windows Data Paths`).
* **Single-Instance IPC & CLI (`platform/ipc.py`, `main.py`):** Authenticated loopback TCP IPC (`%LOCALAPPDATA%\SAP\run\ipc.json`, zero `QtNetwork`); forwards `SAP.exe <files>` / `--app <module>` to the running instance without disturbing Vault lock state.
* **Windows Explorer Context Menu (`platform/win32_assoc.py`):** Opt-in HKCU (no Admin) registration for *"Open with SAP Notepad"* on `.md`, `.markdown`, and `.txt`.
* **Platform Settings (`settings_dialog.py`):**
  * Tab 1 (*Appearance · Locking*): Language, Theme, Startup module (`last_used` / `notepad` / `vault`), Vault auto-lock minutes (`1–30`), Clipboard auto-clear (`10–60s`), Lock on minimize, Toggle `Scratchpad`.
  * Tab 2 (*Crypto · Backup*): Keeps scrolling/UI active when Vault is locked with a clear info banner + *"Unlock Vault Now"* button instead of disabling the entire tab; when unlocked, exposes Cipher switch + `Re-encrypt All`, Master Password change + DEK rotation, Encrypted `.vault` backup, RAM-only `.xlsx` export, and Windows DPAPI Quick Unlock.
  * Tab 3 (*Notepad*): Font family/size, Tab width, Default view mode (`edit`/`split`/`preview`), Word wrap, Line numbers, Auto-pair, Restore session, **Auto-Save toggle & delay (`3–5` seconds)**, and Windows HKCU Open-With registration.
* **Floating Toast Notification (`FloatingToast`):** Non-blocking bottom-right overlay with auto-dismiss (~4.5s) and *"Open Folder"* (reveals exported file in Windows Explorer) used across Notepad HTML/PDF exports and Vault `.vault`/`.xlsx` exports.

---

### 2.2. SAP Notepad (`src/sap/apps/notepad/`)
* **Multi-Tab Text & Markdown Workspace:**
  * Supports `.txt`, `.md`, `.markdown`, `.mdown` (rejects binary files via null-byte guard).
  * Detects and preserves encodings (`UTF-8`, `UTF-8 BOM`, `UTF-16 LE/BE`, `CP1252`, `Latin-1`) and line endings (`CRLF`/`LF`) with clickable Status Bar selectors.
  * Drag & drop files, tab reordering, double-click tab bar for new tab, reopen closed tab (`Ctrl+Shift+T`), switch tabs (`Ctrl+Tab` / `Ctrl+Shift+Tab`).
* **Word-Like Tab & Smart Markdown Editing (`PlainCodeEditor`):**
  * Deep Microsoft-Word-style Tab stops (`~1.27 cm` / `>= 48px` at default font size).
  * Pressing `Tab` indents paragraphs/list items cleanly with `\t`; `Shift+Tab` outdents `\t` or spaces; toolbar includes `Tab` and `Shift+Tab` buttons.
  * Smart newline (`Enter`) continuation for `- `, `* `, `+ `, `1. `, `- [ ] `, `> `; `Ctrl+Enter` toggles task checkbox (or exits a fenced code block when inside one); auto-pairing and selection wrapping (`Ctrl+B`, `Ctrl+I`, ``Ctrl+` ``, `Ctrl+K`), move lines (`Alt+Up`/`Alt+Down`), duplicate line (`Ctrl+Shift+D`), zoom (`Ctrl+=`/`-`/`0`, `Ctrl+Wheel`).
  * **Combinatorial Layer & Auto-Renumbering Engine (`core/markdown_editing.py`, `markdown_highlighter.py`):** Clean orthogonal decomposition of `indent + quote + heading/list/task` preventing prefix stacking (`> 1. - [ ]` eliminated); automatic sibling renumbering on mid-list `Enter`, empty-item mid-list exit, and `Tab`/`Shift+Tab` nesting/unnesting; **Code Block** toolbar button inserts clean multi-line ```` ```\n\n\n``` ```` blocks below active lines (wrapping selections cleanly or unwrapping on re-toggle), while `Enter` inside fenced blocks preserves indentation without triggering Markdown markers; non-overlapping highlighter protects `` `code` `` and link URLs from italic/pipe interference.
  * Crisp `currentColor` SVG icons for Dark & Light themes across all ribbon controls (`Task` via `task_check.svg`, `Link` via `link.svg`, `Table` via `table.svg`, `Indent`, `Outdent`).
* **Auto-Save (`3–5s`) & Silent Save on Exit:**
  * Configurable `auto_save` toggle (default `True`) and `auto_save_interval_seconds` (`3–5s`, default `4s`) in Settings, Status Bar toggle chip, and `More` menu.
  * Automatically atomically writes dirty disk-backed files to disk after pausing typing and flushes session drafts.
  * **Silent Save Before Close (`can_close` / `shutdown`):** Saves all modified disk-backed files atomically on app exit with zero confirmation dialogs; untitled drafts persist in `session.json` (when `restore_session` is enabled) or silently save to `%LOCALAPPDATA%\SAP\notepad\autosave\` (when `restore_session` is disabled).
* **Location Tracking & Windows File Explorer Sidebar (`workspace_sidebar.py`, `platform/explorer.py`):**
  * Notepad Location Bar above editor displays current note's parent folder path + *Copy Path*, *Locate* (mounts/highlights in Sidebar), and *Explorer* (`explorer.exe /select,<file>`).
  * Sidebar *Files* tab acts as an embedded Windows File Explorer (`include_all_files=True`): shows full root path, *Up 1 Level* (`Alt+Up`) button, double-click folder drill-down, quick path jump, *Locate current note*, *Open in Windows Explorer*, tree filter, `+ File` / `+ Folder`, **inline `F2` rename** (live-updating matching open tabs cleanly), **Recycle Bin `Delete`** (`SHFileOperationW` `FOF_ALLOWUNDO` via confirmation), and opening non-`.txt`/`.md` files on double-click/`Enter` via Windows default app (`os.startfile`).
* **Pure-Qt6 Split Live Preview & Exporters (`markdown_renderer.py`, `markdown_preview.py`, `exporters.py`):**
  * `Edit | Split | Preview` modes (`Ctrl+\`) with relative scroll sync and async `QThreadPool` rendering for files `> 1 MB`.
  * Offline XSS & privacy guard: strips `<script>`/`<iframe>`/`on*`/`javascript:` and blocks remote `http/https` image loads in `QTextBrowser`.
  * Preserves Word-style leading `\t` paragraph indentation (`margin-left: 48px` / `36pt` per tab) without turning indented prose into code blocks (fenced ```` ``` ```` blocks preserved).
  * Renders unordered/ordered lists via borderless Qt layout tables with `48px` (`~1.27 cm`) marker-to-text gap; renders Task Lists (`- [ ]` / `- [x]`) **without bullet dots** using modern **Task Cards** (`table.md-task-card` with colored left accent stripe, crisp vertically centered `☐` / `☑`, and muted strikethrough `.task-done-text` on completed items).
  * **PDF Export (`QPdfWriter`):** Atomic write with standardized print typography (`Heading 1 = 16pt`, `Heading 2..6 = 14pt`, `Normal text = 13pt`) + `FloatingToast` completion banner.
* **Productivity Panels:** Collapsible Sidebar (*Notes* cards with live filter, *Files* tree, *Outline* `H1–H6`, async *Find in Files* `Ctrl+Shift+F`), inline Find/Replace Regex (`Ctrl+F` / `Ctrl+H`), External File Watcher banner (`Reload` / `Keep`).

---

### 2.3. SAP Password Vault (`src/sap/core/`, `application/`, `infrastructure/`, `presentation/views/`)
* **Cryptography & Envelope Encryption:** `Argon2id` (`64 MiB`, `t=3`, `p=4`, bounded `KdfParams` anti-DoS + baseline floor), `AES-256-GCM` & `ChaCha20-Poly1305` AEAD agility (key-bound `AeadCipher` MAC), 12-byte CSPRNG nonces (non-zero), canonical AAD (delimiter-validated), 256-bit `DEK` in `bytearray(32)` wiped via `ctypes.memset` on lock/exit, 32-char Crockford Base32 Recovery Key, Keyfile 2FA.
* **SQLite Blind Storage:** All sensitive fields encrypted inside `encrypted_blob`; `PRAGMA secure_delete=ON`, `WAL`, `synchronous=FULL`, `wal_checkpoint(TRUNCATE)`.
* **Windows Security Integration:** Win32 Clipboard exclusion (`ExcludeClipboardContentFromMonitorProcessing`, `CanIncludeInClipboardHistory = 0`, `CanUploadToCloudClipboard = 0`) + 20s SHA-256 Smart Auto-Clear (including Recovery Key copy); zero-reveal saved passwords & blocked manual `Ctrl+C`/selection (enforcing UI Copy buttons including *Copy Notes*); `WM_WTSSESSION_CHANGE` (`Win+L`) & `WM_POWERBROADCAST` (Sleep) auto-lock; Windows DPAPI Quick Unlock (`CryptProtectData`, **default OFF** via `vault.quick_unlock_enabled = false`, opt-in with security warning + Master Password verification, revoked on Recovery/DEK rotation) with **2-minute (`120s`)** Master Password re-auth window gating TOTP, Secure Notes, Entry Edit, and secret copy.
* **Vault Management, Account Details & Per-Action Key Re-Auth:** Multi-Vault, Custom Categories, RFC 6238 TOTP 2FA, CSPRNG Password + Diceware Generator, `zxcvbn` Strength Meter, Health Audit Dashboard (weak/reused/stale >365d), Google Drive Sync (`drive.file`, 5-version rotation), Encrypted `.vault` backup/import & RAM-only OOXML Agile AES-256 `.xlsx` export (zero `%TEMP%`) with `FloatingToast`. `MainVaultView` renders structured Account Details (field labels, Category/Favorite/Tag chips, empty-field placeholders, Created/Updated/Password-Updated/Cipher metadata card) and enforces fresh per-action Master Password (+ Keyfile 2FA) verification via `AuthService.require_master_password` for Password/TOTP edits, Move to Trash, Permanent Deletion, and Empty Trash (across all Vault sessions), alongside a non-blocking ~10s instant Undo banner and zero-reauth Trash Restore.

---

### 2.4. Dev Scratchpad (`src/sap/apps/scratchpad/`)
* Toggleable lightweight offline utility module (`settings.platform.enabled_modules`): JSON Format/Minify, Base64 UTF-8, URL Encode/Decode, UUID v4, Unix Timestamp converter, SHA-256 / SHA-512 hash, Swap Output -> Input.

---

## 3. Configuration & Data Layout (Windows)

* **Settings (`%LOCALAPPDATA%\SAP\config\settings.json`, Schema v2):**
  * `language` (`"vi"` / `"en"`), `theme` (`"dark"` / `"light"`)
  * `platform`: `startup_module`, `last_active_module`, `single_instance`, `enabled_modules`
  * `vault`: `recent_vaults`, `auto_lock_minutes` (1–30), `clipboard_clear_seconds` (10–60), `lock_on_minimize`, `quick_unlock_enabled` (default `false`)
  * `notepad`: `font_family`, `font_size`, `tab_size`, `word_wrap`, `show_line_numbers`, `auto_pair`, `default_view_mode`, `restore_session`, `auto_save` (`bool`, default `true`), `auto_save_interval_seconds` (`3–5`, default `4`), `large_file_preview_limit_bytes`, `recent_files`, `recent_folders`
* **Data Paths:**
  * Vaults: `%LOCALAPPDATA%\SAP\vaults\`
  * DPAPI Quick Unlock: `%LOCALAPPDATA%\SAP\quick_unlock\`
  * Notepad Sessions & Drafts: `%LOCALAPPDATA%\SAP\notepad\sessions\`
  * Notepad Untitled Exit Autosave (when `restore_session=false`): `%LOCALAPPDATA%\SAP\notepad\autosave\`
  * IPC Descriptor: `%LOCALAPPDATA%\SAP\run\ipc.json`
  * Redacted Logs: `%LOCALAPPDATA%\SAP\logs\sap.log`

---

## 4. Verification Gates
* `uv run ruff check .` & `uv run ruff format --check .`
* `uv run mypy src tests packaging/build.py` (`strict = true`)
* `QT_QPA_PLATFORM=offscreen uv run pytest` (plus `>= 95%` coverage on `src/sap/core/crypto` & `src/sap/infrastructure/database`)
* `uv run python packaging/build.py` (Windows `--onedir` portable ZIP `< 60 MB` + `SAP.exe --smoke`)
