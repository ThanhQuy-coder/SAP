# SAP — Kiến Trúc Hệ Thống (ARCHITECTURE)

Tài liệu này quy định cấu trúc mã nguồn, ranh giới phụ thuộc giữa các tầng, luồng thực thi cốt lõi và mô hình luồng (threading) cho hệ sinh thái **SAP** (nền tảng đa ứng dụng cục bộ gồm **Vault**, **Notepad**, **Dev Scratchpad** và **Work Scheduler**). Mọi cài đặt phải bám sát đặc tả bảo mật Vault trong [SPEC.md](SPEC.md), [SECURITY_AUDIT.md](SECURITY_AUDIT.md) và đặc tả nền tảng & các ứng dụng công việc trong [NOTEPAD_SPEC.md](NOTEPAD_SPEC.md).

---

## 1. Kiến Trúc Phân Tầng & Modular Hybrid (Multi-App Platform)

SAP tiến hóa từ một ứng dụng đơn lẻ sang mô hình **Modular Hybrid Multi-App Platform** dựa trên Clean Architecture (Ports & Adapters):

* **Lớp `platform/` (Hạ tầng Nền tảng dùng chung):** Điều phối cửa sổ chính (`MainShellWindow`), thanh điều hướng `ActivityRail`, `ModuleRegistry` (`AppModulePort`), `CommandPalette` (`Ctrl+Shift+P`), Single-Instance IPC thuần Python, chia sẻ `ThemePalette` (`dark.qss`/`light.qss`), `Translator` (`vi`/`en`) và `Settings` (schema v2).
* **Module `Vault` (Password Manager):** Giữ nguyên vị trí `core/`, `application/`, `infrastructure/`, `presentation/views/` để bảo toàn 100% tương thích với bộ kiểm định bảo mật M0–M6, đồng thời đăng ký vào Shell qua `VaultModule` adapter với vòng đời Lock / RAM Wipe độc lập.
* **Các App Công Việc (`apps/notepad/`, `apps/scratchpad/`, `apps/scheduler/`):** Mỗi ứng dụng nghiệp vụ mới tổ chức khép kín theo các tầng tách biệt (`core/`, `application/`, `infrastructure/`, `presentation/`) và **tuyệt đối tách biệt** khỏi dữ liệu/RAM/khóa của `Vault`.

```mermaid
flowchart TD
    Main["main.py (Composition Root, CLI, Tray & Single-Instance IPC)"]
    Shell["platform (MainShellWindow, SystemTray, ActivityRail, ModuleRegistry, CommandPalette)"]

    subgraph VaultMod["Vault Module (Password Manager — Isolated DEK Lifecycle)"]
        Pres["presentation (Views, Account Details, Undo, QSS, i18n)"]
        App["application (Auth, Entry, Clipboard, Backup, Audit, Sync)"]
        Core["core (Pure Python: Crypto, Envelope, Password, Models, Ports)"]
        Infra["infrastructure (SQLite Blind Repo, Win32 Clipboard/DPAPI, Excel)"]
    end

    subgraph NotepadMod["apps/notepad (Smart Markdown Notepad — Zero-Bridge Isolation)"]
        NPres["apps/notepad/presentation (Tabs, Zoom, Image Paste, Split Preview)"]
        NApp["apps/notepad/application (DocumentService, SessionService, FindService)"]
        NCore["apps/notepad/core (Pure Python: TextDoc, ImageAssets, Stats, Ports)"]
        NInfra["apps/notepad/infrastructure (Atomic FS, Draft Store, markdown-it-py)"]
    end

    subgraph ScratchMod["apps/scratchpad (Offline Utilities — Zero-Bridge Isolation)"]
        SCore["apps/scratchpad/core (Transforms, JWT Decoder, Text Diff)"]
        SPres["apps/scratchpad/presentation (ScratchpadModule 3 Tabs)"]
    end

    subgraph SchedMod["apps/scheduler (Work Scheduler — Zero-Bridge Isolation)"]
        WPres["apps/scheduler/presentation (Dashboard, TaskDialog, ReminderPopup)"]
        WApp["apps/scheduler/application (SchedulerService, Recurrence & Polling)"]
        WCore["apps/scheduler/core (Pure Python: ScheduledTask, Rules, Ports)"]
        WInfra["apps/scheduler/infrastructure (Atomic JSON Store, .md Template/Preview)"]
    end

    Main --> Shell
    Main --> App
    Main --> Infra
    Main --> NApp
    Main --> NInfra
    Main --> WApp
    Shell -->|"AppModulePort"| Pres
    Shell -->|"AppModulePort"| NPres
    Shell -->|"AppModulePort"| SPres
    Shell -->|"AppModulePort"| WPres
    WPres -.->|"open_note_cb via main.py"| NPres
    Pres --> App
    Pres --> Core
    App --> Core
    Infra --> Core
    NPres --> NApp
    NPres --> NCore
    NApp --> NCore
    NInfra --> NCore
    SPres --> SCore
    WPres --> WApp
    WPres --> WCore
    WPres --> WInfra
    WApp --> WCore
    WInfra --> WCore
```

### Quy tắc phụ thuộc & Tách biệt nghiêm ngặt

1. **`core/` và `apps/<app>/core/` (Pure Python Domain):**
   * Thuần Python + thư viện nghiệp vụ thuần (`cryptography`, `argon2-cffi`, `zxcvbn` cho Vault; dataclasses/regex/protocols cho Notepad) và stdlib (`secrets`/`hmac`/`json`/`dataclasses`).
   * **CẤM** import `PySide6`, `sqlite3`, `ctypes`, `openpyxl`, `msoffcrypto`, hay các module OS-specific.
   * Định nghĩa các `Protocol` (Ports) để tầng `infrastructure` tương ứng triển khai.
2. **`application/` và `apps/<app>/application/` (Use Cases & Session State):**
   * Chỉ phụ thuộc vào tầng `core/` của phân hệ mình. **CẤM** import `PySide6.QtWidgets` hoặc `sqlite3`.
3. **`infrastructure/` và `apps/<app>/infrastructure/` (Adapters):**
   * Cài đặt cụ thể các Ports gắn OS/thư viện (`SqliteVaultRepository`, `Win32ClipboardAdapter`, `LocalFileStorageAdapter`, `JsonSessionStoreAdapter`, `MarkdownItRenderer`, ...).
4. **`platform/` & `presentation/` (PySide6 Shell, Shared UI & Module Views):**
   * Quản lý giao diện Qt6, QSS themes (`dark.qss`, `light.qss`), i18n (`vi.json`, `en.json`), keyboard shortcuts theo phạm vi widget (`WidgetWithChildrenShortcut`), và `QThreadPool` workers để không bao giờ chặn GUI thread.
5. **Luật Chống Giao Tiếp Chéo (Strict Zero-Bridge Rule):**
   * `apps/notepad/`, `apps/scratchpad/` và `apps/scheduler/` **CẤM TUYỆT ĐỐI** import bất kỳ symbol nào từ `sap.core.crypto`, `sap.core.password`, `sap.core.models`, `sap.application.auth_service`, `sap.application.entry_service`, `sap.application.session_state`, `sap.infrastructure.database`, `sap.infrastructure.os_clipboard`, hay `sap.platform.vault_module`.
   * Ngược lại, các dịch vụ của `Vault` **CẤM** đọc/ghi dữ liệu của `apps/` hay phụ thuộc vào trạng thái của `Notepad` / `Scratchpad` / `Scheduler`. Giao tiếp giữa `SchedulerModule` và `NotepadModule` (mở tệp `.md` liên kết từ nhắc việc) được tiêm gián tiếp qua callback `open_note_cb` / `open_md_paths_cb` tại Composition Root (`main.py`).
6. **`plugins/` (Optional Modules):**
   * Chứa các phần mở rộng nặng/tùy chọn (như `plugins/face_auth/`), tách rời hoàn toàn khỏi core bundle (`< 60 MB`) và chỉ kết nối qua interface trong `core/interfaces/`.
7. **`main.py` (Composition Root & CLI Bootstrap):**
   * Phân tích CLI (`--check`, `--smoke`, `--app`, `--minimized`, đường dẫn `.txt`/`.md`), điều phối Single-Instance IPC, khởi tạo adapters theo hệ điều hành, tiêm dependencies vào `VaultModule`, `NotepadModule`, `ScratchpadModule`, `SchedulerModule` (nối callback mở `.md` sang Notepad và tín hiệu nhắc việc sang System Tray), rồi mở hoặc thu nhỏ `MainShellWindow`.

---

## 2. Cấu Trúc Thư Mục Dự Án

```text
SAP/
├── GEMINI.md
├── pyproject.toml
├── README.md
├── .agents/
│   └── skills/
│       ├── crypto-security-audit/
│       ├── desktop-ui-ux/
│       ├── sqlite-vault-storage/
│       └── python-packaging-release/
├── .github/
│   └── workflows/
│       ├── ci.yml
│       └── release.yml
├── docs/
│   ├── SPEC.md                           # Đặc tả mật mã & bảo mật lõi Vault
│   ├── NOTEPAD_SPEC.md                   # Đặc tả Platform Shell & Notepad Markdown
│   ├── ARCHITECTURE.md                   # Kiến trúc Modular Hybrid 4 tầng
│   ├── ROADMAP.md                        # Lộ trình M0–M6 (Vault MVP -> v1.0, đã xong)
│   ├── ROADMAP_NOTEPAD.md                # Lộ trình Multi-App Platform, Notepad & Work Suite (V1.1 -> V1.2.0)
│   ├── SECURITY_AUDIT.md                 # [V1.2.0] Báo cáo kiểm toán & gia cố bảo mật Vault
│   ├── EXTENDING_SAP.md                  # [M11] Hướng dẫn viết & tích hợp AppModulePort mới
│   └── CI_CD.md                          # Chuẩn GitHub Actions & Kiểm thử tự động
├── src/
│   └── sap/
│       ├── __init__.py
│       ├── main.py                       # Composition Root, CLI (--minimized), Tray & Single-Instance IPC
│       ├── platform/                     # [M7+] Hạ tầng nền tảng đa ứng dụng dùng chung
│       │   ├── app_module.py             # AppModulePort Protocol & CommandAction model
│       │   ├── module_registry.py        # Đăng ký/truy xuất các module app
│       │   ├── ipc.py                    # Single-Instance IPC thuần Python (zero QtNetwork)
│       │   ├── win32_assoc.py            # [M11/V1.2.0] HKCU "Open with SAP" & HKCU Windows Auto-Start
│       │   ├── shell_window.py           # MainShellWindow + QSystemTrayIcon + ActivityRail + Stack
│       │   ├── command_palette.py        # Command Palette toàn cục (Ctrl+Shift+P)
│       │   └── vault_module.py           # Adapter bọc UnlockView/MainVaultView + Lock Isolation
│       ├── apps/                         # [M8+] Các ứng dụng công việc tách biệt Zero-Bridge
│       │   ├── notepad/
│       │   │   ├── core/                 # Pure Python: TextDocument, ImageAssets, Encoding, Outline, Ports
│       │   │   ├── application/          # DocumentService, SessionService, SearchService, Workspace
│       │   │   ├── infrastructure/       # Atomic LocalFS, Draft Store, markdown-it-py, Exporters
│       │   │   └── presentation/         # NotepadModule, Tabs, Zoom, Image Paste, Split Preview
│       │   ├── scratchpad/               # [M11/V1.2.0] Tiện ích offline (Transforms, JWT Decoder, Text Diff)
│       │   │   ├── core/                 # Pure Python: transforms.py, jwt_decoder.py, text_diff.py
│       │   │   └── presentation/         # ScratchpadModule (3-Tab AppModulePort)
│       │   └── scheduler/                # [V1.2.0] Hẹn giờ công việc gắn Markdown & Reminder Popup
│       │       ├── core/                 # Pure Python: ScheduledTask, Recurrence/Dashboard Rules, Ports
│       │       ├── application/          # SchedulerService (CRUD, Snooze, Recurrence, Poll Due)
│       │       ├── infrastructure/       # JsonTaskStoreAdapter (atomic), .md template/snippet reader
│       │       └── presentation/         # SchedulerModule, DashboardView, TaskDialog, ReminderPopupDialog
│       ├── core/
│       │   ├── exceptions.py             # Hierarchy lỗi bảo mật (không chứa secret)
│       │   ├── models/
│       │   │   ├── vault.py              # VaultMeta, KeySlot, CipherAlgorithm, KdfParams
│       │   │   └── entry.py              # VaultEntry, EntryCategory | str, normalize_category, EntrySummary
│       │   ├── crypto/
│       │   │   ├── kdf.py                # Argon2id KDF wrapper
│       │   │   ├── ciphers.py            # AES-256-GCM, ChaCha20-Poly1305 AEAD registry
│       │   │   ├── envelope.py           # DEK/KEK wrap/unwrap, AAD canonical builder
│       │   │   ├── recovery.py           # Crockford Base32 32-char Recovery Key & normalizer
│       │   │   ├── keyfile.py            # Keyfile 2FA generator & composite secret
│       │   │   └── memory.py             # Pure-Python slice zeroing + MemoryWiperPort hook
│       │   ├── password/
│       │   │   ├── generator.py          # CSPRNG password & Diceware passphrase
│       │   │   ├── strength.py           # zxcvbn analyzer + localized suggestion codes
│       │   │   ├── totp.py               # Pure-Python RFC 6238 TOTP generator
│       │   │   └── wordlist.py           # Diceware wordlist parser & validator
│       │   └── interfaces/
│       │       ├── repository.py         # VaultRepository Protocol
│       │       ├── clipboard.py          # ClipboardPort Protocol
│       │       ├── session.py            # SessionMonitorPort Protocol
│       │       ├── export.py             # ExcelExporterPort Protocol
│       │       ├── memory.py             # MemoryWiperPort Protocol
│       │       ├── cloud.py              # CloudSyncPort (v1.1)
│       │       └── biometrics.py         # QuickUnlockPort, FaceQuickUnlockPort (v2.0)
│       ├── application/
│       │   ├── session_state.py          # Giữ DEK bytearray, custom categories & TTL re-auth 120s (2m)
│       │   ├── auth_service.py           # Create, Unlock, 2FA, Quick Unlock, Sensitive Re-auth, Lock
│       │   ├── entry_service.py          # CRUD, soft-delete/restore, in-memory search/filter
│       │   ├── clipboard_service.py      # Copy secret + SHA-256 Smart Auto-Clear state
│       │   ├── backup_service.py         # Export/Import .vault & Protected Excel orchestration
│       │   ├── audit_service.py          # Weak / reused / stale password health audit
│       │   ├── sync_service.py           # Encrypted .vault sync & 5-version rotation
│       │   └── settings_service.py       # Đọc/ghi settings.json (non-sensitive; quick_unlock_enabled=false)
│       ├── infrastructure/
│       │   ├── resources.py              # resource_path() hỗ trợ dev & PyInstaller _MEIPASS
│       │   ├── database/
│       │   │   ├── sqlite_repo.py        # SqliteVaultRepository (WAL, secure_delete, RLock)
│       │   │   └── migrations.py         # user_version migrations + .vault.bak
│       │   ├── os_clipboard/
│       │   │   ├── win32_clipboard.py    # Win32 ctypes + Exclude/CanIncludeInHistory flags
│       │   │   ├── posix_clipboard.py    # Dự phòng cho tương lai (đa nền tảng chưa kích hoạt)
│       │   │   └── fallback_clipboard.py # InMemoryClipboardAdapter cho test & headless
│       │   ├── security/
│       │   │   ├── ctypes_memory.py      # ctypes.memset RAM zeroing
│       │   │   ├── logging_config.py     # RotatingFileHandler + SecretRedactionFilter
│       │   │   └── win32_session.py      # WM_WTSSESSION_CHANGE & WM_POWERBROADCAST hook
│       │   ├── os_security/
│       │   │   └── win32_dpapi.py        # Win32DpapiQuickUnlockStore (CryptProtectData)
│       │   ├── cloud/
│       │   │   └── gdrive_sync.py        # Google Drive OAuth 2.0 PKCE + drive.file adapter
│       │   └── excel/
│       │       └── excel_exporter.py     # openpyxl -> BytesIO -> msoffcrypto-tool -> atomic write
│       ├── plugins/
│       │   └── face_auth/                # Optional v2.0 plugin (tách khỏi bundle chính)
│       │       ├── liveness.py           # Blink & head-pose anti-spoofing liveness check
│       │       └── face_matcher.py       # Cosine similarity + optional onnxruntime detector
│       ├── presentation/
│       │   ├── i18n/
│       │   │   ├── translator.py         # Translator.t(key, **kwargs) + live language switch
│       │   │   └── locales/
│       │   │       ├── vi.json
│       │   │       └── en.json
│       │   ├── themes/
│       │   │   ├── tokens.py
│       │   │   ├── icons.py              # SVG QIcon helper tương thích dark/light
│       │   │   ├── dark.qss
│       │   │   └── light.qss
│       │   ├── workers/
│       │   │   └── background.py         # QRunnable + WorkerSignals cho KDF/Export/Re-encrypt
│       │   ├── components/
│       │   │   ├── flow_layout.py        # Responsive wrapping FlowLayout cho toolbar & actions
│       │   │   ├── password_field.py     # Masked input + eye toggle + before-reveal guard
│       │   │   ├── strength_meter.py     # Thanh đo độ mạnh zxcvbn + gợi ý i18n
│       │   │   └── copy_toast.py         # Toast đếm ngược Smart Auto-Clear
│       │   └── views/
│       │       ├── category_helpers.py   # Chuẩn hóa & hộp thoại tạo phân loại tùy chỉnh
│       │       ├── main_window.py
│       │       ├── unlock_view.py
│       │       ├── create_vault_dialog.py
│       │       ├── recovery_dialog.py
│       │       ├── sensitive_auth_dialog.py # Xác thực lại Master Password sau Quick Unlock (2m)
│       │       ├── main_vault_view.py
│       │       ├── entry_dialog.py
│       │       ├── generator_dialog.py
│       │       ├── audit_dialog.py
│       │       └── settings_dialog.py
│       └── assets/
│           ├── icons/                    # Bộ SVG icons (sap_shield, eye, lock, copy, plus, ...)
│           └── wordlists/
│               └── diceware_en.txt
├── tests/
│   ├── unit/
│   ├── integration/
│   └── security/
└── packaging/
    ├── pyinstaller.spec
    └── build.py
```

---

## 3. Luồng Thực Thi Cốt Lõi (Core Flows)

### 3.1. Luồng Tạo Vault & Mở Khóa (Unlock Flow)

```mermaid
sequenceDiagram
    actor User
    participant UI as "UnlockView (Qt Main Thread)"
    participant Worker as "QThreadPool Worker"
    participant Auth as "AuthService"
    participant KDF as "Argon2id + Envelope"
    participant Repo as "SqliteVaultRepository"

    User->>UI: "Chon file .vault + nhap Master Password"
    UI->>Worker: "Dispatch unlock_vault(path, password_buf)"
    Worker->>Auth: "unlock(path, password_buf)"
    Auth->>Repo: "open(path) + PRAGMA secure_delete=ON + get password slot"
    Repo-->>Auth: "VaultMeta + PasswordKeySlot"
    Auth->>KDF: "derive_kek(password_buf, slot.salt, slot.kdf_params)"
    KDF-->>Auth: "KEK (bytearray 32B)"
    Auth->>KDF: "unwrap_dek(KEK, slot.wrapped_dek, AAD)"
    KDF-->>Auth: "DEK (bytearray 32B)"
    Auth->>KDF: "wipe(KEK) + wipe(password_buf)"
    Auth->>Repo: "list_entries()"
    Repo-->>Auth: "EncryptedEntryRows"
    Auth->>KDF: "decrypt_all(DEK, rows) -> VaultEntry list"
    Auth-->>Worker: "UnlockedSession (DEK in bytearray + Entries)"
    Worker-->>UI: "emit unlocked(summary_list)"
    UI->>UI: "Chuyen sang MainVaultView"
```

### 3.2. Luồng Copy Mật Khẩu & Smart Auto-Clear

```mermaid
sequenceDiagram
    actor User
    participant UI as "MainVaultView"
    participant ClipSvc as "ClipboardService"
    participant WinClip as "Win32ClipboardAdapter"
    participant Timer as "QTimer (20s)"

    User->>UI: "Bam nut UI Copy (Copy Mat khau / TOTP / Ghi chu; Ctrl+C thu cong bi chan)"
    UI->>ClipSvc: "copy_secret(secret)"
    ClipSvc->>ClipSvc: "sha256_digest = sha256(secret)"
    ClipSvc->>WinClip: "set_secret_text(secret)"
    WinClip->>WinClip: "OpenClipboard + SetUnicodeText + CanIncludeInClipboardHistory=0"
    ClipSvc-->>UI: "bat dau dem nguoc 20s"
    Timer-->>ClipSvc: "timeout 20s"
    ClipSvc->>WinClip: "read_text()"
    WinClip-->>ClipSvc: "current_text"
    ClipSvc->>ClipSvc: "hmac.compare_digest(sha256(current_text), sha256_digest)"
    alt "Clipboard van chua secret cu"
        ClipSvc->>WinClip: "clear()"
        ClipSvc-->>UI: "emit clipboard_cleared"
    else "Nguoi dung da copy noi dung khac"
        ClipSvc-->>UI: "Giu nguyen clipboard hien tai"
    end
```

### 3.3. Luồng Khóa Vault & Vệ Sinh RAM (Lock & RAM Hygiene)

```mermaid
flowchart LR
    Trigger["Trigger: Ctrl+L / Idle 5m / Win+L / Sleep / Exit"] --> ClearUI["1. Xoa model bang & o nhap lieu tren UI"]
    ClearUI --> ClearClip["2. Kiem tra SHA-256 & xoa Clipboard neu khop"]
    ClearClip --> WipeEntries["3. Clear cache VaultEntry trong SessionState"]
    WipeEntries --> WipeDEK["4. Ghi de 0x00 DEK bytearray qua ctypes.memset"]
    WipeDEK --> Checkpoint["5. PRAGMA wal_checkpoint(TRUNCATE) & close SQLite"]
    Checkpoint --> ShowUnlock["6. Quay ve UnlockView"]
```

### 3.4. Luồng Export Excel Bảo Vệ Mật Khẩu (Zero Temp File)

```mermaid
flowchart LR
    Action["User chon Export Excel"] --> Warn["1. Dialog Canh bao Do + Xac thuc lai Master Password"]
    Warn --> AskPass["2. Nhap mat khau bao ve file .xlsx + chon duong dan dich"]
    AskPass --> Worker["3. Background Worker"]
    Worker --> BuildRAM["4. openpyxl ghi workbook vao io.BytesIO() (RAM)"]
    BuildRAM --> EncryptRAM["5. msoffcrypto-tool OOXMLFile.encrypt() vao buffer/tmp cung thu muc dich"]
    EncryptRAM --> Atomic["6. Flush + fsync + os.replace() ra file .xlsx dich"]
    Atomic --> Clean["7. Close & zero buffer BytesIO + xoa password"]
```

### 3.5. Luồng Xác Thực Nhạy Cảm Sau Quick Unlock (2-Minute Re-auth Gate)

```mermaid
flowchart TD
    QUnlock["Mo khoa nhanh thanh cong (unlocked_via_quick_unlock = true)"] --> Browse["Xem tieu de, phan loai, tim kiem, username (Mat khau/TOTP/Ghi chu bi che)"]
    Browse --> Action["Nguoi dung bam Xem TOTP-Ghi chu / Chinh sua / UI Copy Mat khau-TOTP-Ghi chu"]
    Action --> Check{"Cua so xac thuc 120s\ncon hieu luc?"}
    Check -- "Het han hoac lan dau" --> Prompt["Mo SensitiveAuthDialog -> chay Argon2id tren QThreadPool"]
    Prompt --> Verify{"Master Password\n(+ Keyfile neu co) dung?"}
    Verify -- "Sai hoac Huy" --> Block["Giu che TOTP/Ghi chu & chan Edit/Copy"]
    Verify -- "Dung" --> Grant["Ghi moc monotonic (hieu luc 2 phut) + bat Timer 120s -> mo khoa UI"]
    Check -- "Con hieu luc (< 120s)" --> GrantDirect["Thuc thi xem TOTP-Ghi chu / Edit / UI Copy ngay"]
    Grant --> Expire["Het 2 phut -> Timer tu che lai TOTP/Ghi chu & reset cua so"]
```

*(Lưu ý: Khác với luồng đọc TOTP/Ghi chú 2 phút sau Quick Unlock, các thao tác ghi/xóa nhạy cảm gồm **Sửa Mật khẩu/TOTP**, **Chuyển vào Thùng rác**, **Xóa vĩnh viễn** và **Dọn sạch Thùng rác** luôn gọi `AuthService.require_master_password` để xác thực lại key **mỗi lần thực hiện** trên mọi phiên Vault; ngược lại **Hoàn tác** 10 giây và **Khôi phục** từ Thùng rác không yêu cầu xác thực lại key.)*

### 3.6. Luồng Khung Nền Tảng Đa Ứng Dụng & Tách Biệt Vòng Đời (M7–M9)

```mermaid
sequenceDiagram
    actor User
    participant OS as "Explorer / CLI (SAP.exe note.md)"
    participant IPC as "SingleInstanceIPC"
    participant Shell as "MainShellWindow"
    participant Notepad as "NotepadModule"
    participant Vault as "VaultModule (Isolated)"

    OS->>IPC: "Launch with note.md"
    alt "SAP da chay san"
        IPC-->>Shell: "Forward open_paths(['note.md'])"
        Shell->>Shell: "Raise window + switch to Notepad"
        Shell->>Notepad: "open_files(['note.md'])"
        Note over Vault: "Trang thai Vault (Unlocked/Locked) khong bi anh huong"
    else "Khoi dong lan dau"
        IPC->>Shell: "Start MainShellWindow(startup_module)"
        Shell->>Notepad: "Restore tabs/drafts + open note.md"
    end

    rect rgb(40, 48, 68)
        Note over Vault,Notepad: "Su kien khoa doc lap (Win+L / Sleep / Ctrl+Alt+L / Vault Idle)"
        Vault->>Vault: "Zero DEK + Wipe UI + Switch inner stack -> UnlockView"
        Note over Notepad: "Cac tab .txt/.md va draft cua Notepad giu nguyen 100%"
    end
```

---

## 4. Mô Hình Luồng (Threading & Concurrency)

### 4.1. Nguyên tắc bất biến của Qt GUI Thread

* **Main/GUI Thread & Bootstrap tối ưu:**
  * `sap.main` thực hiện IPC Single-Instance (`SingleInstanceBridge`) và `--check` **trước khi** import `PySide6`; các thư viện nặng (`argon2`, `zxcvbn`, `openpyxl`/`msoffcrypto`, `markdown-it-py`) được lazy-import tại điểm sử dụng, giảm thời gian khởi tạo `build_main_window` xuống `~1.39s` và hiển thị `QSplashScreen` nhẹ tức thì.
  * `Win32SessionMonitor.start()` nhả `self._lock` trước khi chờ `_ready.wait()` và đảm bảo `_ready.set()` trong `try/finally`, khởi tạo message window trong `~11 ms` không tự khóa chéo.
  * Trên GUI thread chỉ xử lý render widget, input người dùng, cập nhật vị trí con trỏ `update_cursor` / `update_quick`, debounce thống kê `180 ms`, `QTimer` idle/clipboard/preview và nhận tín hiệu khóa từ `Win32SessionMonitor` qua `Qt.ConnectionType.QueuedConnection`.
* **Worker Thread (`QThreadPool` + `WorkerRunnable`):** Thực hiện toàn bộ tác vụ blocking > 20ms:
  * `Argon2id` key derivation (Unlock, Create Vault, Recovery, Change Master Password, Re-auth trước Export Excel và Quick Unlock sensitive re-auth 2 phút).
  * `Security Audit` (quét `zxcvbn` + kiểm tra tái sử dụng/quá hạn trên bản snapshot `VaultEntry` tách biệt session; hủy hiển thị nếu Vault khóa giữa chừng).
  * `Re-encrypt All` / `Rotate DEK` toàn bộ Vault (tái sử dụng 1 ngữ cảnh AEAD `build_aead_cipher` trong mỗi lô với `nonce` 12-byte CSPRNG mới hoàn toàn).
  * Sinh và mã hóa `.xlsx` trong RAM (`Workbook(write_only=True)` + `msoffcrypto`).
  * Backup/Import file `.vault` lớn.
  * Parse/Render Markdown trên tệp `> min(large_file_preview_limit_bytes, 16 KB)`, Find in Files xuyên thư mục workspace (`os.scandir`), và xuất HTML/PDF tương tác (phần ghi `QPdfWriter` đồng bộ lại gọn trên GUI thread sau khi worker render HTML xong).

### 4.2. An toàn đồng thời với SQLite (`SqliteVaultRepository`)

* Do `WorkerRunnable` chạy trên thread pool, `SqliteVaultRepository` mở kết nối với `check_same_thread=False` nhưng **mọi thao tác DB đều đi qua một `threading.RLock` duy nhất** và transaction context manager (`with self._write_tx(...):`). Các tác vụ xóa hàng loạt (`delete_entries_permanent`) gom vào một transaction `BEGIN IMMEDIATE` bằng `executemany`, và kiểm tra khả dụng Quick Unlock (`inspect_quick_unlock_meta`) chỉ mở `?mode=ro` một lần không kích hoạt ghi PRAGMA.
* Không chia sẻ `sqlite3.Cursor` giữa các thread. Mọi ghi chép đều dùng `BEGIN IMMEDIATE` để tránh deadlock nâng cấp khóa trong SQLite WAL mode.

---

## 5. Mô Hình Lỗi & Logging An Toàn

### 5.1. Hệ thống Exception (`core/exceptions.py`)

```text
SapError (base)
├── InvalidCredentialsError     # Sai Master Password hoặc Recovery Key
├── VaultCorruptedError         # Sai AEAD tag, hỏng schema hoặc AAD mismatch
├── UnsupportedCipherError      # cipher_id hoặc kdf_id không nằm trong whitelist
├── VaultAlreadyExistsError     # Tạo đè lên file .vault đang tồn tại
├── WeakPasswordPolicyError     # Vi phạm ngưỡng tối thiểu Master Password
├── StorageError                # Lỗi I/O, SQLite, WAL checkpoint, migration
├── ClipboardError              # Lỗi Win32 OpenClipboard / SetClipboardData
└── ExportError                 # Lỗi tạo/mã hóa Excel hoặc ghi atomic
```

### 5.2. Chính sách Logging

* Logging mặc định ghi ở mức `INFO` vào `%LOCALAPPDATA%\SAP\logs\sap.log` (RotatingFileHandler giới hạn dung lượng).
* Tích hợp `SecretRedactionFilter` chặn mọi trường có tên nhạy cảm; exception trong `core/crypto/` chỉ ghi mã lỗi, `vault_id` (UUID), `slot_type`, hoặc `entry_id` — **tuyệt đối không ghi mật khẩu, khóa, salt, nonce, hay nội dung field**.

### 5.3. Kiểm Định Tự Động & GitHub Actions (`CI/CD`)

* Hệ thống CI/CD chuẩn hóa qua [ci.yml](../.github/workflows/ci.yml) (chạy trên push/PR nhánh chính) và [release.yml](../.github/workflows/release.yml) (đóng gói Windows portable khi gắn tag `v*`; hỗ trợ macOS/Linux đặt trong lộ trình phát triển thêm).
* Quy trình kiểm thử tự động áp dụng 3 cổng liên hoàn: `static-analysis` (`ruff`, `mypy --strict`, kiểm tra AST tách lớp) → `test-suite` (`QT_QPA_PLATFORM=offscreen`, `>= 95%` coverage cho crypto/database) → `packaging-smoke` (`packaging/build.py` kiểm soát `< 60 MB` và `--smoke`). Chi tiết xem tại [CI_CD.md](CI_CD.md).
