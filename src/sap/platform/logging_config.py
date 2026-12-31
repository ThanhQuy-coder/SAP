"""Secret-safe logging configuration for SAP."""

from __future__ import annotations

import logging
import os
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

SENSITIVE_KEYS: frozenset[str] = frozenset(
    {
        "password",
        "master_password",
        "export_password",
        "recovery_key",
        "dek",
        "kek",
        "secret",
        "notes",
        "encrypted_blob",
        "wrapped_dek",
        "salt",
        "nonce",
        "totp_secret",
        "keyfile",
        "token",
        "access_token",
        "authorization",
        "passphrase",
        "quick_secret",
    }
)

_KEY_VALUE_PATTERN = re.compile(
    r'(?i)(["\']?(?:'
    + "|".join(sorted(SENSITIVE_KEYS))
    + r')["\']?\s*[:=]\s*)(?:"[^"]*"|\'[^\']*\'|\S+)'
)

_REDACTED = "[REDACTED]"


def redact_text(message: str) -> str:
    """Mask accidental key=value or JSON secret tokens in log text."""
    return _KEY_VALUE_PATTERN.sub(rf"\1{_REDACTED}", message)


class SecretRedactionFilter(logging.Filter):
    """Logging filter that strips or redacts sensitive keys and message patterns."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Redact sensitive attributes and message patterns in-place."""
        if isinstance(record.msg, str):
            record.msg = redact_text(record.msg)

        if isinstance(record.args, dict):
            redacted_dict: dict[str, object] = {}
            for key, value in record.args.items():
                if str(key).lower() in SENSITIVE_KEYS:
                    redacted_dict[str(key)] = _REDACTED
                elif isinstance(value, str):
                    redacted_dict[str(key)] = redact_text(value)
                else:
                    redacted_dict[str(key)] = value
            record.args = redacted_dict
        elif isinstance(record.args, tuple):
            record.args = tuple(
                redact_text(arg) if isinstance(arg, str) else arg for arg in record.args
            )

        for key in list(record.__dict__.keys()):
            if key.lower() in SENSITIVE_KEYS:
                record.__dict__[key] = _REDACTED

        return True


def default_log_dir() -> Path:
    """Return the default per-user log directory for SAP."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "SAP" / "logs"
    return Path.home() / ".local" / "share" / "SAP" / "logs"


def configure_logging(
    log_dir: Path | None = None,
    level: int = logging.INFO,
) -> logging.Logger:
    """Configure the ``sap`` logger with rotating file output and secret redaction."""
    logger = logging.getLogger("sap")
    logger.setLevel(level)
    logger.propagate = False

    for existing in list(logger.handlers):
        existing.close()
        logger.removeHandler(existing)

    target_dir = log_dir if log_dir is not None else default_log_dir()
    handler: logging.Handler
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        log_file = target_dir / "sap.log"
        handler = RotatingFileHandler(
            log_file,
            maxBytes=1_048_576,
            backupCount=3,
            encoding="utf-8",
        )
    except OSError:
        handler = logging.NullHandler()

    handler.setLevel(level)
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s"))
    handler.addFilter(SecretRedactionFilter())
    logger.addHandler(handler)
    return logger
