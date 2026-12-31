# SAP — Chuẩn GitHub Actions & Kiểm Thử Tự Động (`CI/CD`)

* **Phiên bản tài liệu:** `1.3.0`
* **Phạm vi:** Pipeline kiểm thử tự động, kiểm định bảo mật/tách biệt module và đóng gói phát hành trên GitHub Actions (đã triển khai) cho nền tảng đa ứng dụng **SAP** (`Vault`, `Notepad`, `Scratchpad`, `Scheduler`).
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

## 2. Kiến Trúc Pipeline GitHub Actions (Đã Triển Khai)

```mermaid
flowchart LR
    Trigger["Push / Pull Request (main, master)"] --> J1["Job 1: static-analysis (ruff, mypy, AST checks)"]
    J1 --> J2["Job 2: test-suite (Unit, Security, Integration, UI + Coverage)"]
    J2 --> J3["Job 3: packaging-smoke (PyInstaller --onedir, < 60 MB, --smoke)"]
    Tag["Git Tag v*"] --> Rel["release.yml: Windows Build & GitHub Release"]
```

### 2.1. Đối chiếu Hiện Trạng & Điểm Cần Chuẩn Hóa (`ci.yml` & `release.yml`)

| Hạng mục | Hiện trạng hiện có (`M0–M6`) | Chuẩn mục tiêu (`M7–M11` & Đa ứng dụng) |
| :--- | :--- | :--- |
| **Quyền token (`permissions`)** | Chưa khai báo tường minh | Khai báo `permissions: contents: read` ở cấp workflow (chỉ mở `contents: write` khi publish GitHub Release) |
| **Hủy lượt chạy trùng (`concurrency`)** | Chưa cấu hình | Bật `concurrency` theo `${{ github.workflow }}-${{ github.ref }}` với `cancel-in-progress: true` trên `ci.yml` |
| **Giới hạn thời gian (`timeout-minutes`)** | Dùng mặc định 360 phút | Giới hạn `15` phút cho lint/test và `25` phút cho packaging job |
| **Kiểm tra Static & Packaging script** | `mypy src tests` | Bổ sung `uv run mypy src tests packaging/build.py` (đồng bộ với `README.md`) |
| **Biến môi trường Qt Headless** | Chưa set trong `ci.yml` / `release.yml` | Đặt `QT_QPA_PLATFORM: offscreen` cho toàn bộ test `pytest-qt` trên runner Windows |
| **Coverage & Security Gate** | Chỉ chạy `uv run pytest` | Áp dụng `--cov-fail-under=95` cho `core/crypto` & `infrastructure/database`, kèm test tách biệt Notepad ↔ Vault |
| **Kiểm tra Đóng gói & `--smoke` trên CI** | Chỉ chạy ở `release.yml` khi gắn tag `v*` | Bổ sung job `packaging-smoke` chạy `uv run python packaging/build.py` trên PR / push nhánh chính để phát hiện sớm lỗi tăng dung lượng `>= 60 MB` hoặc thiếu resource `_MEIPASS` |
| **Đồng bộ Gate trong `release.yml`** | Thiếu `ruff format --check .` và `packaging/build.py` trong mypy | Bổ sung đầy đủ `ruff format --check .`, `mypy src tests packaging/build.py`, và `QT_QPA_PLATFORM: offscreen` trước khi đóng gói Windows (`windows-latest`) |

---

## 3. Đặc Tả Các Cổng Kiểm Định Trong `ci.yml`

### Job 1 — `static-analysis` (Phân tích tĩnh & Luật kiến trúc)

* **Runner:** `windows-latest` (mục tiêu chính phục vụ Windows 10/11).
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
     uv run pytest tests/unit tests/security tests/integration/test_sqlite_vault_repository.py -v --cov=src/sap/apps/vault/core/crypto --cov=src/sap/apps/vault/infrastructure/database --cov-fail-under=95 --cov-report=term-missing --cov-report=xml:coverage.xml
     ```
     CI và Release áp dụng ngưỡng 95% trên tổng coverage của Vault Crypto và Database. Mục tiêu 90% cho Notepad Core chưa được áp dụng trong hai workflow.
  2. **Integration & UI Tests (`pytest-qt`):**
     ```powershell
     uv run pytest tests/integration -v --junitxml=junit-integration.xml
     ```
     * Đảm bảo khớp 100% key giữa `vi.json` và `en.json`.
     * Đảm bảo dark/light QSS load sạch, widget khởi tạo không crash.
     * Từ M7–M9+: kiểm thử vòng đời `VaultModule` tự khóa độc lập không xóa tab/draft Notepad, atomic write, session restore và Markdown Split Preview.
* **Phạm vi Runner Hiện Tại (`windows-latest`):**
  * Chạy `test-suite` trên `windows-latest` để kiểm định đầy đủ Win32 Clipboard/Session Monitor, Windows Explorer integration và Notepad/Vault/Scratchpad/Scheduler. Có thể chạy CI headless trong Docker Linux qua `docker compose run --rm ci`. *(Phát triển thêm: mở rộng matrix `ubuntu-latest` / `macos-latest` khi triển khai bản đa nền tảng sau này.)*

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
     * Vòng đời Vault: tạo `.vault`, mã hóa/giải mã entry, clipboard SHA-256 clear, backup `.vault`, khóa & wipe DEK.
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
          uv run pytest tests/unit tests/security tests/integration/test_sqlite_vault_repository.py -v `
            --cov=src/sap/apps/vault/core/crypto `
            --cov=src/sap/apps/vault/infrastructure/database `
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

* **Trigger:** **Chỉ** kích hoạt khi đẩy tag ngữ nghĩa khớp `v*` (ví dụ `v1.2.0`, `v1.2.1`, `v1.2.1-rc.1`) — **không** dùng `workflow_dispatch`.
* **Chuẩn hóa bắt buộc:**
  1. Khai báo quyền tối thiểu `permissions: contents: write` và sử dụng sẵn `secrets.GITHUB_TOKEN` mặc định của GitHub Actions (tuyệt đối không hardcode token/secret).
  2. Kiểm tra nghiêm ngặt định dạng SemVer `vMAJOR.MINOR.PATCH[-prerelease]` và **bắt buộc khớp chính xác** `MAJOR.MINOR.PATCH` với cả `__version__` trong `src/sap/__init__.py` lẫn `project.version` trong `pyproject.toml` (fail ngay nếu sai định dạng hoặc lệch phiên bản).
  3. Chạy trên `windows-latest` với `QT_QPA_PLATFORM: offscreen` (macOS/Linux đưa vào kế hoạch phát triển thêm).
  4. Chạy đủ cổng chất lượng trước khi đóng gói: `ruff check .`, `ruff format --check .`, `mypy src tests packaging/build.py`, `pytest` kèm coverage gate `>= 95%` cho `src/sap/apps/vault/core/crypto` & `src/sap/apps/vault/infrastructure/database`, và `tests/integration`.
  5. Chạy `uv run python packaging/build.py` (không dùng `--skip-smoke`) để đảm bảo kiểm tra `< 60 MB` và `--smoke` sạch.
  6. Sinh checksum `dist/SHA256SUMS.txt` (UTF-8 không BOM) cho `dist/SAP-win64-portable.zip` và lưu backup artifact (`actions/upload-artifact@v4`).
  7. Chuẩn hóa **Release Notes song ngữ** tại `docs/releases/<tag>.md` (**bắt buộc**: dòng đầu `# <Title>` hoàn toàn bằng **tiếng Anh**, phần thân **tiếng Anh trước (`## English`) — tiếng Việt sau (`## Tiếng Việt`)**). Workflow tự kiểm tra và truyền `name` + `body_path` vào `softprops/action-gh-release@v2` với `generate_release_notes: true`, `draft: false`, `prerelease: ${{ contains(github.ref_name, '-') }}`, `fail_on_unmatched_files: true`, đính kèm `dist/SAP-win64-portable.zip` và `dist/SHA256SUMS.txt`.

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
   uv run pytest tests/unit tests/security --cov=src/sap/apps/vault/core/crypto --cov=src/sap/apps/vault/infrastructure/database --cov-fail-under=95 --cov-report=term-missing
   uv run pytest tests/integration -v
   ```
