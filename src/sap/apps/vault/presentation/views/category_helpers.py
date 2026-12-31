"""Shared category formatting and custom-category validation helpers for UI views."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QInputDialog, QMessageBox, QWidget

from sap.apps.vault.core.models import EntryCategory, category_slug, normalize_category
from sap.presentation.i18n import Translator

MAX_CUSTOM_CATEGORY_LENGTH = 40


def format_category_label(
    category: EntryCategory | str,
    translate: Callable[[str], str],
) -> str:
    """Return localized display label for built-in categories or raw custom label."""
    normalized = normalize_category(category)
    if isinstance(normalized, EntryCategory):
        return translate(f"vault.category.{normalized.value}")
    return str(normalized)


def resolve_category_input(
    raw_input: str,
    translator: Translator,
) -> EntryCategory | str | None:
    """Validate and resolve a user-entered category into a built-in or custom value."""
    cleaned = " ".join(raw_input.split())
    if not cleaned or len(cleaned) > MAX_CUSTOM_CATEGORY_LENGTH:
        return None

    folded = cleaned.casefold()
    for builtin in EntryCategory:
        vi_or_en_label = translator.t(f"vault.category.{builtin.value}").casefold()
        if folded in {builtin.value.casefold(), vi_or_en_label}:
            return builtin
    return normalize_category(cleaned)


def prompt_custom_category(
    parent: QWidget,
    translator: Translator,
) -> EntryCategory | str | None:
    """Ask the user for a custom category name and validate it interactively."""
    t = translator.t
    raw_text, accepted = QInputDialog.getText(
        parent,
        t("vault.add_category_title"),
        t("vault.add_category_prompt"),
    )
    if not accepted:
        return None
    resolved = resolve_category_input(raw_text, translator)
    if resolved is None:
        QMessageBox.warning(
            parent,
            t("errors.title"),
            t("vault.custom_category_invalid"),
        )
        return None
    return resolved


def category_item_data(category: EntryCategory | str) -> str:
    """Return canonical string data stored on Qt widgets for ``category``."""
    return category_slug(category)
