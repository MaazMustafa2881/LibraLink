
import secrets

from datetime import date

from flask import (
    Blueprint,
    render_template,
    request,
    abort,
    redirect,
    url_for,
    flash,
    current_app
)

from flask_login import login_required, current_user
from sqlalchemy import or_, text
from sqlalchemy.exc import SQLAlchemyError

from models import (
    Book,
    Category,
    BookCopy,
    Reservation,
    Loan,
    Notification
)

from extensions import db

from routes.final_features import eligibility, pickup_window, finish_waitlist, local_now
from utils.reservation import (
    validate_dates,
    find_available_copy,
    active_book_count,
    get_setting,
    today_local
)


student_bp = Blueprint("student", __name__)


@student_bp.route("/books")
def catalogue():

    search = request.args.get("search", "").strip()
    category = request.args.get("category", type=int)
    availability = request.args.get("availability", "")
    sort = request.args.get("sort", "title")

    query = Book.query.filter_by(active=True)

    if search:
        query = query.filter(
            or_(
                Book.title.ilike(f"%{search}%"),
                Book.author.ilike(f"%{search}%"),
                Book.isbn.ilike(f"%{search}%")
            )
        )

    if category:
        query = query.filter(Book.category_id == category)

    if availability == "available":
        query = query.filter(
            Book.copies.any(BookCopy.status == "available")
        )

    elif availability == "unavailable":
        query = query.filter(
            ~Book.copies.any(BookCopy.status == "available")
        )

    if sort == "newest":
        query = query.order_by(Book.created_at.desc())

    elif sort == "author":
        query = query.order_by(Book.author.asc())

    else:
        query = query.order_by(Book.title.asc())

    books = query.all()

    categories = Category.query.order_by(
        Category.name
    ).all()

    return render_template(
        "student/catalogue.html",
        books=books,
        categories=categories,
        search=search,
        selected_category=category,
        availability=availability,
        sort=sort
    )


@student_bp.route("/books/<int:book_id>")
def book_details(book_id):

    book = db.session.get(Book, book_id)

    if not book or not book.active:
        abort(404)

    available_copies = BookCopy.query.filter_by(
        book_id=book.id,
        status="available"
    ).count()

    related_books = Book.query.filter(
        Book.category_id == book.category_id,
        Book.id != book.id,
        Book.active.is_(True)
    ).limit(4).all()

    return render_template(
        "student/book_details.html",
        book=book,
        available_copies=available_copies,
        related_books=related_books
    )


# Smart reservation system

@student_bp.route(
    "/books/<int:book_id>/reserve",
    methods=["GET", "POST"]
)
@login_required
def reserve_book(book_id):

    if current_user.is_admin:
        abort(403)

    book = db.session.get(Book, book_id)

    if not book or not book.active:
        abort(404)

    slots = current_app.config["PICKUP_SLOTS"]

    if request.method == "POST":

        user_id = current_user.id

        try:
            start_date = date.fromisoformat(
                request.form.get("start_date", "")
            )

            end_date = date.fromisoformat(
                request.form.get("end_date", "")
            )

        except ValueError:

            flash("Please select valid dates.", "danger")

            return redirect(
                url_for("student.reserve_book", book_id=book_id)
            )

        pickup_slot = request.form.get("pickup_slot", "")

        if pickup_slot not in slots:

            flash("Please select a valid pickup slot.", "danger")

            return redirect(
                url_for("student.reserve_book", book_id=book_id)
            )

        try:

            db.session.rollback()

            # Lock SQLite writes during availability checks
            db.session.execute(text("BEGIN IMMEDIATE"))

            book = db.session.get(Book, book_id)

            if not book or not book.active:
                db.session.rollback()
                abort(404)

            error = validate_dates(start_date, end_date)

            if error:
                db.session.rollback()
                flash(error, "danger")
                return redirect(
                    url_for("student.reserve_book", book_id=book_id)
                )

            reason = eligibility(user_id)
            if reason:
                db.session.rollback()
                flash(reason, "warning")
                return redirect(url_for("student.dashboard"))

            if pickup_window(start_date, pickup_slot)[1] <= local_now():
                db.session.rollback()
                flash("Pickup slot has already ended.", "warning")
                return redirect(url_for("student.reserve_book", book_id=book_id))

            max_books = get_setting(
                "max_active_books",
                current_app.config["MAX_ACTIVE_BOOKS"]
            )

            if active_book_count(user_id) >= max_books:

                db.session.rollback()

                flash(
                    f"You can have a maximum of {max_books} active books.",
                    "warning"
                )

                return redirect(url_for("student.dashboard"))

            duplicate = Reservation.query.join(BookCopy).filter(
                Reservation.user_id == user_id,
                BookCopy.book_id == book_id,
                Reservation.status.in_(
                    ["pending", "approved", "issued"]
                ),
                Reservation.start_date <= end_date,
                Reservation.end_date >= start_date
            ).first()

            if duplicate:

                db.session.rollback()

                flash(
                    "You already have a reservation for this book.",
                    "warning"
                )

                return redirect(url_for("student.dashboard"))

            copy = find_available_copy(
                book_id,
                start_date,
                end_date
            )

            if not copy:

                db.session.rollback()

                flash(
                    "No copies available for the selected dates.",
                    "warning"
                )

                return redirect(
                    url_for("student.reserve_book", book_id=book_id)
                )

            reservation_code = (
                "LIB-" + secrets.token_hex(8).upper()
            )

            reservation = Reservation(
                reservation_code=reservation_code,
                user_id=user_id,
                book_copy_id=copy.id,
                start_date=start_date,
                end_date=end_date,
                pickup_slot=pickup_slot,
                status="approved"
            )

            db.session.add(reservation)
            finish_waitlist(user_id, book_id)

            db.session.add(
                Notification(
                    user_id=user_id,
                    title="Reservation Approved",
                    message=(
                        f"Your reservation for {book.title} "
                        "is approved. Your QR pickup pass is ready."
                    ),
                    notification_type="reservation"
                )
            )

            db.session.commit()

            flash(
                f"Reservation approved! Reference: {reservation_code}",
                "success"
            )

            return redirect(url_for("student.dashboard"))

        except SQLAlchemyError:

            db.session.rollback()

            flash(
                "Reservation could not be saved. Please try again.",
                "danger"
            )

            return redirect(
                url_for("student.reserve_book", book_id=book_id)
            )

    return render_template(
        "student/reserve.html",
        book=book,
        slots=slots,
        today=today_local().isoformat(),
        max_days=get_setting("max_borrow_days", 14)
    )


# Student dashboard

@student_bp.route("/dashboard")
@login_required
def dashboard():

    if current_user.is_admin:
        abort(403)

    reservations = Reservation.query.filter_by(
        user_id=current_user.id
    ).order_by(
        Reservation.created_at.desc()
    ).all()

    loans = Loan.query.filter_by(
        user_id=current_user.id
    ).order_by(
        Loan.issued_at.desc()
    ).all()

    notifications = Notification.query.filter_by(
        user_id=current_user.id
    ).order_by(
        Notification.created_at.desc()
    ).limit(10).all()

    pending_count = sum(
        r.status == "pending" for r in reservations
    )

    approved_count = sum(
        r.status == "approved" for r in reservations
    )

    borrowed_count = sum(
        loan.returned_at is None for loan in loans
    )

    overdue_count = sum(
        loan.returned_at is None
        and loan.due_date < today_local()
        for loan in loans
    )

    return render_template(
        "student/dashboard.html",
        reservations=reservations,
        loans=loans,
        notifications=notifications,
        pending_count=pending_count,
        approved_count=approved_count,
        borrowed_count=borrowed_count,
        overdue_count=overdue_count,
        today=today_local()
    )


# Cancel reservation

@student_bp.route(
    "/reservations/<int:reservation_id>/cancel",
    methods=["POST"]
)
@login_required
def cancel_reservation(reservation_id):

    if current_user.is_admin:
        abort(403)

    user_id = current_user.id
    db.session.rollback()
    db.session.execute(text("BEGIN IMMEDIATE"))
    reservation = db.session.get(
        Reservation, reservation_id
    )

    if not reservation:
        abort(404)

    if reservation.user_id != current_user.id:
        abort(403)

    if reservation.status not in ["pending", "approved"]:

        flash(
            "This reservation cannot be cancelled.",
            "warning"
        )

        return redirect(url_for("student.dashboard"))

    reservation.status = "cancelled"

    db.session.commit()

    flash("Reservation cancelled successfully.", "success")

    return redirect(url_for("student.dashboard"))
