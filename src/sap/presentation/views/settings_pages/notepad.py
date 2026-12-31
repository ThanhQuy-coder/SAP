"""NotepadPage layout and translated labels."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from sap.application import (
    VALID_NOTEPAD_LINE_SPACINGS,
    AppSettings,
    NotepadSettings,
)
from sap.presentation.components import (
    FlowLayout,
)
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon


class NotepadPage(QWidget):
    def __init__(
        self,
        translator: Translator,
        current_settings: AppSettings,
        show_windows: bool,
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        theme_name = current_settings.theme
        np_outer = QVBoxLayout(self)
        np_outer.setContentsMargins(0, 0, 0, 0)
        np_scroll = QScrollArea(self)
        np_scroll.setWidgetResizable(True)
        np_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        np_scroll.setFrameShape(QFrame.Shape.NoFrame)
        np_host = QWidget(np_scroll)
        np_form = QFormLayout(np_host)
        np_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        np_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        np_form.setContentsMargins(14, 14, 14, 14)
        np_form.setHorizontalSpacing(14)
        np_form.setVerticalSpacing(12)

        np_cfg = current_settings.notepad
        self.np_font_edit = QLineEdit(np_cfg.font_family, np_host)
        self.np_font_size_spin = QSpinBox(np_host)
        self.np_font_size_spin.setRange(8, 32)
        self.np_font_size_spin.setValue(np_cfg.font_size)

        self.np_tab_size_spin = QSpinBox(np_host)
        self.np_tab_size_spin.setRange(2, 8)
        self.np_tab_size_spin.setValue(np_cfg.tab_size)

        self.np_line_spacing_combo = QComboBox(np_host)
        for spacing_val in VALID_NOTEPAD_LINE_SPACINGS:
            self.np_line_spacing_combo.addItem(f"{spacing_val:.1f}\u00d7", spacing_val)
        best_ls_idx = min(
            range(len(VALID_NOTEPAD_LINE_SPACINGS)),
            key=lambda i: abs(VALID_NOTEPAD_LINE_SPACINGS[i] - np_cfg.line_spacing),
        )
        self.np_line_spacing_combo.setCurrentIndex(best_ls_idx)

        self.np_view_combo = QComboBox(np_host)
        self.np_view_combo.addItem("", "edit")
        self.np_view_combo.addItem("", "split")
        self.np_view_combo.addItem("", "preview")
        view_idx = self.np_view_combo.findData(np_cfg.default_view_mode)
        if view_idx >= 0:
            self.np_view_combo.setCurrentIndex(view_idx)

        self.np_wrap_chk = QCheckBox(np_host)
        self.np_wrap_chk.setChecked(np_cfg.word_wrap)
        self.np_line_num_chk = QCheckBox(np_host)
        self.np_line_num_chk.setChecked(np_cfg.show_line_numbers)
        self.np_auto_pair_chk = QCheckBox(np_host)
        self.np_auto_pair_chk.setChecked(np_cfg.auto_pair)
        self.np_format_on_save_chk = QCheckBox(np_host)
        self.np_format_on_save_chk.setChecked(np_cfg.format_on_save)
        self.np_restore_chk = QCheckBox(np_host)
        self.np_restore_chk.setChecked(np_cfg.restore_session)
        self.np_auto_save_chk = QCheckBox(np_host)
        self.np_auto_save_chk.setChecked(np_cfg.auto_save)
        self.np_auto_save_interval_spin = QSpinBox(np_host)
        self.np_auto_save_interval_spin.setRange(3, 5)
        self.np_auto_save_interval_spin.setValue(np_cfg.auto_save_interval_seconds)
        self.np_auto_save_interval_spin.setEnabled(np_cfg.auto_save)

        self.np_font_lbl = QLabel(np_host)
        self.np_font_size_lbl = QLabel(np_host)
        self.np_tab_size_lbl = QLabel(np_host)
        self.np_line_spacing_lbl = QLabel(np_host)
        self.np_view_lbl = QLabel(np_host)
        self.np_auto_save_interval_lbl = QLabel(np_host)

        np_form.addRow(self.np_font_lbl, self.np_font_edit)
        np_form.addRow(self.np_font_size_lbl, self.np_font_size_spin)
        np_form.addRow(self.np_tab_size_lbl, self.np_tab_size_spin)
        np_form.addRow(self.np_line_spacing_lbl, self.np_line_spacing_combo)
        np_form.addRow(self.np_view_lbl, self.np_view_combo)
        np_form.addRow("", self.np_wrap_chk)
        np_form.addRow("", self.np_line_num_chk)
        np_form.addRow("", self.np_auto_pair_chk)
        np_form.addRow("", self.np_format_on_save_chk)
        np_form.addRow("", self.np_restore_chk)
        np_form.addRow("", self.np_auto_save_chk)
        np_form.addRow(self.np_auto_save_interval_lbl, self.np_auto_save_interval_spin)

        self.open_with_group = QGroupBox(np_host)
        ow_layout = QVBoxLayout(self.open_with_group)
        ow_layout.setContentsMargins(12, 12, 12, 12)
        ow_layout.setSpacing(8)
        self.open_with_desc_lbl = QLabel(self.open_with_group)
        self.open_with_desc_lbl.setWordWrap(True)
        self.open_with_desc_lbl.setObjectName("MutedLabel")
        ow_layout.addWidget(self.open_with_desc_lbl)
        ow_row_host = QWidget(self.open_with_group)
        ow_row_host.setObjectName("TransparentRow")
        ow_row = FlowLayout(ow_row_host, margin=0, h_spacing=10, v_spacing=8)
        self.open_with_register_btn = QPushButton(ow_row_host)
        self.open_with_register_btn.setIcon(themed_icon("file_text", theme_name, size=16))
        self.open_with_register_btn.setIconSize(QSize(16, 16))
        self.open_with_register_btn.setMinimumHeight(34)
        self.open_with_unregister_btn = QPushButton(ow_row_host)
        self.open_with_unregister_btn.setIcon(themed_icon("x", theme_name, size=16))
        self.open_with_unregister_btn.setIconSize(QSize(16, 16))
        self.open_with_unregister_btn.setMinimumHeight(34)
        ow_row.addWidget(self.open_with_register_btn)
        ow_row.addWidget(self.open_with_unregister_btn)
        ow_layout.addWidget(ow_row_host)
        self.open_with_status_lbl = QLabel(self.open_with_group)
        self.open_with_status_lbl.setWordWrap(True)
        self.open_with_status_lbl.setObjectName("MutedLabel")
        ow_layout.addWidget(self.open_with_status_lbl)
        np_form.addRow(self.open_with_group)
        self.open_with_group.setVisible(show_windows)

        np_scroll.setWidget(np_host)
        np_outer.addWidget(np_scroll)

    def retranslate_ui(self) -> None:
        t = self._translator.t
        self.np_font_lbl.setText(t("settings.notepad_font_label"))
        self.np_font_size_lbl.setText(t("settings.notepad_font_size_label"))
        self.np_tab_size_lbl.setText(t("settings.notepad_tab_size_label"))
        self.np_line_spacing_lbl.setText(t("settings.notepad_line_spacing_label"))
        self.np_view_lbl.setText(t("settings.notepad_view_mode_label"))
        self.np_view_combo.setItemText(0, t("settings.notepad_view_edit"))
        self.np_view_combo.setItemText(1, t("settings.notepad_view_split"))
        self.np_view_combo.setItemText(2, t("settings.notepad_view_preview"))
        self.np_wrap_chk.setText(t("settings.notepad_word_wrap"))
        self.np_line_num_chk.setText(t("settings.notepad_line_numbers"))
        self.np_auto_pair_chk.setText(t("settings.notepad_auto_pair"))
        self.np_format_on_save_chk.setText(t("settings.notepad_format_on_save"))
        self.np_restore_chk.setText(t("settings.notepad_restore_session"))
        self.np_auto_save_chk.setText(t("settings.notepad_auto_save"))
        self.np_auto_save_interval_lbl.setText(t("settings.notepad_auto_save_interval"))
        self.open_with_group.setTitle(t("settings.open_with_group"))
        self.open_with_desc_lbl.setText(t("settings.open_with_desc"))
        self.open_with_register_btn.setText(t("settings.open_with_register_btn"))
        self.open_with_unregister_btn.setText(t("settings.open_with_unregister_btn"))

    def notepad_settings(self, current: NotepadSettings) -> NotepadSettings:
        """Carry forward preferences that this page does not edit."""
        spacing_data = self.np_line_spacing_combo.currentData()
        line_spacing = (
            float(spacing_data) if isinstance(spacing_data, (int, float)) else current.line_spacing
        )
        return NotepadSettings(
            font_family=self.np_font_edit.text().strip() or "Consolas",
            font_size=self.np_font_size_spin.value(),
            zoom_percent=current.zoom_percent,
            tab_size=self.np_tab_size_spin.value(),
            word_wrap=self.np_wrap_chk.isChecked(),
            show_line_numbers=self.np_line_num_chk.isChecked(),
            auto_pair=self.np_auto_pair_chk.isChecked(),
            show_format_toolbar=current.show_format_toolbar,
            line_spacing=line_spacing,
            format_on_save=self.np_format_on_save_chk.isChecked(),
            default_view_mode=str(self.np_view_combo.currentData()),
            restore_session=self.np_restore_chk.isChecked(),
            auto_save=self.np_auto_save_chk.isChecked(),
            auto_save_interval_seconds=self.np_auto_save_interval_spin.value(),
            large_file_preview_limit_bytes=current.large_file_preview_limit_bytes,
            recent_files=list(current.recent_files),
            recent_folders=list(current.recent_folders),
        )
