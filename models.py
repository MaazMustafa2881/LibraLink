
from datetime import datetime, timezone
from flask_login import UserMixin
from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)
from extensions import db


# Return current UTC time
def utc_now():
    return datetime.now(timezone.utc)


# ==========================================
# 1. USERS TABLE
# ==========================================

class User(UserMixin, db.Model):

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)

    full_name = db.Column(
        db.String(100), nullable=False
    )

    email = db.Column(
        db.String(120), unique=True, nullable=False
    )

    student_id = db.Column(
        db.String(50), unique=True, nullable=True
    )

    department = db.Column(db.String(100))

    password_hash = db.Column(
        db.String(255), nullable=False
    )

    role = db.Column(
        db.String(20), default="student", nullable=False
    )

    active = db.Column(
        db.Boolean, default=True, nullable=False
    )

    created_at = db.Column(
        db.DateTime, default=utc_now
    )

    @property
    def is_active(self):
        return self.active

    @property
    def is_admin(self):
        return self.role == "admin"

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(
            self.password_hash, password
        )


# ==========================================
# 2. CATEGORIES TABLE
# ==========================================

class Category(db.Model):

    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True)

    name = db.Column(
        db.String(100), unique=True, nullable=False
    )

    description = db.Column(db.Text)

    books = db.relationship(
        "Book", backref="category", lazy=True
    )


# ==========================================
# 3. BOOKS TABLE
# ==========================================

class Book(db.Model):

    __tablename__ = "books"

    id = db.Column(db.Integer, primary_key=True)

    title = db.Column(
        db.String(250), nullable=False
    )

    author = db.Column(
        db.String(200), nullable=False
    )

    isbn = db.Column(
        db.String(30), unique=True, nullable=True
    )

    edition = db.Column(db.String(50))

    publisher = db.Column(db.String(150))

    publication_year = db.Column(db.Integer)

    description = db.Column(db.Text)

    image = db.Column(
        db.String(255), default="default-book.png"
    )

    price = db.Column(
        db.Numeric(10, 2), default=0, nullable=False
    )

    replacement_cost = db.Column(
        db.Numeric(10, 2), default=0, nullable=False
    )

    category_id = db.Column(
        db.Integer,
        db.ForeignKey("categories.id"),
        nullable=False
    )

    shelf_location = db.Column(db.String(50))

    featured = db.Column(db.Boolean, default=False)

    active = db.Column(db.Boolean, default=True)

    created_at = db.Column(
        db.DateTime, default=utc_now
    )

    copies = db.relationship(
        "BookCopy", backref="book", lazy=True
    )

    @property
    def total_copies(self):
        return len(self.copies)


# ==========================================
# 4. BOOK COPIES TABLE
# ==========================================

class BookCopy(db.Model):

    __tablename__ = "book_copies"

    id = db.Column(db.Integer, primary_key=True)

    book_id = db.Column(
        db.Integer,
        db.ForeignKey("books.id"),
        nullable=False
    )

    accession_number = db.Column(
        db.String(50), unique=True, nullable=False
    )

    condition = db.Column(
        db.String(30), default="Good"
    )

    status = db.Column(
        db.String(30), default="available",
        nullable=False
    )

    created_at = db.Column(
        db.DateTime, default=utc_now
    )


# ==========================================
# 5. RESERVATIONS TABLE
# ==========================================

class Reservation(db.Model):

    __tablename__ = "reservations"

    id = db.Column(db.Integer, primary_key=True)

    reservation_code = db.Column(
        db.String(50), unique=True, nullable=False
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    book_copy_id = db.Column(
        db.Integer,
        db.ForeignKey("book_copies.id"),
        nullable=False
    )

    start_date = db.Column(
        db.Date, nullable=False
    )

    end_date = db.Column(
        db.Date, nullable=False
    )

    pickup_slot = db.Column(
        db.String(100), nullable=False
    )

    status = db.Column(
        db.String(30), default="pending",
        nullable=False
    )

    admin_note = db.Column(db.Text)

    created_at = db.Column(
        db.DateTime, default=utc_now
    )

    user = db.relationship(
        "User", backref="reservations"
    )

    book_copy = db.relationship(
        "BookCopy", backref="reservations"
    )

    __table_args__ = (
        db.CheckConstraint(
            "end_date > start_date",
            name="valid_reservation_dates"
        ),
    )


# ==========================================
# 6. LOANS TABLE
# ==========================================

class Loan(db.Model):

    __tablename__ = "loans"

    id = db.Column(db.Integer, primary_key=True)

    reservation_id = db.Column(
        db.Integer,
        db.ForeignKey("reservations.id"),
        unique=True,
        nullable=False
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    book_copy_id = db.Column(
        db.Integer,
        db.ForeignKey("book_copies.id"),
        nullable=False
    )

    issued_at = db.Column(
        db.DateTime, default=utc_now
    )

    due_date = db.Column(
        db.Date, nullable=False
    )

    returned_at = db.Column(db.DateTime)

    status = db.Column(
        db.String(30), default="issued",
        nullable=False
    )

    fine_amount = db.Column(
        db.Numeric(10, 2), default=0
    )

    fine_paid = db.Column(
        db.Boolean, default=False
    )

    reservation = db.relationship(
        "Reservation",
        backref=db.backref("loan", uselist=False)
    )

    user = db.relationship(
        "User", backref="loans"
    )

    book_copy = db.relationship(
        "BookCopy", backref="loans"
    )


# ==========================================
# 7. WAITING LIST TABLE
# ==========================================

class Waitlist(db.Model):

    __tablename__ = "waitlist"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    book_id = db.Column(
        db.Integer,
        db.ForeignKey("books.id"),
        nullable=False
    )

    status = db.Column(
        db.String(30), default="waiting"
    )

    created_at = db.Column(
        db.DateTime, default=utc_now
    )

    notified_at = db.Column(db.DateTime)

    user = db.relationship(
        "User", backref="waitlist_entries"
    )

    book = db.relationship(
        "Book", backref="waitlist_entries"
    )


# ==========================================
# 8. NOTIFICATIONS TABLE
# ==========================================

class Notification(db.Model):

    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    title = db.Column(
        db.String(200), nullable=False
    )

    message = db.Column(
        db.Text, nullable=False
    )

    notification_type = db.Column(
        db.String(50), default="general"
    )

    is_read = db.Column(
        db.Boolean, default=False
    )

    created_at = db.Column(
        db.DateTime, default=utc_now
    )

    user = db.relationship(
        "User", backref="notifications"
    )


# ==========================================
# 9. BOOK REQUESTS TABLE
# ==========================================

class BookRequest(db.Model):

    __tablename__ = "book_requests"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    title = db.Column(
        db.String(250), nullable=False
    )

    author = db.Column(db.String(200))

    reason = db.Column(db.Text)

    status = db.Column(
        db.String(30), default="pending"
    )

    admin_note = db.Column(db.Text)

    created_at = db.Column(
        db.DateTime, default=utc_now
    )

    user = db.relationship(
        "User", backref="book_requests"
    )


# ==========================================
# 10. LIBRARY SETTINGS TABLE
# ==========================================

class Setting(db.Model):

    __tablename__ = "settings"

    id = db.Column(db.Integer, primary_key=True)

    key = db.Column(
        db.String(100), unique=True, nullable=False
    )

    value = db.Column(
        db.String(255), nullable=False
    )

    description = db.Column(db.Text)

    updated_at = db.Column(
        db.DateTime,
        default=utc_now,
        onupdate=utc_now
    )
