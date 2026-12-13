
from flask import (
    Blueprint, render_template, redirect,
    url_for, flash, abort
)

from flask_login import (
    login_user, logout_user,
    login_required, current_user
)

from functools import wraps
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import User
from forms import RegistrationForm, LoginForm


auth_bp = Blueprint("auth", __name__)


def account_dashboard():

    if current_user.is_admin:

        return redirect(url_for("admin.dashboard"))

    return redirect(url_for("student.dashboard"))


def admin_required(function):

    @wraps(function)
    @login_required
    def decorated_function(*args, **kwargs):

        if not current_user.is_admin:

            abort(403)

        return function(*args, **kwargs)

    return decorated_function


@auth_bp.route("/register", methods=["GET", "POST"])
def register():

    if current_user.is_authenticated:

        return account_dashboard()

    form = RegistrationForm()

    if form.validate_on_submit():

        user = User(
            full_name=form.full_name.data.strip(),
            student_id=form.student_id.data.strip().upper(),
            email=form.email.data.strip().lower(),
            department=form.department.data,
            role="student"
        )

        user.set_password(form.password.data)

        try:

            db.session.add(user)
            db.session.commit()

        except IntegrityError:

            db.session.rollback()

            flash(
                "Email or Student ID already exists.",
                "danger"
            )

            return render_template(
                "auth/register.html",
                form=form
            )

        flash(
            "Account created successfully! Please sign in.",
            "success"
        )

        return redirect(url_for("auth.login"))

    return render_template(
        "auth/register.html",
        form=form
    )


@auth_bp.route("/login", methods=["GET", "POST"])
def login():

    if current_user.is_authenticated:

        return account_dashboard()

    form = LoginForm()

    if form.validate_on_submit():

        email = form.email.data.strip().lower()

        user = User.query.filter_by(email=email).first()

        if (
            user
            and user.check_password(form.password.data)
            and user.is_active
        ):

            login_user(
                user,
                remember=form.remember.data
            )

            flash(
                f"Welcome back, {user.full_name}!",
                "success"
            )

            return account_dashboard()

        flash(
            "Invalid login credentials or inactive account.",
            "danger"
        )

    return render_template(
        "auth/login.html",
        form=form
    )


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():

    logout_user()

    flash(
        "You have been logged out successfully.",
        "success"
    )

    return redirect(url_for("auth.login"))
