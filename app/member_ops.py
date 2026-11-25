# Member operations. Every function takes (s, user): s is the SQLAlchemy session,
# user is the logged-in Member (None for registration, nobody is logged in yet).

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.ui import ask, ask_date, error, heading, ok
from models import Member


# ===== NADA: M1-M4 =====

# ---------- M1: User Registration ----------
# Spec 2.1: "Create a new member with unique email and basic profile info."

def valid_email(email):
    # Simple shape check: something@something.something, no spaces
    name, at, domain = email.partition("@")
    return bool(name) and at == "@" and "." in domain and " " not in email


def register(s, user=None):
    heading("Register as a new member  (type q at any prompt to cancel)")

    first_name = ask("First name")
    last_name = ask("Last name")

    while True:
        email = ask("Email").lower()
        if not valid_email(email):
            error("That doesn't look like an email address (example: name@example.com).")
            continue
        # Uniqueness check before inserting (case-insensitive)
        taken = s.scalar(select(Member).where(func.lower(Member.email) == email))
        if taken:
            error(f"The email '{email}' is already registered. Use a different one.")
            continue
        break

    while True:
        dob = ask_date("Date of birth")  # ask_date rejects a wrong format
        if dob >= date.today():
            error("Date of birth must be in the past.")
            continue
        break

    gender = ask("Gender (optional, press Enter to skip)", required=False) or None
    phone = ask("Phone (optional, press Enter to skip)", required=False) or None

    # ORM insert: SQLAlchemy turns this object into INSERT INTO member (...)
    member = Member(first_name=first_name, last_name=last_name, email=email,
                    date_of_birth=dob, gender=gender, phone=phone)
    s.add(member)
    try:
        s.commit()
    except IntegrityError:
        # Second line of defence: the UNIQUE constraint on member.email
        s.rollback()
        error(f"The email '{email}' is already registered.")
        return

    ok(f"Welcome, {member.first_name}! Your member ID is {member.member_id}.")
    print(f"  You can now log in from the start screen (option 1) with {member.email}")


# ===== MAHSA: M5 =====
