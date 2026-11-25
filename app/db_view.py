# The VIEW: member_dashboard (one row per member, used by M4 Dashboard).
# A view is a saved query, so it is created with raw SQL through text(); the ORM
# has no CREATE VIEW. The rest of the app stays ORM-based.
#
# Spec 2.1 Dashboard: "Show latest health stats, active goals, past class count,
# upcoming sessions."

from sqlalchemy import inspect, text

VIEW_SQL = """
CREATE OR REPLACE VIEW member_dashboard AS
SELECT m.member_id,
       m.first_name,
       m.last_name,
       hm.weight_kg,
       hm.height_cm,
       hm.heart_rate_bpm,
       hm.body_fat_pct,
       hm.recorded_at AS last_metric_at,
       (SELECT COUNT(*) FROM fitness_goal g
         WHERE g.member_id = m.member_id AND g.status = 'active') AS active_goals,
       (SELECT COUNT(*) FROM class_registration cr
          JOIN group_class gc ON gc.class_id = cr.class_id
         WHERE cr.member_id = m.member_id
           AND gc.start_time < NOW()
           AND gc.status = 'scheduled') AS past_classes,
       (SELECT COUNT(*) FROM class_registration cr
          JOIN group_class gc ON gc.class_id = cr.class_id
         WHERE cr.member_id = m.member_id
           AND gc.start_time >= NOW()
           AND gc.status = 'scheduled') AS upcoming_classes
FROM member m
LEFT JOIN LATERAL (
    -- latest metric for this member (served by idx_health_metric_member_time)
    SELECT weight_kg, height_cm, heart_rate_bpm, body_fat_pct, recorded_at
    FROM health_metric h
    WHERE h.member_id = m.member_id
    ORDER BY recorded_at DESC
    LIMIT 1
) hm ON TRUE
"""

NEEDED_TABLES = {"member", "health_metric", "fitness_goal", "group_class", "class_registration"}


def create_view(engine):
    """Creates the view. Returns False (and skips) if Mahsa's class tables don't exist yet."""
    missing = NEEDED_TABLES - set(inspect(engine).get_table_names())
    if missing:
        print(f"  (view needs these tables first: {', '.join(sorted(missing))})")
        return False
    with engine.begin() as conn:
        conn.execute(text(VIEW_SQL))
    return True
