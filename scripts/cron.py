from __future__ import annotations

"""Minimal cron expression parser + next-run computation.

Supports the standard 5-field form: `m h dom mon dow`.
Features:
    * any-value wildcard
    , comma-separated lists
    - inclusive ranges
    / step values (e.g. */15, 0-30/5)
    Numeric DoW: 0=Mon..6=Sun  (matches Python `dt.weekday()`)

This is just enough for the schedule composer's output. We don't need full
crontab grammar (named day/months, @yearly aliases, jitter, etc.).
"""

from datetime import datetime, timedelta
from typing import Iterable, List, Optional, Tuple

FIELD_RANGES: List[Tuple[str, int, int]] = [
    ("minute", 0, 59),
    ("hour", 0, 23),
    ("dom", 1, 31),
    ("month", 1, 12),
    ("dow", 0, 6),  # Mon=0..Sun=6
]


class CronError(ValueError):
    pass


def _parse_field(spec: str, lo: int, hi: int, name: str) -> List[int]:
    if not spec:
        raise CronError(f"empty {name} field")
    if spec == "*":
        return list(range(lo, hi + 1))
    out: List[int] = []
    for chunk in spec.split(","):
        step = 1
        if "/" in chunk:
            base, step_s = chunk.split("/", 1)
            try:
                step = int(step_s)
            except ValueError as exc:
                raise CronError(f"bad step in {name}: {chunk}") from exc
            if step <= 0:
                raise CronError(f"non-positive step in {name}: {chunk}")
            chunk = base
        if chunk == "*" or chunk == "":
            start, end = lo, hi
        elif "-" in chunk:
            a, b = chunk.split("-", 1)
            try:
                start, end = int(a), int(b)
            except ValueError as exc:
                raise CronError(f"bad range in {name}: {chunk}") from exc
        else:
            try:
                start = end = int(chunk)
            except ValueError as exc:
                raise CronError(f"bad value in {name}: {chunk}") from exc
        if start < lo or end > hi or start > end:
            raise CronError(f"out-of-range {name}: {chunk} not in [{lo},{hi}]")
        out.extend(range(start, end + 1, step))
    return sorted(set(out))


def parse_cron(expr: str) -> List[List[int]]:
    parts = expr.strip().split()
    if len(parts) != 5:
        raise CronError(f"expected 5 cron fields, got {len(parts)}: {expr!r}")
    return [
        _parse_field(parts[i], lo, hi, name)
        for i, (name, lo, hi) in enumerate(FIELD_RANGES)
    ]


def is_due(parsed: List[List[int]], dt: datetime) -> bool:
    minute = dt.minute
    hour = dt.hour
    dom = dt.day
    month = dt.month
    dow = dt.weekday()  # Mon=0..Sun=6
    return (
        minute in parsed[0]
        and hour in parsed[1]
        and dom in parsed[2]
        and month in parsed[3]
        and dow in parsed[4]
    )


def next_run(expr: str, after: Optional[datetime] = None) -> Optional[datetime]:
    """Smallest datetime > `after` that matches the cron expression.

    Returns naive datetime in the same timezone as `after` (or local now if
    none given). We scan minute-by-minute up to 366 days, which is plenty
    given the schedule composer can't construct expressions that never match.
    """
    parsed = parse_cron(expr)
    base = (after or datetime.now()).replace(second=0, microsecond=0) + timedelta(minutes=1)
    end = base + timedelta(days=366)
    cursor = base
    while cursor < end:
        if is_due(parsed, cursor):
            return cursor
        cursor += timedelta(minutes=1)
    return None


def describe(expr: str) -> str:
    """Human-friendly summary like 'every weekday at 09:30'. Best-effort."""
    try:
        m, h, dom, mon, dow = expr.strip().split()
    except ValueError:
        return expr
    if dom != "*" or mon != "*":
        return expr  # Composer never emits these — fall back to raw
    try:
        hour = int(h) if h.isdigit() else None
        minute = int(m) if m.isdigit() else None
    except Exception:
        return expr
    if hour is None or minute is None:
        return expr
    when = f"{hour:02d}:{minute:02d}"
    day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    if dow == "*":
        days = "every day"
    else:
        try:
            picks = sorted({int(d) for d in dow.split(",")})
            if picks == [0, 1, 2, 3, 4]:
                days = "weekdays"
            elif picks == [5, 6]:
                days = "weekends"
            elif len(picks) == 7:
                days = "every day"
            else:
                days = ", ".join(day_names[d] for d in picks)
        except Exception:
            days = dow
    return f"{days} at {when}"
