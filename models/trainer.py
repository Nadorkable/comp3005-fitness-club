from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import Base


class Trainer(Base):
    __tablename__ = "trainer"

    trainer_id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(50))
    last_name: Mapped[str] = mapped_column(String(50))
    email: Mapped[str] = mapped_column(String(120), unique=True)
    specialty: Mapped[str] = mapped_column(String(50))  # e.g. "Yoga", "Strength training"

    # 1:N relationships. Deleting a trainer also deletes their availability slots.
    availability: Mapped[list["TrainerAvailability"]] = relationship(
        back_populates="trainer",
        cascade="all, delete-orphan",
        order_by="TrainerAvailability.start_ts",
    )
    classes: Mapped[list["GroupClass"]] = relationship(back_populates="trainer")

    def __repr__(self):
        return f"<Trainer {self.trainer_id} {self.first_name} {self.last_name}>"


class TrainerAvailability(Base):
    # One-off time interval in which the trainer can teach (not a weekly recurring slot).
    # Overlapping slots for the same trainer are blocked by the TRIGGER in app/db_trigger.py.
    __tablename__ = "trainer_availability"
    __table_args__ = (CheckConstraint("end_ts > start_ts", name="ck_avail_order"),)

    availability_id: Mapped[int] = mapped_column(primary_key=True)
    trainer_id: Mapped[int] = mapped_column(
        ForeignKey("trainer.trainer_id", ondelete="CASCADE")
    )
    start_ts: Mapped[datetime]
    end_ts: Mapped[datetime]

    trainer: Mapped["Trainer"] = relationship(back_populates="availability")

    def __repr__(self):
        return f"<TrainerAvailability {self.availability_id} trainer={self.trainer_id} {self.start_ts}-{self.end_ts}>"
