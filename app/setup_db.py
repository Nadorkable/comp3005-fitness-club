# Resets the whole database: drops everything, creates every table from the ORM
# classes, adds the trigger and the view, then fills the tables with sample data.
# Run from the project root with:  python -m app.setup_db
# WARNING: this deletes all existing data in the fitness_club database.

from sqlalchemy import text

from app.db import SessionLocal, engine
from app.db_trigger import create_triggers
from app.db_view import create_view
from app.seed_billing import seed_billing
from app.seed_core import seed_core
from app.seed_schedule import seed_schedule
from models import Base


def main():
    with engine.begin() as conn:
        conn.execute(text("DROP VIEW IF EXISTS member_dashboard"))  # raw SQL: the view depends on the tables
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)  # the ORM creates every table from the classes
    print("Tables created:", ", ".join(sorted(Base.metadata.tables)))

    create_triggers(engine)  # raw SQL: the ORM can't define triggers
    print("Created the trigger.")
    create_view(engine)      # raw SQL: the ORM can't define views
    print("Created the view.")

    with SessionLocal() as s:
        seed_core(s)       # order matters: members and admins first (foreign keys)
        seed_schedule(s)
        seed_billing(s)

    print("Database reset and seeded.")


if __name__ == "__main__":
    main()
