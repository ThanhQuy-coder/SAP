# SAP — Đặc Tả Kỹ Thuật & Bảo Mật Lõi Vault (SPEC)

* **Phiên bản tài liệu:** `1.3.0`
* **Tên dự án:** SAP (`src/sap`) — Phân hệ **Password Vault** trong nền tảng đa ứng dụng SAP
* **Lộ trình phát hành thực tế:** `V1.0` (Vault Baseline) → `V1.1` (Multi-App Platform + Notepad) → `V1.1.1` (Startup & Performance) → `V1.1.2` (Vault Security Tightening) → `V1.2.0` (Security Audit & Work Suite) → **`V1.3.0` (Security Surface Reduction `4ccdcd8`: gỡ bỏ `.xlsx`, TOTP, Face Auth, DPAPI Quick Unlock + hoàn thiện Keyfile 2FA UI)**
* **Tài liệu liên quan:** [SECURITY_AUDIT.md](SECURITY_AUDIT.md) • [NOTEPAD_SPEC.md](NOTEPAD_SPEC.md) • [ARCHITECTURE.md](ARCHITECTURE.md) • [ROADMAP_NOTEPAD.md](ROADMAP_NOTEPAD.md) • [CI_CD.md](CI_CD.md)

> [!NOTE]
> Từ phiên bản **`V1.1`** (và mở rộng tới **`V1.2.0`**), **SAP** phát triển thành nền tảng đa ứng dụng cục bộ gồm **Vault**, **Notepad Markdown**, **Dev Scratchpad** và **Work Scheduler**. Toàn bộ đặc tả kiến trúc Shell và các ứng dụng công việc được tách riêng tại [NOTEPAD_SPEC.md](NOTEPAD_SPEC.md) và [ARCHITECTURE.md](ARCHITECTURE.md). Tài liệu `SPEC.md` này là **nguồn chân lý tối cao (Source of Truth)** cho các bất biến mật mã và bảo mật của phân hệ **Vault**, vốn được **tách biệt tuyệt đối 100%** (Strict Zero-Bridge Isolation) khỏi mọi ứng dụng dưới `src/sap/apps/`.

---

## 1. Tổng Quan & Nguyên Tắc Cốt Lõi

**SAP Vault** là trình quản lý mật khẩu cục bộ (local-first, offline-first) hướng tới gọn nhẹ, tốc độ mở/tìm kiếm tức thì và bảo mật dựa trên kiến trúc mật mã chuẩn ngành thay vì che giấu giao diện hay mã nguồn.

### Nguyên tắc thiết kế bất biến

1. **Cryptography over Obscurity:** An toàn dữ liệu dựa vào `Argon2id` + `AEAD` (`AES-256-GCM` / `ChaCha20-Poly1305`) + Envelope Encryption (`DEK`/`KEK`).
2. **Zero Knowledge at Rest:** File `.vault` trên đĩa không chứa bất kỳ thông tin nhận diện tài khoản nào ở dạng rõ (kể cả tiêu đề, phân loại, tag hay mốc thời gian chỉnh sửa).
3. **Least Exposure in RAM & OS:** Giảm thiểu thời gian tồn tại của plaintext trong RAM, chủ động xóa khóa bằng `ctypes.memset`, chặn Windows Clipboard History (`Win + V`), và chỉ hỗ trợ sao lưu mã hóa `.vault` (đã loại bỏ hoàn toàn tính năng xuất Excel `.xlsx` để triệt tiêu nguy cơ tệp tạm `%TEMP%`).
   * Worker bỏ tham chiếu đến hàm và đối số trước khi phát kết quả hoặc lỗi. Python và Qt có thể giữ bản sao chuỗi nên không thể bảo đảm xóa vật lý mọi bản sao.
   * Khi khóa, SAP đóng hộp thoại tạo và khôi phục, thu hồi phiên chưa bàn giao và bỏ qua kết quả cũ. Tác vụ nền có thể tiếp tục đến khi hoàn tất. SAP khóa phiên trả về muộn trước khi cho phép xác thực tiếp. Đóng hộp thoại không hoàn tác dữ liệu đã ghi xuống đĩa.
   * Nếu không lưu được danh sách Vault gần đây, SAP ghi cảnh báo chung vào nhật ký và vẫn hiển thị phiên cùng bộ hẹn giờ tự khóa.
4. **Portable & Multi-Vault:** Mỗi Vault là một file `.vault` tự chứa (self-contained SQLite), dễ sao lưu, di chuyển và đồng bộ.
5. **Fail-Closed UI & Atomic Transitions:** Hủy hộp thoại nhập liệu nhạy cảm xóa sạch `DEK` chưa hoàn tất; mọi thao tác xoay vòng khóa/đổi thuật toán thực hiện copy-before-commit để bảo toàn trạng thái bộ nhớ nếu ghi DB lỗi.

---

## 2. Threat Model (Mô Hình Mối Đe Dọa)

### 2.1. Các kịch bản SAP bảo vệ (In-Scope)

| Kịch bản tấn công | Cơ chế phòng vệ của SAP |
| :--- | :--- |
| **Kẻ tấn công đánh cắp file `.vault` từ ổ cứng / USB / Cloud** | Toàn bộ payload tài khoản mã hóa AEAD bằng DEK 256-bit; DEK được bọc bởi KEK từ `Argon2id` (64 MiB, `t=3`, `p=4`), chống brute-force GPU offline. |
| **Phân tích cấu trúc DB hoặc phục hồi bản ghi đã xóa bằng hex editor** | Strict Blind Storage (chỉ lưu UUID, version, cipher_id, nonce, blob); bật `PRAGMA secure_delete=ON` ghi đè `0x00` các trang SQLite đã xóa. |
| **Tráo đổi, chèn hoặc rollback bản ghi trong file `.vault`** | Mỗi key slot và entry blob đều gắn `AAD` chứa `vault_id`, `entry_id`/`slot_id`, `record_version`, `cipher_id`. Mọi sửa đổi trái phép làm hỏng AEAD tag. |
| **Lộ mật khẩu qua Windows Clipboard History (`Win + V`) / Cloud Clipboard** | Gắn Win32 clipboard exclusion flags (`ExcludeClipboardContentFromMonitorProcessing`, `CanIncludeInClipboardHistory = 0`, `CanUploadToCloudClipboard = 0`) + Smart Auto-Clear mặc định 20s kèm kiểm tra SHA-256 (áp dụng đồng nhất cho cả nút Copy trong MainVaultView, RecoveryDialog, GeneratorDialog). |
| **Quên khóa Vault khi rời máy / ngủ máy** | Auto-Lock theo thời gian rảnh (mặc định 5 phút), tự khóa khi Windows Lock (`Win + L`) / Sleep, phím tắt khẩn cấp `Ctrl + L` / `Ctrl + Alt + L`; xóa sạch DEK `bytearray` trong RAM. |
| **Sao lưu & di chuyển kho mật khẩu** | Chỉ xuất/nhập tệp `.vault` mã hóa tự chứa qua `sqlite3.Connection.backup()`. Tính năng Xuất Excel (`.xlsx`) đã bị loại bỏ hoàn toàn để loại trừ rủi ro tạo tệp tạm plaintext trong `%TEMP%`. |
| **Xác thực khi thao tác ghi/xóa nhạy cảm** | Dù đang ở phiên mở khóa hợp lệ, mọi thao tác sửa mật khẩu tài khoản, chuyển vào Thùng rác, xóa vĩnh viễn và dọn sạch Thùng rác đều bắt buộc xác thực lại Master Password (+ Keyfile 2FA nếu bật) qua `SensitiveAuthDialog`. |

### 2.2. Giới hạn ngoài phạm vi (Out-of-Scope)

* Máy tính đang bị nhiễm **keylogger, rootkit, RAT hoặc malware có quyền đọc tiến trình cùng user** ngay tại thời điểm Vault đang ở trạng thái **Unlocked**.
* Tấn công brute-force nếu người dùng cố tình đặt Master Password yếu bất chấp cảnh báo/rào chắn của ứng dụng.
* Giả mạo file nhị phân ứng dụng trên máy không có cơ chế kiểm soát toàn vẹn OS (khi chưa ký số Code Signing).

### 2.3. Ranh giới tách biệt giữa Vault và các ứng dụng cùng hệ sinh thái (`V1.1+` → `V1.2.0`)

* Phân hệ `Vault` hoạt động như một module khép kín (`VaultModule`) bên trong `MainShellWindow`.
* Mọi module công việc dưới `src/sap/apps/` (**`notepad`**, **`scratchpad`**, **`scheduler`**) **không được phép truy cập** vào `UnlockedSession`, `DEK`, tệp `.vault`, hay `Win32ClipboardAdapter` bảo mật (`tests/security/test_platform_isolation.py` kiểm tra import trực tiếp bằng AST. Phép kiểm tra này không bao quát phụ thuộc gián tiếp hoặc quyền truy cập lúc chạy).
* Sự kiện khóa Vault (`Ctrl+L`, `Ctrl+Alt+L`, Vault idle timeout, `Win+L`, Sleep) chỉ xóa dữ liệu RAM và giao diện thuộc phạm vi `VaultModule`, đồng thời **không** xóa hay đóng tài liệu `.txt`/`.md` đang mở bên Notepad, Scratchpad hay lịch làm việc trong Work Scheduler.

---

## 3. Đặc Tả Mật Mã (Cryptographic Specification)

### 3.1. Kiến trúc Envelope Encryption (`DEK` / `KEK`)

Khi khởi tạo một Vault mới:

1. Sinh ngẫu nhiên **DEK** (Data Encryption Key) dài **32 bytes (256-bit)** bằng `secrets.token_bytes(32)`, giữ trong `bytearray(32)`.
2. Sinh **Master Password KEK** (`KEK_pw`, 32 bytes) bằng `Argon2id(master_password, salt_pw)` để bọc một bản sao của `DEK` vào slot `password`.
3. Sinh **Recovery Key** (xem mục 3.3), dẫn xuất **Recovery KEK** (`KEK_rec`, 32 bytes) bằng `Argon2id(recovery_key_normalized, salt_rec)` để bọc bản sao thứ hai của `DEK` vào slot `recovery`.
4. Nếu bật **Keyfile 2FA**: dẫn xuất bí mật kết hợp domain-separated `combine_password_and_keyfile(master_password, keyfile_bytes)` (`keyfile >= 32 bytes`), bọc DEK thật vào slot `keyfile` và ghi đè sentinel ngẫu nhiên vào slot `password` để chặn mở khóa thiếu Keyfile.
5. Hủy (zero out) `KEK_pw`, `KEK_rec`, `composite` ngay sau khi wrap/unwrap xong. Chỉ `DEK` (trong `bytearray`) được giữ trong session khi Vault đang mở khóa, và bị ghi đè `0x00` qua `ctypes.memset` ngay khi Lock/Exit hoặc khi hủy `CreateVaultDialog` / `RecoveryDialog` giữa chừng.

### 3.2. Key Derivation Function (KDF)

* **Thuật toán:** `Argon2id` (thư viện `argon2-cffi`, chuẩn RFC 9106).
* **Tham số mặc định (Baseline v1.0):**
  * `memory_cost`: `65536` KiB (**64 MiB**)
  * `time_cost`: `3` iterations
  * `parallelism`: `4` lanes
  * `hash_len`: `32` bytes (256-bit)
  * `salt`: `16` bytes ngẫu nhiên từ `secrets.token_bytes(16)` cho mỗi key slot (không tái sử dụng salt).
  * **Chống DoS & Hạ chuẩn (`V1.1.2+`):** `KdfParams` giới hạn trần an toàn (`8192 <= memory_cost <= 1048576`, `1 <= time_cost <= 32`, `1 <= parallelism <= 16`, `hash_len == 32`, từ chối kiểu `bool`), và mọi key slot mới tạo/re-wrap không được yếu hơn baseline (`64 MiB`, `t=3`, `p=4`).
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
* **Quy trình khôi phục:** Mở khóa bằng Recovery Key chỉ nhằm mở DEK; ứng dụng **bắt buộc người dùng đặt Master Password mới** (và tùy chọn xoay vòng DEK / cấp Recovery Key mới) ngay sau khi xác thực Recovery Key thành công. Nếu người dùng hủy dialog giữa chừng, session và `DEK` bị khóa/xóa ngay trong `reject()`.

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
* **Chuyển đổi thuật toán & Xoay vòng khóa an toàn (`V1.2.0`):**
  * **Đổi `default_cipher_id` trong Settings:** Áp dụng **lazy migration** hoặc bấm **"Re-encrypt All"** (chạy trên background thread). Trong `V1.2.0`, các `VaultEntry` được **clone bằng `dataclasses.replace`** để mã hóa trước khi gọi `replace_all_crypto()`, chỉ cập nhật `session` sau khi SQLite transaction commit thành công (bảo toàn 100% dữ liệu RAM nếu rollback).
  * **Đổi Master Password & Rotate DEK:** Mặc định chỉ re-wrap `DEK` trong slot `password` (hoặc `keyfile`). Khi chọn **"Rotate DEK"**, hệ thống sinh DEK 256-bit mới, clone & mã hóa lại toàn bộ `entries`, re-wrap các slot, tự động dọn sạch mọi slot `quick_unlock` legacy (nếu còn trong tệp `.vault` cũ) trong cùng SQLite transaction, và cấp Recovery Key mới.

---

## 4. Đặc Tả Lưu Trữ SQLite Blind Storage (`.vault`)

### 4.1. Cấu hình kết nối SQLite bắt buộc

Mỗi khi mở file `.vault`, `sqlite_repo.py` thực thi ngay các `PRAGMA`:

```sql
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA synchronous = FULL;
PRAGMA secure_delete = ON;
PRAGMA temp_store = MEMORY;
```

* **Tính tự chứa (Self-contained `.vault`):** Do `WAL` tạo file phụ `-wal` và `-shm`, ứng dụng bắt buộc gọi `PRAGMA wal_checkpoint(TRUNCATE);` khi Lock Vault, trước khi đóng kết nối, trước khi Export/Backup `.vault` (dùng `sqlite3.Connection.backup()` sang file đích rồi checkpoint).
* **Migration an toàn:** Quản lý schema qua `PRAGMA user_version`. Trước khi chạy bất kỳ migration nào làm tăng `user_version`, hệ thống tự động tạo bản sao dự phòng `<tên_vault>.vault.bak` (giữ nguyên dữ liệu mã hóa).
* **Bảo vệ chống xóa slot chính:** `SqliteVaultRepository.replace_all_crypto(..., delete_slot_types=...)` luôn từ chối `SlotType.PASSWORD` để tránh tự khóa vĩnh viễn Vault.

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

## 5. Đặc Tả Chức Năng & Ma Trận Kiểm Soát Bảo Mật

### 5.1. Quản lý Multi-Vault & Cấu hình cục bộ

* Cho phép **Tạo Vault mới**, **Mở file `.vault` bất kỳ**, **Chuyển đổi nhanh giữa các Vault gần đây**.
* Đường dẫn mặc định trên Windows: `%LOCALAPPDATA%\SAP\vaults\`.
* File cấu hình ứng dụng không nhạy cảm (`settings.json` tại `%LOCALAPPDATA%\SAP\config\`, Schema v2) chỉ lưu cấu hình giao diện/ứng dụng và danh sách đường dẫn Vault mở gần đây. **Không lưu bất kỳ mật khẩu hay khóa nào trong `settings.json`.** (Khóa `quick_unlock_enabled` cũ nếu tồn tại sẽ bị bỏ qua an toàn khi đọc.)

### 5.2. Schema Payload Tài Khoản (`VaultEntry` JSON)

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
  "deleted_at": null
}
```

* **`category`:** 5 slug dựng sẵn (`web`, `banking`, `game`, `work`, `secure_note`) + phân loại tùy chỉnh (`str`, khử trùng lặp không phân biệt hoa/thường theo phiên, lưu mã hóa hoàn toàn).
* **Soft-Delete & Permanent Delete:** Xóa thông thường gán `deleted_at` và mã hóa lại blob; Xóa vĩnh viễn / Empty Trash gom `DELETE` vào 1 transaction atomic bằng `executemany` với `PRAGMA secure_delete=ON`.
* **Batch AEAD & Read-Only Keyfile Inspection:** `build_aead_cipher` tái sử dụng ngữ cảnh AEAD gắn HMAC key-fingerprint theo lô; `inspect_keyfile_required` đọc SQLite chế độ `?mode=ro` không kích hoạt PRAGMA ghi để tự hiển thị ô chọn Keyfile trên `UnlockView`.
* **Tương thích ngược `.vault` cũ:** Payload JSON cũ có trường `"totp_secret"` được bỏ qua an toàn khi giải mã; slot `'quick_unlock'` legacy trong bảng `key_slots` được giữ trong ràng buộc DDL, bỏ qua khi `list_key_slots()`, và tự động xóa khi `replace_all_crypto()`.

### 5.3. Ma Trận Xác Thực Lại & Kiểm Soát Hiển Thị

| Hành động trong Vault | Quy tắc kiểm soát | Ghi chú bảo mật |
| :--- | :--- | :--- |
| Xem danh sách `title`, `category`, `username`, `url`, `notes` | Cho phép ngay sau khi mở khóa | Chỉ mục `_search_index` lưu RAM và tự hủy khi Lock |
| Hiển thị lại mật khẩu đã lưu | **CẤM hoàn toàn** | Cả ở `MainVaultView` lẫn `EntryDialog` (chỉ có mắt xem mật khẩu *mới* đang gõ) |
| Bôi đen chữ / Menu chuột phải / `Ctrl+C` thủ công | **Chặn hoàn toàn** | Bắt buộc dùng nút **UI Copy** qua `ClipboardService` (`Win+V` exclusion + mặc định `20s`) |
| Sửa **Mật khẩu đã lưu** khi lưu `EntryDialog` | **Re-auth mỗi lần** | Dùng `SensitiveAuthDialog` xác thực Master Password (+ Keyfile nếu bật 2FA) |
| **Chuyển vào Thùng rác**, **Xóa vĩnh viễn**, **Dọn sạch Thùng rác** | **Re-auth mỗi lần** | Kiểm tra `require_master_password` (+ Keyfile 2FA) ngay trước khi ghi DB |
| **Hoàn tác (~10s)** / **Khôi phục từ Thùng rác** | Không cần Re-auth | Khôi phục tức thì trạng thái hoạt động trước đó |

### 5.4. Bộ Sinh Mật Khẩu & Chính Sách Độ Mạnh

* **Password Generator (`secrets` CSPRNG):** Sinh ngẫu nhiên `8–128` ký tự (tối thiểu 1 ký tự mỗi tập đã bật, xáo trộn Fisher-Yates bằng `secrets.randbelow`) hoặc Diceware Passphrase (`4–10` từ trong `2,048` từ tiếng Anh). Từ **`V1.2.0`**, nút Copy trên `GeneratorDialog` luôn đi qua callback `ClipboardService` (gắn cờ chống `Win+V` + Smart Auto-Clear mặc định `20s`), và nút đóng/Cancel gọi `clear_sensitive_ui()`.
* **Master Password Policy (`zxcvbn`):** Tối thiểu `12` ký tự; điểm `< 2` bị chặn; điểm `== 2` yêu cầu xác nhận rủi ro; điểm `>= 3` đạt chuẩn.

### 5.5. Bảo Mật Clipboard, RAM Hygiene & Auto-Lock

* **Windows Clipboard Protection (`win32_clipboard.py`):** Thiết lập `ExcludeClipboardContentFromMonitorProcessing = 1`, `CanIncludeInClipboardHistory = 0`, `CanUploadToCloudClipboard = 0`.
* **Smart Auto-Clear (`10–60s`, mặc định `20s`):** Chỉ giữ **`SHA-256` digest** trong timer; khi hết giờ hoặc Lock Vault, đối chiếu bằng `hmac.compare_digest` trước khi gọi `EmptyClipboard()`. Nếu gặp `ClipboardError`, giữ digest và kiểm tra lại sau mỗi giây khi SAP còn chạy. Khi nội dung thay đổi, bỏ digest và giữ nội dung mới. Phím `Ctrl+Alt+L` có phạm vi cửa sổ SAP.
* **Auto-Lock:** Rảnh `5` phút (cấu hình `1–30` phút), khóa ngay trên Windows Lock (`WM_WTSSESSION_CHANGE`) / Sleep (`WM_POWERBROADCAST`), hoặc `Ctrl+L` / `Ctrl+Alt+L` / Minimize (tùy chọn).
* **Hủy phiên hộp thoại (`V1.2.0`):** `SettingsDialog` xóa sạch các ô mật khẩu khi `reject()`/`accept()`; `CreateVaultDialog` và `RecoveryDialog` khóa và xóa trắng `DEK` (`ctypes.memset`) ngay nếu bị đóng trước khi hoàn tất.

### 5.6. Sao Lưu `.vault` & Google Drive Sync (Adapter Lõi)

* **Export / Import `.vault`:** Export checkpoint nguồn đang mở. Import vào thư mục đích mở nguồn ở chế độ chỉ đọc. Cả hai dùng SQLite Backup API để lấy cả giao dịch đã commit trong WAL, checkpoint tệp tạm rồi thay thế nguyên tử. Nếu không truyền thư mục đích, Import chỉ kiểm tra và trả đường dẫn. Khi chuyển máy hãy dùng Export, vì sao chép riêng tệp chính đang mở có thể bỏ sót WAL. **Tính năng Export Excel (`.xlsx`) đã bị loại bỏ hoàn toàn** sau đánh giá bảo mật ngày `20/12/2026` (`FINDING-01`).
* **Google Drive Sync (`gdrive_sync.py`):** *Trạng thái: Core/Adapter sẵn sàng, chưa nối giao diện người dùng (UI Pending).* OAuth 2.0 PKCE + scope tối thiểu `drive.file`, xoay vòng 5 bản backup, escape dấu `\` và `'`, URL-encode `file_id`, ép whitelist URL (`https://` hoặc loopback `http://127.0.0.1|localhost|::1`), và `flush()` + `os.fsync()` khi tải `.vault`.
* **Logging & IPC:** `SecretRedactionFilter` chặn cả các khóa nhạy cảm (giữ cả khóa cũ phòng thủ chiều sâu); `SingleInstanceBridge` kiểm tra giới hạn cổng TCP `1..65535` và trần `50` tệp mỗi lần gửi IPC.

---

## 6. Trạng Thái Tính Năng Hiện Hành

* **Hoàn thiện end-to-end (Core → UI):**
  * **Keyfile 2FA** (sinh Keyfile 64-byte CSPRNG, bật/tắt trong `SettingsDialog`, tự phát hiện read-only và chọn Keyfile trên `UnlockView`, giới hạn kích thước `[32 B, 16 MiB]` và đọc trên worker thread), **Security Audit Dashboard** chạy nền `QThreadPool`, **Xác thực lại Master Password (+ Keyfile)** qua `SensitiveAuthDialog`, và toàn bộ gia cố bảo mật `V1.2.0` ([SECURITY_AUDIT.md](SECURITY_AUDIT.md)).
* **Core/Adapter sẵn sàng (UI Pending):**
  * **Google Drive Sync** (`SyncService`, `GoogleDriveSyncAdapter` — chưa gắn UI).
* **Đã loại bỏ (tinh gọn bề mặt tấn công ngày `20/12/2026`):**
  * **Export Excel (`.xlsx`)** (`openpyxl` + `msoffcrypto-tool`), **TOTP (RFC 6238)**, **Face Auth Plugin**, và **Windows DPAPI Quick Unlock**.
* **Lộ trình phát triển thêm:**
  * Mở rộng đa nền tảng `.app`/`.dmg` (macOS) và `AppImage` (Linux) trên cơ sở adapter clipboard/session tương ứng.
