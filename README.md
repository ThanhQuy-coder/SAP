<p align="center">
  <img src="src/sap/assets/icons/sap_shield.svg" alt="SAP Logo" width="72" height="72" />
</p>

<h1 align="center">SAP — Trình Quản Lý Mật Khẩu Cục Bộ An Toàn</h1>

<p align="center">
  <strong>Local-First • Không phụ thuộc máy chủ hãng thứ ba • Gọn nhẹ (&lt; 60 MB) • Bảo mật chuẩn mật mã hiện đại</strong>
</p>

**SAP** là ứng dụng desktop giúp bạn lưu trữ, tìm kiếm, sinh mới và sao chép mật khẩu một cách an toàn ngay trên máy tính cá nhân (tối ưu cho **Windows 10/11**, kiến trúc mở rộng sang macOS/Linux). Toàn bộ dữ liệu nằm hoàn toàn trong các tệp `.vault` do chính bạn nắm giữ — không bắt buộc tạo tài khoản đám mây, không gửi mật khẩu thô ra ngoài máy.

---

## Giao diện ứng dụng thực tế

| Màn hình mở khóa Multi-Vault (Dark) | Quản lý tài khoản & TOTP (Dark) |
| :---: | :---: |
| ![Màn hình mở khóa SAP](docs/images/sap-unlock.png) | ![Giao diện chính SAP Dark Mode](docs/images/sap-vault-dark.png) |

<details>
<summary>Xem thêm giao diện Light Mode</summary>

![Giao diện chính SAP Light Mode](docs/images/sap-vault-light.png)

</details>

---

## Tính năng nổi bật

### 1. Trải nghiệm quản lý mật khẩu hàng ngày
* **Quản lý nhiều Vault độc lập (Multi-Vault):** Dễ dàng tạo, mở hoặc chuyển đổi giữa các kho mật khẩu riêng (ví dụ: *Cá nhân*, *Công việc*) dưới dạng tệp `.vault` gọn nhẹ, dễ sao chép mang theo.
* **Tìm kiếm tức thì & hỗ trợ tiếng Việt không dấu:** Gõ `ngan hang` vẫn tìm thấy ngay `Ngân hàng ACB`, lọc nhanh theo phân loại (*Web, Ngân hàng, Game, Công việc, Ghi chú bảo mật*), mục yêu thích hoặc Thùng rác.
* **Bộ sinh mật khẩu & đánh giá độ mạnh thông minh:** Tạo mật khẩu ngẫu nhiên mạnh hoặc cụm từ **Passphrase** dễ nhớ (`4–10` từ), đi kèm phân tích độ mạnh `zxcvbn` cảnh báo ngày sinh, phím liền kề (`qwerty`) và gợi ý cải thiện rõ ràng.
* **Tích hợp sẵn mã xác thực 2FA (TOTP):** Lưu secret 2FA cho từng tài khoản và hiển thị mã OTP 6 số kèm thời gian đếm ngược ngay trong khung chi tiết.
* **Kiểm tra sức khỏe mật khẩu (Security Audit):** Quét toàn bộ Vault để phát hiện mật khẩu yếu, mật khẩu dùng chung giữa nhiều dịch vụ hoặc đã quá `365` ngày chưa đổi.
* **Giao diện hiện đại & song ngữ trực tiếp:** Hỗ trợ **Dark / Light Mode** và chuyển đổi tức thì **Tiếng Việt / English**; mọi tác vụ mã hóa nặng chạy ngầm để cửa sổ không bao giờ bị treo (*Not Responding*).
* **Đóng gói gọn nhẹ, chạy độc lập:** Build Windows `--onedir` khởi động nhanh, gói nén phân phối chỉ **`~31.3 MB`** (vượt xa mục tiêu `< 60 MB`).

### 2. Kiến trúc bảo vệ dữ liệu chuyên sâu (Under the Hood)
* **Envelope Encryption (`DEK` / `KEK`) & Recovery Key:** Toàn bộ Vault được mã hóa bởi khóa dữ liệu `DEK 256-bit` giữ trong `bytearray` và bị ghi đè `0x00` qua `ctypes.memset` ngay khi khóa. Lớp mở khóa hàng ngày dùng `Argon2id` (`64 MiB`, `time_cost=3`, `parallelism=4`), đi kèm **Recovery Key** 32 ký tự Crockford Base32 để khôi phục khi quên mật khẩu.
* **AEAD Crypto Agility:** Chỉ cho phép **`AES-256-GCM`** (mặc định) và **`ChaCha20-Poly1305`**, mỗi bản ghi sinh `nonce` 12-byte ngẫu nhiên riêng (`secrets`) và gắn `AAD` chống tráo/rollback dòng dữ liệu. Hỗ trợ chuyển thuật toán theo kiểu lazy hoặc bấm **Re-encrypt All** và **Rotate DEK**.
* **SQLite Blind Storage:** Mọi thông tin nhạy cảm (`title`, `category`, `tags`, `username`, `password`, `url`, `notes`, timestamps, `deleted_at`, `totp_secret`) nằm trong `encrypted_blob`; bật `PRAGMA secure_delete=ON` (ghi đè `0x00` khi xóa vĩnh viễn) và `WAL` checkpoint.
* **Bảo mật Clipboard & Tự động khóa:** Chặn lưu lịch sử `Win + V` và Cloud Clipboard trên Windows (`ExcludeClipboardContentFromMonitorProcessing`, `CanIncludeInClipboardHistory = 0`, `CanUploadToCloudClipboard = 0`), **Smart Auto-Clear** chỉ xóa clipboard sau `20s` nếu `SHA-256` vẫn khớp, tự khóa khi rảnh (`5` phút) hoặc khi Windows Lock/Sleep.
* **Sao lưu linh hoạt & Export Excel không tệp tạm:** Hỗ trợ Export/Import `.vault` mã hóa, tính năng phụ Export Excel `.xlsx` (cảnh báo đỏ, xác thực lại Master Password, dựng file trong `io.BytesIO()` và mã hóa OOXML Agile AES-256 bằng `msoffcrypto-tool` không chạm `%TEMP%`), đồng bộ Google Drive (`drive.file`, xoay vòng 5 phiên bản) và mở rộng **Keyfile 2FA** / **Windows DPAPI Quick Unlock** (kèm plugin tùy chọn Face Liveness tách rời khỏi bundle chính).

---

## Kiến trúc hệ thống

SAP áp dụng **Clean Architecture (Ports & Adapters)** với quy tắc phụ thuộc một chiều hướng vào tâm `core/`, đảm bảo tách biệt hoàn toàn logic mật mã thuần Python khỏi giao diện Qt6 và hệ điều hành:

```mermaid
flowchart TB
    Root["main.py (Composition Root & DI)"]

    subgraph Pres["Presentation Layer — PySide6 / Qt6"]
        UI["Views & Dialogs (Unlock, MainVault, Entry, Generator, Audit, Settings)"]
        ThemeI18n["Pure QSS Themes (Dark/Light) + Bilingual i18n (vi/en)"]
        Workers["QThreadPool Workers (Non-blocking Argon2id & Export)"]
    end

    subgraph App["Application Layer — Use Cases"]
        Services["AuthService • EntryService • ClipboardService • BackupService • AuditService • SyncService"]
        Session["UnlockedSession (DEK bytearray + In-Memory Index)"]
    end

    subgraph Core["Core Layer — Pure Python (Zero UI / DB / OS imports)"]
        Crypto["Crypto Engine (Argon2id, AES-GCM, ChaCha20, Envelope AAD, Recovery, Keyfile)"]
        Pwd["Password Engine (CSPRNG Generator, Diceware, zxcvbn, RFC 6238 TOTP)"]
        Ports["Domain Models & Port Protocols (VaultRepository, ClipboardPort, QuickUnlockPort, CloudSyncPort)"]
    end

    subgraph Infra["Infrastructure Layer — OS & Library Adapters"]
        DB["SQLite Blind Storage (WAL + secure_delete=ON + Migrations)"]
        OSWin["Win32 Clipboard (Chặn Win+V) • Session Monitor • ctypes.memset • DPAPI"]
        ExportCloud["RAM-only Excel Exporter (msoffcrypto) • Google Drive Sync • POSIX Clipboard"]
    end

    subgraph Plugins["Optional Plugins — Tách rời Core Bundle"]
        Face["plugins/face_auth (Liveness Blink/Pose + Optional onnxruntime)"]
    end

    Root --> Pres
    Root --> App
    Root --> Infra
    Pres --> App
    Pres --> Core
    App --> Core
    Infra --> Core
    Plugins -.->|"Gated via FaceQuickUnlockPort"| Core
```

> Chi tiết sơ đồ tuần tự (Unlock, Copy & Smart Auto-Clear, Lock & RAM Hygiene, Zero-Temp Excel Export) và cấu trúc thư mục đầy đủ xem tại [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Cài đặt & Khởi chạy (`uv`)

### Yêu cầu
* **Python 3.12+**
* **`uv`** (công cụ quản lý môi trường chuẩn của dự án)
* Windows 10/11 (hỗ trợ đầy đủ Win32 Clipboard, Session Lock Monitor và DPAPI; có fallback POSIX cho macOS/Linux)

### Chạy từ mã nguồn

```powershell
# Cài đặt dependencies lõi + dev tools
uv sync

# Chạy ứng dụng desktop SAP
uv run sap

# Chạy kiểm tra khởi động nhanh (không mở cửa sổ GUI)
uv run sap --check

# (Tùy chọn) Cài thêm dependencies cho plugin Face Auth (v2.0)
uv sync --extra face-auth
```

---

## Kiểm định chất lượng & Bảo mật

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests packaging\build.py
uv run pytest -v
```

Kiểm tra độ phủ tối thiểu `>= 95%` cho tầng mật mã và cơ sở dữ liệu:

```powershell
uv run pytest --cov=src/sap/core/crypto --cov-fail-under=95 --cov-report=term-missing
uv run pytest --cov=src/sap/infrastructure/database --cov-fail-under=95 --cov-report=term-missing
```

---

## Đóng gói bản phát hành Windows (`< 60 MB`)

Dự án dùng `PySide6-Essentials` và `PyInstaller --onedir` (khởi động nhanh, không giải nén ra `%TEMP%`, giảm cảnh báo nhầm từ AV), tạo gói phân phối portable:

```powershell
uv run python packaging/build.py
```

Đầu ra tại `dist/`:
* `dist/SAP/SAP.exe` — thư mục chạy độc lập (`~76.4 MB` giải nén).
* `dist/SAP-win64-portable.zip` — gói nén phân phối (`~31.3 MB`, dưới ngưỡng mục tiêu `60 MB`).
* Tự động chạy kiểm thử `--smoke` trực tiếp trên `SAP.exe` để xác minh resource, crypto, SQLite, Excel export và khởi tạo GUI.

---

## Phím tắt & Đường dẫn dữ liệu

| Phím tắt | Chức năng |
| :--- | :--- |
| `Ctrl + F` | Focus thanh tìm kiếm real-time |
| `Ctrl + N` | Tạo tài khoản mới |
| `Ctrl + C` | Sao chép mật khẩu tài khoản đang chọn (kèm Smart Auto-Clear) |
| `Ctrl + Shift + C` | Sao chép tên đăng nhập |
| `Ctrl + L` | Khóa Vault khẩn cấp và xóa sạch `DEK` khỏi RAM |

* **Vault gợi ý mặc định:** `%LOCALAPPDATA%\SAP\vaults\` (hỗ trợ Multi-Vault tại bất kỳ vị trí nào trên đĩa)
* **Cấu hình không nhạy cảm:** `%LOCALAPPDATA%\SAP\config\settings.json`
* **Log đã lọc secret:** `%LOCALAPPDATA%\SAP\logs\sap.log`
* **DPAPI Quick Unlock blobs:** `%LOCALAPPDATA%\SAP\quick_unlock\`

---

## Tài liệu dự án & AI Agent Rules

* [Đặc tả kỹ thuật & Threat Model (docs/SPEC.md)](docs/SPEC.md)
* [Kiến trúc & Luồng thực thi (docs/ARCHITECTURE.md)](docs/ARCHITECTURE.md)
* [Lộ trình phát triển M0–M6 (docs/ROADMAP.md)](docs/ROADMAP.md)
* [Luật cốt lõi cho AI Coding Agent (GEMINI.md)](GEMINI.md)
* Bộ kỹ năng chuyên biệt tại `.agents/skills/`:
  * [crypto-security-audit](.agents/skills/crypto-security-audit/SKILL.md)
  * [sqlite-vault-storage](.agents/skills/sqlite-vault-storage/SKILL.md)
  * [desktop-ui-ux](.agents/skills/desktop-ui-ux/SKILL.md)
  * [python-packaging-release](.agents/skills/python-packaging-release/SKILL.md)
