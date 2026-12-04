"""通用工具：日期解析、状态派生、文本清理。"""

from datetime import date, datetime, timedelta
from typing import Optional

APP_VERSION = "1.1.1"


def today() -> date:
    return date.today()


def today_str() -> str:
    return date.today().isoformat()


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def parse_date(value) -> Optional[date]:
    """宽容解析 YYYY-MM-DD / YYYY/MM/DD / YYYY.MM.DD，非法值返回 None。"""
    if not value:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    text = str(value).strip()[:10]
    if not text:
        return None
    text = text.replace("/", "-").replace(".", "-")
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


def date_str(value) -> str:
    parsed = parse_date(value)
    return parsed.isoformat() if parsed else ""


def add_days(value, days: int) -> str:
    parsed = parse_date(value)
    if not parsed:
        return ""
    return (parsed + timedelta(days=int(days))).isoformat()


def days_left(target) -> Optional[int]:
    parsed = parse_date(target)
    if not parsed:
        return None
    return (parsed - date.today()).days


def expiry_status(left: Optional[int], warn_days: int = 30) -> str:
    if left is None:
        return "none"
    if left < 0:
        return "expired"
    if left <= int(warn_days):
        return "expiring"
    return "ok"


def stock_status(quantity: Optional[float], est_days: Optional[int], runout_days: int) -> str:
    if quantity is None:
        return "unknown"
    if quantity <= 0:
        return "empty"
    if est_days is not None and est_days <= int(runout_days):
        return "low"
    return "ok"


def age_text(birthday: Optional[str]) -> str:
    born = parse_date(birthday)
    if not born:
        return ""
    now = date.today()
    months = (now.year - born.year) * 12 + (now.month - born.month)
    if now.day < born.day:
        months -= 1
    months = max(months, 0)
    years, rest = divmod(months, 12)
    if years and rest:
        return f"{years} 岁 {rest} 个月"
    if years:
        return f"{years} 岁"
    if months:
        return f"{months} 个月"
    days = max((now - born).days, 0)
    return f"{days} 天"


def clean(value, default: str = "") -> str:
    if value is None:
        return default
    return str(value).strip()


def to_float(value) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def to_int(value) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def month_bounds(value: str) -> tuple[str, str]:
    """'2026-12' -> ('2026-12-01', '2026-12-31')；非法输入回退本月。"""
    try:
        year, month = value.split("-")[:2]
        first = date(int(year), int(month), 1)
    except (ValueError, AttributeError):
        first = date.today().replace(day=1)
    if first.month == 12:
        nxt = date(first.year + 1, 1, 1)
    else:
        nxt = date(first.year, first.month + 1, 1)
    return first.isoformat(), (nxt - timedelta(days=1)).isoformat()
