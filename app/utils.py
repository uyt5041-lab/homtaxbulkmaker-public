import re
from datetime import date, datetime
from typing import Any, Optional


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\n", " ").replace("\r", " ").strip()
    if text.lower() == "nan":
        return ""
    return re.sub(r"\s+", " ", text)


def normalize_biz_no(value: Any) -> str:
    digits = re.sub(r"\D", "", clean_text(value))
    return digits if len(digits) == 10 else ""


def normalize_branch_no(value: Any) -> str:
    return re.sub(r"\s+", "", clean_text(value))


def normalize_email(value: Any) -> str:
    return clean_text(value).lower()


def is_valid_email(value: Any) -> bool:
    email = normalize_email(value)
    return bool(email) and bool(EMAIL_RE.match(email))


def parse_int_value(value: Any) -> Optional[int]:
    text = clean_text(value).replace(",", "")
    if not text:
        return None
    try:
        return int(round(float(text)))
    except ValueError:
        return None


def parse_date_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()

    text = clean_text(value)
    if not text:
        return ""

    for fmt in ("%Y-%m-%d", "%Y.%m.%d", "%Y/%m/%d", "%Y%m%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue

    digits = re.sub(r"\D", "", text)
    if len(digits) == 8:
        try:
            return datetime.strptime(digits, "%Y%m%d").date().isoformat()
        except ValueError:
            return ""

    return ""


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def value_rank_for_merge(value: str) -> int:
    if not value:
        return 0
    return len(value.strip())
