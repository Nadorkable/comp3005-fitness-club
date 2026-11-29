from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import Base


class Room(Base):
    __tablename__ = "room"
    __table_args__ = (CheckConstraint("capacity > 0", name="ck_room_capacity_pos"),)

    room_id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    capacity: Mapped[int]

    classes: Mapped[list["GroupClass"]] = relationship(back_populates="room")

    def __repr__(self):
        return f"<Room {self.room_id} {self.name} cap={self.capacity}>"


class GroupClass(Base):
    __tablename__ = "group_class"
    __table_args__ = (
        CheckConstraint("end_time > start_time", name="ck_class_time_order"),
        CheckConstraint("capacity > 0", name="ck_class_capacity_pos"),
        CheckConstraint("status IN ('scheduled', 'cancelled')", name="ck_class_status"),
    )

    class_id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    trainer_id: Mapped[int] = mapped_column(ForeignKey("trainer.trainer_id"))
    room_id: Mapped[int] = mapped_column(ForeignKey("room.room_id"))
    admin_id: Mapped[int] = mapped_column(ForeignKey("admin_staff.admin_id"))
    start_time: Mapped[datetime]
    end_time: Mapped[datetime]
    capacity: Mapped[int]  # the class's own limit; must be <= the room's capacity (checked in A2)
    status: Mapped[str] = mapped_column(String(10), server_default="scheduled")

    # N:1 relationships (each class has exactly one trainer, one room and one admin)
    trainer: Mapped["Trainer"] = relationship(back_populates="classes")
    room: Mapped["Room"] = relationship(back_populates="classes")
    admin: Mapped["AdminStaff"] = relationship(back_populates="classes")
    # 1:N to the M:N table. Eager loading (selectin): listing classes always needs
    # the number of registrations, so they are loaded together in one extra query.
    registrations: Mapped[list["ClassRegistration"]] = relationship(
        back_populates="group_class", cascade="all, delete-orphan", lazy="selectin"
    )

    def __repr__(self):
        return f"<GroupClass {self.class_id} {self.name} {self.start_time} {self.status}>"


class ClassRegistration(Base):
    # Resolves the M:N relationship REGISTERS_FOR between Member and GroupClass.
    # UNIQUE(member_id, class_id): a member can register for the same class only once.
    __tablename__ = "class_registration"
    __table_args__ = (UniqueConstraint("member_id", "class_id", name="uq_member_class"),)

    registration_id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(
        ForeignKey("member.member_id", ondelete="CASCADE")
    )
    class_id: Mapped[int] = mapped_column(
        ForeignKey("group_class.class_id", ondelete="CASCADE")
    )
    registered_at: Mapped[datetime] = mapped_column(server_default=func.now())

    member: Mapped["Member"] = relationship(back_populates="registrations")
    group_class: Mapped["GroupClass"] = relationship(back_populates="registrations")

    def __repr__(self):
        return f"<ClassRegistration member={self.member_id} class={self.class_id}>"
