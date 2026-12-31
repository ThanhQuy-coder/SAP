---
name: python-packaging-release
description: >-
  Guides SAP packaging and distribution with PySide6-Essentials and PyInstaller --onedir
  under the 60 MB target, resource_path() resolution for dev/MEIPASS, Qt module exclusions,
  and Windows clean-VM smoke verification. Use when editing packaging/, CI/release workflows, or resource paths.
---

# Python Packaging & Release (SAP)

Áp dụng skill này khi chỉnh sửa `packaging/pyinstaller.spec`, `packaging/build.py`, `infrastructure/resources.py`, hoặc `.github/workflows/release.yml`. Chi tiết danh sách loại trừ Qt và kiểm thử môi trường sạch xem tại [pyinstaller-checklist.md](./references/pyinstaller-checklist.md).

## Quy trình đóng gói & kiểm định bản phát hành

1. **Chuẩn hóa `resource_path()`:**
   * Mọi đường dẫn tới `assets/`, `presentation/themes/`, `presentation/i18n/locales/` bắt buộc đi qua `resource_path(relative_path)`:
     * Khi chạy frozen: đọc từ `Path(sys._MEIPASS) / "sap" / relative_path` (khớp đúng cấu trúc `datas` trong `.spec`).
     * Khi chạy dev (`uv run`): đọc tương đối từ `Path(__file__).resolve().parent.parent`.
2. **Đóng gói MVP v1.0 (`PyInstaller --onedir`):**
   * Dùng `PySide6-Essentials` (không cài full `PySide6`) để giảm tối đa dung lượng Qt.
   * Cấu hình `--onedir` (khởi động nhanh, không giải nén ra `%TEMP%` mỗi lần chạy, giảm false-positive AV), sau đó nén thành portable `.zip` hoặc tạo installer.
   * Loại trừ toàn bộ Qt modules không dùng (`PySide6.QtWebEngine*`, `QtQuick*`, `QtQml*`, `QtMultimedia*`, `Qt3D*`, `QtPdf*`, `QtSql`, `QtTest`, `QtNetwork` nếu chưa dùng).
3. **Hidden Imports & Data Files bắt buộc:**
   * Khai báo đủ `argon2`, `argon2.low_level`, `_argon2_cffi_bindings`, `_cffi_backend`, `zxcvbn`, `markdown_it`, `mdurl` và đóng gói `locales/*.json`, `themes/*.qss`, `assets/icons/*`, `assets/wordlists/*`.
4. **Kiểm tra kích thước & Smoke Test (Validation):**
   * Chạy `uv run python packaging/build.py` để tạo bundle trong `dist/SAP/`.
   * Xác minh kích thước phân phối đạt mục tiêu **`< 60 MB`** (đo kích thước thư mục/nén phân phối theo chuẩn báo cáo trong `build.py`).
   * Kiểm thử chạy trực tiếp `dist/SAP/SAP.exe` trong môi trường không phụ thuộc `uv`/Python PATH (hoặc Windows Sandbox/VM sạch): tạo Vault -> thêm/tìm/sửa entry -> copy + auto-clear -> khóa/mở lại -> export và import `.vault`.
