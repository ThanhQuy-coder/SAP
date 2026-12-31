"""Native tray icon, menu and one-shot notification callbacks for the shell."""

from __future__ import annotations

import os
from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon

if TYPE_CHECKING:
    from sap.platform.shell_window import MainShellWindow


class ShellTray:
    def __init__(self, window: MainShellWindow, app_icon: QIcon, theme: str) -> None:
        self._window = window
        self._tray_icon: QSystemTrayIcon | None = None
        self._tray_menu: QMenu | None = None
        self._tray_open_act: QAction | None = None
        self._tray_scheduler_act: QAction | None = None
        self._tray_notepad_act: QAction | None = None
        self._tray_lock_act: QAction | None = None
        self._tray_quit_act: QAction | None = None
        self._tray_notify_cb: Callable[[], None] | None = None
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
                tray_icon = themed_icon("sap_shield", theme, size=24)
        tray = QSystemTrayIcon(tray_icon, window)
        menu = QMenu(window)
        self._tray_open_act = menu.addAction("")
        self._tray_scheduler_act = menu.addAction("")
        self._tray_notepad_act = menu.addAction("")
        menu.addSeparator()
        self._tray_lock_act = menu.addAction("")
        self._tray_quit_act = menu.addAction("")

        self._tray_open_act.triggered.connect(window.restore_from_tray)
        self._tray_scheduler_act.triggered.connect(
            partial(self._open_module_from_tray, "scheduler")
        )
        self._tray_notepad_act.triggered.connect(partial(self._open_module_from_tray, "notepad"))
        self._tray_lock_act.triggered.connect(window.lock_vault_emergency)
        self._tray_quit_act.triggered.connect(window.quit_application)

        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.messageClicked.connect(self._on_tray_message_clicked)
        tray.show()
        self._tray_menu = menu
        self._tray_icon = tray

    @property
    def visible(self) -> bool:
        return self._tray_icon is not None and self._tray_icon.isVisible()

    def hide(self) -> None:
        if self._tray_icon is not None:
            self._tray_icon.hide()

    def set_scheduler_visible(self, visible: bool) -> None:
        if self._tray_scheduler_act is not None:
            self._tray_scheduler_act.setVisible(visible)

    def retranslate(self, translator: Translator) -> None:
        t = translator.t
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

    def _open_module_from_tray(self, module_id: str) -> None:
        self._window.restore_from_tray()
        self._window.activate_module(module_id)

    def notify(self, title: str, message: str, on_clicked: Callable[[], None] | None) -> None:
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
            self._window.restore_from_tray()

    def _on_tray_message_clicked(self) -> None:
        self._window.restore_from_tray()
        if self._tray_notify_cb is not None:
            cb = self._tray_notify_cb
            self._tray_notify_cb = None
            cb()
