from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import Base


class AdminStaff(Base):
    __tablename__ = "admin_staff"

    admin_id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(50))
    last_name: Mapped[str] = mapped_column(String(50))
    email: Mapped[str] = mapped_column(String(120), unique=True)

    invoices: Mapped[list["Invoice"]] = relationship(back_populates="admin")

    # 1:N: the classes this admin scheduled (Mahsa's models/classes.py)
    classes: Mapped[list["GroupClass"]] = relationship(back_populates="admin")

    def __repr__(self):
        return f"<AdminStaff {self.admin_id} {self.first_name} {self.last_name}>"
