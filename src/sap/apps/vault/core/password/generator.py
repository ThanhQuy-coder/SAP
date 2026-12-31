"""CSPRNG password and Diceware passphrase generator using Python's secrets module."""

from __future__ import annotations

import secrets
from collections.abc import Sequence
from dataclasses import dataclass

from sap.apps.vault.core.exceptions import CryptoError
from sap.apps.vault.core.password.wordlist import MIN_WORDLIST_SIZE

UPPERCASE = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
LOWERCASE = "abcdefghijklmnopqrstuvwxyz"
DIGITS = "0123456789"
SYMBOLS = "!@#$%^&*-_=+?"
AMBIGUOUS_CHARS = frozenset("0OIl1")

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
MIN_PASSPHRASE_WORDS = 4
MAX_PASSPHRASE_WORDS = 10


@dataclass(frozen=True, slots=True)
class PasswordGenConfig:
    """Configuration for CSPRNG character password generation."""

    length: int = 16
    use_upper: bool = True
    use_lower: bool = True
    use_digits: bool = True
    use_symbols: bool = True
    exclude_ambiguous: bool = False


@dataclass(frozen=True, slots=True)
class PassphraseGenConfig:
    """Configuration for Diceware passphrase generation."""

    word_count: int = 5
    separator: str = "-"
    capitalize: bool = False


def _filter_ambiguous(charset: str, exclude_ambiguous: bool) -> str:
    if not exclude_ambiguous:
        return charset
    return "".join(ch for ch in charset if ch not in AMBIGUOUS_CHARS)


def generate_password(config: PasswordGenConfig | None = None) -> str:
    """Generate a random password guaranteeing at least one char per enabled class."""
    cfg = config if config is not None else PasswordGenConfig()
    if not (MIN_PASSWORD_LENGTH <= cfg.length <= MAX_PASSWORD_LENGTH):
        raise CryptoError(
            f"Password length must be between {MIN_PASSWORD_LENGTH} and {MAX_PASSWORD_LENGTH}"
        )

    pools: list[str] = []
    if cfg.use_upper:
        pools.append(_filter_ambiguous(UPPERCASE, cfg.exclude_ambiguous))
    if cfg.use_lower:
        pools.append(_filter_ambiguous(LOWERCASE, cfg.exclude_ambiguous))
    if cfg.use_digits:
        pools.append(_filter_ambiguous(DIGITS, cfg.exclude_ambiguous))
    if cfg.use_symbols:
        pools.append(_filter_ambiguous(SYMBOLS, cfg.exclude_ambiguous))

    pools = [pool for pool in pools if pool]
    if not pools:
        raise CryptoError("At least one character class must be enabled")
    if cfg.length < len(pools):
        raise CryptoError("Password length is smaller than the number of enabled character classes")

    chars = [secrets.choice(pool) for pool in pools]
    combined = "".join(pools)
    for _ in range(cfg.length - len(chars)):
        chars.append(secrets.choice(combined))

    # Fisher-Yates shuffle backed by CSPRNG secrets.randbelow
    for idx in range(len(chars) - 1, 0, -1):
        swap_idx = secrets.randbelow(idx + 1)
        chars[idx], chars[swap_idx] = chars[swap_idx], chars[idx]

    return "".join(chars)


def generate_passphrase(
    wordlist: Sequence[str],
    config: PassphraseGenConfig | None = None,
) -> str:
    """Generate a Diceware passphrase from a validated wordlist using CSPRNG."""
    cfg = config if config is not None else PassphraseGenConfig()
    if not (MIN_PASSPHRASE_WORDS <= cfg.word_count <= MAX_PASSPHRASE_WORDS):
        raise CryptoError(
            "Passphrase word_count must be between "
            f"{MIN_PASSPHRASE_WORDS} and {MAX_PASSPHRASE_WORDS}"
        )
    if len(wordlist) < MIN_WORDLIST_SIZE:
        raise CryptoError(f"Wordlist must have at least {MIN_WORDLIST_SIZE} words")

    chosen: list[str] = []
    for _ in range(cfg.word_count):
        word = secrets.choice(wordlist)
        chosen.append(word.capitalize() if cfg.capitalize else word)
    return cfg.separator.join(chosen)
