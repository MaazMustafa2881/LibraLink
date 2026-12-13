
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect


# Database management
db = SQLAlchemy()

# Student and admin login management
login_manager = LoginManager()

# Protection against unauthorized form requests
csrf = CSRFProtect()


# Login configuration
login_manager.login_view = "auth.login"

login_manager.login_message = (
    "Please log in to access this page."
)

login_manager.login_message_category = "warning"
