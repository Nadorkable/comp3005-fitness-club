# Health & Fitness Club Management System: start screen, login and role menus.
# Run from the project root with:  python -m app.main
#
# Each role only ever sees its own menu (user-role separation). Login is by
# email lookup in member / trainer / admin_staff (no passwords, see report).

from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from app import admin_ops, member_ops
from app.db import SessionLocal
from app.ui import Cancel, ask, choose, error, heading
from models import AdminStaff, Member

try:  # Mahsa's model, added on her branch
    from models import Trainer
except ImportError:
    Trainer = None

try:  # Mahsa's T1-T3 functions
    from app import trainer_ops
except ImportError:
    trainer_ops = None


def not_ready(name):
    def action(s, user):
        print(f"  '{name}' is not implemented yet.")
    return action


def op(module, func_name, label):
    """Returns module.func_name if it exists yet, otherwise a placeholder."""
    return getattr(module, func_name, None) or not_ready(label)


# ----- Menus: (label, function(session, user)) -----

def member_actions():
    return [
        # ===== NADA: member menu items =====
        ("Dashboard", op(member_ops, "dashboard", "Dashboard")),
        ("Profile & fitness goals", op(member_ops, "profile_menu", "Profile & fitness goals")),
        ("Health history (log / view metrics)", op(member_ops, "health_menu", "Health history")),
        # ===== MAHSA: member menu items =====
        ("Group classes (register / unregister)", op(member_ops, "class_registration_menu", "Group classes")),
    ]


def trainer_actions():
    return [
        # ===== MAHSA: trainer menu items (view only, no editing of member data) =====
        ("My availability", op(trainer_ops, "availability_menu", "My availability")),
        ("My schedule", op(trainer_ops, "schedule_view", "My schedule")),
        ("Member lookup", op(trainer_ops, "member_lookup", "Member lookup")),
    ]


def admin_actions():
    return [
        # ===== NADA: admin menu items =====
        ("Billing & payments", op(admin_ops, "billing_menu", "Billing & payments")),
        # ===== MAHSA: admin menu items =====
        ("Classes & room booking", op(admin_ops, "class_menu", "Classes & room booking")),
    ]


def run_action(s, action, user):
    """Runs one menu action. A failed action is rolled back and never crashes the app."""
    try:
        action(s, user)
        # End the transaction even for read-only actions, so the app never sits
        # "idle in transaction" at a menu (that blocks setup_db and pgAdmin).
        s.commit()
    except Cancel:
        s.rollback()
        print("  Cancelled.")
    except (SQLAlchemyError, DBAPIError) as e:
        s.rollback()
        detail = str(getattr(e, "orig", e)).splitlines()[0]
        error(f"Database rejected the action: {detail}")
    input("\nPress Enter to continue...")


def role_loop(s, user, title, actions):
    while True:
        action = choose(title, actions())
        if action is None:
            print("  Logged out.")
            return
        run_action(s, action, user)


def login(s, model, role_name):
    heading(f"{role_name} login")
    if model is None:
        error(f"{role_name} accounts are not set up yet.")
        return None
    try:
        email = ask("Email (q to cancel)")
    except Cancel:
        return None
    user = s.scalar(select(model).where(func.lower(model.email) == email.lower()))
    s.commit()  # close the login query's transaction before showing the menu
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
                    role_loop(s, user, f"Member menu ({user.first_name} {user.last_name})", member_actions)
            elif pick == "2":
                user = login(s, Trainer, "Trainer")
                if user:
                    role_loop(s, user, f"Trainer menu ({user.first_name} {user.last_name})", trainer_actions)
            elif pick == "3":
                user = login(s, AdminStaff, "Admin")
                if user:
                    role_loop(s, user, f"Admin menu ({user.first_name} {user.last_name})", admin_actions)
            elif pick == "4":
                run_action(s, op(member_ops, "register", "Register as a new member"), None)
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
