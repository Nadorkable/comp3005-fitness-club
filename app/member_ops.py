# Member operations. Every function takes (s, user): s is the SQLAlchemy session,
# user is the logged-in Member (None for registration, nobody is logged in yet).

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.ui import (ask, ask_date, ask_decimal, ask_int, error, heading, menu, ok,
                    print_table, submenu)
from models import FitnessGoal, HealthMetric, Member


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


# ---------- M2: Profile Management ----------
# Spec 2.1: "Update personal details, fitness goals (e.g., weight target), and
# input new health metrics (e.g., weight, heart rate)."

@menu
def profile_menu(s, user):
    submenu(s, user, "Profile & fitness goals  (q cancels an action)", [
        ("View my profile", view_profile),
        ("Update personal details", update_details),
        ("Add a fitness goal", add_goal),
        ("Mark a goal achieved / abandoned", update_goal_status),
        ("Log new health metrics", log_metric),
    ])


def print_goals(goals):
    print_table(["#", "Goal", "Target", "Start", "Target date", "Status"],
                [[i, g.goal_type, f"{g.target_value} {g.unit}", g.start_date, g.target_date or "-", g.status]
                 for i, g in enumerate(goals, start=1)])


def view_profile(s, user):
    m = s.get(Member, user.member_id)  # ORM lookup by primary key
    heading(f"Profile of {m.first_name} {m.last_name}")
    print(f"  Member ID:     {m.member_id}")
    print(f"  Email:         {m.email}")
    print(f"  Date of birth: {m.date_of_birth}")
    print(f"  Gender:        {m.gender or '-'}")
    print(f"  Phone:         {m.phone or '-'}")
    print(f"  Member since:  {m.created_at:%Y-%m-%d}")
    print("\n  Fitness goals:")
    print_goals(sorted(m.goals, key=lambda g: g.goal_id))


def update_details(s, user):
    m = s.get(Member, user.member_id)
    heading("Update personal details  (press Enter to keep the current value)")

    first = ask(f"First name [{m.first_name}]", required=False)
    last = ask(f"Last name [{m.last_name}]", required=False)
    email = ask(f"Email [{m.email}]", required=False).lower()
    phone = ask(f"Phone [{m.phone or '-'}]", required=False)
    gender = ask(f"Gender [{m.gender or '-'}]", required=False)

    if email and email != m.email:
        if not valid_email(email):
            error("That doesn't look like an email address. Nothing was changed.")
            return
        # A new email must not belong to another member (case-insensitive)
        other = s.scalar(select(Member).where(func.lower(Member.email) == email,
                                              Member.member_id != m.member_id))
        if other:
            error(f"The email '{email}' is already used by another member. Nothing was changed.")
            return

    # ORM update: change the attributes, commit() sends the UPDATE statement
    changed = []
    for field, value in (("first_name", first), ("last_name", last), ("email", email),
                         ("phone", phone), ("gender", gender)):
        if value and value != getattr(m, field):
            setattr(m, field, value)
            changed.append(field)
    if not changed:
        print("  Nothing to change.")
        return
    try:
        s.commit()
    except IntegrityError:  # UNIQUE(email) as a second line of defence
        s.rollback()
        error("That email is already used by another member. Nothing was changed.")
        return
    ok("Updated: " + ", ".join(changed))


def add_goal(s, user):
    m = s.get(Member, user.member_id)
    heading("Add a fitness goal")
    print("  Examples: target weight (kg), body fat (%), resting heart rate (bpm)")
    goal_type = ask("Goal type")
    target = ask_decimal("Target value")
    unit = ask("Unit (e.g. kg, %, bpm)")
    start = ask_date("Start date (Enter = today)", required=False) or date.today()
    target_date = ask_date("Target date (Enter = none)", required=False)

    if target_date and target_date < start:
        error(f"The target date ({target_date}) can't be before the start date ({start}).")
        return

    # ORM insert through the relationship: appending sets member_id automatically
    goal = FitnessGoal(goal_type=goal_type, target_value=target, unit=unit,
                       start_date=start, target_date=target_date)
    m.goals.append(goal)
    s.commit()  # CHECK constraints (target > 0, dates) are enforced by the database too
    s.refresh(goal)  # load the status the database filled in (DEFAULT 'active')
    ok(f"Goal added (goal ID {goal.goal_id}, status '{goal.status}').")


def update_goal_status(s, user):
    m = s.get(Member, user.member_id)
    goals = sorted(m.goals, key=lambda g: g.goal_id)
    heading("Mark a goal achieved / abandoned")
    if not goals:
        print("  You have no goals yet. Add one first.")
        return
    print_goals(goals)
    pick = ask_int("Goal # to update")
    if not 1 <= pick <= len(goals):
        error("There is no goal with that number.")
        return
    goal = goals[pick - 1]
    status = ask("New status (active / achieved / abandoned)").lower()
    if status not in ("active", "achieved", "abandoned"):
        error("Status must be active, achieved or abandoned.")
        return
    goal.status = status
    s.commit()
    ok(f"Goal '{goal.goal_type}' is now {status}.")


def log_metric(s, user):
    heading("Log new health metrics  (press Enter to skip a value)")
    weight = ask_decimal("Weight (kg)", required=False)
    height = ask_decimal("Height (cm)", required=False)
    heart_rate = ask_decimal("Resting heart rate (bpm)", required=False)
    body_fat = ask_decimal("Body fat (%)", required=False)
    if all(v is None for v in (weight, height, heart_rate, body_fat)):
        error("Enter at least one value.")
        return

    # Always a NEW row, never an update of an old one, so the history is kept.
    # recorded_at is filled in by the database (DEFAULT now()).
    metric = HealthMetric(member_id=user.member_id, weight_kg=weight, height_cm=height,
                          heart_rate_bpm=int(heart_rate) if heart_rate is not None else None,
                          body_fat_pct=body_fat)
    s.add(metric)
    s.commit()  # CHECK constraints reject zero/negative values
    s.refresh(metric)  # load the timestamp the database filled in
    ok(f"Saved at {metric.recorded_at:%Y-%m-%d %H:%M} (entry ID {metric.metric_id}).")


# ---------- M3: Health History ----------
# Spec 2.1: "Log multiple metric entries; do not overwrite. Must support
# time-stamped entries."

@menu
def health_menu(s, user):
    submenu(s, user, "Health history  (q cancels an action)", [
        ("View my health history", view_history),
        ("Log a new entry", log_metric),  # same function as in M2: always INSERT, never UPDATE
    ])


def view_history(s, user):
    # ORM query, newest first. Uses the index idx_health_metric_member_time
    # on (member_id, recorded_at).
    rows = s.scalars(
        select(HealthMetric)
        .where(HealthMetric.member_id == user.member_id)
        .order_by(HealthMetric.recorded_at.desc())
    ).all()

    heading(f"Health history for {user.first_name} {user.last_name}  ({len(rows)} entries, newest first)")
    if not rows:
        print("  No entries yet. Choose 'Log a new entry' to add your first one.")
        return
    print_table(["Recorded at", "Weight (kg)", "Height (cm)", "Heart rate (bpm)", "Body fat (%)"],
                [[f"{m.recorded_at:%Y-%m-%d %H:%M}", m.weight_kg, m.height_cm, m.heart_rate_bpm, m.body_fat_pct]
                 for m in rows])

    # Progress: first vs latest entry that has each value (entries can skip values)
    print()
    for label, field, unit in (("Weight", "weight_kg", "kg"), ("Body fat", "body_fat_pct", "%"),
                               ("Heart rate", "heart_rate_bpm", "bpm")):
        with_value = [m for m in rows if getattr(m, field) is not None]
        if len(with_value) >= 2:
            first, last = with_value[-1], with_value[0]
            change = getattr(last, field) - getattr(first, field)
            print(f"  {label}: {getattr(first, field)} -> {getattr(last, field)} {unit}  "
                  f"({change:+} since {first.recorded_at:%Y-%m-%d})")


# ===== MAHSA: M5 =====
