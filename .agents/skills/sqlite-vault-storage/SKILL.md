---
name: sqlite-vault-storage
description: >-
  Enforces SAP's SQLite Blind Storage design, WAL/secure_delete PRAGMAs, AAD-bound
  encrypted blobs, atomic transactions, WAL checkpoints on lock/backup, and schema migrations.
  Use when creating or editing infrastructure/database, repository interfaces, or .vault backup/import code.
---

# SQLite Blind Storage & Migration (SAP)

Áp dụng skill này khi làm việc với file `.vault`, `SqliteVaultRepository`, schema DDL, migration hoặc `BackupService`. Chi tiết DDL và quy chuẩn SQL xem tại [schema-and-migrations.md](./references/schema-and-migrations.md).

## Quy trình bắt buộc khi thao tác tầng Database

1. **Áp dụng đúng PRAGMA khi mở kết nối:**
   * Ngay sau `sqlite3.connect(...)`, chạy: `foreign_keys = ON`, `journal_mode = WAL`, `synchronous = FULL`, `secure_delete = ON`, `temp_store = MEMORY`.
2. **Bảo vệ Blind Storage tuyệt đối:**
   * Không bao giờ thêm cột plaintext vào bảng `entries` cho `title`, `category`, `tags`, `username`, `password`, `url`, `notes`, `favorite`, timestamps hay `deleted_at`.
   * Mọi câu lệnh SQL dùng placeholder `?` (parameterized query); cấm nội suy chuỗi f-string.
3. **An toàn đồng thời & Transaction:**
   * Bọc mọi thao tác đọc/ghi trong `threading.RLock` của repository và dùng `BEGIN IMMEDIATE` cho transaction ghi.
   * Tăng `record_version` mỗi khi cập nhật `entries` để chống rollback attack qua AAD.
4. **Tính tự chứa (Self-Contained `.vault`) & Migration:**
   * Gọi `PRAGMA wal_checkpoint(TRUNCATE);` trước khi `close()`, trước khi `Lock Vault`, và trước/sau khi Export/Backup.
   * Export `.vault` dùng `sqlite3.Connection.backup()` thay vì copy file thô khi kết nối đang mở.
   * Trước khi nâng cấp `PRAGMA user_version`, tạo bản sao `<file>.vault.bak` bằng `backup()` và chạy migration trong 1 transaction.
5. **Xác minh bắt buộc (Validation):**
   * `uv run mypy src tests`
   * `uv run pytest tests/integration tests/security -k "database or vault or sqlite"`
   * Đảm bảo security test quét byte thô file `.vault` xác nhận không rò plaintext cả trước và sau khi xóa vĩnh viễn bản ghi.
