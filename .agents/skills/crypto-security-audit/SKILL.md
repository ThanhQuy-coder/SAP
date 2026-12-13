---
name: crypto-security-audit
description: >-
  Enforces SAP's cryptographic invariants, envelope encryption (DEK/KEK), Argon2id KDF,
  AEAD cipher agility, RAM hygiene, Win32 clipboard security, and zero-temp Excel export.
  Use when implementing or reviewing any code in core/crypto, core/password,
  application/auth_service, clipboard_service, backup_service, os_clipboard, os_security, or excel.
---

# Crypto & Security Audit (SAP)

Áp dụng skill này mỗi khi viết mới, sửa đổi hoặc review mã nguồn liên quan đến mật mã, quản lý khóa trong RAM, clipboard, bộ sinh mật khẩu hoặc export dữ liệu nhạy cảm. Chi tiết checklist kiểm tra đối chiếu xem tại [crypto-checklist.md](./references/crypto-checklist.md).

## Quy trình bắt buộc khi thay đổi code bảo mật

1. **Kiểm tra ranh giới tầng `core/`:**
   * Đảm bảo `src/sap/core/` không import `PySide6`, `sqlite3`, `ctypes`, `openpyxl`, hay `msoffcrypto`.
   * Mọi thao tác ghi đè RAM mức OS (`ctypes.memset`, `VirtualLock`) đi qua `MemoryWiperPort`.
2. **Kiểm tra thuật toán & tham số chuẩn:**
   * Chỉ sử dụng AEAD trong whitelist: `aes-256-gcm` và `chacha20-poly1305`.
   * KDF chỉ dùng `Argon2id` (`argon2-cffi`) với baseline mặc định `memory_cost=65536`, `time_cost=3`, `parallelism=4`, `hash_len=32`, `salt_len=16`.
   * Sinh số ngẫu nhiên (DEK, salt, nonce, password, recovery key) chỉ dùng `secrets` (CSPRNG).
3. **Kiểm tra Nonce & AAD:**
   * Sinh nonce **12 bytes mới hoàn toàn** (`secrets.token_bytes(12)`) cho **mỗi lần** mã hóa hoặc re-wrap.
   * Bắt buộc gắn canonical AAD (`sap:v1:keyslot:...` hoặc `sap:v1:entry:...`) để chống tráo/rollback bản ghi.
4. **Kiểm tra RAM, Clipboard & Excel Export:**
   * `DEK` giữ trong `bytearray(32)` và xóa bằng `wipe()` ngay khi Lock/Exit; `KEK` và `password_buf` phải xóa ngay trong khối `finally` sau `wrap`/`unwrap`.
   * So sánh hash/digest nhạy cảm phải dùng `hmac.compare_digest`.
   * Win32 Clipboard phải set `ExcludeClipboardContentFromMonitorProcessing` và `CanIncludeInClipboardHistory = 0`; auto-clear kiểm tra SHA-256 trước khi `EmptyClipboard()`.
   * Excel Export chỉ tạo trong `io.BytesIO()` + `msoffcrypto-tool`, ghi qua file `.tmp` tại thư mục đích rồi `os.replace()` — tuyệt đối không ghi file plaintext ra `%TEMP%`.
5. **Xác minh bắt buộc (Validation):**
   * Chạy bộ kiểm định:
     * `uv run ruff check src tests`
     * `uv run mypy src tests`
     * `uv run pytest tests/unit tests/security --cov=src/sap/core/crypto --cov-fail-under=95`
   * Đối với Excel Export, bắt buộc có test giải mã ngược (round-trip decrypt) bằng `msoffcrypto-tool` và khẳng định thư mục tạm hệ thống không phát sinh file `.xlsx`.
