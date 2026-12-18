"""Encrypted vault backup/import and protected Excel export use cases."""

from __future__ import annotations

import os
import shutil
import uuid
from pathlib import Path

from sap.application.auth_service import AuthService
from sap.application.session_state import UnlockedSession
from sap.core.exceptions import (
    ExportError,
    InvalidCredentialsError,
    VaultAlreadyExistsError,
    VaultCorruptedError,
)
from sap.core.interfaces import ExcelExporterPort, VaultRepository


class BackupService:
    """Orchestrates `.vault` export/import and re-authenticated protected Excel export."""

    def __init__(
        self,
        repository: VaultRepository,
        auth_service: AuthService,
        excel_exporter: ExcelExporterPort,
    ) -> None:
        self._repo = repository
        self._auth = auth_service
        self._excel = excel_exporter

    def export_encrypted_vault(self, dest_path: Path) -> Path:
        """Write a self-contained encrypted `.vault` backup to ``dest_path``."""
        resolved = dest_path.resolve()
        self._repo.backup_to(resolved)
        return resolved

    def import_encrypted_vault(
        self,
        source_path: Path,
        dest_dir: Path | None = None,
    ) -> Path:
        """Validate an external `.vault` and optionally copy it into ``dest_dir``."""
        resolved_src = source_path.resolve()
        if not self._repo.validate_vault_file(resolved_src):
            raise VaultCorruptedError("Selected file is not a valid SAP vault")

        if dest_dir is None:
            return resolved_src

        target_dir = dest_dir.resolve()
        target_dir.mkdir(parents=True, exist_ok=True)
        dest_path = target_dir / resolved_src.name
        if dest_path.exists():
            raise VaultAlreadyExistsError("A vault with this filename already exists")

        tmp_path = target_dir / f".{resolved_src.name}.{uuid.uuid4().hex}.tmp"
        try:
            shutil.copyfile(resolved_src, tmp_path)
            os.replace(tmp_path, dest_path)
            return dest_path
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

    def export_protected_excel(
        self,
        session: UnlockedSession,
        master_password: str,
        export_password: str,
        output_path: Path,
        *,
        keyfile_bytes: bytes | None = None,
    ) -> Path:
        """Re-authenticate Master Password (and Keyfile if active) and export `.xlsx`."""
        session.require_dek()
        if not self._auth.verify_master_password(master_password, keyfile_bytes=keyfile_bytes):
            raise InvalidCredentialsError("Master password verification failed")
        if not export_password:
            raise ExportError("Export password cannot be empty")

        active_entries = [entry for entry in session.list_entries() if entry.deleted_at is None]
        resolved = output_path.resolve()
        self._excel.export_encrypted(active_entries, resolved, export_password)
        return resolved
