
from datetime import timedelta, datetime, timezone

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, abort
)

from flask_login import login_required, current_user

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from extensions import db

from models import (
    Book, BookCopy, Reservation, Loan,
    Waitlist, Notification
)

from routes.auth import admin_required

from utils.reservation import (
    today_local,
    find_available_copy
)

from utils.qr_generator import generate_qr_code
from routes.final_features import local_now, pickup_window, demo_enabled


advanced_bp = Blueprint("advanced", __name__)


# Automatically expire missed reservations

def expire_reservations():

    expired = Reservation.query.filter(
        Reservation.status.in_(["pending", "approved"]),
        Reservation.start_date < today_local()
    ).all()

    for reservation in expired:

        reservation.status = "expired"

        db.session.add(
            Notification(
                user_id=reservation.user_id,
                title="Reservation Expired",
                message=(
                    "Your reservation for "
                    f"{reservation.book_copy.book.title} "
                    "has expired because the pickup date passed."
                ),
                notification_type="reservation"
            )
        )

    if expired:
        db.session.commit()


# Generate student pickup pass

@advanced_bp.route(
    "/reservations/<int:reservation_id>/pass"
)
@login_required
def pickup_pass(reservation_id):

    reservation = db.session.get(
        Reservation, reservation_id
    )

    if not reservation:
        abort(404)

    if reservation.user_id != current_user.id:
        abort(403)

    if reservation.status != "approved":

        flash(
            "Pickup passes are available after approval.",
            "warning"
        )

        return redirect(url_for("student.dashboard"))

    qr_image = generate_qr_code(
        reservation.reservation_code
    )

    return render_template(
        "student/pickup_pass.html",
        reservation=reservation,
        qr_image=qr_image
    )


# Date-wise availability

@advanced_bp.route("/books/<int:book_id>/availability")
def availability(book_id):

    book = db.session.get(Book, book_id)

    if not book or not book.active:
        abort(404)

    today = today_local()

    dates = []

    copies = BookCopy.query.filter_by(
        book_id=book.id,
        status="available"
    ).all()

    for offset in range(30):

        day = today + timedelta(days=offset)

        available = 0

        for copy in copies:

            conflict = Reservation.query.filter(
                Reservation.book_copy_id == copy.id,
                Reservation.status.in_(
                    ["pending", "approved", "issued"]
                ),
                Reservation.start_date <= day,
                Reservation.end_date >= day
            ).first()

            active_loan = Loan.query.filter(
                Loan.book_copy_id == copy.id,
                Loan.returned_at.is_(None)
            ).first()

            if not conflict and not active_loan:
                available += 1

        dates.append({
            "date": day,
            "available": available,
            "closed": day.weekday() >= 5
        })

    return render_template(
        "student/availability.html",
        book=book,
        dates=dates
    )


# Join waiting list

@advanced_bp.route(
    "/books/<int:book_id>/waitlist",
    methods=["POST"]
)
@login_required
def join_waitlist(book_id):

    if current_user.is_admin:
        abort(403)

    user_id = current_user.id

    try:

        db.session.rollback()
        db.session.execute(text("BEGIN IMMEDIATE"))

        book = db.session.get(Book, book_id)

        if not book or not book.active:
            db.session.rollback()
            abort(404)

        existing = Waitlist.query.filter(
            Waitlist.user_id == user_id,
            Waitlist.book_id == book_id,
            Waitlist.status.in_(["waiting", "notified"])
        ).first()

        if existing:

            db.session.rollback()

            flash(
                "You are already on this waiting list.",
                "warning"
            )

            return redirect(
                url_for("advanced.my_waitlist")
            )

        entry = Waitlist(
            user_id=user_id,
            book_id=book_id,
            status="waiting"
        )

        db.session.add(entry)
        db.session.commit()

        flash("Waiting list joined successfully.", "success")

    except SQLAlchemyError:

        db.session.rollback()

        flash(
            "Unable to join waiting list.",
            "danger"
        )

    return redirect(url_for("advanced.my_waitlist"))


# Student waiting list

@advanced_bp.route("/my-waitlist")
@login_required
def my_waitlist():

    if current_user.is_admin:
        abort(403)

    entries = Waitlist.query.filter_by(
        user_id=current_user.id
    ).order_by(
        Waitlist.created_at.desc()
    ).all()

    positions = {}

    for entry in entries:

        if entry.status == "waiting":

            positions[entry.id] = Waitlist.query.filter(
                Waitlist.book_id == entry.book_id,
                Waitlist.status == "waiting",
                Waitlist.id < entry.id
            ).count() + 1

    return render_template(
        "student/waitlist.html",
        entries=entries,
        positions=positions
    )


# Leave waiting list

@advanced_bp.route(
    "/waitlist/<int:entry_id>/leave",
    methods=["POST"]
)
@login_required
def leave_waitlist(entry_id):

    entry = db.session.get(Waitlist, entry_id)

    if not entry:
        abort(404)

    if entry.user_id != current_user.id:
        abort(403)

    if entry.status in ["waiting", "notified"]:

        entry.status = "cancelled"

        db.session.commit()

        flash("Waiting list entry cancelled.", "success")

    return redirect(url_for("advanced.my_waitlist"))


# Admin QR / reservation verification

@advanced_bp.route(
    "/admin/verify-pickup",
    methods=["GET", "POST"]
)
@admin_required
def verify_pickup():

    reservation = None

    if request.method == "POST":

        code = request.form.get(
            "reservation_code", ""
        ).strip().upper()

        reservation = Reservation.query.filter_by(
            reservation_code=code
        ).first()

        if not reservation:

            flash(
                "Invalid reservation reference.",
                "danger"
            )

        elif reservation.status != "approved":

            flash(
                "This reservation is not approved for pickup.",
                "warning"
            )

        elif not demo_enabled() and reservation.start_date != today_local():

            flash(
                "Pickup is not scheduled for today.",
                "warning"
            )

        elif not demo_enabled() and not pickup_window(reservation.start_date, reservation.pickup_slot)[0] <= local_now() <= pickup_window(reservation.start_date, reservation.pickup_slot)[1]:
            flash("Pickup is outside the selected time window.", "warning")

        else:

            flash(
                "Valid reservation. Verify student identity.",
                "success"
            )

    return render_template(
        "admin/verify_pickup.html",
        reservation=reservation,
        today=today_local(),
        can_issue=bool(reservation and reservation.status == "approved" and (demo_enabled() or pickup_window(reservation.start_date, reservation.pickup_slot)[0] <= local_now() <= pickup_window(reservation.start_date, reservation.pickup_slot)[1]))
    )


# Notify next waiting student

def notify_waitlist():

    today = today_local()

    if today.weekday() >= 5:
        today += timedelta(days=7 - today.weekday())

    end_date = today + timedelta(days=1)

    if end_date.weekday() >= 5:
        end_date += timedelta(days=7 - end_date.weekday())

    entries = Waitlist.query.filter_by(
        status="waiting"
    ).order_by(
        Waitlist.id.asc()
    ).all()

    notified_books = set()

    for entry in entries:

        if entry.book_id in notified_books:
            continue

        if not entry.book.active:
            continue

        already_notified = Waitlist.query.filter_by(
            book_id=entry.book_id,
            status="notified"
        ).first()

        if already_notified:
            continue

        copy = find_available_copy(
            entry.book_id,
            today,
            end_date
        )

        if not copy:
            continue

        entry.status = "notified"

        entry.notified_at = datetime.now(timezone.utc)

        db.session.add(
            Notification(
                user_id=entry.user_id,
                title="Book Available",
                message=(
                    f"{entry.book.title} may now be available. "
                    "Visit the catalogue to reserve your dates."
                ),
                notification_type="waitlist"
            )
        )

        notified_books.add(entry.book_id)

    if notified_books:
        db.session.commit()
