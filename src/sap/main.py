"""Composition Root and application bootstrap for SAP."""

from __future__ import annotations

from collections.abc import Sequence

from sap import __version__
from sap.infrastructure.resources import resource_path
from sap.infrastructure.security.logging_config import configure_logging


def main(argv: Sequence[str] | None = None) -> int:
    """Bootstrap SAP application logging and verify core bundled resources.

    Note: Full PySide6 GUI window startup will be wired in Milestone M3.
    """
    _ = argv
    logger = configure_logging()
    vi_locale = resource_path("presentation/i18n/locales/vi.json")
    en_locale = resource_path("presentation/i18n/locales/en.json")
    logger.info(
        "SAP bootstrap v%s initialized (locales_present=%s)",
        __version__,
        vi_locale.exists() and en_locale.exists(),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
