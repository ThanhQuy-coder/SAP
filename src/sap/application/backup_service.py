"""Encrypted vault backup and import use cases."""

from __future__ import annotations

import os
import shutil
import uuid
from pathlib import Path

from sap.core.exceptions import VaultAlreadyExistsError, VaultCorruptedError
from sap.core.interfaces import VaultRepository


class BackupService:
    """Orchestrates self-contained encrypted `.vault` export and import."""

    def __init__(self, repository: VaultRepository) -> None:
        self._repo = repository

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
