# SAP — Lộ Trình Tích Hợp Nền Tảng Đa Ứng Dụng & Notepad (`ROADMAP_NOTEPAD`)

> **Trạng thái:** Đã triển khai hoàn tất tới **`V1.3.0`**  
> **Tiền đề:** Kế thừa toàn bộ nền tảng **M0–M6 (v2.0)** đã hoàn thành tại [ROADMAP.md](ROADMAP.md)  
> **Đặc tả tham chiếu:** [NOTEPAD_SPEC.md](NOTEPAD_SPEC.md) • [ARCHITECTURE.md](ARCHITECTURE.md) • [SPEC.md](SPEC.md) • [CI_CD.md](CI_CD.md)

---

## 1. Mục Tiêu Chiến Lược

Chuyển dịch **SAP** từ một ứng dụng đơn nhiệm (*Password Manager*) thành **nền tảng công việc cá nhân đa ứng dụng (Local-First Multi-App Work Platform)**, bắt đầu bằng việc tích hợp phân hệ lớn **SAP Notepad** song hành cùng **SAP Vault**:

1. **Mở & chỉnh sửa chuẩn xác `.txt` và `.md`** trực tiếp trên hệ thống tệp cục bộ, tương thích hoàn toàn với Windows Explorer, Git, VS Code và các công cụ khác.
2. **Trải nghiệm viết Markdown vượt trội Windows Notepad:** tô sáng cú pháp đồng bộ Dark/Light theme, line numbers, tự động nối danh sách/task list, thanh công cụ chèn định dạng, tìm & thay thế Regex, và Split Live Preview thuần Qt6.
3. **Tách biệt tuyệt đối 100% khỏi Password Vault nhưng thống nhất hệ sinh thái:** khởi động dùng Notepad ngay không cần Master Password; Vault tự khóa/xóa RAM độc lập không làm gián đoạn Notepad; dùng chung App Shell, Theme, i18n, Settings, Command Palette và kiến trúc sẵn sàng cắm thêm mini-app thứ 3, thứ 4 trong tương lai.

---

## 2. Đánh Giá & Phân Tích Kỹ Thuật Trước Khi Triển Khai

### 2.1. Đánh giá hiện trạng & Điểm nghẽn cần tháo gỡ

* **Điểm mạnh sẵn có của SAP:**
  * Clean Architecture 4 tầng rất rõ ràng; `PySide6-Essentials` + QSS Design Tokens (`DARK_PALETTE` / `LIGHT_PALETTE`) + hệ thống icon SVG + `FlowLayout` + `Translator (vi/en)` đã chín muồi để dùng chung làm lớp nền tảng.
  * Gói đóng gói `--onedir` hiện tại đạt **`~31.3 MB`** (còn dư gần `29 MB` dưới ngưỡng `< 60 MB`).
* **Điểm nghẽn nếu nhét thẳng Notepad vào `MainWindow` hiện tại:**
  * `MainWindow` ([main_window.py](../src/sap/presentation/views/main_window.py)) đang điều khiển trực tiếp `UnlockView <-> MainVaultView`, cài `eventFilter` toàn ứng dụng cho `auto_lock_minutes`, và gắn thẳng `lock_vault()` vào `closeEvent` / `changeEvent` / `Win+L`.
  * Nếu gắn Notepad trực tiếp vào `MainWindow` mà không tách tầng `platform/`, mọi sự kiện khóa Vault hoặc phím tắt như `Ctrl+F`, `Ctrl+N`, `Ctrl+L` sẽ va chạm trực tiếp với thao tác soạn thảo văn bản.

### 2.2. Phân tích phương án kiến trúc & Khuyến nghị kỹ thuật

| Quyết định kiến trúc | Phương án đã chốt | Lý do kỹ thuật & Đánh giá rủi ro |
| :--- | :--- | :--- |
| **App Shell & Lock Isolation** | `MainShellWindow` + `ActivityRail` + `VaultModule` có vòng đời khóa riêng | Cho phép Notepad chạy tức thì; Vault Idle Timer đếm theo tương tác với `VaultModule` (hoặc khóa ngay khi `Win+L`/Sleep) mà không bao giờ xóa tab/draft Notepad. |
| **Tách biệt Dữ liệu (Zero-Bridge)** | Tách biệt 100% — không có cầu nối dữ liệu giữa Notepad và Vault | Bảo toàn Threat Model của `.vault` ([SPEC.md](SPEC.md)); loại bỏ nguy cơ rò bí mật từ Vault sang file plaintext hay session cache của Notepad. |
| **Markdown Engine (`< 60 MB`)** | `QPlainTextEdit` + `QSyntaxHighlighter` + `markdown-it-py` + `QTextBrowser` (`Edit/Split/Preview`) | Tránh `QtWebEngine` (+150 MB); vẫn hỗ trợ đầy đủ GFM (tables, task list, fenced code, blockquote) và kiểm soát được bảo mật (chặn JS/remote image tracking). |
| **Cấu trúc Codebase** | **Modular Hybrid:** `platform/` + `apps/notepad/` + Vault giữ path cũ qua `VaultModule` adapter | Tránh refactor hàng loạt import làm rủi ro bộ test bảo mật M0–M6 (`99.49%` coverage crypto, `97.73%` DB); mọi app mới theo chuẩn `apps/<name>/`. |
| **Single-Instance IPC** | Named Pipe / Loopback socket thuần Python (`%LOCALAPPDATA%\SAP\run\ipc.json`) | Giữ nguyên loại trừ `PySide6.QtNetwork` trong [pyinstaller.spec](../packaging/pyinstaller.spec), không tăng dung lượng Qt DLL. |
| **Export PDF (Pha 2)** | `PySide6.QtGui.QPdfWriter` + `QTextDocument` | Có sẵn trong `PySide6-Essentials` (đã kiểm chứng import thành công), không cần thêm `QtPdf`. |

### 2.3. Rủi ro cần kiểm soát sớm ở từng mốc

1. **Rủi ro xung đột phím tắt:** Chuyển toàn bộ shortcut cục bộ của `MainVaultView` và `NotepadView` sang `WidgetWithChildrenShortcut`; chỉ giữ các phím tắt cấp Shell thực sự cần thiết (`Ctrl+Shift+P`, `Ctrl+1/2`, `Ctrl+Alt+L`).
2. **Rủi ro lag UI với tệp lớn:** Tách xử lý render/tìm kiếm file lớn (`> 1 MB`) hoặc Find in Files sang `QThreadPool` kèm generation counter để hủy kết quả cũ nếu người dùng đang gõ tiếp.
3. **Rủi ro XSS / rò rỉ mạng qua file `.md` lạ:** Làm sạch HTML sinh ra từ Markdown và chặn load resource `http/https` bên trong `QTextBrowser`.

---

## 3. Tổng Quan Các Cột Mốc (M7 -> M11)

| Mốc | Phiên bản | Trạng thái | Trọng tâm chính | Cổng kiểm định (Quality Gate) |
| :--- | :---: | :---: | :--- | :--- |
| **M7** | **v3.0-alpha** | Hoàn thành (`49acabc`) | **Platform Shell & Modular Foundation:** `platform/`, `MainShellWindow`, Activity Rail, Command Palette, `Settings v2`, `VaultModule` isolation | 100% test M0–M6 pass; Vault auto-lock không ảnh hưởng shell/module khác |
| **M8** | **v3.0-beta** | Hoàn thành (`5579094`) | **Notepad Core & Multi-Tab Editor:** `apps/notepad/{core,app,infra,pres}`, `.txt`/`.md`, encoding/EOL, Atomic Save, Session Restore, Find/Replace Regex | Round-trip UTF-8/BOM/CRLF-LF, atomic write, crash draft recovery pass |
| **M9** | **v3.0** | Hoàn thành (`2c50154`) | **Smart Markdown, Live Preview & OS Integration:** Syntax Highlight, Auto-list/pairing, Toolbar, Split `QTextBrowser` (`markdown-it-py`), CLI + IPC, Release `< 60 MB` | Zero-bridge isolation tests, `ruff`/`mypy`/`pytest` 100%, `.zip < 60 MB` + `--smoke` |
| **M10** | **v3.1** | Hoàn thành (`93dea8f`) | **Work Workspace Productivity:** Folder Tree Sidebar, Heading Outline (`H1–H6`), Find in Files (`QThreadPool`), External File Watcher, Export HTML/PDF | Non-blocking search tests, file watcher conflict tests, PDF/HTML export tests |
| **M11** | **V1.1 / v3.2+** | Hoàn thành | **Ecosystem Extensibility:** `EXTENDING_SAP.md`, module mẫu thứ 3 `ScratchpadModule`, Settings bật/tắt module, opt-in Windows HKCU "Open with SAP", `95.74%` core/DB/app cov, `SAP-win64-portable.zip` `32.26 MB` (`--smoke` pass) | Onboarding verified (0 edits in `Vault`/`Notepad`) + `80 passed` (`QT_QPA_PLATFORM=offscreen`) |
| **V1.1.1** | **`V1.1.1`** | Hoàn thành | **Startup & Core Performance:** Sửa triệt để crash `QLayout` & deadlock `Win32SessionMonitor`, lazy-load dependency (`QSplashScreen`), batch AEAD reuse, preview 1-pass `> 16 KB` nền, explorer `os.scandir`, `app_sap.ico` | `159 passed`, `crypto 100%`, `database 97%`, ZIP `32.06 MB` |
| **V1.1.2** | **`V1.1.2`** | Hoàn thành | **Vault Security Tightening:** Trần chống DoS `KdfParams`, MAC khóa `AeadCipher`, Quick Unlock mặc định tắt, Re-auth `120s` & per-action Master Password re-auth (`4eef549`), cấm lộ plaintext/`Ctrl+C`, HiDPI Splash | `168 passed`, Zero-Bridge & security regression pass |
| **V1.2.0** | **`V1.2.0`** | Hoàn thành | **Vault Security Audit & Productivity Suite:** Khắc phục 6 phát hiện bảo mật Vault, Notepad **Zoom (`50%–250%`)**, **Local Image Paste (`./assets/`)**, Scratchpad **Offline JWT Decoder** & **Text Diff**, **Work Scheduler (`Ctrl+4`)** gắn `.md`, System Tray & HKCU Auto-Start, tài liệu & báo cáo mới | `184 passed`, `crypto 100%`, `database 100%`, ZIP **`32.19 MB`** (`--smoke` pass) |
| **V1.3.0** | **`V1.3.0`** *(Hiện tại)* | Hoàn thành | **Markdown Auto-Formatter, Adaptive Desktop UI, To-do & Date Sorting, Docker & Bilingual Release:** Formatter Markdown giống VS Code (`Shift+Alt+F` + opt-in *Format on Save*), **Nền giấy khi đọc**, Quick Access thu gọn (`show_format_toolbar`), **Khoảng cách dòng (`1.0×–2.0×`)**, nút đổi ngôn ngữ quả địa cầu, **To-do không hẹn giờ & Sắp xếp theo ngày**, bộ chọn ngày/giờ rộng có hover, mở rộng ô nội dung công việc khi chưa có `.md`, bố cục `List / Details` thích ứng, ẩn cài đặt *Mật mã · Sao lưu* khi Vault khóa, hover `QMenu::item:selected`, responsive siêu gọn `280×220 px`, sửa 2 icon Taskbar, **Docker multi-stage (`ci` & `gui`)**, và GitHub Release song ngữ tự động (`docs/releases/v1.3.0.md`) | `ruff`/`mypy`/`pytest`/`--smoke` pass |

---

## 4. Chi Tiết Từng Mốc Triển Khai

### M7 — Khung Nền Tảng Đa Ứng Dụng & Tách Biệt Vòng Đời Vault (`v3.0-alpha`)

* **Mục tiêu:** Dựng xong bộ khung nền tảng `src/sap/platform/` và tách `MainWindow` hiện tại thành `MainShellWindow` + `VaultModule` mà không làm giảm bất kỳ tiêu chuẩn bảo mật hay test nào của M0–M6.
* **Công việc chính:**
  1. Thiết kế `AppModulePort` (`module_id`, `title_key`, `icon_name`, `create_widget()`, `lifecycle hooks`, `command_actions()`, `badge_state()`).
  2. Xây dựng `ModuleRegistry` và `MainShellWindow`:
     * **Activity Rail** bên trái hiển thị nút chuyển giữa các module (`Notepad`, `Vault`), kèm trạng thái khóa/mở của Vault.
     * Header tiện ích hoặc Command Palette (`Ctrl+Shift+P`) cho phép chuyển module, đổi `vi`/`en`, đổi `Dark`/`Light`, mở Settings.
  3. Nâng cấp `SettingsService` (`src/sap/application/settings_service.py`):
     * Hỗ trợ schema v2 phân theo `platform`, `vault`, `notepad`.
     * Tự động migrate không mất dữ liệu từ `settings.json` v1 cũ.
  4. Tạo `VaultModule` adapter bọc `UnlockView`, `MainVaultView` và bộ timer `auto_lock` / `sensitive_reauth` / `clipboard_clear`:
     * Bảo đảm `Vault` giữ nguyên `Win32SessionMonitor` (`Win+L`, Sleep), `Ctrl+L` (trong Vault) và `Ctrl+Alt+L` (toàn Shell), xóa sạch `DEK` qua `ctypes.memset` khi khóa.
     * Idle timer của Vault tách riêng để không bắt buộc khóa/chuyển màn hình ngoài ý muốn khi người dùng chuyển sang làm việc ở module khác — hoặc khóa ngầm `VaultModule` về `UnlockView` ở nền mà **không** chuyển focus khỏi tab đang làm việc ở module khác.
  5. Chuyển các phím tắt của `MainVaultView` sang `WidgetWithChildrenShortcut`.
  6. Nâng cấp `.github/workflows/ci.yml` theo chuẩn [CI_CD.md](CI_CD.md): thêm `permissions: contents: read`, `concurrency`, `QT_QPA_PLATFORM=offscreen`, tách job `static-analysis` và `test-suite` kèm coverage gate `>= 95%`.
* **Tiêu chí hoàn thành (DoD):**
  * Toàn bộ `tests/unit`, `tests/integration`, `tests/security` hiện tại pass **100%** trên cả local và GitHub Actions (`QT_QPA_PLATFORM=offscreen`).
  * Test mới xác minh: khóa Vault (`Ctrl+Alt+L` / `Win+L` / timeout) giữ nguyên widget đang mở ở module giả lập khác; chuyển qua lại giữa các module không làm lộ dữ liệu nhạy cảm hay giữ DEK sai vòng đời.

---

### M8 — Lõi Notepad, Multi-Tab, Atomic Save & Phục Hồi Phiên (`v3.0-beta`)

* **Mục tiêu:** Hoàn thiện nền móng Notepad vững chắc thay thế hoàn toàn tác vụ mở-sửa-lưu file `.txt`/`.md` của Windows Notepad.
* **Công việc chính:**
  1. Dựng cấu trúc 4 tầng cho `src/sap/apps/notepad/`:
     * `core/`: Pure Python `NotepadDocument`, `DocumentMetadata`, `EncodingInfo`, `FindQuery`/`FindMatch`, `DocumentStats` (words, chars, lines, reading time), `DocumentStoragePort`, `SessionStorePort`, `MarkdownRendererPort` (zero Qt/OS imports).
     * `application/`: `DocumentService` (New, Open, Save, Save As, Save All, Close, Reopen Closed Tab), `SessionService` (auto-draft & restore), `FindReplaceService` (plain & regex, replace all).
     * `infrastructure/`: `LocalFileStorageAdapter` (kiểm tra file nhị phân có null-byte, nhận diện `UTF-8`/`UTF-8-BOM`/`UTF-16`/fallback, giữ nguyên `CRLF`/`LF`, ghi atomic `.tmp` + `fsync` + `os.replace`), `JsonSessionStoreAdapter` lưu tại `%LOCALAPPDATA%\SAP\notepad\sessions\`.
     * `presentation/`: `NotepadModule`, `NotepadWorkspaceView`, `TabEditorWidget`, `PlainCodeEditor` (`QPlainTextEdit` + Line Number Gutter + Current Line Highlight + Zoom), `FindReplaceBar`, `StatusBarWidget`.
  2. Hỗ trợ Drag & Drop file `.txt`/`.md` vào cửa sổ, Recent Files, chuyển đổi nhanh `CRLF ↔ LF` và `UTF-8 ↔ UTF-8 BOM` trên Status Bar.
  3. Cập nhật đồng bộ key i18n trong `vi.json` và `en.json` cho toàn bộ menu/nút/thông báo Notepad.
* **Tiêu chí hoàn thành (DoD):**
  * Test bảo toàn encoding (`UTF-8`, `UTF-8-BOM`, `CRLF`, `LF`) và từ chối sửa file nhị phân.
  * Test Atomic Write: mô phỏng lỗi giữa lúc ghi không làm mất/hỏng nội dung file `.txt`/`.md` gốc; không sinh file tạm ở `%TEMP%`.
  * Test Session Restore: sửa tab chưa bấm Save -> đóng app -> khởi động lại vẫn khôi phục nguyên vẹn nội dung draft và danh sách tab.
  * Test xác minh 0 import chéo sang `sap.core.crypto` hay `sap.application.auth_service`.

---

### M9 — Smart Markdown, Split Live Preview, CLI/IPC & Phát Hành `v3.0` (`v3.0`)

* **Mục tiêu:** Biến Notepad thành trình soạn thảo Markdown xuất sắc, đồng thời hoàn thiện tích hợp OS và phát hành gói SAP v3.0 `< 60 MB`.
* **Công việc chính:**
  1. **Smart Markdown Syntax & Editing:**
     * Xây dựng `MarkdownSyntaxHighlighter` đọc màu từ `ThemePalette` (`DARK_PALETTE` / `LIGHT_PALETTE`), tự động cập nhật ngay khi người dùng đổi Dark/Light theme.
     * Cài đặt **Smart List Continuation** (`Enter` nối `- `, `* `, `+ `, `1. `, `- [ ] `, `> `), **Task Toggle (`Ctrl+Enter`)**, **Auto-Pairing & Selection Wrap**, **Move Line (`Alt+Up/Down`)**, **Duplicate Line (`Ctrl+Shift+D`)**.
     * Xây dựng **Markdown Format Toolbar** dùng `FlowLayout` (`H1–H3`, `Bold`, `Italic`, `Strike`, `Code`, `Code Block`, `Quote`, `Lists`, `Task`, `Link`, `Table`) + nút chuyển chế độ `Edit | Split | Preview` (`Ctrl+\`).
  2. **Pure-Qt6 Split Live Preview:**
     * Bổ sung dependency `markdown-it-py` (thuần Python) vào `pyproject.toml`.
     * Cài đặt `MarkdownItRenderer` trong `apps/notepad/infrastructure/` hỗ trợ GFM (Heading, Bold/Italic/Strike, Fenced Code Block, Tables, Task List, Blockquote, HR, Autolink) kèm bộ sanitize HTML và CSS generator theo `ThemePalette`.
     * Xây dựng `MarkdownPreviewPane` (`QTextBrowser` vô hiệu hóa remote network resource fetch, xử lý link an toàn) + Debounce `150 ms` + Background rendering cho file `> 1 MB` + Scroll Sync tương đối.
  3. **CLI & Single-Instance IPC:**
     * Nâng cấp `main.py` hỗ trợ `SAP.exe <file1.md> <file2.txt>` và `--app notepad|vault`.
     * Triển khai `SingleInstanceService` thuần Python (`platform/ipc.py`) đẩy file mới mở vào cửa sổ SAP đang chạy.
  4. **Kiểm định & Đóng gói:**
     * Cập nhật `packaging/pyinstaller.spec` (`hiddenimports` cho `markdown_it`), mở rộng `_run_frozen_smoke_suite()` test tạo/render/save Markdown ở chế độ `--smoke`.
     * Viết bộ `tests/security/test_platform_isolation.py` kiểm chứng tĩnh (AST/import check) và động rằng module Notepad và Vault không chạm nhau.
     * Kích hoạt job `packaging-smoke` trong `.github/workflows/ci.yml` và đồng bộ `ruff format --check .` + `QT_QPA_PLATFORM=offscreen` trong `.github/workflows/release.yml` theo [CI_CD.md](CI_CD.md).
* **Tiêu chí hoàn thành (DoD):**
  * `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src tests packaging/build.py`, `uv run pytest` pass **100%** trên GitHub Actions.
  * Gói nén `dist/SAP-win64-portable.zip` đạt mục tiêu **`< 60 MB`** (dự kiến `< 38 MB`) và `SAP.exe --smoke` pass trên máy Windows sạch lẫn CI runner.

---

### M10 — Không Gian Làm Việc Tài Liệu & Năng Suất Công Việc (`v3.1`)

* **Mục tiêu:** Nâng cấp Notepad từ trình soạn thảo nhiều tab thành không gian quản lý tài liệu công việc hàng ngày (tài liệu dự án, ghi chú kỹ thuật, checklist cá nhân).
* **Công việc chính:**
  1. **Folder Tree Sidebar (`Ctrl+Shift+E`):** Mở thư mục làm việc, cây file lọc `.txt`/`.md` (bỏ qua `.git`, `.venv`, `node_modules`), thao tác tạo mới/đổi tên file/thư mục con.
  2. **Document Outline Panel:** Parser trích xuất cây mục lục `H1–H6` (bỏ qua heading giả bên trong code blocks), nhảy nhanh tới dòng khi click.
  3. **Find in Files (`Ctrl+Shift+F`):** Tìm kiếm đa tệp (Plain/Regex) chạy nền trên `QThreadPool`, có thể hủy giữa chừng khi đổi truy vấn, hiển thị cây kết quả theo file & dòng.
  4. **External File Watcher:** Theo dõi sửa đổi bên ngoài đĩa (`QFileSystemWatcher` + kiểm tra SHA-256) và hiện banner `Reload` / `Keep` không làm mất dữ liệu đang gõ.
  5. **Export Tài liệu:** Xuất HTML tự chứa CSS (Dark/Light) và xuất PDF bằng `PySide6.QtGui.QPdfWriter` + `QTextDocument` (không dùng `QtPdf`/`QtWebEngine`).
* **Tiêu chí hoàn thành (DoD):**
  * Test Find in Files chạy bất đồng bộ không khóa UI trên thư mục >= 500 tệp `.md`/`.txt`.
  * Test File Watcher phát hiện đúng thay đổi bên ngoài cho cả tab sạch và tab đang có chỉnh sửa chưa lưu.
  * Test Export HTML & PDF tạo đầu ra hợp lệ trong khi kích thước bản build vẫn `< 60 MB`.

---

### M11 — Chuẩn Hóa Hệ Sinh Thái Đa Ứng Dụng (`v3.2+`)

* **Mục tiêu:** Biến `platform/` thành bệ phóng ổn định để bổ sung các công cụ công việc cá nhân tiếp theo (ví dụ: *Dev/Work Scratchpad* format JSON/YAML/UUID, *Checklist & Pomodoro*, *Quick Snippets*).
* **Công việc chính:**
  1. Viết hướng dẫn kiến trúc chuẩn "Thêm một Module App mới vào SAP" dựa trên `AppModulePort`.
  2. Chuẩn hóa hộp thoại Settings đa module dạng plugin tabs, cho phép bật/tắt module hiển thị trên Activity Rail.
  3. Tùy chọn trong Settings (opt-in theo yêu cầu người dùng): đăng ký/gỡ bỏ per-user Windows File Association (`.md` / `.txt` "Open with SAP" trong `HKCU\Software\Classes` không cần quyền Admin).
  4. Thiết kế & tích hợp thử nghiệm module công việc thứ 3 (nhẹ, không cần dependency nặng) để kiểm chứng tính mở rộng thực tế của `ModuleRegistry`.
  5. Chuẩn hóa pipeline CI/CD Windows-only trên GitHub Actions (`windows-latest`, `QT_QPA_PLATFORM=offscreen`) theo [CI_CD.md](CI_CD.md); các nền tảng macOS/Linux đặt vào mục **Phát triển thêm**.
* **Tiêu chí hoàn thành (DoD):**
  * Thêm app mẫu thứ 3 vào `src/sap/apps/` không cần sửa bất kỳ dòng code nào của `Vault` hay `Notepad`.
  * Giữ nguyên 100% cổng kiểm định chất lượng CI/CD, bảo mật Vault và ngưỡng đóng gói `< 60 MB`.

---

### Hậu M11 (`V1.1.1`) — Khắc Phục Crash Khởi Động & Tối Ưu Hiệu Năng Cốt Lõi

* **Mục tiêu:** Loại bỏ hoàn toàn hiện tượng mở app phải double-click 2 lần trên Windows 10/11 và tối ưu toàn diện chuỗi khởi động, lõi Vault/SQLite và trình soạn thảo Notepad nhưng vẫn giữ nguyên 100% bất biến bảo mật và tách biệt zero-bridge.
* **Các hạng mục đã hoàn tất & kiểm chứng thực tế:**
  1. **Sửa lỗi gốc P0:**
     * Sửa `FlowLayout` truyền nhầm `self.empty_card` thay vì `actions_wrap` trong `NotepadWorkspaceView`, loại bỏ 100% cảnh báo `QLayout` và lỗi `0xc0000005` trong `Qt6Widgets.dll` lúc khởi tạo Focus Chain.
     * Sửa self-deadlock `2.000 ms` giữa `_lock` và `_ready.wait()` trong `Win32SessionMonitor.start()` (`~10.8 ms` sau sửa).
     * Bổ sung `faulthandler` ghi ra `%LOCALAPPDATA%\SAP\logs\crash.log` và `QSplashScreen` hiển thị phản hồi ngay khi mở app.
  2. **Tối ưu Khởi động & Platform (`~4.9×` nhanh hơn):**
     * Kiểm tra CLI `--check` và Single-Instance IPC trước khi nạp `PySide6`; chuyển lazy-import cho `argon2`, `zxcvbn`, `openpyxl`/`msoffcrypto`, `markdown-it-py` và thuộc tính `sap.platform`; truyền sẵn `AppSettings` đã load cho `build_main_window()`; cập nhật từng nút thay vì lặp lại trên mỗi lần `register_module()`.
     * Đo thực tế: `SAP.exe --check` `~614–662 ms`; Warm `import sap.main` `~523 ms`; Warm `build_main_window` `~1.39s`.
  3. **Tối ưu Vault Core & SQLite:**
     * Tái sử dụng `AeadCipher` (`build_aead_cipher`) theo lô (`decrypt_entry x1000` còn `~14.6 ms`); gom xóa Trash thành 1 transaction (`empty_trash` 50 mục còn `~10.4 ms`); kiểm tra Quick Unlock 1 pass read-only (`~3.6 ms`); cache `_search_index` in-memory tự hủy khi Lock (`search_entries` 1.000 mục còn `~0.70 ms`); chạy Security Audit bất đồng bộ trên `QThreadPool` và `Workbook(write_only=True)` khi Export Excel.
  4. **Tối ưu Notepad & Markdown:**
     * Gộp transformer danh sách + XSS sanitizer thành 1-pass `_SafeQtListHtmlTransformer`, cache CSS `@lru_cache`, hạ ngưỡng preview bất đồng bộ xuống `min(limit, 16 KB)`; chuyển quét thư mục sang `os.scandir` (`~8.5 ms` / 288 tệp) kèm `defer_scan`; thuật toán đánh số Ordered List `O(N)` (`~16 ms` / 2.000 dòng trống); tách `update_cursor`/`update_quick` + debounce stats `180 ms`; gộp lưu khi đóng không trùng lặp giữa `can_close()` và `shutdown()`; Export HTML/PDF tương tác chạy nền.
  5. **Đóng gói & Kiểm định:**
     * Loại thêm plugin `qdirect2d` không dùng: `dist/SAP` đạt `76.75 MB`, `dist/SAP-win64-portable.zip` đạt **`32.06 MB`** (`< 60 MB`), `SAP.exe --smoke` pass sạch, 159/159 test pass với độ phủ `crypto` `100%` và `database` `97%`.

---

### Hậu M11 (`V1.1.2` → `V1.2.0`) — Kiểm Toán Bảo Mật Vault & Nâng Cấp Bộ Công Cụ Công Việc

#### `V1.1.2` — Siết chặt bảo mật Vault & Xác thực theo thao tác (`4eef549`)
* Chặn DoS/hạ chuẩn `KdfParams`, gắn HMAC key-fingerprint vào ngữ cảnh `AeadCipher` tái sử dụng theo lô, kiểm tra DEK 32-byte và ký tự phân tách AAD.
* Mặc định tắt DPAPI Quick Unlock trên mọi máy (`vault.quick_unlock_enabled = false`); rút ngắn cửa sổ re-auth xuống `120s` (áp dụng cả TOTP, Ghi chú, Chỉnh sửa); cấm vĩnh viễn lộ mật khẩu rõ và chặn `Ctrl+C` thủ công (bắt buộc qua nút UI Copy).
* Bổ sung xác thực Master Password theo từng hành động nhạy cảm (*Sửa Mật khẩu/TOTP*, *Chuyển Thùng rác*, *Xóa vĩnh viễn*, *Dọn sạch Thùng rác*) kèm Hoàn tác 10 giây và Khôi phục không cần key.

#### `V1.2.0` — Kiểm toán bảo mật toàn diện & Bộ tính năng công việc mới
1. **Kiểm toán & Gia cố SAP Vault (`AUDIT-01` .. `AUDIT-06`, [SECURITY_AUDIT.md](SECURITY_AUDIT.md)):**
   * Đưa thao tác sao chép từ `GeneratorDialog` qua bộ đếm Smart Auto-Clear `20s` + chặn `Win+V`; dọn `DEK`/mật khẩu ngay khi hủy `CreateVaultDialog` / `RecoveryDialog` / `SettingsDialog`.
   * Hỗ trợ Keyfile 2FA và lọc ký tự điều khiển XML 1.0 trong Export Excel `.xlsx` (giữ nguyên mật khẩu đặc biệt như `=FormulaLookalike#99!`); xoay vòng DEK xóa nguyên tử slot `quick_unlock` trong cùng transaction `replace_all_crypto()` và clone entry copy-before-commit để bảo toàn RAM nếu ghi SQLite thất bại; làm cứng Google Drive query escaping / URL allowlist / `fsync`, mở rộng `SecretRedactionFilter` và kiểm tra cổng/ngưỡng tệp IPC.
2. **SAP Notepad — Phóng to/Thu nhỏ đồng bộ & Dán ảnh cục bộ (`Ctrl+V`):**
   * Đồng bộ zoom `50%–250%` (bước `10%`) giữa Raw Editor, Markdown Preview và Status Bar (`- | 100% | +`), phím tắt `Ctrl+=/-/0`, `Ctrl+Wheel`, lưu bền vững `notepad.zoom_percent` nhưng giữ nguyên chuẩn chữ in khi Export PDF (`16pt / 14pt / 13pt`).
   * Dán ảnh Clipboard (`QImage`) trực tiếp vào tệp `.md` → lưu PNG atomic tại `./assets/img_YYYYMMDD_HHMMSS.png` (hoặc nhắc Save As trước nếu đang ở tab *Untitled*), chèn `![](assets/...)`, hiển thị ngay trên `QTextBrowser` và vẫn chặn `http`/`https`/`data` & traversal `../`.
3. **Dev Scratchpad (`Ctrl+3`) — Offline JWT Decoder & Text Diff:**
   * Tách Header/Payload JSON, đổi `iat`/`exp`/`nbf` sang giờ địa phương, tô cảnh báo đỏ khi hết hạn & vàng khi `alg=none`/thiếu chữ ký.
   * So sánh văn bản Side-by-Side & Unified Diff kèm bộ đếm, `Ignore Whitespace`, `Ignore Case` và lọc XSS.
4. **Windows Work Scheduler & System Tray (`Ctrl+4`):**
   * Module thứ 4 tách biệt Zero-Bridge tại `src/sap/apps/scheduler/`: lập lịch công việc (độ ưu tiên, chu kỳ `Once/Daily/Weekdays/Weekly`, liên kết hoặc tạo mới tệp `.md`), Dashboard KPI, `QSystemTrayIcon` + Reminder Popup (`Mở .md`, `Hoàn thành`, `Hoãn 5/15/30 phút`), tùy chọn thu nhỏ xuống khay hệ thống khi đóng và tự khởi động HKCU Windows (`--minimized`).
5. **Tài liệu & Báo cáo (`README.md`, `SPEC.md`, `SECURITY_AUDIT.md`, `NOTEPAD_SPEC.md`, `ARCHITECTURE.md`):**
   * Chuyển `README.md` thành trang giới thiệu sản phẩm gọn đẹp song ngữ Anh/Việt, tách toàn bộ phân tích kỹ thuật chuyên sâu sang [SPEC.md](SPEC.md) và phát hành báo cáo kiểm toán mới.
