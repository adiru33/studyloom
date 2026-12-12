import argparse

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select

from app.config import settings
from app.db import sessions
from app.models import User
from app.security import passwords


def create_admin():
    cfg = settings()
    password = cfg.admin_password.get_secret_value()
    try:
        email = TypeAdapter(EmailStr).validate_python(cfg.admin_email).casefold()
    except ValidationError:
        raise SystemExit("Set ADMIN_EMAIL to a valid email address.") from None
    name = cfg.admin_name.strip()
    if not 12 <= len(password) <= 128 or not 1 <= len(name) <= 100:
        raise SystemExit("Set a 12–128 character ADMIN_PASSWORD and a valid ADMIN_NAME.")
    with sessions()() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user:
            if user.role != "admin":
                raise SystemExit("This email is already registered as a student.")
            print("Administrator already exists.")
            return
        db.add(User(email=email, name=name, password_hash=passwords.hash(password), role="admin"))
        db.commit()
    print("Administrator created.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Studyloom administration")
    parser.add_argument("command", choices=["create-admin"])
    parser.parse_args()
    create_admin()
