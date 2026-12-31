"""Password strength evaluation using zxcvbn and SAP Master Password policy."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from sap.apps.vault.core.exceptions import WeakPasswordPolicyError

# zxcvbn dictionary tables are imported lazily inside analyze_password_strength().

MASTER_PASSWORD_MIN_LENGTH = 12


@dataclass(frozen=True, slots=True)
class PasswordStrengthReport:
    """Structured zxcvbn strength evaluation and Master Password policy status."""

    score: int
    crack_time_display: str
    warning_code: str | None
    suggestion_codes: tuple[str, ...]
    raw_warning: str
    raw_suggestions: tuple[str, ...]
    meets_minimum_length: bool
    meets_master_policy: bool
    requires_warning_ack: bool


def _map_warning_code(warning: str) -> str | None:
    if not warning:
        return None
    lower = warning.lower()
    if "straight row" in lower or "keyboard" in lower or "short keyboard" in lower:
        return "keyboard_pattern"
    if "repeat" in lower:
        return "repeated_chars"
    if "sequence" in lower:
        return "sequence_pattern"
    if "date" in lower or "year" in lower:
        return "date_pattern"
    if "top-10" in lower or "top-100" in lower or "common" in lower:
        return "common_password"
    if "name" in lower:
        return "personal_name"
    return "general_weak"


def _map_suggestion_codes(
    password: str,
    score: int,
    raw_suggestions: Sequence[str],
) -> tuple[str, ...]:
    codes: list[str] = []
    if len(password) < MASTER_PASSWORD_MIN_LENGTH:
        codes.append("increase_length")
    for item in raw_suggestions:
        lower = item.lower()
        if "another word" in lower or "few words" in lower:
            codes.append("add_unrelated_words")
        elif "capitalization" in lower or "all-uppercase" in lower:
            codes.append("mix_casing")
        elif "predictable" in lower or "substitutions" in lower or "l33t" in lower:
            codes.append("avoid_leet_substitutions")
        elif "repeated" in lower:
            codes.append("avoid_repeats")
        elif "dates" in lower or "years" in lower:
            codes.append("avoid_dates")
        elif "keyboard" in lower or "sequences" in lower:
            codes.append("avoid_sequences")
    if score < 3 and "add_unrelated_words" not in codes:
        codes.append("use_passphrase_or_random")
    deduped: list[str] = []
    for code in codes:
        if code not in deduped:
            deduped.append(code)
    return tuple(deduped)


def analyze_password_strength(
    password: str,
    user_inputs: Sequence[str] = (),
) -> PasswordStrengthReport:
    """Evaluate password strength with zxcvbn and map localized guidance codes."""
    if not password:
        return PasswordStrengthReport(
            score=0,
            crack_time_display="instant",
            warning_code="empty_password",
            suggestion_codes=("increase_length", "use_passphrase_or_random"),
            raw_warning="",
            raw_suggestions=(),
            meets_minimum_length=False,
            meets_master_policy=False,
            requires_warning_ack=False,
        )

    from zxcvbn import zxcvbn

    result = zxcvbn(password, user_inputs=list(user_inputs))
    score = int(result["score"])
    crack_times = result.get("crack_times_display", {})
    crack_display = str(crack_times.get("offline_slow_hashing_1e4_per_second", "unknown"))
    feedback = result.get("feedback", {})
    raw_warning = str(feedback.get("warning") or "")
    raw_suggestions = tuple(str(s) for s in (feedback.get("suggestions") or []))

    meets_len = len(password) >= MASTER_PASSWORD_MIN_LENGTH
    meets_policy = meets_len and score >= 2
    requires_ack = meets_len and score == 2

    return PasswordStrengthReport(
        score=score,
        crack_time_display=crack_display,
        warning_code=_map_warning_code(raw_warning),
        suggestion_codes=_map_suggestion_codes(password, score, raw_suggestions),
        raw_warning=raw_warning,
        raw_suggestions=raw_suggestions,
        meets_minimum_length=meets_len,
        meets_master_policy=meets_policy,
        requires_warning_ack=requires_ack,
    )


def validate_master_password_policy(
    password: str,
    *,
    allow_score_2: bool = False,
    user_inputs: Sequence[str] = (),
) -> PasswordStrengthReport:
    """Enforce SAP Master Password creation policy (len >= 12 and zxcvbn score >= 2/3)."""
    report = analyze_password_strength(password, user_inputs=user_inputs)
    if not report.meets_minimum_length:
        raise WeakPasswordPolicyError("Master password must be at least 12 characters")
    if report.score < 2:
        raise WeakPasswordPolicyError("Master password strength score must be at least 2")
    if report.score == 2 and not allow_score_2:
        raise WeakPasswordPolicyError("Master password score 2 requires explicit acknowledgement")
    return report
