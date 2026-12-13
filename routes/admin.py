
import secrets

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from PIL import Image, ImageOps

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, abort, current_app
)

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from extensions import db

from models import (
    User, Book, BookCopy, Category,
    Reservation, Loan, Notification
)

from routes.auth import admin_required

from utils.reservation import today_local, get_setting
from routes.final_features import pickup_window, local_now, eligibility, demo_enabled
from utils.book_covers import generate_cover


admin_bp = Blueprint(
    "admin", __name__, url_prefix="/admin"
)


# Admin Dashboard

@admin_bp.route("/")
@admin_required
def dashboard():

    books = Book.query.order_by(Book.id.desc()).all()

    reservations = Reservation.query.order_by(
        Reservation.created_at.desc()
    ).all()

    loans = Loan.query.order_by(
        Loan.issued_at.desc()
    ).all()

    students = User.query.filter_by(
        role="student"
    ).all()

    stats = {
        "books": Book.query.filter_by(active=True).count(),
        "copies": BookCopy.query.count(),
        "available": BookCopy.query.join(Book).filter(
            BookCopy.status == "available",
            Book.active.is_(True)
        ).count(),
        "students": len(students),
        "pending": Reservation.query.filter_by(
            status="pending"
        ).count(),
        "issued": Loan.query.filter(
            Loan.returned_at.is_(None)
        ).count(),
        "overdue": Loan.query.filter(
            Loan.returned_at.is_(None),
            Loan.due_date < today_local()
        ).count()
    }

    return render_template(
        "admin/dashboard.html",
        books=books,
        reservations=reservations,
        loans=loans,
        students=students,
        stats=stats,
        today=today_local()
    )


# Book cover upload

def save_cover(file):

    filename = secrets.token_hex(16) + ".webp"

    folder = Path(current_app.config["UPLOAD_FOLDER"])
    folder.mkdir(parents=True, exist_ok=True)

    with Image.open(file.stream) as source:

        if source.format not in ("JPEG", "PNG", "WEBP"):
            raise ValueError("Unsupported image format.")

        if source.width * source.height > 20000000:
            raise ValueError("Image dimensions are too large.")

        image = ImageOps.exif_transpose(source)
        image.thumbnail((600, 900))
        image.convert("RGB").save(
            folder / filename,
            "WEBP",
            quality=90
        )

    return filename


# Add and edit books

@admin_bp.route("/books/add", methods=["GET", "POST"])
@admin_bp.route("/books/<int:book_id>/edit",
                methods=["GET", "POST"])
@admin_required
def book_form(book_id=None):

    book = db.session.get(Book, book_id) if book_id else None

    if book_id and not book:
        abort(404)

    categories = Category.query.order_by(
        Category.name
    ).all()

    if request.method == "POST":

        try:

            title = request.form.get("title", "").strip()
            author = request.form.get("author", "").strip()

            isbn = request.form.get("isbn", "").strip() or None

            category_id = int(request.form["category_id"])
            category = db.session.get(Category, category_id)

            price = Decimal(request.form.get("price", "0"))

            replacement = Decimal(
                request.form.get("replacement_cost", "0")
            )

            copies = int(request.form.get("copies", "0"))

            if not title or not author or not category:
                raise ValueError("Complete all required fields.")

            if len(title) > 250 or len(author) > 200:
                raise ValueError("Title or author is too long.")

            if not price.is_finite() or not replacement.is_finite():
                raise ValueError("Invalid price.")

            if not 0 <= price <= 99999999:
                raise ValueError("Invalid book price.")

            if not 0 <= replacement <= 99999999:
                raise ValueError("Invalid replacement cost.")

            if not 0 <= copies <= 100:
                raise ValueError("Copies must be between 0 and 100.")

            if not book and copies < 1:
                raise ValueError("Add at least one physical copy.")

            if isbn:

                existing = Book.query.filter_by(
                    isbn=isbn
                ).first()

                if existing and (
                    not book or existing.id != book.id
                ):
                    raise ValueError("ISBN already exists.")

            if not book:

                book = Book()
                db.session.add(book)

            book.title = title
            book.author = author
            book.isbn = isbn
            book.category_id = category_id

            book.edition = request.form.get("edition", "").strip()
            book.publisher = request.form.get("publisher", "").strip()

            book.description = request.form.get(
                "description", ""
            ).strip()

            book.shelf_location = request.form.get(
                "shelf_location", ""
            ).strip()

            book.price = price
            book.replacement_cost = replacement

            book.featured = (
                request.form.get("featured") == "on"
            )

            book.active = True if not book_id else book.active

            db.session.flush()

            cover = request.files.get("cover")

            if cover and cover.filename:

                book.image = save_cover(cover)

            elif not book_id:

                book.image = generate_cover(
                    book.id,
                    book.title,
                    book.author,
                    category.name
                )

            for number in range(copies):

                db.session.add(
                    BookCopy(
                        book_id=book.id,
                        accession_number=(
                            "LL-" + secrets.token_hex(8).upper()
                        ),
                        condition="Good",
                        status="available"
                    )
                )

            db.session.commit()

            flash("Book saved successfully.", "success")

            return redirect(
                url_for("admin.dashboard") + "#books"
            )

        except (
            ValueError, InvalidOperation,
            OSError, SQLAlchemyError
        ) as error:

            db.session.rollback()

            message = (
                str(error) if isinstance(error, ValueError)
                else "Unable to save book. Check the entered details."
            )

            flash(message, "danger")

            return redirect(request.path)

    return render_template(
        "admin/book_form.html",
        book=book,
        categories=categories
    )


# Archive or restore books

@admin_bp.route("/books/<int:book_id>/toggle",
                methods=["POST"])
@admin_required
def toggle_book(book_id):

    db.session.rollback()
    db.session.execute(text("BEGIN IMMEDIATE"))

    book = db.session.get(Book, book_id)

    if not book:
        db.session.rollback()
        abort(404)

    if book.active:

        reservation = Reservation.query.join(BookCopy).filter(
            BookCopy.book_id == book.id,
            Reservation.status.in_(
                ["pending", "approved", "issued"]
            )
        ).first()

        if reservation:

            db.session.rollback()

            flash(
                "Cannot archive a book with active reservations.",
                "warning"
            )

            return redirect(
                url_for("admin.dashboard") + "#books"
            )

    book.active = not book.active

    db.session.commit()

    flash("Book availability updated.", "success")

    return redirect(
        url_for("admin.dashboard") + "#books"
    )


# Approve, reject and issue reservations

@admin_bp.route(
    "/reservations/<int:reservation_id>/<action>",
    methods=["POST"]
)
@admin_required
def reservation_action(reservation_id, action):

    if action not in ("reject", "issue"):
        abort(400)

    try:

        db.session.rollback()
        db.session.execute(text("BEGIN IMMEDIATE"))

        reservation = db.session.get(
            Reservation, reservation_id
        )

        if not reservation:

            db.session.rollback()
            abort(404)

        if action == "approve":

            if reservation.status != "pending":
                raise ValueError("Reservation is not pending.")

            if reservation.start_date < today_local():
                raise ValueError("Pickup date has expired.")

            if not reservation.book_copy.book.active:
                raise ValueError("Book is no longer active.")

            reservation.status = "approved"

            message = (
                "Your reservation has been approved. "
                "Collect your book at the selected time."
            )

        elif action == "reject":

            if reservation.status not in (
                "pending", "approved"
            ):
                raise ValueError(
                    "This reservation cannot be rejected."
                )

            reservation.status = "rejected"

            message = "Your reservation has been rejected."

        else:

            if reservation.status != "approved":
                raise ValueError(
                    "Approve the reservation before issuing."
                )

            if not demo_enabled() and reservation.start_date != today_local():
                raise ValueError(
                    "Book must be issued on the selected pickup date."
                )

            start, end = pickup_window(reservation.start_date, reservation.pickup_slot)
            if not demo_enabled() and not start <= local_now() <= end:
                raise ValueError("Pickup is outside the selected slot and grace period.")

            if not reservation.user.active or not reservation.book_copy.book.active:
                raise ValueError("Student account or book is inactive.")

            if reservation.book_copy.status != "available":
                raise ValueError(
                    "This physical copy is unavailable."
                )

            if Loan.query.filter_by(
                reservation_id=reservation.id
            ).first():

                raise ValueError("Book already issued.")

            active_loan = Loan.query.filter(
                Loan.book_copy_id == reservation.book_copy_id,
                Loan.returned_at.is_(None)
            ).first()

            if active_loan:
                raise ValueError("Copy already borrowed.")

            reason = eligibility(reservation.user_id)
            if reason:
                raise ValueError(reason)

            # Demo pickup may happen early, but cannot create overlapping loans.
            if demo_enabled():
                actual_start = today_local()
                if reservation.end_date <= actual_start:
                    raise ValueError("Choose a reservation with a future return date.")
                if (reservation.end_date - actual_start).days > get_setting("max_borrow_days", 14):
                    raise ValueError("For demo pickup, select a closer return date within the borrowing limit.")
                conflict = Reservation.query.filter(
                    Reservation.id != reservation.id,
                    Reservation.book_copy_id == reservation.book_copy_id,
                    Reservation.status.in_(["pending", "approved", "issued"]),
                    Reservation.start_date <= reservation.end_date,
                    Reservation.end_date >= actual_start
                ).first()
                if conflict:
                    raise ValueError("Demo pickup would conflict with another reservation.")
                reservation.start_date = actual_start

            loan = Loan(
                reservation_id=reservation.id,
                user_id=reservation.user_id,
                book_copy_id=reservation.book_copy_id,
                due_date=reservation.end_date,
                status="issued"
            )

            db.session.add(loan)

            reservation.status = "issued"
            reservation.book_copy.status = "issued"

            message = (
                "Your book has been issued successfully. "
                f"Return before or on {reservation.end_date}."
            )

        db.session.add(
            Notification(
                user_id=reservation.user_id,
                title="Reservation Update",
                message=message,
                notification_type="reservation"
            )
        )

        db.session.commit()

        flash("Reservation updated successfully.", "success")

    except (ValueError, SQLAlchemyError) as error:

        db.session.rollback()

        flash(
            str(error) if isinstance(error, ValueError)
            else "Unable to update reservation.",
            "danger"
        )
        return redirect(url_for("admin.dashboard"))

    return redirect(
        url_for("admin.dashboard") + "#reservations"
    )


# Return borrowed book

@admin_bp.route("/loans/<int:loan_id>/return",
                methods=["POST"])
@admin_required
def return_book(loan_id):

    try:

        db.session.rollback()
        db.session.execute(text("BEGIN IMMEDIATE"))

        loan = db.session.get(Loan, loan_id)

        if not loan:
            db.session.rollback()
            abort(404)

        if loan.returned_at:
            raise ValueError("Book has already been returned.")

        days_late = max(
            0, (today_local() - loan.due_date).days
        )

        rate = get_setting(
            "daily_late_fine",
            current_app.config["DAILY_LATE_FINE"]
        )

        loan.fine_amount = Decimal(days_late * max(0, rate))

        loan.returned_at = datetime.now(timezone.utc)
        loan.status = "returned"
        loan.book_copy.status = "available"
        loan.reservation.status = "completed"

        db.session.add(
            Notification(
                user_id=loan.user_id,
                title="Book Returned",
                message=(
                    f"Your book has been returned. "
                    f"Late fine: Rs. {loan.fine_amount}"
                ),
                notification_type="loan"
            )
        )

        db.session.commit()

        flash("Book returned successfully.", "success")

    except (ValueError, SQLAlchemyError) as error:

        db.session.rollback()

        flash(
            str(error) if isinstance(error, ValueError)
            else "Unable to process return.",
            "danger"
        )

    return redirect(
        url_for("admin.dashboard") + "#loans"
    )


# Record fine payment

@admin_bp.route("/loans/<int:loan_id>/pay-fine",
                methods=["POST"])
@admin_required
def pay_fine(loan_id):

    loan = db.session.get(Loan, loan_id)

    if not loan:
        abort(404)

    if loan.returned_at and loan.fine_amount > 0:

        loan.fine_paid = True
        db.session.commit()

        flash("Fine marked as paid.", "success")

    return redirect(
        url_for("admin.dashboard") + "#loans"
    )
