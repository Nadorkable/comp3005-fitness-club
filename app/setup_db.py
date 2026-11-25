# Resets the whole database: drops everything, creates every table from the ORM
# classes, adds the trigger and the view, then fills the tables with sample data.
# Run from the project root with:  python -m app.setup_db

from sqlalchemy import text

from app.db import SessionLocal, engine
from app.seed_billing import seed_billing
from app.seed_core import seed_core
from models import Base


def optional(module, name):
    # Mahsa's parts (trigger, schedule seed) and the view are filled in on later
    # branches. Until then, skip them instead of crashing.
    try:
        mod = __import__(module, fromlist=[name])
        return getattr(mod, name)
    except (ImportError, AttributeError):
        return None


create_triggers = optional("app.db_trigger", "create_triggers")  # Mahsa
create_view = optional("app.db_view", "create_view")  # Nada (dashboard-view branch)
seed_schedule = optional("app.seed_schedule", "seed_schedule")  # Mahsa


def main():
    with engine.begin() as conn:
        conn.execute(text("DROP VIEW IF EXISTS member_dashboard"))  # the view depends on the tables
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)  # the ORM creates every table from the classes
    print("Tables created:", ", ".join(sorted(Base.metadata.tables)))

    for label, step in (("trigger", create_triggers), ("view", create_view)):
        if step is None:
            print(f"Skipped the {label} (not written yet).")
        elif step(engine) is False:  # e.g. the view waits for Mahsa's class tables
            print(f"Skipped the {label} (its tables don't exist yet).")
        else:
            print(f"Created the {label}.")

    with SessionLocal() as s:
        seed_core(s)  # order matters: members and admins first (foreign keys)
        if seed_schedule:
            seed_schedule(s)
        else:
            print("Skipped the schedule seed (not written yet).")
        seed_billing(s)

    print("Database reset and seeded.")


if __name__ == "__main__":
    main()
