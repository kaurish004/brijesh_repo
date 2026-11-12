
from getpass import getpass

from sqlalchemy.orm import Session

from backend.app.database import SessionLocal
from backend.app import models
from backend.app.security import hash_password


def create_admin():
    db: Session = SessionLocal()

    try:
        existing_admin = (
            db.query(models.User)
            .filter(models.User.role == "Admin")
            .first()
        )

        if existing_admin:
            print("An Admin account already exists.")
            return

        name = input("Enter Admin name: ").strip()
        email = input("Enter Admin email: ").strip().lower()

        password = getpass("Enter Admin password: ")
        confirm_password = getpass("Confirm Admin password: ")

        if not name or not email:
            print("Name and email cannot be empty.")
            return

        if len(password) < 8 or len(password) > 72:
            print("Password must be between 8 and 72 characters.")
            return

        if password != confirm_password:
            print("Passwords do not match.")
            return

        existing_user = (
            db.query(models.User)
            .filter(models.User.email == email)
            .first()
        )

        if existing_user:
            print("This email is already registered.")
            return

        admin = models.User(
            name=name,
            email=email,
            password_hash=hash_password(password),
            role="Admin",
            is_active=True,
        )

        db.add(admin)
        db.commit()

        print("Admin account created successfully!")

    except Exception:
        db.rollback()
        print("Could not create Admin account. Check the database connection.")

    finally:
        db.close()


if __name__ == "__main__":
    create_admin()
