# SAP — Đặc Tả Nền Tảng Đa Ứng Dụng & Notepad Markdown (`NOTEPAD_SPEC`)

* **Phiên bản tài liệu:** `1.0.0`
* **Phạm vi:** Nền tảng đa ứng dụng SAP (`platform/`) và phân hệ **SAP Notepad** (`apps/notepad/`)
* **Trạng thái:** Đã chốt thiết kế qua phỏng vấn yêu cầu (`/grill-me`)
* **Liên quan:** [SPEC.md](SPEC.md) (lõi mật mã & bảo mật Vault), [ARCHITECTURE.md](ARCHITECTURE.md), [ROADMAP_NOTEPAD.md](ROADMAP_NOTEPAD.md), [CI_CD.md](CI_CD.md)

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
  * Thanh điều hướng dọc bên trái (**Activity Rail**, rộng ~48–56 px) để chuyển tức thì giữa các module đã đăng ký (`Notepad`, `Vault`, và các ứng dụng công việc mở rộng sau này).
  * Hệ thống **Theme (`dark.qss` / `light.qss`, `ThemePalette`)**, **Đa ngôn ngữ (`vi` / `en`)**, và **Settings UI** phân chia theo tab/nhóm (`Platform`, `Notepad`, `Vault`).
  * **Biểu tượng trạng thái module trên Activity Rail:** Icon `Vault` hiển thị huy hiệu khóa/mở (🔒 / 🔓) giúp người dùng nhận biết trạng thái két mật khẩu mà không cần rời tab Notepad.
* **Module khởi động:** Cấu hình trong `settings.json` mục `platform.startup_module`: `"last_used"` (mặc định), `"notepad"`, hoặc `"vault"`. Khi mở bằng tham số file (`SAP.exe note.md`), Shell luôn ưu tiên mở thẳng vào `Notepad`.

### 2.2. Command Palette (`Ctrl + Shift + P`)

* Hộp thoại lệnh nhanh dùng chung toàn nền tảng (fuzzy search theo tên lệnh + hiển thị phím tắt):
  * Lệnh cấp Shell: chuyển module (`Switch to Notepad`, `Switch to Vault`), đổi Dark/Light theme, đổi ngôn ngữ `VI`/`EN`, mở Settings.
  * Lệnh theo ngữ cảnh module đang mở (do từng `AppModulePort` cung cấp động): ví dụ `Notepad: Toggle Split Preview`, `Notepad: Open Folder`, `Vault: Lock Vault Now`.

### 2.3. Tích hợp Hệ Điều Hành & Single-Instance IPC

* **Tham số dòng lệnh (CLI):**
  * `SAP.exe` — mở cửa sổ chính theo `startup_module`.
  * `SAP.exe --app <notepad|vault>` — mở trực tiếp module chỉ định.
  * `SAP.exe <file1> [file2 ...]` — mở một hoặc nhiều tệp `.txt`/`.md` trong module Notepad.
  * Giữ nguyên `--check` và `--smoke` cho kiểm thử tự động và CI.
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
    "single_instance": true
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
    "tab_size": 4,
    "word_wrap": true,
    "show_line_numbers": true,
    "auto_pair": true,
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
| **Chế độ mở** | Bắt buộc xác thực Master Password / Recovery / DPAPI Quick Unlock | Mở trực tiếp ngay lập tức, không yêu cầu mật khẩu |
| **Khóa khi Auto-Lock / `Win+L` / Sleep** | Xóa UI table, hủy entry cache, wipe `DEK` bằng `ctypes.memset`, checkpoint SQLite | **Không bị xóa/đóng**, giữ nguyên toàn bộ tab, nội dung đang gõ và draft cục bộ |
| **Truy cập chéo dữ liệu** | Cấm import `sap.apps.notepad` | Cấm tuyệt đối import `sap.core.crypto`, `auth_service`, `entry_service`, `session_state`, `win32_clipboard` |
| **Thư mục dữ liệu cục bộ** | `%LOCALAPPDATA%\SAP\vaults\`, `quick_unlock\` | `%LOCALAPPDATA%\SAP\notepad\sessions\` (chỉ lưu draft/session của Notepad) |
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
  * **Smart List Continuation & Auto-Renumbering (`Enter`, `Tab`/`Shift+Tab`):** Tự động nối tiền tố `- `, `* `, `+ `, `> `, `- [ ] `, hoặc `1. ` → `2. ` ở dòng mới; khi nhấn `Enter` giữa danh sách đánh số, thoát dòng trống giữa danh sách hoặc thụt/giảm lề (`Tab`/`Shift+Tab`), tự động đánh lại số thứ tự cùng cấp một cách nhất quán (bỏ qua bên trong khối mã fenced).
  * **Code Block đa dòng thông minh:** Nhấn nút **Code Block** tạo khối ```` ```\n\n\n``` ```` đa dòng sạch sẽ (hoặc bọc vùng chọn đa dòng / tháo fence khi con trỏ đã ở trong block); nhấn `Enter` bên trong Code Block giữ nguyên thụt lề code và không kích hoạt tiền tố Markdown (`- `, `> `, `1.`); nhấn `Ctrl+Enter` bên trong Code Block để thoát xuống dưới block.
  * **Auto-Pairing & Selection Wrap:** Tự động đóng cặp `**`, `*`, `` ` ``, `[ ]`, `( )`, `" "` khi gõ; nếu đang bôi đen đoạn text rồi bấm cặp ký tự hoặc nhấn phím tắt (`Ctrl+B`, `Ctrl+I`, `` Ctrl+` ``), tự động bọc đoạn text thay vì xóa mất.
  * **Phối hợp lớp Markdown không chồng chéo:** Tầng phân tích thuần Python phân tách độc lập `indent + quote + heading/list/task` để phối hợp `List`, `Quote`, `Task`, `Tab`, `Shift+Tab`, `Link`, `Table` không bị chồng tiền tố; highlighter bảo vệ `` `inline code` `` và URL link khỏi xung đột in nghiêng/gạch chéo.
  * **Task List Toggle (`Ctrl+Enter`):** Đảo nhanh `- [ ]` ↔ `- [x]` ngay tại dòng con trỏ (ngoài Code Block).
  * **Thao tác dòng năng suất:** Di chuyển dòng/khối lên xuống (`Alt+Up` / `Alt+Down`), nhân bản dòng (`Ctrl+Shift+D`), thụt/giảm lề cả khối (`Tab` / `Shift+Tab` khi bôi đen nhiều dòng), thu phóng cỡ chữ (`Ctrl++` / `Ctrl+-` / `Ctrl+0` / `Ctrl+Wheel`).
* **Format Toolbar gọn nhẹ:**
  * Sử dụng `FlowLayout` giống thanh công cụ hiện tại của SAP để tự xuống dòng gọn trên màn hình nhỏ: `H1/H2/H3`, `Bold`, `Italic`, `Strike`, `Code`, `Code Block`, `Quote`, `Bullet`, `Numbered`, `Task`, `Link`, `Table`, kèm bộ chuyển chế độ `Edit | Split | Preview`.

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
  * Debounce cập nhật preview `150 ms` sau lần gõ cuối; đối với tài liệu vượt ngưỡng `min(large_file_preview_limit_bytes, 16 KB)`, tự động đẩy render sang `QThreadPool` theo generation counter để không bao giờ block GUI thread (`50 KB` chỉ `~307 ms` trong worker).
  * Đồng bộ vị trí cuộn theo tỷ lệ phần trăm giữa khung Editor và khung Preview (có nút bật/tắt Sync Scroll); lưu giữ bộ lọc đường dẫn, chỉ tính lại `DocumentStats` theo debounce `180 ms` khi gõ, và cập nhật cursor trực tiếp `update_cursor` (`O(1)`) khi di chuyển con trỏ.

### 4.4. Find & Replace và Status Bar

* **Find & Replace Bar (`Ctrl+F` / `Ctrl+H`):**
  * Thanh tìm kiếm gắn gọn ở đầu/cuối editor (không mở modal che khuất văn bản).
  * Hỗ trợ: Match Case (`Aa`), Whole Word (`\b`), **Regular Expression (`.*`)** kèm báo lỗi cú pháp regex nhẹ nhàng nếu biểu thức chưa hợp lệ, điều hướng `Enter` / `Shift+Enter` (`F3` / `Shift+F3`), hiển thị `idx / total`, `Replace` và `Replace All` trong 1 thao tác Undo.
* **Status Bar:** `Ln X, Col Y` | `Words` | `Chars` | `~Read time` | `Encoding` | `EOL (CRLF/LF)` | `Indent (Spaces: 4)` | `Saved / Modified`.

---

## 5. Đặc Tả Mở Rộng Năng Suất Công Việc — Pha 2 (Work Workspace)

1. **File Explorer & Folder Tree Sidebar (Có thể ẩn/hiện qua `Ctrl+B` phụ hoặc `Ctrl+Shift+E`):**
   * Quét thư mục workspace bằng `os.scandir` (`~8.5 ms` cho ~300 node, nhanh hơn ~31× so với `Path.iterdir`) và hoãn quét (`defer_scan`) lúc khởi động nếu đang mở tab Ghi chú; mở thư mục làm việc (`Open Folder...`), dán nhanh đường dẫn thư mục, định vị thư mục của ghi chú đang mở, hoặc quay lên 1 cấp thư mục (`Up`, `Alt+Up`); nhấn đúp vào thư mục để đi sâu vào thư mục đó như Windows Explorer.
   * Hiển thị toàn bộ tệp (loại trừ `.git`, `.venv`, `node_modules`, `__pycache__`): nhấp để mở tệp `.txt`/`.md` trong tab Notepad, hoặc **nhấn đúp / Enter vào tệp khác định dạng** (ảnh, PDF, Office...) để mở bằng ứng dụng mặc định trên Windows.
   * Cho phép tạo tệp mới (`.md`/`.txt`), tạo thư mục con, **đổi tên nhanh bằng phím `F2`** (tự động đồng bộ đường dẫn/tiêu đề tab đang mở), hoặc **xóa (`Delete`) vào Thùng rác Windows** có hộp thoại xác nhận.
2. **Document Outline (Mục lục `H1–H6`):**
   * Trích xuất danh sách heading từ Markdown (bỏ qua `#` nằm bên trong fenced code blocks ```` ``` ````!).
   * Nhấp vào một heading để cuộn tức thì tới dòng tương ứng trên cả Editor và Preview.
3. **Find in Files (`Ctrl+Shift+F`):**
   * Quét toàn bộ `.txt`/`.md` trong thư mục workspace đang mở bằng `WorkerRunnable` trên `QThreadPool` (hỗ trợ hủy tìm kiếm khi người dùng đổi từ khóa).
   * Nhấp kết quả để mở tệp và nhảy tới đúng dòng/cột.
4. **External File Watcher:**
   * Theo dõi thay đổi từ tiến trình ngoài (`git pull`, trình biên tập khác) cho các tab đã gắn đường dẫn đĩa; khi nội dung đĩa đổi khác hash lần đọc/lưu cuối, hiển thị thanh thông báo không chặn (non-blocking info bar) cho phép **Reload from Disk** hoặc **Keep Current Buffer**.
5. **Export HTML & PDF (Zero `QtWebEngine`/`QtPdf`):**
   * **Export `.html`:** Xuất bản HTML tự chứa (embedded CSS theo Dark hoặc Light theme tùy chọn); thao tác từ menu/Command Palette chạy nền trên `QThreadPool`.
   * **Export `.pdf`:** Worker `QThreadPool` render trước tài liệu HTML theo light palette, sau đó `PySide6.QtGui.QPdfWriter` + `QTextDocument` (có sẵn trong `PySide6-Essentials`) xuất PDF sạch đẹp chuẩn cỡ chữ (`H1 = 16pt`, `H2–H6 = 14pt`, chữ thường `13pt`) và ghi atomic kèm thông báo nổi `FloatingToast` có nút mở thư mục đích.

---

## 6. Bảng Phím Tắt Chuẩn Hóa (Scoped Shortcuts)

Để tránh xung đột giữa `Vault` và `Notepad` (ví dụ `Ctrl+F`, `Ctrl+N`, `Ctrl+C`, `Ctrl+L`), toàn bộ phím tắt cấp module bắt buộc dùng `Qt.ShortcutContext.WidgetWithChildrenShortcut`:

| Phạm vi | Phím tắt | Chức năng |
| :--- | :--- | :--- |
| **Shell (Toàn cục)** | `F1` | Mở **Hướng dẫn sử dụng** trong ứng dụng |
| **Shell (Toàn cục)** | `Ctrl + Shift + P` | Mở **Command Palette** |
| **Shell (Toàn cục)** | `Ctrl + 1` / `Ctrl + 2` | Chuyển nhanh sang `Notepad` / `Vault` |
| **Shell (Toàn cục)** | `Ctrl + Alt + L` | Khóa khẩn cấp **Vault** từ bất kỳ màn hình nào |
| **Shell (Toàn cục)** | `Ctrl + ,` | Mở Cài đặt (`Platform` / `Notepad` / `Vault`) |
| **Notepad** | `Ctrl + N` / `Ctrl + T` | Tạo tab ghi chú mới |
| **Notepad** | `Ctrl + O` | Mở tệp `.txt` / `.md` |
| **Notepad** | `Ctrl + S` / `Ctrl + Shift + S` | Lưu / Lưu thành tệp khác |
| **Notepad** | `Ctrl + W` / `Ctrl + Shift + T` | Đóng tab / Mở lại tab vừa đóng |
| **Notepad** | `Ctrl + Tab` / `Ctrl + Shift + Tab` | Chuyển giữa các tab ghi chú đang mở |
| **Notepad** | `Tab` / `Shift + Tab` | Thụt lề kiểu Word (`~1,27 cm`) / Giảm lề |
| **Notepad** | `Ctrl + F` / `Ctrl + H` | Tìm kiếm / Tìm & Thay thế (Regex) |
| **Notepad** | `Ctrl + \` | Chuyển vòng chế độ `Edit -> Split -> Preview` |
| **Notepad** | `Ctrl + B` / `Ctrl + I` / `` Ctrl + ` `` / `Ctrl + K` | Bôi đậm / In nghiêng / Inline Code / Chèn Link |
| **Notepad** | `Ctrl + Enter` | Đảo trạng thái Task List (`- [ ]` ↔ `- [x]`) hoặc thoát khỏi Code Block |
| **Notepad (Sidebar)** | `F2` / `Delete` / `Alt + Up` | Đổi tên trực tiếp / Xóa vào Thùng rác / Quay lên 1 cấp thư mục |
| **Notepad** | `Alt + Up` / `Alt + Down` | Di chuyển dòng lên / xuống |
| **Notepad (Pha 2)** | `Ctrl + Shift + E` / `Ctrl + Shift + F` | Bật tắt Folder Sidebar / Tìm xuyên thư mục |
| **Vault (khi focus)** | `Ctrl + F`, `Ctrl + N`, `Ctrl + C`, `Ctrl + Shift + C`, `Ctrl + L` | Giữ nguyên 100% hành vi hiện hành trong `MainVaultView` |

---

## 7. Ngân Sách Đóng Gói & Kiểm Định (`< 60 MB` & CI/CD)

* **Thư viện bổ sung dự kiến:** `markdown-it-py` (thuần Python, MIT, ~250 KB; hoặc thêm `mdit-py-plugins` nếu cần plugin mở rộng nhẹ). Không thêm thư viện native C/C++ hay GPLv3.
* **Module Qt loại trừ giữ nguyên:** Tiếp tục giữ `QtWebEngine*`, `QtQuick*`, `QtQml*`, `QtMultimedia*`, `Qt3D*`, `QtPdf*`, `QtSql`, `QtNetwork` và DLL `qdirect2d` trong `excludes` / bộ lọc binary của [pyinstaller.spec](../packaging/pyinstaller.spec).
* **Mục tiêu kích thước:** `dist/SAP-win64-portable.zip` hiện đạt **`~32.06 MB`** (`dist/SAP` giải nén **`~76.75 MB`**) dù đã tích hợp đầy đủ nền tảng Shell + Notepad + Dev Scratchpad — thấp hơn rất nhiều so với trần `< 60 MB`.
* **Kiểm thử tự động trên GitHub Actions:** Mọi PR và push nhánh chính phải pass đầy đủ pipeline 3 tầng (`static-analysis`, `test-suite` với `QT_QPA_PLATFORM=offscreen` + test Zero-Bridge AST + coverage gate, và `packaging-smoke` chạy `packaging/build.py` `--smoke`) theo tiêu chuẩn tại [CI_CD.md](CI_CD.md).
