"""Domain models for SAP account entries and non-secret summaries."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from sap.core.exceptions import VaultCorruptedError
from sap.core.models.vault import CipherAlgorithm


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(tz=UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class EntryCategory(StrEnum):
    """Language-independent built-in category slugs translated by presentation i18n."""

    WEB = "web"
    BANKING = "banking"
    GAME = "game"
    WORK = "work"
    SECURE_NOTE = "secure_note"


def category_slug(value: EntryCategory | str) -> str:
    """Return canonical string representation for built-in or custom categories."""
    return value.value if isinstance(value, EntryCategory) else str(value)


def normalize_category(raw: EntryCategory | str) -> EntryCategory | str:
    """Normalize a built-in Enum category or custom category label safely."""
    if isinstance(raw, EntryCategory):
        return raw
    cleaned = " ".join(str(raw).split())
    if not cleaned:
        return EntryCategory.WEB
    try:
        return EntryCategory(cleaned)
    except ValueError:
        return cleaned


@dataclass(slots=True)
class VaultEntry:
    """Decrypted account entry stored inside encrypted_blob."""

    entry_id: str
    title: str
    category: EntryCategory | str = EntryCategory.WEB
    tags: list[str] = field(default_factory=list)
    username: str = ""
    password: str = ""
    url: str = ""
    notes: str = ""
    favorite: bool = False
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)
    password_updated_at: str = field(default_factory=utc_now_iso)
    deleted_at: str | None = None
    record_version: int = 1
    cipher_id: CipherAlgorithm = CipherAlgorithm.AES_256_GCM
    schema_version: int = 1
    totp_secret: str = ""

    def to_payload_bytes(self) -> bytes:
        """Serialize sensitive entry fields to UTF-8 JSON bytes."""
        payload: dict[str, object] = {
            "schema_version": self.schema_version,
            "title": self.title,
            "category": category_slug(self.category),
            "tags": list(self.tags),
            "username": self.username,
            "password": self.password,
            "url": self.url,
            "notes": self.notes,
            "favorite": self.favorite,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "password_updated_at": self.password_updated_at,
            "deleted_at": self.deleted_at,
        }
        if self.totp_secret:
            payload["totp_secret"] = self.totp_secret
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    @classmethod
    def from_payload_bytes(
        cls,
        entry_id: str,
        raw: bytes,
        *,
        record_version: int,
        cipher_id: CipherAlgorithm,
    ) -> VaultEntry:
        """Deserialize UTF-8 JSON bytes into a VaultEntry instance."""
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise VaultCorruptedError("Corrupted entry JSON payload") from exc
        if not isinstance(data, dict):
            raise VaultCorruptedError("Entry payload must be a JSON object")

        try:
            category = normalize_category(str(data.get("category", EntryCategory.WEB.value)))
            raw_tags = data.get("tags", [])
            if not isinstance(raw_tags, list):
                raise VaultCorruptedError("Entry tags must be a list")
            tags = [str(item) for item in raw_tags]
            deleted_raw = data.get("deleted_at")
            deleted_at = str(deleted_raw) if deleted_raw is not None else None
            schema_ver = int(data.get("schema_version", 1))
            return cls(
                entry_id=entry_id,
                title=str(data["title"]),
                category=category,
                tags=tags,
                username=str(data.get("username", "")),
                password=str(data.get("password", "")),
                url=str(data.get("url", "")),
                notes=str(data.get("notes", "")),
                favorite=bool(data.get("favorite", False)),
                created_at=str(data.get("created_at", "")),
                updated_at=str(data.get("updated_at", "")),
                password_updated_at=str(data.get("password_updated_at", "")),
                deleted_at=deleted_at,
                record_version=record_version,
                cipher_id=cipher_id,
                schema_version=schema_ver,
                totp_secret=str(data.get("totp_secret", "")),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise VaultCorruptedError("Invalid entry payload structure") from exc

    def to_summary(self) -> EntrySummary:
        """Project non-secret summary fields for UI tables and search views."""
        return EntrySummary(
            entry_id=self.entry_id,
            title=self.title,
            category=self.category,
            tags=tuple(self.tags),
            username=self.username,
            url=self.url,
            favorite=self.favorite,
            created_at=self.created_at,
            updated_at=self.updated_at,
            password_updated_at=self.password_updated_at,
            deleted_at=self.deleted_at,
            cipher_id=self.cipher_id,
            has_totp=bool(self.totp_secret),
        )


@dataclass(frozen=True, slots=True)
class EntrySummary:
    """Non-secret entry projection safe for rendering in list/table widgets."""

    entry_id: str
    title: str
    category: EntryCategory | str
    tags: tuple[str, ...]
    username: str
    url: str
    favorite: bool
    created_at: str
    updated_at: str
    password_updated_at: str
    deleted_at: str | None
    cipher_id: CipherAlgorithm
    has_totp: bool = False
