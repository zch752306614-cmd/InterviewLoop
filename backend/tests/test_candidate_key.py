"""Tests for M9b candidate identity extraction and stable key hashing."""

from app.services.candidate_key import (
    candidate_identity,
    candidate_key_for_resume,
    extract_email,
    extract_name,
)


def test_extract_name_and_email_from_resume_text() -> None:
    """姓名 and 邮箱 are extracted from resume content only, tolerating full-width punctuation."""
    raw = "姓名： 李四 \n邮箱：Alice@Example.COM\n5 年 Python 经验"
    assert extract_name(raw) == "李四"
    assert extract_email(raw) == "alice@example.com"

    identity = candidate_identity(raw, 7)
    assert identity.name == "李四"
    assert identity.email == "alice@example.com"
    assert identity.weak is False


def test_normalization_folds_width_case_and_spaces() -> None:
    """Equivalent identities produce the same key regardless of formatting."""
    first = candidate_identity("姓名：张三\n邮箱：Zhang.San@Example.com", 1)
    second = candidate_identity("姓名： 张三  \n邮箱：zhang.san@example.com", 99)
    assert first.key == second.key
    assert candidate_key_for_resume("姓名：张三\n邮箱：Zhang.San@Example.com", 1) == first.key
    assert extract_name("姓名：ＥＮＧＬＩＳＨ") == "english"


def test_email_only_identity_is_not_weak() -> None:
    """An email found in the resume is sufficient for a non-weak key."""
    identity = candidate_identity("联系方式：bob@example.com", 3)
    assert identity.name == ""
    assert identity.email == "bob@example.com"
    assert identity.weak is False


def test_weak_fallback_uses_resume_id_and_never_login_email() -> None:
    """Without a name or resume email, the key falls back to resume_id with weak=True."""
    first = candidate_identity("5 年后端经验，熟悉 FastAPI", 11)
    second = candidate_identity("5 年后端经验，熟悉 FastAPI", 12)
    assert first.weak is True and first.name == "" and first.email == ""
    assert first.key != second.key
