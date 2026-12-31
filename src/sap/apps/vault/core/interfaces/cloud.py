"""Port protocol for Phase 2 encrypted cloud vault synchronization."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True, slots=True)
class RemoteVaultVersion:
    """Metadata describing a remote encrypted `.vault` snapshot."""

    file_id: str
    name: str
    modified_at: str
    sha256_hex: str
    size_bytes: int


class CloudSyncPort(Protocol):
    """Abstracts encrypted `.vault` cloud backup and 5-version rotation sync."""

    def list_remote_versions(self, vault_name: str) -> list[RemoteVaultVersion]:
        """List available encrypted backups for a vault ordered newest-first."""
        ...

    def upload_vault(
        self, local_path: Path, vault_name: str, max_versions: int = 5
    ) -> RemoteVaultVersion:
        """Upload encrypted `.vault` and prune old snapshots beyond ``max_versions``."""
        ...

    def download_vault(self, file_id: str, dest_path: Path) -> None:
        """Download a remote encrypted `.vault` snapshot atomically to ``dest_path``."""
        ...
