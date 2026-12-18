"""Pure-Python offline JWT (RFC 7519) decoder and local-time claim inspector."""

from __future__ import annotations

import base64
import binascii
import json
from dataclasses import dataclass
from datetime import UTC, datetime, tzinfo

from sap.apps.scratchpad.core.transforms import ScratchpadTransformError


@dataclass(frozen=True, slots=True)
class JwtDecodeResult:
    """Structured offline JWT decode output with local/UTC timestamps and expiry status."""

    header: dict[str, object]
    payload: dict[str, object]
    header_json: str
    payload_json: str
    signature_b64: str
    algorithm: str
    is_alg_none: bool
    has_signature: bool
    iat_local: str | None
    iat_utc: str | None
    exp_local: str | None
    exp_utc: str | None
    nbf_local: str | None
    nbf_utc: str | None
    is_expired: bool
    is_not_yet_valid: bool
    status: str  # "valid_time" | "expired" | "not_yet_valid" | "no_exp"
    time_delta_seconds: int | None
    warnings: tuple[str, ...]


def _b64url_decode_json_object(segment: str, *, label: str) -> dict[str, object]:
    cleaned = segment.strip()
    if not cleaned:
        raise ScratchpadTransformError(f"Empty JWT {label} segment")
    if "+" in cleaned or "/" in cleaned:
        raise ScratchpadTransformError(f"Invalid Base64URL character in JWT {label}")
    padded = cleaned + ("=" * (-len(cleaned) % 4))
    try:
        raw_bytes = base64.urlsafe_b64decode(padded.encode("ascii"))
        text = raw_bytes.decode("utf-8")
        parsed = json.loads(text)
    except (UnicodeEncodeError, UnicodeDecodeError, binascii.Error, json.JSONDecodeError) as exc:
        raise ScratchpadTransformError(f"Invalid JWT {label} payload") from exc
    if not isinstance(parsed, dict):
        raise ScratchpadTransformError(f"JWT {label} must be a JSON object")
    return {str(k): v for k, v in parsed.items()}


def _format_utc_offset(dt: datetime) -> str:
    offset = dt.utcoffset()
    if offset is None:
        return "UTC"
    total_mins = int(offset.total_seconds() // 60)
    sign = "+" if total_mins >= 0 else "-"
    abs_mins = abs(total_mins)
    hours, mins = divmod(abs_mins, 60)
    return f"UTC{sign}{hours:02d}:{mins:02d}"


def _parse_numeric_claim(
    payload: dict[str, object],
    key: str,
    *,
    local_tz: tzinfo,
) -> tuple[datetime | None, str | None, str | None]:
    raw = payload.get(key)
    if raw is None or isinstance(raw, bool):
        return None, None, None
    if not isinstance(raw, (int, float, str)):
        return None, None, None
    try:
        epoch = float(raw)
        dt_utc = datetime.fromtimestamp(epoch, tz=UTC)
    except (ValueError, OverflowError, OSError):
        return None, None, None
    dt_local = dt_utc.astimezone(local_tz)
    local_str = f"{dt_local.strftime('%Y-%m-%d %H:%M:%S')} ({_format_utc_offset(dt_local)})"
    utc_str = dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    return dt_utc, local_str, utc_str


def decode_jwt_offline(
    raw_token: str,
    *,
    now: datetime | None = None,
    local_tz: tzinfo | None = None,
) -> JwtDecodeResult:
    """Decode a JWT string offline without verifying signature or making network requests."""
    token = raw_token.strip()
    if not token:
        raise ScratchpadTransformError("JWT input is empty")
    if token[:7].lower() == "bearer ":
        token = token[7:].strip()
    if not token:
        raise ScratchpadTransformError("JWT input is empty")

    parts = token.split(".")
    if len(parts) not in (2, 3):
        raise ScratchpadTransformError("JWT must contain 3 dot-separated segments")

    header_seg = parts[0]
    payload_seg = parts[1]
    sig_seg = parts[2] if len(parts) == 3 else ""

    header = _b64url_decode_json_object(header_seg, label="header")
    payload = _b64url_decode_json_object(payload_seg, label="payload")

    header_json = json.dumps(header, indent=2, ensure_ascii=False)
    payload_json = json.dumps(payload, indent=2, ensure_ascii=False)

    algorithm = str(header.get("alg", "")).strip() or "unknown"
    is_alg_none = algorithm.lower() == "none"
    has_signature = bool(sig_seg.strip())

    warnings: list[str] = []
    if is_alg_none:
        warnings.append("alg_none")
    if not has_signature:
        warnings.append("missing_signature")

    ref_now = (now if now is not None else datetime.now(UTC)).astimezone(UTC)
    resolved_tz = local_tz if local_tz is not None else (datetime.now().astimezone().tzinfo or UTC)

    _iat_dt, iat_local, iat_utc = _parse_numeric_claim(payload, "iat", local_tz=resolved_tz)
    exp_dt, exp_local, exp_utc = _parse_numeric_claim(payload, "exp", local_tz=resolved_tz)
    nbf_dt, nbf_local, nbf_utc = _parse_numeric_claim(payload, "nbf", local_tz=resolved_tz)

    is_expired = False
    is_not_yet_valid = False
    time_delta_seconds: int | None = None
    status = "no_exp"

    if exp_dt is not None:
        delta_s = int((exp_dt - ref_now).total_seconds())
        time_delta_seconds = delta_s
        if delta_s <= 0:
            is_expired = True
            status = "expired"
        elif nbf_dt is not None and ref_now < nbf_dt:
            is_not_yet_valid = True
            status = "not_yet_valid"
        else:
            status = "valid_time"
    elif nbf_dt is not None and ref_now < nbf_dt:
        is_not_yet_valid = True
        status = "not_yet_valid"
        time_delta_seconds = int((nbf_dt - ref_now).total_seconds())

    return JwtDecodeResult(
        header=header,
        payload=payload,
        header_json=header_json,
        payload_json=payload_json,
        signature_b64=sig_seg.strip(),
        algorithm=algorithm,
        is_alg_none=is_alg_none,
        has_signature=has_signature,
        iat_local=iat_local,
        iat_utc=iat_utc,
        exp_local=exp_local,
        exp_utc=exp_utc,
        nbf_local=nbf_local,
        nbf_utc=nbf_utc,
        is_expired=is_expired,
        is_not_yet_valid=is_not_yet_valid,
        status=status,
        time_delta_seconds=time_delta_seconds,
        warnings=tuple(warnings),
    )
