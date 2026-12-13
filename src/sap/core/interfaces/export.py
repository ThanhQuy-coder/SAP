"""Port protocol for encrypted Excel export."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from sap.core.models.entry import VaultEntry


class ExcelExporterPort(Protocol):
    """Exports decrypted entries to an encrypted `.xlsx` workbook in RAM."""

    def export_encrypted(
        self,
        entries: Sequence[VaultEntry],
        output_path: Path,
        export_password: str,
    ) -> None:
        """Create and password-encrypt an Excel file without writing plaintext to disk."""
        ...
