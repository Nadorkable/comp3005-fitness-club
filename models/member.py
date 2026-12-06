from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import Base


class Member(Base):
    __tablename__ = "member"

    member_id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(50))
    last_name: Mapped[str] = mapped_column(String(50))
    email: Mapped[str] = mapped_column(String(120), unique=True)
    date_of_birth: Mapped[date]
    gender: Mapped[str | None] = mapped_column(String(20))
    phone: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    # 1:N relationships. Deleting a member also deletes their goals and metrics.
    goals: Mapped[list["FitnessGoal"]] = relationship(
        back_populates="member", cascade="all, delete-orphan"
    )
    metrics: Mapped[list["HealthMetric"]] = relationship(
        back_populates="member", cascade="all, delete-orphan"
    )
    invoices: Mapped[list["Invoice"]] = relationship(back_populates="member")

    # M:N with GroupClass through ClassRegistration (Mahsa's models/classes.py).
    # cascade + passive_deletes match the FK's ON DELETE CASCADE, so deleting a member
    # through the ORM deletes their registrations instead of trying to set member_id NULL.
    registrations: Mapped[list["ClassRegistration"]] = relationship(
        back_populates="member", cascade="all, delete-orphan", passive_deletes=True
    )

    def __repr__(self):
        return f"<Member {self.member_id} {self.first_name} {self.last_name}>"


class FitnessGoal(Base):
    __tablename__ = "fitness_goal"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'achieved', 'abandoned')", name="ck_goal_status"
        ),
        CheckConstraint("target_value > 0", name="ck_goal_target_pos"),
        CheckConstraint(
            "target_date IS NULL OR target_date >= start_date", name="ck_goal_dates"
        ),
    )

    goal_id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(
        ForeignKey("member.member_id", ondelete="CASCADE")
    )
    goal_type: Mapped[str] = mapped_column(String(50))  # e.g. "target weight", "body fat"
    target_value: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    unit: Mapped[str] = mapped_column(String(10))  # e.g. "kg", "%"
    start_date: Mapped[date] = mapped_column(server_default=func.current_date())
    target_date: Mapped[date | None]
    status: Mapped[str] = mapped_column(String(10), server_default="active")

    member: Mapped["Member"] = relationship(back_populates="goals")

    def __repr__(self):
        return f"<FitnessGoal {self.goal_id} {self.goal_type} {self.target_value}{self.unit}>"


class HealthMetric(Base):
    __tablename__ = "health_metric"
    __table_args__ = (
        CheckConstraint("weight_kg > 0", name="ck_metric_weight_pos"),
        CheckConstraint("height_cm > 0", name="ck_metric_height_pos"),
        CheckConstraint("heart_rate_bpm > 0", name="ck_metric_hr_pos"),
        CheckConstraint(
            "body_fat_pct > 0 AND body_fat_pct < 100", name="ck_metric_bodyfat_range"
        ),
        # Each value may be empty, but an entry must record at least one of them
        # (the CHECKs above let NULL through, so this one is needed too).
        CheckConstraint(
            "weight_kg IS NOT NULL OR height_cm IS NOT NULL OR "
            "heart_rate_bpm IS NOT NULL OR body_fat_pct IS NOT NULL",
            name="ck_metric_at_least_one",
        ),
        # The INDEX: "latest metric for member X" is used by the dashboard and the
        # trainer member lookup, so Postgres can jump straight to it.
        Index("idx_health_metric_member_time", "member_id", "recorded_at"),
    )

    metric_id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(
        ForeignKey("member.member_id", ondelete="CASCADE")
    )
    recorded_at: Mapped[datetime] = mapped_column(server_default=func.now())
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    height_cm: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    heart_rate_bpm: Mapped[int | None]
    body_fat_pct: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))

    member: Mapped["Member"] = relationship(back_populates="metrics")

    def __repr__(self):
        return f"<HealthMetric {self.metric_id} member={self.member_id} at {self.recorded_at}>"
