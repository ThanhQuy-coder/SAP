# Schema SQLite & Quy Trình Migration (SAP)

## 1. PRAGMA Bắt Buộc Khi Khởi Tạo Kết Nối

```sql
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA synchronous = FULL;
PRAGMA secure_delete = ON;
PRAGMA temp_store = MEMORY;
PRAGMA busy_timeout = 5000;
```

## 2. Schema DDL Chuẩn (`PRAGMA user_version = 1`)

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

## 3. Quy Tắc Migration (`user_version`)

1. Đọc `PRAGMA user_version`.
2. Nếu `current_version > SUPPORTED_SCHEMA_VERSION`: raise `StorageError` (không mở file bằng bản app cũ hơn DB để tránh hỏng dữ liệu).
3. Nếu `0 < current_version < SUPPORTED_SCHEMA_VERSION`:
   * Tạo bản sao dự phòng `<vault_path>.bak` thông qua `sqlite3.Connection.backup()`.
   * Chạy từng bước `v -> v + 1` trong transaction `BEGIN IMMEDIATE`.
   * Cập nhật `PRAGMA user_version = <new_version>`.
   * Chạy `PRAGMA wal_checkpoint(TRUNCATE)`.

## 4. Kiểm Tra File `.vault` Khi Import

Trước khi nhận file `.vault` nhập từ bên ngoài:
* Kiểm tra magic header SQLite (`SQLite format 3\x00`).
* Mở kết nối read-only (`?mode=ro` URI) kiểm tra sự tồn tại của `vault_meta`, `key_slots`, `entries` và ít nhất 1 `password` slot hợp lệ trước khi cho phép thêm vào danh sách Vault.
