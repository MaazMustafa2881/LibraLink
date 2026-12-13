
from getpass import getpass
from decimal import Decimal

from app import app
from extensions import db
from models import User, Category, Book, BookCopy, Setting
from utils.book_covers import generate_cover


BOOKS = [

    ("Introduction to Algorithms",
     "Thomas H. Cormen et al.",
     "Computer Science", 4500),

    ("Artificial Intelligence: A Modern Approach",
     "Stuart Russell and Peter Norvig",
     "Computer Science", 4200),

    ("Operating System Concepts",
     "Abraham Silberschatz et al.",
     "Computer Science", 3500),

    ("Database System Concepts",
     "Abraham Silberschatz et al.",
     "Computer Science", 3200),

    ("Clean Code",
     "Robert C. Martin",
     "Computer Science", 2800),

    ("Computer Networking: A Top-Down Approach",
     "James Kurose and Keith Ross",
     "Computer Science", 3800),

    ("Fundamentals of Electric Circuits",
     "Charles Alexander and Matthew Sadiku",
     "Electrical Engineering", 3500),

    ("Electronic Devices and Circuit Theory",
     "Robert Boylestad and Louis Nashelsky",
     "Electrical Engineering", 3200),

    ("Digital Design",
     "M. Morris Mano and Michael Ciletti",
     "Electrical Engineering", 2800),

    ("Signals and Systems",
     "Alan V. Oppenheim et al.",
     "Electrical Engineering", 3400),

    ("Electrical Machines",
     "Stephen J. Chapman",
     "Electrical Engineering", 3000),

    ("Engineering Electromagnetics",
     "William H. Hayt and John Buck",
     "Electrical Engineering", 3100),

    ("Calculus",
     "James Stewart",
     "Mathematics", 2600),

    ("Elementary Linear Algebra",
     "Howard Anton",
     "Mathematics", 2400),

    ("Discrete Mathematics and Its Applications",
     "Kenneth H. Rosen",
     "Mathematics", 3000),

    ("Advanced Engineering Mathematics",
     "Erwin Kreyszig",
     "Mathematics", 3200),

    ("Fundamentals of Physics",
     "David Halliday et al.",
     "Physics", 3200),

    ("University Physics",
     "Hugh D. Young and Roger A. Freedman",
     "Physics", 3500),

    ("Introduction to Electrodynamics",
     "David J. Griffiths",
     "Physics", 2700),

    ("Principles of Economics",
     "N. Gregory Mankiw",
     "Business", 2800),

    ("Principles of Marketing",
     "Philip Kotler and Gary Armstrong",
     "Business", 3000),

    ("The Lean Startup",
     "Eric Ries",
     "Business", 1800),

    ("Atomic Habits",
     "James Clear",
     "General Knowledge", 1500),

    ("Deep Work",
     "Cal Newport",
     "General Knowledge", 1600),

    ("A Brief History of Time",
     "Stephen Hawking",
     "General Knowledge", 1800)

]


CATEGORY_CODES = {
    "Computer Science": "CS",
    "Electrical Engineering": "EE",
    "Mathematics": "MATH",
    "Physics": "PHY",
    "Business": "BUS",
    "General Knowledge": "GK"
}


def create_admin():

    email = "admin@libralink.com"

    if User.query.filter_by(email=email).first():

        print("[OK] Admin account already exists.")
        return

    password = getpass("Set admin password: ")

    if not 8 <= len(password) <= 128:
        raise SystemExit("Use a password of 8-128 characters.")

    admin = User(
        full_name="Library Administrator",
        email=email,
        role="admin",
        department="Library Administration",
        active=True
    )

    admin.set_password(password)

    db.session.add(admin)
    db.session.commit()

    print("[OK] Admin account created.")


def create_categories():

    categories = {}

    for name in CATEGORY_CODES:

        category = Category.query.filter_by(name=name).first()

        if not category:

            category = Category(
                name=name,
                description=f"Books related to {name}."
            )

            db.session.add(category)
            db.session.flush()

        categories[name] = category

    db.session.commit()

    print("[OK] Categories ready.")

    return categories


def create_books(categories):

    for index, (title, author, category_name, price) in enumerate(
        BOOKS, start=1
    ):

        book = Book.query.filter_by(
            title=title,
            author=author
        ).first()

        if book:
            continue

        code = CATEGORY_CODES[category_name]

        book = Book(
            title=title,
            author=author,
            description=(
                f"Explore {title} by {author}. "
                f"This book is part of our "
                f"{category_name} library collection."
            ),
            price=Decimal(price),
            replacement_cost=Decimal(price),
            category_id=categories[category_name].id,
            shelf_location=f"{code}-{index:02d}",
            featured=index in [1, 2, 7, 9, 13, 17, 20, 23],
            active=True
        )

        db.session.add(book)
        db.session.flush()

        book.image = generate_cover(
            book.id,
            title,
            author,
            category_name
        )

        for copy_number in range(1, 4):

            copy = BookCopy(
                book_id=book.id,
                accession_number=(
                    f"{code}-{book.id:03d}-{copy_number}"
                ),
                condition="Good",
                status="available"
            )

            db.session.add(copy)

        print(f"[OK] {title}")

    db.session.commit()


def create_settings():

    settings = {
        "max_borrow_days": "14",
        "max_active_books": "3",
        "daily_late_fine": "20"
    }

    for key, value in settings.items():

        if not Setting.query.filter_by(key=key).first():

            db.session.add(
                Setting(
                    key=key,
                    value=value,
                    description=key.replace("_", " ").title()
                )
            )

    db.session.commit()

    print("[OK] Library settings ready.")


if __name__ == "__main__":

    with app.app_context():

        create_admin()

        categories = create_categories()

        create_books(categories)

        create_settings()

        print("\n==============================")
        print("LIBRALINK DATABASE READY")
        print("==============================")
        print(f"Categories: {Category.query.count()}")
        print(f"Books: {Book.query.count()}")
        print(f"Physical Copies: {BookCopy.query.count()}")
        print("==============================")
