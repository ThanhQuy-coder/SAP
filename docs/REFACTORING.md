# Kế hoạch tái cấu trúc SAP

Đây là cấu trúc đề xuất sau đợt sửa lỗi, chưa phải sơ đồ mã đang chạy. Xem [kiến trúc hiện tại](ARCHITECTURE.md). Mục tiêu là để từng thay đổi nghiệp vụ có thể kiểm thử độc lập với widget, hệ điều hành và dữ liệu thật.

## Tiến độ

Giai đoạn 1 đã tách [SaveService](../src/sap/apps/notepad/application/save_service.py) khỏi giao diện. Mỗi workspace có một dịch vụ lưu dùng chung cho lưu tay, Lưu thành, tự lưu và đóng ứng dụng. Mỗi lần thử ghi trả về `SaveResult` với ID tab và trạng thái `SAVED`, `CONFLICT` hoặc `ERROR`.

- `DocumentService` giữ nội dung và phiên bản trên đĩa. `SaveService` quyết định khi nào được ghi, cách đặt tên nháp và điều kiện cho phép đóng.
- `NotepadWorkspaceView` quản lý timer, thông báo và theo dõi tệp. Phạm vi `write_scope` chỉ được mở sau khi kiểm tra xung đột. Khi kết thúc, Qt theo dõi đường dẫn mới nếu Lưu thành thành công hoặc đường dẫn cũ nếu ghi lỗi.
- Kiểm thử chính sách trong [test_notepad_save_service.py](../tests/unit/test_notepad_save_service.py) và hành vi Qt trong [test_persistence_failures.py](../tests/integration/test_persistence_failures.py).

Giai đoạn 2 đã tách lệnh chỉnh sửa, điều phối tìm kiếm và cây thư mục. Các nơi gọi tiếp tục dùng `PlainCodeEditor` và `WorkspaceSidebar` như trước.

- [editor_commands.py](../src/sap/apps/notepad/core/editor_commands.py) tính nội dung thay thế, vùng chọn, vị trí con trỏ và quy tắc thụt dòng bằng Python thuần. Widget áp dụng kết quả qua `QTextCursor` để giữ lịch sử hoàn tác của từng tab.
- [WorkspaceSearchController](../src/sap/apps/notepad/presentation/controllers/workspace_search.py) yêu cầu dừng tác vụ trước khi bắt đầu truy vấn mới. Kết quả cũ đã xếp hàng trong Qt được bỏ qua khi mã nhận diện tác vụ không còn khớp.
- [WorkspaceTree](../src/sap/apps/notepad/presentation/widgets/workspace_tree.py) quản lý hiển thị, lọc, biểu tượng và chọn đường dẫn. Sidebar vẫn xử lý lệnh tạo, đổi tên, xóa và mở tệp.
- Kiểm thử [lệnh chỉnh sửa](../tests/unit/test_editor_commands.py), [tìm kiếm, cây thư mục và chuyển tab](../tests/integration/test_notepad_phase2.py), [ảnh và preview](../tests/integration/test_v120_features.py).

Giai đoạn 3 đã tách ba trang thiết lập và các thành phần của màn hình Vault. Các điểm khởi tạo `SettingsDialog`, `MainVaultView` và các tham chiếu điều khiển hiện có được giữ để tương thích với mã gọi.

- [GeneralPage](../src/sap/apps/vault/presentation/views/settings_pages/general.py) và [NotepadPage](../src/sap/apps/vault/presentation/views/settings_pages/notepad.py) dựng giao diện và đọc lại giá trị của trang. [SecurityPage](../src/sap/apps/vault/presentation/views/settings_pages/security.py) nhận trạng thái khóa và trạng thái bận, đồng thời xóa các ô mật khẩu khi được yêu cầu. Hộp thoại điều phối lưu cấu hình, đăng ký Windows và tác vụ nền.
- [EntryTable](../src/sap/apps/vault/presentation/views/vault/entry_table.py) chỉ nhận danh sách `EntrySummary`. [EntryDetails](../src/sap/apps/vault/presentation/views/vault/entry_details.py) cập nhật giao diện từ mục đang chọn, dùng chuỗi che cố định cho mật khẩu và dọn các trường khi khóa.
- [VaultCommands](../src/sap/apps/vault/presentation/views/vault/commands.py) xử lý lệnh tạo, sửa, sao chép và thùng rác. Lệnh đọc phiên từ màn hình khi thực thi và kiểm tra lại sau khi xác thực. Hộp thoại có thể xử lý sự kiện khóa trong lúc chờ người dùng.
- [Kiểm thử vòng đời phiên](../tests/integration/test_vault_phase3.py) kiểm tra khóa khi Settings mở, thử xóa lại Clipboard khi nội dung đã thay đổi, kết quả thành công về muộn và khóa khi xác thực thao tác chuyển vào thùng rác.

Giai đoạn 4 đã tách các thành phần của Shell, Scratchpad và Scheduler.

- [ShellTray](../src/sap/platform/shell_tray.py) quản lý biểu tượng, menu và thông báo. Khi người dùng nhấn thông báo, Shell được khôi phục trước khi chạy callback một lần. [shell_shortcuts.py](../src/sap/platform/shell_shortcuts.py) đăng ký phím tắt cấp cửa sổ. Shell xác định module đang hiển thị tại thời điểm nhấn phím.
- [JwtTab](../src/sap/apps/scratchpad/presentation/jwt_tab.py) quản lý đầu vào, giải mã ngoại tuyến và trình bày các trường JWT. [DiffTab](../src/sap/apps/scratchpad/presentation/diff_tab.py) quản lý hai văn bản, tùy chọn so sánh và bộ đếm 120 ms. Scratchpad chuyển tiếp sự kiện đổi giao diện, ngôn ngữ và dừng bộ đếm lúc thoát.
- [TaskFormController](../src/sap/apps/scheduler/presentation/task_form.py) dùng chung luồng tạo và sửa qua `TaskEditorDialog`. [TaskDetails](../src/sap/apps/scheduler/presentation/task_details.py) hiển thị thông tin và xem trước ghi chú. Dashboard giữ bộ lọc và lựa chọn. SchedulerModule tiếp tục kiểm tra lịch nhắc.
- [Kiểm thử giai đoạn 4](../tests/integration/test_workspace_phase4.py) dùng menu Qt thật với biểu tượng khay giả lập, kiểm tra phím tắt, giao diện VI/EN, trạng thái tab, tạo, sửa, hủy và phát lời nhắc. Cần kiểm tra riêng thông báo gốc trên Windows khi phát hành.

<a id="vault-imports"></a>
### Giai đoạn 5 — Bản đồ import Vault

`main.py` kết nối nền tảng với `sap.apps.vault.presentation.vault_module.VaultModule`. Các ứng dụng công việc đọc cấu hình trực tiếp từ nền tảng. Việc import cấu hình không cần nạp Qt hoặc Vault.

| Đường dẫn 1.x | Đường dẫn dùng cho mã mới |
|---|---|
| `sap.application.settings_service` | `sap.platform.settings_service` |
| `sap.infrastructure.security.logging_config` | `sap.platform.logging_config` |
| `sap.core.*` | `sap.apps.vault.core.*` |
| Dịch vụ Vault trong `sap.application` | `sap.apps.vault.application` |
| `read_keyfile_bytes`, `write_generated_keyfile` | `sap.apps.vault.application.keyfile_service` |
| `sap.infrastructure` cho database, cloud, os_clipboard và adapter bảo mật | `sap.apps.vault.infrastructure` |
| `sap.presentation.views.*` | `sap.apps.vault.presentation.views.*` |
| `sap.platform.vault_module` | `sap.apps.vault.presentation.vault_module` |

Giữ `sap.infrastructure.resources`, theme, bản dịch, thành phần Qt và worker dùng chung ở vị trí hiện tại. Đường dẫn lưu dữ liệu, lược đồ SQLite và định dạng Vault không đổi.

**Thời hạn đề xuất** — Duy trì import cũ trong dòng 1.x. Trước khi bỏ ở phiên bản lớn tiếp theo, kiểm tra bên sử dụng và cập nhật hướng dẫn nâng cấp. Package cũ tái xuất các tên công khai. Module con dùng cùng đối tượng Python với đường dẫn mới để tránh tạo hai bản lớp, enum hoặc trạng thái migration.

[Kiểm thử tương thích](../tests/integration/test_vault_package.py) kiểm tra danh tính đối tượng và thứ tự import trong tiến trình mới. [Kiểm thử phân tầng](../tests/security/test_platform_isolation.py) bao phủ cả hai đường dẫn. Đo độ phủ trực tiếp tại `src/sap/apps/vault/core/crypto` và `src/sap/apps/vault/infrastructure/database`.

## Cấu trúc đích

```text
src/sap/
  main.py                       # Khởi tạo và kết nối các thành phần
  platform/                     # Shell, IPC, đăng ký ứng dụng, tray
  apps/
    notepad/
      core/                     # Tài liệu, quy tắc định dạng, cổng lưu trữ
      application/              # Mở, lưu, xử lý xung đột và phiên
      infrastructure/           # Hệ thống tệp, JSON, xuất tài liệu
      presentation/
        controllers/            # Điều phối tab, theo dõi tệp và timer Qt
        widgets/                # Editor, preview, sidebar
        notepad_view.py         # Ghép bố cục và nối tín hiệu
    scheduler/                  # Giữ bốn tầng hiện có
    scratchpad/                 # Giữ core và presentation khi còn đủ
    vault/                      # Mã Vault và adapter Qt đã chuyển ở bước 5
      core/
      application/
      infrastructure/
      presentation/
  presentation/                 # i18n, theme và widget chung không giữ bí mật
  assets/
tests/
  unit/
  integration/
  security/
```

## Trình tự thực hiện

Mỗi bước nên có một hoặc nhiều PR độc lập. Tách hành vi trước khi đổi đường dẫn import. Số dòng là mốc khảo sát, không dùng làm giới hạn cứng.

| Bước | Điểm xuất phát | Phần tách và điều kiện nghiệm thu |
|---|---|---|
| 1 | `notepad_view.py` (2.490 dòng) | Tách chính sách lưu vào `application/save_service.py`. Trả kết quả theo tab gồm đã lưu, xung đột, lỗi. Để Qt quản lý timer và cảnh báo. Kiểm tra lưu tay, tự lưu, thoát, tệp bị xóa, bản nháp và Lưu thành. |
| 2 | `editor_widget.py` (1.066), `workspace_sidebar.py` (1.045) | Tách lệnh chỉnh sửa thuần Python, bộ điều phối tìm kiếm và cây thư mục. Giữ phím tắt, undo/redo, vị trí con trỏ, ảnh và preview hoạt động khi đổi tab. |
| 3 | `settings_dialog.py` (976), `main_vault_view.py` (970) | Tách từng trang thiết lập, bảng danh sách, chi tiết và lệnh người dùng. Giữ một nơi quản lý phiên. Kiểm thử khóa khi hộp thoại đang mở, Clipboard bận và worker trả kết quả muộn. |
| 4 | `shell_window.py` (808), `scratchpad_module.py` (800), `scheduler_view.py` (628) | Tách tray, đăng ký phím tắt, công cụ JWT/diff và biểu mẫu công việc. Xác nhận luồng chuyển module, nhắc việc và giao diện hai ngôn ngữ. |
| 5 | Các package Vault ở gốc và `auth_service.py` (721) | Lập bản đồ import, chuyển cấu hình chung về platform trước. Chuyển từng tầng Vault sang `apps/vault`, duy trì import cũ bằng re-export có thời hạn. Kiểm tra chống import vòng, mở Vault cũ, backup, recovery và bản đóng gói. |

## Quy ước cho người phát triển

- **SRP và DIP** — dịch vụ điều phối quy tắc, adapter thực hiện I/O, widget hiển thị. Tận dụng các Protocol sẵn có. Không đưa Qt hoặc SQLite vào core.
- **KISS và DRY** — dùng chung một quy tắc kiểm tra xung đột, một điểm ghi trạng thái Scheduler và một luồng đối chiếu Clipboard. Chỉ tách thư viện dùng chung khi các nơi gọi có cùng quy tắc và vòng đời.
- **Cô lập dữ liệu** — giữ nguyên vị trí tệp, schema, định dạng Vault, khóa i18n và ID lệnh trong PR di chuyển. Không chia sẻ session hoặc DEK qua shell. Kiểm thử bằng thư mục tạm.
- **Bình luận mã** — ghi lý do của thứ tự xử lý, trạng thái phải giữ khi lỗi và chủ thể sở hữu tài nguyên. Đặt kiểm thử tên theo hành vi bên cạnh bộ kiểm thử cùng module.
- **Điều kiện hợp nhất** — chạy Ruff, mypy và pytest offscreen theo [CI](CI_CD.md), giữ độ phủ crypto và database từ 95%. Kiểm tra smoke khi di chuyển package. Khi có hồi quy, hoàn tác riêng PR liên quan, giữ nguyên dữ liệu người dùng.

## Kiểm thử hồi quy làm mốc

- Khóa và thử xóa Clipboard lại — `tests/integration/test_m8_notepad_editor.py`, `tests/security/test_clipboard_and_ram_hygiene.py`.
- Xung đột, lỗi ghi, Scheduler đọc thiếu dữ liệu và phục hồi — `tests/integration/test_persistence_failures.py`.
- Snapshot nguồn còn WAL, mất nguồn và nhập lại — `tests/integration/test_backup_and_excel.py` (tên lịch sử).
