# Trainer operations (Mahsa). Every function takes (s, user): s is the SQLAlchemy
# session, user is the logged-in Trainer.
# Role separation: trainers can manage their own availability and view their schedule,
# but member information is read-only (there is no edit option anywhere in T3).

from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.exc import DBAPIError

from app.ui import (ask, ask_datetime, ask_int, error, heading, menu, ok, print_table,
                    submenu)
from models import ClassRegistration, FitnessGoal, GroupClass, HealthMetric, Member, TrainerAvailability


def fmt(ts):
    return f"{ts:%Y-%m-%d %H:%M}"


def upcoming_slots(s, user):
    # Slots that haven't ended yet, in time order
    return s.scalars(
        select(TrainerAvailability)
        .where(TrainerAvailability.trainer_id == user.trainer_id,
               TrainerAvailability.end_ts > datetime.now())
        .order_by(TrainerAvailability.start_ts)
    ).all()


def print_slots(slots):
    print_table(["#", "From", "To"], [[i, fmt(a.start_ts), fmt(a.end_ts)] for i, a in enumerate(slots, start=1)])


# ---------- T1: Set Availability ----------
# Spec 2.2: "Define time windows when available for sessions or classes.
# Prevent overlap."  Overlaps are blocked by the TRIGGER (app/db_trigger.py).

@menu
def availability_menu(s, user):
    submenu(s, user, "My availability  (q cancels an action)", [
        ("List my upcoming slots", list_slots),
        ("Add a slot", add_slot),
        ("Delete a slot", delete_slot),
        ("Edit a slot", edit_slot),
    ])


def list_slots(s, user):
    heading(f"Upcoming availability for {user.first_name} {user.last_name}")
    print_slots(upcoming_slots(s, user))


def add_slot(s, user):
    heading("Add an availability slot")
    start = ask_datetime("Start")
    end = ask_datetime("End")
    # Friendly checks in Python first (the CHECK constraint end_ts > start_ts is the backup)
    if end <= start:
        error("The end must be after the start.")
        return
    if start < datetime.now():
        error("The slot must be in the future.")
        return

    # ORM insert. Overlaps are deliberately NOT checked here: the database trigger
    # rejects them, so the rule holds even if the app is bypassed.
    slot = TrainerAvailability(trainer_id=user.trainer_id, start_ts=start, end_ts=end)
    s.add(slot)
    try:
        s.commit()
    except DBAPIError as e:
        s.rollback()
        if "overlaps" in str(e.orig):
            error("This slot overlaps one of your existing slots, so the database trigger rejected it.")
        else:
            error(f"Database rejected the slot: {str(e.orig).splitlines()[0]}")
        return
    ok(f"Slot added: {fmt(start)} to {fmt(end)} (slot ID {slot.availability_id}).")


def delete_slot(s, user):
    heading("Delete an availability slot")
    slots = upcoming_slots(s, user)
    if not slots:
        print("  You have no upcoming slots.")
        return
    print_slots(slots)
    pick = ask_int("Slot # to delete")
    if not 1 <= pick <= len(slots):
        error("There is no slot with that number.")
        return
    slot = slots[pick - 1]
    # A slot that covers one of the trainer's scheduled classes can't be removed
    covered = s.scalar(
        select(GroupClass).where(GroupClass.trainer_id == user.trainer_id,
                                 GroupClass.status == "scheduled",
                                 GroupClass.start_time >= slot.start_ts,
                                 GroupClass.end_time <= slot.end_ts)
    )
    if covered:
        error(f"You teach '{covered.name}' at {fmt(covered.start_time)} in this slot, so it can't be deleted.")
        return
    s.delete(slot)  # ORM delete -> DELETE FROM trainer_availability ...
    s.commit()
    ok(f"Deleted the slot {fmt(slot.start_ts)} to {fmt(slot.end_ts)}.")


def ask_new_time(prompt, current):
    """Asks for a date/time; Enter keeps the current one."""
    while True:
        value = ask(f"{prompt} [{fmt(current)}] (YYYY-MM-DD HH:MM)", required=False)
        if not value:
            return current
        try:
            return datetime.strptime(value, "%Y-%m-%d %H:%M")
        except ValueError:
            print("  Invalid date/time. Use the format YYYY-MM-DD HH:MM, e.g. 2026-12-01 14:30.")


def edit_slot(s, user):
    heading("Edit an availability slot  (press Enter to keep the current value)")
    slots = upcoming_slots(s, user)
    if not slots:
        print("  You have no upcoming slots.")
        return
    print_slots(slots)
    pick = ask_int("Slot # to edit")
    if not 1 <= pick <= len(slots):
        error("There is no slot with that number.")
        return
    slot = slots[pick - 1]
    start = ask_new_time("New start", slot.start_ts)
    end = ask_new_time("New end", slot.end_ts)
    if end <= start:
        error("The end must be after the start.")
        return
    if end <= datetime.now():
        error("The slot must still be in the future.")
        return
    # Every class taught inside the old slot must still fit inside the new one
    taught = s.scalars(select(GroupClass).where(GroupClass.trainer_id == user.trainer_id,
                                                GroupClass.status == "scheduled",
                                                GroupClass.start_time >= slot.start_ts,
                                                GroupClass.end_time <= slot.end_ts)).all()
    for c in taught:
        if not (start <= c.start_time and c.end_time <= end):
            error(f"You teach '{c.name}' at {fmt(c.start_time)}-{c.end_time:%H:%M}, so the slot must still cover it.")
            return

    # ORM update. The trigger also runs on UPDATE, so a new overlap is rejected by the database.
    slot.start_ts, slot.end_ts = start, end
    try:
        s.commit()
    except DBAPIError as e:
        s.rollback()
        if "overlaps" in str(e.orig):
            error("The new times overlap one of your other slots, so the database trigger rejected it.")
        else:
            error(f"Database rejected the change: {str(e.orig).splitlines()[0]}")
        return
    ok(f"Slot changed to {fmt(start)} to {fmt(end)}.")


# ---------- T2: Schedule View ----------
# Spec 2.2: "See assigned PT sessions and classes."

def schedule_view(s, user):
    classes = s.scalars(
        select(GroupClass)
        .where(GroupClass.trainer_id == user.trainer_id,
               GroupClass.start_time >= datetime.now(),
               GroupClass.status == "scheduled")
        .order_by(GroupClass.start_time)
    ).all()

    heading(f"Upcoming classes for {user.first_name} {user.last_name}")
    if not classes:
        print("  No upcoming classes.")
    else:
        # c.room is reached through the relationship; c.registrations is loaded eagerly
        print_table(["Class", "Start", "End", "Room", "Enrolled"],
                    [[c.name, fmt(c.start_time), f"{c.end_time:%H:%M}", c.room.name,
                      f"{len(c.registrations)}/{c.capacity}"] for c in classes])

    print("\n  Upcoming availability slots:")
    print_slots(upcoming_slots(s, user))


# ---------- T3: Member Lookup ----------
# Spec 2.2: "Search by name (case-insensitive) and view current goal and last metric.
# No editing rights."  Problem statement: trainers may not access information
# unrelated to their assigned clients, so a trainer only sees members registered
# in one of their own (non-cancelled) classes.

def my_client_ids(user):
    # Subquery: members registered in any scheduled class this trainer teaches
    return (select(ClassRegistration.member_id)
            .join(GroupClass, GroupClass.class_id == ClassRegistration.class_id)
            .where(GroupClass.trainer_id == user.trainer_id, GroupClass.status == "scheduled"))


def member_lookup(s, user):
    heading("Member lookup  (read-only, your clients only)")
    q = ask("Search by first or last name")

    # ilike = case-insensitive LIKE, so "SARA" finds "Sara". Also matches "sara ahmed".
    pattern = f"%{q}%"
    full_name = Member.first_name + " " + Member.last_name
    name_matches = or_(Member.first_name.ilike(pattern), Member.last_name.ilike(pattern),
                       full_name.ilike(pattern))
    members = s.scalars(
        select(Member)
        .where(name_matches, Member.member_id.in_(my_client_ids(user)))
        .order_by(Member.last_name, Member.first_name)
    ).all()

    if not members:
        # Same message whether or not the name exists elsewhere, so a trainer can't
        # find out anything about members who aren't their clients
        error(f"No member in your classes matches '{q}'. Trainers can only look up their own clients.")
        return
    print(f"  {len(members)} member(s) found:")

    for m in members:
        goals = s.scalars(
            select(FitnessGoal)
            .where(FitnessGoal.member_id == m.member_id, FitnessGoal.status == "active")
            .order_by(FitnessGoal.start_date)
        ).all()
        # Latest metric: uses the index idx_health_metric_member_time (member_id, recorded_at)
        last = s.scalar(
            select(HealthMetric)
            .where(HealthMetric.member_id == m.member_id)
            .order_by(HealthMetric.recorded_at.desc(), HealthMetric.metric_id.desc())
            .limit(1)
        )
        # Recent class attendance with this trainer (newest first)
        recent = s.scalars(
            select(GroupClass)
            .join(ClassRegistration, ClassRegistration.class_id == GroupClass.class_id)
            .where(ClassRegistration.member_id == m.member_id, GroupClass.trainer_id == user.trainer_id,
                   GroupClass.status == "scheduled")
            .order_by(GroupClass.start_time.desc())
            .limit(3)
        ).all()

        heading(f"{m.first_name} {m.last_name}  (member ID {m.member_id})")
        print("  Current goals:")
        if goals:
            for g in goals:
                deadline = f", by {g.target_date}" if g.target_date else ""
                print(f"    - {g.goal_type}: {g.target_value} {g.unit}{deadline}")
        else:
            print("    (no active goals)")
        print("  Last metric:")
        if last:
            print(f"    {fmt(last.recorded_at)}: weight {last.weight_kg or '-'} kg, height {last.height_cm or '-'} cm, "
                  f"heart rate {last.heart_rate_bpm or '-'} bpm, body fat {last.body_fat_pct or '-'} %")
        else:
            print("    (no metrics yet)")
        print("  Classes with you:")
        now = datetime.now()
        for c in recent:
            print(f"    - {c.name}, {fmt(c.start_time)} ({'past' if c.end_time <= now else 'upcoming'})")

    print("\n  This screen is read-only: trainers can't edit member information.")
