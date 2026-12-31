"""Encrypted `.vault` cloud synchronization service with 5-version rotation."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from sap.apps.vault.core.exceptions import StorageError, VaultCorruptedError
from sap.apps.vault.core.interfaces import CloudSyncPort, RemoteVaultVersion, VaultRepository

MAX_ROTATED_VERSIONS = 5


class SyncStatus(StrEnum):
    """Comparison outcome between local `.vault` and newest remote backup."""

    NO_REMOTE_BACKUP = "no_remote_backup"
    UP_TO_DATE = "up_to_date"
    LOCAL_CHANGED = "local_changed"
    REMOTE_NEWER = "remote_newer"
    CONFLICT = "conflict"


@dataclass(frozen=True, slots=True)
class SyncCheckResult:
    """Inspection result returned before pushing or pulling encrypted `.vault` files."""

    status: SyncStatus
    local_sha256: str
    latest_remote: RemoteVaultVersion | None


def compute_file_sha256(path: Path) -> str:
    """Compute SHA-256 hex digest of a `.vault` file."""
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


class SyncService:
    """Coordinates encrypted `.vault` cloud backup, conflict detection, and 5-version rotation."""

    def __init__(
        self,
        repository: VaultRepository,
        cloud_port: CloudSyncPort,
        *,
        max_versions: int = MAX_ROTATED_VERSIONS,
    ) -> None:
        self._repo = repository
        self._cloud = cloud_port
        self._max_versions = max_versions

    def inspect_status(
        self,
        local_vault_path: Path,
        *,
        last_synced_sha256: str | None = None,
    ) -> SyncCheckResult:
        """Compare local checkpointed `.vault` hash against remote versions."""
        resolved = local_vault_path.resolve()
        if self._repo.db_path == resolved:
            self._repo.checkpoint()
        local_sha = compute_file_sha256(resolved)

        versions = self._cloud.list_remote_versions(resolved.name)
        if not versions:
            return SyncCheckResult(SyncStatus.NO_REMOTE_BACKUP, local_sha, None)

        latest = versions[0]
        if latest.sha256_hex == local_sha:
            return SyncCheckResult(SyncStatus.UP_TO_DATE, local_sha, latest)

        if last_synced_sha256 is not None:
            local_dirty = local_sha != last_synced_sha256
            remote_dirty = latest.sha256_hex != last_synced_sha256
            if local_dirty and remote_dirty:
                return SyncCheckResult(SyncStatus.CONFLICT, local_sha, latest)
            if remote_dirty and not local_dirty:
                return SyncCheckResult(SyncStatus.REMOTE_NEWER, local_sha, latest)

        return SyncCheckResult(SyncStatus.LOCAL_CHANGED, local_sha, latest)

    def push_vault(self, local_vault_path: Path) -> RemoteVaultVersion:
        """Checkpoint WAL and upload encrypted `.vault` keeping at most 5 remote versions."""
        resolved = local_vault_path.resolve()
        if not resolved.is_file():
            raise StorageError("Local vault file not found for cloud sync")
        if self._repo.db_path == resolved:
            self._repo.checkpoint()
        return self._cloud.upload_vault(resolved, resolved.name, max_versions=self._max_versions)

    def pull_vault(self, file_id: str, dest_path: Path) -> Path:
        """Download a remote `.vault` snapshot and validate SQLite Blind Storage integrity."""
        resolved = dest_path.resolve()
        self._cloud.download_vault(file_id, resolved)
        if not self._repo.validate_vault_file(resolved):
            raise VaultCorruptedError("Downloaded cloud vault failed structural validation")
        return resolved
