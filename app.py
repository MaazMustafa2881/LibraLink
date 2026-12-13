
from flask import Flask, render_template, request
from sqlalchemy import event
from sqlite3 import Connection
from sqlalchemy.engine import Engine

from config import Config
from extensions import db, login_manager, csrf
from models import User, Book, Category, BookCopy

from routes.auth import auth_bp
from routes.student import student_bp
from routes.admin import admin_bp

from routes.final_features import final_bp, maintenance
from routes.advanced import (
    advanced_bp,
    expire_reservations,
    notify_waitlist
)


@event.listens_for(Engine, "connect")
def enable_foreign_keys(dbapi_connection, connection_record):

    if isinstance(dbapi_connection, Connection):

        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_app():

    app = Flask(__name__)

    app.config.from_object(Config)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(advanced_bp)
    app.register_blueprint(final_bp)

    @login_manager.user_loader
    def load_user(user_id):

        try:

            user = db.session.get(User, int(user_id))

            return user if user and user.is_active else None

        except (ValueError, TypeError):

            return None

    with app.app_context():

        db.create_all()

        print("LibraLink Database Ready!")

    @app.before_request
    def update_library_records():

        if request.endpoint == "static":
            return

        maintenance()

    @app.route("/")
    def home():

        books = Book.query.filter_by(
            active=True,
            featured=True
        ).limit(8).all()

        book_count = Book.query.filter_by(
            active=True
        ).count()

        category_count = Category.query.count()

        available_count = BookCopy.query.join(Book).filter(
            BookCopy.status == "available",
            Book.active.is_(True)
        ).count()

        return render_template(
            "student/home.html",
            books=books,
            book_count=book_count,
            category_count=category_count,
            available_count=available_count
        )

    return app


app = create_app()


if __name__ == "__main__":

    app.run(debug=True, use_reloader=False)
