# SAP — Chuẩn GitHub Actions & Kiểm Thử Tự Động (`CI/CD`)

* **Phiên bản tài liệu:** `1.0.0`
* **Phạm vi:** Quy chuẩn kiểm thử tự động, kiểm định bảo mật/tách biệt module và đóng gói phát hành trên GitHub Actions cho nền tảng đa ứng dụng **SAP** (`Vault` & `Notepad`).
* **Workflow thực thi:** [ci.yml](../.github/workflows/ci.yml) • [release.yml](../.github/workflows/release.yml)
* **Liên quan:** [ROADMAP_NOTEPAD.md](ROADMAP_NOTEPAD.md) • [NOTEPAD_SPEC.md](NOTEPAD_SPEC.md) • [ARCHITECTURE.md](ARCHITECTURE.md) • [SPEC.md](SPEC.md)

---

## 1. Mục Tiêu & Nguyên Tắc Kiểm Thử Tự Động

Hệ thống CI/CD trên GitHub Actions đóng vai trò **cổng kiểm định bắt buộc (Quality & Security Gate)** trước khi merge code vào nhánh chính (`main` / `master`) hoặc phát hành bản build mới (`v*`):

1. **Tái lập tuyệt đối (Deterministic Environment):** Cài đặt đúng phiên bản Python `3.12` và khóa toàn bộ dependencies từ `uv.lock` thông qua `astral-sh/setup-uv@v5` + `uv sync --locked`.
2. **An toàn Workflow (Least-Privilege & Concurrency):** Giới hạn quyền `GITHUB_TOKEN` ở mức tối thiểu (`permissions: contents: read`), hủy các lượt chạy cũ trên cùng nhánh/PR bằng `concurrency` để tiết kiệm runner, và đặt `timeout-minutes` cho mọi job.
3. **Kiểm định đa tầng tự động:** Tách rõ **Static Quality Gates** (lint, format, strict type check) → **Automated Test Suite** (unit, integration, UI `pytest-qt`, security/isolation, coverage gate) → **Packaging & Frozen Smoke Gate** (`< 60 MB` + `SAP.exe --smoke`).
4. **Hỗ trợ Qt6 Headless tin cậy:** Thiết lập `QT_QPA_PLATFORM=offscreen` khi chạy `pytest-qt` và `SAP.exe --smoke` trên runner không có màn hình vật lý.

---

## 2. Kiến Trúc Pipeline GitHub Actions Đề Xuất

```mermaid
flowchart LR
    Trigger["Push / Pull Request (main, master)"] --> J1["Job 1: static-analysis (ruff, mypy, AST checks)"]
    J1 --> J2["Job 2: test-suite (Unit, Security, Integration, UI + Coverage)"]
    J2 --> J3["Job 3: packaging-smoke (PyInstaller --onedir, < 60 MB, --smoke)"]
    Tag["Git Tag v* / Manual Dispatch"] --> Rel["release.yml: Matrix Build (Win / macOS / Linux)"]
```

### 2.1. Đối chiếu Hiện Trạng & Điểm Cần Chuẩn Hóa (`ci.yml` & `release.yml`)

| Hạng mục | Hiện trạng hiện có (`M0–M6`) | Chuẩn mục tiêu (`M7–M11` & Đa ứng dụng) |
| :--- | :--- | :--- |
| **Quyền token (`permissions`)** | Chưa khai báo tường minh | Khai báo `permissions: contents: read` ở cấp workflow (chỉ mở `contents: write` khi publish GitHub Release) |
| **Hủy lượt chạy trùng (`concurrency`)** | Chưa cấu hình | Bật `concurrency` theo `${{ github.workflow }}-${{ github.ref }}` với `cancel-in-progress: true` trên `ci.yml` |
| **Giới hạn thời gian (`timeout-minutes`)** | Dùng mặc định 360 phút | Giới hạn `15` phút cho lint/test và `25` phút cho packaging job |
| **Kiểm tra Static & Packaging script** | `mypy src tests` | Bổ sung `uv run mypy src tests packaging/build.py` (đồng bộ với `README.md`) |
| **Biến môi trường Qt Headless** | Chưa set trong `ci.yml` / `release.yml` | Đặt `QT_QPA_PLATFORM: offscreen` cho toàn bộ test `pytest-qt` trên Windows/macOS/Linux |
| **Coverage & Security Gate** | Chỉ chạy `uv run pytest` | Áp dụng `--cov-fail-under=95` cho `core/crypto` & `infrastructure/database`, kèm test tách biệt Notepad ↔ Vault |
| **Kiểm tra Đóng gói & `--smoke` trên CI** | Chỉ chạy ở `release.yml` khi gắn tag `v*` | Bổ sung job `packaging-smoke` chạy `uv run python packaging/build.py` trên PR / push nhánh chính để phát hiện sớm lỗi tăng dung lượng `>= 60 MB` hoặc thiếu resource `_MEIPASS` |
| **Đồng bộ Gate trong `release.yml`** | Thiếu `ruff format --check .` và `packaging/build.py` trong mypy | Bổ sung đầy đủ `ruff format --check .`, `mypy src tests packaging/build.py`, và `QT_QPA_PLATFORM: offscreen` trước khi đóng gói matrix |

---

## 3. Đặc Tả Các Cổng Kiểm Định Trong `ci.yml`

### Job 1 — `static-analysis` (Phân tích tĩnh & Luật kiến trúc)

* **Runner:** `windows-latest` (hoặc `ubuntu-latest` do thuần Python/static analysis).
* **Các bước kiểm tra bắt buộc:**
  1. `uv run ruff check .` — kiểm tra lint theo rule `E, F, W, I, UP, B, SIM, S, RUF` trong `pyproject.toml`.
  2. `uv run ruff format --check .` — đảm bảo định dạng code nhất quán.
  3. `uv run mypy src tests packaging/build.py` — kiểm tra kiểu tĩnh ở chế độ `strict = true`.
  4. Kiểm tra tự động không có phụ thuộc cấm (`PySide6-Fluent-Widgets`, `QtWebEngine*`, `QtPdf*`, `QtNetwork` trong `pyinstaller.spec`) và các bài test kiểm tra AST:
     * `core/` và `apps/notepad/core/` không import `PySide6`, `sqlite3`, `ctypes`, thư viện OS.
     * **Strict Zero-Bridge Isolation (từ M7–M9):** `apps/notepad/` không import `sap.core.crypto`, `sap.core.password`, `sap.application.auth_service`, `sap.application.entry_service`, `sap.application.session_state`, `sap.infrastructure.database`, `sap.infrastructure.os_clipboard`.

### Job 2 — `test-suite` (Kiểm thử tự động & Độ phủ bảo mật)

* **Biến môi trường bắt buộc:** `QT_QPA_PLATFORM: offscreen`.
* **Phạm vi kiểm thử:**
  1. **Unit, Security & SQLite Repository Tests + Coverage Gate:**
     ```powershell
     uv run pytest tests/unit tests/security tests/integration/test_sqlite_vault_repository.py -v --cov=src/sap/core/crypto --cov=src/sap/infrastructure/database --cov-fail-under=95 --cov-report=term-missing --cov-report=xml:coverage.xml
     ```
     *(Từ mốc M8+, bổ sung thêm `--cov=src/sap/apps/notepad/core` đạt ngưỡng tối thiểu `>= 90%`.)*
  2. **Integration & UI Tests (`pytest-qt`):**
     ```powershell
     uv run pytest tests/integration -v --junitxml=junit-integration.xml
     ```
     * Đảm bảo khớp 100% key giữa `vi.json` và `en.json`.
     * Đảm bảo dark/light QSS load sạch, widget khởi tạo không crash.
     * Từ M7–M9+: kiểm thử vòng đời `VaultModule` tự khóa độc lập không xóa tab/draft Notepad, atomic write, session restore và Markdown Split Preview.
* **Cross-Platform Matrix (khuyến nghị kích hoạt từ M7+):**
  * Chạy `test-suite` trên cả `windows-latest` (đầy đủ test Win32 Clipboard/DPAPI/Session Monitor) và `ubuntu-latest` / `macos-latest` (đảm bảo Fallback/POSIX adapters và Notepad hoạt động đa nền tảng; trên Linux cài trước gói hệ thống tối thiểu `libegl1`, `libxkbcommon0`, `libdbus-1-3`, `libxcb-cursor0` cho Qt6 offscreen).

### Job 3 — `packaging-smoke` (Đóng gói & Smoke Test `< 60 MB`)

* **Điều kiện chạy (`needs: [static-analysis, test-suite]`):** Chạy trên `windows-latest` đối với mỗi `push` vào `main`/`master` và mỗi `pull_request` (hoặc khi có thay đổi trong `src/`, `packaging/`, `pyproject.toml`, `uv.lock`).
* **Lệnh thực thi:**
  ```powershell
  uv run python packaging/build.py
  ```
* **Tiêu chí pass của `packaging/build.py`:**
  1. Đóng gói thành công `dist/SAP/SAP.exe` bằng `PyInstaller --onedir` theo [pyinstaller.spec](../packaging/pyinstaller.spec).
  2. Nén `dist/SAP-win64-portable.zip` và xác minh kích thước **bắt buộc `< 60.0 MB`**.
  3. Chạy thực tế `dist/SAP/SAP.exe --smoke` trong `LOCALAPPDATA` cô lập (`QT_QPA_PLATFORM=offscreen`), xác minh đủ:
     * Tài nguyên bundle `_MEIPASS` (`vi.json`, `en.json`, `dark.qss`, `light.qss`, icon SVG, wordlist).
     * Vòng đời Vault: tạo `.vault`, mã hóa/giải mã entry, clipboard SHA-256 clear, backup `.vault`, export `.xlsx` mã hóa trong RAM, khóa & wipe DEK.
     * *(Từ M9+)*: khởi tạo `MainShellWindow` và smoke test tạo/mở/lưu/render Markdown của `NotepadModule`.
* **Artifact đầu ra:** Upload `dist/SAP-win64-portable.zip` bằng `actions/upload-artifact@v4` với `retention-days: 7` để kiểm thử thủ công trên Windows Sandbox/VM sạch.

---

## 4. Mẫu Cấu Hình Chuẩn Tham Chiếu (`.github/workflows/ci.yml`)

Cấu hình chuẩn khuyến nghị khi áp dụng đầy đủ cho pipeline CI của dự án:

```yaml
name: CI

on:
  push:
    branches: [master, main]
  pull_request:
    branches: [master, main]

permissions:
  contents: read

concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

env:
  PYTHONUTF8: "1"
  QT_QPA_PLATFORM: offscreen

jobs:
  static-analysis:
    name: Static Analysis (Ruff & Strict Mypy)
    runs-on: windows-latest
    timeout-minutes: 15
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Set up uv
        uses: astral-sh/setup-uv@v5
        with:
          enable-cache: true

      - name: Install Python 3.12 and locked dependencies
        run: |
          uv python install 3.12
          uv sync --locked

      - name: Ruff lint
        run: uv run ruff check .

      - name: Ruff format check
        run: uv run ruff format --check .

      - name: Mypy strict type check
        run: uv run mypy src tests packaging/build.py

  test-suite:
    name: Automated Tests & Security Coverage
    needs: static-analysis
    runs-on: windows-latest
    timeout-minutes: 20
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Set up uv
        uses: astral-sh/setup-uv@v5
        with:
          enable-cache: true

      - name: Install Python 3.12 and locked dependencies
        run: |
          uv python install 3.12
          uv sync --locked

      - name: Unit, Security & Coverage Gates (>=95% crypto & db)
        run: |
          uv run pytest tests/unit tests/security -v `
            --cov=src/sap/core/crypto `
            --cov=src/sap/infrastructure/database `
            --cov-fail-under=95 `
            --cov-report=term-missing `
            --cov-report=xml:coverage.xml

      - name: Integration & Headless Qt UI Tests
        run: uv run pytest tests/integration -v --junitxml=junit-integration.xml

      - name: Upload test & coverage reports
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: test-reports-win64
          path: |
            coverage.xml
            junit-integration.xml
          retention-days: 7

  packaging-smoke:
    name: PyInstaller Bundle (<60 MB) & Frozen Smoke Test
    needs: test-suite
    runs-on: windows-latest
    timeout-minutes: 25
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Set up uv
        uses: astral-sh/setup-uv@v5
        with:
          enable-cache: true

      - name: Install Python 3.12 and locked dependencies
        run: |
          uv python install 3.12
          uv sync --locked

      - name: Build Windows portable bundle and run --smoke
        run: uv run python packaging/build.py

      - name: Upload portable Windows build
        uses: actions/upload-artifact@v4
        with:
          name: SAP-win64-portable-ci
          path: dist/SAP-win64-portable.zip
          retention-days: 7
```

---

## 5. Chuẩn Hóa Quy Trình Phát Hành (`release.yml`) & Bảo Vệ Nhánh GitHub

### 5.1. Nguyên tắc cho `.github/workflows/release.yml`

* **Trigger:** Khi đẩy tag ngữ nghĩa `v*` (ví dụ `v2.0.0`, `v3.0.0`) hoặc chạy thủ công qua `workflow_dispatch`.
* **Chuẩn hóa bắt buộc:**
  1. Khai báo `permissions: contents: read` (chỉ nâng `contents: write` nếu có step tạo GitHub Release tự động bằng `softprops/action-gh-release` hoặc `gh release create`).
  2. Matrix chạy đủ 3 nền tảng `windows-latest`, `macos-latest`, `ubuntu-latest` với `fail-fast: false` và `QT_QPA_PLATFORM: offscreen`.
  3. Chạy đủ cả 4 cổng chất lượng (`ruff check .`, `ruff format --check .`, `mypy src tests packaging/build.py`, `pytest`) trên **mỗi hệ điều hành trong matrix** trước khi đóng gói.
  4. Trên `windows-latest`, bắt buộc chạy `uv run python packaging/build.py` (không dùng `--skip-smoke`) để đảm bảo kiểm tra `< 60 MB` và `--smoke` trước khi upload artifact.
  5. Sinh checksum `SHA256SUMS.txt` cho artifact phát hành để người dùng đối chiếu tính toàn vẹn tệp tải về.

### 5.2. Khuyến nghị Branch Protection trên GitHub Repository

Thiết lập quy tắc bảo vệ cho nhánh `main` / `master`:

* Bật **Require a pull request before merging** (không push trực tiếp code chưa qua kiểm định).
* Bật **Require status checks to pass before merging** và chọn bắt buộc các check:
  * `Static Analysis (Ruff & Strict Mypy)`
  * `Automated Tests & Security Coverage`
  * `PyInstaller Bundle (<60 MB) & Frozen Smoke Test`
* Bật **Require branches to be up to date before merging** để tránh xung đột ngầm làm hỏng coverage hoặc vượt giới hạn `< 60 MB`.

---

## 6. Lưu Ý Kỹ Thuật Khi Chạy Test Tự Động Trên Runner

1. **Không để test chạm dữ liệu người dùng thật:** Mọi test trong `tests/` ghi file cấu hình, `.vault`, hoặc session Notepad bắt buộc dùng `tmp_path` + `monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))` (như chuẩn trong `test_m0_bootstrap.py`).
2. **An toàn tài nguyên Qt trong `pytest-qt`:** Luôn đăng ký widget/window bằng `qtbot.addWidget(...)` và đảm bảo đóng timer (`QTimer`) sau test để tránh treo process khi pytest thoát trên CI.
3. **Không dùng mạng thật trong CI tests:** Mọi bài test sync Google Drive (`gdrive_sync.py`) hoặc kiểm tra chặn remote resource trong Markdown Preview phải dùng mock/loopback local (`127.0.0.1`), đảm bảo CI chạy ổn định và deterministic 100%.
4. **Kiểm tra trước khi push bằng lệnh tương đương CI:**
   ```powershell
   $env:QT_QPA_PLATFORM = "offscreen"
   uv run ruff check .
   uv run ruff format --check .
   uv run mypy src tests packaging/build.py
   uv run pytest tests/unit tests/security --cov=src/sap/core/crypto --cov=src/sap/infrastructure/database --cov-fail-under=95 --cov-report=term-missing
   uv run pytest tests/integration -v
   ```
