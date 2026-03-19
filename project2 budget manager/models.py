from __future__ import annotations

from datetime import datetime, date
from decimal import Decimal

from flask_login import UserMixin
from sqlalchemy import Index

from extensions import db


STATUS_PAID = "PAID"
STATUS_NOT_PAID = "NOT_PAID"
STATUS_NOT_REQUIRED = "NOT_REQUIRED"
STATUS_PENDING = "PENDING"

FREQ_ONE_TIME = "ONE_TIME"
FREQ_WEEKLY = "WEEKLY"
FREQ_MONTHLY = "MONTHLY"


def _money_to_float(v) -> float:
    if v is None:
        return 0.0
    if isinstance(v, Decimal):
        return float(v)
    return float(v)


class User(db.Model, UserMixin):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    # Name is collected in the first-time setup flow.
    name = db.Column(db.String(120), nullable=True)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)

    age = db.Column(db.Integer, nullable=True)
    job = db.Column(db.String(200), nullable=True)

    salary = db.Column(db.Numeric(12, 2), nullable=True)
    salary_credit_date = db.Column(db.Integer, nullable=True)  # day of month 1..31
    previous_month_remaining = db.Column(db.Numeric(12, 2), nullable=True)
    total_amount_in_account = db.Column(db.Numeric(12, 2), nullable=True)

    setup_completed = db.Column(db.Boolean, default=False, nullable=False, index=True)
    profile_image_path = db.Column(db.String(400), nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    categories = db.relationship("ExpenseCategory", back_populates="user", cascade="all, delete-orphan")
    entries = db.relationship("ExpenseEntry", back_populates="user", cascade="all, delete-orphan")

    @property
    def salary_float(self) -> float:
        return _money_to_float(self.salary)

    @property
    def previous_month_remaining_float(self) -> float:
        return _money_to_float(self.previous_month_remaining)

    @property
    def total_amount_in_account_float(self) -> float:
        return _money_to_float(self.total_amount_in_account)


class ExpenseCategory(db.Model):
    __tablename__ = "expense_categories"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    name = db.Column(db.String(120), nullable=False)
    expected_amount = db.Column(db.Numeric(12, 2), nullable=False)

    # ONE_TIME / WEEKLY / MONTHLY
    frequency = db.Column(db.String(30), nullable=False, default=FREQ_MONTHLY)

    # Optional "day of month" (stored as string) or "date" (ISO) used by UI generation.
    # Keeping it as TEXT to allow flexible UI input without schema churn.
    specific_date = db.Column(db.String(30), nullable=True)

    is_predefined = db.Column(db.Boolean, default=True, nullable=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    user = db.relationship("User", back_populates="categories")
    entries = db.relationship("ExpenseEntry", back_populates="category", cascade="all")

    __table_args__ = (
        Index("ix_category_user_name", "user_id", "name"),
    )

    @property
    def expected_amount_float(self) -> float:
        return _money_to_float(self.expected_amount)


class ExpenseEntry(db.Model):
    __tablename__ = "expense_entries"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    # For generated recurring expenses.
    category_id = db.Column(db.Integer, db.ForeignKey("expense_categories.id", ondelete="SET NULL"), nullable=True)

    # For one-off/custom expenses.
    custom_category_name = db.Column(db.String(120), nullable=True)

    date = db.Column(db.Date, nullable=False, index=True)
    amount = db.Column(db.Numeric(12, 2), nullable=False)

    # PAID / NOT_PAID / NOT_REQUIRED / PENDING
    status = db.Column(db.String(30), nullable=False, default=STATUS_PENDING, index=True)

    # RECURRING or CUSTOM (used to decide default generation)
    created_from = db.Column(db.String(30), nullable=False, default="RECURRING", index=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = db.relationship("User", back_populates="entries")
    category = db.relationship("ExpenseCategory", back_populates="entries")

    @property
    def category_label(self) -> str:
        if self.category_id and self.category is not None:
            return self.category.name
        return self.custom_category_name or "Custom"

    @property
    def amount_float(self) -> float:
        return _money_to_float(self.amount)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "date": self.date.isoformat(),
            "category": self.category_label,
            "category_id": self.category_id,
            "custom_category_name": self.custom_category_name,
            "amount": self.amount_float,
            "status": self.status,
            "created_from": self.created_from,
        }

