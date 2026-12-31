---
description: Quy tắc kiến trúc, bảo mật và quy trình phát triển bắt buộc cho nền tảng đa ứng dụng SAP (Vault & Notepad).
---

# SAP — Luật Cốt Lõi Cho AI Coding Agent

Dự án **SAP** phát triển từ trình quản lý mật khẩu cục bộ (đã hoàn thành M0–M6) thành **nền tảng đa ứng dụng cục bộ phục vụ công việc** (chuyên biệt **Windows 10/11-only**; hỗ trợ macOS/Linux đặt vào mục phát triển thêm), viết bằng **Python 3.12+**, đóng gói độc lập `< 60 MB`, gồm **Vault** (Password Manager), **Notepad** (Smart Markdown & Plaintext Editor), **Dev Scratchpad** và **Work Scheduler**.
Mọi thay đổi code, tài liệu hoặc cấu hình trong repository này bắt buộc tuân thủ các tài liệu đặc tả tại [docs/SPEC.md](docs/SPEC.md), [docs/NOTEPAD_SPEC.md](docs/NOTEPAD_SPEC.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/ROADMAP.md](docs/ROADMAP.md), [docs/ROADMAP_NOTEPAD.md](docs/ROADMAP_NOTEPAD.md) và chuẩn CI/CD tại [docs/CI_CD.md](docs/CI_CD.md).

---

## 1. Tech Stack & Toolchain Chuẩn

* **Ngôn ngữ & Runtime:** Python **3.12+**, bắt buộc đầy đủ type hints (`mypy` chế độ strict).
* **Quản lý gói & môi trường:** **`uv`** (`uv sync`, `uv run ...`). Không dùng `pip install` toàn cục hay tạo cấu hình Poetry song song.
* **UI Framework:** Thuần **`PySide6-Essentials`** (Qt6) + QSS Design Tokens (`dark.qss` / `light.qss`). **CẤM** thêm `PySide6-Fluent-Widgets`, `QtWebEngine*`, `QtPdf*`, `QtNetwork` (IPC dùng giải pháp thuần Python) hoặc thư viện UI giấy phép GPLv3.
* **Mật mã & Mật khẩu (Vault):** `cryptography` (AEAD), `argon2-cffi` (Argon2id KDF), `secrets` (CSPRNG), `zxcvbn` (chấm điểm độ mạnh).
* **Markdown (Notepad M9+):** Parser GFM thuần Python nhẹ (như `markdown-it-py`) render qua `QTextBrowser` / `QPlainTextEdit`, giữ bundle phân phối `< 60 MB`.
* **Lưu trữ & Backup:** `sqlite3` (stdlib) với Blind Storage cho Vault (chỉ xuất/nhập bản sao lưu `.vault` mã hóa tự chứa — đã gỡ bỏ Export Excel để tránh rò rỉ tệp tạm `%TEMP%`); Atomic local file I/O (`.txt`/`.md`) cho Notepad.
* **Đóng gói:** `PyInstaller` (`--onedir`, mục tiêu `< 60 MB`) cho MVP v1.0; Nuitka là tùy chọn cho bản v1.1/v2.0.
* **Kiểm tra chất lượng (Quality Gates & CI):**
  * `uv run ruff check .`
  * `uv run ruff format --check .`
  * `uv run mypy src tests packaging/build.py`
  * `uv run pytest` (với `QT_QPA_PLATFORM=offscreen` trên CI headless theo [docs/CI_CD.md](docs/CI_CD.md))

---

## 2. Quy Tắc Phân Tầng (Modular Hybrid Clean Architecture)

Cấu trúc mã nguồn nằm tại `src/sap/`:

```text
platform (Shell, Registry, CommandPalette, IPC) ──▶ AppModulePort
        ├── apps/vault: presentation ──▶ application ──▶ core ◀── infrastructure
        └── apps/notepad: presentation ──▶ application ──▶ core ◀── infrastructure
                                     ▲
                     main.py (Composition Root / DI)
```

1. **Tầng `core/` và `apps/<app>/core/` là Pure Python:** **CẤM** import `PySide6`, `sqlite3`, `ctypes`, `win32*`, hoặc thực hiện disk/network/UI I/O trực tiếp. Tầng `core` chỉ giao tiếp với bên ngoài thông qua `Protocol` trong `core/interfaces/`.
2. **Tầng `application/` và `apps/<app>/application/`** điều phối use cases thông qua interfaces của `core`, **không** import widget Qt (`PySide6.QtWidgets`).
3. **Tầng `infrastructure/` và `apps/<app>/infrastructure/`** cài đặt các adapter gắn OS/thư viện (`database/`, `os_clipboard/`, `security/`, `cloud/`, hoặc atomic local filesystem/session store/markdown renderer cho Notepad).
4. **Tầng `platform/` & `presentation/`** chỉ xử lý Shell đa ứng dụng, hiển thị, i18n, theme, scoped shortcuts (`WidgetWithChildrenShortcut`) và điều phối tác vụ nặng sang worker thread.
5. **Luật Tách Biệt Tuyệt Đối (Strict Zero-Bridge Isolation):**
   * `apps/notepad/`, `apps/scheduler/` và `apps/scratchpad/` **CẤM TUYỆT ĐỐI** import `sap.apps.vault`, `sap.application`, `sap.core.crypto`, `sap.core.password`, `sap.application.auth_service`, `sap.application.entry_service`, `sap.application.session_state`, `sap.infrastructure.database`, hay `sap.infrastructure.os_clipboard`.
   * Không tạo cầu nối chuyển dữ liệu giữa `Notepad` và `Vault`; hai module chỉ dùng chung `platform/`, `Theme`, `i18n`, và `Settings` (phân tách namespace trong `settings.json`).
   * Vòng đời khóa Vault (`Win+L`, Sleep, `Ctrl+L`, `Ctrl+Alt+L`, Vault idle) **chỉ** xóa dữ liệu RAM và giao diện thuộc `VaultModule`, tuyệt đối không đóng tab hoặc xóa draft của `Notepad`.

---

## 3. Hard Security Rules (Bất Khả Xâm Phạm)

Vi phạm bất kỳ điều nào sau đây đều bị xem là lỗi nghiêm trọng (Blocker):

1. **Zero Plaintext Leak:**
   * **CẤM** ghi `Master Password`, `Recovery Key`, `DEK`, `KEK`, `password`, `notes`, hoặc `encrypted_blob` thô vào log, exception message, crash dump, hoặc file tạm trong `%TEMP%`.
   * **CẤM** thêm lại thư viện xuất `.xlsx` (`openpyxl`/`msoffcrypto-tool`) hoặc ghi bản sao mật khẩu plaintext dưới mọi hình thức ra ổ đĩa.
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
5. **Win32 Clipboard Protection (Vault):**
   * Khi copy secret trên Windows, phải gắn cờ `ExcludeClipboardContentFromMonitorProcessing` và `CanIncludeInClipboardHistory = 0`.
   * Auto-clear clipboard (mặc định 20s) chỉ lưu `SHA-256` của giá trị vừa copy và **chỉ xóa nếu hash clipboard hiện tại vẫn khớp**.
6. **An toàn Notepad (Offline-First & Atomic FS):**
   * Ghi file `.txt`/`.md` bắt buộc ghi atomic (`.tmp` trong **cùng thư mục đích** + `fsync` + `os.replace`), không ghi qua `%TEMP%`.
   * Markdown Preview (`QTextBrowser`) phải lọc HTML không an toàn, tắt `openLinks`, và chặn tải tài nguyên mạng từ xa (`http/https`) để tránh XSS hoặc tracking pixel rò rỉ IP.

---

## 4. Quy Tắc UI/UX & Đóng Gói

* **i18n bắt buộc:** Mọi chuỗi hiển thị trên giao diện phải gọi qua `i18n.t("key")` (`vi.json`, `en.json`). Cấm hardcode text Việt/Anh trong widget.
* **Non-blocking UI:** Mọi tác vụ `Argon2id`, `Re-encrypt All`, đọc Keyfile 2FA, render Markdown file lớn (`> 1 MB`), Find in Files và xuất PDF phải chạy trên worker thread (`QThreadPool`/`QRunnable`), không bao giờ làm treo UI thread.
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

Mọi thay đổi mã nguồn không được báo cáo "hoàn thành" nếu chưa chạy và đạt toàn bộ cổng kiểm định local lẫn tương thích với chuẩn GitHub Actions tại [docs/CI_CD.md](docs/CI_CD.md):

1. `uv run ruff check .` và `uv run ruff format --check .` pass không lỗi.
2. `uv run mypy src tests packaging/build.py` pass với `0` errors.
3. `uv run pytest` (tương thích `QT_QPA_PLATFORM=offscreen`) pass **100%**. Mọi thay đổi trong `src/sap/apps/vault/core/crypto/` hoặc `src/sap/apps/vault/infrastructure/database/` bắt buộc có test tương ứng (unit/integration/security) đi kèm và đạt độ phủ tối thiểu `>= 95%` theo `docs/ROADMAP.md` (và tuân thủ kiểm tra tách biệt module theo `docs/ROADMAP_NOTEPAD.md`).
4. Khi chỉnh sửa đóng gói hoặc dependency, bắt buộc chạy `uv run python packaging/build.py` xác minh `< 60 MB` và `--smoke` pass.

---

## 7. Quy Ước Phát Hành Tự Động (Release Convention)

* **Đặt tag theo SemVer:** Bắt buộc dùng định dạng `vMAJOR.MINOR.PATCH` (ví dụ `v1.2.0`, `v1.3.0`) hoặc kèm hậu tố pre-release `vMAJOR.MINOR.PATCH-<label>` (ví dụ `v1.3.0-rc.1`, `v1.3.0-beta.1`). Phần phiên bản gốc `MAJOR.MINOR.PATCH` **bắt buộc khớp chính xác** cả `__version__` trong `src/sap/__init__.py`, `project.version` trong `pyproject.toml`, lẫn `uv.lock` (CI sẽ fail ngay nếu lệch).
* **Quy tắc ghi chú phát hành song ngữ (Bắt buộc cho mỗi tag mới):**
  * Trước khi tạo/push tag mới `v*`, AI Agent **bắt buộc** tạo tệp `docs/releases/<tag>.md` tuân thủ chặt cấu trúc:
    1. **Release Title (dòng 1 `# <Title>`):** Bắt buộc viết **hoàn toàn bằng tiếng Anh** (ví dụ `# SAP v1.3.0 — ...`).
    2. **Release Notes (phần thân):** Song ngữ theo đúng thứ tự **tiếng Anh trước (`## English`), tiếng Việt sau (`## Tiếng Việt`)**.
  * Workflow `release.yml` tự động kiểm tra và từ chối nếu tiêu đề thiếu hoặc `## English` không đứng trước `## Tiếng Việt`.
* **Ràng buộc workflow (`.github/workflows/release.yml`):**
  * Chỉ trigger khi push tag khớp `v*` (không bật `workflow_dispatch`).
  * Cấp quyền tối thiểu `permissions: contents: write`.
  * Chạy đầy đủ cổng chất lượng (`ruff check .`, `ruff format --check .`, `mypy src tests packaging/build.py`, `pytest` kèm coverage `>= 95%` cho `crypto`/`database`) và đóng gói `uv run python packaging/build.py` (`< 60 MB` + `--smoke`).
  * Đọc tiêu đề tiếng Anh & nội dung song ngữ từ `docs/releases/<tag>.md` (nếu tồn tại), sinh tệp kiểm tra toàn vẹn `dist/SHA256SUMS.txt` và publish Release qua `softprops/action-gh-release@v2` với `generate_release_notes: true`, `fail_on_unmatched_files: true`, tự đánh dấu `prerelease` khi tag có ký tự `-`.
* **Ràng buộc bảo mật:** Tuyệt đối **không** hardcode token hay secret trong workflow; luôn dùng `secrets.GITHUB_TOKEN` mặc định của GitHub Actions.
