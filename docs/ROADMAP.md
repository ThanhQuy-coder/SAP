# SAP — Lộ Trình Phát Triển (ROADMAP: Vault M0–M6)

> **Tình trạng:** Hoàn thành 14/12/2026 (`v1.0 -> v2.0`)
>
> [!IMPORTANT]
> **Lộ trình mới (v3.0+ — Nền tảng Đa Ứng Dụng & Notepad Markdown):**  
> Sau khi hoàn thành toàn bộ các mốc M0–M6 cho Password Manager, dự án được mở rộng thành **nền tảng đa ứng dụng phục vụ công việc** với tích hợp phân hệ lớn **SAP Notepad**. Vui lòng xem lộ trình mới chi tiết tại **[docs/ROADMAP_NOTEPAD.md](ROADMAP_NOTEPAD.md)** và đặc tả kỹ thuật tại **[docs/NOTEPAD_SPEC.md](NOTEPAD_SPEC.md)**.

Lộ trình nền tảng ban đầu chia làm các mốc rõ ràng từ **M0 -> M4** cho bản **MVP v1.0** (Windows 10/11-first, gọn nhẹ, bảo mật lõi hoàn chỉnh) và **M5 -> M6** cho các bản mở rộng **v1.1** và **v2.0**.

---

## Tổng Quan Các Cột Mốc

| Mốc    |    Phiên bản     |       Trạng thái       | Trọng tâm chính                                                               | Cổng kiểm định (Quality Gate)                                       |
| :----- | :--------------: | :--------------------: | :---------------------------------------------------------------------------- | :------------------------------------------------------------------ |
| **M0** |     MVP prep     | Hoàn thành (`9d19c9b`) | Khung dự án `uv`, CI, logging an toàn, resource helper                        | `ruff`, `mypy`, `pytest` chạy xanh                                  |
| **M1** |     MVP core     | Hoàn thành (`aa29061`) | Crypto Envelope, Argon2id, Generator/zxcvbn, SQLite Blind Storage             | 100% pass; coverage `99.49%` (`core/crypto`), `97.73%` (`database`) |
| **M2** |    MVP app/OS    | Hoàn thành (`54b87eb`) | Application services, Win32 Clipboard, Excel Export, Session Hook             | Integration & security leak tests pass 100%                         |
| **M3** |      MVP UI      | Hoàn thành (`696c65b`) | PySide6 Views, QSS Dark/Light themes, i18n `vi`/`en`, Worker threading        | UI tests & non-blocking UX verified                                 |
| **M4** | **v1.0 Release** | Hoàn thành (`1c95dc0`) | Security Audit toàn diện, PyInstaller `--onedir` `< 60 MB`, smoke test `.exe` | `SAP-win64-portable.zip` đạt `31.25 MB` + `--smoke` pass            |
| **M5** |     **v1.1**     | Hoàn thành (`af2c19b`) | TOTP, Keyfile 2FA, Google Drive Sync (5 versions), Audit Dashboard            | Loopback sync + conflict tests + Windows CI                         |
| **M6** |     **v2.0**     | Hoàn thành (`d6390d9`) | Windows DPAPI Quick Unlock, optional Face Auth plugin (`onnxruntime`)         | DPAPI + liveness tests + tách rời bundle chính (`< 60 MB`)          |

---

## Chi Tiết Từng Mốc

### M0 — Khởi Tạo Khung Dự Án & Công Cụ Chất Lượng

- **Công việc:**
  - Cấu hình `pyproject.toml` quản lý bằng `uv` (Python `>=3.12`), khai báo dependencies (`PySide6-Essentials`, `cryptography`, `argon2-cffi`, `zxcvbn`, `openpyxl`, `msoffcrypto-tool`) và dev tools (`ruff`, `mypy`, `pytest`, `pytest-cov`, `pytest-qt`, `pyinstaller`).
  - Thiết lập cấu trúc thư mục `src/sap/` theo [ARCHITECTURE.md](ARCHITECTURE.md).
  - Cài đặt `infrastructure/resources.py` (`resource_path()`) và hệ thống logging có bộ lọc che secret.
  - Cấu hình `.github/workflows/ci.yml` chạy `ruff`, `mypy src tests`, `pytest` tự động trên Windows runner.
- **Tiêu chí hoàn thành (DoD):**
  - `uv sync` cài sạch không xung đột.
  - `uv run ruff check .`, `uv run mypy src tests`, `uv run pytest` chạy thành công trên local và GitHub Actions.

---

### M1 — Lõi Mật Mã, Bộ Sinh Mật Khẩu & Blind SQLite Storage

- **Công việc:**
  - Triển khai `core/models/` (`VaultMeta`, `KeySlot`, `VaultEntry`, `EntryCategory`, `CipherAlgorithm`).
  - Triển khai `core/crypto/`:
    - `kdf.py`: `Argon2id` (`64 MiB`, `t=3`, `p=4`).
    - `ciphers.py`: `AES-256-GCM` & `ChaCha20-Poly1305` kèm check nonce 12-byte.
    - `envelope.py`: Wrap/unwrap `DEK`, xây dựng canonical `AAD`.
    - `recovery.py`: Sinh & chuẩn hóa Crockford Base32 32 ký tự (`XXXX-XXXX-...`).
    - `memory.py`: Zeroing buffer + kết nối `CtypesMemoryWiper`.
  - Triển khai `core/password/`: `generator.py` (`secrets` random + Diceware `diceware_en.txt`) và `strength.py` (`zxcvbn` + gợi ý chuẩn hóa).
  - Triển khai `infrastructure/database/`: `sqlite_repo.py` (`WAL`, `secure_delete=ON`, `wal_checkpoint(TRUNCATE)`, `RLock`) và `migrations.py` (`user_version = 1`, `.vault.bak`).
- **Tiêu chí hoàn thành (DoD):**
  - Unit test đầy đủ cho từng thuật toán AEAD, test tampering AAD/ciphertext, test chuẩn hóa Recovery Key (`O->0`, `I/L->1`).
  - Security test xác minh: file `.vault` sau khi ghi 100 entries không chứa chuỗi plaintext của `title`, `username`, `password`, `url`, `notes`; sau khi xóa vĩnh viễn và checkpoint không còn sót plaintext trong file nhị phân `.vault`.
  - Độ phủ (`pytest-cov`) đạt **>= 95%** tại `core/crypto/` và `infrastructure/database/`.

---

### M2 — Application Services, Win32 Clipboard & Protected Excel Export

- **Công việc:**
  - Triển khai `SessionState`, `AuthService` (Create, Unlock, Recover + bắt buộc đổi Master Password, Change Password, Rotate DEK, Re-encrypt All, Lock).
  - Triển khai `EntryService` (CRUD, Soft-Delete vào Thùng rác, Restore, Empty Trash, tìm kiếm in-memory).
  - Triển khai `Win32ClipboardAdapter` (`ExcludeClipboardContentFromMonitorProcessing`, `CanIncludeInClipboardHistory = 0`) + `ClipboardService` (SHA-256 Smart Auto-Clear 20s).
  - Triển khai `Win32SessionMonitor` bắt `WM_WTSSESSION_CHANGE` (Lock) và `WM_POWERBROADCAST` (Sleep).
  - Triển khai `MsOffCryptoExcelExporter` (`openpyxl` -> `BytesIO` -> `msoffcrypto-tool` -> atomic write) + `BackupService` (Export/Import `.vault` bằng `sqlite3.Connection.backup()`).
- **Tiêu chí hoàn thành (DoD):**
  - Test round-trip Excel Export: tạo `.xlsx` mã hóa, giải mã ngược lại bằng `msoffcrypto-tool` và kiểm tra khớp 100% dữ liệu; đảm bảo thư mục `%TEMP%` không phát sinh file `.xlsx`.
  - Test Smart Auto-Clear: không xóa clipboard nếu nội dung đã bị người dùng ghi đè bằng chuỗi khác.
  - Test Rotate DEK & Re-encrypt All bảo toàn dữ liệu nguyên vẹn khi chuyển qua lại `AES-256-GCM` <-> `ChaCha20-Poly1305`.

---

### M3 — Giao Diện PySide6, QSS Themes & Đa Ngôn Ngữ (`vi` / `en`)

- **Công việc:**
  - Triển khai `i18n/translator.py` cùng `vi.json` và `en.json`; hỗ trợ chuyển ngôn ngữ trực tiếp.
  - Thiết kế hệ thống `themes/tokens.py`, `dark.qss`, `light.qss` thuần Qt6.
  - Xây dựng các view & component:
    - `UnlockView` (chọn/mở Multi-Vault, nhập Master Password, link sang Recovery).
    - `CreateVaultDialog` (kiểm tra Master Password policy >= 12 ký tự + `zxcvbn`, hiển thị Recovery Key một lần kèm bước xác nhận đã lưu).
    - `MainVaultView` (tìm kiếm real-time `Ctrl+F`, sidebar category/favorite/trash, bảng tài khoản, copy nhanh `Ctrl+C` kèm `CopyToast` đếm ngược).
    - `EntryDialog` (tạo/sửa entry, `PasswordField` có eye-toggle, nhúng `StrengthMeter`).
    - `GeneratorDialog` (random password + Diceware passphrase).
    - `SettingsDialog` (theme, ngôn ngữ, cipher mặc định + nút Re-encrypt All, thời gian Auto-Lock & Clipboard, Change Master Password, Rotate DEK, Export/Import `.vault`, Export Excel cảnh báo đỏ).
  - Bọc toàn bộ tác vụ nặng bằng `QThreadPool` / `QRunnable`.
- **Tiêu chí hoàn thành (DoD):**
  - Không có bất kỳ chuỗi giao diện nào hardcode ngoài `vi.json` / `en.json`.
  - Ứng dụng không bị treo GUI khi `Argon2id` chạy hoặc khi Re-encrypt 1,000 bản ghi.
  - Phím tắt `Ctrl+F`, `Ctrl+N`, `Ctrl+C`, `Ctrl+Shift+C`, `Ctrl+L` hoạt động chính xác.

---

### M4 — Hardening, Security Audit & Đóng Gói Phát Hành v1.0

- **Công việc:**
  - Viết bộ `tests/security/` kiểm tra toàn trình: scan file `.vault`, scan `%TEMP%`, scan file log sau khi mở khóa/sửa/xóa/export, verify `bytearray` DEK về toàn byte `0x00` sau khi `lock()`.
  - Tạo `packaging/pyinstaller.spec` & `packaging/build.py` dùng `--onedir`, loại bỏ các module Qt thừa (`QtWebEngine*`, `QtQuick*`, `QtQml*`, `QtMultimedia*`, `Qt3D*`, `QtPdf*`).
  - Kiểm tra kích thước gói sau nén/phân phối (mục tiêu **< 60 MB**).
  - Kiểm thử chạy thử bản build trên máy Windows sạch không cài Python (Create Vault -> Add/Edit/Search -> Copy -> Auto-Clear -> Auto-Lock -> Recovery Key -> Export/Import `.vault` & `.xlsx`).
- **Tiêu chí hoàn thành (DoD):**
  - `ruff`, `mypy`, `pytest` pass **100%**.
  - Kích thước bản đóng gói đạt mục tiêu **< 60 MB**.
  - Pass toàn bộ checklist trong 4 Agent Skills.

---

## Các Pha Mở Rộng Sau v1.0

### M5 — v1.1 (2FA, Cloud Sync & Kiểm Định Bảo Mật)

- **TOTP & Keyfile:** Hỗ trợ sinh mã 2FA 6 số chuẩn RFC 6238 (`core/password/totp.py`) trong `VaultEntry` (`totp_secret`) và tùy chọn Keyfile 2FA cho Vault (`slot_type = 'keyfile'`).
- **Google Drive Sync:** OAuth 2.0 scope `drive.file`, đồng bộ `.vault` mã hóa kèm xoay vòng 5 phiên bản backup gần nhất, phát hiện xung đột theo timestamp/hash.
- **Security Dashboard:** Thống kê mật khẩu yếu, mật khẩu dùng lại, mật khẩu cũ > 365 ngày.
- **Release Windows CI:** Tự động build gói Windows portable (`SAP-win64-portable.zip`). *(Phát triển thêm: hỗ trợ macOS `.app`/`.dmg` và Linux `AppImage` ở pha mở rộng đa nền tảng trong tương lai.)*

### M6 — v2.0 (Sinh Trắc Học & Quick Unlock Tùy Chọn)

- **Windows Hello / DPAPI Quick Unlock:** Lưu DEK vào `slot_type = 'quick_unlock'` được bảo vệ ở tầng phần cứng/OS.
- **Webcam Face Quick Unlock (Optional Module):** Tách riêng khỏi core bundle để giữ app chính gọn nhẹ; sử dụng `onnxruntime` + liveness detection (chớp mắt / quay đầu) để mở khóa slot `quick_unlock`, không thay thế Master Password hay Recovery Key.
