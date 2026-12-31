# SAP — Đặc Tả Nền Tảng Đa Ứng Dụng & Notepad Markdown (`NOTEPAD_SPEC`)

* **Phiên bản tài liệu:** `1.3.0`
* **Phạm vi:** Nền tảng đa ứng dụng SAP (`platform/`) và các ứng dụng công việc tách biệt (**SAP Notepad**, **Dev Scratchpad**, **Work Scheduler**)
* **Trạng thái:** Đã chốt thiết kế & triển khai tới **`V1.3.0`**
* **Liên quan:** [SPEC.md](SPEC.md) (lõi mật mã & bảo mật Vault), [SECURITY_AUDIT.md](SECURITY_AUDIT.md), [ARCHITECTURE.md](ARCHITECTURE.md), [ROADMAP_NOTEPAD.md](ROADMAP_NOTEPAD.md), [CI_CD.md](CI_CD.md)

---

## 1. Tầm Nhìn & Nguyên Tắc Thiết Kế

**SAP** được mở rộng từ một trình quản lý mật khẩu cục bộ thành **nền tảng đa ứng dụng phục vụ công việc hàng ngày (Local-First Work Platform)**, trong đó **Vault** (quản lý mật khẩu) và **Notepad** (soạn thảo văn bản `.txt` & Markdown `.md`) cùng sống trong một hệ sinh thái giao diện thống nhất nhưng **tách biệt tuyệt đối về dữ liệu và vòng đời bảo mật**.

### Bốn nguyên tắc bất biến

1. **Khởi chạy tức thì cho công việc (Zero-Friction Launch):** Mở SAP cho phép làm việc ngay với Notepad mà không yêu cầu mở khóa Vault hay chờ `Argon2id`.
2. **Tách biệt tuyệt đối 100% giữa Notepad và Vault (Strict Zero-Bridge Isolation):** Không có bất kỳ cầu nối dữ liệu, IPC nội bộ, clipboard secret sharing hay chia sẻ khóa `DEK` nào giữa Notepad và Password Vault.
3. **Vượt trội Windows Notepad ở trải nghiệm Markdown:** Tập trung vào tốc độ gõ thô (`QPlainTextEdit`), tô sáng cú pháp thông minh, hỗ trợ viết danh sách/công việc tự động, và xem trước trực tiếp (Split Live Preview) thuần Qt6.
4. **Gọn nhẹ dưới ngưỡng 60 MB:** Tuyệt đối không nhúng `QtWebEngine`, `QtPdf`, `QtQml`, hay `QtQuick` để giữ kích thước gói phát hành portable `< 60 MB`.

---

## 2. Đặc Tả Kiến Trúc Khung Nền Tảng (`platform/`)

### 2.1. Unified App Shell & Activity Rail

* **Một cửa sổ chính (`MainShellWindow`)** dùng chung:
  * Thanh điều hướng dọc bên trái (**Activity Rail**, rộng 56 px khi thu gọn và 208 px khi đủ chỗ hiển thị nhãn ở cửa sổ từ 1200 × 620 px) để chuyển tức thì giữa các module đã đăng ký (**Notepad** `Ctrl+1`, **Vault** `Ctrl+2`, **Dev Scratchpad** `Ctrl+3`, **Work Scheduler** `Ctrl+4`). Hỗ trợ **thu nhỏ cửa sổ siêu gọn (`280×220 px`, nhỏ hơn `350×300 px`)**: khi cửa sổ `< 460×340 px`, Activity Rail tự động ẩn vào nút toggle mảnh bên trái (có thanh cuộn dọc khi chiều cao thấp) để nhường tối đa diện tích cho nội dung.
  * Hệ thống **Theme (`dark.qss` / `light.qss`, `ThemePalette`)**, **Đa ngôn ngữ (`vi` / `en`)**, **System Tray** (thu nhỏ khi đóng & thông báo nhắc việc Windows), hiệu ứng hover đồng bộ cho toàn bộ menu thả xuống (`QMenu::item:selected`), và **Settings UI** phân chia theo tab/nhóm (`Platform & Lock`, `Crypto & Backup`, `Notepad`). Trong tab **`Crypto & Backup`**, khi Vault đang khóa hoặc chưa đăng nhập thì toàn bộ phần cài đặt bên trong (thuật toán, đổi Master Password, sao lưu, Keyfile 2FA) được ẩn hoàn toàn và chỉ hiển thị banner thông báo kèm nút mở khóa.
  * **Bố cục desktop:** Vault và Work Scheduler hiển thị từng vùng dưới 900 px. Chọn Danh sách để quay lại mà không đặt lại lựa chọn. Từ 900 đến 1199 px, dùng nút Chi tiết để ẩn hoặc hiện khung bên phải. Từ 1200 px, các vùng hiển thị cùng nhau. Scratchpad chuyển thanh công cụ lên trên và xếp các ô nhập, kết quả theo chiều dọc khi vùng làm việc hẹp hơn 830 px.
  * **Biểu tượng trạng thái module trên Activity Rail:** Icon `Vault` hiển thị huy hiệu khóa/mở (🔒 / 🔓); icon `Scheduler` hiển thị số công việc quá hạn để người dùng nhận biết ngay khi làm việc ở tab khác.
* **Module khởi động:** Cấu hình trong `settings.json` mục `platform.startup_module`: `"last_used"` (mặc định), `"notepad"`, `"vault"`, hoặc `"scheduler"`. Khi mở bằng tham số file (`SAP.exe note.md`), Shell luôn ưu tiên mở thẳng vào `Notepad`. Hỗ trợ cờ `--minimized` (dành cho tùy chọn **Khởi động cùng Windows** HKCU `Run` không cần Admin) để chạy nền ở System Tray.

### 2.2. Command Palette (`Ctrl + Shift + P`)

* Hộp thoại lệnh nhanh dùng chung toàn nền tảng (fuzzy search theo tên lệnh + hiển thị phím tắt):
  * Lệnh cấp Shell: chuyển module (`Switch to Notepad`, `Switch to Vault`), đổi Dark/Light theme, đổi ngôn ngữ `VI`/`EN`, mở Settings.
  * Lệnh theo ngữ cảnh module đang mở (do từng `AppModulePort` cung cấp động): ví dụ `Notepad: Toggle Split Preview`, `Notepad: Open Folder`, `Vault: Lock Vault Now`.

### 2.3. Tích hợp Hệ Điều Hành & Single-Instance IPC

* **Tham số dòng lệnh (CLI):**
  * `SAP.exe` — mở cửa sổ chính theo `startup_module`.
  * `SAP.exe --app <notepad|vault|scratchpad|scheduler>` — mở trực tiếp module chỉ định.
  * `SAP.exe --minimized` — khởi động ẩn xuống System Tray (vẫn chạy polling nhắc việc Work Scheduler).
  * `SAP.exe <file1> [file2 ...]` — mở một hoặc nhiều tệp `.txt`/`.md` trong module Notepad.
  * Giữ nguyên `--check` và `--smoke` cho kiểm thử tự động và CI.
  * Tiến trình đóng gói PyInstaller (`SAP.exe`, `sys.frozen`) **không** gọi `SetCurrentProcessExplicitAppUserModelID`, để Windows tự nhóm shortcut `SAP.exe` ghim trên Taskbar với cửa sổ đang chạy (chỉ gán AUMID khi chạy dev bằng `python.exe`), kết hợp cờ `Qt.WindowType.SplashScreen` cho màn hình khởi động để triệt tiêu lỗi hiện 2 icon trên Taskbar.
* **Single-Instance IPC (Zero `QtNetwork` bloat):**
  * Sử dụng cơ chế IPC nhẹ thuần Python/Win32 (Named Pipe `\\.\pipe\SAP-IPC-<user>` hoặc loopback TCP socket trên `127.0.0.1` với token xác thực ngẫu nhiên lưu trong `%LOCALAPPDATA%\SAP\run\ipc.json`) để giữ `PySide6.QtNetwork` tiếp tục nằm trong danh sách loại trừ của PyInstaller.
  * Khi người dùng mở thêm tệp `.txt`/`.md` từ Windows Explorer hoặc terminal lúc SAP đang chạy, tiến trình mới chuyển danh sách đường dẫn sang tiến trình hiện hữu rồi thoát; tiến trình đang chạy đưa cửa sổ lên trước, chuyển sang module Notepad và mở các tệp vào tab mới **mà không làm gián đoạn hoặc khóa nhầm Vault đang hoạt động**.

### 2.4. Mở rộng `settings.json` (Backward-Compatible Schema v2)

`settings.json` vẫn chỉ lưu cấu hình **non-sensitive**, giữ tương thích hoàn toàn với file `settings.json` v1 của Password Manager:

```json
{
  "schema_version": 2,
  "language": "vi",
  "theme": "dark",
  "platform": {
    "startup_module": "last_used",
    "last_active_module": "notepad",
    "single_instance": true,
    "minimize_to_tray_on_close": false,
    "enabled_modules": ["notepad", "vault", "scratchpad", "scheduler"]
  },
  "vault": {
    "recent_vaults": [],
    "auto_lock_minutes": 5,
    "clipboard_clear_seconds": 20,
    "lock_on_minimize": false
  },
  "notepad": {
    "font_family": "Consolas",
    "font_size": 11,
    "zoom_percent": 100,
    "tab_size": 4,
    "word_wrap": true,
    "show_line_numbers": true,
    "auto_pair": true,
    "show_format_toolbar": true,
    "line_spacing": 1.6,
    "format_on_save": false,
    "default_view_mode": "split",
    "restore_session": true,
    "auto_save": true,
    "auto_save_interval_seconds": 4,
    "large_file_preview_limit_bytes": 1048576,
    "recent_files": [],
    "recent_folders": []
  }
}
```

> [!NOTE]
> Khi đọc file `settings.json` v1 (không có `schema_version` và các khóa Vault nằm ở top-level), `SettingsService` tự động ánh xạ sang cấu trúc mới và bảo toàn toàn bộ giá trị Vault của người dùng.

---

## 3. Ranh Giới Tách Biệt & Mô Hình Bảo Mật (Isolation Contract)

| Tiêu chí | `Vault` (Password Manager) | `Notepad` (`apps/notepad`) |
| :--- | :--- | :--- |
| **Định dạng dữ liệu** | `.vault` (SQLite Blind Storage mã hóa AEAD + DEK/KEK) | Tệp văn bản thuần `.txt`, `.md` trên ổ đĩa người dùng |
| **Chế độ mở** | Bắt buộc xác thực Master Password (+ Keyfile 2FA nếu bật) / Recovery Key | Mở trực tiếp ngay lập tức, không yêu cầu mật khẩu |
| **Khóa khi Auto-Lock / `Win+L` / Sleep** | Xóa UI table, hủy entry cache, wipe `DEK` bằng `ctypes.memset`, checkpoint SQLite | **Không bị xóa/đóng**, giữ nguyên toàn bộ tab, nội dung đang gõ và draft cục bộ |
| **Truy cập chéo dữ liệu** | Cấm import `sap.apps.notepad` | Cấm tuyệt đối import `sap.apps.vault`, `sap.application`, `sap.core.crypto`, `auth_service`, `entry_service`, `session_state`, `win32_clipboard` |
| **Thư mục dữ liệu cục bộ** | `%LOCALAPPDATA%\SAP\vaults\` | `%LOCALAPPDATA%\SAP\notepad\sessions\` (chỉ lưu draft/session của Notepad) |
| **Chính sách Clipboard** | Chặn `Win+V`, Smart Auto-Clear 20s bằng SHA-256 | Dùng clipboard văn bản chuẩn của Qt (`Ctrl+C`/`X`/`V`) để copy/dán tài liệu công việc tự nhiên |

### Rủi ro bảo mật riêng của Notepad & Biện pháp kiểm soát

1. **Chặn XSS & Rò rỉ mạng trong Markdown Preview (Offline-First):**
   * File `.md` tải từ Internet có thể chứa thẻ HTML nhúng `<script>`, `<iframe ...>`, hoặc ảnh ngoài `<img src="https://tracking.example/pixel.png">` gây rò IP hoặc thực thi script.
   * Bắt buộc tắt/lọc HTML nguy hiểm (hoặc escape raw HTML không an toàn khi cấu hình mặc định), chặn tải mọi tài nguyên mạng từ xa trong `QTextBrowser.loadResource()` (chỉ cho phép đọc ảnh cục bộ nằm trong thư mục hợp lệ nếu bật tùy chọn local assets).
   * Đặt `QTextBrowser.setOpenLinks(False)` và xử lý `anchorClicked`: chỉ mở liên kết qua `QDesktopServices.openUrl()` khi scheme thuộc `http`/`https` sau kiểm tra an toàn, hoặc mở tệp `.md`/`.txt` cục bộ liên kết tương đối vào tab mới của Notepad.
2. **Bảo vệ dữ liệu không mất khi ghi đĩa (Atomic Save):**
   * Mọi thao tác lưu tệp `.txt`/`.md` ghi ra file tạm `.tmp` trong **chính thư mục chứa file đích**, thực hiện `flush()` + `os.fsync()`, sau đó `os.replace()` để chống hỏng file nếu mất điện hoặc crash giữa chừng. Tuyệt đối không ghi qua `%TEMP%`.
3. **Bảo vệ chống mở nhầm tệp nhị phân:**
   * Khi mở tệp bằng `Open...` hoặc CLI, kiểm tra mẫu byte đầu (phát hiện null-byte `\x00` ngoài các encoding hợp lệ như UTF-16 BOM) để cảnh báo và từ chối sửa tệp nhị phân (`.exe`, `.vault`, `.png`, `.zip`), tránh làm hỏng cấu trúc file.

---

## 4. Đặc Tả Chức Năng Notepad — Pha 1 (Core Notepad)

### 4.1. Quản lý Multi-Tab, Tệp `.txt`/`.md` & Phiên làm việc

* **Loại tệp hỗ trợ mặc định:** `.txt`, `.md` (kèm nhận diện `.markdown`, `.mdown`; cho phép chọn bộ lọc *All Text Files* để mở tệp cấu hình `.json`, `.yaml`, `.csv`, `.log` dưới dạng plain text nếu muốn).
* **Multi-Tab:**
  * Mở tab mới (`Ctrl+N` / `Ctrl+T`), mở tệp (`Ctrl+O`), đóng tab (`Ctrl+W`), mở lại tab vừa đóng (`Ctrl+Shift+T`), chuyển tab (`Ctrl+Tab` / `Ctrl+Shift+Tab`).
  * Hiển thị trạng thái chưa lưu bằng dấu chấm `•` trên tiêu đề tab; nếu đóng tab có thay đổi chưa lưu khi tắt chế độ giữ draft hoặc khi người dùng chủ động đóng tab, hỏi xác nhận `Save / Discard / Cancel`.
  * Kéo thả (`Drag & Drop`) một hoặc nhiều tệp từ Windows Explorer vào vùng editor để mở tab mới; hỗ trợ kéo sắp xếp thứ tự tab.
* **Encoding & Line Ending:**
  * Tự động phát hiện `UTF-8`, `UTF-8 with BOM`, `UTF-16 LE/BE`, fallback an toàn (`cp1252` / `latin-1` có thông báo encoding ở Status Bar).
  * Nhận diện và giữ nguyên line ending gốc của file (`CRLF \r\n` hoặc `LF \n`); mặc định tạo file mới dùng `LF` hoặc `CRLF` theo cấu hình Windows, cho phép click trên Status Bar để chuyển đổi qua lại.
* **Session Restore & Crash-Safe Drafts:**
  * Tự động lưu trạng thái phiên làm việc (danh sách tab, đường dẫn gốc, vị trí con trỏ, nội dung các tab nháp `Untitled` hoặc bản chỉnh sửa chưa bấm `Ctrl+S`) vào `%LOCALAPPDATA%\SAP\notepad\sessions\` bằng debounce (ví dụ 3 giây sau khi ngừng gõ).
  * Khi khởi động lại SAP, khôi phục toàn bộ các tab đang mở như Windows 11 Notepad.

### 4.2. Smart Raw Editor (`QPlainTextEdit` nâng cao)

* **Tô sáng cú pháp Markdown (`MarkdownSyntaxHighlighter`):**
  * Chỉ kích hoạt tô sáng cú pháp Markdown cho tệp `.md` (hoặc tab mới chọn chế độ Markdown); tệp `.txt` hiển thị plain text sạch sẽ (vẫn giữ line numbers, highlight dòng hiện tại và URL clickable/highlight nhẹ nếu bật).
  * Bảng màu đồng bộ hoàn toàn với `DARK_PALETTE` / `LIGHT_PALETTE` trong [tokens.py](../src/sap/presentation/themes/tokens.py), phân biệt rõ:
    * `# H1` – `###### H6` (cỡ/độ đậm phân cấp + màu nhấn).
    * `**Bold**`, `*Italic*`, `~~Strikethrough~~`.
    * `` `Inline code` `` và khối mã ```` ```lang ... ``` ```` (nền phân biệt nhẹ cho fenced code block).
    * `> Blockquote`, `---` Horizontal Rule, `| Table | Header |`.
    * `[Link text](url)` và `![Alt](img)`, `- [ ]` / `- [x]` Task list checkbox.
* **Gutter & Hỗ trợ gõ nhanh:**
  * Cột số dòng (Line Numbers) co giãn theo số chữ số, tô sáng dòng con trỏ đang đứng.
  * **Khác → Nền giấy khi đọc:** Bật riêng cho từng tab Markdown để xem trước với nền kem và chữ Georgia. Nếu đang ở chế độ soạn, thao tác này mở bản xem trước. Tắt tùy chọn để trở về màu giao diện hiện tại. Tùy chọn không sửa nội dung, không ghi vào tệp hay đổi kiểu xuất PDF.
  * **Thoát danh sách bằng Enter:** Chọn danh sách gạch đầu dòng hoặc đánh số trên dòng trống để bắt đầu. Sau khi nhập nội dung dòng 1, Enter lần đầu tạo mục trên dòng 2, lần hai xóa dấu mục rỗng và giữ con trỏ trên dòng 2, lần ba chuyển đến dòng 3.
  * **Smart List Continuation & Auto-Renumbering (`Enter`, `Tab`/`Shift+Tab`):** Tự động nối tiền tố `- `, `* `, `+ `, `> `, `- [ ] `, hoặc `1. ` → `2. ` ở dòng mới; khi nhấn `Enter` giữa danh sách đánh số, thoát dòng trống giữa danh sách hoặc thụt/giảm lề (`Tab`/`Shift+Tab`), tự động đánh lại số thứ tự cùng cấp một cách nhất quán (bỏ qua bên trong khối mã fenced).
  * **Code Block đa dòng thông minh:** Nhấn nút **Code Block** tạo khối ```` ```\n\n\n``` ```` đa dòng sạch sẽ (hoặc bọc vùng chọn đa dòng / tháo fence khi con trỏ đã ở trong block); nhấn `Enter` bên trong Code Block giữ nguyên thụt lề code và không kích hoạt tiền tố Markdown (`- `, `> `, `1.`); nhấn `Ctrl+Enter` bên trong Code Block để thoát xuống dưới block.
  * **Auto-Pairing & Selection Wrap:** Tự động đóng cặp `**`, `*`, `` ` ``, `[ ]`, `( )`, `" "` khi gõ; nếu đang bôi đen đoạn text rồi bấm cặp ký tự hoặc nhấn phím tắt (`Ctrl+B`, `Ctrl+I`, `` Ctrl+` ``), tự động bọc đoạn text thay vì xóa mất.
  * **Phối hợp lớp Markdown không chồng chéo:** Tầng phân tích thuần Python phân tách độc lập `indent + quote + heading/list/task` để phối hợp `List`, `Quote`, `Task`, `Tab`, `Shift+Tab`, `Link`, `Table` không bị chồng tiền tố; highlighter bảo vệ `` `inline code` `` và URL link khỏi xung đột in nghiêng/gạch chéo.
  * **Task List Toggle (`Ctrl+Enter`):** Đảo nhanh `- [ ]` ↔ `- [x]` ngay tại dòng con trỏ (ngoài Code Block).
  * **Thao tác dòng năng suất:** Di chuyển dòng/khối lên xuống (`Alt+Up` / `Alt+Down`), nhân bản dòng (`Ctrl+Shift+D`), thụt/giảm lề cả khối (`Tab` / `Shift+Tab` khi bôi đen nhiều dòng).
* **Phóng to / Thu nhỏ đồng bộ (`50%–250%`, bước `10%`, `V1.2.0`):**
  * Điều khiển qua `Ctrl + =` / `Ctrl + +` / `Ctrl + Shift + =`, `Ctrl + -`, `Ctrl + 0`, `Ctrl + Wheel` (trên **cả** Raw Editor lẫn Markdown Preview), Command Palette hoặc cụm nút **`- | 100% | +`** trên Status Bar.
  * Áp dụng đồng bộ sang toàn bộ tab đang mở và tab mở mới; phóng to đồng thời cỡ chữ Raw Editor và cỡ chữ + độ rộng bảng/ảnh trên Markdown Preview (nhưng **không** ảnh hưởng kích thước chữ in cố định `16pt/14pt/13pt` khi Export PDF); tự động lưu debounce vào `notepad.zoom_percent` trong `settings.json`.
* **Dán ảnh chụp màn hình cục bộ vào Markdown (`Ctrl + V`, `V1.2.0`):**
  * Khi Clipboard chứa `QImage` và tab hiện tại là tệp Markdown (`.md`/`.markdown`/`.mdown`), Notepad lưu ảnh PNG atomic (`tmp` + `fsync` + `os.replace`) vào thư mục tương đối **`./assets/img_YYYYMMDD_HHMMSS.png`** cạnh tệp `.md` (tự đánh hậu tố `_1`, `_2` nếu trùng tên) và chèn cú pháp `![](assets/...)`.
  * Nếu tab `.md` đang ở trạng thái *Untitled* (chưa lưu ra đĩa), SAP nhắc hộp thoại **Save As** trước để xác định thư mục gốc; nếu người dùng bấm Hủy thì hủy thao tác dán gọn gàng, không sinh tệp rác.
  * Ảnh trong `./assets/` hiển thị trực tiếp và tự co giãn theo khung `QTextBrowser` (lẫn Export PDF nội bộ), đồng thời **giữ nguyên 100% lớp khiên chặn tải tài nguyên mạng `http`/`https`/`ftp`/`data` và path traversal `../`** trên `MarkdownPreviewPane.loadResource()`. Tab `.txt` thuần túy bỏ qua dữ liệu ảnh.
* **Tự căn chỉnh Markdown giống VS Code (`Shift+Alt+F`, `notepad.format_on_save`):**
  * Formatter thuần Python tại `src/sap/apps/notepad/core/markdown_formatter.py` (không phụ thuộc Qt/OS) kích hoạt qua phím tắt `Shift+Alt+F`, nút **Căn chỉnh** trên Quick Access Toolbar, menu **Khác**, Command Palette hoặc tùy chọn **Tự căn chỉnh khi lưu thủ công** (*Cài đặt → Notepad*, mặc định tắt; không chạy khi auto-save nền).
  * Tự động căn thẳng cột bảng GFM (hỗ trợ `\|` escaped và `` `|` `` trong inline code, giữ nguyên căn lề trái/giữa/phải), chuẩn hóa tiêu đề ATX (`# H1`), danh sách (`*`/`+` → `-`, `[X]` → `[x]`, đánh số tuần tự), trích dẫn `> `, đường kẻ ngang `---`, dòng trống quanh block và xóa khoảng trắng thừa cuối dòng (giữ nguyên hard-break 2 dấu cách). Bảo toàn 100% fenced code block và YAML frontmatter; hỗ trợ hoàn tác `Ctrl+Z` 1 bước.
* **Format Toolbar thu gọn & Tùy chỉnh khoảng cách dòng (`notepad.show_format_toolbar`, `notepad.line_spacing`):**
  * Sử dụng `FlowLayout` tự xuống dòng gọn trên màn hình nhỏ: `H1/H2/H3`, `Bold`, `Italic`, `Strike`, `Code`, `Code Block`, `Quote`, `Bullet`, `Numbered`, `Task`, `Link`, `Table`, bộ chọn **Khoảng cách dòng (`1.0×` – `2.0×`, bước `0.2`, mặc định `1.6×`)** áp dụng đồng bộ cho cả Raw Editor (`QTextBlockFormat` không làm bẩn trạng thái `dirty` hay xóa Undo stack) lẫn Markdown Live Preview (giữ nguyên `1.55` khi xuất PDF), kèm nút thu gọn (`chevron_up`) đồng bộ với nút **`Aa`** trên Header và tự lưu vào `settings.json`.
  * Toàn bộ menu thả xuống (**Khác**, **Gần đây**, **Encoding**) có hiệu ứng hover nổi bật (`QMenu::item:selected`) trên cả giao diện Dark và Light.
  * Khi thu nhỏ cửa sổ xuống dưới `350×300 px` (tối thiểu `280×220 px`), Notepad tự động ẩn thanh đường dẫn/Status Bar phụ, thu gọn nút Header thành icon-only (đưa `Mở tệp`, `Tìm`, `Chế độ xem` vào menu **Khác**), ẩn cột số dòng (`< 340 px`) và tạm gộp `Split` → `Edit` để hiển thị trọn vẹn đoạn văn bản ngắn; khi phóng rộng lại, toàn bộ bố cục tự khôi phục.

### 4.3. Split Live Preview thuần Qt6 (Không dùng `QtWebEngine`)

* **Chế độ hiển thị (`Ctrl+\`):**
  * `Edit`: 100% không gian cho Raw Editor.
  * `Split`: Raw Editor bên trái + Live Preview (`QTextBrowser`) bên phải thông qua `QSplitter` có thể kéo chỉnh tỷ lệ.
  * `Preview`: 100% không gian đọc tài liệu đã render.
* **Parser GFM & Render CSS:**
  * Dùng parser Markdown chuẩn CommonMark/GFM thuần Python (`markdown-it-py` khởi tạo lười lần đầu + extension bảng, strikethrough) chuyển Markdown → bộ biến đổi HTML một lượt (`_SafeQtListHtmlTransformer` vừa dựng list/Task Card vừa lọc whitelist XSS) → CSS nội tuyến cache qua `@lru_cache` theo `ThemePalette` (`dark` / `light`), hỗ trợ hiển thị đẹp:
    * Tiêu đề có đường gạch chân/khoảng cách thoáng.
    * Bảng GFM (`<table>`) có viền và nền xen kẽ dễ đọc.
    * Code block & inline code dùng font monospace + nền `bg_elevated`.
    * Blockquote có thanh nhấn trái `accent` + nền dịu.
    * Danh sách dấu chấm / đánh số đặt khoảng cách giữa ký hiệu và chữ ~`1,27 cm` (`48px`), thụt lề đoạn văn `\t` kiểu Word được giữ nguyên trong preview.
    * Task list (`[ ]` / `[x]`) hiển thị dạng **Task Card** hiện đại (loại bỏ dấu chấm đầu dòng, viền trái nhấn màu trạng thái, ô checkbox căn giữa và gạch ngang chữ khi hoàn thành).
  * **Hiệu năng & Đồng bộ cuộn:**
  * Debounce cập nhật preview `150 ms` sau lần gõ cuối; đối với tài liệu vượt ngưỡng `min(large_file_preview_limit_bytes, 16 KB)` (cấu hình trần tối đa tại `large_file_preview_limit_bytes`), tự động đẩy render sang `QThreadPool` theo generation counter để không bao giờ block GUI thread (`50 KB` chỉ `~307 ms` trong worker).
  * Đồng bộ vị trí cuộn theo tỷ lệ phần trăm giữa khung Editor và khung Preview (có nút bật/tắt Sync Scroll); lưu giữ bộ lọc đường dẫn, chỉ tính lại `DocumentStats` theo debounce `180 ms` khi gõ, và cập nhật cursor trực tiếp `update_cursor` (`O(1)`) khi di chuyển con trỏ.

### 4.4. Find & Replace và Status Bar

* **Find & Replace Bar (`Ctrl+F` / `Ctrl+H`):**
  * Thanh tìm kiếm gắn gọn ở đầu/cuối editor (không mở modal che khuất văn bản).
  * Hỗ trợ: Match Case (`Aa`), Whole Word (`\b`), **Regular Expression (`.*`)** kèm báo lỗi cú pháp regex nhẹ nhàng nếu biểu thức chưa hợp lệ, điều hướng `Enter` / `Shift+Enter` (`F3` / `Shift+F3`), hiển thị `idx / total`, `Replace` và `Replace All` trong 1 thao tác Undo.
* **Status Bar:** `Ln X, Col Y` | `Words` | `Chars` | `~Read time` | `- | 100% | +` (Zoom) | `Auto-Save` | `Saved / Modified` | `Encoding` | `EOL (CRLF/LF)`.

---

## 5. Đặc Tả Năng Suất & Các Ứng Dụng Công Việc Mở Rộng (`M10` – `V1.2.0`)

### 5.1. Work Workspace trong Notepad (`M10`)

1. **File Explorer & Folder Tree Sidebar (Có thể ẩn/hiện qua `Ctrl+B` phụ hoặc `Ctrl+Shift+E`):**
   * Quét thư mục workspace bằng `os.scandir` (`~8.5 ms` cho ~300 node, nhanh hơn ~31× so với `Path.iterdir`) và hoãn quét (`defer_scan`) lúc khởi động nếu đang mở tab Ghi chú; mở thư mục làm việc (`Open Folder...`), dán nhanh đường dẫn thư mục, định vị thư mục của ghi chú đang mở, hoặc quay lên 1 cấp thư mục (`Up`, `Alt+Up`); nhấn đúp vào thư mục để đi sâu vào thư mục đó như Windows Explorer.
   * Hiển thị toàn bộ tệp (loại trừ `.git`, `.venv`, `node_modules`, `__pycache__`): nhấp để mở tệp `.txt`/`.md` trong tab Notepad, hoặc **nhấn đúp / Enter vào tệp khác định dạng** (ảnh, PDF, Office...) để mở bằng ứng dụng mặc định trên Windows.
   * Cho phép tạo tệp mới (`.md`/`.txt`), tạo thư mục con, **đổi tên nhanh bằng phím `F2`** (tự động đồng bộ đường dẫn/tiêu đề tab đang mở), hoặc **xóa (`Delete`) vào Thùng rác Windows** có hộp thoại xác nhận.
2. **Document Outline (Mục lục `H1–H6`):**
   * Trích xuất danh sách heading từ Markdown (bỏ qua `#` nằm bên trong fenced code blocks ```` ``` ````!).
   * Nhấp vào một heading để cuộn tức thì tới dòng tương ứng trên cả Editor và Preview.
3. **Find in Files (`Ctrl+Shift+F`):**
   * Quét toàn bộ `.txt`/`.md` trong thư mục workspace đang mở bằng `WorkerRunnable` trên `QThreadPool`.
   * Khi đổi thư mục, sửa hoặc xóa từ khóa, đổi chế độ regex hoặc phân biệt hoa thường, SAP hủy truy vấn cũ và xóa kết quả. Kết quả cũ đã nằm trong hàng đợi Qt cũng bị bỏ qua.
   * Nhấp kết quả để mở tệp và nhảy tới đúng dòng/cột.
4. **External File Watcher:**
   * Theo dõi thay đổi từ tiến trình ngoài (`git pull`, trình biên tập khác) cho các tab đã gắn đường dẫn đĩa; khi nội dung đĩa đổi khác hash lần đọc/lưu cuối, hiển thị thanh thông báo không chặn (non-blocking info bar) cho phép **Reload from Disk** hoặc **Keep Current Buffer**.
5. **Export HTML & PDF (Zero `QtWebEngine`/`QtPdf`):**
   * **Export `.html`:** Xuất bản HTML tự chứa (embedded CSS theo Dark hoặc Light theme tùy chọn); thao tác từ menu/Command Palette chạy nền trên `QThreadPool`.
   * **Export `.pdf`:** Worker `QThreadPool` render trước tài liệu HTML theo light palette, sau đó `PySide6.QtGui.QPdfWriter` + `QTextDocument` (có sẵn trong `PySide6-Essentials`) xuất PDF sạch đẹp chuẩn cỡ chữ (`H1 = 16pt`, `H2–H6 = 14pt`, chữ thường `13pt`, hỗ trợ nhúng ảnh cục bộ cùng thư mục nhưng chặn URL mạng/traversal) và ghi atomic kèm thông báo nổi `FloatingToast` có nút mở thư mục đích.

### 5.2. Dev Scratchpad (`apps/scratchpad/`, nâng cấp `V1.2.0`)

Module tiện ích lập trình viên 100% offline gồm 3 tab độc lập:

1. **Quick Transforms:** Format/Minify JSON, Base64 UTF-8 Encode/Decode, URL Encode/Decode, UUID v4, Unix Timestamp converter, SHA-256 / SHA-512, đảo chiều Output → Input.
2. **Offline JWT Decoder:** Dán token JWT (hỗ trợ cả tiền tố `Bearer `) để tách trực tiếp **Header** & **Payload** (định dạng JSON, UTF-8), quy đổi tự động **`iat` / `exp` / `nbf`** sang **giờ địa phương kèm UTC offset**, gắn **banner đỏ** báo ngay khi token đã hết hạn và cảnh báo vàng với `alg=none` hoặc token không có chữ ký. Không verify chữ ký qua mạng, không lưu log.
3. **Text Diff:** So sánh trực quan **Side-by-Side** hoặc **Unified Diff** giữa hai văn bản, tô màu dòng thêm/xóa/thay đổi, thống kê số dòng thay đổi, tùy chọn `Ignore Whitespace`, `Ignore Case` và làm sạch HTML chống XSS khi render lên `QTextBrowser`.

### 5.3. Windows Work Scheduler & System Tray (`apps/scheduler/`, `V1.2.0`)

Module quản lý hẹn giờ công việc cục bộ, tách biệt **Zero-Bridge 100%** với Password Vault:

* **Lưu trữ độc lập:** Tệp JSON `%LOCALAPPDATA%\SAP\scheduler\tasks.json` ghi atomic (`.tmp` + `fsync` + `os.replace`).
* **Cần làm (To-do)** cho phép lưu việc chỉ với tiêu đề. Tạo việc từ bộ lọc này sẽ chọn sẵn chế độ không hẹn giờ. Việc chưa đặt lịch có `due_at` là chuỗi rỗng, được tính vào tổng đang hoạt động và không có chu kỳ lặp, thông báo hay hoãn nhắc. Đánh dấu hoàn thành sẽ chuyển việc sang nhóm Đã hoàn thành.
* **Đặt lịch** bằng cách bỏ chọn Cần làm khi tạo hoặc sửa việc. Chọn ngày từ lịch hoặc nhập trực tiếp, chọn hoặc nhập giờ (00–23) và phút (00–59) trên các ô chọn rộng rãi có hiệu ứng hover rõ ràng. Khi bỏ lịch, hệ thống xóa trạng thái hoãn và lần nhắc trước.
* **Lược đồ công việc (`ScheduledTask`):** Tiêu đề, ghi chú mô tả việc cần làm, mốc thời gian địa phương tùy chọn (`due_at`), mức ưu tiên (`Thấp / Trung bình / Cao`), chu kỳ lặp (`Một lần / Hàng ngày / Ngày làm việc T2–T6 / Hàng tuần`), và **đường dẫn tệp `.md` liên kết** (chọn từ đĩa, chọn nhanh từ các tab `.md` đang mở trong Notepad, hoặc tạo mới `.md` theo mẫu có sẵn).
* **Sắp xếp theo ngày (`TaskSortOrder`):** Hỗ trợ chọn nhanh **Mặc định (Trạng thái)**, **Ngày: Cũ → Mới** (`date_asc`) và **Ngày: Mới → Cũ** (`date_desc`). Việc có hẹn giờ sắp xếp theo mốc nhắc; việc Cần làm không hẹn giờ sắp xếp theo `created_at` (dự phòng `updated_at`).
* **Dashboard & Badge:** Phân nhóm *Tất cả / Cần làm / Hôm nay / Sắp tới / Quá hạn / Đã hoàn thành*, thẻ KPI đếm nhanh, tìm kiếm theo từ khóa, khung mô tả tự động mở rộng chiều cao khi chưa gắn file `.md`, khung **xem trước nội dung `.md`** ngay tại Dashboard khi có tệp liên kết và nút **Mở tệp `.md`** để chuyển sang `NotepadModule` và mở đúng tệp đó.
* **Nhắc việc nền & System Tray:** `QTimer` (chu kỳ `5s`, chỉ đánh thức `poll_due_tasks()` phát tín hiệu duy nhất 1 lần cho mỗi lần đến hạn) kích hoạt thông báo **Windows System Tray (`QSystemTrayIcon`)** và **Reminder Popup** không chặn (hiện ghi chú, xem trước `.md`, nút `Mở .md`, `Hoàn thành`, `Hoãn 5 / 15 / 30 phút`). Hỗ trợ tùy chọn *Thu nhỏ về khay hệ thống khi đóng* và *Khởi động cùng Windows* qua HKCU `Run` (`--minimized`).

---

## 6. Bảng Phím Tắt Chuẩn Hóa (Scoped Shortcuts)

Để tránh xung đột giữa `Vault` và `Notepad` (ví dụ `Ctrl+F`, `Ctrl+N`, `Ctrl+C`, `Ctrl+L`), toàn bộ phím tắt cấp module bắt buộc dùng `Qt.ShortcutContext.WidgetWithChildrenShortcut`:

| Phạm vi | Phím tắt | Chức năng |
| :--- | :--- | :--- |
| **Shell (Toàn cục)** | `F1` | Mở **Hướng dẫn sử dụng** trong ứng dụng |
| **Shell (Toàn cục)** | `Ctrl + Shift + P` | Mở **Command Palette** |
| **Shell (Toàn cục)** | `Ctrl + 1` / `2` / `3` / `4` | Chuyển nhanh sang `Notepad` / `Vault` / `Dev Scratchpad` / `Work Scheduler` |
| **Shell (Toàn cục)** | `Ctrl + Alt + L` | Khóa khẩn cấp **Vault** từ bất kỳ màn hình nào |
| **Shell (Toàn cục)** | `Ctrl + ,` | Mở Cài đặt (`Appearance · Lock` / `Crypto · Backup` / `Notepad`) |
| **Notepad** | `Ctrl + N` / `Ctrl + T` | Tạo tab ghi chú mới |
| **Notepad** | `Ctrl + O` | Mở tệp `.txt` / `.md` |
| **Notepad** | `Ctrl + S` / `Ctrl + Shift + S` | Lưu / Lưu thành tệp khác |
| **Notepad** | `Ctrl + W` / `Ctrl + Shift + T` | Đóng tab / Mở lại tab vừa đóng |
| **Notepad** | `Ctrl + Tab` / `Ctrl + Shift + Tab` | Chuyển giữa các tab ghi chú đang mở |
| **Notepad** | `Tab` / `Shift + Tab` | Thụt lề kiểu Word (`~1,27 cm`) / Giảm lề |
| **Notepad** | `Ctrl + =` (`+`) / `Ctrl + -` / `Ctrl + 0` / `Ctrl + Wheel` | Phóng to / Thu nhỏ / Đặt lại `100%` đồng bộ (`50%–250%`) |
| **Notepad** | `Ctrl + V` *(ảnh Clipboard)* | Lưu ảnh PNG vào `./assets/img_YYYYMMDD_HHMMSS.png` & chèn `![](assets/...)` |
| **Notepad** | `Ctrl + F` / `Ctrl + H` | Tìm kiếm / Tìm & Thay thế (Regex) |
| **Notepad** | `Ctrl + \` | Chuyển vòng chế độ `Edit -> Split -> Preview` |
| **Notepad** | `Shift + Alt + F` | Tự căn chỉnh tài liệu Markdown giống VS Code (`Ctrl+Z` 1 bước) |
| **Notepad** | `Ctrl + B` / `Ctrl + I` / `` Ctrl + ` `` / `Ctrl + K` | Bôi đậm / In nghiêng / Inline Code / Chèn Link |
| **Notepad** | `Ctrl + Enter` | Đảo trạng thái Task List (`- [ ]` ↔ `- [x]`) hoặc thoát khỏi Code Block |
| **Notepad (Sidebar)** | `F2` / `Delete` / `Alt + Up` | Đổi tên trực tiếp / Xóa vào Thùng rác / Quay lên 1 cấp thư mục |
| **Notepad** | `Alt + Up` / `Alt + Down` | Di chuyển dòng lên / xuống |
| **Notepad (Pha 2)** | `Ctrl + Shift + E` / `Ctrl + Shift + F` | Bật tắt Folder Sidebar / Tìm xuyên thư mục |
| **Vault (khi focus)** | `Ctrl + F`, `Ctrl + N`, `Ctrl + L`, nút **UI Copy** | Tìm kiếm / Thêm mới / Khóa Vault; sao chép qua nút UI Copy chống `Win+V` & auto-clear (`Ctrl+C` thủ công bị chặn) |

---

## 7. Ngân Sách Đóng Gói & Kiểm Định (`< 60 MB` & CI/CD)

* **Thư viện bổ sung dự kiến:** `markdown-it-py` (thuần Python, MIT, ~250 KB; hoặc thêm `mdit-py-plugins` nếu cần plugin mở rộng nhẹ). Không thêm thư viện native C/C++ hay GPLv3.
* **Module Qt loại trừ giữ nguyên:** Tiếp tục giữ `QtWebEngine*`, `QtQuick*`, `QtQml*`, `QtMultimedia*`, `Qt3D*`, `QtPdf*`, `QtSql`, `QtNetwork` và DLL `qdirect2d` trong `excludes` / bộ lọc binary của [pyinstaller.spec](../packaging/pyinstaller.spec).
* **Mục tiêu kích thước:** `dist/SAP-win64-portable.zip` hiện đạt **`~32.06 MB`** (`dist/SAP` giải nén **`~76.75 MB`**) dù đã tích hợp đầy đủ nền tảng Shell + Notepad + Dev Scratchpad — thấp hơn rất nhiều so với trần `< 60 MB`.
* **Kiểm thử tự động trên GitHub Actions:** Mọi PR và push nhánh chính phải pass đầy đủ pipeline 3 tầng (`static-analysis`, `test-suite` với `QT_QPA_PLATFORM=offscreen` + test Zero-Bridge AST + coverage gate, và `packaging-smoke` chạy `packaging/build.py` `--smoke`) theo tiêu chuẩn tại [CI_CD.md](CI_CD.md).


<a id="recovery"></a>
## Xử lý xung đột và phục hồi

- Notepad đối chiếu hash trên đĩa trước khi lưu vào đường dẫn cũ, kể cả khi bộ theo dõi tệp chưa thông báo. Tab có xung đột được bỏ qua khi tự lưu. Tải lại để dùng bản trên đĩa, giữ bản đang sửa để cho phép lưu tiếp hoặc lưu thành tệp khác để giữ cả hai. Nếu tệp biến mất hoặc không đọc được, hãy dùng Lưu thành ở đường dẫn khác. Việc kiểm tra hash không khóa các ứng dụng khác.
- Khi đóng, SAP thử lưu từng tab. Nếu bật khôi phục phiên, bản nháp chưa đặt tên được giữ trong snapshot. Nếu tắt, SAP ghi nháp vào thư mục autosave. Lỗi lưu hoặc xung đột chưa xử lý sẽ chặn thoát và giữ nội dung trong trình soạn thảo.
- Scheduler chỉ coi tệp không tồn tại là kho mới. Lỗi đọc, JSON sai, phiên bản không hỗ trợ, thiếu trường bắt buộc hoặc ID trùng sẽ tạm dừng nhắc việc và vô hiệu hóa chỉnh sửa. Sao lưu tệp gốc, kiểm tra quyền đọc và phục hồi bản hợp lệ trước khi khởi động lại SAP.
- Khi tạo, sửa, xóa, hoàn thành, hoãn hoặc đánh dấu đã nhắc, Scheduler chỉ cập nhật RAM sau khi ghi thành công. Nếu ghi thất bại, kiểm tra quyền ghi và dung lượng rồi thực hiện lại thao tác. Nếu ghi trạng thái đã nhắc thất bại, Scheduler thử lại ở lần kiểm tra tiếp theo. Nếu thao tác Hoàn thành hoặc Hoãn thất bại, cửa sổ nhắc việc vẫn mở và hiển thị lỗi để người dùng thử lại tại chỗ.
