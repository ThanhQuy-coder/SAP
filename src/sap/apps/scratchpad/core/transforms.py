"""Pure-Python text, JSON, encoding, timestamp, UUID, and SHA-256/512 transforms."""

from __future__ import annotations

import base64
import hashlib
import json
import urllib.parse
import uuid
from datetime import UTC, datetime


class ScratchpadTransformError(Exception):
    """Raised when an input payload cannot be decoded or parsed safely."""


def format_json_text(raw: str, *, indent: int = 2) -> str:
    """Validate and pretty-print a JSON string."""
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ScratchpadTransformError(f"Invalid JSON: {exc}") from exc
    return json.dumps(parsed, indent=indent, ensure_ascii=False)


def minify_json_text(raw: str) -> str:
    """Validate and compact JSON into a single line."""
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ScratchpadTransformError(f"Invalid JSON: {exc}") from exc
    return json.dumps(parsed, separators=(",", ":"), ensure_ascii=False)


def encode_base64_utf8(raw: str) -> str:
    """Encode UTF-8 text into standard Base64."""
    return base64.b64encode(raw.encode("utf-8")).decode("ascii")


def decode_base64_utf8(raw: str) -> str:
    """Decode Base64 string into UTF-8 text."""
    try:
        decoded = base64.b64decode(raw.strip().encode("ascii"), validate=True)
        return decoded.decode("utf-8")
    except Exception as exc:
        raise ScratchpadTransformError("Invalid Base64 or UTF-8 payload") from exc


def encode_url_text(raw: str) -> str:
    """Percent-encode text for safe URL query usage."""
    return urllib.parse.quote(raw, safe="")


def decode_url_text(raw: str) -> str:
    """Decode percent-encoded URL text."""
    return urllib.parse.unquote(raw)


def generate_uuid_v4() -> str:
    """Generate a CSPRNG-backed UUID v4 string."""
    return str(uuid.uuid4())


def compute_sha256_sha512(raw: str) -> tuple[str, str]:
    """Compute SHA-256 and SHA-512 hex digests of UTF-8 text."""
    data = raw.encode("utf-8")
    return hashlib.sha256(data).hexdigest(), hashlib.sha512(data).hexdigest()


def current_timestamps() -> tuple[str, int]:
    """Return ``(iso_utc, unix_epoch_seconds)`` for the current UTC instant."""
    now = datetime.now(UTC)
    return now.strftime("%Y-%m-%dT%H:%M:%SZ"), int(now.timestamp())


def convert_unix_timestamp(raw: str) -> str:
    """Convert Unix seconds/milliseconds string or ISO-8601 date string cleanly."""
    text = raw.strip()
    if not text:
        iso, ts = current_timestamps()
        return f"UTC: {iso}\nUnix: {ts}"
    try:
        num = float(text)
        if abs(num) > 100_000_000_000:
            num /= 1000.0
        dt = datetime.fromtimestamp(num, tz=UTC)
        return f"UTC: {dt.strftime('%Y-%m-%dT%H:%M:%SZ')}\nUnix: {int(dt.timestamp())}"
    except ValueError:
        pass
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        dt_utc = dt.astimezone(UTC)
        return f"UTC: {dt_utc.strftime('%Y-%m-%dT%H:%M:%SZ')}\nUnix: {int(dt_utc.timestamp())}"
    except ValueError as exc:
        raise ScratchpadTransformError("Invalid timestamp or ISO-8601 date") from exc
