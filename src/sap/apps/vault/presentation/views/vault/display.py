"""Shared presentation formatting for Vault entries."""


def format_display_timestamp(raw: str) -> str:
    if len(raw) >= 16 and "T" in raw:
        return raw[:16].replace("T", " ")
    return raw
