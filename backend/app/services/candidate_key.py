"""Candidate identity extraction and stable key hashing (sixth-stage M9b).

口径：以简历原文中的姓名为主，邮箱仅在简历原文出现时纳入；两者都缺失时
用 resume_id 兜底并标记为弱匹配，绝不借用登录账号邮箱（同一用户可能代表多人）。
纯函数模块，Alembic 回填与运行期写入共用同一套口径，避免漂移。
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass

_NAME_PATTERN = re.compile(r"(?:姓名|名字|应聘者|候选人)\s*[:：]\s*([^\s,，;；、。\n]+)")
_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


@dataclass(frozen=True)
class CandidateIdentity:
    """Normalized identity extracted from one resume."""

    key: str
    name: str
    email: str
    weak: bool


def _normalize(raw: str) -> str:
    """Fold full-width characters, trim whitespace and case-fold Latin text."""
    return " ".join(unicodedata.normalize("NFKC", raw).split()).casefold()


def extract_name(raw_text: str) -> str:
    """Extract the candidate name from a resume text, or return an empty string."""
    match = _NAME_PATTERN.search(unicodedata.normalize("NFKC", raw_text))
    if match is None:
        return ""
    return _normalize(match.group(1))[:64]


def extract_email(raw_text: str) -> str:
    """Extract the first email address appearing in a resume text."""
    match = _EMAIL_PATTERN.search(unicodedata.normalize("NFKC", raw_text))
    return _normalize(match.group(0)) if match else ""


def candidate_identity(raw_text: str, resume_id: int) -> CandidateIdentity:
    """Derive the stable candidate key from resume content, with a weak fallback."""
    name = extract_name(raw_text)
    email = extract_email(raw_text)
    if name or email:
        raw_key = f"name:{name}|email:{email}"
        weak = False
    else:
        raw_key = f"resume:{resume_id}"
        weak = True
    return CandidateIdentity(
        key=hashlib.sha256(raw_key.encode("utf-8")).hexdigest(),
        name=name,
        email=email,
        weak=weak,
    )


def candidate_key_for_resume(raw_text: str, resume_id: int) -> str:
    """Return only the hashed key, convenient for writes and migration backfill."""
    return candidate_identity(raw_text, resume_id).key
