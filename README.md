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

**Quick navigation:** [4 Built-in Apps](#en-apps) • [What's New in V1.2.0](#en-whats-new) • [Screenshots](#en-screenshots) • [Quick Start](#en-quick-start) • [Shortcuts & Data Paths](#en-shortcuts) • [For Developers](#en-developers) • [Documentation Hub](#en-docs)

**SAP** is a lightweight, privacy-focused desktop workspace for **Windows 10/11** *(macOS/Linux support is planned for future expansion)*. Built cleanly with Python 3.12+ and Qt6 (`PySide6-Essentials`), SAP unites four essential everyday tools in one fast, distraction-free portable app—while keeping password cryptography strictly isolated from your notes, developer utilities, and schedule.

<a id="en-apps"></a>

### Four Integrated Workspace Applications

| App & Shortcut | What It Does | Security & Design Boundary |
| :--- | :--- | :--- |
| **1. SAP Notepad (`Ctrl+1`)** | Multi-tab `.txt` & **Markdown** editor with Dark/Light syntax highlighting, **collapsible Quick Access Toolbar** (`show_format_toolbar`), **customizable Line Spacing (`1.0×–2.0×`)** synced across Editor & Preview, Word-like `Tab` indentation, **Synchronized Zoom (`50%–250%`)**, **Local Screenshot Paste (`Ctrl+V` → `./assets/*.png`)**, **Split Live Preview**, File Explorer sidebar (`F2`/`Delete`/`Alt+Up`), Document Outline, parallel Find in Files, `3–5s` autosave, quiet save on exit, **ultra-compact mini-window mode (`< 350×300 px`)**, and HTML/PDF export. | Starts immediately without a Vault password. Preview blocks remote `http`/`https` loads and XSS while safely rendering local assets. |
| **2. SAP Vault (`Ctrl+2`)** | Offline password manager backed by `Argon2id` + `AES-256-GCM` / `ChaCha20-Poly1305` envelope encryption (`DEK`/`KEK`) and self-contained `.vault` SQLite Blind Storage. Includes custom categories, accent-insensitive search, CSPRNG/Diceware generator, `zxcvbn` meter, TOTP 2FA, Health Audit, Keyfile 2FA, Google Drive Sync, encrypted `.vault` backup, RAM-only `.xlsx` export, and opt-in DPAPI Quick Unlock. | Strictly **Zero-Bridge** isolated from Notepad, Scratchpad, and Scheduler. Locking Vault (`Win+L`, Sleep, `Ctrl+L`, `Ctrl+Alt+L`, idle) wipes RAM `DEK` immediately without touching other apps. |
| **3. Dev Scratchpad (`Ctrl+3`)** | Offline developer Swiss-army knife inside SAP: **Quick Transforms** (JSON format/minify, Base64 UTF-8, URL encode/decode, UUID v4, Unix timestamp, SHA-256/512), **Offline JWT Decoder** (pretty Header/Payload JSON, local `iat`/`exp`/`nbf` timestamps, red expired alert), and **Text Diff** (Side-by-Side & Unified Diff with change counters, ignore-whitespace, ignore-case). | 100% offline stateless workspace; zero telemetry and zero Vault coupling. |
| **4. Work Scheduler (`Ctrl+4`)** | Local work timer & reminder manager linked directly to your Markdown notes. Filter by *Today / Upcoming / Overdue / Completed / All*, configure priority & recurrence (`Once / Daily / Weekdays / Weekly`), browse or quick-create a `.md` playbook for any task, receive System Tray alerts & non-blocking Reminder Popups (`Open .md`, `Mark Done`, `Snooze 5/15/30m`), and optionally start minimized with Windows. | Zero-Bridge atomic JSON storage under `%LOCALAPPDATA%\SAP\scheduler\`; optional HKCU `Run` autostart requires zero Administrator rights. |

<a id="en-whats-new"></a>

### What's New in `V1.2.0` (12/2026)

* **SAP Vault Security Audit & Hardening:** Remediated six concrete findings—routed generated password copy through 20s Smart Auto-Clear + `Win+V` blocking, scrubbed uncompleted DEKs/passwords on dialog `Cancel`/`Esc`, enabled Keyfile 2FA support in encrypted `.xlsx` export + sanitized XML control characters, made DEK rotation atomically revoke Quick Unlock & sensitive re-auth inside one transaction, added rollback protection during batch crypto upgrades, hardened Google Drive queries/URLs & IPC validation, and expanded log redaction. *(See [Security Audit Report](docs/SECURITY_AUDIT.md) and [Vault Technical Spec](docs/SPEC.md).)*
* **SAP Notepad Synchronized Zoom (`50%–250%`):** Scale both Raw Editor and Live Preview together via `Ctrl++`/`Ctrl+=`, `Ctrl+-`, `Ctrl+0`, `Ctrl+Wheel`, Command Palette, or the Status Bar `- | 100% | +` control (`10%` steps, persisted across sessions; PDF export typography stays untouched).
* **Notepad Local Image Paste (`Ctrl+V` in `.md`):** Paste screenshots from clipboard directly into `.md` files—SAP writes PNG files atomically into `./assets/img_YYYYMMDD_HHMMSS.png` and inserts `![](assets/...)` for instant offline preview while keeping remote `http`/`https` blocking intact *(prompts *Save As* first for untitled `.md` tabs)*.
* **Dev Scratchpad — Offline JWT Decoder & Text Diff:** Inspect JWT Header/Payload locally with color-coded `iat`/`exp`/`nbf` local time + red expired banner & `alg=none`/signature warnings; compare text blocks with Side-by-Side or Unified Diff.
* **VS Code-Style Markdown Auto-Formatter (`Shift+Alt+F`):** Pure-Python formatter aligning GFM table columns, normalizing ATX headings, lists/tasks/numbering, blockquotes, horizontal rules, and whitespace (preserving code blocks, YAML frontmatter, and 2-space hard breaks) with single-step `Ctrl+Z` undo and opt-in *Format on manual save*.
* **Docker Support (`Dockerfile`, `docker-compose.yml`):** Multi-stage container supporting headless CI/Test (`docker compose run --rm ci`) and optional Linux X11/WSLg GUI (`docker compose --profile gui up`), backed by `sys.platform == "win32"` guards for `ctypes.wintypes`.
* **UI/UX Polish & Windows Taskbar Fix:** Collapsible Notepad Quick Access Toolbar (persisted in `settings.json`), synchronized `1.0×–2.0×` line spacing across Editor & Preview (PDF stays fixed at `1.55`), locked-state hiding of inner *Crypto · Backup* settings until Vault unlock, crisp `QMenu::item:selected` hover styling across Dark/Light themes, ultra-compact responsive layout down to `280×220 px` (`< 350×300 px`), and skipped explicit AUMID override on frozen `SAP.exe` to prevent duplicate taskbar icons.
* **Windows Work Scheduler & System Tray (`Ctrl+4`):** Manage scheduled work linked to Markdown checklists, minimize to the Windows System Tray, get live popup reminders that open the linked `.md` directly in Notepad, and opt into per-user Windows Auto-Start (`HKCU\...\Run`).

> [!NOTE]
> Deep cryptographic design, threat model, Envelope `DEK`/`KEK` specifications, `Argon2id`/`AEAD` parameters, SQLite Blind Storage DDL, and security audit methodology have been centralized in **[docs/SPEC.md](docs/SPEC.md)** and **[docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md)**.

<details>
<summary>Release Timeline (V1.0 → V1.2.0)</summary>

| Release | Highlights |
| :--- | :--- |
| **`V1.2.0`** *(Current)* | Vault Security Audit (6 fixes), Notepad Synchronized Zoom (`50%–250%`), Local Image Paste (`./assets/img_*.png`), Scratchpad **Offline JWT Decoder** & **Text Diff**, **Work Scheduler** (`Ctrl+4`) linked to `.md`, System Tray & opt-in HKCU Windows Auto-Start, full documentation restructuring (`184 passed`, `100%` crypto/DB cov, `32.19 MB` portable ZIP). |
| **`V1.1.2`** | Vault security tightening: KDF DoS/downgrade hardening, key-bound `AeadCipher` MAC, Quick Unlock default `OFF`, `120s` sensitive re-auth for TOTP/Notes/Edit, per-action Master Password re-auth on Password/TOTP edits & Trash/Delete (`4eef549`), blocked plaintext reveal/`Ctrl+C` in favor of UI Copy buttons, HiDPI splash + Windows PE Version Info. |
| **`V1.1.1`** | Crash fixes (`empty_card` `QLayout`, `Win32SessionMonitor` deadlock), lazy loading (`QSplashScreen`), batch AEAD reuse, read-only Quick Unlock probing, async Security Audit, 1-pass preview sanitization (`> 16 KB` async), `os.scandir` explorer (`~8.5 ms`), `O(N)` numbered lists, Task Cards, `3–5s` autosave, `app_sap.ico`. |
| **`V1.1`** | Expanded Vault into a Modular Hybrid Multi-App Platform (`MainShellWindow`, Activity Rail, Command Palette, Single-Instance IPC, SAP Notepad with Live Preview/Outline/Find in Files/Export, Dev Scratchpad, HKCU *"Open with SAP Notepad"*). |
| **`V1.0`** | Initial SAP Vault: Envelope Encryption (`DEK`/`KEK`), Argon2id + AES-256-GCM / ChaCha20-Poly1305, SQLite Blind Storage, 32-char Recovery Key, Multi-Vault, TOTP 2FA, Security Audit, `.vault` & RAM-only `.xlsx` export, Google Drive Sync, Keyfile 2FA, Win32 Clipboard protection, `Win+L`/Sleep auto-lock, DPAPI Quick Unlock. |

</details>

<a id="en-screenshots"></a>

### Screenshots

| Multi-Vault Unlock (Dark) | Vault Accounts & TOTP (Dark) |
| :---: | :---: |
| ![SAP unlock screen](docs/images/sap-unlock.png) | ![SAP main screen in Dark Mode](docs/images/sap-vault-dark.png) |

<details>
<summary>View Light Mode</summary>

![SAP main screen in Light Mode](docs/images/sap-vault-light.png)

</details>

<a id="en-quick-start"></a>

### Quick Start (No Coding Required)

1. **Launch:** Download `SAP-win64-portable.zip`, extract it cleanly (e.g. `D:\Tools\SAP\`), and double-click `SAP.exe` *(no installer or Python required)*. If SmartScreen prompts on an unsigned portable EXE, select **More info → Run anyway** only from trusted official releases.
2. **Switch Workspace:** Use the left **Activity Rail** (`Ctrl+1` Notepad • `Ctrl+2` Vault • `Ctrl+3` Scratchpad • `Ctrl+4` Scheduler), switch `VI` / `EN` or Dark / Light themes live, or press `F1` / `Ctrl+Shift+P`.
3. **Notepad & Scheduler Day-to-Day:** Write `.txt`/`.md` notes with `Ctrl+\` Split Preview, paste screenshots with `Ctrl+V` into saved `.md` files (`./assets/`), zoom cleanly with `Ctrl+=`/`-`/`0`, and schedule work reminders in **Scheduler (`Ctrl+4`)** linked straight to your `.md` checklists.
4. **Password Vault Safety:** Create a `.vault` with a strong **12+ character Master Password**, immediately back up your one-time **32-character Crockford Base32 Recovery Key** offline, and use Vault's **UI Copy buttons** (*Copy Password / Username / TOTP / Notes*) for protected `Win+V`-free copying with `20s` Smart Auto-Clear. Because SAP is 100% local zero-knowledge, losing both Master Password and Recovery Key makes vault recovery impossible.

<a id="en-shortcuts"></a>

### Essential Shortcuts & Local Data Paths (Windows)

| Scope | Shortcut | Action |
| :--- | :--- | :--- |
| **Shell** | `Ctrl+1` / `2` / `3` / `4` | Switch between **Notepad** / **Vault** / **Scratchpad** / **Scheduler** |
| **Shell** | `Ctrl+Shift+P` / `F1` / `Ctrl+,` | Open **Command Palette** / **Help Guide** / **Settings** |
| **Shell** | `Ctrl+Alt+L` | Emergency-lock **Vault** from any app (leaves Notepad & Scheduler untouched) |
| **Notepad** | `Ctrl+N` / `Ctrl+O` / `Ctrl+S` / `Ctrl+W` | New tab / Open file / Save / Close tab (`Ctrl+Shift+T` reopens closed tab) |
| **Notepad** | `Ctrl+\` | Cycle `Edit → Split → Preview` |
| **Notepad** | `Ctrl+=` (`Ctrl++`) / `Ctrl+-` / `Ctrl+0` / `Ctrl+Wheel` | Synchronized zoom in / out / reset `100%` (`50%–250%`) |
| **Notepad** | `Ctrl+V` *(image in clipboard)* | Save local PNG `./assets/img_YYYYMMDD_HHMMSS.png` & insert `![](assets/...)` |
| **Notepad** | `Tab` / `Shift+Tab` / `Ctrl+Enter` | Word-like indent/outdent (auto-renumbers ordered lists) / Toggle Task Card |
| **Explorer** | `Ctrl+Shift+E` / `Ctrl+Shift+F` / `F2` / `Delete` | Toggle Files sidebar / Find in Files / Rename inline / Recycle Bin delete |
| **Vault** | `Ctrl+F` / `Ctrl+N` / `Ctrl+L` | Search entries / New entry / Lock Vault immediately |

* **Vaults:** `%LOCALAPPDATA%\SAP\vaults\` *(plus custom paths/USB)* • **Settings:** `%LOCALAPPDATA%\SAP\config\settings.json`
* **Notepad Sessions & Autosave:** `%LOCALAPPDATA%\SAP\notepad\sessions\` • `%LOCALAPPDATA%\SAP\notepad\autosave\`
* **Scheduler Tasks:** `%LOCALAPPDATA%\SAP\scheduler\tasks.json` • **IPC & Quick Unlock:** `%LOCALAPPDATA%\SAP\run\ipc.json` • `%LOCALAPPDATA%\SAP\quick_unlock\`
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
uv run pytest tests/unit tests/security tests/integration/test_sqlite_vault_repository.py -v --cov=src/sap/core/crypto --cov=src/sap/infrastructure/database --cov-fail-under=95 --cov-report=term-missing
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

| Document | Audience & Focus |
| :--- | :--- |
| **[Vault Technical Spec (`docs/SPEC.md`)](docs/SPEC.md)** | Deep cryptographic & security specification: Threat model, Envelope Encryption (`DEK`/`KEK`), `Argon2id` bounds, `AEAD` AAD builders, SQLite Blind Storage DDL, re-auth matrix, RAM-only Excel pipeline, DPAPI & v1.2.0 hardening. |
| **[Vault Security Audit Report (`docs/SECURITY_AUDIT.md`)](docs/SECURITY_AUDIT.md)** | Detailed v1.2.0 audit report documenting all 6 remediated findings, severity, verification evidence, and measured crypto/database coverage. |
| **[System Architecture (`docs/ARCHITECTURE.md`)](docs/ARCHITECTURE.md)** | Modular Hybrid 4-layer Clean Architecture across Vault, Notepad, Scratchpad, and Scheduler; Mermaid flow diagrams; Zero-Bridge boundary; threading & logging. |
| **[Platform & Notepad Spec (`docs/NOTEPAD_SPEC.md`)](docs/NOTEPAD_SPEC.md)** | Detailed specification of `MainShellWindow`, Settings schema v2, Notepad editor/preview/zoom/local image paste, Scratchpad JWT/Diff, Work Scheduler & System Tray. |
| **[Platform Roadmap (`docs/ROADMAP_NOTEPAD.md`)](docs/ROADMAP_NOTEPAD.md)** | Milestones (`M7–M15`, `V1.1 → V1.2.0`), engineering benchmarks, and verified release metrics. |
| **[Vault MVP Roadmap (`docs/ROADMAP.md`)](docs/ROADMAP.md)** | Original M0–M6 Vault cryptographic delivery ledger. |
| **[Extending SAP (`docs/EXTENDING_SAP.md`)](docs/EXTENDING_SAP.md)** | Step-by-step guide to adding new `AppModulePort` modules cleanly. |
| **[CI/CD Standard (`docs/CI_CD.md`)](docs/CI_CD.md)** | GitHub Actions quality, security isolation, coverage, and portable build gates. |
| **[AI Context Snapshot (`docs/context/18_12_2026_Context_Feature.md`)](docs/context/18_12_2026_Context_Feature.md)** | Up-to-date architectural & feature context for AI collaboration, alongside [GEMINI.md](GEMINI.md). |

---

<a id="phien-ban-tieng-viet"></a>

## Tiếng Việt — Giới Thiệu Sản Phẩm SAP

**Điều hướng nhanh:** [4 Ứng dụng tích hợp](#vi-ung-dung) • [Điểm mới ở V1.2.0](#vi-diem-moi) • [Giao diện](#vi-giao-dien) • [Bắt đầu nhanh](#vi-bat-dau) • [Phím tắt & Dữ liệu](#vi-phim-tat) • [Dành cho lập trình viên](#vi-lap-trinh) • [Trung tâm tài liệu](#vi-tai-lieu)

**SAP** là **nền tảng làm việc đa ứng dụng cục bộ (Local-First Work Platform)** gọn nhẹ, bảo vệ quyền riêng tư cho **Windows 10/11** *(hỗ trợ macOS/Linux đặt ở lộ trình phát triển thêm)*. Phát triển trên **Python 3.12+** và **Qt6 (`PySide6-Essentials`)**, SAP gom bốn công cụ thiết yếu hàng ngày vào một gói portable siêu nhẹ (`< 60 MB`) nhưng vẫn đảm bảo **ranh giới tách biệt tuyệt đối (Strict Zero-Bridge Isolation)** giữa phân hệ mật mã Vault và dữ liệu công việc.

<a id="vi-ung-dung"></a>

### Bốn Ứng Dụng Tích Hợp Trong Một Hệ Sinh Thái

| Ứng dụng & Phím tắt | Vai trò chính | Ranh giới bảo mật & Thiết kế |
| :--- | :--- | :--- |
| **1. SAP Notepad (`Ctrl+1`)** | Trình soạn thảo `.txt` & **Markdown** đa tab: tô sáng cú pháp Dark/Light, **thanh Quick Access thu gọn** (tự nhớ trạng thái), **tùy chỉnh khoảng cách dòng (`1.0×–2.0×`)** đồng bộ Editor & Preview, thụt lề `Tab` kiểu Word, **Phóng to / Thu nhỏ đồng bộ (`50%–250%`)**, **Dán ảnh chụp màn hình cục bộ (`Ctrl+V` → `./assets/*.png`)**, **Split Live Preview**, Sidebar File Explorer (`F2`/`Delete`/`Alt+Up`), Document Outline, tìm kiếm đa tệp, tự lưu `3–5s`, lưu âm thầm khi thoát, **chế độ cửa sổ siêu gọn (`< 350×300 px`)**, và Export HTML/PDF. | Dùng ngay không cần mật khẩu Vault. Preview chặn tải tài nguyên mạng `http`/`https` và lọc XSS nhưng vẫn hiển thị ảnh local tương đối an toàn. |
| **2. SAP Vault (`Ctrl+2`)** | Trình quản lý mật khẩu ngoại tuyến chuẩn `Argon2id` + `AES-256-GCM` / `ChaCha20-Poly1305` (Envelope `DEK`/`KEK`) và SQLite Blind Storage `.vault`. Hỗ trợ Multi-Vault, phân loại tùy chỉnh, tìm kiếm không dấu, sinh mật khẩu/Diceware, `zxcvbn`, TOTP 2FA, Security Audit, Keyfile 2FA, Google Drive Sync, Backup `.vault`, Export `.xlsx` trong RAM và DPAPI Quick Unlock tùy chọn. | **Tách biệt 100%** khỏi Notepad, Scratchpad và Scheduler. Khi khóa Vault (`Win+L`, Sleep, `Ctrl+L`, `Ctrl+Alt+L`, idle), `DEK` bị xóa khỏi RAM lập tức mà không ảnh hưởng các ứng dụng khác. |
| **3. Dev Scratchpad (`Ctrl+3`)** | Bộ công cụ lập trình ngoại tuyến hoàn toàn: **Chuyển đổi nhanh** (JSON format/minify, Base64 UTF-8, URL encode/decode, UUID v4, Unix timestamp, SHA-256/512), **Offline JWT Decoder** (tách Header/Payload định dạng JSON, dịch `iat`/`exp`/`nbf` sang giờ local và báo đỏ nếu hết hạn) và **Text Diff** (Side-by-Side & Unified Diff kèm bộ đếm, bỏ qua khoảng trắng / hoa-thường). | Hoạt động 100% offline, phi trạng thái, không chạm vào dữ liệu mật khẩu. |
| **4. Hẹn giờ công việc — Work Scheduler (`Ctrl+4`)** | Công cụ quản lý lịch công việc trên Windows gắn trực tiếp với tệp `.md`. Lọc theo *Hôm nay / Sắp tới / Quá hạn / Đã xong / Tất cả*, đặt độ ưu tiên & lặp lại (`Một lần / Hàng ngày / Ngày làm việc / Hàng tuần`), chọn hoặc tạo nhanh file `.md` mô tả công việc cần làm, nhận thông báo System Tray & Reminder Popup (`Mở tệp .md`, `Hoàn thành`, `Hoãn 5/15/30 phút`) và tùy chọn chạy cùng Windows. | Lưu JSON ghi atomic độc lập tại `%LOCALAPPDATA%\SAP\scheduler\`; tùy chọn tự khởi động HKCU `Run` không cần quyền Administrator. |

<a id="vi-diem-moi"></a>

### Điểm Mới Nổi Bật Ở Phiên Bản `V1.2.0` (12/2026)

* **Kiểm Toán & Gia Cố Bảo Mật SAP Vault:** Khắc phục trọn vẹn 6 phát hiện bảo mật trọng tâm — đưa thao tác Copy ở *Bộ sinh mật khẩu* qua Smart Auto-Clear `20s` + chặn `Win+V`; xóa sạch `DEK`/mật khẩu nếu người dùng hủy `Tạo Vault` hoặc `Khôi phục`; bổ sung Keyfile 2FA cho Export Excel `.xlsx` & lọc ký tự điều khiển XML bất hợp lệ; xoay vòng DEK thu hồi nguyên tử Quick Unlock & phiên re-auth; bảo vệ rollback bản ghi trong bộ nhớ khi nâng cấp mật mã hàng loạt; chuẩn hóa kiểm tra URL/query Google Drive Sync, giới hạn IPC và mở rộng bộ lọc log. *(Xem chi tiết tại [Báo cáo Kiểm toán Bảo mật](docs/SECURITY_AUDIT.md) và [Đặc tả Kỹ thuật Vault](docs/SPEC.md).)*
* **Phóng To / Thu Nhỏ Đồng Bộ Cho Notepad (`50%–250%`):** Phóng to thu nhỏ đồng thời cả khung Editor lẫn Live Preview qua `Ctrl++`/`Ctrl+=`, `Ctrl+-`, `Ctrl+0`, `Ctrl+Wheel`, Command Palette hoặc cụm nút `- | 100% | +` trên thanh trạng thái (bước `10%`, tự nhớ qua các phiên; giữ nguyên chuẩn chữ in khi Export PDF).
* **Dán Ảnh Cục Bộ Vào Markdown (`Ctrl+V` Local Image Paste):** Dán ảnh chụp màn hình từ Clipboard thẳng vào tệp `.md` đang mở — SAP tự lưu file PNG atomic tại `./assets/img_YYYYMMDD_HHMMSS.png`, chèn cú pháp `![](assets/...)` và hiển thị ngay trên `QTextBrowser` trong khi vẫn giữ lớp khiên chặn tải ảnh từ `http`/`https` *(tự động nhắc Save As nếu tab `.md` chưa từng được lưu)*.
* **Dev Scratchpad — Offline JWT Decoder & Text Diff:** Dán chuỗi JWT để tách ngay Header/Payload JSON, quy đổi `iat`/`exp`/`nbf` sang múi giờ địa phương, tô cảnh báo **đỏ** nếu token đã hết hạn và cảnh báo `alg=none`/thiếu chữ ký; so sánh hai văn bản trực quan dạng Side-by-Side hoặc Unified Diff.
* **Tự Căn Chỉnh Markdown Giống VS Code (`Shift+Alt+F`):** Formatter thuần Python căn thẳng cột bảng GFM, chuẩn hóa tiêu đề ATX, danh sách/task/đánh số, trích dẫn, đường kẻ ngang và khoảng trắng (bảo toàn code block, YAML frontmatter và hard-break 2 dấu cách), hỗ trợ hoàn tác `Ctrl+Z` 1 bước và tùy chọn *Tự căn chỉnh khi lưu thủ công*.
* **Hỗ Trợ Docker (`Dockerfile`, `docker-compose.yml`):** Container multi-stage chạy CI/Test headless (`docker compose run --rm ci`) và giao diện Linux X11/WSLg tùy chọn (`docker compose --profile gui up`), đi kèm guard `sys.platform == "win32"` cho `ctypes.wintypes`.
* **Cải Tiến UI/UX & Sửa Lỗi Taskbar Windows:** Thanh công cụ nhanh Notepad (`H1`, `H2`, ...) thu gọn/mở rộng và tự lưu trạng thái; tùy chỉnh **khoảng cách dòng (`1.0×–2.0×`)** đồng bộ cho cả Editor & Preview (giữ nguyên `1.55` khi xuất PDF); ẩn hoàn toàn phần cài đặt bên trong tab *Mật mã · Sao lưu* khi chưa mở khóa Vault; bổ sung hiệu ứng hover (`QMenu::item:selected`) cho menu **Khác** / **Gần đây** / **Encoding** ở cả hai theme; hỗ trợ responsive thu nhỏ dưới `350×300 px` (tối thiểu `280×220 px`); và chỉ gán `AppUserModelID` ở chế độ dev để sửa triệt để lỗi hiện 2 icon trên Taskbar khi ghim `SAP.exe`.
* **Hẹn Giờ Công Việc Windows & Khay Hệ Thống (`Ctrl+4`):** Lập lịch công việc gắn file `.md`, thu nhỏ xuống **System Tray** khi đóng (tùy chọn), bật thông báo nhắc việc Windows kèm nút mở thẳng file `.md` liên kết trong Notepad, và tùy chọn **Khởi động cùng Windows** qua HKCU `Run`.

> [!NOTE]
> Toàn bộ phân tích kỹ thuật chuyên sâu về mật mã (`Argon2id`, `AES-256-GCM`/`ChaCha20-Poly1305`, Envelope `DEK`/`KEK`, định dạng `AAD`), Threat Model, Schema SQLite Blind Storage, cơ chế Re-auth theo thao tác/cửa sổ 120s và pipeline Excel trong RAM đã được tách gọn về **[docs/SPEC.md](docs/SPEC.md)** và **[docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md)**.

<details>
<summary>Lịch sử phát hành (V1.0 → V1.2.0)</summary>

| Phiên bản | Điểm nổi bật |
| :--- | :--- |
| **`V1.2.0`** *(Hiện tại)* | Kiểm toán & gia cố bảo mật Vault (6 điểm sửa), **Zoom Notepad (`50%–250%`)**, **Dán ảnh cục bộ (`Ctrl+V` → `./assets/img_*.png`)**, **Offline JWT Decoder & Text Diff** trong Scratchpad, **Work Scheduler (`Ctrl+4`)** gắn tệp `.md` + System Tray + tự khởi động Windows (HKCU), chuẩn hóa tài liệu (`184 passed`, `100%` coverage crypto/DB, ZIP **`32.19 MB`**). |
| **`V1.1.2`** | Siết chặt an ninh Vault: chống DoS/hạ chuẩn `KdfParams`,MAC khóa `AeadCipher`, tắt mặc định Quick Unlock DPAPI, cửa sổ Re-auth `120s` cho TOTP/Notes/Edit, bắt buộc xác thực Master Password theo từng hành động khi sửa Mật khẩu/TOTP hoặc Chuyển Thùng rác/Xóa vĩnh viễn (`4eef549`), cấm lộ mật khẩu rõ/`Ctrl+C` (dùng nút UI Copy), Splash HiDPI + Windows PE Version Info. |
| **`V1.1.1`** | Sửa triệt để crash khởi động (`empty_card` `QLayout`, deadlock `Win32SessionMonitor`), lazy-load dependency (`QSplashScreen`), tái sử dụng ngữ cảnh AEAD, probe Quick Unlock read-only, Security Audit nền, Preview 1-pass (`> 16 KB` nền), explorer `os.scandir`, đánh số list `O(N)`, Task Cards, tự lưu `3–5s`, icon `app_sap.ico`. |
| **`V1.1`** | Mở rộng Vault thành nền tảng đa ứng dụng (`MainShellWindow`, Activity Rail, Command Palette, Single-Instance IPC, SAP Notepad + Live Preview/Outline/Find in Files/Export HTML-PDF, Dev Scratchpad, HKCU *"Open with SAP Notepad"*). |
| **`V1.0`** | Phát hành SAP Vault nền tảng: Envelope Encryption (`DEK`/`KEK`), Argon2id + AES-256-GCM / ChaCha20-Poly1305, SQLite Blind Storage, Recovery Key 32 ký tự, Multi-Vault, TOTP 2FA, Security Audit, Backup `.vault` & Export `.xlsx` trong RAM, Google Drive Sync, Keyfile 2FA, bảo vệ Clipboard chống `Win+V`, tự khóa `Win+L`/Sleep, DPAPI Quick Unlock. |

</details>

<a id="vi-giao-dien"></a>

### Giao Diện Thực Tế

| Màn hình mở khóa Multi-Vault (Dark) | Quản lý tài khoản & TOTP (Dark) |
| :---: | :---: |
| ![Màn hình mở khóa SAP](docs/images/sap-unlock.png) | ![Giao diện chính SAP Dark Mode](docs/images/sap-vault-dark.png) |

<details>
<summary>Xem thêm giao diện Light Mode</summary>

![Giao diện chính SAP Light Mode](docs/images/sap-vault-light.png)

</details>

<a id="vi-bat-dau"></a>

### Bắt Đầu Nhanh (Không Cần Biết Lập Trình)

1. **Khởi chạy:** Tải `SAP-win64-portable.zip`, giải nén vào thư mục cố định (ví dụ `D:\Tools\SAP\`) rồi nhấp đúp **`SAP.exe`** *(không cần cài đặt hay cài Python)*. Nếu SmartScreen cảnh báo app chưa ký số thương mại, chỉ chọn **More info → Run anyway** khi tải đúng nguồn chính thức.
2. **Chuyển ứng dụng:** Dùng thanh **Activity Rail** bên trái (`Ctrl+1` Notepad • `Ctrl+2` Vault • `Ctrl+3` Scratchpad • `Ctrl+4` Scheduler), đổi `VI` / `EN` hoặc Dark / Light trực tiếp, hoặc bấm `F1` / `Ctrl+Shift+P`.
3. **Dùng Notepad & Hẹn giờ hàng ngày:** Soạn `.txt`/`.md` với Split Preview (`Ctrl+\`), dán ảnh chụp màn hình (`Ctrl+V`) tự lưu vào `./assets/`, phóng to/thu nhỏ qua `Ctrl+=`/`-`/`0`, và đặt lịch nhắc việc trên **Hẹn giờ công việc (`Ctrl+4`)** gắn thẳng vào tệp checklist `.md`.
4. **Dùng SAP Vault an toàn:** Tạo `.vault` bằng **Master Password tối thiểu 12 ký tự**, cất kỹ **Recovery Key 32 ký tự** ngoại tuyến *(hiện duy nhất một lần)*, và sử dụng các nút **UI Copy** (*Copy Mật khẩu / Username / TOTP / Ghi chú*) để ẩn khỏi `Win+V` kèm tự xóa sau `20s`. Do SAP chạy cục bộ Zero-Knowledge hoàn toàn, mất cả Master Password lẫn Recovery Key sẽ không thể khôi phục.

<a id="vi-phim-tat"></a>

### Phím Tắt Chính & Đường Dẫn Dữ Liệu (Windows)

| Phạm vi | Phím tắt | Chức năng |
| :--- | :--- | :--- |
| **Shell** | `Ctrl+1` / `2` / `3` / `4` | Chuyển nhanh **Notepad** / **Vault** / **Scratchpad** / **Scheduler** |
| **Shell** | `Ctrl+Shift+P` / `F1` / `Ctrl+,` | Mở **Command Palette** / **Hướng dẫn sử dụng** / **Cài đặt** |
| **Shell** | `Ctrl+Alt+L` | Khóa khẩn cấp **Vault** từ mọi màn hình (giữ nguyên Notepad & Scheduler) |
| **Notepad** | `Ctrl+N` / `Ctrl+O` / `Ctrl+S` / `Ctrl+W` | Tab mới / Mở tệp / Lưu / Đóng tab (`Ctrl+Shift+T` mở lại tab vừa đóng) |
| **Notepad** | `Ctrl+\` | Chuyển vòng chế độ `Soạn thảo → Chia đôi → Xem trước` |
| **Notepad** | `Ctrl+=` (`Ctrl++`) / `Ctrl+-` / `Ctrl+0` / `Ctrl+Wheel` | Phóng to / Thu nhỏ / Đặt lại `100%` đồng bộ (`50%–250%`) |
| **Notepad** | `Ctrl+V` *(ảnh trong Clipboard)* | Lưu PNG cục bộ `./assets/img_YYYYMMDD_HHMMSS.png` & chèn `![](assets/...)` |
| **Notepad** | `Tab` / `Shift+Tab` / `Ctrl+Enter` | Thụt lề Word (tự đánh số lại danh sách) / Đảo trạng thái **Task Card** |
| **Explorer** | `Ctrl+Shift+E` / `Ctrl+Shift+F` / `F2` / `Delete` | Bật tắt thanh tệp / Tìm xuyên thư mục / Đổi tên / Xóa vào Thùng rác |
| **Vault** | `Ctrl+F` / `Ctrl+N` / `Ctrl+L` | Tìm tài khoản / Tạo mới / Khóa Vault ngay lập tức |

* **Vaults:** `%LOCALAPPDATA%\SAP\vaults\` *(hỗ trợ chọn thư mục/USB bất kỳ)* • **Cấu hình:** `%LOCALAPPDATA%\SAP\config\settings.json`
* **Phiên & nháp Notepad:** `%LOCALAPPDATA%\SAP\notepad\sessions\` • `%LOCALAPPDATA%\SAP\notepad\autosave\`
* **Lịch công việc:** `%LOCALAPPDATA%\SAP\scheduler\tasks.json` • **IPC & Quick Unlock:** `%LOCALAPPDATA%\SAP\run\ipc.json` • `%LOCALAPPDATA%\SAP\quick_unlock\`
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
uv run pytest tests/unit tests/security tests/integration/test_sqlite_vault_repository.py -v --cov=src/sap/core/crypto --cov=src/sap/infrastructure/database --cov-fail-under=95 --cov-report=term-missing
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

| Tài liệu | Nội dung chi tiết |
| :--- | :--- |
| **[Đặc tả Kỹ thuật Vault (`docs/SPEC.md`)](docs/SPEC.md)** | Phân tích kỹ thuật chuyên sâu: Threat Model, Envelope Encryption (`DEK`/`KEK`), giới hạn `Argon2id`, chuẩn `AAD`, SQLite Blind Storage DDL, ma trận Re-auth, Excel trong RAM, DPAPI & các gia cố bảo mật `v1.2.0`. |
| **[Báo cáo Kiểm toán Bảo mật (`docs/SECURITY_AUDIT.md`)](docs/SECURITY_AUDIT.md)** | Báo cáo kiểm tra bảo mật SAP Vault `v1.2.0`: toàn bộ 6 phát hiện, mức độ nghiêm trọng, nguyên nhân, bản vá, test hồi quy và độ phủ kiểm định. |
| **[Kiến trúc Hệ thống (`docs/ARCHITECTURE.md`)](docs/ARCHITECTURE.md)** | Mô hình Modular Hybrid 4 tầng cho Vault, Notepad, Scratchpad và Scheduler; sơ đồ Mermaid; luật Zero-Bridge; luồng xử lý & logging. |
| **[Đặc tả Platform & Notepad (`docs/NOTEPAD_SPEC.md`)](docs/NOTEPAD_SPEC.md)** | Đặc tả chi tiết `MainShellWindow`, Settings v2, Notepad (Zoom `50%–250%`, Local Image Paste), Scratchpad (JWT/Diff), Work Scheduler & System Tray. |
| **[Lộ trình Nền tảng (`docs/ROADMAP_NOTEPAD.md`)](docs/ROADMAP_NOTEPAD.md)** | Các mốc phát triển (`M7–M15`, `V1.1 → V1.2.0`), số liệu tối ưu và kích thước bản build. |
| **[Lộ trình Vault MVP (`docs/ROADMAP.md`)](docs/ROADMAP.md)** | Nhật ký triển khai M0–M6 lõi mật mã Vault ban đầu. |
| **[Mở rộng SAP (`docs/EXTENDING_SAP.md`)](docs/EXTENDING_SAP.md)** | Hướng dẫn tích hợp thêm module `AppModulePort` mới tuân thủ Zero-Bridge. |
| **[Chuẩn CI/CD (`docs/CI_CD.md`)](docs/CI_CD.md)** | Quy chuẩn GitHub Actions, kiểm tra cô lập kiến trúc, coverage `>= 95%` và đóng gói `--smoke`. |
| **[Ngữ cảnh cho AI (`docs/context/18_12_2026_Context_Feature.md`)](docs/context/18_12_2026_Context_Feature.md)** | Bản tóm tắt đầy đủ kiến trúc & tính năng `v1.2.0` phục vụ cộng tác AI cùng [GEMINI.md](GEMINI.md). |
