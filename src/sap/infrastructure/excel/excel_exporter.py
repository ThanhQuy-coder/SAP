"""Protected Excel (.xlsx) exporter running strictly in RAM without temp files."""

from __future__ import annotations

import io
import os
import re
import uuid
from collections.abc import Sequence
from pathlib import Path

from sap.core.exceptions import ExportError
from sap.core.models.entry import VaultEntry, category_slug

# Heavy Excel dependencies (`openpyxl`, `msoffcrypto`) load lazily inside `export_encrypted`.

_XML_ILLEGAL_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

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

        from msoffcrypto.format.ooxml import OOXMLFile
        from openpyxl import Workbook
        from openpyxl.cell import WriteOnlyCell

        plain_buf = io.BytesIO()
        wb = Workbook(write_only=True)
        try:
            ws = wb.create_sheet(title="SAP Vault")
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
                row_cells = []
                for val in row_values:
                    safe_val = _XML_ILLEGAL_CTRL_RE.sub("", val)
                    cell = WriteOnlyCell(ws, value=safe_val)
                    cell.data_type = "s"
                    cell.number_format = "@"
                    row_cells.append(cell)
                ws.append(row_cells)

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
            raise ExportError("Encrypted Excel export failed") from exc
        finally:
            wb.close()
            _zero_bytesio(plain_buf)
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
