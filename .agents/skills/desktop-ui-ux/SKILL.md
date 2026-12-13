---
name: desktop-ui-ux
description: >-
  Enforces SAP's PySide6 (Qt6) UI standards: pure QSS theming without GPLv3 libraries,
  mandatory i18n keys (vi/en), non-blocking QThreadPool workers for KDF/crypto, masked
  secrets, keyboard shortcuts, and red security warning flows. Use when modifying presentation/.
---

# Desktop UI/UX & PySide6 Conventions (SAP)

Áp dụng skill này mỗi khi xây dựng hoặc chỉnh sửa widget, dialog, theme QSS, i18n, hoặc worker thread trong `src/sap/presentation/`. Chi tiết quy ước xem tại [ui-conventions.md](./references/ui-conventions.md).

## Quy trình bắt buộc cho tầng `presentation/`

1. **Tuân thủ Stack & Giấy phép:**
   * Chỉ sử dụng `PySide6-Essentials` thuần + QSS (`themes/dark.qss`, `themes/light.qss`).
   * **CẤM** thêm `PySide6-Fluent-Widgets` hoặc thư viện UI có license GPLv3.
2. **Đa ngôn ngữ 100% (`i18n`):**
   * Mọi chuỗi hiển thị (label, nút, tooltip, thông báo lỗi, tiêu đề bảng, dialog cảnh báo) phải gọi `i18n.t("key")`.
   * Cập nhật đồng bộ cả `vi.json` và `en.json` mỗi khi thêm key mới; không để sót text hardcode hoặc key thiếu bản dịch.
3. **Không bao giờ chặn GUI Thread:**
   * Các tác vụ `Argon2id` (Unlock, Create Vault, Recovery, Change Password, Re-auth), `Re-encrypt All`, `Rotate DEK`, và `Export Excel` **bắt buộc** chạy qua `QThreadPool` / `WorkerRunnable` kèm trạng thái loading/disable nút tránh double-submit.
4. **An toàn hiển thị & Vòng đời Lock:**
   * Ô nhập/hiển thị mật khẩu dùng `PasswordField` (mặc định `EchoMode.Password` kèm nút eye-toggle).
   * Kết nối tín hiệu `locked` để xóa sạch `QAbstractTableModel`, đóng mọi dialog mở dở (`EntryDialog`, `GeneratorDialog`, `SettingsDialog`) và xóa `QLineEdit` ngay khi Vault khóa.
   * Luôn hiển thị **hộp thoại cảnh báo đỏ + xác thực lại Master Password** trước khi Export Excel `.xlsx`.
5. **Xác minh bắt buộc (Validation):**
   * `uv run ruff check src/sap/presentation tests`
   * `uv run mypy src tests`
   * `uv run pytest tests -k "ui or i18n or theme"` (kiểm tra khớp key giữa `vi.json` và `en.json` + test widget không crash).
