"""Legacy exports. New callers use sap.platform.settings_service or sap.apps.vault."""

from sap.apps.vault.application.audit_service import AuditFinding, AuditService, SecurityAuditReport
from sap.apps.vault.application.auth_service import (
    AuthService,
    CreateVaultResult,
    read_keyfile_bytes,
    write_generated_keyfile,
)
from sap.apps.vault.application.backup_service import BackupService
from sap.apps.vault.application.clipboard_service import ClipboardService
from sap.apps.vault.application.entry_service import EntryService, normalize_search_text
from sap.apps.vault.application.session_state import UnlockedSession
from sap.apps.vault.application.sync_service import (
    MAX_ROTATED_VERSIONS,
    SyncCheckResult,
    SyncService,
    SyncStatus,
    compute_file_sha256,
)
from sap.platform.settings_service import (
    VALID_NOTEPAD_LINE_SPACINGS,
    AppSettings,
    NotepadSettings,
    PlatformSettings,
    SettingsService,
    default_app_data_dir,
    default_notepad_dir,
    default_scheduler_dir,
    default_settings_path,
    default_vaults_dir,
)

__all__ = [
    "MAX_ROTATED_VERSIONS",
    "VALID_NOTEPAD_LINE_SPACINGS",
    "AppSettings",
    "AuditFinding",
    "AuditService",
    "AuthService",
    "BackupService",
    "ClipboardService",
    "CreateVaultResult",
    "EntryService",
    "NotepadSettings",
    "PlatformSettings",
    "SecurityAuditReport",
    "SettingsService",
    "SyncCheckResult",
    "SyncService",
    "SyncStatus",
    "UnlockedSession",
    "compute_file_sha256",
    "default_app_data_dir",
    "default_notepad_dir",
    "default_scheduler_dir",
    "default_settings_path",
    "default_vaults_dir",
    "normalize_search_text",
    "read_keyfile_bytes",
    "write_generated_keyfile",
]
