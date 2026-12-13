
from flask_wtf import FlaskForm

from wtforms import (
    StringField,
    PasswordField,
    SelectField,
    BooleanField,
    SubmitField
)

from wtforms.validators import (
    DataRequired,
    Email,
    Length,
    EqualTo,
    ValidationError
)

from models import User


# =====================================
# STUDENT REGISTRATION FORM
# =====================================

class RegistrationForm(FlaskForm):

    full_name = StringField(
        "Full Name",
        validators=[
            DataRequired(),
            Length(min=3, max=100)
        ]
    )

    student_id = StringField(
        "Student ID",
        validators=[
            DataRequired(),
            Length(min=3, max=50)
        ]
    )

    email = StringField(
        "Email Address",
        validators=[
            DataRequired(),
            Email(),
            Length(max=120)
        ]
    )

    department = SelectField(
        "Department",
        choices=[
            ("", "Select Department"),
            ("Electrical Engineering",
             "Electrical Engineering"),
            ("Computer Science",
             "Computer Science"),
            ("Software Engineering",
             "Software Engineering"),
            ("Mechanical Engineering",
             "Mechanical Engineering"),
            ("Civil Engineering",
             "Civil Engineering"),
            ("Business Administration",
             "Business Administration"),
            ("Mathematics", "Mathematics"),
            ("Physics", "Physics"),
            ("Other", "Other")
        ],
        validators=[DataRequired()]
    )

    password = PasswordField(
        "Password",
        validators=[
            DataRequired(),
            Length(min=8, max=128)
        ]
    )

    confirm_password = PasswordField(
        "Confirm Password",
        validators=[
            DataRequired(),
            EqualTo(
                "password",
                message="Passwords must match."
            )
        ]
    )

    submit = SubmitField("Create Account")

    # Prevent duplicate email registration
    def validate_email(self, email):

        existing_user = User.query.filter_by(
            email=email.data.strip().lower()
        ).first()

        if existing_user:
            raise ValidationError(
                "This email is already registered."
            )

    # Prevent duplicate student IDs
    def validate_student_id(self, student_id):

        existing_user = User.query.filter_by(
            student_id=student_id.data.strip().upper()
        ).first()

        if existing_user:
            raise ValidationError(
                "This Student ID is already registered."
            )


# =====================================
# LOGIN FORM
# =====================================

class LoginForm(FlaskForm):

    email = StringField(
        "Email Address",
        validators=[
            DataRequired(),
            Email(),
            Length(max=120)
        ]
    )

    password = PasswordField(
        "Password",
        validators=[
            DataRequired(),
            Length(max=128)
        ]
    )

    remember = BooleanField("Remember Me")

    submit = SubmitField("Sign In")
