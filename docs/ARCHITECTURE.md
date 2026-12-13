# SAP — Kiến Trúc Hệ Thống (ARCHITECTURE)

Tài liệu này quy định cấu trúc mã nguồn, ranh giới phụ thuộc giữa các tầng, luồng thực thi cốt lõi và mô hình luồng (threading) cho dự án **SAP**. Mọi cài đặt phải bám sát đặc tả bảo mật trong [SPEC.md](SPEC.md).

---

## 1. Kiến Trúc Phân Tầng (Clean Architecture / Ports & Adapters)

SAP áp dụng kiến trúc 4 tầng với quy tắc phụ thuộc một chiều hướng vào tâm (`core`):

```mermaid
flowchart TD
    Main["main.py (Composition Root / DI)"]
    Pres["presentation (PySide6 Views, ViewModels, QSS, i18n)"]
    App["application (Use Cases: Auth, Entry, Clipboard, Backup)"]
    Core["core (Pure Python: Crypto, Envelope, Password, Models, Ports)"]
    Infra["infrastructure (SQLite Repo, Win32 Clipboard, Excel, OS Memory/Session)"]

    Main --> Pres
    Main --> App
    Main --> Infra
    Pres --> App
    Pres --> Core
    App --> Core
    Infra --> Core
```

### Quy tắc phụ thuộc nghiêm ngặt

1. **`core/` (Domain & Crypto Core):**
   * Thuần Python + thư viện mật mã (`cryptography`, `argon2-cffi`, `zxcvbn`) và `secrets`/`hmac`/`json`/`dataclasses`.
   * **CẤM** import `PySide6`, `sqlite3`, `ctypes`, `openpyxl`, `msoffcrypto`, hay các module OS-specific.
   * Định nghĩa các `Protocol` (Ports) trong `core/interfaces/` để tầng `infrastructure` triển khai.
2. **`application/` (Use Cases & Session State):**
   * Điều phối luồng nghiệp vụ (`AuthService`, `EntryService`, `ClipboardService`, `BackupService`, `AuditService`, `SyncService`, `SettingsService`).
   * Chỉ phụ thuộc vào `core/` (models, crypto, interfaces). **CẤM** import `PySide6.QtWidgets` hoặc `sqlite3`.
3. **`infrastructure/` (Adapters):**
   * Cài đặt cụ thể các Ports: `SqliteVaultRepository`, `Win32ClipboardAdapter`, `PosixClipboardAdapter`, `InMemoryClipboardAdapter`, `MsOffCryptoExcelExporter`, `CtypesMemoryWiper`, `Win32SessionMonitor`, `Win32DpapiQuickUnlockStore`, `GoogleDriveSyncAdapter`.
4. **`presentation/` (PySide6 UI):**
   * Quản lý giao diện Qt6, QSS themes (`dark.qss`, `light.qss`), i18n (`vi.json`, `en.json`), keyboard shortcuts, và `QThreadPool` workers để không bao giờ chặn GUI thread.
5. **`plugins/` (Optional Modules):**
   * Chứa các phần mở rộng nặng/tùy chọn (như `plugins/face_auth/`), tách rời hoàn toàn khỏi core bundle (`< 60 MB`) và chỉ kết nối qua interface trong `core/interfaces/`.
6. **`main.py` (Composition Root):**
   * Khởi tạo adapters theo hệ điều hành, tiêm dependencies (manual DI gọn nhẹ) vào application services và mở `MainWindow` / `UnlockView`.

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
│   ├── SPEC.md
│   ├── ARCHITECTURE.md
│   └── ROADMAP.md
├── src/
│   └── sap/
│       ├── __init__.py
│       ├── main.py                       # Composition Root & App Bootstrap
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
│       │   ├── session_state.py          # Giữ DEK bytearray, custom categories & TTL re-auth 300s
│       │   ├── auth_service.py           # Create, Unlock, 2FA, Quick Unlock, Sensitive Re-auth, Lock
│       │   ├── entry_service.py          # CRUD, soft-delete/restore, in-memory search/filter
│       │   ├── clipboard_service.py      # Copy secret + SHA-256 Smart Auto-Clear state
│       │   ├── backup_service.py         # Export/Import .vault & Protected Excel orchestration
│       │   ├── audit_service.py          # Weak / reused / stale password health audit
│       │   ├── sync_service.py           # Encrypted .vault sync & 5-version rotation
│       │   └── settings_service.py       # Đọc/ghi settings.json (chỉ cấu hình non-sensitive)
│       ├── infrastructure/
│       │   ├── resources.py              # resource_path() hỗ trợ dev & PyInstaller _MEIPASS
│       │   ├── database/
│       │   │   ├── sqlite_repo.py        # SqliteVaultRepository (WAL, secure_delete, RLock)
│       │   │   └── migrations.py         # user_version migrations + .vault.bak
│       │   ├── os_clipboard/
│       │   │   ├── win32_clipboard.py    # Win32 ctypes + Exclude/CanIncludeInHistory flags
│       │   │   ├── posix_clipboard.py    # macOS/Linux clipboard adapter (pbcopy/wl-copy/xclip)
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
│       │       ├── sensitive_auth_dialog.py # Xác thực lại Master Password sau Quick Unlock (5m)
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

    User->>UI: "Nhan Ctrl+C hoac nut Copy"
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

### 3.5. Luồng Xác Thực Nhạy Cảm Sau Quick Unlock (5-Minute Re-auth Gate)

```mermaid
flowchart TD
    QUnlock["Mo khoa nhanh thanh cong (unlocked_via_quick_unlock = true)"] --> Browse["Xem danh sach tieu de, phan loai, tim kiem, username binh thuong"]
    Browse --> Action["Nguoi dung bam Hien mat khau / Copy Mat khau / Copy TOTP"]
    Action --> Check{"Cua so xac thuc 300s\ncon hieu luc?"}
    Check -- "Het han hoac lan dau" --> Prompt["Mo SensitiveAuthDialog -> chay Argon2id tren QThreadPool"]
    Prompt --> Verify{"Master Password\n(+ Keyfile neu co) dung?"}
    Verify -- "Sai hoac Huy" --> Block["Giu che & chan sao chep Clipboard"]
    Verify -- "Dung" --> Grant["Ghi moc monotonic (hieu luc 5 phut) + bat Timer 300s -> thuc thi tac vu"]
    Check -- "Con hieu luc (< 300s)" --> GrantDirect["Thuc thi xem / sao chep ngay khong hoi lai"]
    Grant --> Expire["Het 5 phut -> Timer tu che lai truong mat khau & reset cua so"]
```

---

## 4. Mô Hình Luồng (Threading & Concurrency)

### 4.1. Nguyên tắc bất biến của Qt GUI Thread

* **Main/GUI Thread:** Chỉ xử lý render widget, input người dùng, `QTimer` idle/clipboard và nhận tín hiệu khóa từ `Win32SessionMonitor` qua `Qt.ConnectionType.QueuedConnection`.
* **Worker Thread (`QThreadPool` + `WorkerRunnable`):** Thực hiện toàn bộ tác vụ blocking > 20ms:
  * `Argon2id` key derivation (Unlock, Create Vault, Recovery, Change Master Password, Re-auth trước Export Excel và Quick Unlock sensitive re-auth 5 phút).
  * `Re-encrypt All` / `Rotate DEK` toàn bộ Vault.
  * Sinh và mã hóa `.xlsx` trong RAM.
  * Backup/Import file `.vault` lớn.

### 4.2. An toàn đồng thời với SQLite (`SqliteVaultRepository`)

* Do `WorkerRunnable` chạy trên thread pool, `SqliteVaultRepository` mở kết nối với `check_same_thread=False` nhưng **mọi thao tác DB đều đi qua một `threading.RLock` duy nhất** và transaction context manager (`with self._write_tx(...):`).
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
