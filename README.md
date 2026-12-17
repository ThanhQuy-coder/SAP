<p align="center">
  <img src="src/sap/assets/icons/app_sap.ico" alt="SAP Logo" width="72" height="72" />
</p>

<h1 align="center">SAP — Nền Tảng Đa Ứng Dụng Cục Bộ Cho Công Việc</h1>

<p align="center">
  <strong>Phiên bản hiện tại: V1.1.2 • Windows 10/11 (x64) • Local-First • Vault &amp; Notepad • Gọn nhẹ (&lt; 60 MB)</strong>
</p>

**SAP** là **nền tảng đa ứng dụng cục bộ phục vụ công việc cá nhân** chuyên biệt cho **Windows 10/11** *(hỗ trợ macOS/Linux đặt ở lộ trình phát triển thêm)*:

1. **SAP Vault (Từ V1.0):** Kho lưu trữ, tìm kiếm, sinh mới và sao chép mật khẩu ngoại tuyến chuẩn mật mã hiện đại với tệp `.vault` tự chứa.
2. **SAP Notepad &amp; Dev Scratchpad (Từ V1.1 — Nâng cấp tại V1.1.1):** Trình soạn thảo `.txt` &amp; **Markdown** thông minh vượt trội Windows Notepad (Multi-Tab, Sidebar File Explorer đầy đủ `F2`/`Delete`/`Alt+Up`/mở tệp ngoài, Word-like `Tab`, Task Cards, tự đánh số Numbered List, Code Block đa dòng, Tự động lưu `3–5s` &amp; lưu âm thầm khi đóng, Split Live Preview thuần Qt6, Export HTML/PDF kèm thông báo nổi) và tiện ích offline **Dev Scratchpad** — **tách biệt tuyệt đối 100%** khỏi dữ liệu mật khẩu nhưng dùng chung Shell, Dark/Light Theme, i18n `vi`/`en`, Hướng dẫn sử dụng (`F1`) và Command Palette.

<p align="center">
  <a href="#lich-su-phien-ban">Lịch sử phiên bản (V1.1.2)</a> •
  <a href="#lo-trinh-notepad">Nền tảng &amp; Notepad</a> •
  <a href="#giao-dien">Giao diện thực tế</a> •
  <a href="#tinh-nang">Tính năng nổi bật</a> •
  <a href="#huong-dan-notepad">Hướng dẫn Notepad &amp; Scratchpad</a> •
  <a href="#huong-dan-su-dung">Hướng dẫn Vault</a> •
  <a href="#phim-tat">Phím tắt &amp; Dữ liệu</a> •
  <a href="#kien-truc">Kiến trúc</a> •
  <a href="#lap-trinh-vien">Dành cho lập trình viên</a>
</p>

---

<a id="lich-su-phien-ban"></a>

## Lịch sử phiên bản (`V1.1.2` • `V1.1.1` • `V1.1` • `V1.0`)

| Phiên bản | Trạng thái | Điểm nổi bật |
| :--- | :--- | :--- |
| **`V1.1.2`** | **Hiện tại** *(12/2026)* | Siết chặt an ninh phân hệ **SAP Vault** &amp; chuẩn hóa phiên bản mở ứng dụng: kiểm toán và gia cố lõi `core/crypto` (chặn DoS qua trần `KdfParams`, ràng buộc key MAC cho `AeadCipher`, kiểm tra `DEK` 32-byte và ký tự phân tách AAD, chặn hạ chuẩn KDF slot mới); **tắt mặc định Windows DPAPI Quick Unlock trên máy** (`quick_unlock_enabled = false`, bật cần cảnh báo + xác thực Master Password, tự thu hồi slot &amp; tệp `.dpapi` khi khôi phục Recovery Key / xoay vòng DEK); **giảm cửa sổ Re-auth xuống 2 phút (`120s`)** đồng thời che cả **TOTP**, **Ghi chú bảo mật** và khóa màn hình **Chỉnh sửa** khi chưa re-auth; **cấm hiển thị lại mật khẩu đã lưu** ở mọi phiên và **chặn bôi đen / `Ctrl+C` thủ công**, bắt buộc dùng các nút **UI Copy** (bổ sung **Copy Ghi chú**) đi qua Win32 Clipboard chống `Win+V` &amp; Auto-Clear `20s`; nâng cấp màn hình Splash HiDPI hiển thị đúng **`SAP v1.1.2`** kèm Windows PE Version Info. |
| **`V1.1.1`** | Đã phát hành | Hoàn thiện trải nghiệm **SAP Notepad**, sửa triệt để lỗi khởi động &amp; tối ưu hiệu năng cốt lõi thuần **Windows 10/11**: khắc phục dứt điểm crash khởi động do xung đột `QLayout` trên `empty_card` và sửa deadlock `2.000 ms` trong `Win32SessionMonitor`; lazy-load các dependency nặng (`PySide6`, `argon2`, `zxcvbn`, `openpyxl`/`msoffcrypto`, `markdown-it-py`) cùng `QSplashScreen` khởi động nhanh (`SAP.exe --check` `~0,62s`, Warm Window `~1,39s`); tái sử dụng ngữ cảnh AEAD, probe Quick Unlock read-only 1 pass, cache chỉ mục tìm kiếm in-memory &amp; xóa batch trong 1 transaction SQLite, chạy **Security Audit** bất đồng bộ trên `QThreadPool`; nâng cấp **Markdown Preview** 1-pass an toàn XSS (`&gt; 16 KB` render nền), duyệt thư mục bằng `os.scandir` (`~8,5 ms`), đánh số lại Ordered List `O(N)` và nâng cấp **File Explorer**, **Task Cards**, **Word `Tab`**, **Tự lưu `3–5s`**, **Floating Toast**, **`F1` Help**, **PDF (`16pt / 14pt / 13pt`)**, icon **`app_sap.ico`** 6 kích thước (`~32.06 MB` ZIP). |
| **`V1.1`** | Đã phát hành | Mở rộng từ trình quản lý mật khẩu sang **Nền tảng đa ứng dụng cục bộ**: `MainShellWindow`, Activity Rail (`Ctrl+1/2/3`), Command Palette (`Ctrl+Shift+P`), Single-Instance IPC, **SAP Notepad** (Multi-Tab, Syntax Highlighting Dark/Light, Split Live Preview thuần Qt6, Find &amp; Replace Regex, Heading Outline, Find in Files, File Watcher, Export HTML/PDF), **Dev Scratchpad** offline và tích hợp *"Open with SAP Notepad"* trong Windows Explorer (HKCU). |
| **`V1.0`** | Khởi tạo ứng dụng | Phiên bản nền tảng đầu tiên của **SAP Vault**: mã hóa **Envelope (`DEK`/`KEK`)** với `Argon2id` + `AES-256-GCM` / `ChaCha20-Poly1305`, SQLite Blind Storage, **Recovery Key 32 ký tự**, Multi-Vault, phân loại tùy chỉnh, bộ sinh mật khẩu + `zxcvbn`, TOTP 2FA, Security Audit, Backup `.vault` &amp; Export `.xlsx` trong RAM, Google Drive Sync, Keyfile 2FA, bảo vệ Clipboard chống `Win+V` &amp; Smart Auto-Clear `20s`, tự khóa `Win+L`/Sleep và **Windows DPAPI Quick Unlock** (re-auth 5 phút). |

---

<a id="lo-trinh-notepad"></a>

## Nền tảng Đa Ứng Dụng & SAP Notepad (`V1.1` → `V1.1.1`)

* **Tách biệt tuyệt đối nhưng chung một hệ sinh thái:** Mở SAP cho phép dùng **Notepad** và **Dev Scratchpad** ngay lập tức không cần nhập Master Password; khi **Vault** tự khóa (`Win+L`, idle `5` phút, `Ctrl+L`, `Ctrl+Alt+L`), dữ liệu RAM `DEK` bị xóa sạch trong phân hệ Vault nhưng toàn bộ tab `.txt`/`.md` và draft đang soạn bên Notepad vẫn giữ nguyên an toàn.
* **Viết Markdown vượt trội Windows Notepad:**
  * Mở & lưu chuẩn `.txt` / `.md` (tương thích Git, VS Code, Explorer; bảo toàn `UTF-8`/`CRLF`/`LF`; ghi file atomic).
  * Multi-Tab + tự động lưu `3–5s` + lưu âm thầm khi đóng ứng dụng + Drag & Drop + Find/Replace Regex.
  * Hỗ trợ phím **`Tab` kiểu Word** (`~1,27 cm`), tự đánh lại số **Numbered List** giữa danh sách và khi đổi thụt lề, **Code Block đa dòng** thông minh (`Enter` giữ thụt lề / `Ctrl+Enter` thoát), phối hợp mượt mà `List` / `Quote` / `Task` / `Tab` / `Link` / `Table`, thanh định dạng nhanh với icon `currentColor` sắc nét cho Dark/Light.
  * **Split Live Preview (`Edit | Split | Preview`)** thuần Qt6 (`< 60 MB`, không dùng `QtWebEngine`) hiển thị **Task Cards** hiện đại, bảng GFM, thụt lề Word và ngăn chặn XSS/tài nguyên mạng từ xa.
  * **Sidebar File Explorer & Export:** Duyệt cây thư mục đầy đủ như Windows Explorer thu gọn (`Alt+Up` quay lên 1 cấp, `F2` đổi tên đồng bộ tab đang mở, `Delete` vào Thùng rác, nhấp đúp mở tệp ngoài bằng app mặc định), Heading Outline (`H1–H6`), Find in Files đa luồng, File Watcher, Location Bar định vị/mở Explorer và Export **HTML / PDF (`16pt / 14pt / 13pt`)** kèm thông báo nổi **Floating Toast**.
* **Tiện ích lập trình & Mở rộng nền tảng:** Tích hợp **Dev Scratchpad** (`JSON`, `Base64`, `URL Encode/Decode`, `UUID v4`, `Unix Timestamp`, `SHA-256/512` offline), hộp thoại hướng dẫn sử dụng tích hợp (`F1`), tùy chọn chuột phải **Mở bằng SAP Notepad** (HKCU không cần quyền Admin) và hướng dẫn mở rộng nền tảng tại [docs/EXTENDING_SAP.md](docs/EXTENDING_SAP.md).
* **Xem đặc tả & lộ trình chi tiết:** [Lộ trình Platform & Notepad (docs/ROADMAP_NOTEPAD.md)](docs/ROADMAP_NOTEPAD.md) • [Đặc tả Notepad (docs/NOTEPAD_SPEC.md)](docs/NOTEPAD_SPEC.md) • [Hướng dẫn mở rộng App (docs/EXTENDING_SAP.md)](docs/EXTENDING_SAP.md).

---

<a id="giao-dien"></a>

## Giao diện ứng dụng thực tế

| Màn hình mở khóa Multi-Vault (Dark) | Quản lý tài khoản & TOTP (Dark) |
| :---: | :---: |
| ![Màn hình mở khóa SAP](docs/images/sap-unlock.png) | ![Giao diện chính SAP Dark Mode](docs/images/sap-vault-dark.png) |

<details>
<summary>Xem thêm giao diện Light Mode</summary>

![Giao diện chính SAP Light Mode](docs/images/sap-vault-light.png)

</details>

---

<a id="tinh-nang"></a>

## Tính năng nổi bật

### 1. Trải nghiệm quản lý mật khẩu hàng ngày
* **Quản lý nhiều Vault độc lập (Multi-Vault):** Dễ dàng tạo, mở hoặc chuyển đổi giữa các kho mật khẩu riêng (ví dụ: *Cá nhân*, *Công việc*) dưới dạng tệp `.vault` gọn nhẹ, dễ sao chép mang theo.
* **Tìm kiếm tức thì & Phân loại tùy chỉnh (Custom Categories):** Gõ `ngan hang` vẫn tìm thấy ngay `Ngân hàng ACB`; bên cạnh 5 phân loại dựng sẵn (*Web, Ngân hàng, Game, Công việc, Ghi chú bảo mật*), bạn có thể tự thêm không giới hạn **phân loại tùy chỉnh** riêng (ví dụ: *Ví điện tử*, *Cloud Server*, *Mạng xã hội*) được mã hóa hoàn toàn trong `.vault`.
* **Bộ sinh mật khẩu & đánh giá độ mạnh thông minh:** Tạo mật khẩu ngẫu nhiên mạnh hoặc cụm từ **Passphrase** dễ nhớ (`4–10` từ), đi kèm phân tích độ mạnh `zxcvbn` cảnh báo ngày sinh, phím liền kề (`qwerty`) và gợi ý cải thiện rõ ràng.
* **Tích hợp sẵn mã xác thực 2FA (TOTP):** Lưu secret 2FA cho từng tài khoản và hiển thị mã OTP 6 số kèm thời gian đếm ngược ngay trong khung chi tiết.
* **Kiểm tra sức khỏe mật khẩu (Security Audit):** Quét toàn bộ Vault để phát hiện mật khẩu yếu, mật khẩu dùng chung giữa nhiều dịch vụ hoặc đã quá `365` ngày chưa đổi.
* **Giao diện hiện đại & song ngữ trực tiếp:** Hỗ trợ **Dark / Light Mode** và chuyển đổi tức thì **Tiếng Việt / English**; mọi tác vụ mã hóa nặng chạy ngầm để cửa sổ không bao giờ bị treo (*Not Responding*).
* **Đóng gói gọn nhẹ, chạy độc lập:** Build Windows `--onedir` khởi động nhanh kèm `QSplashScreen` và icon `app_sap.ico` chuẩn đa kích thước, gói nén phân phối chỉ **`~32.06 MB`** (vượt xa mục tiêu `< 60 MB`).

### 2. Kiến trúc bảo vệ dữ liệu chuyên sâu (Under the Hood)
* **Envelope Encryption (`DEK` / `KEK`) & Recovery Key:** Toàn bộ Vault được mã hóa bởi khóa dữ liệu `DEK 256-bit` giữ trong `bytearray` và bị ghi đè `0x00` qua `ctypes.memset` ngay khi khóa. Lớp mở khóa hàng ngày dùng `Argon2id` (`64 MiB`, `time_cost=3`, `parallelism=4`), đi kèm **Recovery Key** 32 ký tự Crockford Base32 để khôi phục khi quên mật khẩu.
* **AEAD Crypto Agility:** Chỉ cho phép **`AES-256-GCM`** (mặc định) và **`ChaCha20-Poly1305`**, mỗi bản ghi sinh `nonce` 12-byte ngẫu nhiên riêng (`secrets`) và gắn `AAD` chống tráo/rollback dòng dữ liệu. Hỗ trợ chuyển thuật toán theo kiểu lazy hoặc bấm **Re-encrypt All** và **Rotate DEK**.
* **SQLite Blind Storage:** Mọi thông tin nhạy cảm (`title`, `category`, `tags`, `username`, `password`, `url`, `notes`, timestamps, `deleted_at`, `totp_secret`) nằm trong `encrypted_blob`; bật `PRAGMA secure_delete=ON` (ghi đè `0x00` khi xóa vĩnh viễn) và `WAL` checkpoint.
* **Bảo mật hiển thị, Xác thực theo hành động & Copy qua UI:** Mật khẩu đã lưu luôn bị che dạng `••••••` và **không cho phép hiển thị lại dạng rõ** trên cả `MainVaultView` lẫn khi mở `EntryDialog`; thao tác bôi đen / `Ctrl+C` thủ công bị chặn, bắt buộc đi qua các nút **Copy** trên giao diện (`Win+V` exclusion + Auto-Clear `20s`). Mọi phiên Vault (cả Master Password lẫn Quick Unlock) đều bắt buộc xác thực lại Master Password (+ Keyfile 2FA) mỗi lần sửa **Mật khẩu / TOTP Secret**, **Chuyển vào Thùng rác**, **Xóa vĩnh viễn** hoặc **Dọn sạch Thùng rác**; riêng **Hoàn tác** (~10 giây) và **Khôi phục** từ Thùng rác không yêu cầu xác thực lại key. Tính năng **Quick Unlock (Windows DPAPI)** **mặc định tắt trên mọi máy**; nếu người dùng chủ động bật trong Cài đặt (cần xác nhận cảnh báo + nhập Master Password), thao tác xem TOTP / ghi chú, mở chỉnh sửa hoặc sao chép bí mật vẫn bắt buộc xác thực lại Master Password mỗi **2 phút (`120s`)**.
* **Sao lưu linh hoạt & Export Excel không tệp tạm:** Hỗ trợ Export/Import `.vault` mã hóa, tính năng phụ Export Excel `.xlsx` (cảnh báo đỏ, xác thực lại Master Password, dựng file trong `io.BytesIO()` và mã hóa OOXML Agile AES-256 bằng `msoffcrypto-tool` không chạm `%TEMP%`), đồng bộ Google Drive (`drive.file`, xoay vòng 5 phiên bản) và mở rộng **Keyfile 2FA** / **Windows DPAPI Quick Unlock** (kèm plugin tùy chọn Face Liveness tách rời khỏi bundle chính).

---

<a id="huong-dan-su-dung"></a>

## Hướng dẫn sử dụng đầy đủ (Dành cho người dùng không cần biết lập trình)

Bạn **không cần cài Python hay gõ bất kỳ dòng lệnh nào** để sử dụng SAP hàng ngày. Chỉ cần dùng bản đóng gói sẵn (`SAP.exe`) và làm theo các bước bên dưới.

### Bước 0: Mở ứng dụng & Hiểu nhanh 3 khái niệm cốt lõi

1. **Cách chạy ứng dụng (Windows 10/11):**
   * Tải gói nén **`SAP-win64-portable.zip`** (hoặc nhận thư mục **`SAP/`** đã đóng gói).
   * Nhấp chuột phải vào tệp `.zip` → chọn **Extract All... (Giải nén)** vào một thư mục cố định (ví dụ `D:\Tools\SAP\`).
   * Mở thư mục vừa giải nén và nhấp đúp **`SAP.exe`** để mở ứng dụng ngay (*không cần cài đặt*).
   * *(Nếu Windows hiện thông báo xanh **"Windows protected your PC"** vì app chưa ký chứng chỉ thương mại)*: bấm **More info** → chọn **Run anyway** (chỉ thực hiện khi bạn tải từ nguồn chính thức).
2. **Đổi ngôn ngữ, Giao diện & Xem hướng dẫn trong app:** Nhấn **`EN` / `VI`**, **`Sáng (Light)` / `Tối (Dark)`**, dùng **Activity Rail** bên trái (`Ctrl+1 / 2 / 3`) để chuyển giữa **Notepad**, **Vault**, **Dev Scratchpad**, hoặc nhấn **`F1`** / biểu tượng **`?`** để mở **Hướng dẫn sử dụng** ngay bên trong ứng dụng.
3. **3 khái niệm cốt lõi của SAP Vault (chỉ mất 30 giây):**
   * **Tệp Vault (`.vault`):** Giống như một chiếc **két sắt kỹ thuật số** nằm trên máy tính của bạn. Toàn bộ mật khẩu được khóa bên trong tệp này. Bạn có thể tạo nhiều tệp `.vault` riêng (ví dụ `personal.vault`, `congviec.vault`).
   * **Master Password:** Chiếc **chìa khóa mở két hàng ngày**. Hãy đặt thật chắc và dễ nhớ với riêng bạn (*tối thiểu 12 ký tự*).
   * **Recovery Key:** **Chìa khóa dự phòng khẩn cấp** gồm 32 ký tự dùng để mở két sắt nếu bạn chẳng may quên Master Password.

---

<a id="huong-dan-notepad"></a>

### Hướng dẫn nhanh SAP Notepad & Dev Scratchpad (`V1.1` → `V1.1.1`)

Bạn có thể sử dụng **Notepad** và **Dev Scratchpad** ngay lập tức mỗi khi mở `SAP.exe` (hoặc kéo thả / nhấp chuột phải **"Open with SAP Notepad"** từ Windows Explorer):

1. **Quản lý thư mục & tệp bằng Sidebar File Explorer (`Ctrl + Shift + E`):**
   * Nhấn **Mở thư mục...** hoặc dán đường dẫn trực tiếp vào ô nhảy nhanh ở tab **Tệp**, nhấn **Quay lên 1 cấp** (`Alt + Up`) hoặc nhấp đúp vào thư mục con để duyệt giống Windows Explorer.
   * Thanh định vị phía trên khung soạn thảo hiển thị thư mục chứa ghi chú hiện tại kèm nút **Copy Path**, **Định vị** (focus vào Sidebar) và **Explorer** (`explorer.exe /select`).
   * Nhấn **`F2`** để đổi tên tệp/thư mục trực tiếp (tự động cập nhật tab đang mở); nhấn **`Delete`** để chuyển vào Thùng rác Windows; nhấp đúp tệp khác định dạng `.md`/`.txt` (ảnh, PDF, Office...) để mở bằng ứng dụng mặc định trên Windows.
2. **Soạn thảo Markdown & Thụt lề kiểu Word:**
   * Chuyển chế độ `Soạn thảo | Chia đôi | Xem trước` qua **`Ctrl + \`**.
   * Dùng **`Tab`** / **`Shift + Tab`** để thụt/giảm lề sâu chuẩn Word (`~1,27 cm`) trên đoạn văn hoặc danh sách lồng nhau; nhấn **`Ctrl + Tab`** / **`Ctrl + Shift + Tab`** để chuyển giữa các tab đang mở.
   * Danh sách đánh số (`1. 2. 3.`) tự động đánh lại số khi nhấn `Enter` hoặc `Tab`/`Shift+Tab`; danh sách công việc (`- [ ]`) hiển thị dạng **Task Card** gọn đẹp và đảo nhanh qua **`Ctrl + Enter`**.
   * Nhấn nút **Code Block** để chèn khung mã đa dòng ```` ``` ````; bên trong block, `Enter` giữ nguyên thụt lề code và `Ctrl + Enter` để thoát xuống dưới block.
3. **Tự động lưu (`3–5s`), Lưu khi thoát & Export HTML/PDF:**
   * Bật/tắt **Tự lưu** ngay trên thanh trạng thái phía dưới hoặc chỉnh chu kỳ `3–5` giây trong *Cài đặt → Notepad*. Khi đóng SAP, mọi tệp đang sửa đều được lưu tự động không cần hỏi.
   * Vào **Khác → Xuất HTML / Xuất PDF** (`H1: 16pt`, `H2–H6: 14pt`, chữ thường `13pt`); thông báo nổi góc dưới-phải (**Floating Toast**) cho phép bấm **Mở thư mục** ngay lập tức.
4. **Dev Scratchpad (`Ctrl + 3`):** Dán dữ liệu cần định dạng **JSON**, mã hóa/giải mã **Base64 / URL**, tạo **UUID v4**, quy đổi **Unix Timestamp** hoặc băm **SHA-256 / SHA-512** hoàn toàn ngoại tuyến.

---

### Bước 1: Tạo Vault (két sắt) lần đầu & Cất kỹ Recovery Key

Khi mới dùng lần đầu và chưa có tệp `.vault`:

1. Trên màn hình mở khóa, bấm nút **`+ Tạo Vault mới`**.
2. Điền thông tin tạo Vault:
   * **Tên Vault:** Đặt tên dễ nhớ (mặc định là `personal`).
   * **Thư mục lưu:** Giữ nguyên đường dẫn gợi ý hoặc bấm **`Chọn tệp...`** nếu muốn lưu thẳng vào ổ đĩa `D:\`, `OneDrive`, hay `USB`.
   * **Thuật toán AEAD:** Nên giữ nguyên **`AES-256-GCM (Recommended)`**.
   * **Master Password:** Nhập mật khẩu chính **ít nhất 12 ký tự**. Thanh đo độ mạnh bên dưới sẽ hiển thị điểm từ `0/4` đến `4/4` và ước tính thời gian bẻ khóa:
     * Nên đặt để thanh đạt màu xanh (**Mạnh `3/4`** hoặc **Rất mạnh `4/4`**), ví dụ một câu riêng tư có chữ hoa, số và ký tự đặc biệt.
     * Nếu mật khẩu chỉ ở mức **Trung bình (`2/4`)**, ứng dụng sẽ hiện thêm ô xác nhận bạn tự chịu rủi ro mới cho phép tạo; mật khẩu **Rất yếu / Yếu (`0/4`–`1/4`)** sẽ bị từ chối để bảo vệ dữ liệu cho bạn.
   * **Xác nhận Master Password:** Nhập lại đúng mật khẩu vừa đặt bên trên.
3. Bấm **`Khởi tạo Vault`**.
4. **QUAN TRỌNG NHẤT — Lưu Recovery Key ngay lập tức:**
   * Màn hình cảnh báo màu đỏ sẽ hiện ra chuỗi **Recovery Key** 32 ký tự dạng `XXXX-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX`.
   * **Đây là lần duy nhất chuỗi này được hiển thị.** Hãy bấm **`Sao chép`**, in/viết ra giấy hoặc cất vào nơi an toàn tách biệt với máy tính.
   * Tích vào ô **`Tôi xác nhận đã lưu Recovery Key ở nơi an toàn`** rồi nhấn **`Hoàn tất và Vào Vault`**.

> [!CAUTION]
> **Nguyên tắc sống còn:** SAP chạy hoàn toàn ngoại tuyến trên máy bạn, không có máy chủ trung tâm nên **không có nút "Gửi email đặt lại mật khẩu"**. Nếu làm mất **cả Master Password lẫn Recovery Key**, dữ liệu bên trong sẽ không thể khôi phục được.

---

### Bước 2: Mở khóa Vault hàng ngày

1. Mở **`SAP.exe`**.
2. Tại mục **`Vault gần đây:`**, chọn tên tệp `.vault` bạn hay dùng (hoặc bấm **`Chọn tệp...`** để trỏ tới tệp `.vault` ở thư mục khác / trên USB).
3. Nhập **Master Password**. Bạn có thể bấm biểu tượng **con mắt (👁)** bên cạnh ô mật khẩu để hiện chữ kiểm tra xem mình có gõ nhầm phím hay quên tắt `Caps Lock` / bộ gõ tiếng Việt (`Unikey`) hay không.
4. Nhấn nút **`Mở khóa Vault`** (hoặc bấm phím `Enter`).
5. *(Tùy chọn mở nhanh trên máy cá nhân — mặc định tắt)*: **Quick Unlock (Windows DPAPI)** mặc định **tắt** trên máy. Nếu bạn đã chủ động bật tính năng này trong phần Cài đặt (có xác thực Master Password) trên chính máy Windows này, nút **`Mở khóa nhanh (Windows DPAPI)`** mới hiện lên cho phép mở Vault một chạm để tra cứu tên dịch vụ.
   * **Cơ chế bảo vệ 2 lớp sau khi Mở khóa nhanh (2 phút):** Khi vào Vault bằng nút mở nhanh, mật khẩu đã lưu luôn bị ẩn hoàn toàn; **mã 2FA TOTP** và **Ghi chú bảo mật** cũng bị che, đồng thời thao tác **xem TOTP/Ghi chú, Chỉnh sửa hoặc sao chép mật khẩu / TOTP / Ghi chú** bắt buộc xác thực **Master Password** lần đầu và tự động khóa lại lớp bảo vệ sau mỗi **2 phút**.

---

### Bước 3: Thêm, Tìm kiếm & Sao chép mật khẩu an toàn

Sau khi vào màn hình chính, bạn sẽ thấy 3 cột rõ ràng: **Danh mục bên trái** — **Bảng tài khoản ở giữa** — **Chi tiết tài khoản bên phải**.

#### 1. Thêm tài khoản mới
1. Nhấn nút **`+ Thêm mới (Ctrl+N)`** trên thanh công cụ (hoặc nhấn phím `Ctrl + N`).
2. Điền thông tin tài khoản:
   * **Tiêu đề \*:** Tên dịch vụ để bạn dễ tìm (bắt buộc, ví dụ: *Vietcombank*, *Gmail cá nhân*, *Tài khoản công ty*).
   * **Phân loại (hỗ trợ tạo loại tùy chỉnh):** Chọn 1 trong 5 nhóm dựng sẵn (`Web`, `Ngân hàng`, `Game`, `Công việc`, `Ghi chú bảo mật`) **hoặc** bấm nút dấu **`+`** ngay bên cạnh ô **Phân loại** (hoặc dấu **`+`** ở đầu danh sách **Phân loại** bên trái màn hình chính) để tạo phân loại mới theo nhu cầu riêng như *Ví điện tử*, *Cloud Server*, *Mạng xã hội*... (`1–40` ký tự). Mọi phân loại tùy chỉnh đều được mã hóa an toàn bên trong tệp `.vault`.
   * **Tags:** Nhập từ khóa phụ cách nhau bằng dấu phẩy (ví dụ: `ngan hang, quan trong`).
   * **Tên đăng nhập / Email** & **Mật khẩu:** Nếu muốn tạo mật khẩu mạnh tự động, bấm **`Tạo ngẫu nhiên...`** ngay cạnh ô mật khẩu.
   * **Địa chỉ URL** & **TOTP Secret *(tùy chọn)*:** Nếu tài khoản có bật bảo mật 2 lớp (2FA Authenticator), bạn có thể dán mã bí mật `Base32` vào ô **TOTP Secret** để SAP hiển thị luôn mã 6 số mỗi khi cần đăng nhập.
   * **Ghi chú bảo mật & Đánh dấu yêu thích:** Ghi chú thêm mã PIN, câu trả lời phụ... hoặc tích yêu thích để ghim lên mục riêng.
3. Nhấn **`Lưu`**.

#### 2. Tìm kiếm & Lọc cực nhanh
* Gõ trực tiếp vào thanh tìm kiếm phía trên (hoặc nhấn `Ctrl + F`) theo tên tài khoản, username, địa chỉ web hoặc tag.
* **Hỗ trợ tìm tiếng Việt không dấu:** Gõ `ngan hang` hoặc `cong viec` vẫn tìm thấy chính xác `Ngân hàng` hoặc `Công việc`.
* Nhấn vào các mục bên trái (**Tất cả tài khoản**, **Yêu thích**, từng **Phân loại**, hoặc **Thùng rác**) để lọc danh sách tức thì.

#### 3. Xem chi tiết & Sao chép an toàn (Ẩn khỏi Win + V)
1. Bấm vào một tài khoản trong bảng ở giữa để xem ở khung **Chi tiết tài khoản** bên phải với đầy đủ **nhãn tiêu đề từng trường**, huy hiệu **Phân loại / Yêu thích (`★`) / Tags**, và khối **Metadata** (*Ngày tạo · Cập nhật · Đổi mật khẩu · Thuật toán mã hóa*).
2. **Mật khẩu đã lưu không hiển thị lại dạng rõ:** Mật khẩu luôn bị che (`••••••••••••`) và không có nút mắt xem lại (kể cả khi mở **Chỉnh sửa**, chỉ cho xem mật khẩu *mới* bạn đang gõ/sinh). Thao tác bôi đen bằng chuột, menu chuột phải hay bấm `Ctrl + C` thủ công trên các trường chi tiết đều bị chặn nhằm tránh lọt qua lịch sử Clipboard Windows. Nếu tài khoản có cài 2FA và đã qua lớp xác thực, mục **Mã 2FA (TOTP)** sẽ hiện mã 6 số kèm số giây còn hiệu lực (`Copy TOTP`).
3. Để lấy thông tin đăng nhập, hãy nhấn trực tiếp các nút trên giao diện: **`Copy Mật khẩu`**, **`Copy Username`**, **`Copy Ghi chú`** hoặc **`Copy TOTP`**.
4. **Bảo vệ tự động sau khi Copy:**
   * Khi dùng **Mở khóa nhanh (Quick Unlock)**, hộp thoại **Xác thực Master Password** sẽ hiện ở lần đầu tiên và mỗi **2 phút** khi bạn xem TOTP/Ghi chú, mở Chỉnh sửa hoặc sao chép mật khẩu/TOTP/Ghi chú.
   * Ngay khi copy mật khẩu, thanh màu xanh lá phía trên sẽ hiện bộ đếm ngược **20 giây** (có thể đổi từ `10–60` giây trong Cài đặt). Hết thời gian, SAP **tự động xóa mật khẩu khỏi Clipboard** *(chỉ xóa khi Clipboard vẫn đang giữ đúng mật khẩu đó — nếu bạn đã copy văn bản khác, SAP sẽ không xóa nhầm)*.
   * Trên Windows 10/11, dữ liệu copy từ SAP được đánh dấu **không lưu vào Lịch sử Clipboard (`Win + V`)** và không đồng bộ lên Cloud.

#### 4. Chỉnh sửa, Thùng rác & Hoàn tác an toàn
* **Sửa:** Nhấp đúp trực tiếp vào dòng tài khoản trong bảng hoặc bấm **`Chỉnh sửa`** ở khung bên phải. Có thể sửa tiêu đề, phân loại, tags, username, URL, ghi chú bình thường *(riêng phiên Quick Unlock vẫn giữ rào re-auth 2 phút để không lộ ghi chú)*; **nếu thay đổi Mật khẩu hoặc TOTP Secret, SAP bắt buộc xác thực lại Master Password (+ Keyfile nếu bật 2FA) trước khi lưu** (nếu hủy, biểu mẫu vẫn giữ nguyên để không mất dữ liệu đang nhập).
* **Chuyển vào Thùng rác & Hoàn tác nhanh:** Bấm **`Chuyển vào Thùng rác`** luôn yêu cầu **xác thực lại Master Password (+ Keyfile nếu bật 2FA)**. Ngay sau khi chuyển, thanh **`Hoàn tác`** màu hổ phách hiện khoảng **10 giây** giúp bạn bấm **1 chạm khôi phục ngay lập tức** (hoặc vào mục **Thùng rác** bấm **`Khôi phục`**) mà **không cần xác thực lại key**.
* **Xóa vĩnh viễn / Dọn sạch Thùng rác:** Trong mục **Thùng rác**, cả **`Xóa vĩnh viễn`** từng mục lẫn **`Dọn sạch Thùng rác`** đều yêu cầu xác nhận **và xác thực lại Master Password (+ Keyfile nếu bật 2FA)** trước khi xóa vật lý bằng `PRAGMA secure_delete=ON`.

---

### Bước 4: Sinh mật khẩu mạnh & Kiểm tra sức khỏe mật khẩu

* **Bộ sinh mật khẩu (`Sinh mật khẩu`):**
  * **Tab `Ký tự ngẫu nhiên`:** Điều chỉnh độ dài (`8–128` ký tự), chọn chữ hoa, chữ thường, số, ký tự đặc biệt, hoặc tích **Loại bỏ ký tự dễ nhầm (`0, O, I, l, 1`)** để dễ đọc khi gõ sang điện thoại.
  * **Tab `Cụm từ dễ nhớ (Diceware)`:** Ghép `4–10` từ tiếng Anh ngẫu nhiên, chọn dấu ngăn cách (`-`, `_`, khoảng trắng, `.`) và viết hoa đầu từ — vừa cực khó bị dò ra vừa dễ nhớ.
  * Nhấn **`Sinh lại`** để đổi phương án khác hoặc **`Sao chép`** để sử dụng.
* **Kiểm tra sức khỏe (`Kiểm tra sức khỏe`):**
  * Rà soát toàn bộ tài khoản đang hoạt động (trừ Thùng rác) để chỉ ra mật khẩu **yếu (`WEAK`)**, **dùng trùng nhau ở nhiều dịch vụ (`REUSED`)**, hoặc **đã quá `365` ngày chưa đổi (`OLD>365D`)** để bạn chủ động thay đổi.

---

### Bước 5: Khóa Vault, Tùy chỉnh Cài đặt & Sao lưu dữ liệu

#### Tự động khóa & Khóa khẩn cấp
* Bất cứ lúc nào rời khỏi máy tính, hãy nhấn **`Khóa (Ctrl+L)`** hoặc bấm tổ hợp **`Ctrl + L`**.
* Ngoài ra, SAP mặc định tự khóa sau **5 phút** không có thao tác chuột/phím, và tự khóa ngay khi bạn khóa màn hình Windows (`Win + L`) hoặc gập máy vào chế độ Sleep.

#### Tùy chỉnh & Sao lưu trong `Cài đặt`
* **Tab `Giao diện · Khóa`:**
  * Đổi **Ngôn ngữ** (`Tiếng Việt` / `English`) và **Giao diện** (`Tối (Dark)` / `Sáng (Light)`).
  * Điều chỉnh **Tự động khóa khi rảnh** (`1–30` phút), **Tự xóa Clipboard** (`10–60` giây), và bật/tắt tùy chọn **Khóa Vault khi thu nhỏ cửa sổ**.
* **Tab `Mật mã · Sao lưu`:** *(Lưu ý: nếu chưa mở khóa Vault, tab hiển thị thông báo hướng dẫn cùng nút **Mở khóa Vault ngay**)*:
  * **Đổi Master Password:** Nhập mật khẩu hiện tại & mật khẩu mới. Nên giữ hoặc tích **`Xoay vòng DEK mới + cấp lại Recovery Key`** nếu bạn nghi máy tính từng bị người khác truy cập *(hãy nhớ lưu lại **Recovery Key mới** hiện lên sau khi đổi!)*.
  * **Sao lưu định kỳ (Khuyên dùng):** Bấm **`Xuất tệp .vault mã hóa`** để lưu bản dự phòng sang USB, ổ cứng ngoài hoặc tải tệp `.vault` này lên Google Drive / OneDrive cá nhân. Tệp `.vault` đã được mã hóa toàn bộ bên trong nên an toàn ngay cả khi lưu trên đám mây. Khi đổi máy mới, bạn chỉ cần mở SAP ở máy mới → bấm **`Nhập tệp .vault`** → mở bằng Master Password như bình thường.
  * **Xuất Excel (`.xlsx`) được bảo vệ *(chỉ dùng khi thật sự cần)*:** SAP sẽ hiện cảnh báo đỏ và bắt bạn xác nhận lại Master Password + đặt mật khẩu bảo vệ cho tệp `.xlsx` (tệp Excel được mã hóa hoàn toàn trong bộ nhớ, không lưu tệp tạm trên máy). *Không gửi mật khẩu mở tệp Excel qua tin nhắn/email chung với tệp Excel.*
  * **Quick Unlock (Windows DPAPI):** Mặc định **tắt** trên máy và hiển thị rõ trạng thái Bật/Tắt. Khi bấm bật sẽ có cảnh báo rủi ro và bắt buộc xác thực Master Password (kèm Keyfile nếu có); khi tắt sẽ xóa cả slot trong `.vault` lẫn tệp DPAPI cục bộ. Không nên bật nếu bạn dùng chung máy tính hoặc dùng chung tài khoản Windows với người khác.

---

### Bước 6: Khôi phục khi lỡ quên Master Password

1. Tại màn hình mở khóa ban đầu, bấm dòng chữ **`Quên mật khẩu? Khôi phục bằng Recovery Key`**.
2. Kiểm tra đúng đường dẫn **`Tệp Vault (.vault)`** (bấm **`Chọn tệp...`** nếu chưa đúng).
3. Dán hoặc gõ chuỗi **Recovery Key 32 ký tự** bạn đã lưu lúc tạo Vault *(hệ thống không phân biệt chữ hoa/thường và cho phép bỏ dấu gạch ngang `-`)*.
4. Bấm **`Xác minh Recovery Key`**.
5. Khi xác minh thành công, nhập **Master Password mới** (tối thiểu 12 ký tự) và xác nhận lại:
   * Giữ dấu tích **`Xoay vòng khóa mới (Rotate DEK + Recovery Key)`** *(khuyên dùng)* để cấp một bộ khóa và Recovery Key mới an toàn.
6. Bấm **`Đặt lại Master Password`** — nếu có xoay vòng khóa, hãy ghi lại **Recovery Key mới** hiển thị trên màn hình!

---

### Câu hỏi thường gặp (FAQ)

* **Tôi có thể sao chép tệp `.vault` sang máy tính khác để dùng tiếp không?**
  Có. Bạn chỉ cần bấm **Xuất tệp .vault mã hóa** (hoặc copy thẳng tệp `.vault`), mang sang máy mới mở SAP và bấm **Nhập tệp .vault**, sau đó đăng nhập bằng đúng Master Password (hoặc Recovery Key). *Lưu ý: Quick Unlock DPAPI gắn riêng với phần cứng/tài khoản Windows máy cũ nên cần bật lại trên máy mới.*
* **Tải tệp `.vault` lên Google Drive hoặc gửi sang USB có sợ lộ mật khẩu không?**
  Không, miễn là bạn giữ bí mật Master Password và Recovery Key đủ mạnh. Tệp `.vault` mã hóa toàn bộ cả tiêu đề dịch vụ, tên đăng nhập, URL lẫn ghi chú — không ai đọc được nội dung bên trong nếu không có khóa giải mã.
* **Vì sao tôi bấm `Copy Mật khẩu` xong rồi nhấn `Win + V` lại không thấy mật khẩu?**
  Đó là cơ chế bảo mật chủ động của SAP nhằm ngăn Windows 10/11 lưu mật khẩu nhạy cảm vào lịch sử Clipboard và đồng bộ lên Cloud. Bạn chỉ cần dán (`Ctrl + V`) trực tiếp vào ô đăng nhập trong vòng `20` giây trước khi Clipboard tự xóa.
* **Làm mất cả Master Password lẫn Recovery Key thì có cách nào lấy lại không?**
  Không. Vì SAP bảo vệ quyền riêng tư tuyệt đối (Zero-Knowledge cục bộ), không lưu bản sao mật khẩu trên bất kỳ máy chủ nào nên không thể khôi phục nếu thiếu cả hai khóa trên.

---

<a id="phim-tat"></a>

## Phím tắt & Đường dẫn dữ liệu (Windows)

| Phạm vi | Phím tắt | Chức năng |
| :--- | :--- | :--- |
| **Toàn cục (Shell)** | `F1` | Mở hộp thoại **Hướng dẫn sử dụng** (`vi` / `en`) |
| **Toàn cục (Shell)** | `Ctrl + Shift + P` | Mở **Command Palette** |
| **Toàn cục (Shell)** | `Ctrl + 1` / `Ctrl + 2` / `Ctrl + 3` | Chuyển nhanh sang **Notepad** / **Vault** / **Dev Scratchpad** |
| **Toàn cục (Shell)** | `Ctrl + ,` | Mở **Cài đặt** (*Giao diện · Khóa*, *Mật mã · Sao lưu*, *Notepad*) |
| **Toàn cục (Shell)** | `Ctrl + Alt + L` | Khóa khẩn cấp **Vault** từ bất kỳ màn hình nào (không ảnh hưởng tab Notepad) |
| **Notepad** | `Ctrl + N` / `Ctrl + O` / `Ctrl + S` | Tạo tab mới / Mở tệp `.txt`, `.md` / Lưu tệp |
| **Notepad** | `Ctrl + Tab` / `Ctrl + Shift + Tab` | Chuyển tab tiếp theo / trước đó |
| **Notepad** | `Tab` / `Shift + Tab` | Thụt lề kiểu Word (`~1,27 cm`) / Giảm lề (tự đánh lại số nếu đang ở danh sách đánh số) |
| **Notepad** | `Ctrl + \` | Chuyển vòng chế độ `Soạn thảo -> Chia đôi -> Xem trước` |
| **Notepad** | `Ctrl + B` / `Ctrl + I` / `` Ctrl + ` `` / `Ctrl + K` | Bôi đậm / In nghiêng / Inline Code / Chèn liên kết |
| **Notepad** | `Ctrl + Enter` | Đảo trạng thái **Task Card** (`- [ ]` ↔ `- [x]`) hoặc thoát khỏi Code Block |
| **Notepad** | `Ctrl + Shift + E` / `Ctrl + Shift + F` | Bật tắt **Sidebar File Explorer** / Tìm xuyên thư mục |
| **File Explorer (Sidebar)** | `F2` / `Delete` / `Alt + Up` | Đổi tên trực tiếp / Xóa vào Thùng rác / Quay lên 1 cấp thư mục |
| **Vault** | `Ctrl + F` / `Ctrl + N` | Focus thanh tìm kiếm real-time / Tạo tài khoản mới |
| **Vault** | `Ctrl + L` / Nút UI Copy | Khóa Vault ngay lập tức / Sao chép qua nút UI Copy (`Copy Mật khẩu`, `Username`, `Ghi chú`, `TOTP` — ẩn `Win+V`, auto-clear) |

* **Vault gợi ý mặc định:** `%LOCALAPPDATA%\SAP\vaults\` (hỗ trợ Multi-Vault tại bất kỳ vị trí nào trên đĩa)
* **Cấu hình không nhạy cảm:** `%LOCALAPPDATA%\SAP\config\settings.json`
* **Phiên & nháp Notepad:** `%LOCALAPPDATA%\SAP\notepad\sessions\` và `%LOCALAPPDATA%\SAP\notepad\autosave\`
* **DPAPI Quick Unlock & IPC:** `%LOCALAPPDATA%\SAP\quick_unlock\` · `%LOCALAPPDATA%\SAP\run\ipc.json`
* **Log đã lọc secret:** `%LOCALAPPDATA%\SAP\logs\sap.log`

---

<a id="kien-truc"></a>

## Kiến trúc hệ thống

SAP áp dụng **Clean Architecture (Ports & Adapters)** tiến hóa theo mô hình **Modular Hybrid Multi-App Platform**, đảm bảo tách biệt hoàn toàn giữa hạ tầng dùng chung (`platform/`), phân hệ `Vault` (mã nguồn lõi mật mã) và các ứng dụng công việc tách biệt (`apps/notepad/`, tương lai `apps/<new_app>/`):

* **Chi tiết sơ đồ kiến trúc đa module, luồng Single-Instance IPC và ranh giới Zero-Bridge:** xem tại [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
* **Lưu ý:** Toàn bộ lớp `Vault` (`core/`, `application/`, `infrastructure/`, `presentation/`) bên dưới giữ nguyên ranh giới một chiều hướng vào `core/` và được bọc qua `VaultModule` adapter khi tích hợp vào `MainShellWindow`.

```mermaid
flowchart TB
    Root["main.py (Composition Root & DI)"]

    subgraph Pres["Presentation Layer — PySide6 / Qt6"]
        UI["Views & Dialogs (Unlock, MainVault, Entry, Generator, Audit, Settings)"]
        ThemeI18n["Pure QSS Themes (Dark/Light) + Bilingual i18n (vi/en)"]
        Workers["QThreadPool Workers (Non-blocking Argon2id & Export)"]
    end

    subgraph App["Application Layer — Use Cases"]
        Services["AuthService • EntryService • ClipboardService • BackupService • AuditService • SyncService"]
        Session["UnlockedSession (DEK bytearray + In-Memory Index)"]
    end

    subgraph Core["Core Layer — Pure Python (Zero UI / DB / OS imports)"]
        Crypto["Crypto Engine (Argon2id, AES-GCM, ChaCha20, Envelope AAD, Recovery, Keyfile)"]
        Pwd["Password Engine (CSPRNG Generator, Diceware, zxcvbn, RFC 6238 TOTP)"]
        Ports["Domain Models & Port Protocols (VaultRepository, ClipboardPort, QuickUnlockPort, CloudSyncPort)"]
    end

    subgraph Infra["Infrastructure Layer — OS & Library Adapters"]
        DB["SQLite Blind Storage (WAL + secure_delete=ON + Migrations)"]
        OSWin["Win32 Clipboard (Chặn Win+V) • Session Monitor • ctypes.memset • DPAPI"]
        ExportCloud["RAM-only Excel Exporter (msoffcrypto) • Google Drive Sync • POSIX Stub (Future)"]
    end

    subgraph Plugins["Optional Plugins — Tách rời Core Bundle"]
        Face["plugins/face_auth (Liveness Blink/Pose + Optional onnxruntime)"]
    end

    Root --> Pres
    Root --> App
    Root --> Infra
    Pres --> App
    Pres --> Core
    App --> Core
    Infra --> Core
    Plugins -.->|"Gated via FaceQuickUnlockPort"| Core
```

> Chi tiết sơ đồ tuần tự (Unlock, Copy & Smart Auto-Clear, Lock & RAM Hygiene, Zero-Temp Excel Export) và cấu trúc thư mục đầy đủ xem tại [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

<a id="lap-trinh-vien"></a>

## Dành cho lập trình viên (Cài đặt từ mã nguồn, Kiểm định & Đóng gói)

### Cài đặt & Khởi chạy (`uv`)

#### Yêu cầu
* **Python 3.12+**
* **`uv`** (công cụ quản lý môi trường chuẩn của dự án)
* Windows 10/11 (x64) — nền tảng mục tiêu duy nhất ở bản phát hành hiện tại (Win32 Clipboard, Session Lock Monitor, DPAPI, Windows Explorer integration; adapter POSIX giữ ở mức dự phòng cho lộ trình phát triển thêm đa nền tảng)

#### Chạy từ mã nguồn

```powershell
# Cài đặt dependencies lõi + dev tools
uv sync

# Chạy ứng dụng desktop SAP
uv run sap

# Chạy kiểm tra khởi động nhanh (không mở cửa sổ GUI)
uv run sap --check

# (Tùy chọn) Cài thêm dependencies cho plugin Face Auth (tách rời core bundle)
uv sync --extra face-auth
```

### Kiểm định chất lượng, Bảo mật & GitHub Actions (`CI/CD`)

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests packaging\build.py
uv run pytest -v
```

Kiểm tra độ phủ tối thiểu `>= 95%` cho tầng mật mã và cơ sở dữ liệu:

```powershell
uv run pytest --cov=src/sap/core/crypto --cov-fail-under=95 --cov-report=term-missing
uv run pytest --cov=src/sap/infrastructure/database --cov-fail-under=95 --cov-report=term-missing
```

* **Tự động hóa trên GitHub Actions:** Dự án áp dụng workflow CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) và Release Windows ([.github/workflows/release.yml](.github/workflows/release.yml)) theo chuẩn tại **[docs/CI_CD.md](docs/CI_CD.md)** (gồm `permissions: contents: read`, `concurrency`, `QT_QPA_PLATFORM=offscreen`, `uv sync --locked`, kiểm tra coverage `>= 95%`, và kiểm định đóng gói `< 60 MB` + `--smoke`). Các nền tảng macOS/Linux được đưa vào mục **Phát triển thêm**.

### Đóng gói bản phát hành Windows (`< 60 MB`)

Dự án dùng `PySide6-Essentials` và `PyInstaller --onedir` (khởi động nhanh, không giải nén ra `%TEMP%`, giảm cảnh báo nhầm từ AV), tạo gói phân phối portable:

```powershell
uv run python packaging/build.py
```

Đầu ra tại `dist/`:
* `dist/SAP/SAP.exe` — thư mục chạy độc lập kèm icon vuông đa kích thước `app_sap.ico` (`~76.75 MB` giải nén).
* `dist/SAP-win64-portable.zip` — gói nén phân phối (`~32.06 MB`, dưới ngưỡng mục tiêu `60 MB`).
* Tự động kiểm tra tính hợp lệ đa kích thước của `app_sap.ico` và chạy kiểm thử `--smoke` trực tiếp trên `SAP.exe` để xác minh resource, crypto, SQLite, Excel export và khởi tạo GUI.

---

## Tài liệu dự án & AI Agent Rules

* [Tài liệu ngữ cảnh tính năng cho AI (docs/context/15_12_2026_Context_Feature.md)](docs/context/15_12_2026_Context_Feature.md)
* [Lộ trình Platform & Notepad (docs/ROADMAP_NOTEPAD.md)](docs/ROADMAP_NOTEPAD.md)
* [Hướng dẫn mở rộng AppModulePort (docs/EXTENDING_SAP.md)](docs/EXTENDING_SAP.md)
* [Đặc tả Platform Shell & Notepad Markdown (docs/NOTEPAD_SPEC.md)](docs/NOTEPAD_SPEC.md)
* [Chuẩn GitHub Actions & Kiểm thử tự động (docs/CI_CD.md)](docs/CI_CD.md)
* [Đặc tả kỹ thuật & Threat Model Vault (docs/SPEC.md)](docs/SPEC.md)
* [Kiến trúc & Luồng thực thi (docs/ARCHITECTURE.md)](docs/ARCHITECTURE.md)
* [Lộ trình phát triển Vault (docs/ROADMAP.md)](docs/ROADMAP.md)
* [Luật cốt lõi cho AI Coding Agent (GEMINI.md)](GEMINI.md)
* Bộ kỹ năng chuyên biệt tại `.agents/skills/`:
  * [crypto-security-audit](.agents/skills/crypto-security-audit/SKILL.md)
  * [sqlite-vault-storage](.agents/skills/sqlite-vault-storage/SKILL.md)
  * [desktop-ui-ux](.agents/skills/desktop-ui-ux/SKILL.md)
  * [python-packaging-release](.agents/skills/python-packaging-release/SKILL.md)
