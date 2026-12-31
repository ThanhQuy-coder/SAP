"""Password health audit service detecting weak, reused, and stale passwords."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sap.apps.vault.application.session_state import UnlockedSession
from sap.apps.vault.core.models import EntrySummary, VaultEntry
from sap.apps.vault.core.password import analyze_password_strength

STALE_PASSWORD_DAYS = 365


@dataclass(frozen=True, slots=True)
class AuditFinding:
    """One flagged vault entry with health issue codes."""

    summary: EntrySummary
    is_weak: bool
    is_reused: bool
    is_stale: bool
    score: int


@dataclass(frozen=True, slots=True)
class SecurityAuditReport:
    """Aggregated password health summary across all active entries."""

    total_active: int
    weak_count: int
    reused_count: int
    stale_count: int
    findings: tuple[AuditFinding, ...]


def _parse_iso_utc(raw: str) -> datetime | None:
    if not raw:
        return None
    normalized = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


class AuditService:
    """Scans unlocked active entries for weak, reused, and >365-day-old passwords."""

    def audit_session(
        self,
        session: UnlockedSession,
        *,
        now: datetime | None = None,
    ) -> SecurityAuditReport:
        """Analyze active entries without persisting or logging plaintext passwords."""
        return self.audit_entries(session.list_entries(), now=now)

    def audit_entries(
        self,
        entries: Sequence[VaultEntry],
        *,
        now: datetime | None = None,
    ) -> SecurityAuditReport:
        """Analyze a snapshot of vault entries without logging plaintext secrets."""
        ref_time = datetime.now(tz=UTC) if now is None else now
        stale_cutoff = ref_time - timedelta(days=STALE_PASSWORD_DAYS)

        active = [entry for entry in entries if entry.deleted_at is None]
        digest_counts: dict[bytes, int] = {}
        entry_digests: dict[str, bytes] = {}
        for entry in active:
            digest = hashlib.sha256(entry.password.encode("utf-8")).digest()
            entry_digests[entry.entry_id] = digest
            digest_counts[digest] = digest_counts.get(digest, 0) + 1

        findings: list[AuditFinding] = []
        weak_count = 0
        reused_count = 0
        stale_count = 0

        for entry in active:
            report = analyze_password_strength(
                entry.password,
                user_inputs=(entry.title, entry.username, entry.url),
            )
            is_weak = report.score < 3
            is_reused = digest_counts[entry_digests[entry.entry_id]] > 1
            pw_dt = _parse_iso_utc(entry.password_updated_at)
            is_stale = pw_dt is not None and pw_dt < stale_cutoff

            if is_weak:
                weak_count += 1
            if is_reused:
                reused_count += 1
            if is_stale:
                stale_count += 1

            if is_weak or is_reused or is_stale:
                findings.append(
                    AuditFinding(
                        summary=entry.to_summary(),
                        is_weak=is_weak,
                        is_reused=is_reused,
                        is_stale=is_stale,
                        score=report.score,
                    )
                )

        return SecurityAuditReport(
            total_active=len(active),
            weak_count=weak_count,
            reused_count=reused_count,
            stale_count=stale_count,
            findings=tuple(findings),
        )
