# SAP — Đặc Tả Kỹ Thuật & Bảo Mật Lõi Vault (SPEC)

* **Phiên bản tài liệu:** `1.1.2`
* **Tên dự án:** SAP (`src/sap`) — Phân hệ **Password Vault** trong nền tảng đa ứng dụng SAP
* **Mục tiêu phát hành:** MVP v1.0 – v2.0 (Vault Baseline hoàn thành), mở rộng sang nền tảng đa ứng dụng tại [NOTEPAD_SPEC.md](NOTEPAD_SPEC.md)
* **Trạng thái:** Đã chốt thiết kế nền tảng (Vault Security Baseline)

> [!NOTE]
> Từ phiên bản **v3.0**, **SAP** mở rộng thành nền tảng đa ứng dụng phục vụ công việc cá nhân (kèm phân hệ **Notepad Markdown**). Toàn bộ đặc tả kiến trúc Shell và Notepad được tách riêng tại [NOTEPAD_SPEC.md](NOTEPAD_SPEC.md) và [ROADMAP_NOTEPAD.md](ROADMAP_NOTEPAD.md). Tài liệu `SPEC.md` này tiếp tục là **nguồn chân lý tối cao (Source of Truth)** cho các bất biến mật mã và bảo mật của phân hệ **Vault**, vốn được **tách biệt tuyệt đối 100%** (zero data/memory/IPC bridge) với Notepad.

---

## 1. Tổng Quan & Nguyên Tắc Cốt Lõi

**SAP** là trình quản lý mật khẩu cục bộ (local-first, offline-first) hướng tới gọn nhẹ, tốc độ mở/tìm kiếm tức thì và bảo mật dựa trên kiến trúc mật mã chuẩn ngành thay vì che giấu giao diện hay mã nguồn.

### Nguyên tắc thiết kế bất biến

1. **Cryptography over Obscurity:** An toàn dữ liệu dựa vào `Argon2id` + `AEAD` (`AES-256-GCM` / `ChaCha20-Poly1305`) + Envelope Encryption (`DEK`/`KEK`).
2. **Zero Knowledge at Rest:** File `.vault` trên đĩa không chứa bất kỳ thông tin nhận diện tài khoản nào ở dạng rõ (kể cả tiêu đề, phân loại, tag hay mốc thời gian chỉnh sửa).
3. **Least Exposure in RAM & OS:** Giảm thiểu thời gian tồn tại của plaintext trong RAM, chủ động xóa khóa bằng `ctypes.memset`, chặn Windows Clipboard History (`Win + V`), không tạo file `.xlsx` thô trong `%TEMP%`.
4. **Portable & Multi-Vault:** Mỗi Vault là một file `.vault` tự chứa (self-contained SQLite), dễ sao lưu, di chuyển và đồng bộ.

---

## 2. Threat Model (Mô Hình Mối Đe Dọa)

### 2.1. Các kịch bản SAP bảo vệ (In-Scope)

| Kịch bản tấn công | Cơ chế phòng vệ của SAP |
| :--- | :--- |
| **Kẻ tấn công đánh cắp file `.vault` từ ổ cứng / USB / Cloud** | Toàn bộ payload tài khoản mã hóa AEAD bằng DEK 256-bit; DEK được bọc bởi KEK từ `Argon2id` (64 MiB, `t=3`, `p=4`), chống brute-force GPU offline. |
| **Phân tích cấu trúc DB hoặc phục hồi bản ghi đã xóa bằng hex editor** | Strict Blind Storage (chỉ lưu UUID, version, cipher_id, nonce, blob); bật `PRAGMA secure_delete=ON` ghi đè `0x00` các trang SQLite đã xóa. |
| **Tráo đổi, chèn hoặc rollback bản ghi trong file `.vault`** | Mỗi key slot và entry blob đều gắn `AAD` chứa `vault_id`, `entry_id`/`slot_id`, `record_version`, `cipher_id`. Mọi sửa đổi trái phép làm hỏng AEAD tag. |
| **Lộ mật khẩu qua Windows Clipboard History (`Win + V`) / Cloud Clipboard** | Gắn Win32 clipboard exclusion flags (`ExcludeClipboardContentFromMonitorProcessing`, `CanIncludeInClipboardHistory = 0`) + Smart Auto-Clear 20s kèm kiểm tra SHA-256. |
| **Quên khóa Vault khi rời máy / ngủ máy** | Auto-Lock theo thời gian rảnh (mặc định 5 phút), tự khóa khi Windows Lock (`Win + L`) / Sleep, phím tắt khẩn cấp `Ctrl + L`; xóa sạch DEK `bytearray` trong RAM. |
| **Lộ dữ liệu từ tính năng Export Excel** | Cảnh báo đỏ bắt buộc, xác thực lại Master Password, sinh workbook trong RAM (`BytesIO`), mã hóa OOXML Agile AES-256 (`msoffcrypto-tool`), không chạm `%TEMP%`. |

### 2.2. Giới hạn ngoài phạm vi (Out-of-Scope)

* Máy tính đang bị nhiễm **keylogger, rootkit, RAT hoặc malware có quyền đọc tiến trình cùng user** ngay tại thời điểm Vault đang ở trạng thái **Unlocked**.
* Tấn công brute-force nếu người dùng cố tình đặt Master Password yếu bất chấp cảnh báo/rào chắn của ứng dụng.
* Giả mạo file nhị phân ứng dụng trên máy không có cơ chế kiểm soát toàn vẹn OS (khi chưa ký số Code Signing).

### 2.3. Ranh giới tách biệt giữa Vault và các ứng dụng cùng hệ sinh thái (v3.0+)

* Phân hệ `Vault` hoạt động như một module khép kín (`VaultModule`) bên trong `MainShellWindow`.
* Các module năng suất khác (như `Notepad` trong `src/sap/apps/notepad/`) **không có quyền truy cập** vào `UnlockedSession`, `DEK`, tệp `.vault`, `Win32DpapiQuickUnlockStore`, hay `Win32ClipboardAdapter` bảo mật.
* Sự kiện khóa Vault (`Ctrl+L`, `Ctrl+Alt+L`, Vault idle timeout, `Win+L`, Sleep) chỉ xóa dữ liệu RAM và giao diện thuộc phạm vi `VaultModule`, đồng thời **không** xóa hay đóng tài liệu `.txt`/`.md` đang mở bên Notepad.

---

## 3. Đặc Tả Mật Mã (Cryptographic Specification)

### 3.1. Kiến trúc Envelope Encryption (`DEK` / `KEK`)

Khi khởi tạo một Vault mới:

1. Sinh ngẫu nhiên **DEK** (Data Encryption Key) dài **32 bytes (256-bit)** bằng `secrets.token_bytes(32)`, giữ trong `bytearray(32)`.
2. Sinh **Master Password KEK** (`KEK_pw`, 32 bytes) bằng `Argon2id(master_password, salt_pw)` để bọc một bản sao của `DEK` vào slot `password`.
3. Sinh **Recovery Key** (xem mục 3.3), dẫn xuất **Recovery KEK** (`KEK_rec`, 32 bytes) bằng `Argon2id(recovery_key_normalized, salt_rec)` để bọc bản sao thứ hai của `DEK` vào slot `recovery`.
4. Hủy (zero out) `KEK_pw`, `KEK_rec` ngay sau khi wrap/unwrap xong. Chỉ `DEK` (trong `bytearray`) được giữ trong session khi Vault đang mở khóa, và bị ghi đè `0x00` ngay khi Lock/Exit.

### 3.2. Key Derivation Function (KDF)

* **Thuật toán:** `Argon2id` (thư viện `argon2-cffi`, chuẩn RFC 9106).
* **Tham số mặc định (Baseline v1.0):**
  * `memory_cost`: `65536` KiB (**64 MiB**)
  * `time_cost`: `3` iterations
  * `parallelism`: `4` lanes
  * `hash_len`: `32` bytes (256-bit)
  * `salt`: `16` bytes ngẫu nhiên từ `secrets.token_bytes(16)` cho mỗi key slot (không tái sử dụng salt).
  * **Chống DoS & Hạ chuẩn (v1.1.2):** `KdfParams` giới hạn trần an toàn (`8192 <= memory_cost <= 1048576`, `1 <= time_cost <= 32`, `1 <= parallelism <= 16`, `hash_len == 32`, từ chối kiểu `bool`), và mọi key slot mới tạo/re-wrap không được yếu hơn baseline (`64 MiB`, `t=3`, `p=4`).
* **Forward Compatibility:** Mỗi dòng trong bảng `key_slots` lưu kèm `kdf_id = "argon2id"` và `kdf_params` JSON (`{"memory_cost": 65536, "time_cost": 3, "parallelism": 4, "hash_len": 32}`). Hệ thống luôn đọc tham số từ DB khi mở khóa để không làm gãy Vault cũ nếu nâng mức khuyến nghị về sau.

### 3.3. Định Dạng Recovery Key

* **Bộ ký tự:** **Crockford Base32** gồm 32 ký tự: `0123456789ABCDEFGHJKMNPQRSTVWXYZ` (bỏ các ký tự dễ nhầm lẫn `I`, `L`, `O`, `U`).
* **Độ dài & Entropy:** **32 ký tự** chia thành 8 nhóm 4 ký tự:
  `XXXX-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX`
  * Sinh từ **20 bytes (160-bit)** CSPRNG (`secrets.token_bytes(20)`), mã hóa trực tiếp sang 32 ký tự Base32 ($32 \times 5 = 160\text{ bits}$, không modulo bias).
* **Chuẩn hóa đầu vào khi người dùng nhập lại:**
  * Loại bỏ khoảng trắng và dấu gạch nối `-`.
  * Chuyển toàn bộ sang chữ in hoa (`upper()`).
  * Ánh xạ dung sai: `O` -> `0`, `I` -> `1`, `L` -> `1`.
  * Validate đúng 32 ký tự thuộc bảng Crockford Base32 trước khi đưa vào `Argon2id`.
* **Quy trình khôi phục:** Mở khóa bằng Recovery Key chỉ nhằm mở DEK; ứng dụng **bắt buộc người dùng đặt Master Password mới** (và tùy chọn xoay vòng DEK / cấp Recovery Key mới) ngay sau khi xác thực Recovery Key thành công.

### 3.4. Thuật Toán AEAD Whitelist (Crypto Agility)

Chỉ cho phép 2 thuật toán AEAD chuẩn:

| `cipher_id` | Thuật toán | Key Size | Nonce Size | Tag Size | Ghi chú |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `aes-256-gcm` | AES-256-GCM (Mặc định) | 256-bit | 96-bit (12 bytes) | 128-bit (16 bytes) | Tận dụng AES-NI trên CPU x64 |
| `chacha20-poly1305` | ChaCha20-Poly1305 | 256-bit | 96-bit (12 bytes) | 128-bit (16 bytes) | Tối ưu cho CPU không có AES-NI |

* **Nonce:** Luôn sinh mới **12 bytes** bằng `secrets.token_bytes(12)` cho **mỗi lần** mã hóa hoặc cập nhật bản ghi/key slot (từ chối nonce toàn `0x00`). Nghiêm cấm tái sử dụng nonce với cùng một khóa. Ngữ cảnh `AeadCipher` tái sử dụng theo lô gắn HMAC-SHA256 dấu vân tay khóa để chặn nhầm khóa hoặc nhầm thuật toán.
* **Associated Authenticated Data (AAD) chuẩn hóa (UTF-8):**
  * **Key Slot AAD:** `sap:v1:keyslot:<vault_id>:<slot_id>:<slot_type>:<cipher_id>`
  * **Entry Blob AAD:** `sap:v1:entry:<vault_id>:<entry_id>:<record_version>:<cipher_id>`
  * Mọi thành phần định danh (`vault_id`, `slot_id`, `entry_id`) không được rỗng, không chứa `:` hay ký tự điều khiển, và `record_version >= 1`.
* **Kiểm tra độ dài DEK:** `wrap_dek()` bắt buộc `len(dek) == 32` bytes trước khi bọc.
* **Hành vi chuyển đổi thuật toán & Xoay vòng khóa:**
  * **Đổi `default_cipher_id` trong Settings:** Áp dụng **lazy migration** — bản ghi mới hoặc bản ghi được sửa sẽ dùng thuật toán mới, bản ghi cũ giữ nguyên `cipher_id` của riêng nó và vẫn đọc bình thường. Người dùng có nút **"Re-encrypt All"** (chạy trên background thread trong 1 SQLite transaction atomic) để chuyển đổi đồng loạt toàn bộ Vault khi muốn.
  * **Đổi Master Password:** Mặc định chỉ re-wrap `DEK` trong slot `password` (nhanh, an toàn). Có tùy chọn nâng cao **"Rotate DEK (Xoay vòng khóa toàn Vault)"** khi người dùng nghi ngờ lộ thiết bị/key cũ — thao tác này sinh DEK mới, re-encrypt toàn bộ `entries`, re-wrap cả slot `password` & `recovery` trong cùng transaction atomic và xuất Recovery Key mới.

---

## 4. Đặc Tả Lưu Trữ SQLite Blind Storage (`.vault`)

### 4.1. Cấu hình kết nối SQLite bắt buộc

Mỗi khi mở file `.vault`, `sqlite_repo.py` phải thực thi ngay các `PRAGMA` sau:

```sql
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA synchronous = FULL;
PRAGMA secure_delete = ON;
PRAGMA temp_store = MEMORY;
```

* **Tính tự chứa (Self-contained `.vault`):** Do `WAL` tạo file phụ `-wal` và `-shm`, ứng dụng bắt buộc gọi `PRAGMA wal_checkpoint(TRUNCATE);` khi Lock Vault, trước khi đóng kết nối, trước khi Export/Backup `.vault` (dùng `sqlite3.Connection.backup()` sang file đích rồi checkpoint).
* **Migration an toàn:** Quản lý schema qua `PRAGMA user_version`. Trước khi chạy bất kỳ migration nào làm tăng `user_version`, hệ thống tự động tạo bản sao dự phòng `<tên_vault>.vault.bak` (giữ nguyên dữ liệu mã hóa).

### 4.2. Schema DDL (`user_version = 1`)

```sql
CREATE TABLE IF NOT EXISTS vault_meta (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    format_version INTEGER NOT NULL,
    vault_id TEXT NOT NULL,
    default_cipher_id TEXT NOT NULL CHECK (default_cipher_id IN ('aes-256-gcm', 'chacha20-poly1305')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS key_slots (
    slot_id TEXT PRIMARY KEY,
    slot_type TEXT NOT NULL CHECK (slot_type IN ('password', 'recovery', 'keyfile', 'quick_unlock')),
    kdf_id TEXT NOT NULL CHECK (kdf_id IN ('argon2id')),
    kdf_params TEXT NOT NULL,
    salt BLOB NOT NULL,
    cipher_id TEXT NOT NULL CHECK (cipher_id IN ('aes-256-gcm', 'chacha20-poly1305')),
    nonce BLOB NOT NULL,
    wrapped_dek BLOB NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS entries (
    entry_id TEXT PRIMARY KEY,
    record_version INTEGER NOT NULL CHECK (record_version >= 1),
    cipher_id TEXT NOT NULL CHECK (cipher_id IN ('aes-256-gcm', 'chacha20-poly1305')),
    nonce BLOB NOT NULL,
    encrypted_blob BLOB NOT NULL
);
```

> [!IMPORTANT]
> Bảng `entries` tuyệt đối không chứa cột plaintext cho `title`, `category`, `tags`, `username`, `url`, `notes`, `favorite`, `created_at`, `updated_at` hay `deleted_at`. Mọi trường này nằm trong JSON được mã hóa thành `encrypted_blob`.

---

## 5. Đặc Tả Chức Năng MVP v1.0

### 5.1. Quản lý Multi-Vault & Cấu hình cục bộ

* Cho phép **Tạo Vault mới**, **Mở file `.vault` bất kỳ**, **Chuyển đổi nhanh giữa các Vault gần đây**.
* Đường dẫn gợi ý mặc định trên Windows: `%LOCALAPPDATA%\SAP\vaults\`.
* File cấu hình ứng dụng không nhạy cảm (`settings.json` tại `%LOCALAPPDATA%\SAP\config\`) chỉ lưu: ngôn ngữ (`vi`/`en`), theme (`dark`/`light`), danh sách đường dẫn Vault mở gần đây, thời gian Auto-Lock và Auto-Clear Clipboard. **Không lưu bất kỳ mật khẩu hay khóa nào trong `settings.json`.**

### 5.2. Schema Payload Tài Khoản (`VaultEntry` JSON v1)

Payload UTF-8 JSON bên trong `encrypted_blob`:

```json
{
  "schema_version": 1,
  "title": "GitHub",
  "category": "work",
  "tags": ["dev", "git"],
  "username": "user@example.com",
  "password": "secret-value",
  "url": "https://github.com",
  "notes": "Recovery codes in safe",
  "favorite": true,
  "created_at": "2026-12-14T01:30:00Z",
  "updated_at": "2026-12-14T01:30:00Z",
  "password_updated_at": "2026-12-14T01:30:00Z",
  "deleted_at": null,
  "totp_secret": "OPTIONAL_BASE32_SECRET"
}
```
*(Trường `totp_secret` chỉ được serialize khi tài khoản có cấu hình 2FA ở v1.1+).*

* **`category` (hỗ trợ cả phân loại dựng sẵn lẫn phân loại tùy chỉnh `custom category`, đều mã hóa bên trong `encrypted_blob`):**
  * **5 slug dựng sẵn (độc lập ngôn ngữ, UI tự dịch qua `i18n`):** `web` (*Web*), `banking` (*Ngân hàng*), `game` (*Game*), `work` (*Công việc*), `secure_note` (*Ghi chú bảo mật*).
  * **Phân loại tùy chỉnh (`str`, tối đa 40 ký tự đề xuất trên UI):** Chuỗi nhãn do người dùng tự đặt (ví dụ `"Ví điện tử"`, `"Cloud Server"`), được chuẩn hóa khoảng trắng, chống trùng lặp không phân biệt hoa/thường theo phiên và tuyệt đối không lưu cột plaintext trong SQLite.
* **Soft-Delete (Thùng rác):**
  * Khi xóa thông thường: gán `deleted_at` = timestamp UTC hiện tại và mã hóa lại blob.
  * Khi xóa vĩnh viễn / "Empty Trash": chạy `DELETE FROM entries WHERE entry_id = ?` gom thành một transaction nguyên tử bằng `executemany` (`delete_entries_permanent`, với `PRAGMA secure_delete=ON` đang bật để xóa vật lý).
* **Tái sử dụng ngữ cảnh AEAD theo lô & kiểm tra Quick Unlock read-only:** Khi Unlock hàng loạt, Rotate DEK, hoặc Switch/Re-encrypt All, lớp điều phối khởi tạo một instance `AeadCipher` (`build_aead_cipher`) dùng lại cho từng lô **vẫn bảo toàn `nonce` 12-byte CSPRNG mới cho mỗi bản ghi và AAD chuẩn hóa**; hàm kiểm tra `is_quick_unlock_available` dùng truy vấn read-only 1 pass (`inspect_quick_unlock_meta` với `?mode=ro`) tránh ghi PRAGMA thừa hoặc đóng Vault đang mở.

### 5.3. Tìm Kiếm In-Memory

* Sau khi Unlock thành công, toàn bộ `entries` được giải mã vào bộ nhớ phiên hiện tại kèm chỉ mục tìm kiếm chuẩn hóa (`_search_index`, tự hủy và xóa sạch ngay khi `UnlockedSession.lock()`).
* Tìm kiếm real-time theo từ khóa trên các trường `title`, `username`, `url`, `tags`, `category` (không phân biệt hoa/thường, hỗ trợ chuẩn hóa dấu tiếng Việt tùy chọn; tra cứu warm 1.000 mục `< 1 ms`).
* Bộ lọc nhanh: Tất cả, Yêu thích (`favorite`), theo `category`, hoặc Thùng rác (`deleted_at != null`).

### 5.4. Bộ Sinh Mật Khẩu & Chấm Điểm Độ Mạnh

* **Password Generator (`secrets` CSPRNG):**
  * **Chế độ ký tự ngẫu nhiên:** Độ dài `8–128` (mặc định `16`), tùy chọn tập chữ hoa `A-Z`, chữ thường `a-z`, số `0-9`, ký tự đặc biệt `!@#$%^&*-_=+?`, tùy chọn loại bỏ ký tự dễ nhầm (`0, O, I, l, 1`). Đảm bảo tối thiểu 1 ký tự từ mỗi tập đã bật và xáo trộn bằng thuật toán Fisher-Yates dùng `secrets.randbelow`.
  * **Chế độ Passphrase (Diceware):** Chọn `4–10` từ (mặc định `5` từ) từ danh sách `2,048` từ tiếng Anh tích hợp sẵn (`assets/wordlists/diceware_en.txt`), tùy chọn ký tự phân cách (`-`, `_`, `.`, khoảng trắng) và viết hoa chữ đầu.
* **Strength Analyzer (`zxcvbn`):**
  * Trả về điểm `0–4`, ước lượng thời gian bẻ khóa offline (`10^4` guesses/sec cho kịch bản bẻ Argon2id), cảnh báo lỗi phổ biến (ngày sinh, phím liền kề `qwerty`, biến thể từ điển) và gợi ý cải thiện cụ thể đã được i18n hóa.
* **Chính sách Master Password khi tạo mới / đổi mật khẩu:**
  * Độ dài tối thiểu **12 ký tự**.
  * `zxcvbn` score `< 2`: **Chặn không cho tạo** (hiển thị lý do & gợi ý).
  * `zxcvbn` score `== 2`: Hiển thị cảnh báo vàng, yêu cầu người dùng tick xác nhận rủi ro mới cho phép tiếp tục.
  * `zxcvbn` score `>= 3`: Khuyến nghị đạt chuẩn.

### 5.5. Bảo Mật Clipboard & Auto-Lock & RAM Hygiene

* **Windows Clipboard Protection (`win32_clipboard.py`):**
  * Sử dụng `ctypes` Win32 API (`OpenClipboard`, `EmptyClipboard`, `SetClipboardData`, `CloseClipboard`).
  * Thiết lập các format loại trừ:
    * `ExcludeClipboardContentFromMonitorProcessing` (`DWORD(1)`)
    * `CanIncludeInClipboardHistory` = `DWORD(0)`
    * `CanUploadToCloudClipboard` = `DWORD(0)`
* **Smart Auto-Clear:**
  * Thời gian mặc định: **20 giây** (cấu hình trong `10–60 giây`).
  * Khi copy mật khẩu, lưu **`SHA-256` digest** của chuỗi vừa copy vào memory (không giữ bản sao plaintext trong timer).
  * Khi hết thời gian đếm ngược (hoặc khi Lock Vault): đọc nội dung clipboard hiện tại, băm SHA-256 và so sánh bằng `hmac.compare_digest`. Chỉ gọi `EmptyClipboard()` nếu khớp để tránh xóa nhầm dữ liệu người dùng vừa copy sau đó.
* **Auto-Lock & RAM Cleanup:**
  * Idle timeout mặc định: **5 phút** (cấu hình `1–30 phút`).
  * Tự động khóa ngay khi nhận sự kiện hệ thống Windows Session Lock (`WM_WTSSESSION_CHANGE` / `WTS_SESSION_LOCK`) hoặc Sleep (`WM_POWERBROADCAST` / `PBT_APMSUSPEND`).
  * Phím tắt khóa khẩn cấp: **`Ctrl + L`**.
  * Tùy chọn phụ: khóa khi minimize xuống System Tray.
  * Khi khóa: xóa `QAbstractTableModel` / text trong widget, hủy tham chiếu danh sách entry giải mã, ghi đè `0x00` lên `bytearray` chứa `DEK` bằng `ctypes.memset`, chạy `PRAGMA wal_checkpoint(TRUNCATE)` và đóng kết nối DB.

### 5.6. Backup & Export

* **Export / Import Encrypted Vault (`.vault`):**
  * Export: Dùng `sqlite3.Connection.backup()` + `wal_checkpoint(TRUNCATE)` tạo bản sao nguyên vẹn, tự chứa của file `.vault` đang mã hóa.
  * Import: Kiểm tra cấu trúc bảng `vault_meta`/`key_slots`/`entries` hợp lệ trước khi thêm vào danh sách Vault của người dùng.
* **Export Excel (`.xlsx`) — Tính năng phụ có cảnh báo đỏ:**
  * Hiển thị hộp thoại cảnh báo đỏ nêu rõ rủi ro xuất mật khẩu ra bảng tính.
  * Bắt buộc **nhập lại Master Password** để xác thực.
  * Cho phép nhập mật khẩu bảo vệ file `.xlsx` (mặc định gợi ý dùng mật khẩu mạnh riêng hoặc chính Master Password).
  * Tạo workbook bằng `openpyxl` (`Workbook(write_only=True)` + `WriteOnlyCell` ép `data_type='s'` và `number_format='@'` chống Excel formula injection) trực tiếp vào **`io.BytesIO()`**, mã hóa bằng **`msoffcrypto-tool`** (`OOXMLFile.encrypt`) sang file tạm `.tmp` trong **chính thư mục đích** rồi `os.replace` atomic (tuyệt đối không chạm `%TEMP%`).
  * Tự động xóa các buffer `BytesIO` / password khỏi RAM sau khi ghi xong.
* **Security Audit bất đồng bộ:** Tác vụ quét sức khỏe mật khẩu (`zxcvbn`, kiểm tra trùng lặp, kiểm tra quá hạn 365 ngày) tạo bản sao snapshot an toàn trên GUI thread, chạy trên `QThreadPool`, tự xóa plaintext trên snapshot ngay khi xong và hủy kết quả nếu Vault bị khóa trong lúc đang quét.

### 5.7. Giao diện người dùng, Theme, i18n & Phím tắt

* **Framework:** Thuần `PySide6-Essentials` (Qt6) + QSS Design Tokens (`dark.qss`, `light.qss`).
* **Đa ngôn ngữ:** Chuyển đổi trực tiếp giữa **Tiếng Việt (`vi`)** và **Tiếng Anh (`en`)** qua `i18n.t("key")` không cần khởi động lại app.
* **Bảo mật hiển thị, Xác thực theo hành động & Copy qua UI:**
  * Khung **Chi tiết tài khoản (`MainVaultView`)** hiển thị nhãn rõ cho từng trường (*Tên đăng nhập / Email, Mật khẩu, Mã 2FA TOTP, URL, Ghi chú bảo mật*), chip **Phân loại / Yêu thích / Tags**, và khối **Metadata** (*Ngày tạo, Cập nhật, Đổi mật khẩu, Thuật toán AEAD*).
  * Mật khẩu đã lưu luôn bị che dạng `••••••` và **không cho phép hiển thị lại dạng rõ** trên cả `MainVaultView` lẫn khi mở `EntryDialog` chỉnh sửa (chỉ cho phép bật/tắt con mắt với mật khẩu *mới* người dùng đang gõ hoặc mới sinh). Chặn bôi đen chuột, menu chuột phải, kéo thả và `Ctrl + C` thủ công trên bảng/chi tiết Vault để bắt buộc mọi thao tác copy đi qua các nút **UI Copy** (`Copy Mật khẩu`, `Copy Username`, `Copy Ghi chú`, `Copy TOTP`) gắn cờ Win32 chống `Win+V` và Smart Auto-Clear `20s`.
  * **Xác thực lại Key bắt buộc theo thao tác nhạy cảm (áp dụng mọi phiên Vault):** Thay đổi **Mật khẩu hoặc TOTP Secret** khi lưu `EntryDialog`, **Chuyển vào Thùng rác**, **Xóa vĩnh viễn** và **Dọn sạch Thùng rác** luôn yêu cầu xác thực lại **Master Password (+ Keyfile nếu bật 2FA)** mỗi lần thực hiện (không bỏ qua bởi cửa sổ Quick Unlock 2 phút hay phiên mở bằng Master Password).
  * **Hoàn tác / Khôi phục không cần xác thực lại Key:** Ngay sau khi chuyển vào Thùng rác, UI hiển thị thanh **Hoàn tác** (~10 giây) cho phép khôi phục 1 chạm, đồng thời nút **Khôi phục** trong Thùng rác luôn cho phép đưa tài khoản về trạng thái hoạt động mà không cần nhập lại key.
* **Phím tắt chuẩn:**
  * `Ctrl + F`: Focus ô tìm kiếm
  * `Ctrl + N`: Tạo tài khoản mới
  * `Ctrl + L`: Khóa Vault khẩn cấp

---

## 6. Lộ Trình Mở Rộng Sau MVP (Out of MVP v1.0 Scope)

### Phase 2 — v1.1

* **2FA cho Vault & Tài khoản:** Slot `keyfile` cho Vault unlock; tích hợp sinh mã **TOTP** (`RFC 6238`) 6 số cho từng tài khoản trong `VaultEntry` schema v2.
* **Cloud Sync (Google Drive):** OAuth 2.0 scope `drive.file`, đồng bộ file `.vault` đã mã hóa kèm so sánh timestamp/SHA-256 và xoay vòng **5 bản backup gần nhất** (tránh ghi đè mất dữ liệu khi xung đột).
* **Security Audit Dashboard:** Phát hiện mật khẩu yếu, mật khẩu dùng lại giữa nhiều tài khoản, mật khẩu quá hạn (ví dụ > 365 ngày theo `password_updated_at`).
* **Đa nền tảng (Phát triển thêm):** Mở rộng sang `.app`/`.dmg` (macOS) và `AppImage` (Linux) cùng adapter clipboard/session tương ứng sau khi hoàn thiện lộ trình Windows.

### Phase 3 — v2.0

* **Quick Unlock bằng Windows DPAPI (Mặc định Tắt) + Re-auth 2 phút (`120s`):**
  * Cờ cấp máy `vault.quick_unlock_enabled` trong `settings.json` **mặc định `false`** (kể cả khi di chuyển cấu hình cũ hoặc tồn tại tệp `.dpapi` cũ). Bật Quick Unlock trong Cài đặt bắt buộc hiện cảnh báo bảo mật và xác thực lại Master Password (+ Keyfile nếu bật 2FA); khi tắt hoặc khi khôi phục bằng Recovery Key / xoay vòng DEK sẽ thu hồi cả slot `quick_unlock` lẫn tệp `.dpapi` trên đĩa (đồng thời xóa `ctypes.memset` buffer đầu vào sau `CryptProtectData`).
  * Khi mở Vault qua Quick Unlock (`unlocked_via_quick_unlock = true`), mã **2FA TOTP** (`••••••`) và **Ghi chú bảo mật** bị che trên giao diện chi tiết, đồng thời thao tác xem TOTP/Ghi chú, mở **Chỉnh sửa (`EntryDialog`)**, hoặc sao chép mật khẩu / TOTP / Ghi chú bắt buộc xác thực Master Password lần đầu và cấp cửa sổ hiệu lực **2 phút (`120s`)**. Hết `120s`, giao diện tự động che lại toàn bộ bí mật và yêu cầu xác thực lại.
* **Webcam Face Quick Unlock (Optional Plugin):** Đóng gói tách rời dưới dạng optional module dùng `onnxruntime` + kiểm tra liveness (chớp mắt / xoay đầu), chỉ mở khóa slot `quick_unlock` (không thay thế Master Password hay Recovery Key).
