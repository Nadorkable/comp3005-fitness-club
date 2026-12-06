# Member operations. Every function takes (s, user): s is the SQLAlchemy session,
# user is the logged-in Member (None for registration, nobody is logged in yet).

from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.ui import (ask, ask_date, ask_decimal, ask_int, error, heading, menu, ok,
                    print_table, submenu)
from app.db_view import member_dashboard
from models import ClassRegistration, FitnessGoal, GroupClass, HealthMetric, Member


# ===== NADA: M1-M4 =====

# ---------- M1: User Registration ----------
# Spec 2.1: "Create a new member with unique email and basic profile info."

def valid_email(email):
    # Simple shape check: exactly one @, something before it, a dot inside the
    # domain (not at its start or end), and no spaces. e.g. "a@@x.com" is rejected.
    if email.count("@") != 1 or " " in email:
        return False
    name, domain = email.split("@")
    return bool(name) and "." in domain.strip(".") and not domain.startswith(".") and not domain.endswith(".")


def register(s, user=None):
    heading("Register as a new member  (type q at any prompt to cancel)")

    first_name = ask("First name", max_len=50)   # lengths match the VARCHAR columns
    last_name = ask("Last name", max_len=50)

    while True:
        email = ask("Email", max_len=120).lower()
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

    gender = ask("Gender (optional, press Enter to skip)", required=False, max_len=20) or None
    phone = ask("Phone (optional, press Enter to skip)", required=False, max_len=20) or None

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
        ("Edit a goal (target value / target date)", edit_goal),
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
    heading("Update personal details  (Enter keeps the current value, '-' clears phone or gender)")

    first = ask(f"First name [{m.first_name}]", required=False, max_len=50)
    last = ask(f"Last name [{m.last_name}]", required=False, max_len=50)
    email = ask(f"Email [{m.email}]", required=False, max_len=120).lower()
    phone = ask(f"Phone [{m.phone or '-'}]", required=False, max_len=20)
    gender = ask(f"Gender [{m.gender or '-'}]", required=False, max_len=20)
    dob = ask_date(f"Date of birth [{m.date_of_birth}]", required=False)

    if dob and dob >= date.today():
        error("Date of birth must be in the past. Nothing was changed.")
        return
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
                         ("phone", phone), ("gender", gender), ("date_of_birth", dob)):
        if value == "-" and field in ("phone", "gender"):   # '-' clears an optional field
            value = None
            if getattr(m, field) is not None:
                setattr(m, field, None)
                changed.append(field)
            continue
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


# Known goal types: which units make sense, the largest realistic target, and which
# health_metric column measures it (used for the dashboard's progress). Any other goal
# type is a custom goal and is accepted as typed. Zero/negative targets are left to the
# database CHECK (target_value > 0).
LB_TO_KG = Decimal("0.45359237")
GOAL_TYPES = {
    "target weight":      {"units": {"kg": 400, "lb": 880}, "metric": "weight_kg"},
    "body fat":           {"units": {"%": 99}, "metric": "body_fat_pct"},
    "resting heart rate": {"units": {"bpm": 220}, "metric": "heart_rate_bpm"},
}


def goal_problem(goal_type, target, unit):
    """Error message if a known goal type gets a unit or value that doesn't fit, else None."""
    known = GOAL_TYPES.get(goal_type.strip().lower())
    if not known:
        return None
    units = known["units"]
    if unit.strip().lower() not in units:
        return f"A '{goal_type.strip().lower()}' goal must use {' or '.join(units)}, not '{unit}'."
    limit = units[unit.strip().lower()]
    if target is not None and target > limit:
        return f"A '{goal_type.strip().lower()}' target of {target} {unit} isn't realistic (at most {limit} {unit})."
    return None


def add_goal(s, user):
    m = s.get(Member, user.member_id)
    heading("Add a fitness goal")
    print("  Examples: target weight (kg or lb), body fat (%), resting heart rate (bpm), or your own")
    goal_type = ask("Goal type", max_len=50)
    target = ask_decimal("Target value", places=2)   # NUMERIC(6,2)
    unit = ask("Unit (e.g. kg, %, bpm)", max_len=10)
    start = ask_date("Start date (Enter = today)", required=False) or date.today()
    target_date = ask_date("Target date (Enter = none)", required=False)

    problem = goal_problem(goal_type, target, unit)
    if problem:
        error(problem)
        return
    if goal_type.strip().lower() in GOAL_TYPES:   # store known types in one consistent spelling
        goal_type, unit = goal_type.strip().lower(), unit.strip().lower()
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


def pick_goal(s, user, title):
    goals = sorted(s.get(Member, user.member_id).goals, key=lambda g: g.goal_id)
    heading(title)
    if not goals:
        print("  You have no goals yet. Add one first.")
        return None
    print_goals(goals)
    pick = ask_int("Goal #")
    if not 1 <= pick <= len(goals):
        error("There is no goal with that number.")
        return None
    return goals[pick - 1]


def edit_goal(s, user):
    goal = pick_goal(s, user, "Edit a goal  (press Enter to keep the current value)")
    if goal is None:
        return
    target = ask_decimal(f"Target value [{goal.target_value} {goal.unit}]", required=False, places=2)
    target_date = ask_date(f"Target date [{goal.target_date or '-'}]", required=False)
    if target_date and target_date < goal.start_date:
        error(f"The target date ({target_date}) can't be before the start date ({goal.start_date}).")
        return
    if target is None and target_date is None:
        print("  Nothing to change.")
        return
    problem = goal_problem(goal.goal_type, target, goal.unit)
    if problem:
        error(problem)
        return
    # ORM update: change the attributes, commit() sends the UPDATE
    if target is not None:
        goal.target_value = target
    if target_date is not None:
        goal.target_date = target_date
    s.commit()  # CHECK target_value > 0 is enforced by the database
    ok(f"Goal '{goal.goal_type}' is now {goal.target_value} {goal.unit}"
       + (f" by {goal.target_date}." if goal.target_date else "."))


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
    # decimal places match the columns, so PostgreSQL never silently rounds a value
    weight = ask_decimal("Weight (kg)", required=False, places=2)        # NUMERIC(5,2)
    height = ask_decimal("Height (cm)", required=False, places=2)        # NUMERIC(5,2)
    heart_rate = ask_decimal("Resting heart rate (bpm)", required=False, places=0)  # INTEGER
    body_fat = ask_decimal("Body fat (%)", required=False, places=1)     # NUMERIC(4,1)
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


# ---------- M4: Dashboard ----------
# Spec 2.1: "Dashboard: Show latest health stats, active goals, past class count,
# upcoming sessions."  The summary row comes from the VIEW member_dashboard.

def goal_progress(s, member_id, goal):
    """'62.80 kg now: 2.80 kg to go (53% of the way from 66.00 kg)' for a known goal type,
    using the latest recorded value of that measurement. None for custom goals."""
    known = GOAL_TYPES.get(goal.goal_type.strip().lower())
    if not known:
        return None
    column = getattr(HealthMetric, known["metric"])
    unit = goal.unit.strip().lower()
    to_goal_unit = (lambda v: v / LB_TO_KG) if unit == "lb" else (lambda v: v)   # metrics are stored in kg

    def value(query):
        v = s.scalar(query.where(HealthMetric.member_id == member_id, column.is_not(None)).limit(1))
        return None if v is None else Decimal(to_goal_unit(Decimal(v))).quantize(Decimal("0.01"))

    current = value(select(column).order_by(HealthMetric.recorded_at.desc(), HealthMetric.metric_id.desc()))
    if current is None:
        return "Progress: no measurement recorded yet."
    # Where the member started: the last value before the goal began, or else the first one after
    start = (value(select(column).where(func.date(HealthMetric.recorded_at) <= goal.start_date)
                   .order_by(HealthMetric.recorded_at.desc()))
             or value(select(column).order_by(HealthMetric.recorded_at)))
    target = Decimal(goal.target_value)
    left = target - current
    if left == 0 or (start is not None and start != target and (left > 0) != (target > start)):
        return f"Progress: {current} {goal.unit} now, target reached!"
    text = f"Progress: {current} {goal.unit} now, {abs(left)} {goal.unit} to go"
    if start is not None and start != target and start != current:
        pct = int((current - start) / (target - start) * 100)
        text += f" ({max(0, min(pct, 100))}% of the way from {start} {goal.unit})"
    return text + "."


def dashboard(s, user):
    # One row from the view, read through SQLAlchemy (select on the Table object)
    row = s.execute(select(member_dashboard).where(member_dashboard.c.member_id == user.member_id)).mappings().first()
    if row is None:
        error("Your dashboard could not be loaded.")
        return

    heading(f"Dashboard for {row['first_name']} {row['last_name']}")

    print("  Latest health entry:")
    if row["last_metric_at"] is None:
        print("    No metrics yet. Log your first entry under 'Health history'.")
    else:
        parts = [f"{label} {row[col]} {unit}" for label, col, unit in
                 (("weight", "weight_kg", "kg"), ("height", "height_cm", "cm"),
                  ("heart rate", "heart_rate_bpm", "bpm"), ("body fat", "body_fat_pct", "%"))
                 if row[col] is not None]
        print(f"    {row['last_metric_at']:%Y-%m-%d %H:%M}: " + ", ".join(parts))

    print(f"\n  Active goals ({row['active_goals']}):")
    goals = s.scalars(select(FitnessGoal)
                      .where(FitnessGoal.member_id == user.member_id, FitnessGoal.status == "active")
                      .order_by(FitnessGoal.target_date)).all()
    if not goals:
        print("    None. Add one under 'Profile & fitness goals'.")
    for g in goals:
        by = f" by {g.target_date}" if g.target_date else ""
        print(f"    - {g.goal_type}: {g.target_value} {g.unit}{by}")
        progress = goal_progress(s, user.member_id, g)
        if progress:
            print(f"      {progress}")

    print(f"\n  Group classes: {row['past_classes']} past, {row['upcoming_classes']} upcoming")
    upcoming = s.scalars(select(GroupClass)
                         .join(ClassRegistration, ClassRegistration.class_id == GroupClass.class_id)
                         .where(ClassRegistration.member_id == user.member_id,
                                GroupClass.status == "scheduled", GroupClass.start_time > func.now())
                         .order_by(GroupClass.start_time).limit(3)).all()
    if upcoming:
        print("  Next up:")
        print_table(["Class", "When", "Room", "Trainer"],
                    [[c.name, f"{c.start_time:%a %Y-%m-%d %H:%M}", c.room.name,
                      f"{c.trainer.first_name} {c.trainer.last_name}"] for c in upcoming])


# ===== MAHSA: M5 =====
# (Mahsa's imports are here, inside her own section, so the two sections never clash in Git)
from datetime import datetime

from models import ClassRegistration, GroupClass


# ---------- M5: Group Class Registration ----------
# Spec 2.1: "Register for scheduled classes if capacity permits."

@menu
def class_registration_menu(s, user):
    submenu(s, user, "Group classes  (q cancels an action)", [
        ("Browse upcoming classes", browse_classes),
        ("Register for a class", register_for_class),
        ("My classes", my_classes),
        ("Unregister from a class", unregister_from_class),
    ])


def upcoming_classes(s):
    # Scheduled classes that haven't started yet, in time order
    return s.scalars(
        select(GroupClass)
        .where(GroupClass.status == "scheduled", GroupClass.start_time > datetime.now())
        .order_by(GroupClass.start_time)
    ).all()


def member_clash(s, member_id, start, end, exclude_class_id=None):
    """The member's scheduled class that overlaps [start, end), or None.
    Also used by A2/A3 when an admin moves a class to a new time."""
    query = (select(GroupClass)
             .join(ClassRegistration, ClassRegistration.class_id == GroupClass.class_id)
             .where(ClassRegistration.member_id == member_id, GroupClass.status == "scheduled",
                    GroupClass.start_time < end, GroupClass.end_time > start))
    if exclude_class_id is not None:
        query = query.where(GroupClass.class_id != exclude_class_id)
    return s.scalar(query.limit(1))


def spots_left(c):
    # c.registrations is loaded eagerly (lazy="selectin" in the model)
    return c.capacity - len(c.registrations)


def print_classes(classes):
    print_table(["ID", "Class", "Start", "End", "Trainer", "Room", "Spots left"],
                [[c.class_id, c.name, f"{c.start_time:%Y-%m-%d %H:%M}", f"{c.end_time:%H:%M}",
                  f"{c.trainer.first_name} {c.trainer.last_name}", c.room.name,
                  "FULL" if spots_left(c) <= 0 else f"{spots_left(c)}/{c.capacity}"] for c in classes])


def browse_classes(s, user):
    heading("Upcoming group classes")
    print_classes(upcoming_classes(s))


def register_for_class(s, user):
    heading("Register for a class")
    print_classes(upcoming_classes(s))
    c = s.get(GroupClass, ask_int("Class ID"))  # ORM lookup by primary key

    # Every rule is checked here with a clear message; UNIQUE(member_id, class_id)
    # in the database is the second line of defence against registering twice.
    if c is None:
        error("There is no class with that ID.")
        return
    if c.status == "cancelled":
        error(f"'{c.name}' has been cancelled.")
        return
    if c.start_time <= datetime.now():
        error(f"'{c.name}' has already started or is in the past.")
        return
    if any(r.member_id == user.member_id for r in c.registrations):
        error(f"You are already registered for '{c.name}'.")
        return
    if spots_left(c) <= 0:
        error(f"'{c.name}' is full ({c.capacity}/{c.capacity}).")
        return
    # A member can't be in two scheduled classes at overlapping times
    # (two intervals overlap when start < other end AND end > other start)
    clash = member_clash(s, user.member_id, c.start_time, c.end_time)
    if clash:
        error(f"You're already booked for '{clash.name}' ({clash.start_time:%Y-%m-%d %H:%M}-"
              f"{clash.end_time:%H:%M}) at that time.")
        return

    # ORM insert into the M:N table class_registration
    s.add(ClassRegistration(member_id=user.member_id, class_id=c.class_id))
    try:
        s.commit()
    except IntegrityError:
        s.rollback()
        error(f"You are already registered for '{c.name}'.")
        return
    s.refresh(c)  # reload the registrations to show the new number of spots
    ok(f"Registered for '{c.name}' on {c.start_time:%Y-%m-%d %H:%M}. Spots left: {spots_left(c)}/{c.capacity}.")


def my_registrations(s, user):
    return s.scalars(
        select(ClassRegistration)
        .join(ClassRegistration.group_class)
        .where(ClassRegistration.member_id == user.member_id)
        .order_by(GroupClass.start_time)
    ).all()


def my_classes(s, user):
    heading(f"Classes for {user.first_name} {user.last_name}")
    now = datetime.now()
    rows = []
    for r in my_registrations(s, user):
        c = r.group_class
        when = ("cancelled" if c.status == "cancelled" else "past" if c.end_time <= now
                else "in progress" if c.start_time <= now else "upcoming")
        rows.append([c.class_id, c.name, f"{c.start_time:%Y-%m-%d %H:%M}", c.room.name, when])
    print_table(["ID", "Class", "Start", "Room", "Status"], rows)


def unregister_from_class(s, user):
    heading("Unregister from a class")
    now = datetime.now()
    upcoming = [r for r in my_registrations(s, user)
                if r.group_class.status == "scheduled" and r.group_class.start_time > now]
    if not upcoming:
        print("  You are not registered for any upcoming class.")
        return
    print_table(["ID", "Class", "Start"],
                [[r.group_class.class_id, r.group_class.name, f"{r.group_class.start_time:%Y-%m-%d %H:%M}"]
                 for r in upcoming])
    class_id = ask_int("Class ID to unregister from")
    reg = next((r for r in upcoming if r.class_id == class_id), None)
    if reg is None:
        error("You are not registered for an upcoming class with that ID.")
        return
    name = reg.group_class.name
    s.delete(reg)  # ORM delete -> DELETE FROM class_registration ...
    s.commit()
    ok(f"Unregistered from '{name}'.")
