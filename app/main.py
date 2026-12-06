# Health & Fitness Club Management System: start screen, login and role menus.
# Run from the project root with:  python -m app.main
#
# Each role only ever sees its own menu (user-role separation). Login is by
# email lookup in member / trainer / admin_staff (no passwords, see report).

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app import admin_ops, member_ops, trainer_ops
from app.db import SessionLocal
from app.ui import Cancel, ask, choose, error, heading, run_safely
from models import AdminStaff, Member, Trainer


# ----- Menus: (label, function(session, user)) -----

MEMBER_ACTIONS = [
    ("Dashboard", member_ops.dashboard),                                       # M4 (Nada)
    ("Profile & fitness goals", member_ops.profile_menu),                      # M2 (Nada)
    ("Health history (log / view metrics)", member_ops.health_menu),           # M3 (Nada)
    ("Group classes (register / unregister)", member_ops.class_registration_menu),  # M5 (Mahsa)
]

TRAINER_ACTIONS = [  # view-only for member data: no editing anywhere
    ("My availability", trainer_ops.availability_menu),    # T1 (Mahsa)
    ("My schedule", trainer_ops.schedule_view),            # T2 (Mahsa)
    ("Member lookup", trainer_ops.member_lookup),          # T3 (Mahsa)
]

ADMIN_ACTIONS = [
    ("Billing & payments", admin_ops.billing_menu),        # A1 (Nada)
    ("Class management", admin_ops.class_menu),            # A2 (Mahsa)
    ("Room booking", admin_ops.room_booking_menu),         # A3 (Mahsa)
]


def role_loop(s, user, title, actions):
    while True:
        action = choose(title, actions)
        if action is None:
            print("  Logged out.")
            return
        run_safely(s, action, user)  # a failed action is rolled back and explained (app/ui.py)


def login(s, model, role_name):
    heading(f"{role_name} login")
    try:
        email = ask("Email (q to cancel)")
    except Cancel:
        return None
    try:
        user = s.scalar(select(model).where(func.lower(model.email) == email.lower()))
        s.commit()  # close the login query's transaction before showing the menu
    except SQLAlchemyError as e:
        s.rollback()
        error(f"Couldn't reach the database: {str(getattr(e, 'orig', e)).splitlines()[0]}")
        return None
    if user is None:
        error(f"No {role_name.lower()} with email '{email}'.")
    return user


def main():
    while True:
        heading("Health & Fitness Club")
        print("  1) Member login")
        print("  2) Trainer login")
        print("  3) Admin login")
        print("  4) Register as a new member")
        print("  0) Quit")
        pick = input("Choose: ").strip()

        with SessionLocal() as s:
            if pick == "1":
                user = login(s, Member, "Member")
                if user:
                    role_loop(s, user, f"Member menu ({user.first_name} {user.last_name})", MEMBER_ACTIONS)
            elif pick == "2":
                user = login(s, Trainer, "Trainer")
                if user:
                    role_loop(s, user, f"Trainer menu ({user.first_name} {user.last_name})", TRAINER_ACTIONS)
            elif pick == "3":
                user = login(s, AdminStaff, "Admin")
                if user:
                    role_loop(s, user, f"Admin menu ({user.first_name} {user.last_name})", ADMIN_ACTIONS)
            elif pick == "4":
                run_safely(s, member_ops.register, None)  # M1 (Nada)
            elif pick == "0":
                print("Goodbye!")
                return
            else:
                print("  Not a valid option.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nGoodbye!")
