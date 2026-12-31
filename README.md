<p align="center">
  <img src="src/sap/assets/icons/app_sap.ico" alt="SAP Logo" width="72" height="72" />
</p>

<h1 align="center">SAP — Local-First Multi-App Work Platform</h1>

<p align="center">
  <strong>Version V1.3.0 • Windows 10/11 (x64) &amp; Docker CI • 100% Offline &amp; Local-First • Vault • Notepad • Dev Scratchpad • Work Scheduler • Portable (&lt; 60 MB)</strong>
</p>

<p align="center">
  <a href="#english-version">English</a> •
  <a href="#phien-ban-tieng-viet">Tiếng Việt</a>
</p>

---

<a id="english-version"></a>

## English — Product Overview

**Quick navigation:** [4 Built-in Apps](#en-apps) • [What's New in V1.3.0](#en-whats-new) • [Screenshots](#en-screenshots) • [Quick Start](#en-quick-start) • [Shortcuts & Data Paths](#en-shortcuts) • [For Developers](#en-developers) • [Documentation Hub](#en-docs)

**SAP** is a lightweight, privacy-focused desktop workspace for **Windows 10/11** *(macOS/Linux support is planned for future expansion)*. Built cleanly with Python 3.12+ and Qt6 (`PySide6-Essentials`), SAP unites four essential everyday tools in one fast, distraction-free portable app—while keeping password cryptography strictly isolated from your notes, developer utilities, and schedule.

<a id="en-apps"></a>

### Four Integrated Workspace Applications

| App & Shortcut | What It Does | Security & Design Boundary |
| :--- | :--- | :--- |
| **1. SAP Notepad (`Ctrl+1`)** | Multi-tab `.txt` & **Markdown** editor with Dark/Light syntax highlighting, **VS Code-style Auto-Formatter (`Shift+Alt+F`)**, **Paper reading mode**, **collapsible Quick Access Toolbar** (`show_format_toolbar`), **customizable Line Spacing (`1.0×–2.0×`)** synced across Editor & Preview, Word-like `Tab` indentation, **Synchronized Zoom (`50%–250%`)**, **Local Screenshot Paste (`Ctrl+V` → `./assets/*.png`)**, **Split Live Preview**, File Explorer sidebar (`F2`/`Delete`/`Alt+Up`), Document Outline, parallel Find in Files, `3–5s` autosave, quiet save on exit, **ultra-compact mini-window mode (`< 350×300 px`)**, and HTML/PDF export. | Starts immediately without a Vault password. Preview blocks remote `http`/`https` loads and XSS while safely rendering local assets. |
| **2. SAP Vault (`Ctrl+2`)** | Offline password manager backed by `Argon2id` + `AES-256-GCM` / `ChaCha20-Poly1305` envelope encryption (`DEK`/`KEK`) and self-contained `.vault` SQLite Blind Storage. Includes custom categories, accent-insensitive search, CSPRNG/Diceware generator, `zxcvbn` meter, Health Audit, **Keyfile 2FA UI**, Google Drive Sync adapter, encrypted `.vault` backup only, per-action Master Password re-auth, and zero-reveal UI Copy (`Win+V` exclusion + `10–60s` (default `20s`) auto-clear). | Strictly **Zero-Bridge** isolated from Notepad, Scratchpad, and Scheduler. Locking Vault (`Win+L`, Sleep, `Ctrl+L`, `Ctrl+Alt+L`, idle) wipes RAM `DEK` immediately without touching other apps. |
| **3. Dev Scratchpad (`Ctrl+3`)** | Offline developer Swiss-army knife inside SAP: **Quick Transforms** (JSON format/minify, Base64 UTF-8, URL encode/decode, UUID v4, Unix timestamp, SHA-256/512), **Offline JWT Decoder** (pretty Header/Payload JSON, local `iat`/`exp`/`nbf` timestamps, red expired alert), and **Text Diff** (Side-by-Side & Unified Diff with change counters, ignore-whitespace, ignore-case). | 100% offline stateless workspace; zero telemetry and zero Vault coupling. |
| **4. Work Scheduler (`Ctrl+4`)** | Local work reminder & **To-do** manager linked directly to your Markdown notes. Create **unscheduled To-dos** or scheduled tasks (pick/type date, hour, minute), filter by *All / To-do / Today / Upcoming / Overdue / Completed*, **sort by date** (*Default / Oldest → Newest / Newest → Oldest*), auto-expanded task notes when no `.md` is attached, priority & recurrence (`Once / Daily / Weekdays / Weekly`), System Tray alerts & non-blocking Reminder Popups (`Open .md`, `Mark Done`, `Snooze 5/15/30m`), and optional HKCU autostart. | Zero-Bridge atomic JSON storage under `%LOCALAPPDATA%\SAP\scheduler\`; optional HKCU `Run` autostart requires zero Administrator rights. |

<a id="en-whats-new"></a>

### What's New in `V1.3.0` (12/2026)

* **Adaptive Desktop Workspace & UI Polish:** Unified Dark/Light palettes, expandable Activity Rail labels with a redesigned globe **Language Switch (`VI`/`EN`)**, adaptive `List` / `Details` panels for Vault & Scheduler, **Paper reading mode** (`More → Paper reading mode`) for Markdown preview, wider hover-styled Scheduler date/time pickers, and auto-expanding task notes when no `.md` file is attached.
* **Work Scheduler Unscheduled To-dos & Date Sorting (`Ctrl+4`):** Capture quick **To-do** items with just a title (or uncheck to pick/type date, hour `00–23`, minute `00–59`), and sort tasks by *Default (Status)*, *Date: Oldest → Newest*, or *Date: Newest → Oldest*.
* **VS Code-Style Markdown Auto-Formatter (`Shift+Alt+F`):** Pure-Python formatter aligning GFM table columns, normalizing ATX headings, lists/tasks/numbering, blockquotes, horizontal rules, and whitespace (preserving code blocks, YAML frontmatter, and 2-space hard breaks) with single-step `Ctrl+Z` undo, smart `Enter` list exit, and opt-in *Format on manual save*.
* **Vault Security Surface Reduction (`4ccdcd8`):** Removed plaintext `.xlsx` export (`openpyxl`/`msoffcrypto-tool`), TOTP, Face Auth, and DPAPI Quick Unlock to minimize attack surface, leaving encrypted `.vault` backups only and completing the **Keyfile 2FA UI**.
* **Notepad Focus, Zoom (`50%–250%`) & Local Image Paste (`Ctrl+V`):** Collapsible Quick Access Toolbar (`show_format_toolbar`), synchronized `1.0×–2.0×` line spacing across Editor & Preview (PDF stays fixed at `1.55`), synchronized Zoom (`Ctrl+=`/`-`/`0`, `Ctrl+Wheel`), and atomic `./assets/img_*.png` screenshot paste.
* **Docker Support & Automated Bilingual Release Pipeline:** Multi-stage `Dockerfile` (`ci` & optional `gui` profiles), `docker-compose.yml`, Windows taskbar AUMID fix for frozen `SAP.exe`, ultra-compact responsive layout (`280×220 px`), and `.github/workflows/release.yml` enforcing SemVer sync & bilingual release notes (`docs/releases/v1.3.0.md`).

> [!NOTE]
> Deep cryptographic design, threat model, Envelope `DEK`/`KEK` specifications, `Argon2id`/`AEAD` parameters, SQLite Blind Storage DDL, and security audit methodology are centralized in **[docs/SPEC.md](docs/SPEC.md)** and **[docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md)**.

<details>
<summary>Release Timeline (V1.0 → V1.3.0)</summary>

| Release | Highlights |
| :--- | :--- |
| **`V1.3.0`** *(Current)* | Adaptive desktop workspace, globe language switch, **Paper reading mode**, **Unscheduled To-dos & Date Sorting** in Scheduler, wider hover-styled time pickers, auto-expanded task notes, **Markdown Auto-Formatter (`Shift+Alt+F`)**, ultra-compact `< 350×300` mode, Docker CI/GUI, Vault security reduction (removed `.xlsx`/TOTP/Face Auth/DPAPI Quick Unlock, wired Keyfile 2FA UI), Windows taskbar fix, bilingual automated release workflow. |
| **`V1.2.0`** | Vault Security Audit (6 fixes), Notepad Synchronized Zoom (`50%–250%`), Local Image Paste (`./assets/img_*.png`), Scratchpad **Offline JWT Decoder** & **Text Diff**, **Work Scheduler** (`Ctrl+4`) linked to `.md`, System Tray & opt-in HKCU Windows Auto-Start, full documentation restructuring (`184 passed`, `100%` crypto/DB cov, `32.19 MB` portable ZIP). |
| **`V1.1.2`** | Vault security tightening: KDF DoS/downgrade hardening, key-bound `AeadCipher` MAC, `120s` sensitive re-auth, per-action Master Password re-auth on Password edits & Trash/Delete (`4eef549`), blocked plaintext reveal/`Ctrl+C` in favor of UI Copy buttons, HiDPI splash + Windows PE Version Info. |
| **`V1.1.1`** | Crash fixes (`empty_card` `QLayout`, `Win32SessionMonitor` deadlock), lazy loading (`QSplashScreen`), batch AEAD reuse, async Security Audit, 1-pass preview sanitization (`> 16 KB` async), `os.scandir` explorer (`~8.5 ms`), `O(N)` numbered lists, Task Cards, `3–5s` autosave, `app_sap.ico`. |
| **`V1.1`** | Expanded Vault into a Modular Hybrid Multi-App Platform (`MainShellWindow`, Activity Rail, Command Palette, Single-Instance IPC, SAP Notepad with Live Preview/Outline/Find in Files/Export, Dev Scratchpad, HKCU *"Open with SAP Notepad"*). |
| **`V1.0`** | Initial SAP Vault: Envelope Encryption (`DEK`/`KEK`), Argon2id + AES-256-GCM / ChaCha20-Poly1305, SQLite Blind Storage, 32-char Recovery Key, Multi-Vault, Security Audit, encrypted `.vault` backup, Google Drive Sync adapter, Keyfile 2FA, Win32 Clipboard protection, `Win+L`/Sleep auto-lock. |

</details>

<a id="en-screenshots"></a>

### Screenshots

| Multi-Vault Unlock (Dark) | Vault Accounts (Dark) |
| :---: | :---: |
| ![SAP unlock screen](docs/images/sap-unlock.png) | ![SAP main screen in Dark Mode](docs/images/sap-vault-dark.png) |

<details>
<summary>View Light Mode</summary>

![SAP main screen in Light Mode](docs/images/sap-vault-light.png)

</details>

<a id="en-quick-start"></a>

### Quick Start (No Coding Required)

1. **Launch:** Download `SAP-win64-portable.zip`, extract it cleanly (e.g. `D:\Tools\SAP\`), and double-click `SAP.exe` *(no installer or Python required)*. If SmartScreen prompts on an unsigned portable EXE, select **More info → Run anyway** only from trusted official releases.
2. **Switch Workspace:** Use the left **Activity Rail** (`Ctrl+1` Notepad • `Ctrl+2` Vault • `Ctrl+3` Scratchpad • `Ctrl+4` Scheduler), switch `VI` / `EN` via the globe button or Dark / Light themes live. Press `F1` for Help or `Ctrl+Shift+P` for the Command Palette.
3. **Notepad & Scheduler Day-to-Day:** Write `.txt`/`.md` notes with `Ctrl+\` Split Preview, format with `Shift+Alt+F`, switch on **Paper reading mode** from **More**, paste screenshots with `Ctrl+V` into saved `.md` files (`./assets/`), zoom cleanly with `Ctrl+=`/`-`/`0`, and manage **To-dos** or scheduled reminders (sorted by date) in **Scheduler (`Ctrl+4`)**.
4. **Password Vault Safety:** Create a `.vault` with a strong **12+ character Master Password**, immediately back up your one-time **32-character Crockford Base32 Recovery Key** offline, optionally enable **Keyfile 2FA** in Settings, and use Vault's **UI Copy buttons** (*Copy Password / Username / Notes*) for protected `Win+V`-free copying with `10–60s` (default `20s`) Smart Auto-Clear. Because SAP is 100% local zero-knowledge, losing both Master Password and Recovery Key makes vault recovery impossible.

<a id="en-shortcuts"></a>

### Essential Shortcuts & Local Data Paths (Windows)

| Scope | Shortcut | Action |
| :--- | :--- | :--- |
| **Shell** | `Ctrl+1` / `2` / `3` / `4` | Switch between **Notepad** / **Vault** / **Scratchpad** / **Scheduler** |
| **Shell** | `Ctrl+Shift+P` / `F1` / `Ctrl+,` | Open **Command Palette** / **Help Guide** / **Settings** |
| **Shell** | `Ctrl+Alt+L` | Emergency-lock **Vault** while the SAP workspace window is active (leaves Notepad & Scheduler untouched) |
| **Notepad** | `Ctrl+N` / `Ctrl+O` / `Ctrl+S` / `Ctrl+W` | New tab / Open file / Save / Close tab (`Ctrl+Shift+T` reopens closed tab) |
| **Notepad** | `Ctrl+\` / `Shift+Alt+F` | Cycle `Edit → Split → Preview` / Format Markdown (VS Code-style) |
| **Notepad** | `Ctrl+=` (`Ctrl++`) / `Ctrl+-` / `Ctrl+0` / `Ctrl+Wheel` | Synchronized zoom in / out / reset `100%` (`50%–250%`) |
| **Notepad** | `Ctrl+V` *(image in clipboard)* | Save local PNG `./assets/img_YYYYMMDD_HHMMSS.png` & insert `![](assets/...)` |
| **Notepad** | `Tab` / `Shift+Tab` / `Ctrl+Enter` | Word-like indent/outdent (auto-renumbers ordered lists) / Toggle Task Card |
| **Explorer** | `Ctrl+Shift+E` / `Ctrl+Shift+F` / `F2` / `Delete` | Toggle Files sidebar / Find in Files / Rename inline / Recycle Bin delete |
| **Vault** | `Ctrl+F` / `Ctrl+N` / `Ctrl+L` | Search entries / New entry / Lock Vault immediately |

* **Vaults:** `%LOCALAPPDATA%\SAP\vaults\` *(plus custom paths/USB)* • **Settings:** `%LOCALAPPDATA%\SAP\config\settings.json`
* **Notepad Sessions & Autosave:** `%LOCALAPPDATA%\SAP\notepad\sessions\` • `%LOCALAPPDATA%\SAP\notepad\autosave\`
* **Scheduler Tasks:** `%LOCALAPPDATA%\SAP\scheduler\tasks.json` • **IPC:** `%LOCALAPPDATA%\SAP\run\ipc.json`
* **Redacted Logs:** `%LOCALAPPDATA%\SAP\logs\sap.log`

<a id="en-developers"></a>

### For Developers: Run, Test & Build (`< 60 MB`)

Requires **Python 3.12+**, **`uv`**, and Windows 10/11 (x64):

```powershell
# 1. Sync environment & run desktop app
uv sync
uv run sap
uv run sap --check

# 2. Quality gates (CI parity)
$env:QT_QPA_PLATFORM = "offscreen"
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests packaging\build.py
uv run pytest tests/unit tests/security tests/integration/test_sqlite_vault_repository.py -v --cov=src/sap/apps/vault/core/crypto --cov=src/sap/apps/vault/infrastructure/database --cov-fail-under=95 --cov-report=term-missing
uv run pytest tests/integration -v

# 3. Portable Windows build (< 60 MB ZIP + SAP.exe --smoke)
uv run python packaging\build.py

# 4. Docker (headless CI/Test & optional Linux GUI)
docker compose run --rm ci
docker compose --profile gui up
```

**Release Convention (Automated GitHub Release):** Pushing a SemVer tag matching `vMAJOR.MINOR.PATCH` (or `vMAJOR.MINOR.PATCH-<prerelease>`, e.g. `v1.3.0-rc.1`) triggers [`.github/workflows/release.yml`](.github/workflows/release.yml) with `permissions: contents: write` and built-in `GITHUB_TOKEN`. The base version must match `src/sap/__init__.py` (`__version__`), `pyproject.toml` (`project.version`), and `uv.lock`. Each new tag **must** include `docs/releases/<tag>.md` with an **English-only `# Title`** on line 1 and bilingual notes (**`## English` first, `## Tiếng Việt` second**). After passing all quality/coverage/smoke gates, the workflow publishes `dist/SAP-win64-portable.zip` and `dist/SHA256SUMS.txt` with auto-generated release notes (tags containing `-` are automatically marked as pre-release).

<a id="en-docs"></a>

### Documentation Hub

[Refactoring plan](docs/REFACTORING.md) · [Save conflicts and recovery](docs/NOTEPAD_SPEC.md#recovery)

On lock, SAP revokes the session before clipboard cleanup. While the app runs it retries failed clipboard operations and rechecks the content. If a save fails or a file changes externally, resolve the conflict or use Save As before exiting. If Scheduler cannot load its store, check and back up `tasks.json` before repairing it and restarting SAP.

| Document | Audience & Focus |
| :--- | :--- |
| **[Vault Technical Spec (`docs/SPEC.md`)](docs/SPEC.md)** | Deep cryptographic & security specification: Threat model, Envelope Encryption (`DEK`/`KEK`), `Argon2id` bounds, `AEAD` AAD builders, SQLite Blind Storage DDL, re-auth matrix, Keyfile 2FA & security hardening. |
| **[Vault Security Audit Report (`docs/SECURITY_AUDIT.md`)](docs/SECURITY_AUDIT.md)** | Historical `v1.2.0` audit report documenting 6 remediated findings, severity, verification evidence, and measured crypto/database coverage. |
| **[System Architecture (`docs/ARCHITECTURE.md`)](docs/ARCHITECTURE.md)** | Modular Hybrid 4-layer Clean Architecture across Vault, Notepad, Scratchpad, and Scheduler; Mermaid flow diagrams; Zero-Bridge boundary; threading & logging. |
| **[Platform & Notepad Spec (`docs/NOTEPAD_SPEC.md`)](docs/NOTEPAD_SPEC.md)** | Detailed specification of `MainShellWindow`, Settings schema v2, Notepad editor/preview/paper mode/zoom/local image paste, Scratchpad JWT/Diff, Work Scheduler (To-dos, date sorting) & System Tray. |
| **[Platform Roadmap (`docs/ROADMAP_NOTEPAD.md`)](docs/ROADMAP_NOTEPAD.md)** | Milestones (`M7–M15`, `V1.1 → V1.3.0`), engineering benchmarks, and verified release metrics. |
| **[Vault MVP Roadmap (`docs/ROADMAP.md`)](docs/ROADMAP.md)** | Original M0–M6 Vault cryptographic delivery ledger. |
| **[Extending SAP (`docs/EXTENDING_SAP.md`)](docs/EXTENDING_SAP.md)** | Step-by-step guide to adding new `AppModulePort` modules cleanly. |
| **[CI/CD Standard (`docs/CI_CD.md`)](docs/CI_CD.md)** | GitHub Actions quality, security isolation, coverage, and portable build gates. |
| **[Release Notes (`docs/releases/v1.3.0.md`)](docs/releases/v1.3.0.md)** | Bilingual release notes for the current `v1.3.0` release. |
| **[Agent Rules (`GEMINI.md` / `AGENT.md`)](GEMINI.md)** | Architecture, security, quality gate, and release rules for AI coding agents. |

---

<a id="phien-ban-tieng-viet"></a>

## Tiếng Việt — Giới Thiệu Sản Phẩm SAP

**Điều hướng nhanh:** [4 Ứng dụng tích hợp](#vi-ung-dung) • [Điểm mới ở V1.3.0](#vi-diem-moi) • [Giao diện](#vi-giao-dien) • [Bắt đầu nhanh](#vi-bat-dau) • [Phím tắt & Dữ liệu](#vi-phim-tat) • [Dành cho lập trình viên](#vi-lap-trinh) • [Trung tâm tài liệu](#vi-tai-lieu)

**SAP** là **nền tảng làm việc đa ứng dụng cục bộ (Local-First Work Platform)** gọn nhẹ, bảo vệ quyền riêng tư cho **Windows 10/11** *(hỗ trợ macOS/Linux đặt ở lộ trình phát triển thêm)*. Phát triển trên **Python 3.12+** và **Qt6 (`PySide6-Essentials`)**, SAP gom bốn công cụ thiết yếu hàng ngày vào một gói portable siêu nhẹ (`< 60 MB`) nhưng vẫn đảm bảo **ranh giới tách biệt tuyệt đối (Strict Zero-Bridge Isolation)** giữa phân hệ mật mã Vault và dữ liệu công việc.

<a id="vi-ung-dung"></a>

### Bốn Ứng Dụng Tích Hợp Trong Một Hệ Sinh Thái

| Ứng dụng & Phím tắt | Vai trò chính | Ranh giới bảo mật & Thiết kế |
| :--- | :--- | :--- |
| **1. SAP Notepad (`Ctrl+1`)** | Trình soạn thảo `.txt` & **Markdown** đa tab: tô sáng cú pháp Dark/Light, **tự căn chỉnh Markdown (`Shift+Alt+F`)**, **Nền giấy khi đọc**, **thanh Quick Access thu gọn** (tự nhớ trạng thái), **tùy chỉnh khoảng cách dòng (`1.0×–2.0×`)** đồng bộ Editor & Preview, thụt lề `Tab` kiểu Word, **Phóng to / Thu nhỏ đồng bộ (`50%–250%`)**, **Dán ảnh chụp màn hình cục bộ (`Ctrl+V` → `./assets/*.png`)**, **Split Live Preview**, Sidebar File Explorer (`F2`/`Delete`/`Alt+Up`), Document Outline, tìm kiếm đa tệp, tự lưu `3–5s`, lưu âm thầm khi thoát, **chế độ cửa sổ siêu gọn (`< 350×300 px`)**, và Export HTML/PDF. | Dùng ngay không cần mật khẩu Vault. Preview chặn tải tài nguyên mạng `http`/`https` và lọc XSS nhưng vẫn hiển thị ảnh local tương đối an toàn. |
| **2. SAP Vault (`Ctrl+2`)** | Trình quản lý mật khẩu ngoại tuyến chuẩn `Argon2id` + `AES-256-GCM` / `ChaCha20-Poly1305` (Envelope `DEK`/`KEK`) và SQLite Blind Storage `.vault`. Hỗ trợ Multi-Vault, phân loại tùy chỉnh, tìm kiếm không dấu, sinh mật khẩu/Diceware, `zxcvbn`, Security Audit, **giao diện Keyfile 2FA**, adapter Google Drive Sync, chỉ sao lưu `.vault` mã hóa, xác thực lại Master Password theo từng thao tác và nút UI Copy (`Win+V` exclusion + tự xóa `10–60s` (mặc định `20s`)). | **Tách biệt 100%** khỏi Notepad, Scratchpad và Scheduler. Khi khóa Vault (`Win+L`, Sleep, `Ctrl+L`, `Ctrl+Alt+L`, idle), `DEK` bị xóa khỏi RAM lập tức mà không ảnh hưởng các ứng dụng khác. |
| **3. Dev Scratchpad (`Ctrl+3`)** | Bộ công cụ lập trình ngoại tuyến hoàn toàn: **Chuyển đổi nhanh** (JSON format/minify, Base64 UTF-8, URL encode/decode, UUID v4, Unix timestamp, SHA-256/512), **Offline JWT Decoder** (tách Header/Payload định dạng JSON, dịch `iat`/`exp`/`nbf` sang giờ local và báo đỏ nếu hết hạn) và **Text Diff** (Side-by-Side & Unified Diff kèm bộ đếm, bỏ qua khoảng trắng / hoa-thường). | Hoạt động 100% offline, phi trạng thái, không chạm vào dữ liệu mật khẩu. |
| **4. Hẹn giờ công việc — Work Scheduler (`Ctrl+4`)** | Công cụ quản lý **Việc cần làm (To-do)** & lịch công việc trên Windows gắn trực tiếp với tệp `.md`. Tạo nhanh **To-do không hẹn giờ** hoặc đặt lịch (chọn/nhập ngày, giờ, phút), lọc theo *Tất cả / Cần làm / Hôm nay / Sắp tới / Quá hạn / Hoàn thành*, **sắp xếp theo ngày** (*Mặc định / Cũ → Mới / Mới → Cũ*), tự mở rộng khung mô tả khi chưa có file `.md`, đặt độ ưu tiên & lặp lại (`Một lần / Hàng ngày / Ngày làm việc / Hàng tuần`), thông báo System Tray & Reminder Popup (`Mở tệp .md`, `Hoàn thành`, `Hoãn 5/15/30 phút`) và tùy chọn chạy cùng Windows. | Lưu JSON ghi atomic độc lập tại `%LOCALAPPDATA%\SAP\scheduler\`; tùy chọn tự khởi động HKCU `Run` không cần quyền Administrator. |

<a id="vi-diem-moi"></a>

### Điểm Mới Nổi Bật Ở Phiên Bản `V1.3.0` (12/2026)

* **Giao Diện Desktop Thích Ứng & Cải Tiến UI/UX:** Đồng bộ bảng màu Dark/Light, thanh **Activity Rail** tự mở rộng kèm nhãn, nút **đổi ngôn ngữ (`VI`/`EN`) biểu tượng quả địa cầu** rõ ràng, khung *Danh sách / Chi tiết* thích ứng cho Vault & Scheduler, chế độ **Nền giấy khi đọc** (*Khác → Nền giấy khi đọc*) cho Markdown, bộ chọn ngày/giờ Scheduler rộng rãi có hiệu ứng hover và tự mở rộng ô nội dung công việc khi chưa đính kèm file `.md`.
* **Work Scheduler — Việc Cần Làm (To-do) & Sắp Xếp Theo Ngày (`Ctrl+4`):** Lưu nhanh việc **Cần làm** chỉ cần tiêu đề (hoặc bỏ chọn để nhập ngày, giờ `00–23`, phút `00–59`), và sắp xếp danh sách theo *Mặc định (Trạng thái)*, *Ngày: Cũ → Mới* hoặc *Ngày: Mới → Cũ*.
* **Tự Căn Chỉnh Markdown Giống VS Code (`Shift+Alt+F`):** Formatter thuần Python căn thẳng cột bảng GFM, chuẩn hóa tiêu đề ATX, danh sách/task/đánh số, trích dẫn, đường kẻ ngang và khoảng trắng (bảo toàn code block, YAML frontmatter và hard-break 2 dấu cách), hỗ trợ hoàn tác `Ctrl+Z` 1 bước, thoát danh sách thông minh bằng `Enter` và tùy chọn *Tự căn chỉnh khi lưu thủ công*.
* **Thu Gọn Bề Mặt Tấn Công SAP Vault (`4ccdcd8`):** Gỡ bỏ tính năng xuất `.xlsx` (`openpyxl`/`msoffcrypto-tool`), TOTP, Face Auth và DPAPI Quick Unlock để tối giản bề mặt bảo mật; chỉ giữ sao lưu `.vault` mã hóa và hoàn thiện **giao diện Keyfile 2FA**.
* **Tập Trung Soạn Thảo, Zoom (`50%–250%`) & Dán Ảnh Cục Bộ (`Ctrl+V`):** Thanh Quick Access thu gọn (`show_format_toolbar`), **khoảng cách dòng (`1.0×–2.0×`)** đồng bộ Editor & Preview (giữ nguyên `1.55` khi xuất PDF), phóng to/thu nhỏ đồng bộ (`Ctrl+=`/`-`/`0`, `Ctrl+Wheel`), và dán ảnh chụp màn hình vào `./assets/img_*.png`.
* **Hỗ Trợ Docker & Tự Động Hóa Phát Hành Song Ngữ:** `Dockerfile` multi-stage (`ci` headless & `gui` Linux tùy chọn), `docker-compose.yml`, sửa lỗi 2 icon Taskbar khi ghim `SAP.exe`, chế độ cửa sổ siêu gọn (`280×220 px`), và `.github/workflows/release.yml` kiểm tra SemVer & xuất bản Release song ngữ (`docs/releases/v1.3.0.md`).

> [!NOTE]
> Toàn bộ phân tích kỹ thuật chuyên sâu về mật mã (`Argon2id`, `AES-256-GCM`/`ChaCha20-Poly1305`, Envelope `DEK`/`KEK`, định dạng `AAD`), Threat Model, Schema SQLite Blind Storage và ma trận Re-auth đã được tập trung tại **[docs/SPEC.md](docs/SPEC.md)** và **[docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md)**.

<details>
<summary>Lịch sử phát hành (V1.0 → V1.3.0)</summary>

| Phiên bản | Điểm nổi bật |
| :--- | :--- |
| **`V1.3.0`** *(Hiện tại)* | Giao diện desktop thích ứng, nút đổi ngôn ngữ quả địa cầu, **Nền giấy khi đọc**, **To-do không hẹn giờ & Sắp xếp theo ngày**, bộ chọn ngày/giờ rộng có hover, mở rộng ô nội dung công việc, **Markdown Auto-Formatter (`Shift+Alt+F`)**, chế độ `< 350×300`, Docker CI/GUI, thu gọn bảo mật Vault (gỡ `.xlsx`/TOTP/Face Auth/DPAPI Quick Unlock, hoàn thiện Keyfile 2FA UI), sửa lỗi Taskbar và release workflow song ngữ. |
| **`V1.2.0`** | Kiểm toán & gia cố bảo mật Vault (6 điểm sửa), **Zoom Notepad (`50%–250%`)**, **Dán ảnh cục bộ (`Ctrl+V` → `./assets/img_*.png`)**, **Offline JWT Decoder & Text Diff** trong Scratchpad, **Work Scheduler (`Ctrl+4`)** gắn tệp `.md` + System Tray + tự khởi động Windows (HKCU), chuẩn hóa tài liệu (`184 passed`, `100%` coverage crypto/DB, ZIP **`32.19 MB`**). |
| **`V1.1.2`** | Siết chặt an ninh Vault: chống DoS/hạ chuẩn `KdfParams`, MAC khóa `AeadCipher`, cửa sổ Re-auth `120s`, bắt buộc xác thực Master Password theo từng hành động khi sửa Mật khẩu hoặc Chuyển Thùng rác/Xóa vĩnh viễn (`4eef549`), cấm lộ mật khẩu rõ/`Ctrl+C` (dùng nút UI Copy), Splash HiDPI + Windows PE Version Info. |
| **`V1.1.1`** | Sửa triệt để crash khởi động (`empty_card` `QLayout`, deadlock `Win32SessionMonitor`), lazy-load dependency (`QSplashScreen`), tái sử dụng ngữ cảnh AEAD, Security Audit nền, Preview 1-pass (`> 16 KB` nền), explorer `os.scandir`, đánh số list `O(N)`, Task Cards, tự lưu `3–5s`, icon `app_sap.ico`. |
| **`V1.1`** | Mở rộng Vault thành nền tảng đa ứng dụng (`MainShellWindow`, Activity Rail, Command Palette, Single-Instance IPC, SAP Notepad + Live Preview/Outline/Find in Files/Export HTML-PDF, Dev Scratchpad, HKCU *"Open with SAP Notepad"*). |
| **`V1.0`** | Phát hành SAP Vault nền tảng: Envelope Encryption (`DEK`/`KEK`), Argon2id + AES-256-GCM / ChaCha20-Poly1305, SQLite Blind Storage, Recovery Key 32 ký tự, Multi-Vault, Security Audit, Backup `.vault`, adapter Google Drive Sync, Keyfile 2FA, bảo vệ Clipboard chống `Win+V`, tự khóa `Win+L`/Sleep. |

</details>

<a id="vi-giao-dien"></a>

### Giao Diện Thực Tế

| Màn hình mở khóa Multi-Vault (Dark) | Quản lý tài khoản Vault (Dark) |
| :---: | :---: |
| ![Màn hình mở khóa SAP](docs/images/sap-unlock.png) | ![Giao diện chính SAP Dark Mode](docs/images/sap-vault-dark.png) |

<details>
<summary>Xem thêm giao diện Light Mode</summary>

![Giao diện chính SAP Light Mode](docs/images/sap-vault-light.png)

</details>

<a id="vi-bat-dau"></a>

### Bắt Đầu Nhanh (Không Cần Biết Lập Trình)

1. **Khởi chạy:** Tải `SAP-win64-portable.zip`, giải nén vào thư mục cố định (ví dụ `D:\Tools\SAP\`) rồi nhấp đúp **`SAP.exe`** *(không cần cài đặt hay cài Python)*. Nếu SmartScreen cảnh báo app chưa ký số thương mại, chỉ chọn **More info → Run anyway** khi tải đúng nguồn chính thức.
2. **Chuyển ứng dụng:** Dùng thanh **Activity Rail** bên trái (`Ctrl+1` Notepad • `Ctrl+2` Vault • `Ctrl+3` Scratchpad • `Ctrl+4` Scheduler), đổi `VI` / `EN` qua nút biểu tượng quả địa cầu hoặc Dark / Light trực tiếp. Nhấn `F1` để mở hướng dẫn hoặc `Ctrl+Shift+P` để mở Command Palette.
3. **Dùng Notepad & Hẹn giờ hàng ngày:** Soạn `.txt`/`.md` với Split Preview (`Ctrl+\`), căn chỉnh nhanh `Shift+Alt+F`, bật **Nền giấy khi đọc** trong menu **Khác**, dán ảnh chụp màn hình (`Ctrl+V`) tự lưu vào `./assets/`, phóng to/thu nhỏ qua `Ctrl+=`/`-`/`0`, và quản lý **To-do** hay lịch nhắc việc (sắp xếp theo ngày) trên **Hẹn giờ công việc (`Ctrl+4`)**.
4. **Dùng SAP Vault an toàn:** Tạo `.vault` bằng **Master Password tối thiểu 12 ký tự**, cất kỹ **Recovery Key 32 ký tự** ngoại tuyến *(hiện duy nhất một lần)*, tùy chọn bật **Keyfile 2FA** trong Cài đặt, và sử dụng các nút **UI Copy** (*Copy Mật khẩu / Username / Ghi chú*) để ẩn khỏi `Win+V` kèm tự xóa sau `10–60s` (mặc định `20s`). Do SAP chạy cục bộ Zero-Knowledge hoàn toàn, mất cả Master Password lẫn Recovery Key sẽ không thể khôi phục.

<a id="vi-phim-tat"></a>

### Phím Tắt Chính & Đường Dẫn Dữ Liệu (Windows)

| Phạm vi | Phím tắt | Chức năng |
| :--- | :--- | :--- |
| **Shell** | `Ctrl+1` / `2` / `3` / `4` | Chuyển nhanh **Notepad** / **Vault** / **Scratchpad** / **Scheduler** |
| **Shell** | `Ctrl+Shift+P` / `F1` / `Ctrl+,` | Mở **Command Palette** / **Hướng dẫn sử dụng** / **Cài đặt** |
| **Shell** | `Ctrl+Alt+L` | Khóa khẩn cấp **Vault** khi cửa sổ làm việc SAP đang hoạt động (giữ nguyên Notepad & Scheduler) |
| **Notepad** | `Ctrl+N` / `Ctrl+O` / `Ctrl+S` / `Ctrl+W` | Tab mới / Mở tệp / Lưu / Đóng tab (`Ctrl+Shift+T` mở lại tab vừa đóng) |
| **Notepad** | `Ctrl+\` / `Shift+Alt+F` | Chuyển vòng `Soạn thảo → Chia đôi → Xem trước` / Tự căn chỉnh Markdown |
| **Notepad** | `Ctrl+=` (`Ctrl++`) / `Ctrl+-` / `Ctrl+0` / `Ctrl+Wheel` | Phóng to / Thu nhỏ / Đặt lại `100%` đồng bộ (`50%–250%`) |
| **Notepad** | `Ctrl+V` *(ảnh trong Clipboard)* | Lưu PNG cục bộ `./assets/img_YYYYMMDD_HHMMSS.png` & chèn `![](assets/...)` |
| **Notepad** | `Tab` / `Shift+Tab` / `Ctrl+Enter` | Thụt lề Word (tự đánh số lại danh sách) / Đảo trạng thái **Task Card** |
| **Explorer** | `Ctrl+Shift+E` / `Ctrl+Shift+F` / `F2` / `Delete` | Bật tắt thanh tệp / Tìm xuyên thư mục / Đổi tên / Xóa vào Thùng rác |
| **Vault** | `Ctrl+F` / `Ctrl+N` / `Ctrl+L` | Tìm tài khoản / Tạo mới / Khóa Vault ngay lập tức |

* **Vaults:** `%LOCALAPPDATA%\SAP\vaults\` *(hỗ trợ chọn thư mục/USB bất kỳ)* • **Cấu hình:** `%LOCALAPPDATA%\SAP\config\settings.json`
* **Phiên & nháp Notepad:** `%LOCALAPPDATA%\SAP\notepad\sessions\` • `%LOCALAPPDATA%\SAP\notepad\autosave\`
* **Lịch công việc:** `%LOCALAPPDATA%\SAP\scheduler\tasks.json` • **IPC:** `%LOCALAPPDATA%\SAP\run\ipc.json`
* **Log đã lọc bí mật:** `%LOCALAPPDATA%\SAP\logs\sap.log`

<a id="vi-lap-trinh"></a>

### Dành Cho Lập Trình Viên: Chạy, Kiểm Định & Đóng Gói (`< 60 MB`)

Yêu cầu **Python 3.12+**, **`uv`** và Windows 10/11 (x64):

```powershell
# 1. Đồng bộ môi trường & chạy ứng dụng
uv sync
uv run sap
uv run sap --check

# 2. Cổng kiểm định chất lượng (chuẩn CI)
$env:QT_QPA_PLATFORM = "offscreen"
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests packaging\build.py
uv run pytest tests/unit tests/security tests/integration/test_sqlite_vault_repository.py -v --cov=src/sap/apps/vault/core/crypto --cov=src/sap/apps/vault/infrastructure/database --cov-fail-under=95 --cov-report=term-missing
uv run pytest tests/integration -v

# 3. Đóng gói bản portable Windows (< 60 MB ZIP + SAP.exe --smoke)
uv run python packaging\build.py

# 4. Docker (CI/Test headless & GUI Linux tùy chọn)
docker compose run --rm ci
docker compose --profile gui up
```

**Quy ước phát hành (GitHub Release tự động):** Khi push tag theo chuẩn SemVer `vMAJOR.MINOR.PATCH` (hoặc hậu tố pre-release như `v1.3.0-rc.1`), workflow [`.github/workflows/release.yml`](.github/workflows/release.yml) tự chạy với `permissions: contents: write` và `GITHUB_TOKEN` mặc định (không hardcode secret). Phiên bản gốc của tag bắt buộc khớp `src/sap/__init__.py` (`__version__`), `pyproject.toml` (`project.version`) và `uv.lock`. Mỗi tag mới **bắt buộc** có tệp `docs/releases/<tag>.md` với **tiêu đề `# Title` hoàn toàn bằng tiếng Anh** và nội dung song ngữ (**`## English` trước, `## Tiếng Việt` sau**); sau khi pass toàn bộ cổng kiểm định + coverage `>= 95%` + `--smoke`, workflow tự publish GitHub Release đính kèm `dist/SAP-win64-portable.zip` và `dist/SHA256SUMS.txt`.

<a id="vi-tai-lieu"></a>

### Trung Tâm Tài Liệu Dự Án

[Kế hoạch tái cấu trúc](docs/REFACTORING.md) · [Xử lý xung đột và phục hồi](docs/NOTEPAD_SPEC.md#recovery)

Khi khóa Vault, SAP thu hồi phiên trước khi dọn Clipboard. Nếu hệ điều hành báo lỗi, SAP kiểm tra lại nội dung và thử lại khi ứng dụng còn chạy. Nếu lưu thất bại hoặc tệp thay đổi bên ngoài, hãy xử lý xung đột hoặc dùng Lưu thành trước khi thoát. Khi Scheduler không tải được dữ liệu, hãy sao lưu và kiểm tra `tasks.json` trước khi sửa tệp và khởi động lại SAP.

| Tài liệu | Nội dung chi tiết |
| :--- | :--- |
| **[Đặc tả Kỹ thuật Vault (`docs/SPEC.md`)](docs/SPEC.md)** | Phân tích kỹ thuật chuyên sâu: Threat Model, Envelope Encryption (`DEK`/`KEK`), giới hạn `Argon2id`, chuẩn `AAD`, SQLite Blind Storage DDL, ma trận Re-auth, Keyfile 2FA & gia cố bảo mật. |
| **[Báo cáo Kiểm toán Bảo mật (`docs/SECURITY_AUDIT.md`)](docs/SECURITY_AUDIT.md)** | Báo cáo lịch sử kiểm tra bảo mật SAP Vault `v1.2.0`: 6 phát hiện, mức độ nghiêm trọng, bản vá, test hồi quy và độ phủ kiểm định. |
| **[Kiến trúc Hệ thống (`docs/ARCHITECTURE.md`)](docs/ARCHITECTURE.md)** | Mô hình Modular Hybrid 4 tầng cho Vault, Notepad, Scratchpad và Scheduler; sơ đồ Mermaid; luật Zero-Bridge; luồng xử lý & logging. |
| **[Đặc tả Platform & Notepad (`docs/NOTEPAD_SPEC.md`)](docs/NOTEPAD_SPEC.md)** | Đặc tả chi tiết `MainShellWindow`, Settings v2, Notepad (chế độ nền giấy, Zoom `50%–250%`, dán ảnh cục bộ), Scratchpad (JWT/Diff), Work Scheduler (To-do, sắp xếp theo ngày) & System Tray. |
| **[Lộ trình Nền tảng (`docs/ROADMAP_NOTEPAD.md`)](docs/ROADMAP_NOTEPAD.md)** | Các mốc phát triển (`M7–M15`, `V1.1 → V1.3.0`), số liệu tối ưu và kích thước bản build. |
| **[Lộ trình Vault MVP (`docs/ROADMAP.md`)](docs/ROADMAP.md)** | Nhật ký triển khai M0–M6 lõi mật mã Vault ban đầu. |
| **[Mở rộng SAP (`docs/EXTENDING_SAP.md`)](docs/EXTENDING_SAP.md)** | Hướng dẫn tích hợp thêm module `AppModulePort` mới tuân thủ Zero-Bridge. |
| **[Chuẩn CI/CD (`docs/CI_CD.md`)](docs/CI_CD.md)** | Quy chuẩn GitHub Actions, kiểm tra cô lập kiến trúc, coverage `>= 95%` và đóng gói `--smoke`. |
| **[Ghi chú phát hành (`docs/releases/v1.3.0.md`)](docs/releases/v1.3.0.md)** | Ghi chú phát hành song ngữ cho phiên bản `v1.3.0` hiện tại. |
| **[Luật cho AI Agent (`GEMINI.md` / `AGENT.md`)](GEMINI.md)** | Quy tắc kiến trúc, bảo mật, cổng kiểm định và phát hành cho AI coding agent. |
