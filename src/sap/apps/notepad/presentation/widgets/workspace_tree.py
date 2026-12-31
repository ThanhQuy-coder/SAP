"""File tree rendering, filtering and selection for the Notepad sidebar."""

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem, QWidget

from sap.apps.notepad.application import WorkspaceService
from sap.apps.notepad.core import WorkspaceFileNode, is_supported_text_extension
from sap.presentation.i18n import Translator
from sap.presentation.themes import themed_icon


class WorkspaceTree(QTreeWidget):
    def __init__(self, translator: Translator, theme_name: str, parent: QWidget) -> None:
        super().__init__(parent)
        self._translator = translator
        self._theme_name = theme_name
        self.setObjectName("NpFileTree")
        self.setHeaderHidden(True)
        self.setIconSize(QSize(15, 15))
        self.setExpandsOnDoubleClick(False)
        self.setEditTriggers(QTreeWidget.EditTrigger.NoEditTriggers)

    def rebuild(self, folder: Path | None, service: WorkspaceService, pattern: str) -> None:
        """Suppress rename signals while replacing the visible tree."""
        self.blockSignals(True)
        try:
            self.clear()
            if folder is None or not folder.is_dir():
                return
            nodes = service.load_tree(folder)
            self._populate_tree(self.invisibleRootItem(), nodes)
            self.apply_filter(pattern)
        finally:
            self.blockSignals(False)

    def set_theme(self, theme_name: str) -> None:
        self._theme_name = theme_name
        self._refresh_tree_icons(self.invisibleRootItem())

    @staticmethod
    def _icon_key(path: Path, is_dir: bool) -> str:
        if is_dir:
            return "folder"
        return "file_text" if is_supported_text_extension(path) else "external_link"

    def _refresh_tree_icons(self, parent_item: QTreeWidgetItem) -> None:
        theme = self._theme_name
        for idx in range(parent_item.childCount()):
            child = parent_item.child(idx)
            if child is None:
                continue
            raw_path = child.data(0, Qt.ItemDataRole.UserRole)
            is_dir = bool(child.data(0, Qt.ItemDataRole.UserRole + 1))
            icon_key = self._icon_key(Path(str(raw_path)), is_dir)
            child.setIcon(0, themed_icon(icon_key, theme, size=14))
            if child.childCount() > 0:
                self._refresh_tree_icons(child)

    def select_path(self, target_path: Path) -> bool:
        resolved = target_path.resolve()
        root_item = self.invisibleRootItem()
        found = self._find_tree_item(root_item, resolved)
        if found is None:
            return False
        parent = found.parent()
        while parent is not None:
            parent.setExpanded(True)
            parent = parent.parent()
        self.setCurrentItem(found)
        self.scrollToItem(found)
        return True

    def _find_tree_item(self, parent: QTreeWidgetItem, target: Path) -> QTreeWidgetItem | None:
        for idx in range(parent.childCount()):
            child = parent.child(idx)
            if child is None:
                continue
            raw = child.data(0, Qt.ItemDataRole.UserRole)
            if raw and Path(str(raw)).resolve() == target:
                return child
            nested = self._find_tree_item(child, target)
            if nested is not None:
                return nested
        return None

    def apply_filter(self, pattern: str) -> None:
        needle = pattern.strip().lower()
        root_item = self.invisibleRootItem()
        for idx in range(root_item.childCount()):
            child = root_item.child(idx)
            if child is not None:
                self._filter_tree_node(child, needle)

    def _filter_tree_node(
        self,
        item: QTreeWidgetItem,
        needle: str,
        *,
        ancestor_matched: bool = False,
    ) -> bool:
        if not needle:
            item.setHidden(False)
            for idx in range(item.childCount()):
                child = item.child(idx)
                if child is not None:
                    self._filter_tree_node(child, "", ancestor_matched=False)
            return True

        self_matches = ancestor_matched or (needle in item.text(0).lower())
        any_child_visible = False
        for idx in range(item.childCount()):
            child = item.child(idx)
            if child is not None and self._filter_tree_node(
                child,
                needle,
                ancestor_matched=self_matches and bool(item.data(0, Qt.ItemDataRole.UserRole + 1)),
            ):
                any_child_visible = True
        visible = self_matches or any_child_visible
        item.setHidden(not visible)
        if any_child_visible or (self_matches and item.childCount() > 0):
            item.setExpanded(True)
        return visible

    def _populate_tree(self, parent_item: QTreeWidgetItem, nodes: list[WorkspaceFileNode]) -> None:
        theme = self._theme_name
        for node in nodes:
            item = QTreeWidgetItem(parent_item, [node.name])
            item.setData(0, Qt.ItemDataRole.UserRole, str(node.path))
            item.setData(0, Qt.ItemDataRole.UserRole + 1, node.is_dir)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
            icon_key = self._icon_key(node.path, node.is_dir)
            if icon_key != "external_link":
                item.setToolTip(0, str(node.path))
            else:
                item.setToolTip(
                    0,
                    f"{node.path}\n{self._translator.t('notepad.open_external_tooltip')}",
                )
            item.setIcon(0, themed_icon(icon_key, theme, size=14))
            if node.children:
                self._populate_tree(item, list(node.children))
