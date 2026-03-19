from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Dict, List, Tuple

from flask import Blueprint, jsonify, render_template, request
from flask_login import current_user, login_required

from extensions import db
from models import ExpenseEntry, STATUS_PAID, STATUS_PENDING
from services.calendar_service import compute_cycle_bounds


analytics_bp = Blueprint("analytics", __name__)


def _parse_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def _to_float(v) -> float:
    if v is None:
        return 0.0
    if isinstance(v, Decimal):
        return float(v)
    return float(v)


def _current_cycle_bounds() -> Tuple[date, date]:
    today = date.today()
    credit_day = current_user.salary_credit_date
    if credit_day is None:
        raise ValueError("Missing salary credit date")
    return compute_cycle_bounds(credit_day, ref=today)


def _daterange(start: date, end_exclusive: date):
    cur = start
    while cur < end_exclusive:
        yield cur
        cur = cur.fromordinal(cur.toordinal() + 1)


@analytics_bp.route("/analytics/dashboard", methods=["GET"])
@login_required
def analytics_dashboard_page():
    if not current_user.setup_completed:
        return render_template("dashboard.html")  # fallback until sidebar is built
    return render_template("analytics_dashboard.html")


@analytics_bp.route("/api/analytics/daily", methods=["GET"])
@login_required
def analytics_daily_api():
    if not current_user.setup_completed:
        return jsonify({"error": "Setup required"}), 400

    start = _parse_date(request.args.get("start"))
    end = _parse_date(request.args.get("end"))
    if start is None or end is None:
        start, end = _current_cycle_bounds()

    if end <= start:
        return jsonify({"error": "Invalid date range"}), 400

    # Paid only.
    entries = (
        ExpenseEntry.query.filter(
            ExpenseEntry.user_id == current_user.id,
            ExpenseEntry.status == STATUS_PAID,
            ExpenseEntry.date >= start,
            ExpenseEntry.date < end,
        )
        .all()
    )

    day_sums: Dict[date, Decimal] = {d: Decimal("0.00") for d in _daterange(start, end)}
    for e in entries:
        if e.date in day_sums:
            day_sums[e.date] += e.amount or Decimal("0.00")

    labels: List[str] = []
    data: List[float] = []
    total = Decimal("0.00")
    for d in _daterange(start, end):
        labels.append(d.isoformat())
        val = day_sums[d]
        data.append(_to_float(val))
        total += val

    day_count = max(1, (end - start).days)
    avg_daily = _to_float(total / Decimal(day_count))
    min_daily = _to_float(min(day_sums.values()) if day_sums else Decimal("0.00"))
    max_daily = _to_float(max(day_sums.values()) if day_sums else Decimal("0.00"))

    return jsonify(
        {
            "labels": labels,
            "data": data,
            "stats": {
                "avg_daily": avg_daily,
                "min_daily": min_daily,
                "max_daily": max_daily,
                "total_spending": _to_float(total),
                "start": start.isoformat(),
                "end": end.isoformat(),
            },
        }
    )


@analytics_bp.route("/api/analytics/monthly", methods=["GET"])
@login_required
def analytics_monthly_api():
    if not current_user.setup_completed:
        return jsonify({"error": "Setup required"}), 400

    months = request.args.get("months", default="12")
    try:
        months = int(months)
    except ValueError:
        months = 12
    months = max(1, min(months, 60))

    today = date.today()
    # Range is calendar months: from first day of (months-1 ago) through last day of current month (exclusive next month).
    end = date(today.year, today.month, 1)
    # end is the first day of current month; we'll build forward to current month end by using exclusive end_next.
    # Create an exclusive end_next as first day of next month.
    if today.month == 12:
        end_next = date(today.year + 1, 1, 1)
    else:
        end_next = date(today.year, today.month + 1, 1)

    # start = first day of month (months-1 ago)
    start_year = today.year
    start_month = today.month - (months - 1)
    while start_month <= 0:
        start_month += 12
        start_year -= 1
    start = date(start_year, start_month, 1)

    # Paid only.
    entries = (
        ExpenseEntry.query.filter(
            ExpenseEntry.user_id == current_user.id,
            ExpenseEntry.status == STATUS_PAID,
            ExpenseEntry.date >= start,
            ExpenseEntry.date < end_next,
        )
        .all()
    )

    # Bucket by (year, month)
    buckets: Dict[Tuple[int, int], Decimal] = {}
    # Initialize buckets.
    cur = start
    while cur < end_next:
        buckets[(cur.year, cur.month)] = Decimal("0.00")
        # advance one month
        if cur.month == 12:
            cur = date(cur.year + 1, 1, 1)
        else:
            cur = date(cur.year, cur.month + 1, 1)

    for e in entries:
        key = (e.date.year, e.date.month)
        if key in buckets:
            buckets[key] += e.amount or Decimal("0.00")

    labels: List[str] = []
    data: List[float] = []
    total = Decimal("0.00")
    for key in sorted(buckets.keys()):
        y, m = key
        labels.append(date(y, m, 1).strftime("%b %Y"))
        val = buckets[key]
        data.append(_to_float(val))
        total += val

    month_count = max(1, len(buckets))
    avg_monthly = _to_float(total / Decimal(month_count))
    return jsonify(
        {
            "labels": labels,
            "data": data,
            "stats": {"avg_monthly": avg_monthly, "total_spending": _to_float(total)},
            "start": start.isoformat(),
            "end": end_next.isoformat(),
        }
    )


@analytics_bp.route("/api/analytics/category", methods=["GET"])
@login_required
def analytics_category_api():
    if not current_user.setup_completed:
        return jsonify({"error": "Setup required"}), 400

    start = _parse_date(request.args.get("start"))
    end = _parse_date(request.args.get("end"))
    if start is None or end is None:
        start, end = _current_cycle_bounds()

    entries = (
        ExpenseEntry.query.filter(
            ExpenseEntry.user_id == current_user.id,
            ExpenseEntry.status == STATUS_PAID,
            ExpenseEntry.date >= start,
            ExpenseEntry.date < end,
        )
        .all()
    )

    sums: Dict[str, Decimal] = {}
    for e in entries:
        label = e.category_label
        if label not in sums:
            sums[label] = Decimal("0.00")
        sums[label] += e.amount or Decimal("0.00")

    # Sort by total desc.
    items = sorted(sums.items(), key=lambda kv: float(kv[1]), reverse=True)
    labels = [k for k, _ in items]
    data = [_to_float(v) for _, v in items]

    return jsonify({"labels": labels, "data": data, "start": start.isoformat(), "end": end.isoformat()})

