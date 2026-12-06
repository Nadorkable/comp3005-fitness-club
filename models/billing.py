from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import Base


class Invoice(Base):
    __tablename__ = "invoice"
    __table_args__ = (
        CheckConstraint(
            "status IN ('unpaid', 'partial', 'paid', 'void')", name="ck_invoice_status"
        ),
        CheckConstraint("due_date >= issue_date", name="ck_invoice_dates"),
    )

    invoice_id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.member_id"))
    admin_id: Mapped[int] = mapped_column(ForeignKey("admin_staff.admin_id"))
    issue_date: Mapped[date] = mapped_column(server_default=func.current_date())
    due_date: Mapped[date]
    status: Mapped[str] = mapped_column(String(10), server_default="unpaid")
    # No "total" column: it is computed with SUM(quantity * unit_price), so it
    # can never get out of sync with the line items (3NF, no redundancy).

    member: Mapped["Member"] = relationship(back_populates="invoices")
    admin: Mapped["AdminStaff"] = relationship(back_populates="invoices")
    # Eager loading (selectin): viewing an invoice always needs its items and
    # payments, so they are loaded together in one extra query.
    items: Mapped[list["InvoiceLineItem"]] = relationship(
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="InvoiceLineItem.line_no",
        lazy="selectin",
    )
    payments: Mapped[list["Payment"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan", lazy="selectin"
    )

    def __repr__(self):
        return f"<Invoice {self.invoice_id} member={self.member_id} {self.status}>"


class InvoiceLineItem(Base):
    # Weak entity: it only exists inside an invoice, so its primary key is
    # (invoice_id, line_no). line_no alone is the partial key.
    __tablename__ = "invoice_line_item"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_item_qty_pos"),
        CheckConstraint("line_no > 0", name="ck_item_line_no_pos"),  # lines are numbered 1, 2, 3 ...
        CheckConstraint("unit_price >= 0", name="ck_item_price_nonneg"),
        CheckConstraint(
            "service_type IN ('membership', 'class', 'pt_session', 'other')",
            name="ck_item_service_type",
        ),
    )

    invoice_id: Mapped[int] = mapped_column(
        ForeignKey("invoice.invoice_id", ondelete="CASCADE"), primary_key=True
    )
    line_no: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    service_type: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int] = mapped_column(server_default="1")
    unit_price: Mapped[Decimal] = mapped_column(Numeric(8, 2))

    invoice: Mapped["Invoice"] = relationship(back_populates="items")

    def __repr__(self):
        return f"<InvoiceLineItem {self.invoice_id}-{self.line_no} {self.description}>"


class Payment(Base):
    __tablename__ = "payment"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payment_amount_pos"),
        CheckConstraint(
            "method IN ('card', 'cash', 'e-transfer')", name="ck_payment_method"
        ),
    )

    payment_id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(
        ForeignKey("invoice.invoice_id", ondelete="CASCADE")
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    method: Mapped[str] = mapped_column(String(15))
    paid_at: Mapped[datetime] = mapped_column(server_default=func.now())

    invoice: Mapped["Invoice"] = relationship(back_populates="payments")

    def __repr__(self):
        return f"<Payment {self.payment_id} invoice={self.invoice_id} {self.amount} {self.method}>"
