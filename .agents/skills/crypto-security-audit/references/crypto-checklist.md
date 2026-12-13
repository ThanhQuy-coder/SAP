# Checklist Kiểm Toán Mật Mã & An Toàn Bộ Nhớ (SAP)

## 1. Whitelist & Primitive Cấm

* **Được phép:**
  * AEAD: `AESGCM` (`aes-256-gcm`), `ChaCha20Poly1305` (`chacha20-poly1305`) từ `cryptography.hazmat.primitives.ciphers.aead`.
  * KDF: `argon2.low_level.hash_secret_raw(..., type=Type.ID)` từ `argon2-cffi`.
  * CSPRNG: `secrets.token_bytes`, `secrets.randbelow`, `secrets.choice`.
  * Constant-time compare: `hmac.compare_digest`.
* **Nghiêm cấm:**
  * `random.*`, `hashlib.md5`, `hashlib.sha1` (cho mục đích bảo mật), `AES-ECB`, `DES`, `3DES`, `RC4`, mã hóa không kèm xác thực (unauthenticated CBC/CTR).

## 2. Envelope Encryption & AAD

* `DEK` 256-bit lưu trong `bytearray(32)`. Không chuyển `DEK` thành `bytes` lâu dài hoặc `str` hex/base64 trong session.
* Key Slot AAD (UTF-8):
  `f"sap:v1:keyslot:{vault_id}:{slot_id}:{slot_type}:{cipher_id}".encode("utf-8")`
* Entry Blob AAD (UTF-8):
  `f"sap:v1:entry:{vault_id}:{entry_id}:{record_version}:{cipher_id}".encode("utf-8")`
* Recovery Key:
  * Bảng chữ cái Crockford Base32: `0123456789ABCDEFGHJKMNPQRSTVWXYZ` (32 ký tự = 160-bit từ 20 bytes CSPRNG).
  * Chuẩn hóa input: xóa khoảng trắng/dấu `-`, `.upper()`, ánh xạ `O->0`, `I->1`, `L->1`.

## 3. Vệ Sinh RAM, Log & File Tạm

* Mọi hàm sử dụng `KEK` hoặc password buffer phải đặt lệnh xóa trong `try ... finally`.
* `ctypes_memory.py` gọi `ctypes.memset(ctypes.addressof((ctypes.c_char * n).from_buffer(buf)), 0, n)` khi `len(buf) > 0` (sau đó gọi `buf.clear()` nếu thích hợp, nhưng giữ tham chiếu gốc đã ghi đè `0x00`).
* Không đưa mật khẩu, recovery key, salt, nonce, hay nội dung entry vào `raise SapError(...)` hoặc `logger.*`.
* Khi ghi file mới/backup/export: tạo file tạm ở **cùng thư mục đích**, `flush()` + `os.fsync()`, sau đó `os.replace(tmp_path, target_path)`.

## 4. Win32 Clipboard & Excel Export

* Win32 Clipboard formats cần đăng ký qua `RegisterClipboardFormatW`:
  * `ExcludeClipboardContentFromMonitorProcessing` (bất kỳ global block non-null hợp lệ, đặt `DWORD(1)`).
  * `CanIncludeInClipboardHistory` (đặt `DWORD(0)`).
  * `CanUploadToCloudClipboard` (đặt `DWORD(0)`).
  * Kiểm chứng bằng `pytest` mock / integration trên Windows 10/11 trong M2.
* Smart Auto-Clear chỉ giữ `hashlib.sha256(secret.encode("utf-8")).digest()` trong memory.
* Excel Export: dùng `openpyxl.Workbook.save(bio)` với `bio = io.BytesIO()`, reset `bio.seek(0)`, gọi `OOXMLFile(bio).encrypt(export_password, out_file)`.
