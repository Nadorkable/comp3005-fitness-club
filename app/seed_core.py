# Sample data for admins, members, fitness goals and health metrics.
# Everything is inserted as ORM objects (no raw SQL), which replaces DML.sql.

from datetime import date, datetime, timedelta
from decimal import Decimal

from models import AdminStaff, FitnessGoal, HealthMetric, Member


def seed_core(s):
    admins = [
        AdminStaff(first_name="Olivia", last_name="Grant", email="olivia.grant@fitclub.ca"),
        AdminStaff(first_name="Marcus", last_name="Chen", email="marcus.chen@fitclub.ca"),
        AdminStaff(first_name="Priya", last_name="Nair", email="priya.nair@fitclub.ca"),
    ]

    members = [
        Member(first_name="Sara", last_name="Ahmed", email="sara.ahmed@example.com",
               date_of_birth=date(2001, 4, 12), gender="Female", phone="613-555-0101"),
        Member(first_name="Liam", last_name="Tremblay", email="liam.tremblay@example.com",
               date_of_birth=date(1998, 9, 3), gender="Male", phone="613-555-0102"),
        Member(first_name="Noor", last_name="Haddad", email="noor.haddad@example.com",
               date_of_birth=date(2003, 1, 27), gender="Female", phone="613-555-0103"),
        Member(first_name="Ethan", last_name="Wong", email="ethan.wong@example.com",
               date_of_birth=date(1995, 6, 18), gender="Male", phone="613-555-0104"),
        Member(first_name="Maya", last_name="Singh", email="maya.singh@example.com",
               date_of_birth=date(2000, 11, 5), gender="Female", phone="613-555-0105"),
    ]
    sara, liam, noor, ethan, maya = members

    today = date.today()
    sara.goals += [
        FitnessGoal(goal_type="target weight", target_value=Decimal("60"), unit="kg",
                    start_date=today - timedelta(days=60), target_date=today + timedelta(days=60)),
        FitnessGoal(goal_type="body fat", target_value=Decimal("22"), unit="%",
                    start_date=today - timedelta(days=60), target_date=today + timedelta(days=120)),
    ]
    liam.goals.append(FitnessGoal(goal_type="target weight", target_value=Decimal("80"), unit="kg",
                                  start_date=today - timedelta(days=90), target_date=today + timedelta(days=30)))
    noor.goals.append(FitnessGoal(goal_type="resting heart rate", target_value=Decimal("65"), unit="bpm",
                                  start_date=today - timedelta(days=30), target_date=today + timedelta(days=90)))
    ethan.goals += [
        FitnessGoal(goal_type="target weight", target_value=Decimal("85"), unit="kg",
                    start_date=today - timedelta(days=200), target_date=today - timedelta(days=20),
                    status="achieved"),
        FitnessGoal(goal_type="body fat", target_value=Decimal("15"), unit="%",
                    start_date=today - timedelta(days=20), target_date=today + timedelta(days=150)),
    ]
    # Maya has no goals, so the dashboard can show the "no active goals" case.

    # Three metric entries per member at different dates, so the history shows a trend.
    # (weight kg, height cm, heart rate, body fat %)
    history = {
        sara: [(66.0, 165, 78, 28.5), (64.2, 165, 75, 27.1), (62.8, 165, 72, 25.9)],
        liam: [(88.5, 182, 70, 21.0), (86.1, 182, 68, 20.2), (84.0, 182, 66, 19.4)],
        noor: [(55.3, 160, 80, 24.0), (55.0, 160, 76, 23.8), (54.6, 160, 73, 23.5)],
        ethan: [(91.0, 178, 72, 22.0), (87.4, 178, 69, 19.5), (85.0, 178, 66, 17.8)],
        maya: [(70.2, 170, 82, 30.0), (69.5, 170, 80, 29.4), (68.9, 170, 79, 29.0)],
    }
    now = datetime.now().replace(microsecond=0)
    for member, rows in history.items():
        for weeks_ago, (w, h, hr, bf) in zip((8, 4, 1), rows):
            member.metrics.append(HealthMetric(
                recorded_at=now - timedelta(weeks=weeks_ago),
                weight_kg=Decimal(str(w)), height_cm=Decimal(str(h)),
                heart_rate_bpm=hr, body_fat_pct=Decimal(str(bf)),
            ))

    s.add_all(admins + members)
    s.commit()
    print(f"Seeded {len(admins)} admins, {len(members)} members, "
          f"{sum(len(m.goals) for m in members)} goals, {sum(len(m.metrics) for m in members)} metrics.")
