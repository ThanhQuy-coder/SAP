# Hướng Dẫn Mở Rộng Nền Tảng Đa Ứng Dụng SAP (`EXTENDING_SAP.md`)

Tài liệu này hướng dẫn cách xây dựng và tích hợp một ứng dụng mới (`<app>`) vào **SAP Multi-App Shell** theo chuẩn **Modular Hybrid Clean Architecture** và luật **Strict Zero-Bridge Isolation** của dự án.

---

## 1. Hợp Đồng Module (`AppModulePort`) & Registry

Mọi ứng dụng cắm vào `MainShellWindow` đều cài đặt giao diện [`AppModulePort`](../src/sap/platform/app_module.py) và đăng ký vào [`ModuleRegistry`](../src/sap/platform/module_registry.py) tại **Composition Root** ([`src/sap/main.py`](../src/sap/main.py)):

* **Thuộc tính bắt buộc:**
  * `module_id: str` — mã định danh duy nhất (ví dụ `"notepad"`, `"vault"`, `"scratchpad"`).
  * `title_key: str` — khóa dịch i18n cho tooltip/tên hiển thị (ví dụ `"platform.module_scratchpad"`).
  * `icon_name: str` — tên tệp SVG trong `src/sap/assets/icons/` (hỗ trợ tái tô màu tự động theo `dark` / `light`).
* **Vòng đời & sự kiện:**
  * `widget() -> QWidget`: trả về widget gốc gắn vào `QStackedWidget`.
  * `on_activate()` / `on_deactivate()`: chạy khi người dùng chuyển tab trên Activity Rail (`Ctrl+1..9` hoặc Command Palette).
  * `on_theme_changed(theme_name)` / `on_language_changed(language)` / `on_settings_updated(settings)`: đồng bộ theme, i18n và cấu hình mới.
  * `command_actions() -> list[CommandAction]`: xuất lệnh vào bảng lệnh `Ctrl+Shift+P`.
  * `badge_state() -> ModuleBadge | None`: tùy chọn hiển thị nhãn trạng thái trên Activity Rail (ví dụ Vault hiển thị `Khóa` / `Mở`).
  * `can_close() -> bool` và `shutdown() -> None`: lưu trạng thái/phiên cục bộ an toàn khi đóng SAP.

Tham khảo mẫu chuẩn gọn nhất tại [`ScratchpadModule`](../src/sap/apps/scratchpad/presentation/scratchpad_module.py).

---

## 2. Cấu Trúc Thư Mục Cho Ứng Dụng Mới

Đặt toàn bộ mã nguồn của app mới dưới `src/sap/apps/<app>/`:

```text
src/sap/apps/<app>/
├── __init__.py
├── core/             # Pure Python 100%: Models, Rules, Ports (CẤM PySide6 / sqlite3 / OS I/O)
├── application/      # Use-case services điều phối qua core Ports (CẤM QtWidgets)
├── infrastructure/   # Adapter OS / lưu trữ riêng dưới default_app_data_dir() / "<app>"
└── presentation/     # QWidget + QSS token + AppModulePort + i18n.t()
```

---

## 3. Các Luật Bất Khả Xâm Phạm Khi Tích Hợp

1. **Strict Zero-Bridge Isolation:**
   * Các module ngoài Vault dưới `src/sap/apps/*` **CẤM TUYỆT ĐỐI** import `sap.apps.vault`, `sap.application`, `sap.core.crypto`, `sap.core.password`, `sap.application.auth_service`, `sap.application.entry_service`, `sap.application.session_state`, `sap.infrastructure.database`, `sap.infrastructure.os_clipboard`, hoặc `sap.platform.vault_module`.
   * Vòng đời khóa Vault (`Win+L`, `Ctrl+L`, `Ctrl+Alt+L`, Vault idle) không được phép xóa trạng thái hay đóng tab của ứng dụng khác.
2. **Namespace Cấu Hình & Dữ Liệu Riêng:**
   * Cấu hình không nhạy cảm đặt thành section riêng trong [`SettingsService`](../src/sap/platform/settings_service.py); module tùy chọn có thể bật/tắt thông qua `settings.platform.enabled_modules`.
   * Dữ liệu bền vững (nếu có) chỉ lưu dưới thư mục con tách biệt tại `default_app_data_dir() / "<app>"`.
3. **UI Chuẩn `PySide6-Essentials` & i18n Song Ngữ:**
   * Chỉ dùng Qt6 Widgets + QSS (`dark.qss` / `light.qss`), không dùng `QtWebEngine`, `QtPdf`, `QtNetwork` hoặc thư viện GPLv3.
   * Mọi chuỗi hiển thị khai báo song song ở [`vi.json`](../src/sap/presentation/i18n/locales/vi.json) và [`en.json`](../src/sap/presentation/i18n/locales/en.json).
4. **Kiểm Định Trước Khi Merge:**
   * Chạy `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src tests packaging/build.py`, `uv run pytest`, và kiểm tra tách biệt tại [`tests/security/test_platform_isolation.py`](../tests/security/test_platform_isolation.py).
