"""Bilingual (vi/en) runtime translator loading locale JSON files via resource_path."""

from __future__ import annotations

import json
from typing import cast

from PySide6.QtCore import QObject, Signal

from sap.infrastructure.resources import resource_path


class Translator(QObject):
    """Loads vi/en JSON bundles and emits ``language_changed`` on live switch."""

    language_changed = Signal(str)

    def __init__(self, initial_language: str = "vi") -> None:
        super().__init__()
        self._locales: dict[str, dict[str, object]] = {}
        self._language = initial_language if initial_language in {"vi", "en"} else "vi"
        self._load_all()

    def _load_all(self) -> None:
        for code in ("vi", "en"):
            path = resource_path(f"presentation/i18n/locales/{code}.json")
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                self._locales[code] = cast(dict[str, object], data)

    @property
    def language(self) -> str:
        """Return currently active locale code (``vi`` or ``en``)."""
        return self._language

    def set_language(self, language: str) -> None:
        """Switch active locale and notify all subscribed widgets."""
        if language not in {"vi", "en"} or language == self._language:
            return
        self._language = language
        self.language_changed.emit(language)

    def t(self, key: str, **kwargs: object) -> str:
        """Look up a dotted i18n key and format placeholders safely."""
        value = self._resolve(self._language, key)
        if value is None and self._language != "en":
            value = self._resolve("en", key)
        if value is None:
            return key
        if kwargs:
            try:
                return value.format(**kwargs)
            except (KeyError, ValueError):
                return value
        return value

    def _resolve(self, lang: str, key: str) -> str | None:
        node: object = self._locales.get(lang)
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return None
            node = node[part]
        return node if isinstance(node, str) else None
