from __future__ import annotations

from datetime import date
from decimal import Decimal

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from extensions import db
from models import (
    ExpenseEntry,
    STATUS_PAID,
    STATUS_PENDING,
)
from services.calendar_service import compute_cycle_bounds, generate_recurring_entries_for_cycle


calendar_bp = Blueprint("calendar", __name__)


def _to_float(v) -> float:
    if v is None:
        return 0.0
    if isinstance(v, Decimal):
        return float(v)
    return float(v)


@calendar_bp.route("/api/calendar", methods=["GET"])
@login_required
def calendar_api():
    if not current_user.setup_completed:
        return jsonify({"error": "Setup required"}), 400

    today = date.today()
    credit_day = current_user.salary_credit_date
    if credit_day is None:
        return jsonify({"error": "Missing salary credit date"}), 400

    start, end = compute_cycle_bounds(credit_day, ref=today)

    # Ensure recurring entries exist for the current cycle.
    has_recurring = (
        ExpenseEntry.query.filter(
            ExpenseEntry.user_id == current_user.id,
            ExpenseEntry.created_from == "RECURRING",
            ExpenseEntry.date >= start,
            ExpenseEntry.date < end,
        ).count()
        > 0
    )
    if not has_recurring:
        generate_recurring_entries_for_cycle(current_user, start, end)
        db.session.commit()

    # Default behavior: pending items for past dates become paid.
    (
        ExpenseEntry.query.filter(
            ExpenseEntry.user_id == current_user.id,
            ExpenseEntry.status == STATUS_PENDING,
            ExpenseEntry.date < today,
        ).update({"status": STATUS_PAID}, synchronize_session=False)
    )
    db.session.commit()

    # Reload entries after status update.
    entries = (
        ExpenseEntry.query.filter(
            ExpenseEntry.user_id == current_user.id,
            ExpenseEntry.date >= start,
            ExpenseEntry.date < end,
        )
        .order_by(ExpenseEntry.date.asc(), ExpenseEntry.id.asc())
        .all()
    )

    days = []
    day_to_entries = {}
    cur = start
    while cur < end:
        day_to_entries[cur.isoformat()] = []
        cur = cur.fromordinal(cur.toordinal() + 1)

    paid_sum = Decimal("0.00")
    for e in entries:
        day_to_entries[e.date.isoformat()].append(e.to_dict())
        if e.status == STATUS_PAID:
            paid_sum += e.amount or Decimal("0.00")

    # Use stored total_amount_in_account if present; otherwise compute.
    total = current_user.total_amount_in_account
    if total is None and current_user.previous_month_remaining is not None and current_user.salary is not None:
        total = current_user.previous_month_remaining + current_user.salary
    total_amount = _to_float(total)

    current_balance = total_amount - _to_float(paid_sum)

    cur = start
    while cur < end:
        days.append({"date": cur.isoformat(), "entries": day_to_entries[cur.isoformat()]})
        cur = cur.fromordinal(cur.toordinal() + 1)

    return jsonify(
        {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "today": today.isoformat(),
            "total_amount_in_account": total_amount,
            "current_balance": current_balance,
            "days": days,
        }
    )

