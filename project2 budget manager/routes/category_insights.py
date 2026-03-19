from __future__ import annotations

from datetime import date
from decimal import Decimal
from statistics import mean
from typing import Dict, List, Tuple

from flask import Blueprint, jsonify, render_template, request
from flask_login import current_user, login_required

from models import ExpenseEntry, STATUS_PAID
from services.calendar_service import compute_cycle_bounds


category_insights_bp = Blueprint("category_insights", __name__)


def _to_float(v) -> float:
    if v is None:
        return 0.0
    if isinstance(v, Decimal):
        return float(v)
    return float(v)


def _parse_view(s: str | None) -> str:
    if s in ("monthly", "yearly", "all"):
        return s
    return "monthly"


def _month_labels(start: date, end_exclusive: date) -> List[str]:
    labels = []
    cur = date(start.year, start.month, 1)
    while cur < end_exclusive:
        labels.append(cur.strftime("%b %Y"))
        if cur.month == 12:
            cur = date(cur.year + 1, 1, 1)
        else:
            cur = date(cur.year, cur.month + 1, 1)
    return labels


def _compute_range(view: str) -> Tuple[date, date, List[str]]:
    today = date.today()
    if view == "monthly":
        start, end = compute_cycle_bounds(current_user.salary_credit_date, ref=today)
        # Daily labels inside the current salary cycle window.
        labels = []
        cur = start
        while cur < end:
            labels.append(cur.isoformat())
            cur = cur.fromordinal(cur.toordinal() + 1)
        return start, end, labels

    if view == "yearly":
        # last 12 calendar months
        end_next = date(today.year + 1, 1, 1) if today.month == 12 else date(today.year, today.month + 1, 1)
        # start at first day of month (11 months ago)
        start_month = today.month - 11
        start_year = today.year
        while start_month <= 0:
            start_month += 12
            start_year -= 1
        start = date(start_year, start_month, 1)
        labels = _month_labels(start, end_next)
        return start, end_next, labels

    # all
    first = (
        ExpenseEntry.query.filter(
            ExpenseEntry.user_id == current_user.id,
            ExpenseEntry.status == STATUS_PAID,
        )
        .order_by(ExpenseEntry.date.asc())
        .first()
    )
    if not first:
        labels = []
        return today, today, labels

    start = date(first.date.year, first.date.month, 1)
    end_next = date(today.year + 1, 1, 1) if today.month == 12 else date(today.year, today.month + 1, 1)
    # cap labels to keep charts readable
    month_labels = _month_labels(start, end_next)
    if len(month_labels) > 36:
        month_labels = month_labels[-36:]
        # recompute start based on remaining months
        # easiest: parse first label back to a date by using first of its month
        # (keep it simple by walking backwards from end_next)
        cur = end_next
        for _ in range(len(month_labels)):
            if cur.month == 1:
                cur = date(cur.year - 1, 12, 1)
            else:
                cur = date(cur.year, cur.month - 1, 1)
        start = cur
    labels = month_labels
    return start, end_next, labels


@category_insights_bp.route("/category-insights", methods=["GET"])
@login_required
def category_insights_page():
    if not current_user.setup_completed:
        return render_template("dashboard.html")
    return render_template("category_insights.html")


@category_insights_bp.route("/api/analytics/category-insights", methods=["GET"])
@login_required
def category_insights_api():
    if not current_user.setup_completed:
        return jsonify({"error": "Setup required"}), 400

    view = _parse_view(request.args.get("view"))
    start, end, labels = _compute_range(view)

    if not labels:
        return jsonify(
            {
                "view": view,
                "start": start.isoformat(),
                "end": end.isoformat(),
                "labels": [],
                "categories": [],
                "highlights": {"highest": None, "lowest": None},
            }
        )

    paid_entries = ExpenseEntry.query.filter(
        ExpenseEntry.user_id == current_user.id,
        ExpenseEntry.status == STATUS_PAID,
        ExpenseEntry.date >= start,
        ExpenseEntry.date < end,
    ).all()

    # Collect amounts per category label.
    amounts_by_category: Dict[str, List[Decimal]] = {}
    for e in paid_entries:
        label = e.category_label
        if label not in amounts_by_category:
            amounts_by_category[label] = []
        amounts_by_category[label].append(e.amount or Decimal("0.00"))

    categories_payload = []
    highest = None
    lowest = None
    for label, amounts in amounts_by_category.items():
        total = sum(amounts, Decimal("0.00"))
        avg = total / Decimal(len(amounts)) if amounts else Decimal("0.00")
        mn = min(amounts) if amounts else Decimal("0.00")
        mx = max(amounts) if amounts else Decimal("0.00")

        c = {
            "name": label,
            "total": _to_float(total),
            "average": _to_float(avg),
            "min": _to_float(mn),
            "max": _to_float(mx),
        }
        categories_payload.append(c)

    categories_payload.sort(key=lambda x: x["total"], reverse=True)

    if categories_payload:
        highest = categories_payload[0]
        lowest = categories_payload[-1]

    # For chart: the advanced max/avg/min lines are constant values across the time axis.
    chart_lines_by_category = {c["name"]: {"min": c["min"], "avg": c["average"], "max": c["max"]} for c in categories_payload}

    return jsonify(
        {
            "view": view,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "labels": labels,
            "categories": categories_payload,
            "chart_lines_by_category": chart_lines_by_category,
            "highlights": {"highest": highest, "lowest": lowest},
        }
    )

