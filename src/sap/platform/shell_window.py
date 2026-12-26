"""Unified Multi-App Shell Window hosting Activity Rail, Module Stack, and Command Palette."""

from __future__ import annotations

import os
from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QEvent, QObject, QSize, Qt
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QIcon,
    QKeySequence,
    QResizeEvent,
    QShortcut,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from sap.application import AppSettings, SettingsService
from sap.infrastructure.resources import resource_path
from sap.platform.app_module import AppModulePort, CommandAction
from sap.platform.command_palette import CommandPaletteDialog
from sap.platform.help_dialog import HelpDialog
from sap.platform.module_registry import ModuleRegistry
from sap.presentation.i18n import Translator
from sap.presentation.themes import load_stylesheet, themed_icon


class MainShellWindow(QMainWindow):
    """Top-level SAP platform window coordinating independent modules and shared UX."""

    def __init__(
        self,
        *,
        translator: Translator,
        settings_service: SettingsService,
        settings: AppSettings | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._settings_svc = settings_service
        self._settings = settings if settings is not None else settings_service.load()
        self._registry = ModuleRegistry()
        self._active_module_id: str | None = None
        self._rail_buttons: dict[str, QPushButton] = {}
        self._rail_badges: dict[str, QLabel] = {}
        self._rail_slots: dict[str, QWidget] = {}
        self._settings_callback: Callable[[], None] | None = None
        self._force_quit = False
        self._tray_hint_shown = False
        self._tray_icon: QSystemTrayIcon | None = None
        self._tray_menu: QMenu | None = None
        self._tray_open_act: QAction | None = None
        self._tray_scheduler_act: QAction | None = None
        self._tray_notepad_act: QAction | None = None
        self._tray_lock_act: QAction | None = None
        self._tray_quit_act: QAction | None = None
        self._tray_notify_cb: Callable[[], None] | None = None
        self._compact_shell = False
        self._compact_rail_pinned = False

        self.setMinimumSize(280, 220)
        self.resize(1220, 740)
        app_icon = QIcon()
        for rel_icon in ("assets/icons/app_sap.ico", "assets/icons/sap_shield.svg"):
            icon_path = resource_path(rel_icon)
            if icon_path.is_file():
                icon = QIcon(str(icon_path))
                if not icon.isNull():
                    app_icon = icon
                    self.setWindowIcon(icon)
                    break

        self._translator.set_language(self._settings.language)
        self._apply_theme_stylesheet(self._settings.theme)

        central = QWidget(self)
        self.setCentralWidget(central)
        shell_row = QHBoxLayout(central)
        shell_row.setContentsMargins(0, 0, 0, 0)
        shell_row.setSpacing(0)

        # Compact Rail Toggle Strip (visible only when window is < 460x340)
        self.compact_rail_btn = QPushButton(central)
        self.compact_rail_btn.setObjectName("CompactRailToggle")
        self.compact_rail_btn.setFixedWidth(18)
        self.compact_rail_btn.setSizePolicy(
            QSizePolicy.Policy.Fixed,
            QSizePolicy.Policy.Expanding,
        )
        self.compact_rail_btn.setIconSize(QSize(12, 12))
        self.compact_rail_btn.hide()

        # Left Activity Rail (collapsible labels, scrollable vertically on tiny windows)
        self.activity_rail = QFrame(central)
        self.activity_rail.setObjectName("ActivityRail")
        self.activity_rail.setFixedWidth(56)
        self.activity_rail.setMinimumHeight(0)
        rail_outer = QVBoxLayout(self.activity_rail)
        rail_outer.setContentsMargins(0, 0, 0, 0)
        rail_outer.setSpacing(0)
        self._rail_scroll = QScrollArea(self.activity_rail)
        self._rail_scroll.setWidgetResizable(True)
        self._rail_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._rail_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._rail_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._rail_scroll.setMinimumHeight(0)
        self._rail_content = QWidget(self._rail_scroll)
        self._rail_content.setObjectName("TransparentRow")
        rail_layout = QVBoxLayout(self._rail_content)
        rail_layout.setContentsMargins(6, 10, 6, 10)
        rail_layout.setSpacing(8)
        rail_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)

        self._rail_group = QButtonGroup(self)
        self._rail_group.setExclusive(True)

        self._modules_rail_layout = QVBoxLayout()
        self._modules_rail_layout.setContentsMargins(0, 0, 0, 0)
        self._modules_rail_layout.setSpacing(8)
        self._brand = QLabel(self._rail_content)
        self._brand.setObjectName("WorkspaceBrand")
        self._brand.hide()
        rail_layout.addWidget(self._brand)
        rail_layout.addLayout(self._modules_rail_layout)
        rail_layout.addStretch()

        sep = QFrame(self._rail_content)
        sep.setObjectName("RailSeparator")
        sep.setFrameShape(QFrame.Shape.HLine)
        rail_layout.addWidget(sep)

        self.palette_btn = QPushButton(self._rail_content)
        self.palette_btn.setObjectName("RailButton")
        self.palette_btn.setIconSize(QSize(20, 20))

        self.lang_rail_btn = QPushButton(self._rail_content)
        self.lang_rail_btn.setObjectName("RailButton")
        self.lang_rail_btn.setStyleSheet("min-width: 0; padding: 0; font-weight: 600;")
        self.lang_rail_btn.setFixedSize(42, 42)

        self.theme_rail_btn = QPushButton(self._rail_content)
        self.theme_rail_btn.setObjectName("RailButton")
        self.theme_rail_btn.setIconSize(QSize(20, 20))

        self.help_rail_btn = QPushButton(self._rail_content)
        self.help_rail_btn.setObjectName("RailButton")
        self.help_rail_btn.setIconSize(QSize(20, 20))

        self.settings_rail_btn = QPushButton(self._rail_content)
        self.settings_rail_btn.setObjectName("RailButton")
        self.settings_rail_btn.setIconSize(QSize(20, 20))

        for btn in (
            self.palette_btn,
            self.lang_rail_btn,
            self.theme_rail_btn,
            self.help_rail_btn,
            self.settings_rail_btn,
        ):
            rail_layout.addWidget(btn)
        rail_layout.setAlignment(self.lang_rail_btn, Qt.AlignmentFlag.AlignHCenter)

        self._rail_scroll.setWidget(self._rail_content)
        rail_outer.addWidget(self._rail_scroll)

        self.module_stack = QStackedWidget(central)
        self.module_stack.setMinimumSize(0, 0)
        self.module_stack.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Ignored,
        )
        shell_row.addWidget(self.compact_rail_btn)
        shell_row.addWidget(self.activity_rail)
        shell_row.addWidget(self.module_stack, stretch=1)

        # Global Shell Shortcuts
        self._sc_palette = QShortcut(QKeySequence("Ctrl+Shift+P"), self, self.open_command_palette)
        self._sc_mod1 = QShortcut(QKeySequence("Ctrl+1"), self, lambda: self._activate_by_index(0))
        self._sc_mod2 = QShortcut(QKeySequence("Ctrl+2"), self, lambda: self._activate_by_index(1))
        self._sc_mod3 = QShortcut(QKeySequence("Ctrl+3"), self, lambda: self._activate_by_index(2))
        self._sc_mod4 = QShortcut(QKeySequence("Ctrl+4"), self, lambda: self._activate_by_index(3))
        self._sc_emergency_lock = QShortcut(
            QKeySequence("Ctrl+Alt+L"), self, self.lock_vault_emergency
        )
        self._sc_help = QShortcut(QKeySequence("F1"), self, self.open_help)
        self._sc_settings = QShortcut(QKeySequence("Ctrl+,"), self, self.open_settings)

        self.compact_rail_btn.clicked.connect(self._toggle_compact_rail)
        self.palette_btn.clicked.connect(self.open_command_palette)
        self.lang_rail_btn.clicked.connect(self._toggle_language)
        self.theme_rail_btn.clicked.connect(self._toggle_theme)
        self.help_rail_btn.clicked.connect(self.open_help)
        self.settings_rail_btn.clicked.connect(self.open_settings)

        self._init_system_tray(app_icon)
        self._translator.language_changed.connect(self._retranslate_shell)
        self._retranslate_shell()
        self._refresh_shell_icons()

        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def _init_system_tray(self, app_icon: QIcon) -> None:
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray_icon = app_icon
        if tray_icon.isNull():
            app_inst = QApplication.instance()
            if isinstance(app_inst, QApplication) and not app_inst.windowIcon().isNull():
                tray_icon = app_inst.windowIcon()
            else:
                tray_icon = themed_icon("sap_shield", self._settings.theme, size=24)
        tray = QSystemTrayIcon(tray_icon, self)
        menu = QMenu(self)
        self._tray_open_act = menu.addAction("")
        self._tray_scheduler_act = menu.addAction("")
        self._tray_notepad_act = menu.addAction("")
        menu.addSeparator()
        self._tray_lock_act = menu.addAction("")
        self._tray_quit_act = menu.addAction("")

        self._tray_open_act.triggered.connect(self.restore_from_tray)
        self._tray_scheduler_act.triggered.connect(
            partial(self._open_module_from_tray, "scheduler")
        )
        self._tray_notepad_act.triggered.connect(partial(self._open_module_from_tray, "notepad"))
        self._tray_lock_act.triggered.connect(self.lock_vault_emergency)
        self._tray_quit_act.triggered.connect(self.quit_application)

        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.messageClicked.connect(self._on_tray_message_clicked)
        tray.show()
        self._tray_menu = menu
        self._tray_icon = tray

    @property
    def has_system_tray(self) -> bool:
        """Return True if a live system tray icon is visible."""
        return self._tray_icon is not None and self._tray_icon.isVisible()

    def restore_from_tray(self) -> None:
        """Show and focus the main SAP shell window from System Tray."""
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def _open_module_from_tray(self, module_id: str) -> None:
        self.restore_from_tray()
        self.activate_module(module_id)

    def quit_application(self) -> None:
        """Bypass minimize-to-tray and terminate SAP cleanly."""
        self._force_quit = True
        self.close()

    def show_system_notification(
        self,
        title: str,
        message: str,
        *,
        on_clicked: Callable[[], None] | None = None,
    ) -> None:
        """Display a native Windows tray toast notification when System Tray is active."""
        self._tray_notify_cb = on_clicked
        if self._tray_icon is not None and self._tray_icon.isVisible():
            self._tray_icon.showMessage(
                title,
                message,
                QSystemTrayIcon.MessageIcon.Information,
                8_000,
            )

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.restore_from_tray()

    def _on_tray_message_clicked(self) -> None:
        self.restore_from_tray()
        if self._tray_notify_cb is not None:
            cb = self._tray_notify_cb
            self._tray_notify_cb = None
            cb()

    @property
    def registry(self) -> ModuleRegistry:
        """Return the platform ModuleRegistry."""
        return self._registry

    @property
    def active_module_id(self) -> str | None:
        """Return currently visible module ID."""
        return self._active_module_id

    @property
    def settings(self) -> AppSettings:
        """Return current shared AppSettings snapshot."""
        return self._settings

    def set_settings_callback(self, callback: Callable[[], None]) -> None:
        """Register handler invoked by the Rail Settings button and Ctrl+,."""
        self._settings_callback = callback

    def register_module(self, module: AppModulePort) -> None:
        """Register a module, wire its Activity Rail button, and mount its widget."""
        self._registry.register(module)
        mod_widget = module.widget()
        self.module_stack.addWidget(mod_widget)

        slot = QWidget(self._rail_content)
        slot.setObjectName("TransparentRow")
        slot_layout = QVBoxLayout(slot)
        slot_layout.setContentsMargins(0, 0, 0, 0)
        slot_layout.setSpacing(2)

        btn = QPushButton(slot)
        btn.setObjectName("RailButton")
        btn.setCheckable(True)
        btn.setIconSize(QSize(22, 22))
        btn.clicked.connect(lambda _checked=False, mid=module.module_id: self.activate_module(mid))
        self._rail_group.addButton(btn)
        self._rail_buttons[module.module_id] = btn
        slot_layout.addWidget(btn)

        badge_lbl = QLabel(slot)
        badge_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge_lbl.hide()
        self._rail_badges[module.module_id] = badge_lbl
        slot_layout.addWidget(badge_lbl)

        self._modules_rail_layout.addWidget(slot)
        self._rail_slots[module.module_id] = slot

        badge_sig = getattr(module, "badge_changed", None)
        if badge_sig is not None:
            badge_sig.connect(lambda mid=module.module_id: self._refresh_module_badge(mid))

        lang_sig = getattr(module, "language_requested", None)
        if lang_sig is not None:
            lang_sig.connect(self.apply_language)

        theme_sig = getattr(module, "theme_requested", None)
        if theme_sig is not None:
            theme_sig.connect(self.apply_theme)

        settings_sig = getattr(module, "settings_updated", None)
        if settings_sig is not None:
            settings_sig.connect(self.apply_settings)

        unlock_sig = getattr(module, "unlock_requested", None)
        if unlock_sig is not None:
            unlock_sig.connect(lambda: self.activate_module("vault"))

        open_settings_fn = getattr(module, "open_settings", None)
        if callable(open_settings_fn) and self._settings_callback is None:
            self.set_settings_callback(open_settings_fn)

        self._update_window_title()
        self._retranslate_module_button(module)
        self._sync_rail_labels()
        self._refresh_module_icon(module)
        self._refresh_module_visibility()

        if self._active_module_id is None and self._is_module_enabled(module.module_id):
            self.activate_module(module.module_id)

    def _is_module_enabled(self, module_id: str) -> bool:
        if module_id in {"notepad", "vault"}:
            return True
        return module_id in self._settings.platform.enabled_modules

    def _visible_modules(self) -> list[AppModulePort]:
        return [
            mod for mod in self._registry.list_modules() if self._is_module_enabled(mod.module_id)
        ]

    def _refresh_module_visibility(self) -> None:
        for mod in self._registry.list_modules():
            slot = self._rail_slots.get(mod.module_id)
            if slot is not None:
                slot.setVisible(self._is_module_enabled(mod.module_id))
        if self._tray_scheduler_act is not None:
            self._tray_scheduler_act.setVisible(
                self._registry.get("scheduler") is not None and self._is_module_enabled("scheduler")
            )
        if self._active_module_id is not None and not self._is_module_enabled(
            self._active_module_id
        ):
            visible = self._visible_modules()
            if visible:
                self.activate_module(visible[0].module_id)

    def activate_module(self, module_id: str) -> None:
        """Switch the central module stack without disturbing background module state."""
        target = self._registry.get(module_id)
        if target is None:
            return
        if self._active_module_id == module_id:
            btn = self._rail_buttons.get(module_id)
            if btn is not None:
                btn.setChecked(True)
            return

        if self._active_module_id is not None:
            prev = self._registry.get(self._active_module_id)
            if prev is not None:
                prev.on_deactivate()

        self._active_module_id = module_id
        self.module_stack.setCurrentWidget(target.widget())
        btn = self._rail_buttons.get(module_id)
        if btn is not None:
            btn.setChecked(True)
        self._settings.platform.last_active_module = module_id
        target.on_activate()
        self._refresh_module_badge(module_id)

    def activate_initial_module(self) -> None:
        """Select startup module based on ``platform.startup_module`` preference."""
        pref = self._settings.platform.startup_module
        candidates = [self._settings.platform.last_active_module] if pref == "last_used" else [pref]
        for mod_id in candidates:
            if self._registry.get(mod_id) is not None and self._is_module_enabled(mod_id):
                self.activate_module(mod_id)
                return
        visible = self._visible_modules()
        if visible:
            self.activate_module(visible[0].module_id)

    def lock_vault_emergency(self) -> None:
        """Emergency global shortcut (Ctrl+Alt+L) locking VaultModule without switching tabs."""
        vault = self._registry.get("vault")
        lock_fn = getattr(vault, "lock_vault", None)
        if callable(lock_fn):
            lock_fn()

    def open_settings(self) -> None:
        """Open Settings via registered callback or active VaultModule."""
        if self._settings_callback is not None:
            self._settings_callback()
            return
        vault = self._registry.get("vault")
        open_fn = getattr(vault, "open_settings", None)
        if callable(open_fn):
            open_fn()

    def open_help(self) -> None:
        """Open bilingual in-app User Guide dialog."""
        dlg = HelpDialog(
            self._translator,
            theme_name=self._settings.theme,
            parent=self,
        )
        dlg.exec()

    def open_command_palette(self) -> None:
        """Collect platform + module commands and execute the user's selection."""
        actions = self._collect_command_actions()
        dlg = CommandPaletteDialog(self._translator, actions, parent=self)
        if dlg.exec() == CommandPaletteDialog.DialogCode.Accepted and dlg.selected_action:
            dlg.selected_action.callback()

    def apply_language(self, lang: str) -> None:
        """Persist and propagate live language change across shell and all modules."""
        self._settings.language = lang
        self._settings_svc.save(self._settings)
        self._translator.set_language(lang)
        for mod in self._registry.list_modules():
            mod.on_language_changed(lang)
        self._retranslate_shell()

    def apply_theme(self, theme_name: str) -> None:
        """Persist and propagate live Dark/Light theme change across shell and all modules."""
        self._settings.theme = theme_name
        self._settings_svc.save(self._settings)
        self._apply_theme_stylesheet(theme_name)
        for mod in self._registry.list_modules():
            mod.on_theme_changed(theme_name)
        self._refresh_shell_icons()

    def apply_settings(self, new_settings: AppSettings) -> None:
        """Apply updated AppSettings across shell and all registered modules."""
        self._settings = new_settings
        self._translator.set_language(new_settings.language)
        self._apply_theme_stylesheet(new_settings.theme)
        for mod in self._registry.list_modules():
            mod.on_settings_updated(new_settings)
        self._refresh_module_visibility()
        self._retranslate_shell()
        self._refresh_shell_icons()

    def _activate_by_index(self, index: int) -> None:
        visible = self._visible_modules()
        if 0 <= index < len(visible):
            self.activate_module(visible[index].module_id)

    def _toggle_language(self) -> None:
        next_lang = "en" if self._settings.language == "vi" else "vi"
        self.apply_language(next_lang)

    def _toggle_theme(self) -> None:
        next_theme = "light" if self._settings.theme == "dark" else "dark"
        self.apply_theme(next_theme)

    def _apply_theme_stylesheet(self, theme_name: str) -> None:
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.setStyleSheet(load_stylesheet(theme_name))

    def _update_window_title(self) -> None:
        t = self._translator.t
        subtitle_key = (
            "app.platform_subtitle" if len(self._registry.module_ids()) > 1 else "app.subtitle"
        )
        self.setWindowTitle(f"{t('app.name')} — {t(subtitle_key)}")

    def _retranslate_module_button(self, mod: AppModulePort) -> None:
        t = self._translator.t
        btn = self._rail_buttons.get(mod.module_id)
        if btn is not None:
            title = t(mod.title_key)
            badge = mod.badge_state()
            tip = f"{title} — {badge.tooltip}" if badge is not None and badge.tooltip else title
            btn.setToolTip(tip)
            btn.setAccessibleName(title)
            btn.setText(title if self.activity_rail.width() > 56 else "")
        self._refresh_module_badge(mod.module_id)

    def _refresh_module_icon(self, mod: AppModulePort) -> None:
        btn = self._rail_buttons.get(mod.module_id)
        if btn is not None:
            btn.setIcon(themed_icon(mod.icon_name, self._settings.theme, size=22))

    def _retranslate_shell(self) -> None:
        t = self._translator.t
        self._update_window_title()
        self.palette_btn.setToolTip(t("platform.command_palette_btn"))
        self.palette_btn.setAccessibleName(t("platform.command_palette_title"))
        self.lang_rail_btn.setText("EN" if self._settings.language == "vi" else "VI")
        self.lang_rail_btn.setToolTip(t("platform.cmd_toggle_language"))
        self.theme_rail_btn.setToolTip(t("platform.cmd_toggle_theme"))
        self.help_rail_btn.setToolTip(t("platform.help_tooltip"))
        self.help_rail_btn.setAccessibleName(t("platform.cmd_open_help"))
        self.settings_rail_btn.setToolTip(t("platform.cmd_open_settings"))
        self._brand.setText(t("app.name"))
        self.compact_rail_btn.setToolTip(t("platform.toggle_rail_tooltip"))
        self.compact_rail_btn.setAccessibleName(t("platform.toggle_rail_tooltip"))
        if self._tray_icon is not None:
            self._tray_icon.setToolTip(t("app.name"))
        if self._tray_open_act is not None:
            self._tray_open_act.setText(t("platform.tray_open"))
        if self._tray_scheduler_act is not None:
            self._tray_scheduler_act.setText(t("platform.module_scheduler"))
        if self._tray_notepad_act is not None:
            self._tray_notepad_act.setText(t("platform.module_notepad"))
        if self._tray_lock_act is not None:
            self._tray_lock_act.setText(t("platform.cmd_lock_vault"))
        if self._tray_quit_act is not None:
            self._tray_quit_act.setText(t("platform.tray_quit"))

        for mod in self._registry.list_modules():
            self._retranslate_module_button(mod)
        self._sync_rail_labels()

    def _refresh_shell_icons(self) -> None:
        theme = self._settings.theme
        self.palette_btn.setIcon(themed_icon("command", theme, size=20))
        theme_icon = "sun" if theme == "dark" else "moon"
        self.theme_rail_btn.setIcon(themed_icon(theme_icon, theme, size=20))
        self.help_rail_btn.setIcon(themed_icon("help_circle", theme, size=20))
        self.settings_rail_btn.setIcon(themed_icon("settings", theme, size=20))
        self.compact_rail_btn.setIcon(
            themed_icon(
                "chevron_up" if self._compact_rail_pinned else "chevron_down",
                theme,
                size=12,
            )
        )

        for mod in self._registry.list_modules():
            self._refresh_module_icon(mod)

    def _refresh_module_badge(self, module_id: str) -> None:
        mod = self._registry.get(module_id)
        badge_lbl = self._rail_badges.get(module_id)
        if mod is None or badge_lbl is None:
            return
        badge = mod.badge_state()
        if badge is None or not badge.text or badge.tone == "locked":
            badge_lbl.hide()
            return
        obj_name = {
            "locked": "RailBadgeLocked",
            "unlocked": "RailBadgeUnlocked",
        }.get(badge.tone, "MutedLabel")
        badge_lbl.setObjectName(obj_name)
        badge_lbl.setText(badge.text)
        badge_lbl.setToolTip(badge.tooltip)
        badge_lbl.style().unpolish(badge_lbl)
        badge_lbl.style().polish(badge_lbl)
        badge_lbl.show()

    def _collect_command_actions(self) -> list[CommandAction]:
        t = self._translator.t
        shell_cat = t("platform.cmd_category_shell")
        actions: list[CommandAction] = []
        for idx, mod in enumerate(self._visible_modules(), start=1):
            shortcut = f"Ctrl+{idx}" if idx <= 9 else ""
            actions.append(
                CommandAction(
                    action_id=f"shell.switch.{mod.module_id}",
                    title=t("platform.cmd_switch_module", module=t(mod.title_key)),
                    shortcut=shortcut,
                    callback=partial(self.activate_module, mod.module_id),
                    category=shell_cat,
                )
            )
        actions.extend(
            [
                CommandAction(
                    action_id="shell.toggle_theme",
                    title=t("platform.cmd_toggle_theme"),
                    callback=self._toggle_theme,
                    category=shell_cat,
                ),
                CommandAction(
                    action_id="shell.toggle_language",
                    title=t("platform.cmd_toggle_language"),
                    callback=self._toggle_language,
                    category=shell_cat,
                ),
                CommandAction(
                    action_id="shell.open_help",
                    title=t("platform.cmd_open_help"),
                    shortcut="F1",
                    callback=self.open_help,
                    category=shell_cat,
                ),
                CommandAction(
                    action_id="shell.open_settings",
                    title=t("platform.cmd_open_settings"),
                    shortcut="Ctrl+,",
                    callback=self.open_settings,
                    category=shell_cat,
                ),
            ]
        )
        for mod in self._visible_modules():
            actions.extend(mod.command_actions())
        return actions

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Reset Vault idle timer only when user interacts inside the Vault module."""
        if self._active_module_id == "vault" and event.type() in {
            QEvent.Type.KeyPress,
            QEvent.Type.MouseButtonPress,
            QEvent.Type.MouseMove,
            QEvent.Type.Wheel,
        }:
            vault = self._registry.get("vault")
            activity_fn = getattr(vault, "record_user_activity", None)
            if callable(activity_fn):
                activity_fn()
        return super().eventFilter(watched, event)

    def _toggle_compact_rail(self) -> None:
        self._compact_rail_pinned = not self._compact_rail_pinned
        self.activity_rail.setVisible(self._compact_rail_pinned)
        self.compact_rail_btn.setIcon(
            themed_icon(
                "chevron_up" if self._compact_rail_pinned else "chevron_down",
                self._settings.theme,
                size=12,
            )
        )

    def _can_expand_rail(self) -> bool:
        if self.width() < 1200 or self.height() < 620:
            return False
        # Keep icon navigation when enlarged fonts would clip translated labels.
        return all(
            btn.fontMetrics().horizontalAdvance(btn.accessibleName()) <= 148
            for btn in self._rail_buttons.values()
        )

    def _sync_rail_labels(self) -> None:
        expanded = self._can_expand_rail()
        self.activity_rail.setFixedWidth(208 if expanded else 56)
        self._brand.setVisible(expanded)
        self.lang_rail_btn.setAccessibleName(self.lang_rail_btn.toolTip())
        t = self._translator.t
        labels = {
            self.palette_btn: t("platform.rail_commands"),
            self.theme_rail_btn: t("platform.rail_theme"),
            self.settings_rail_btn: t("platform.rail_settings"),
            self.help_rail_btn: t("platform.rail_help"),
        }
        for btn in self._rail_buttons.values():
            labels[btn] = btn.accessibleName()
        for btn, title in labels.items():
            btn.setAccessibleName(title)
            btn.setText(title if expanded else "")
            if btn.property("expanded") != expanded:
                btn.setProperty("expanded", expanded)
                btn.style().unpolish(btn)
                btn.style().polish(btn)

    def _sync_responsive_rail(self) -> None:
        expanded = self._can_expand_rail()
        if expanded != (self.activity_rail.width() > 56):
            self._sync_rail_labels()
        is_compact = self.width() < 460 or self.height() < 340
        if is_compact:
            self._compact_shell = True
            self.compact_rail_btn.setVisible(True)
            self.activity_rail.setVisible(self._compact_rail_pinned)
        else:
            self._compact_shell = False
            self._compact_rail_pinned = False
            self.compact_rail_btn.setVisible(False)
            self.activity_rail.setVisible(True)

    def showEvent(self, event: QShowEvent) -> None:
        """Synchronize responsive Activity Rail on initial window display."""
        super().showEvent(event)
        self._sync_responsive_rail()

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Auto-collapse Activity Rail on tiny windows (< 460x340) to maximize content."""
        super().resizeEvent(event)
        self._sync_responsive_rail()

    def changeEvent(self, event: QEvent) -> None:
        """Forward window minimize to lockable modules without affecting other modules."""
        if event.type() == QEvent.Type.WindowStateChange and bool(
            self.windowState() & Qt.WindowState.WindowMinimized
        ):
            for mod in self._registry.list_modules():
                min_fn = getattr(mod, "on_window_minimized", None)
                if callable(min_fn):
                    min_fn()
        super().changeEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Minimize to System Tray if opted in, or confirm close and shutdown cleanly."""
        if (
            not self._force_quit
            and self._settings.platform.minimize_to_tray_on_close
            and self._tray_icon is not None
            and self._tray_icon.isVisible()
        ):
            for mod in self._registry.list_modules():
                min_fn = getattr(mod, "on_window_minimized", None)
                if callable(min_fn):
                    min_fn()
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.show_system_notification(
                    self._translator.t("app.name"),
                    self._translator.t("platform.tray_minimized_hint"),
                )
            event.ignore()
            return

        for mod in self._registry.list_modules():
            if not mod.can_close():
                event.ignore()
                return

        if len(self._registry.module_ids()) > 1 and self._settings_svc.settings_path.is_file():
            self._settings_svc.save(self._settings)

        for mod in self._registry.list_modules():
            mod.shutdown()

        if self._tray_icon is not None:
            self._tray_icon.hide()

        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        super().closeEvent(event)
