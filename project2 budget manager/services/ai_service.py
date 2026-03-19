from __future__ import annotations

import os
from datetime import date
from decimal import Decimal
from datetime import timedelta
from typing import Any, Dict, List

from models import ExpenseEntry, STATUS_PAID
from services.calendar_service import compute_cycle_bounds


def _to_float(v) -> float:
    if v is None:
        return 0.0
    if isinstance(v, Decimal):
        return float(v)
    return float(v)


def compute_rule_based_insights(user, start: date, end: date) -> Dict[str, Any]:
    today = date.today()

    # Paid so far: sum paid entries from cycle start up to today (inclusive), clamped to the cycle window.
    paid_so_far_end = min(today + timedelta(days=1), end)  # end is exclusive
    paid_so_far_entries = ExpenseEntry.query.filter(
        ExpenseEntry.user_id == user.id,
        ExpenseEntry.status == STATUS_PAID,
        ExpenseEntry.date >= start,
        ExpenseEntry.date < paid_so_far_end,
    ).all()

    paid_sum_so_far = sum((e.amount or Decimal("0.00")) for e in paid_so_far_entries)

    # Effective day count for the average daily spend.
    effective_today = min(today, end - timedelta(days=1))  # last day in cycle is end-1
    paid_days = max(1, (effective_today - start).days + 1)
    avg_daily_spend = paid_sum_so_far / Decimal(paid_days)

    previous_remaining = user.previous_month_remaining or Decimal("0.00")
    salary = user.salary or Decimal("0.00")
    total_amount = user.total_amount_in_account or (previous_remaining + salary)

    current_balance = _to_float(total_amount - paid_sum_so_far)

    remaining_days = max(0, (end - today).days)
    projected_paid_remaining = avg_daily_spend * Decimal(remaining_days)
    predicted_end_balance = _to_float(total_amount - (paid_sum_so_far + projected_paid_remaining))

    alerts: List[str] = []
    if avg_daily_spend > 0:
        days_to_runout = float(current_balance / _to_float(avg_daily_spend))
        remaining_int = int(days_to_runout)
        if remaining_int <= remaining_days:
            alerts.append(f"You may run out of money in about {remaining_int} days.")
        else:
            alerts.append("Spending looks manageable for the rest of the cycle.")
    else:
        alerts.append("No paid spending detected yet, so run-out risk is currently low.")

    # Category insights for the current cycle.
    paid_cycle_entries = (
        ExpenseEntry.query.filter(
            ExpenseEntry.user_id == user.id,
            ExpenseEntry.status == STATUS_PAID,
            ExpenseEntry.date >= start,
            ExpenseEntry.date < end,
        ).all()
    )
    total_by_cat: Dict[str, Decimal] = {}
    for e in paid_cycle_entries:
        label = e.category_label
        total_by_cat[label] = total_by_cat.get(label, Decimal("0.00")) + (e.amount or Decimal("0.00"))

    top_category = max(total_by_cat.items(), key=lambda kv: _to_float(kv[1]), default=None)
    insights: List[str] = []
    if top_category:
        insights.append(f"You spend the most on {top_category[0]}.")

    # Spending increasing monthly: compare last two calendar months totals.
    today = date.today()
    # current month
    cur_month_start = date(today.year, today.month, 1)
    end_cur = date(today.year + 1, 1, 1) if today.month == 12 else date(today.year, today.month + 1, 1)
    # previous month
    prev_end = cur_month_start
    prev_month_start = date(prev_end.year - 1, 12, 1) if prev_end.month == 1 else date(prev_end.year, prev_end.month - 1, 1)

    cur_month_total = (
        sum(
            (e.amount or Decimal("0.00"))
            for e in ExpenseEntry.query.filter(
                ExpenseEntry.user_id == user.id,
                ExpenseEntry.status == STATUS_PAID,
                ExpenseEntry.date >= cur_month_start,
                ExpenseEntry.date < end_cur,
            ).all()
        )
        or Decimal("0.00")
    )
    prev_month_total = (
        sum(
            (e.amount or Decimal("0.00"))
            for e in ExpenseEntry.query.filter(
                ExpenseEntry.user_id == user.id,
                ExpenseEntry.status == STATUS_PAID,
                ExpenseEntry.date >= prev_month_start,
                ExpenseEntry.date < prev_end,
            ).all()
        )
        or Decimal("0.00")
    )

    if prev_month_total > 0 and cur_month_total > prev_month_total * Decimal("1.05"):
        insights.append("Spending is increasing compared to last month.")

    if top_category:
        top_total = top_category[1]
        if top_total > Decimal("0.00"):
            # Simple heuristic: suggest reducing top category if it's above average category total.
            avg_total = sum(total_by_cat.values(), Decimal("0.00")) / Decimal(max(1, len(total_by_cat)))
            if top_total >= avg_total:
                insights.append(f"Try reducing {top_category[0]} spending to improve your buffer.")

    return {
        "prediction": {
            "predicted_end_balance": predicted_end_balance,
            "days_remaining_in_cycle": remaining_days,
        },
        "alerts": alerts,
        "insights": insights,
    }


def get_ai_insights(user) -> Dict[str, Any]:
    """
    Returns deterministic insights and optionally adds OpenAI narrative.
    """
    start, end = compute_cycle_bounds(user.salary_credit_date, ref=date.today())

    base = compute_rule_based_insights(user, start, end)

    api_key = os.environ.get("OPENAI_API_KEY") or ""
    if not api_key:
        return base

    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")

        prompt = (
            "You are a budgeting assistant. Based on the user's budget stats, write concise, helpful messages. "
            "Return ONLY a JSON object with keys: 'headline', 'alerts' (array of strings), 'insights' (array of strings). "
            "Be truthful and do not invent numbers.\n\n"
            f"Cycle start: {start.isoformat()} end: {end.isoformat()}\n"
            f"Prediction: predicted_end_balance={base['prediction']['predicted_end_balance']:.2f}, "
            f"days_remaining_in_cycle={base['prediction']['days_remaining_in_cycle']}\n"
            f"Rule alerts: {base['alerts']}\n"
            f"Rule insights: {base['insights']}\n"
        )

        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "Return strict JSON."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.4,
        )

        content = resp.choices[0].message.content or ""
        import json

        narrative = json.loads(content)
        base["headline"] = narrative.get("headline")
        base["alerts"] = narrative.get("alerts", base["alerts"])
        base["insights"] = narrative.get("insights", base["insights"])
    except Exception:
        # Any OpenAI errors should not break the app.
        pass

    return base

