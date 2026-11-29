# The TRIGGER (Mahsa): a trainer's availability slots must never overlap.
# The rule lives inside the database, so it holds even if someone bypasses the app.
# Raw SQL through text() is used here because the ORM has no way to define triggers
# (the spec allows raw SQL "in limited cases where ORM support is impractical").

from sqlalchemy import text

# Two intervals overlap exactly when: new start < old end  AND  new end > old start.
# "IS DISTINCT FROM" makes an UPDATE of a slot skip comparing the slot with itself.
FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION check_availability_overlap() RETURNS TRIGGER AS $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM trainer_availability a
        WHERE a.trainer_id = NEW.trainer_id
          AND a.availability_id IS DISTINCT FROM NEW.availability_id
          AND NEW.start_ts < a.end_ts
          AND NEW.end_ts   > a.start_ts
    ) THEN
        RAISE EXCEPTION 'Availability overlaps an existing slot for this trainer';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""

DROP_SQL = "DROP TRIGGER IF EXISTS trg_availability_no_overlap ON trainer_availability;"

# BEFORE INSERT OR UPDATE: the check runs before the row is saved, for every row.
TRIGGER_SQL = """
CREATE TRIGGER trg_availability_no_overlap
BEFORE INSERT OR UPDATE ON trainer_availability
FOR EACH ROW EXECUTE FUNCTION check_availability_overlap();
"""


def create_triggers(engine):
    with engine.begin() as conn:
        conn.execute(text(FUNCTION_SQL))
        conn.execute(text(DROP_SQL))
        conn.execute(text(TRIGGER_SQL))
