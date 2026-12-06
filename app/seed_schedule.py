# Sample trainers, availability slots, rooms, group classes and registrations (Mahsa).
# Everything is inserted as ORM objects (no raw SQL), which replaces DML.sql.
# Dates are relative to today, so the "upcoming" classes are always in the future
# whenever the database is reset (e.g. right before recording the video).
# Members and admins come from seed_core and are looked up by email, so the
# generated IDs don't matter.

from datetime import date, datetime, time, timedelta

from sqlalchemy import select

from models import (AdminStaff, ClassRegistration, GroupClass, Member, Room, Trainer,
                    TrainerAvailability)


def at(days_from_today, hour, minute=0):
    """A datetime 'days_from_today' days from today at hour:minute."""
    return datetime.combine(date.today() + timedelta(days=days_from_today), time(hour, minute))


def seed_schedule(s):
    members = {m.email: m for m in s.scalars(select(Member))}
    admins = {a.email: a for a in s.scalars(select(AdminStaff))}
    olivia = admins["olivia.grant@fitclub.ca"]
    priya = admins["priya.nair@fitclub.ca"]

    # ----- Trainers -----
    alex = Trainer(first_name="Alex", last_name="Morgan", email="alex.morgan@fitclub.ca", specialty="Yoga")
    jordan = Trainer(first_name="Jordan", last_name="Lee", email="jordan.lee@fitclub.ca",
                     specialty="Strength training")
    sofia = Trainer(first_name="Sofia", last_name="Rossi", email="sofia.rossi@fitclub.ca", specialty="Spin / cardio")
    # Daniel has availability but no classes, for the "No upcoming classes" case in T2.
    daniel = Trainer(first_name="Daniel", last_name="Kim", email="daniel.kim@fitclub.ca", specialty="HIIT")
    trainers = [alex, jordan, sofia, daniel]

    # ----- Availability: non-overlapping slots per trainer (the trigger would reject overlaps).
    # Every class below falls inside one of its trainer's slots; a few slots are left free
    # so a new class can be created during the demo.
    def slot(day, start_hour, end_hour):
        return TrainerAvailability(start_ts=at(day, start_hour), end_ts=at(day, end_hour))

    alex.availability += [slot(-7, 8, 12), slot(2, 8, 12), slot(6, 16, 20), slot(9, 8, 12)]
    jordan.availability += [slot(3, 16, 19), slot(8, 10, 14), slot(10, 10, 14)]
    sofia.availability += [slot(-3, 17, 20), slot(4, 17, 20), slot(7, 17, 20)]
    daniel.availability += [slot(5, 9, 12), slot(11, 9, 12)]

    # ----- Rooms -----
    studio = Room(name="Studio A", capacity=20)
    spin_room = Room(name="Spin Room", capacity=12)
    weight_room = Room(name="Weight Room", capacity=15)
    pt_room = Room(name="PT Room", capacity=3)
    rooms = [studio, spin_room, weight_room, pt_room]

    # Save trainers and rooms first, so their IDs follow the order above
    s.add_all(trainers + rooms)
    s.flush()

    # ----- Group classes: two in the past (for the dashboard's past-class count),
    # four upcoming (one of them full, capacity 2) and one cancelled.
    def group_class(name, trainer, room, admin, start, end, capacity, status="scheduled"):
        return GroupClass(name=name, trainer=trainer, room=room, admin=admin,
                          start_time=start, end_time=end, capacity=capacity, status=status)

    morning_yoga = group_class("Morning Yoga", alex, studio, olivia, at(-7, 9), at(-7, 10), 15)
    spin_express = group_class("Spin Express", sofia, spin_room, olivia, at(-3, 18), at(-3, 18, 45), 12)
    yoga_flow = group_class("Yoga Flow", alex, studio, olivia, at(2, 9), at(2, 10), 15)
    strength = group_class("Strength Basics", jordan, weight_room, priya, at(3, 17), at(3, 18), 10)
    spin_intervals = group_class("Spin Intervals", sofia, spin_room, priya, at(4, 18), at(4, 18, 45), 2)  # full
    evening_yoga = group_class("Evening Yoga", alex, studio, olivia, at(6, 18), at(6, 19), 15)
    core = group_class("Core Strength", jordan, studio, priya, at(8, 12), at(8, 13), 12, status="cancelled")
    classes = [morning_yoga, spin_express, yoga_flow, strength, spin_intervals, evening_yoga, core]

    # ----- Registrations (M:N between members and classes) -----
    def register(email, group):
        # registered_at: now, or the day before the class if the class is already over,
        # so nobody is shown registering after a class took place
        when = min(datetime.now(), group.start_time - timedelta(days=1))
        group.registrations.append(ClassRegistration(member=members[email], registered_at=when))

    register("sara.ahmed@example.com", morning_yoga)
    register("noor.haddad@example.com", morning_yoga)
    register("liam.tremblay@example.com", spin_express)
    register("ethan.wong@example.com", spin_express)
    register("sara.ahmed@example.com", yoga_flow)
    register("liam.tremblay@example.com", strength)
    register("noor.haddad@example.com", spin_intervals)   # Spin Intervals is now full (2/2)
    register("ethan.wong@example.com", spin_intervals)
    # Maya has no registrations, so her dashboard shows 0 classes.

    s.add_all(classes)  # added in time order, so the class IDs are predictable for the demo
    s.commit()
    print(f"Seeded {len(trainers)} trainers, {sum(len(t.availability) for t in trainers)} availability slots, "
          f"{len(rooms)} rooms, {len(classes)} classes, "
          f"{sum(len(c.registrations) for c in classes)} registrations.")
