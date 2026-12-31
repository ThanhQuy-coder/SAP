# SAP — Kiến Trúc Hệ Thống (ARCHITECTURE)

Tài liệu này quy định cấu trúc mã nguồn, ranh giới phụ thuộc giữa các tầng, luồng thực thi cốt lõi và mô hình luồng (threading) cho hệ sinh thái **SAP** (nền tảng đa ứng dụng cục bộ gồm **Vault**, **Notepad**, **Dev Scratchpad** và **Work Scheduler**). Mọi cài đặt phải bám sát đặc tả bảo mật Vault trong [SPEC.md](SPEC.md), [SECURITY_AUDIT.md](SECURITY_AUDIT.md) và đặc tả nền tảng & các ứng dụng công việc trong [NOTEPAD_SPEC.md](NOTEPAD_SPEC.md).

---

## 1. Kiến Trúc Phân Tầng & Modular Hybrid (Multi-App Platform)

SAP tiến hóa từ một ứng dụng đơn lẻ sang mô hình **Modular Hybrid Multi-App Platform** dựa trên Clean Architecture (Ports & Adapters):

* **Lớp `platform/` (Hạ tầng Nền tảng dùng chung):** Điều phối cửa sổ chính (`MainShellWindow`), thanh điều hướng `ActivityRail`, `ModuleRegistry` (`AppModulePort`), `CommandPalette` (`Ctrl+Shift+P`), Single-Instance IPC thuần Python, chia sẻ `ThemePalette` (`dark.qss`/`light.qss`), `Translator` (`vi`/`en`) và `Settings` (schema v2).
* **Module `Vault` (Password Manager)** nằm trong `apps/vault/`. `main.py` tạo dịch vụ và adapter rồi đăng ký `VaultModule` vào Shell. `platform/settings_service.py` và `platform/logging_config.py` phục vụ toàn hệ thống. Xem [bản đồ import và thời hạn tương thích](REFACTORING.md#vault-imports).
* **Các App Công Việc (`apps/notepad/`, `apps/scratchpad/`, `apps/scheduler/`):** Mỗi ứng dụng nghiệp vụ mới tổ chức khép kín theo các tầng tách biệt (`core/`, `application/`, `infrastructure/`, `presentation/`) và **tuyệt đối tách biệt** khỏi dữ liệu/RAM/khóa của `Vault`.

```mermaid
flowchart TD
    Main["main.py (Composition Root, CLI, Tray & Single-Instance IPC)"]
    Shell["platform (MainShellWindow, SystemTray, ActivityRail, ModuleRegistry, CommandPalette)"]

    subgraph VaultMod["apps/vault (Password Manager — Isolated DEK Lifecycle)"]
        Pres["presentation (VaultModule, Views, Account Details, Undo)"]
        App["application (Auth, Entry, Clipboard, Backup, Audit, Sync)"]
        Core["core (Pure Python: Crypto, Envelope, Password, Models, Ports)"]
        Infra["infrastructure (SQLite Blind Repo, Win32 Clipboard/Session, Cloud Sync)"]
    end

    subgraph NotepadMod["apps/notepad (Smart Markdown Notepad — Zero-Bridge Isolation)"]
        NPres["apps/notepad/presentation (Tabs, Zoom, Image Paste, Split Preview)"]
        NApp["apps/notepad/application (DocumentService, SaveService, SessionService, SearchService)"]
        NCore["apps/notepad/core (Pure Python: TextDoc, ImageAssets, Editor Commands, Stats, Ports)"]
        NInfra["apps/notepad/infrastructure (Atomic FS, Draft Store, markdown-it-py)"]
    end

    subgraph ScratchMod["apps/scratchpad (Offline Utilities — Zero-Bridge Isolation)"]
        SCore["apps/scratchpad/core (Transforms, JWT Decoder, Text Diff)"]
        SPres["apps/scratchpad/presentation (ScratchpadModule, JwtTab, DiffTab)"]
    end

    subgraph SchedMod["apps/scheduler (Work Scheduler — Zero-Bridge Isolation)"]
        WPres["apps/scheduler/presentation (Dashboard, TaskFormController, TaskDetails, ReminderPopup)"]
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
   * **CẤM** import `PySide6`, `sqlite3`, `ctypes`, hay các module OS-specific.
   * Định nghĩa các `Protocol` (Ports) để tầng `infrastructure` tương ứng triển khai.
2. **`application/` và `apps/<app>/application/` (Use Cases & Session State):**
   * Chỉ phụ thuộc vào tầng `core/` của phân hệ mình. **CẤM** import `PySide6.QtWidgets` hoặc `sqlite3`.
3. **`infrastructure/` và `apps/<app>/infrastructure/` (Adapters):**
   * Cài đặt cụ thể các Ports gắn OS/thư viện (`SqliteVaultRepository`, `Win32ClipboardAdapter`, `LocalFileStorageAdapter`, `JsonSessionStoreAdapter`, `MarkdownItRenderer`, ...).
4. **`platform/` & `presentation/` (PySide6 Shell, Shared UI & Module Views):**
   * Quản lý giao diện Qt6, QSS themes (`dark.qss`, `light.qss`), i18n (`vi.json`, `en.json`), keyboard shortcuts theo phạm vi widget (`WidgetWithChildrenShortcut`), và `QThreadPool` workers để không bao giờ chặn GUI thread.
5. **Luật Chống Giao Tiếp Chéo (Strict Zero-Bridge Rule):**
   * `apps/notepad/`, `apps/scratchpad/` và `apps/scheduler/` **CẤM TUYỆT ĐỐI** import bất kỳ symbol nào từ `sap.apps.vault`, `sap.application`, `sap.core.crypto`, `sap.core.password`, `sap.core.models`, `sap.application.auth_service`, `sap.application.entry_service`, `sap.application.session_state`, `sap.infrastructure.database`, `sap.infrastructure.os_clipboard`, hay `sap.platform.vault_module`.
   * Ngược lại, các dịch vụ của `Vault` **CẤM** đọc/ghi dữ liệu của các ứng dụng khác hay phụ thuộc vào trạng thái của `Notepad` / `Scratchpad` / `Scheduler`. Giao tiếp giữa `SchedulerModule` và `NotepadModule` (mở tệp `.md` liên kết từ nhắc việc) được tiêm gián tiếp qua callback `open_note_cb` / `open_md_paths_cb` tại Composition Root (`main.py`).
6. **Thành phần đã loại bỏ để tinh gọn bề mặt bảo mật (`20/12/2026`):**
   * Export Excel (`.xlsx` / `openpyxl` / `msoffcrypto-tool`), TOTP (`totp.py`), Face Auth Plugin (`plugins/face_auth/`), và Windows DPAPI Quick Unlock (`win32_dpapi.py`).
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
│   ├── ROADMAP_NOTEPAD.md                # Lộ trình Multi-App Platform, Notepad & Work Suite (V1.1 -> V1.3.0)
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
│       │   ├── shell_window.py           # MainShellWindow + ActivityRail + Stack
│       │   ├── shell_tray.py             # ShellTray, menu và thông báo hệ thống
│       │   ├── shell_shortcuts.py        # Đăng ký phím tắt cấp cửa sổ
│       │   ├── command_palette.py        # Command Palette toàn cục (Ctrl+Shift+P)
│       │   ├── help_dialog.py            # Hướng dẫn sử dụng song ngữ ngoại tuyến (F1)
│       │   ├── settings_service.py       # Cấu hình và đường dẫn chung
│       │   ├── logging_config.py         # Ghi nhật ký và lọc dữ liệu nhạy cảm
│       │   └── vault_module.py           # Đường dẫn tương thích 1.x
│       ├── apps/                         # [M8+] Các ứng dụng công việc tách biệt Zero-Bridge
│       │   ├── notepad/
│       │   │   ├── core/                 # Pure Python: TextDocument, ImageAssets, MarkdownFormatter, editor_commands.py, Ports
│       │   │   ├── application/          # DocumentService, SaveService, SessionService, SearchService, WorkspaceService
│       │   │   ├── infrastructure/       # Atomic LocalFS, Draft Store, markdown-it-py, Exporters
│       │   │   └── presentation/         # NotepadModule, Tabs, Zoom, Image Paste, Split Preview
│       │   │       ├── controllers/      # WorkspaceSearchController điều phối tìm kiếm trong tệp
│       │   │       └── widgets/          # WorkspaceTree hiển thị, lọc và chọn đường dẫn
│       │   ├── scratchpad/               # [M11/V1.2.0] Tiện ích offline (Transforms, JWT Decoder, Text Diff)
│       │   │   ├── core/                 # Pure Python: transforms.py, jwt_decoder.py, text_diff.py
│       │   │   └── presentation/         # ScratchpadModule, JwtTab, DiffTab
│       │   ├── scheduler/                # [V1.2.0+] Hẹn giờ công việc, To-do, TaskSortOrder & Reminder Popup
│       │   │   ├── core/                 # Pure Python: ScheduledTask, TaskSortOrder, Rules, Ports
│       │   │   ├── application/          # SchedulerService (CRUD, Snooze, Recurrence, Poll Due)
│       │   │   ├── infrastructure/       # JsonTaskStoreAdapter (atomic), .md template/snippet reader
│       │   │   └── presentation/         # SchedulerModule, SchedulerDashboardView, TaskFormController, TaskEditorDialog, TaskDetails, ReminderPopupDialog
│       │   └── vault/
│       │       ├── core/
│       │       │   ├── exceptions.py             # Hierarchy lỗi bảo mật (không chứa secret)
│       │       │   ├── models/
│       │       │   │   ├── vault.py              # VaultMeta, KeySlot, CipherAlgorithm, KdfParams
│       │       │   │   └── entry.py              # VaultEntry, EntryCategory | str, normalize_category, EntrySummary
│       │       │   ├── crypto/
│       │       │   │   ├── kdf.py                # Argon2id KDF wrapper
│       │       │   │   ├── ciphers.py            # AES-256-GCM, ChaCha20-Poly1305 AEAD registry
│       │       │   │   ├── envelope.py           # DEK/KEK wrap/unwrap, AAD canonical builder
│       │       │   │   ├── recovery.py           # Crockford Base32 32-char Recovery Key & normalizer
│       │       │   │   ├── keyfile.py            # Keyfile 2FA generator & composite secret
│       │       │   │   └── memory.py             # Pure-Python slice zeroing + MemoryWiperPort hook
│       │       │   ├── password/
│       │       │   │   ├── generator.py          # CSPRNG password & Diceware passphrase
│       │       │   │   ├── strength.py           # zxcvbn analyzer + localized suggestion codes
│       │       │   │   └── wordlist.py           # Diceware wordlist parser & validator
│       │       │   └── interfaces/
│       │       │       ├── repository.py         # VaultRepository Protocol
│       │       │       ├── clipboard.py          # ClipboardPort Protocol
│       │       │       ├── session.py            # SessionMonitorPort Protocol
│       │       │       ├── memory.py             # MemoryWiperPort Protocol
│       │       │       └── cloud.py              # CloudSyncPort (adapter lõi, chưa nối UI)
│       │       ├── application/
│       │       │   ├── session_state.py          # Giữ DEK bytearray, custom categories & entry cache
│       │       │   ├── auth_service.py           # Create, Unlock, Keyfile 2FA helpers, Re-auth, Lock
│       │       │   ├── entry_service.py          # CRUD, soft-delete/restore, in-memory search/filter
│       │       │   ├── clipboard_service.py      # Copy secret + SHA-256 Smart Auto-Clear state
│       │       │   ├── backup_service.py         # Export/Import .vault mã hóa tự chứa
│       │       │   ├── audit_service.py          # Weak / reused / stale password health audit
│       │       │   ├── sync_service.py           # Encrypted .vault sync & 5-version rotation
│       │       │   └── keyfile_service.py        # Đọc và ghi tệp khóa
│       │       ├── infrastructure/
│       │       │   ├── database/
│       │       │   │   ├── sqlite_repo.py        # SqliteVaultRepository (WAL, secure_delete, RLock)
│       │       │   │   └── migrations.py         # user_version migrations + .vault.bak
│       │       │   ├── os_clipboard/
│       │       │   │   ├── win32_clipboard.py    # Win32 ctypes + Exclude/CanIncludeInHistory flags
│       │       │   │   ├── posix_clipboard.py    # Dự phòng cho tương lai (đa nền tảng chưa kích hoạt)
│       │       │   │   └── fallback_clipboard.py # InMemoryClipboardAdapter cho test & headless
│       │       │   ├── security/
│       │       │   │   ├── ctypes_memory.py      # ctypes.memset RAM zeroing
│       │       │   │   └── win32_session.py      # WM_WTSSESSION_CHANGE & WM_POWERBROADCAST hook
│       │       │   └── cloud/
│       │       │       └── gdrive_sync.py        # Google Drive OAuth 2.0 PKCE + drive.file adapter (chưa nối UI)
│       │       └── presentation/
│       │           ├── vault_module.py   # Vòng đời phiên và khóa độc lập
│       │           └── views/
│       │               ├── category_helpers.py   # Chuẩn hóa & hộp thoại tạo phân loại tùy chỉnh
│       │               ├── main_window.py
│       │               ├── unlock_view.py
│       │               ├── create_vault_dialog.py
│       │               ├── recovery_dialog.py
│       │               ├── sensitive_auth_dialog.py # Xác thực lại Master Password (+ Keyfile) cho thao tác nhạy cảm
│       │               ├── main_vault_view.py    # Điều phối bộ lọc, lựa chọn và tín hiệu Vault
│       │               ├── vault/                # EntryTable, EntryDetails, VaultCommands và định dạng hiển thị
│       │               ├── entry_dialog.py
│       │               ├── generator_dialog.py
│       │               ├── audit_dialog.py
│       │               ├── settings_pages/       # GeneralPage, SecurityPage, NotepadPage
│       │               └── settings_dialog.py     # Lưu cấu hình và điều phối tác vụ nền
│       ├── core/                         # Import tương thích 1.x
│       ├── application/                  # Import tương thích 1.x
│       ├── infrastructure/               # resources.py và import tương thích 1.x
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
│       │   │   ├── explorer.py           # Tiện ích mở thư mục/tệp bằng Windows Explorer
│       │   │   ├── floating_toast.py     # Thông báo nổi không chặn có nút thao tác
│       │   │   ├── flow_layout.py        # Responsive wrapping FlowLayout cho toolbar & actions
│       │   │   ├── password_field.py     # Masked input + eye toggle + before-reveal guard
│       │   │   ├── strength_meter.py     # Thanh đo độ mạnh zxcvbn + gợi ý i18n
│       │   │   ├── workspace_splitter.py # Splitter thích ứng Danh sách / Chi tiết
│       │   │   └── copy_toast.py         # Toast đếm ngược Smart Auto-Clear
│       │   └── views/                    # Import tương thích 1.x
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
    participant Timer as "QTimer (10–60s, default 20s)"

    User->>UI: "Bam nut UI Copy (Copy Mat khau / Ghi chu; Ctrl+C thu cong bi chan)"
    UI->>ClipSvc: "copy_secret(secret)"
    ClipSvc->>ClipSvc: "sha256_digest = sha256(secret)"
    ClipSvc->>WinClip: "set_secret_text(secret)"
    WinClip->>WinClip: "OpenClipboard + SetUnicodeText + CanIncludeInClipboardHistory=0"
    ClipSvc-->>UI: "bat dau dem nguoc theo cau hinh"
    Timer-->>ClipSvc: "timeout"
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
    Trigger["Khóa Vault"] --> Stop["Dừng timer và tách phiên"]
    Stop --> Lock["Khóa phiên, xóa DEK và cache"]
    Lock --> Close["Checkpoint và đóng SQLite"]
    Close --> UI["Xóa dữ liệu giao diện và hiện UnlockView"]
    UI --> Clip["Đối chiếu Clipboard và xóa nếu khớp"]
    Clip --> Dialog["Dọn hộp thoại và cập nhật trạng thái"]
    Clip -->|ClipboardError| Retry["Thử lại sau 1 giây nếu SAP còn chạy"]
    Retry --> Clip
```

### 3.4. Luồng Xác Thực Lại Khi Thực Hiện Thao Tác Nhạy Cảm

Các thao tác ghi/xóa nhạy cảm gồm **Sửa Mật khẩu đã lưu**, **Chuyển vào Thùng rác**, **Xóa vĩnh viễn** và **Dọn sạch Thùng rác** luôn mở `SensitiveAuthDialog` và gọi `AuthService.require_master_password` để xác thực lại Master Password (+ Keyfile 2FA nếu Vault đang bật) **mỗi lần thực hiện**. Ngược lại, **Hoàn tác** 10 giây và **Khôi phục** từ Thùng rác không yêu cầu xác thực lại key.

*(Các luồng cũ Export Excel `.xlsx`, TOTP, Face Auth và DPAPI Quick Unlock 120s đã được loại bỏ để tinh gọn bề mặt tấn công.)*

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
  * `sap.main` thực hiện IPC Single-Instance (`SingleInstanceBridge`) và `--check` **trước khi** import `PySide6`; các thư viện nặng (`argon2`, `zxcvbn`, `markdown-it-py`) được lazy-import tại điểm sử dụng, giảm thời gian khởi tạo `build_main_window` và hiển thị `QSplashScreen` nhẹ tức thì.
  * `Win32SessionMonitor.start()` nhả `self._lock` trước khi chờ `_ready.wait()` và đảm bảo `_ready.set()` trong `try/finally`, khởi tạo message window trong `~11 ms` không tự khóa chéo.
  * Trên GUI thread chỉ xử lý render widget, input người dùng, cập nhật vị trí con trỏ `update_cursor` / `update_quick`, debounce thống kê `180 ms`, `QTimer` idle/clipboard/preview và nhận tín hiệu khóa từ `Win32SessionMonitor` qua `Qt.ConnectionType.QueuedConnection`.
* **Worker Thread (`QThreadPool` + `WorkerRunnable`):** Thực hiện toàn bộ tác vụ blocking > 20ms:
  * `Argon2id` key derivation (Unlock, Create Vault, Recovery, Change Master Password, Keyfile 2FA enable/disable, và xác thực lại thao tác nhạy cảm).
  * `Security Audit` (quét `zxcvbn` + kiểm tra tái sử dụng/quá hạn trên bản snapshot `VaultEntry` tách biệt session; hủy hiển thị nếu Vault khóa giữa chừng).
  * `Re-encrypt All` / `Rotate DEK` toàn bộ Vault (tái sử dụng 1 ngữ cảnh AEAD `build_aead_cipher` trong mỗi lô với `nonce` 12-byte CSPRNG mới hoàn toàn).
  * Đọc Keyfile 2FA có giới hạn kích thước `[32 B, 16 MiB]` và backup/import file `.vault` lớn.
  * Parse/Render Markdown trên tệp `> min(large_file_preview_limit_bytes, 16 KB)`, Find in Files xuyên thư mục workspace (`os.scandir`), và xuất HTML/PDF tương tác (phần ghi `QPdfWriter` đồng bộ lại gọn trên GUI thread sau khi worker render HTML xong).

### 4.2. An toàn đồng thời với SQLite (`SqliteVaultRepository`)

* Do `WorkerRunnable` chạy trên thread pool, `SqliteVaultRepository` mở kết nối với `check_same_thread=False` nhưng **mọi thao tác DB đều đi qua một `threading.RLock` duy nhất** và transaction context manager (`with self._write_tx(...):`). Các tác vụ xóa hàng loạt (`delete_entries_permanent`) gom vào một transaction `BEGIN IMMEDIATE` bằng `executemany`, và kiểm tra yêu cầu Keyfile 2FA (`inspect_keyfile_required`) chỉ mở `?mode=ro` một lần không kích hoạt ghi PRAGMA.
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
└── ClipboardError              # Lỗi Win32 OpenClipboard / SetClipboardData
```

### 5.2. Chính sách Logging

* Logging mặc định ghi ở mức `INFO` vào `%LOCALAPPDATA%\SAP\logs\sap.log` (RotatingFileHandler giới hạn dung lượng).
* Tích hợp `SecretRedactionFilter` chặn mọi trường có tên nhạy cảm; exception trong `core/crypto/` chỉ ghi mã lỗi, `vault_id` (UUID), `slot_type`, hoặc `entry_id` — **tuyệt đối không ghi mật khẩu, khóa, salt, nonce, hay nội dung field**.

### 5.3. Kiểm Định Tự Động & GitHub Actions (`CI/CD`)

* Hệ thống CI/CD chuẩn hóa qua [ci.yml](../.github/workflows/ci.yml) (chạy trên push/PR nhánh chính) và [release.yml](../.github/workflows/release.yml) (đóng gói Windows portable khi gắn tag `v*`; hỗ trợ macOS/Linux đặt trong lộ trình phát triển thêm).
* Quy trình kiểm thử tự động áp dụng 3 cổng liên hoàn: `static-analysis` (`ruff`, `mypy --strict`, kiểm tra AST tách lớp) → `test-suite` (`QT_QPA_PLATFORM=offscreen`, `>= 95%` coverage cho crypto/database) → `packaging-smoke` (`packaging/build.py` kiểm soát `< 60 MB` và `--smoke`). Chi tiết xem tại [CI_CD.md](CI_CD.md).
