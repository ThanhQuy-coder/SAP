# Quy Ước UI/UX, QSS, i18n & Shortcuts (SAP)

## 1. Bảng Phím Tắt Chuẩn

| Phím tắt | Hành động | Phạm vi |
| :--- | :--- | :--- |
| `Ctrl + F` | Focus ô tìm kiếm in-memory | `MainVaultView` |
| `Ctrl + N` | Mở dialog tạo tài khoản mới | `MainVaultView` |
| `Ctrl + C` | Copy mật khẩu entry đang chọn + kích hoạt Auto-Clear toast | `MainVaultView` |
| `Ctrl + Shift + C` | Copy username entry đang chọn | `MainVaultView` |
| `Ctrl + L` | Khóa Vault khẩn cấp (wipe RAM + checkpoint) | Toàn ứng dụng khi đã Unlock |

## 2. Quy Ước Đa Ngôn Ngữ (`vi.json` / `en.json`)

* Đặt key theo phân cấp `<view_or_module>.<element>`:
  * `unlock.title`, `unlock.password_placeholder`, `unlock.submit_btn`, `unlock.error_invalid`
  * `vault.search_placeholder`, `vault.category.web`, `vault.category.banking`, `vault.category.game`, `vault.category.work`, `vault.category.secure_note`
  * `export.excel_warning_title`, `export.excel_warning_body`, `export.reauth_prompt`
* Mọi widget hỗ trợ cập nhật trực tiếp khi nhận signal `translator.language_changed` (`retranslate_ui()`).

## 3. Quy Ước Threading (`QThreadPool`)

* Không gọi trực tiếp `AuthService.unlock(...)` hay `BackupService.export_excel(...)` trong slot Qt đồng bộ.
* Truyền dữ liệu vào `WorkerRunnable`, vô hiệu hóa nút bấm và hiển thị spinner/progress text trong lúc chạy; nhận kết quả qua `WorkerSignals.finished` / `WorkerSignals.error` để cập nhật UI trên main thread.
* Không truyền exception thô chứa stacktrace nhạy cảm lên `QMessageBox`; chỉ ánh xạ qua `i18n.t(...)` theo loại `SapError`.

## 4. Quy Ước QSS & Resource Loading

* Tải file QSS và icon SVG thông qua `resource_path("presentation/themes/dark.qss")` và `resource_path("assets/icons/...")`.
* Giữ tách biệt token màu sắc trong `tokens.py` để đồng bộ cả Dark và Light mode (đặc biệt màu cảnh báo đỏ cho Export Excel / Xóa vĩnh viễn và màu thanh `StrengthMeter` score 0–4).
