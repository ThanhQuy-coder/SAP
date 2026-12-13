---
description: Quy tắc kiến trúc, bảo mật và quy trình phát triển bắt buộc cho dự án SAP Password Manager.
---

# SAP — Luật Cốt Lõi Cho AI Coding Agent

Dự án **SAP** là ứng dụng quản lý mật khẩu cục bộ (local-first, Windows 10/11-first ở MVP v1.0) viết bằng **Python 3.12+**, đóng gói độc lập và đặt bảo mật mật mã lên hàng đầu.
Mọi thay đổi code, tài liệu hoặc cấu hình trong repository này bắt buộc tuân thủ tài liệu đặc tả tại [docs/SPEC.md](docs/SPEC.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) và [docs/ROADMAP.md](docs/ROADMAP.md).

---

## 1. Tech Stack & Toolchain Chuẩn

* **Ngôn ngữ & Runtime:** Python **3.12+**, bắt buộc đầy đủ type hints (`mypy` chế độ strict).
* **Quản lý gói & môi trường:** **`uv`** (`uv sync`, `uv run ...`). Không dùng `pip install` toàn cục hay tạo cấu hình Poetry song song.
* **UI Framework:** Thuần **`PySide6-Essentials`** (Qt6) + QSS Design Tokens (`dark.qss` / `light.qss`). **CẤM** thêm `PySide6-Fluent-Widgets` hoặc thư viện UI giấy phép GPLv3.
* **Mật mã & Mật khẩu:** `cryptography` (AEAD), `argon2-cffi` (Argon2id KDF), `secrets` (CSPRNG), `zxcvbn` (chấm điểm độ mạnh).
* **Lưu trữ & Export:** `sqlite3` (stdlib) với Blind Storage; `openpyxl` + `msoffcrypto-tool` cho tính năng phụ Export Excel mã hóa trong RAM.
* **Đóng gói:** `PyInstaller` (`--onedir`, mục tiêu `< 60 MB`) cho MVP v1.0; Nuitka là tùy chọn cho bản v1.1/v2.0.
* **Kiểm tra chất lượng (Quality Gates):**
  * `uv run ruff check .`
  * `uv run ruff format --check .`
  * `uv run mypy src tests`
  * `uv run pytest`

---

## 2. Quy Tắc Phân Tầng (Clean Architecture)

Cấu trúc mã nguồn nằm tại `src/sap/`:

```text
presentation  ──▶  application  ──▶  core  ◀──  infrastructure
                                      ▲
                      main.py (Composition Root / DI)
```

1. **Tầng `core/` là Pure Python:** **CẤM** import `PySide6`, `sqlite3`, `ctypes`, `openpyxl`, `msoffcrypto`, `win32*`, hoặc thực hiện disk/network/UI I/O trực tiếp trong `src/sap/core/`. Tầng `core` chỉ giao tiếp với bên ngoài thông qua `Protocol` trong `core/interfaces/`.
2. **Tầng `application/`** điều phối use cases thông qua interfaces của `core`, **không** import widget Qt (`PySide6.QtWidgets`).
3. **Tầng `infrastructure/`** cài đặt các adapter gắn OS/thư viện (`database/`, `os_clipboard/`, `excel/`, `os_session/`).
4. **Tầng `presentation/`** chỉ xử lý hiển thị, i18n, theme và điều phối tác vụ nặng sang worker thread.

---

## 3. Hard Security Rules (Bất Khả Xâm Phạm)

Vi phạm bất kỳ điều nào sau đây đều bị xem là lỗi nghiêm trọng (Blocker):

1. **Zero Plaintext Leak:**
   * **CẤM** ghi `Master Password`, `Recovery Key`, `DEK`, `KEK`, `password`, `notes`, hoặc `encrypted_blob` thô vào log, exception message, crash dump, hoặc file tạm trong `%TEMP%`.
   * **CẤM** ghi file `.xlsx` chưa mã hóa xuống ổ đĩa (phải tạo bằng `openpyxl` vào `io.BytesIO`, mã hóa bằng `msoffcrypto-tool` trong RAM, rồi ghi atomic ra file đích).
2. **AEAD Whitelist & Nonce Hygiene:**
   * Chỉ chấp nhận `aes-256-gcm` (mặc định) và `chacha20-poly1305`.
   * **CẤM** dùng `random`, `md5`, `sha1`, `DES`, `RC4`, `AES-ECB`, hoặc thuật toán không xác thực (unauthenticated).
   * Mọi thao tác mã hóa/bọc khóa phải sinh **nonce 12-byte (96-bit) mới hoàn toàn từ `secrets.token_bytes(12)`** và gắn **AAD chuẩn hóa** (tránh tráo bản ghi giữa các dòng hoặc giữa các vault).
3. **Envelope Encryption & RAM Hygiene:**
   * `DEK` 256-bit lưu trong `bytearray(32)`, không lưu dưới dạng `bytes`/`str` bất biến lâu dài trong session; phải chủ động ghi đè `0x00` qua `ctypes.memset` ngay khi Lock Vault hoặc đóng ứng dụng.
   * `KEK` tạo từ `Argon2id` (`memory_cost=65536`, `time_cost=3`, `parallelism=4`) chỉ tồn tại trong phạm vi hàm unwrap/wrap rồi xóa ngay.
   * So sánh hash/digest nhạy cảm phải dùng `hmac.compare_digest`.
4. **SQLite Blind Storage & Atomic Write:**
   * Mọi thông tin nhạy cảm của tài khoản (`title`, `category`, `tags`, `username`, `password`, `url`, `notes`, `favorite`, timestamps, `deleted_at`) phải nằm bên trong `encrypted_blob`. Không tạo cột plaintext cho các trường này.
   * Bắt buộc bật `PRAGMA secure_delete=ON`, `PRAGMA journal_mode=WAL`, `PRAGMA synchronous=FULL`, `PRAGMA foreign_keys=ON` và chạy `PRAGMA wal_checkpoint(TRUNCATE)` khi Lock/Export/Backup/Close.
   * Dùng SQL parameterized query 100%; cấm string formatting/f-string trong câu lệnh SQL.
5. **Win32 Clipboard Protection:**
   * Khi copy secret trên Windows, phải gắn cờ `ExcludeClipboardContentFromMonitorProcessing` và `CanIncludeInClipboardHistory = 0`.
   * Auto-clear clipboard (mặc định 20s) chỉ lưu `SHA-256` của giá trị vừa copy và **chỉ xóa nếu hash clipboard hiện tại vẫn khớp**.

---

## 4. Quy Tắc UI/UX & Đóng Gói

* **i18n bắt buộc:** Mọi chuỗi hiển thị trên giao diện phải gọi qua `i18n.t("key")` (`vi.json`, `en.json`). Cấm hardcode text Việt/Anh trong widget.
* **Non-blocking UI:** Mọi tác vụ `Argon2id`, `Re-encrypt All`, `Export Excel` phải chạy trên worker thread (`QThreadPool`/`QRunnable`), không bao giờ làm treo UI thread.
* **Resource Path:** Mọi đường dẫn đến `assets/`, `themes/`, `i18n/` phải đi qua helper `resource_path()` tương thích cả lúc chạy dev (`uv run`) lẫn PyInstaller frozen (`sys._MEIPASS`).

---

## 5. Agent Skills Bắt Buộc Tham Chiếu

Trước khi chỉnh sửa các phân hệ tương ứng, AI Agent **phải đọc** skill phù hợp trong `.agents/skills/`:

* Chỉnh sửa mật mã, KDF, RAM, clipboard, export bảo mật: [.agents/skills/crypto-security-audit/SKILL.md](.agents/skills/crypto-security-audit/SKILL.md)
* Chỉnh sửa schema SQLite, repo, migration, backup `.vault`: [.agents/skills/sqlite-vault-storage/SKILL.md](.agents/skills/sqlite-vault-storage/SKILL.md)
* Chỉnh sửa UI PySide6, QSS theme, i18n, phím tắt, threading: [.agents/skills/desktop-ui-ux/SKILL.md](.agents/skills/desktop-ui-ux/SKILL.md)
* Chỉnh sửa đóng gói `.exe`, `pyinstaller.spec`, CI release: [.agents/skills/python-packaging-release/SKILL.md](.agents/skills/python-packaging-release/SKILL.md)

---

## 6. Cổng Kiểm Định Trước Khi Hoàn Thành Tác Vụ

Mọi thay đổi mã nguồn không được báo cáo "hoàn thành" nếu chưa chạy và đạt toàn bộ:

1. `uv run ruff check .` và `uv run ruff format --check .` pass không lỗi.
2. `uv run mypy src tests` pass với `0` errors.
3. `uv run pytest` pass **100%**. Mọi thay đổi trong `src/sap/core/crypto/` hoặc `src/sap/infrastructure/database/` bắt buộc có test tương ứng (unit/integration/security) đi kèm và đạt độ phủ tối thiểu theo `docs/ROADMAP.md`.
