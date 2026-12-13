"""Unit tests for M1 password generator, Diceware passphrase, and zxcvbn policy."""

from __future__ import annotations

import pytest

from sap.core.exceptions import CryptoError, WeakPasswordPolicyError
from sap.core.password import (
    AMBIGUOUS_CHARS,
    DIGITS,
    LOWERCASE,
    SYMBOLS,
    UPPERCASE,
    PassphraseGenConfig,
    PasswordGenConfig,
    analyze_password_strength,
    generate_passphrase,
    generate_password,
    parse_wordlist,
    validate_master_password_policy,
)
from sap.infrastructure.resources import resource_path


def test_generate_password_guarantees_enabled_classes() -> None:
    """Generated passwords satisfy length and include at least one char per enabled set."""
    cfg = PasswordGenConfig(
        length=20,
        use_upper=True,
        use_lower=True,
        use_digits=True,
        use_symbols=True,
        exclude_ambiguous=True,
    )
    pwd = generate_password(cfg)
    assert len(pwd) == 20
    assert any(ch in UPPERCASE for ch in pwd)
    assert any(ch in LOWERCASE for ch in pwd)
    assert any(ch in DIGITS for ch in pwd)
    assert any(ch in SYMBOLS for ch in pwd)
    assert all(ch not in AMBIGUOUS_CHARS for ch in pwd)


def test_generate_password_invalid_configs() -> None:
    """Generator rejects invalid lengths and empty character pools."""
    with pytest.raises(CryptoError):
        generate_password(PasswordGenConfig(length=7))

    with pytest.raises(CryptoError):
        generate_password(PasswordGenConfig(length=129))

    with pytest.raises(CryptoError):
        generate_password(
            PasswordGenConfig(
                length=16,
                use_upper=False,
                use_lower=False,
                use_digits=False,
                use_symbols=False,
            )
        )


def test_generate_passphrase_from_bundled_wordlist() -> None:
    """Bundled Diceware wordlist parses cleanly and generates valid passphrases."""
    raw = resource_path("assets/wordlists/diceware_en.txt").read_text(encoding="utf-8")
    wordlist = parse_wordlist(raw)
    assert len(wordlist) >= 1296

    phrase = generate_passphrase(
        wordlist,
        PassphraseGenConfig(word_count=5, separator="_", capitalize=True),
    )
    parts = phrase.split("_")
    assert len(parts) == 5
    assert all(part[0].isupper() for part in parts)

    with pytest.raises(CryptoError):
        generate_passphrase(wordlist, PassphraseGenConfig(word_count=3))

    with pytest.raises(CryptoError):
        parse_wordlist("only\nthree\nwords\n")


def test_zxcvbn_strength_and_master_password_policy() -> None:
    """Strength analyzer and Master Password policy enforce length >= 12 and zxcvbn gates."""
    empty_report = analyze_password_strength("")
    assert empty_report.score == 0
    assert empty_report.meets_master_policy is False

    weak_report = analyze_password_strength("qwerty123456")
    assert weak_report.score < 2
    assert weak_report.meets_master_policy is False
    with pytest.raises(WeakPasswordPolicyError):
        validate_master_password_policy("qwerty123456")

    short_strong = "X9!kL#2p"
    with pytest.raises(WeakPasswordPolicyError):
        validate_master_password_policy(short_strong)

    strong_pwd = "correct-horse-92-velvet-lamp!"
    strong_report = validate_master_password_policy(strong_pwd)
    assert strong_report.score >= 3
    assert strong_report.meets_master_policy is True
    assert strong_report.requires_warning_ack is False
