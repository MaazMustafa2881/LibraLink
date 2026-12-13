
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from datetime import timezone, timedelta

from flask import current_app
from sqlalchemy import or_

from extensions import db
from models import BookCopy, Reservation, Loan, Setting


ACTIVE_RESERVATIONS = (
    "pending",
    "approved",
    "issued"
)


def today_local():

    try:
        tz = ZoneInfo("Asia/Karachi")
    except ZoneInfoNotFoundError:
        tz = timezone(timedelta(hours=5))

    return datetime.now(tz).date()


def get_setting(key, default):

    setting = Setting.query.filter_by(key=key).first()

    try:
        return int(setting.value) if setting else default
    except (ValueError, TypeError):
        return default


def validate_dates(start_date, end_date):

    today = today_local()

    max_days = get_setting(
        "max_borrow_days",
        current_app.config["MAX_BORROW_DAYS"]
    )

    if start_date < today:
        return "Pickup date cannot be in the past."

    if end_date <= start_date:
        return "Return date must be after pickup date."

    if (end_date - start_date).days > max_days:
        return f"Maximum borrowing period is {max_days} days."

    if start_date.weekday() >= 5:
        return "Library pickup is available Monday to Friday."

    if end_date.weekday() >= 5:
        return "Please choose a weekday for returning the book."

    return None


def find_available_copy(book_id, start_date, end_date):

    copies = BookCopy.query.filter(
        BookCopy.book_id == book_id,
        BookCopy.status == "available"
    ).order_by(BookCopy.id).all()

    for copy in copies:

        conflict = Reservation.query.filter(
            Reservation.book_copy_id == copy.id,
            Reservation.status.in_(ACTIVE_RESERVATIONS),
            Reservation.start_date <= end_date,
            Reservation.end_date >= start_date
        ).first()

        active_loan = Loan.query.filter(
            Loan.book_copy_id == copy.id,
            Loan.returned_at.is_(None)
        ).first()

        if not conflict and not active_loan:
            return copy

    return None


def active_book_count(user_id):

    reservations = Reservation.query.filter(
        Reservation.user_id == user_id,
        Reservation.status.in_(["pending", "approved"])
    ).count()

    loans = Loan.query.filter(
        Loan.user_id == user_id,
        Loan.returned_at.is_(None)
    ).count()

    return reservations + loans
