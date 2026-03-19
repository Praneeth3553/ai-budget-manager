from __future__ import annotations

import calendar as py_calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Iterable

from models import (
    FREQ_MONTHLY,
    FREQ_ONE_TIME,
    FREQ_WEEKLY,
    ExpenseCategory,
    ExpenseEntry,
    STATUS_PENDING,
)


def last_day_of_month(year: int, month: int) -> int:
    return py_calendar.monthrange(year, month)[1]


def safe_day_of_month(year: int, month: int, day: int) -> date:
    day = max(1, min(int(day), last_day_of_month(year, month)))
    return date(year, month, day)


def compute_cycle_bounds(credit_day: int, ref: date | None = None) -> tuple[date, date]:
    """
    Cycle starts at the salary credit day and ends at the next salary credit day.
    Example: credit_day=6
      - if ref=2026-03-02 => start=2026-02-06, end=2026-03-06
      - if ref=2026-03-19 => start=2026-03-06, end=2026-04-06
    End date is exclusive.
    """
    if ref is None:
        ref = date.today()

    credit_day = int(credit_day)
    # Candidate credit date in the same month as `ref`.
    candidate = safe_day_of_month(ref.year, ref.month, credit_day)
    if ref < candidate:
        # Cycle started last month.
        prev_year = ref.year
        prev_month = ref.month - 1
        if prev_month == 0:
            prev_month = 12
            prev_year -= 1
        start = safe_day_of_month(prev_year, prev_month, credit_day)
    else:
        start = candidate

    # End is next month's credit date.
    end_year = start.year
    end_month = start.month + 1
    if end_month == 13:
        end_month = 1
        end_year += 1
    end = safe_day_of_month(end_year, end_month, credit_day)
    return start, end


def parse_specific_day(category: ExpenseCategory) -> int | None:
    """
    The setup UI stores `specific_date` as a day-of-month string (e.g. "3").
    """
    if category.specific_date is None:
        return None
    s = str(category.specific_date).strip()
    if not s:
        return None
    try:
        return int(s)
    except ValueError:
        return None


def daterange_inclusive(start: date, end_exclusive: date) -> Iterable[date]:
    cur = start
    while cur < end_exclusive:
        yield cur
        cur += timedelta(days=1)


def generate_recurring_entries_for_cycle(user, start: date, end: date) -> int:
    """
    Create missing recurring entries for a cycle window. Returns number created.
    """
    created = 0

    # Late imports to avoid circular dependencies.
    from extensions import db

    for cat in user.categories:
        existing_count = (
            ExpenseEntry.query.filter_by(
                user_id=user.id,
                category_id=cat.id,
                created_from="RECURRING",
            )
            .filter(ExpenseEntry.date >= start, ExpenseEntry.date < end)
            .count()
        )
        if existing_count > 0:
            continue

        day_hint = parse_specific_day(cat)

        if cat.frequency == FREQ_ONE_TIME:
            if day_hint is not None:
                occurrence = safe_day_of_month(start.year, start.month, day_hint)
            else:
                occurrence = start
            if start <= occurrence < end:
                db.session.add(
                    ExpenseEntry(
                        user_id=user.id,
                        category_id=cat.id,
                        custom_category_name=None,
                        date=occurrence,
                        amount=cat.expected_amount,
                        status=STATUS_PENDING,
                        created_from="RECURRING",
                    )
                )
                created += 1

        elif cat.frequency == FREQ_MONTHLY:
            # Cycle can span at most 2 salary-credit months; still handle general case.
            cur_year, cur_month = start.year, start.month
            while True:
                occurrence = safe_day_of_month(cur_year, cur_month, day_hint if day_hint else start.day)
                if start <= occurrence < end:
                    db.session.add(
                        ExpenseEntry(
                            user_id=user.id,
                            category_id=cat.id,
                            custom_category_name=None,
                            date=occurrence,
                            amount=cat.expected_amount,
                            status=STATUS_PENDING,
                            created_from="RECURRING",
                        )
                    )
                    created += 1

                # Advance month
                cur_month += 1
                if cur_month == 13:
                    cur_month = 1
                    cur_year += 1

                # Stop once we passed the cycle end month.
                if date(cur_year, cur_month, 1) >= end.replace(day=1):
                    break

        elif cat.frequency == FREQ_WEEKLY:
            if day_hint is not None:
                first = safe_day_of_month(start.year, start.month, day_hint)
                # If first is before start, shift forward by weeks until it lands in/after start.
                if first < start:
                    days_diff = (start - first).days
                    weeks = days_diff // 7
                    first = first + timedelta(days=weeks * 7)
                    if first < start:
                        first += timedelta(days=7)
            else:
                first = start

            cur = first
            while cur < end:
                if cur >= start:
                    db.session.add(
                        ExpenseEntry(
                            user_id=user.id,
                            category_id=cat.id,
                            custom_category_name=None,
                            date=cur,
                            amount=cat.expected_amount,
                            status=STATUS_PENDING,
                            created_from="RECURRING",
                        )
                    )
                    created += 1
                cur += timedelta(days=7)

        else:
            # Unknown frequency; skip.
            continue

    return created

