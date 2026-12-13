# SAP — Secure Local Password Manager

**SAP** là trình quản lý mật khẩu cục bộ (local-first, Windows 10/11-first) viết bằng Python 3.12+ và PySide6 (Qt6), đặt trọng tâm vào bảo mật mật mã chuẩn ngành:

* **Envelope Encryption:** `DEK` 256-bit lưu trong `bytearray`, bọc bởi `KEK` dẫn xuất từ `Argon2id` (`64 MiB`, `t=3`, `p=4`) và `Recovery Key` (32 ký tự Crockford Base32).
* **AEAD Crypto Agility:** Chỉ hỗ trợ `AES-256-GCM` (mặc định) và `ChaCha20-Poly1305`, mỗi bản ghi có `nonce` 96-bit riêng và `AAD` chống tráo đổi/rollback.
* **SQLite Blind Storage:** Toàn bộ trường nhạy cảm (`title`, `category`, `tags`, `username`, `password`, `url`, `notes`, timestamps, `deleted_at`) nằm trong `encrypted_blob`, bật `PRAGMA secure_delete=ON` và `WAL` checkpoint.
* **OS & RAM Hygiene:** Chặn Windows Clipboard History (`Win + V`), Smart Auto-Clear theo SHA-256, Auto-Lock và ghi đè `0x00` vùng nhớ `DEK` khi khóa.

## Tài liệu thiết kế

* [Đặc tả kỹ thuật & bảo mật (SPEC)](docs/SPEC.md)
* [Kiến trúc hệ thống (ARCHITECTURE)](docs/ARCHITECTURE.md)
* [Lộ trình phát triển (ROADMAP)](docs/ROADMAP.md)
* [Quy tắc AI Agent](GEMINI.md)

## Khởi chạy môi trường phát triển (`uv`)

```powershell
uv sync
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run pytest
```
