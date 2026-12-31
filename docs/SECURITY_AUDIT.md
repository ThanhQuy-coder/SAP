# SAP Vault — Báo Cáo Kiểm Toán & Gia Cố Bảo Mật (`SECURITY_AUDIT`)

> Báo cáo lịch sử V1.2.0. Excel và DPAPI Quick Unlock đã được gỡ trong V1.3.0. Xem [đặc tả hiện hành](SPEC.md) và [luồng khóa Vault](ARCHITECTURE.md).

* **Phiên bản áp dụng:** `V1.2.0`
* **Ngày kiểm toán:** `18/12/2026`
* **Phạm vi kiểm tra:** Toàn bộ lõi mật mã, lưu trữ SQLite Blind Storage, xử lý RAM/Clipboard/DPAPI, dịch vụ ứng dụng Vault, Export/Cloud Sync, IPC và giao diện nhập liệu nhạy cảm (`src/sap/core/`, `src/sap/application/`, `src/sap/infrastructure/`, `src/sap/presentation/views/`, `src/sap/platform/ipc.py`).
* **Tham chiếu chuẩn:** [SPEC.md](SPEC.md) • [ARCHITECTURE.md](ARCHITECTURE.md) • [GEMINI.md](../GEMINI.md)

---

## 1. Tóm Tắt Điều Hành (Executive Summary)

Đợt kiểm toán bảo mật chuyên sâu chuẩn bị phát hành **`SAP V1.2.0`** đã rà soát toàn bộ bề mặt tấn công cục bộ (local threat surface) của phân hệ **SAP Vault** và xác nhận **các nền tảng mật mã cốt lõi đều vững chắc**: `Argon2id` kèm trần chống DoS/hạ chuẩn, `AES-256-GCM` / `ChaCha20-Poly1305` với nonce 12-byte từ `secrets` và `AAD` chuẩn hóa, SQLite Blind Storage (`secure_delete=ON`, `WAL`), DPAPI Quick Unlock mặc định tắt và re-auth theo thao tác.

Tuy nhiên, quá trình rà soát mã nguồn phát hiện **6 điểm hở kỹ thuật thực tế** ở tầng luồng UI, giao dịch DB phức hợp, Export/Sync và lọc log. **Cả 6 phát hiện đã được khắc phục triệt để trong `V1.2.0`** kèm bộ kiểm thử hồi quy chuyên biệt tại [test_v120_security_audit.py](../tests/security/test_v120_security_audit.py).

---

## 2. Chi Tiết 6 Phát Hiện & Bản Vá Đã Triển Khai

### `AUDIT-01` (Trung bình) — Nút Copy trong Password Generator chưa đi qua Smart Auto-Clear 20s

* **Tệp ảnh hưởng:** [generator_dialog.py](../src/sap/presentation/views/generator_dialog.py), [entry_dialog.py](../src/sap/presentation/views/entry_dialog.py), [vault_module.py](../src/sap/platform/vault_module.py)
* **Nguyên nhân gốc:** Khi người dùng mở *Bộ sinh mật khẩu* và bấm **Sao chép**, mật khẩu mới sinh được copy với cờ Win32 `CanIncludeInClipboardHistory = 0`, nhưng **không** kích hoạt bộ đếm Smart Auto-Clear `20s` của `VaultModule` / `EntryDialog`, khiến mật khẩu mới sinh có thể tồn tại lâu hơn trong Clipboard. Ngoài ra, đóng/hủy `GeneratorDialog` chưa xóa trường hiển thị mật khẩu.
* **Biện pháp khắc phục:**
  * Bổ sung callback `on_copy_secret` cho `GeneratorDialog` và nối trực tiếp tới bộ đếm Smart Auto-Clear từ cả `VaultModule` và `EntryDialog`.
  * Bổ sung `clear_sensitive_ui()` và ghi đè `reject()` trên `GeneratorDialog` để xóa trắng chuỗi mật khẩu đã sinh khi đóng hộp thoại.

### `AUDIT-02` (Trung bình) — Hủy `CreateVaultDialog` hoặc `RecoveryDialog` giữa chừng để lại `DEK` mở trong RAM

* **Tệp ảnh hưởng:** [create_vault_dialog.py](../src/sap/presentation/views/create_vault_dialog.py), [recovery_dialog.py](../src/sap/presentation/views/recovery_dialog.py)
* **Nguyên nhân gốc:** Nếu người dùng vừa khởi tạo Vault mới (đã sinh `created_result.session`) hoặc xác minh Recovery Key thành công (đã giải mã `recovered_session`) nhưng đóng hộp thoại (`Esc` / nút `X` / `Cancel`) trước khi hoàn tất bước cuối, session và `DEK` chưa được gọi `auth.lock()` để xóa `bytearray` bằng `ctypes.memset`, đồng thời ô nhập liệu mật khẩu/key chưa được dọn sạch.
* **Biện pháp khắc phục:**
  * Bổ sung `clear_sensitive_ui()` và override `reject()` trên cả `CreateVaultDialog` lẫn `RecoveryDialog` để khóa & ghi đè `0x00` vào `DEK` của session chưa hoàn tất và xóa sạch các ô mật khẩu / Recovery Key.

### `AUDIT-03` (Cao) — Export Excel & Đổi mật khẩu thiếu luồng Keyfile 2FA và lọc ký tự điều khiển XML

* **Tệp ảnh hưởng:** [backup_service.py](../src/sap/application/backup_service.py), [excel_exporter.py](https://github.com/ThanhQuy-coder/SAP/blob/cb95fa090d3aedc9a42e914aa928475ccf68c99e/src/sap/infrastructure/excel/excel_exporter.py), [settings_dialog.py](../src/sap/presentation/views/settings_dialog.py)
* **Nguyên nhân gốc:**
  1. Nếu Vault có bật **Keyfile 2FA**, `BackupService.export_protected_excel()` và nút Export Excel / Đổi Master Password trong `SettingsDialog` chưa truyền `keyfile_bytes`, khiến thao tác hợp lệ bị lỗi hoặc không thống nhất.
  2. Ghi chú chứa ký tự điều khiển XML 1.0 bất hợp lệ (như `\x00`, `\x07`, `\x1f`) làm `openpyxl` báo lỗi ở tầng thấp, có nguy cơ rò thông báo ngoại lệ thô hoặc làm hỏng Export.
  3. Cần kiểm tra độ dài tối thiểu mật khẩu bảo vệ `.xlsx` ở UI (`>= 8` ký tự), chặn worker callback sau khi Vault đã khóa và xóa input mật khẩu khi `SettingsDialog` đóng.
* **Biện pháp khắc phục:**
  * Truyền `keyfile_bytes` xuyên suốt `SettingsDialog` ↔ `BackupService` ↔ `AuthService.verify_master_password()`.
  * Lọc regex `[\x00-\x08\x0b\x0c\x0e-\x1f]` trước khi ghi ô `WriteOnlyCell` (vẫn bảo toàn tuyệt đối các chuỗi mật khẩu thật như `=FormulaLookalike#99!`), đồng thời chuẩn hóa thông báo `ExportError` an toàn không mang secret.
  * Bắt buộc mật khẩu `.xlsx >= 8` ký tự ở UI, kiểm tra session locked trong worker callbacks, và gọi `clear_sensitive_ui()` trong `SettingsDialog.reject()`/`accept()`.

### `AUDIT-04` (Cao) — Rủi ro bán phần (Rollback Mutation) & Xóa Slot chưa nguyên tử khi Xoay vòng DEK

* **Tệp ảnh hưởng:** [repository.py](../src/sap/core/interfaces/repository.py), [sqlite_repo.py](../src/sap/infrastructure/database/sqlite_repo.py), [auth_service.py](../src/sap/application/auth_service.py)
* **Nguyên nhân gốc:**
  1. Trong `switch_default_cipher(..., reencrypt_all=True)` và `_apply_password_update(..., rotate_dek=True)`, `record_version` và `cipher_id` trên các object `VaultEntry` đang giữ trong `UnlockedSession` bị sửa *trước* khi `replace_all_crypto()` commit xuống SQLite — nếu transaction SQLite thất bại, trạng thái RAM bị lệch so với đĩa.
  2. Khi xoay vòng DEK, việc xóa slot `quick_unlock` thực hiện tách rời ngoài transaction `replace_all_crypto()`, và cửa sổ re-auth `120s` chưa bị vô hiệu hóa ngay.
  3. Trong `enable_quick_unlock()`, nếu ghi `QUICK_UNLOCK` vào DB thành công nhưng `Win32DpapiQuickUnlockStore.protect_secret()` thất bại, slot rác còn sót trong DB.
* **Biện pháp khắc phục:**
  * Bổ sung tham số `delete_slot_types: Sequence[SlotType] = ()` (có khóa an toàn cấm xóa `SlotType.PASSWORD`) vào `replace_all_crypto()` để thu hồi `QUICK_UNLOCK`/`KEYFILE` **bên trong cùng một SQLite transaction `BEGIN IMMEDIATE`**.
  * Clone `VaultEntry` bằng `dataclasses.replace()` trước khi mã hóa hàng loạt; chỉ ghi lại vào `UnlockedSession` **sau khi** SQLite commit thành công.
  * Gọi `session.invalidate_sensitive_reauth()` sau khi cập nhật Master Password / xoay DEK.
  * Bọc `quick_port.protect_secret()` trong `try/except` để rollback ngay `delete_key_slot(SlotType.QUICK_UNLOCK)` nếu lỗi OS DPAPI xảy ra.

### `AUDIT-05` (Trung bình) — Làm cứng Google Drive Query Escaping, URL Allowlist & File Sync

* **Tệp ảnh hưởng:** [gdrive_sync.py](../src/sap/infrastructure/cloud/gdrive_sync.py)
* **Nguyên nhân gốc:** Tên vault đưa vào tham số tìm kiếm `q` của Google Drive mới escape `'` mà chưa escape `\`, `file_id` nối trực tiếp vào URL chưa `quote`, thiếu kiểm tra allowlist giao thức URL (`https://` / loopback `http://`) trước khi mở request, và `download_vault()` chưa gọi `flush()` + `os.fsync()` trước `os.replace()`.
* **Biện pháp khắc phục:** Escape `\` trước `'` trong truy vấn Drive, `urllib.parse.quote(file_id, safe="")`, bổ sung `_validate_request_url()` chỉ cho phép `https://` (hoặc loopback thử nghiệm) và ép `flush()` + `os.fsync()` khi tải file `.vault`.

### `AUDIT-06` (Thấp) — Mở rộng bộ lọc Redaction Log & Giới hạn IPC Validation

* **Tệp ảnh hưởng:** [logging_config.py](../src/sap/infrastructure/security/logging_config.py), [ipc.py](../src/sap/platform/ipc.py)
* **Nguyên nhân gốc:** `SENSITIVE_KEYS` trong `SecretRedactionFilter` cần bao phủ thêm các trường `totp_secret`, `keyfile`, `token`, `access_token`, `authorization`, `passphrase`, `quick_secret`; `SingleInstanceBridge` cần kiểm tra chặt phạm vi cổng `1..65535` và giới hạn số lượng file nhận qua một gói IPC (`<= 50`) để tránh phình payload.
* **Biện pháp khắc phục:** Mở rộng danh sách `SENSITIVE_KEYS` và bổ sung ràng buộc kiểm tra cổng TCP + cắt ngưỡng `files[:50]` trong `ipc.py`.

---

## 3. Bảng Kiểm Chứng Cô Lập & Kiểm Soát Mật Mã

| Hạng mục kiểm soát | Trạng thái | Cơ chế kiểm chứng tự động |
| :--- | :---: | :--- |
| **Strict Zero-Bridge Isolation** (`Vault` ↔ `Notepad` / `Scratchpad` / `Scheduler`) | **Đạt** | [test_platform_isolation.py](../tests/security/test_platform_isolation.py) (AST + Runtime Lock Isolation) |
| **Pure Python `core/` & `apps/*/core/`** (Zero Qt / SQLite / OS I/O) | **Đạt** | [test_platform_isolation.py](../tests/security/test_platform_isolation.py) + `mypy --strict` |
| **SQLite Blind Storage & Chống lộ plaintext** | **Đạt** | [test_blind_storage_leaks.py](../tests/security/test_blind_storage_leaks.py) |
| **Clipboard chống `Win+V` & Smart Auto-Clear SHA-256 + `ctypes.memset`** | **Đạt** | [test_clipboard_and_ram_hygiene.py](../tests/security/test_clipboard_and_ram_hygiene.py) |
| **Toàn bộ 6 phát hiện `AUDIT-01` .. `AUDIT-06`** | **Đạt** | [test_v120_security_audit.py](../tests/security/test_v120_security_audit.py) |
| **Zero-Temp OOXML Excel Export & End-to-End Flow** | **Đạt** | [test_backup_and_excel.py](../tests/integration/test_backup_and_excel.py) + [test_end_to_end_security_audit.py](../tests/security/test_end_to_end_security_audit.py) |

---

## 4. Kết Quả Kiểm Định & Độ Phủ (Verified Metrics — `V1.2.0`)

*(Số liệu đo thực tế với `QT_QPA_PLATFORM=offscreen`)*:

* **Static Analysis:** `ruff check .`, `ruff format --check .` (`205 files`), `mypy src tests packaging/build.py` (`185 source files`) — **0 errors**.
* **Test Suite (`QT_QPA_PLATFORM=offscreen`):** **`184 / 184 passed`** (`tests/unit`, `tests/security`, `tests/integration` — bao gồm `68/68` integration tests).
* **Code Coverage Gate (`>= 95%`):**
  * `src/sap/core/crypto`: **`100.00%`** (`237 / 237` statements)
  * `src/sap/infrastructure/database`: **`100.00%`** (`303 / 303` statements)
  * **Tổng hợp gate:** **`100.00%`** (`540 / 540` statements)
* **Portable Build Security (`--onedir` + `--smoke`):** `dist/SAP` **`76.90 MB`** giải nén, `dist/SAP-win64-portable.zip` **`32.19 MB`** (`< 60 MB`), `SAP.exe --smoke` **passed cleanly**.
