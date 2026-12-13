
import os
import secrets
from pathlib import Path


# Main project directory
BASE_DIR = Path(__file__).resolve().parent

# Database directory
INSTANCE_DIR = BASE_DIR / "instance"
INSTANCE_DIR.mkdir(exist_ok=True)

# Create and save a secure secret key
SECRET_FILE = INSTANCE_DIR / "secret_key.txt"

if not SECRET_FILE.exists():
    SECRET_FILE.write_text(secrets.token_hex(32))


class Config:

    # Application security
    SECRET_KEY = os.environ.get("SECRET_KEY") or (
        SECRET_FILE.read_text().strip()
    )

    # SQLite database configuration
    SQLALCHEMY_DATABASE_URI = (
        "sqlite:///" +
        (INSTANCE_DIR / "libralink.db").as_posix()
    )

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Book cover upload directory
    UPLOAD_FOLDER = str(
        BASE_DIR / "static" / "images" / "books"
    )

    # Maximum upload size: 5 MB
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024

    # Allowed image formats
    ALLOWED_EXTENSIONS = {
        "png", "jpg", "jpeg", "webp"
    }

    # Session security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # Application information
    APP_NAME = "LibraLink"
    CURRENCY = "PKR"

    # Default library policies
    MAX_BORROW_DAYS = 14
    MAX_ACTIVE_BOOKS = 3
    DAILY_LATE_FINE = 20

    # Library pickup time slots
    PICKUP_SLOTS = [
        "09:00 AM - 10:00 AM",
        "10:00 AM - 11:00 AM",
        "11:00 AM - 12:00 PM",
        "12:00 PM - 01:00 PM",
        "01:00 PM - 02:00 PM",
        "02:00 PM - 03:00 PM",
        "03:00 PM - 04:00 PM"
    ]
