# SAP — Feature Context & Architecture Snapshot for AI Collaboration (`V1.2.0`)

* **Snapshot Date:** 2026-12-18 (`18_12_2026_Context_Feature.md`)
* **Version:** `V1.2.0`
* **Project:** **SAP** — Local-First Multi-App Desktop Work Platform (`Notepad`, `Vault`, `Scratchpad`, `Scheduler`)
* **Target Platform:** **Windows 10 / Windows 11 (x64)** (`windows-latest` primary target; macOS & Linux remain future-backlog items)
* **Stack:** Python `3.12+`, `uv`, `PySide6-Essentials` (Qt6 + pure QSS, zero GPLv3 UI libs, zero `QtWebEngine`/`QtPdf`/`QtNetwork`), `cryptography`, `argon2-cffi`, `zxcvbn`, `markdown-it-py`, `openpyxl`, `msoffcrypto-tool`, `PyInstaller --onedir` (`< 60 MB` portable ZIP).

> **Purpose of this file:** Give any AI LLM or engineer an exact, verified snapshot of SAP `V1.2.0`'s four modules, Clean Architecture layers, Vault security audit remediations, UI shortcuts, configuration layout, and verification gates.

---

## 1. Platform Scope & Architectural Invariants

### 1.1. Modular Hybrid Clean Architecture (`src/sap/`)
```text
main.py (Composition Root, CLI [--minimized/--app], System Tray, Single-Instance IPC)
  └── platform/ (MainShellWindow, SystemTray, ActivityRail, ModuleRegistry, CommandPalette, HelpDialog, win32_assoc, IPC)
        ├── Vault Module: presentation/ ──▶ application/ ──▶ core/ ◀── infrastructure/
        ├── apps/notepad: presentation/ ──▶ application/ ──▶ core/ ◀── infrastructure/
        ├── apps/scratchpad: presentation/ ──▶ core/ (transforms, jwt_decoder, text_diff)
        └── apps/scheduler: presentation/ ──▶ application/ ──▶ core/ ◀── infrastructure/
```

### 1.2. Hard Invariants (Must Never Be Violated)
1. **Strict Zero-Bridge Isolation:**
   * `src/sap/apps/notepad/`, `src/sap/apps/scratchpad/`, and `src/sap/apps/scheduler/` MUST NEVER import `sap.core.crypto`, `sap.core.password`, `sap.core.models`, `sap.application.auth_service`, `sap.application.entry_service`, `sap.application.session_state`, `sap.infrastructure.database`, `sap.infrastructure.os_clipboard`, `sap.infrastructure.os_security`, `sap.infrastructure.excel`, `sap.infrastructure.cloud`, or `sap.platform.vault_module`.
   * Vault lock events (`Win+L`, Sleep, `Ctrl+L`, `Ctrl+Alt+L`, idle timeout, minimize) ONLY wipe Vault RAM (`DEK`) and lock `VaultModule`; Notepad tabs/drafts, Scratchpad state, and Scheduler reminders/tasks remain 100% intact.
   * Opening a Scheduler task's linked `.md` in Notepad is injected indirectly via `open_note_cb` / `open_md_paths_cb` at `main.py`.
2. **Pure Core Layers:** `src/sap/core/` and `src/sap/apps/*/core/` contain pure Python only (zero `PySide6`, `sqlite3`, `ctypes`, `openpyxl`, `msoffcrypto`, or OS I/O).
3. **Zero Plaintext Leak (Vault):** Never log or write `Master Password`, `Recovery Key`, `DEK`, `KEK`, entry secrets, or raw `.xlsx` to logs or `%TEMP%`.
4. **Bundle Budget & Toolchain:** `PySide6-Essentials` + PyInstaller `--onedir` portable ZIP must remain `< 60 MB` and pass `--smoke`. All UI strings use bilingual i18n keys (`vi.json` and `en.json` with 100% key parity).

---

## 2. Implemented Features by Module (`V1.2.0`)

### 2.1. Platform Shell (`src/sap/platform/` & `src/sap/presentation/`)
* **Unified Shell & Activity Rail (`Ctrl+1`..`Ctrl+4`):** Switches seamlessly between **Notepad (`Ctrl+1`)**, **Vault (`Ctrl+2`)**, **Dev Scratchpad (`Ctrl+3`)**, and **Work Scheduler (`Ctrl+4`)**.
* **Windows System Tray (`QSystemTrayIcon`):** Shown on desktop Windows builds (automatically skipped under `QT_QPA_PLATFORM=offscreen`), exposes *Open SAP*, *Open Work Scheduler*, *Open Notepad*, *Lock Vault Now*, and *Exit*, supports opt-in **Minimize to System Tray on Close** (`platform.minimize_to_tray_on_close`), and delivers Work Scheduler notifications (`--minimized` startup flag supported).
* **HKCU Windows Auto-Start & File Association (`platform/win32_assoc.py`):** Per-user opt-in Settings controls (no Admin rights) for *"Open with SAP Notepad"* (`.md`/`.markdown`/`.txt`) and *"Start with Windows"* (`HKCU\Software\Microsoft\Windows\CurrentVersion\Run\SAPWorkPlatform`, deleting only its own named value cleanly).
* **6-Tab Bilingual Help (`HelpDialog`, `F1`):** Covers *Quick Start*, *Notepad & Markdown*, *Password Vault*, *Dev Scratchpad*, *Work Scheduler*, and *Shortcuts & Data Paths*.
* **Single-Instance IPC (`platform/ipc.py`):** Loopback TCP + HMAC token (`%LOCALAPPDATA%\SAP\run\ipc.json`, bounded port `1..65535`, capped at `50` files per IPC message).

---

### 2.2. SAP Notepad (`src/sap/apps/notepad/`)
* **Core & Markdown Productivity:** Multi-tab `.txt`/`.md`/`.markdown`/`.mdown`, encoding/EOL preservation + Status Bar toggle chips, `3–5s` autosave + silent exit save, Word-like `Tab` (`~1.27 cm`), combinatorial Markdown line analyzer + `O(N)` ordered-list renumbering, Task Cards (`Ctrl+Enter`), multi-line Code Block insertion, Split Live Preview (`Ctrl+\`, background thread above `min(limit, 16 KB)`), File Explorer sidebar (`F2`/`Delete`/`Alt+Up`), Document Outline, parallel Find in Files (`Ctrl+Shift+F`), External File Watcher, HTML & PDF export (`16pt / 14pt / 13pt`) with `FloatingToast`.
* **Synchronized Zoom (`50%–250%`, `V1.2.0`):** Zoom step `10%` across Raw Editor, Markdown Preview CSS, and Status Bar (`- | 100% | +` buttons) via `Ctrl+=`/`Ctrl++`/`Ctrl+-`/`Ctrl+0`/`Ctrl+Wheel` on both panes or Command Palette; persisted to `notepad.zoom_percent`; `for_pdf=True` ignores interactive zoom so PDF output typography stays fixed.
* **Local Image Paste (`Ctrl+V` in `.md`, `V1.2.0`):** Pasting a clipboard `QImage` into a saved `.md` tab encodes PNG via `QImageWriter(QBuffer, b"PNG")`, writes atomically (`.tmp` + `fsync` + `os.replace`) into `./assets/img_YYYYMMDD_HHMMSS.png` (collision-safe `_1`, `_2`), inserts `![](assets/...)`, and refreshes preview. Untitled `.md` tabs trigger *Save As* first and abort cleanly if canceled; `.txt` tabs ignore image paste. `MarkdownPreviewPane.loadResource()` safely renders local images scoped inside `base_dir` while blocking `http`/`https`/`ftp`/`data` and `../` traversal.

---

### 2.3. SAP Password Vault (`src/sap/core/`, `application/`, `infrastructure/`, `presentation/views/`)
* **Cryptography & Blind Storage:** `Argon2id` (`64 MiB`, `t=3`, `p=4`, bounded `KdfParams` anti-DoS + anti-downgrade), `AES-256-GCM` & `ChaCha20-Poly1305`, key-bound `AeadCipher` MAC, non-zero 12-byte CSPRNG nonces, canonical AAD, 256-bit `DEK` in `bytearray(32)` wiped via `ctypes.memset`, 32-char Crockford Base32 Recovery Key, Keyfile 2FA, RFC 6238 TOTP, SQLite Blind Storage (`secure_delete=ON`, `WAL`, `wal_checkpoint(TRUNCATE)`).
* **Re-Auth & Access Controls:** Saved passwords never reveal in plaintext; manual selection/`Ctrl+C` blocked in Vault in favor of UI Copy buttons (`Win+V` flags + `20s` SHA-256 Smart Auto-Clear); DPAPI Quick Unlock default `OFF` with `120s` re-auth gate; fresh Master Password (+ Keyfile 2FA) required per action for Password/TOTP edits, Move to Trash, Permanent Delete, and Empty Trash (`~10s` instant Undo & Trash Restore require no re-auth).
* **V1.2.0 Security Audit Hardening ([SECURITY_AUDIT.md](../SECURITY_AUDIT.md)):**
  1. Routed `GeneratorDialog` copy button through parent `on_copy_secret` Smart Auto-Clear timer + `clear_sensitive_ui()`.
  2. Added `reject()` DEK lock/zeroization + input wiping in `CreateVaultDialog` and `RecoveryDialog`.
  3. Added Keyfile 2FA support in `BackupService.export_protected_excel()` & `SettingsDialog`, XML 1.0 control-char stripping (`[\x00-\x08\x0b\x0c\x0e-\x1f]`) in Excel export without altering password strings like `=FormulaLookalike#99!`, `>= 8`-char UI password check, locked-session async guards, and `SettingsDialog.clear_sensitive_ui()`.
  4. Added atomic `delete_slot_types` (`QUICK_UNLOCK`/`KEYFILE`, forbidding `PASSWORD`) inside `replace_all_crypto()`, copy-before-commit entry cloning on batch re-encryption/DEK rotation, `invalidate_sensitive_reauth()`, and `enable_quick_unlock()` DB rollback if DPAPI write fails.
  5. Hardened `GoogleDriveSyncAdapter` (`\` before `'` query escaping, `file_id` URL encoding, `https://`/loopback URL allowlist, `fsync()`).
  6. Expanded `SecretRedactionFilter` (`totp_secret`, `keyfile`, `token`, `access_token`, `authorization`, `passphrase`, `quick_secret`) and bounded IPC port/file list (`<= 50`).

---

### 2.4. Dev Scratchpad (`src/sap/apps/scratchpad/`)
* **3-Tab Offline Developer Suite:**
  1. **Quick Transforms:** JSON Format/Minify, Base64 UTF-8, URL Encode/Decode, UUID v4, Unix Timestamp converter, SHA-256/512, Swap.
  2. **Offline JWT Decoder (`core/jwt_decoder.py`):** Live-decodes JWT / `Bearer ` strings into pretty Header & Payload JSON, converts `iat`/`exp`/`nbf` into local time (`YYYY-MM-DD HH:MM:SS (UTC+XX:XX)`), displays prominent **red** banner when expired, and flags `alg=none` or unsigned tokens.
  3. **Text Diff (`core/text_diff.py`):** Side-by-Side and Unified Diff with added/removed/changed/unchanged counters, `Ignore Whitespace`, `Ignore Case`, and HTML XSS escaping.

---

### 2.5. Windows Work Scheduler (`src/sap/apps/scheduler/`)
* **4-Layer Zero-Bridge Module (`Ctrl+4`):**
  * `core/`: Pure Python `ScheduledTask`, `TaskPriority`, `TaskRecurrence` (`once`/`daily`/`weekdays`/`weekly`), `compute_next_occurrence`, `classify_task`, `is_task_due_for_notification`, `TaskStorePort`.
  * `application/`: `SchedulerService` (CRUD, recurrence advancement, snooze 5–1440m, bucket filtering, single-trigger due polling).
  * `infrastructure/`: `JsonTaskStoreAdapter` (`%LOCALAPPDATA%\SAP\scheduler\tasks.json`, atomic `.tmp` + `fsync` + `os.replace`), Markdown task template creator & snippet reader.
  * `presentation/`: `SchedulerDashboardView` (KPI filter chips, task list, `.md` snippet preview, one-click *Open .md*), `TaskEditorDialog` (pick open Notepad `.md` tab, browse `.md`, or create new `.md`), `ReminderPopupDialog` (`Open .md`, `Mark Done`, `Snooze 5/15/30m`).

---

## 3. Configuration & Verification Snapshot

* **Settings (`%LOCALAPPDATA%\SAP\config\settings.json`, Schema v2):** `language`, `theme`, `platform.{startup_module, last_active_module, single_instance, minimize_to_tray_on_close, enabled_modules}`, `vault.{recent_vaults, auto_lock_minutes, clipboard_clear_seconds, lock_on_minimize, quick_unlock_enabled}`, `notepad.{font_family, font_size, zoom_percent, tab_size, word_wrap, show_line_numbers, auto_pair, default_view_mode, restore_session, auto_save, auto_save_interval_seconds, large_file_preview_limit_bytes, recent_files, recent_folders}`.
* **Verified V1.2.0 Gates (`QT_QPA_PLATFORM=offscreen`):**
  * `ruff check .` & `ruff format --check .` (`205 files`): **0 errors**
  * `mypy src tests packaging/build.py` (`185 source files`): **0 errors**
  * `pytest`: **`184 passed`** (including `68` integration tests; **Zero-Bridge** & layer-purity AST gates enforced across `notepad`, `scratchpad`, and `scheduler`)
  * Coverage (`>= 95%` gate): `src/sap/core/crypto` **`100.00%`** (`237/237`) & `src/sap/infrastructure/database` **`100.00%`** (`303/303`) — **`100.00%`** combined (`540/540`)
  * Portable Windows Build (`packaging/build.py`): `dist/SAP` **`76.90 MB`** unpacked, `dist/SAP-win64-portable.zip` **`32.19 MB`** (`< 60 MB`), `SAP.exe --smoke` **passed cleanly**.
* **Automated GitHub Release Workflow (`.github/workflows/release.yml`):** Triggered strictly on SemVer tags `push.tags: ["v*"]` with `permissions: contents: write` and default `GITHUB_TOKEN`. Enforces exact tag-to-version sync against `src/sap/__init__.py` and `pyproject.toml`, runs full lint/mypy/pytest/`>= 95%` crypto+DB coverage gates, builds `dist/SAP-win64-portable.zip` (`< 60 MB` + `--smoke`) + `dist/SHA256SUMS.txt`, and publishes via `softprops/action-gh-release@v2` (`generate_release_notes: true`, auto `prerelease` when tag contains `-`).
