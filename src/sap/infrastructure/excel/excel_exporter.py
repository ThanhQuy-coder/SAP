"""Protected Excel (.xlsx) exporter running strictly in RAM without temp files."""

from __future__ import annotations

import io
import os
import uuid
from collections.abc import Sequence
from pathlib import Path

from msoffcrypto.format.ooxml import OOXMLFile
from openpyxl import Workbook

from sap.core.exceptions import ExportError
from sap.core.models.entry import VaultEntry, category_slug

_HEADERS = (
    "Entry ID",
    "Title",
    "Category",
    "Tags",
    "Username",
    "Password",
    "URL",
    "Notes",
    "Favorite",
    "Created At",
    "Updated At",
    "Password Updated At",
)


def _zero_bytesio(buf: io.BytesIO) -> None:
    try:
        view = buf.getbuffer()
        view[:] = b"\x00" * len(view)
        view.release()
    except (BufferError, ValueError):
        pass
    finally:
        buf.close()


class MsOffCryptoExcelExporter:
    """Builds an `.xlsx` workbook in RAM and encrypts it with OOXML AES-256."""

    def export_encrypted(
        self,
        entries: Sequence[VaultEntry],
        output_path: Path,
        export_password: str,
    ) -> None:
        """Write a password-protected `.xlsx` atomically without touching `%TEMP%`."""
        if not export_password:
            raise ExportError("Export password cannot be empty")

        resolved = output_path.resolve()
        resolved.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = resolved.parent / f".{resolved.name}.{uuid.uuid4().hex}.tmp"

        plain_buf = io.BytesIO()
        wb = Workbook()
        try:
            ws = wb.active
            if ws is None:  # pragma: no cover
                raise ExportError("Failed to initialize Excel worksheet")
            ws.title = "SAP Vault"
            ws.append(list(_HEADERS))

            for entry in entries:
                row_values: list[str] = [
                    entry.entry_id,
                    entry.title,
                    category_slug(entry.category),
                    ", ".join(entry.tags),
                    entry.username,
                    entry.password,
                    entry.url,
                    entry.notes,
                    "true" if entry.favorite else "false",
                    entry.created_at,
                    entry.updated_at,
                    entry.password_updated_at,
                ]
                ws.append(row_values)
                row_idx = ws.max_row
                for col_idx in range(1, len(row_values) + 1):
                    cell = ws.cell(row=row_idx, column=col_idx)
                    cell.data_type = "s"
                    cell.number_format = "@"

            wb.save(plain_buf)
            plain_buf.seek(0)

            office_file = OOXMLFile(plain_buf)
            with tmp_path.open("wb") as encrypted_fh:
                office_file.encrypt(export_password, encrypted_fh)
                encrypted_fh.flush()
                os.fsync(encrypted_fh.fileno())

            os.replace(tmp_path, resolved)
        except ExportError:
            raise
        except Exception as exc:
            raise ExportError(f"Encrypted Excel export failed: {exc}") from exc
        finally:
            wb.close()
            _zero_bytesio(plain_buf)
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
