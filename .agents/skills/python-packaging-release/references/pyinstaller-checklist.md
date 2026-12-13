# PyInstaller Checklist & Mục Tiêu < 60 MB (SAP)

## 1. Helper `resource_path()` Chuẩn

```python
from pathlib import Path
import sys


def resource_path(relative_path: str) -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS) / "sap"
    else:
        base = Path(__file__).resolve().parent.parent
    return base / relative_path
```

## 2. Danh Sách Qt Modules Loại Trừ (Excludes)

Đưa vào `excludes` trong `packaging/pyinstaller.spec`:
* `PySide6.QtWebEngineCore`, `PySide6.QtWebEngineWidgets`, `PySide6.QtWebChannel`
* `PySide6.QtQuick`, `PySide6.QtQuickWidgets`, `PySide6.QtQml`
* `PySide6.QtMultimedia`, `PySide6.QtMultimediaWidgets`
* `PySide6.Qt3DCore`, `PySide6.Qt3DRender`, `PySide6.Qt3DInput`, `PySide6.Qt3DExtras`
* `PySide6.QtCharts`, `PySide6.QtDataVisualization`, `PySide6.QtPdf`, `PySide6.QtPdfWidgets`
* `PySide6.QtBluetooth`, `PySide6.QtNfc`, `PySide6.QtPositioning`, `PySide6.QtSensors`
* `PySide6.QtSql` (SAP dùng stdlib `sqlite3`, không dùng QtSql)
* `tkinter`, `unittest`, `pydoc`

## 3. Hidden Imports & Datas Cần Rà Soát

* **Hidden imports:** `argon2`, `argon2.low_level`, `_cffi_backend`, `zxcvbn`, `msoffcrypto.format.ooxml`, `openpyxl`.
* **Datas:**
  * `src/sap/presentation/i18n/locales/*.json` -> `sap/presentation/i18n/locales`
  * `src/sap/presentation/themes/*.qss` -> `sap/presentation/themes`
  * `src/sap/assets/icons/*` -> `sap/assets/icons`
  * `src/sap/assets/wordlists/*` -> `sap/assets/wordlists`

## 4. Kịch Bản Smoke Test Trên Windows Sạch

1. Giải nén `SAP-v1.0.0-win64.zip` vào thư mục không có quyền ghi đặc biệt hoặc `Desktop`.
2. Chạy `SAP.exe` — kiểm tra khởi động `< 2 giây`, hiển thị đúng font/icon SVG và Dark/Light theme.
3. Tạo Vault mới -> kiểm tra hiển thị Recovery Key -> lưu lại Recovery Key.
4. Thêm 2 tài khoản -> kiểm tra copy password (`Win + V` không lưu lịch sử) -> đợi 20s xác nhận clipboard tự xóa.
5. Export `.xlsx` (xác nhận mật khẩu + mở thử bằng Excel/LibreOffice) và Export `.vault` -> kiểm tra `%TEMP%` không còn file `.xlsx` sót lại.
6. Khóa Vault (`Ctrl + L`), mở lại bằng Master Password và thử khôi phục bằng Recovery Key trên bản copy Vault test.
