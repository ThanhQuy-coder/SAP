"""GeneralPage layout and translated labels."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QLabel,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from sap.platform.settings_service import AppSettings, PlatformSettings
from sap.platform.win32_assoc import (
    RegistryBackendPort,
    is_windows_autostart_enabled,
)
from sap.presentation.i18n import Translator


class GeneralPage(QWidget):
    def __init__(
        self,
        translator: Translator,
        current_settings: AppSettings,
        backend: RegistryBackendPort,
        show_windows: bool,
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        g_outer = QVBoxLayout(self)
        g_outer.setContentsMargins(0, 0, 0, 0)
        g_scroll = QScrollArea(self)
        g_scroll.setWidgetResizable(True)
        g_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        g_scroll.setFrameShape(QFrame.Shape.NoFrame)
        g_host = QWidget(g_scroll)
        g_form = QFormLayout(g_host)
        g_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        g_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        g_form.setContentsMargins(14, 14, 14, 14)
        g_form.setHorizontalSpacing(14)
        g_form.setVerticalSpacing(12)

        self.lang_combo = QComboBox(g_host)
        self.lang_combo.addItem("Tiếng Việt", "vi")
        self.lang_combo.addItem("English", "en")
        self.lang_combo.setCurrentIndex(0 if current_settings.language == "vi" else 1)

        self.theme_combo = QComboBox(g_host)
        self.theme_combo.addItem("", "dark")
        self.theme_combo.addItem("", "light")
        self.theme_combo.setCurrentIndex(0 if current_settings.theme == "dark" else 1)

        self.startup_combo = QComboBox(g_host)
        self.startup_combo.addItem("", "last_used")
        self.startup_combo.addItem("", "notepad")
        self.startup_combo.addItem("", "vault")
        self.startup_combo.addItem("", "scheduler")
        startup_idx = self.startup_combo.findData(current_settings.platform.startup_module)
        if startup_idx >= 0:
            self.startup_combo.setCurrentIndex(startup_idx)

        self.auto_lock_spin = QSpinBox(g_host)
        self.auto_lock_spin.setRange(1, 30)
        self.auto_lock_spin.setValue(current_settings.auto_lock_minutes)

        self.clip_clear_spin = QSpinBox(g_host)
        self.clip_clear_spin.setRange(10, 60)
        self.clip_clear_spin.setValue(current_settings.clipboard_clear_seconds)

        self.lock_min_chk = QCheckBox(g_host)
        self.lock_min_chk.setChecked(current_settings.lock_on_minimize)

        self.enable_scratchpad_chk = QCheckBox(g_host)
        self.enable_scratchpad_chk.setChecked(
            "scratchpad" in current_settings.platform.enabled_modules
        )

        self.enable_scheduler_chk = QCheckBox(g_host)
        self.enable_scheduler_chk.setChecked(
            "scheduler" in current_settings.platform.enabled_modules
        )

        self.minimize_to_tray_chk = QCheckBox(g_host)
        self.minimize_to_tray_chk.setChecked(current_settings.platform.minimize_to_tray_on_close)

        self.win_autostart_chk = QCheckBox(g_host)
        self.win_autostart_chk.setChecked(is_windows_autostart_enabled(backend=backend))
        self.win_autostart_chk.setVisible(show_windows)

        self.lang_lbl = QLabel(g_host)
        self.theme_lbl = QLabel(g_host)
        self.startup_lbl = QLabel(g_host)
        self.auto_lock_lbl = QLabel(g_host)
        self.clip_clear_lbl = QLabel(g_host)

        g_form.addRow(self.lang_lbl, self.lang_combo)
        g_form.addRow(self.theme_lbl, self.theme_combo)
        g_form.addRow(self.startup_lbl, self.startup_combo)
        g_form.addRow(self.auto_lock_lbl, self.auto_lock_spin)
        g_form.addRow(self.clip_clear_lbl, self.clip_clear_spin)
        g_form.addRow("", self.lock_min_chk)
        g_form.addRow("", self.enable_scratchpad_chk)
        g_form.addRow("", self.enable_scheduler_chk)
        g_form.addRow("", self.minimize_to_tray_chk)
        g_form.addRow("", self.win_autostart_chk)
        g_scroll.setWidget(g_host)
        g_outer.addWidget(g_scroll)

    def retranslate_ui(self) -> None:
        t = self._translator.t
        self.lang_lbl.setText(t("settings.language_label"))
        self.theme_lbl.setText(t("settings.theme_label"))
        self.theme_combo.setItemText(0, t("settings.theme_dark"))
        self.theme_combo.setItemText(1, t("settings.theme_light"))
        self.startup_lbl.setText(t("settings.startup_module_label"))
        self.startup_combo.setItemText(0, t("settings.startup_last_used"))
        self.startup_combo.setItemText(1, t("settings.startup_notepad"))
        self.startup_combo.setItemText(2, t("settings.startup_vault"))
        self.startup_combo.setItemText(3, t("settings.startup_scheduler"))
        self.auto_lock_lbl.setText(t("settings.auto_lock_label"))
        self.clip_clear_lbl.setText(t("settings.clipboard_clear_label"))
        self.lock_min_chk.setText(t("settings.lock_on_minimize"))
        self.enable_scratchpad_chk.setText(t("settings.enable_scratchpad"))
        self.enable_scheduler_chk.setText(t("settings.enable_scheduler"))
        self.minimize_to_tray_chk.setText(t("settings.minimize_to_tray"))
        self.win_autostart_chk.setText(t("settings.win_autostart"))

    def platform_settings(self, current: PlatformSettings) -> PlatformSettings:
        """Carry forward preferences that this page does not edit."""
        extra_modules = [
            mod_id
            for mod_id in current.enabled_modules
            if mod_id not in {"notepad", "vault", "scratchpad", "scheduler"}
        ]
        enabled_modules = ["notepad", "vault"]
        disabled_modules: list[str] = []
        if self.enable_scratchpad_chk.isChecked():
            enabled_modules.append("scratchpad")
        else:
            disabled_modules.append("scratchpad")
        if self.enable_scheduler_chk.isChecked():
            enabled_modules.append("scheduler")
        else:
            disabled_modules.append("scheduler")
        enabled_modules.extend(extra_modules)

        return PlatformSettings(
            startup_module=str(self.startup_combo.currentData()),
            last_active_module=current.last_active_module,
            single_instance=current.single_instance,
            minimize_to_tray_on_close=self.minimize_to_tray_chk.isChecked(),
            enabled_modules=enabled_modules,
            disabled_modules=disabled_modules,
        )
