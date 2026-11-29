# Admin operations. Every function takes (s, user): s is the SQLAlchemy session,
# user is the logged-in AdminStaff.

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select

from app.ui import (ask, ask_date, ask_decimal, ask_int, choose, error, heading, menu,
                    ok, print_table, submenu)
from models import Invoice, InvoiceLineItem, Member, Payment


# ===== NADA: A1 Billing & Payment =====
# Spec 2.3: "Billing & Payment: Generate bills, add line items, record payments.
# Simulate status updates."  Payments are simulated (no real gateway).

SERVICE_TYPES = ["membership", "class", "pt_session", "other"]
METHODS = ["card", "cash", "e-transfer"]


@menu
def billing_menu(s, user):
    submenu(s, user, "Billing & payments  (q cancels an action)", [
        ("List all invoices", list_invoices),
        ("Create an invoice for a member", create_invoice),
        ("Add a line item to an invoice", add_line_item),
        ("View an invoice", view_invoice),
        ("Record a payment", record_payment),
        ("Void an unpaid invoice", void_invoice),
    ])


# --- totals are computed with SQL aggregates, never stored (no redundancy, 3NF) ---

def invoice_total(s, invoice_id):
    # SELECT COALESCE(SUM(quantity * unit_price), 0) FROM invoice_line_item WHERE invoice_id = ...
    return s.scalar(select(func.coalesce(func.sum(InvoiceLineItem.quantity * InvoiceLineItem.unit_price), 0))
                    .where(InvoiceLineItem.invoice_id == invoice_id))


def invoice_paid(s, invoice_id):
    return s.scalar(select(func.coalesce(func.sum(Payment.amount), 0))
                    .where(Payment.invoice_id == invoice_id))


def pick_invoice(s):
    invoice = s.get(Invoice, ask_int("Invoice ID"))
    if invoice is None:
        error("There is no invoice with that ID. Use 'List all invoices' to see the IDs.")
    return invoice


def list_invoices(s, user):
    heading("All invoices")
    invoices = s.scalars(select(Invoice).order_by(Invoice.invoice_id)).all()
    rows = []
    for inv in invoices:
        total, paid = invoice_total(s, inv.invoice_id), invoice_paid(s, inv.invoice_id)
        rows.append([inv.invoice_id, f"{inv.member.first_name} {inv.member.last_name}", inv.issue_date,
                     inv.due_date, inv.status, f"${total:.2f}", f"${paid:.2f}", f"${total - paid:.2f}"])
    print_table(["ID", "Member", "Issued", "Due", "Status", "Total", "Paid", "Balance"], rows)


def create_invoice(s, user):
    heading("Create an invoice")
    email = ask("Member's email").lower()
    member = s.scalar(select(Member).where(func.lower(Member.email) == email))
    if member is None:
        error(f"No member with email '{email}'.")
        return
    issue = date.today()
    due = ask_date(f"Due date (Enter = {issue + timedelta(days=30)})", required=False) or issue + timedelta(days=30)
    if due < issue:
        error(f"The due date ({due}) can't be before today's issue date ({issue}).")
        return

    # ORM insert. The relationships fill in member_id and admin_id.
    invoice = Invoice(member=member, admin=user, issue_date=issue, due_date=due, status="unpaid")
    s.add(invoice)
    s.commit()
    ok(f"Invoice {invoice.invoice_id} created for {member.first_name} {member.last_name} (status 'unpaid').")
    print("  Next: 'Add a line item to an invoice' to put services on it.")


def add_line_item(s, user):
    heading("Add a line item")
    invoice = pick_invoice(s)
    if invoice is None:
        return
    if invoice.status in ("paid", "void"):
        error(f"Invoice {invoice.invoice_id} is {invoice.status}; items can't be added to it.")
        return

    service = choose("Service type", [(t, t) for t in SERVICE_TYPES])
    if service is None:
        print("  Cancelled.")
        return
    description = ask("Description (e.g. Monthly membership)")
    quantity = ask_int("Quantity")
    price = ask_decimal("Unit price ($)")

    # Weak entity: the line number is only unique inside its invoice -> next number = max + 1
    next_no = s.scalar(select(func.coalesce(func.max(InvoiceLineItem.line_no), 0))
                       .where(InvoiceLineItem.invoice_id == invoice.invoice_id)) + 1
    invoice.items.append(InvoiceLineItem(line_no=next_no, service_type=service, description=description,
                                         quantity=quantity, unit_price=price))
    s.commit()  # CHECK constraints reject quantity <= 0 and a negative price
    ok(f"Added line {next_no}. New total: ${invoice_total(s, invoice.invoice_id):.2f}")


def view_invoice(s, user):
    invoice = pick_invoice(s)
    if invoice is None:
        return
    m = invoice.member
    heading(f"Invoice {invoice.invoice_id}  -  {m.first_name} {m.last_name} ({m.email})")
    print(f"  Issued {invoice.issue_date} by {invoice.admin.first_name} {invoice.admin.last_name}, "
          f"due {invoice.due_date}, status: {invoice.status.upper()}")
    print("\n  Line items:")
    # invoice.items / invoice.payments are loaded eagerly (lazy="selectin" in the model)
    print_table(["Line", "Service", "Description", "Qty", "Unit price", "Amount"],
                [[i.line_no, i.service_type, i.description, i.quantity, f"${i.unit_price:.2f}",
                  f"${i.quantity * i.unit_price:.2f}"] for i in invoice.items])
    print("\n  Payments:")
    print_table(["Paid at", "Method", "Amount"],
                [[f"{p.paid_at:%Y-%m-%d %H:%M}", p.method, f"${p.amount:.2f}"] for p in invoice.payments])
    total, paid = invoice_total(s, invoice.invoice_id), invoice_paid(s, invoice.invoice_id)
    print(f"\n  Total ${total:.2f}   Paid ${paid:.2f}   Balance ${total - paid:.2f}")


def record_payment(s, user):
    heading("Record a payment (simulated)")
    invoice = pick_invoice(s)
    if invoice is None:
        return
    if invoice.status == "void":
        error(f"Invoice {invoice.invoice_id} is void; it can't be paid.")
        return
    total, paid = invoice_total(s, invoice.invoice_id), invoice_paid(s, invoice.invoice_id)
    balance = total - paid
    if total == 0:
        error(f"Invoice {invoice.invoice_id} has no line items yet, so there is nothing to pay.")
        return
    if balance <= 0:
        error(f"Invoice {invoice.invoice_id} is already fully paid.")
        return
    print(f"  Total ${total:.2f}, paid so far ${paid:.2f}, balance ${balance:.2f}")

    amount = ask_decimal("Payment amount ($)")
    if amount > balance:
        error(f"${amount:.2f} is more than the balance (${balance:.2f}). Overpayment is not allowed.")
        return
    method = choose("Payment method", [(m, m) for m in METHODS])
    if method is None:
        print("  Cancelled.")
        return

    # Insert the payment, then update the invoice status in the same transaction
    payment = Payment(amount=amount, method=method)
    invoice.payments.append(payment)
    new_balance = balance - amount
    invoice.status = "paid" if new_balance == 0 else "partial"
    s.commit()  # amount <= 0 is rejected by the CHECK constraint (and nothing is saved)
    s.refresh(payment)  # load paid_at, which the database fills in (DEFAULT now())
    ok(f"Payment of ${amount:.2f} by {method} recorded. Balance ${new_balance:.2f}, "
       f"status is now '{invoice.status}'.")


def void_invoice(s, user):
    heading("Void an unpaid invoice")
    invoice = pick_invoice(s)
    if invoice is None:
        return
    if invoice.status != "unpaid":
        error(f"Only unpaid invoices can be voided (invoice {invoice.invoice_id} is {invoice.status}).")
        return
    invoice.status = "void"
    s.commit()
    ok(f"Invoice {invoice.invoice_id} is now void. It is kept for the records but can't be paid.")


# ===== MAHSA: A2 Class Management + Room Booking =====
# (Mahsa's imports are here, inside her own section, so the two sections never clash in Git)
from datetime import datetime

from app.ui import ask_datetime
from models import GroupClass, Room, Trainer, TrainerAvailability

# Spec 2.3: "Room Booking: Assign rooms for sessions or classes. Prevent double-booking."
#           "Class Management: Define new classes, assign trainers/rooms/time, update schedules."


@menu
def class_menu(s, user):
    submenu(s, user, "Classes & room booking  (q cancels an action)", [
        ("List all classes", list_classes),
        ("Create a class", create_class),
        ("Update a class (time / room / trainer)", update_class),
        ("Cancel a class", cancel_class),
    ])


def fmt(ts):
    return f"{ts:%Y-%m-%d %H:%M}"


def class_problem(s, trainer, room, start, end, capacity, exclude_id=None):
    """Checks every scheduling rule. Returns an error message, or None if the class is OK.
    exclude_id: when updating a class, it must not clash with itself."""
    if end <= start:
        return "The end time must be after the start time."
    if start <= datetime.now():
        return "The class must start in the future."
    if capacity > room.capacity:
        return f"Capacity {capacity} is bigger than {room.name}'s capacity ({room.capacity})."

    # Two time intervals overlap when: start < other end  AND  end > other start
    def overlapping(*conditions):
        query = select(GroupClass).where(GroupClass.status == "scheduled",
                                         GroupClass.start_time < end, GroupClass.end_time > start,
                                         *conditions)
        if exclude_id is not None:
            query = query.where(GroupClass.class_id != exclude_id)
        return s.scalar(query.limit(1))

    # Room booking: the room must not be double-booked
    clash = overlapping(GroupClass.room_id == room.room_id)
    if clash:
        return f"{room.name} is already booked for '{clash.name}' ({fmt(clash.start_time)}-{clash.end_time:%H:%M})."

    # The trainer must have an availability slot covering the whole class ...
    covered = s.scalar(select(TrainerAvailability).where(TrainerAvailability.trainer_id == trainer.trainer_id,
                                                         TrainerAvailability.start_ts <= start,
                                                         TrainerAvailability.end_ts >= end).limit(1))
    if covered is None:
        return f"{trainer.first_name} {trainer.last_name} is not available at that time (no availability slot covers it)."
    # ... and must not be teaching another class at the same time
    busy = overlapping(GroupClass.trainer_id == trainer.trainer_id)
    if busy:
        return (f"{trainer.first_name} {trainer.last_name} is already teaching '{busy.name}' "
                f"({fmt(busy.start_time)}-{busy.end_time:%H:%M}).")
    return None


def pick_trainer(s, current=None):
    trainers = s.scalars(select(Trainer).order_by(Trainer.trainer_id)).all()
    print_table(["ID", "Trainer", "Specialty"],
                [[t.trainer_id, f"{t.first_name} {t.last_name}", t.specialty] for t in trainers])
    if current is not None:
        value = ask(f"Trainer ID [{current.trainer_id}]", required=False)
        if not value:
            return current
        trainer = s.get(Trainer, int(value)) if value.isdigit() else None
    else:
        trainer = s.get(Trainer, ask_int("Trainer ID"))
    if trainer is None:
        error("There is no trainer with that ID.")
    return trainer


def pick_room(s, current=None):
    rooms = s.scalars(select(Room).order_by(Room.room_id)).all()
    print_table(["ID", "Room", "Capacity"], [[r.room_id, r.name, r.capacity] for r in rooms])
    if current is not None:
        value = ask(f"Room ID [{current.room_id}]", required=False)
        if not value:
            return current
        room = s.get(Room, int(value)) if value.isdigit() else None
    else:
        room = s.get(Room, ask_int("Room ID"))
    if room is None:
        error("There is no room with that ID.")
    return room


def list_classes(s, user):
    heading("All group classes")
    classes = s.scalars(select(GroupClass).order_by(GroupClass.start_time)).all()
    print_table(["ID", "Class", "Start", "End", "Trainer", "Room", "Enrolled", "Status"],
                [[c.class_id, c.name, fmt(c.start_time), f"{c.end_time:%H:%M}",
                  f"{c.trainer.first_name} {c.trainer.last_name}", c.room.name,
                  f"{len(c.registrations)}/{c.capacity}", c.status] for c in classes])


def create_class(s, user):
    heading("Create a class")
    name = ask("Class name")
    trainer = pick_trainer(s)
    if trainer is None:
        return
    room = pick_room(s)
    if room is None:
        return
    start = ask_datetime("Start")
    end = ask_datetime("End")
    capacity = ask_int("Capacity")
    if capacity <= 0:
        error("Capacity must be at least 1.")
        return

    problem = class_problem(s, trainer, room, start, end, capacity)
    if problem:
        error(problem)
        return

    # ORM insert. The relationships fill in trainer_id, room_id and admin_id.
    c = GroupClass(name=name, trainer=trainer, room=room, admin=user,
                   start_time=start, end_time=end, capacity=capacity, status="scheduled")
    s.add(c)
    s.commit()
    ok(f"Class '{name}' created (class ID {c.class_id}): {fmt(start)}-{end:%H:%M} in {room.name} "
       f"with {trainer.first_name} {trainer.last_name}.")


def pick_upcoming_class(s):
    c = s.get(GroupClass, ask_int("Class ID"))
    if c is None:
        error("There is no class with that ID. Use 'List all classes' to see the IDs.")
        return None
    if c.status == "cancelled":
        error(f"'{c.name}' is cancelled.")
        return None
    if c.start_time <= datetime.now():
        error(f"'{c.name}' has already started or is in the past, so it can't be changed.")
        return None
    return c


def update_class(s, user):
    heading("Update a class  (press Enter to keep the current value)")
    list_classes(s, user)
    c = pick_upcoming_class(s)
    if c is None:
        return
    trainer = pick_trainer(s, current=c.trainer)
    if trainer is None:
        return
    room = pick_room(s, current=c.room)
    if room is None:
        return
    print(f"  Current time: {fmt(c.start_time)} to {fmt(c.end_time)}")
    if ask("Change the time? (y/n)").lower() == "y":
        start = ask_datetime("New start")
        end = ask_datetime("New end")
    else:
        start, end = c.start_time, c.end_time

    # Same checks as creating a class, but the class must not clash with itself
    problem = class_problem(s, trainer, room, start, end, c.capacity, exclude_id=c.class_id)
    if problem:
        error(problem)
        return

    # ORM update: change the attributes, commit() sends the UPDATE statement
    c.trainer, c.room, c.start_time, c.end_time = trainer, room, start, end
    s.commit()
    ok(f"Class '{c.name}' updated: {fmt(start)}-{end:%H:%M} in {room.name} "
       f"with {trainer.first_name} {trainer.last_name}.")


def cancel_class(s, user):
    heading("Cancel a class")
    list_classes(s, user)
    c = pick_upcoming_class(s)
    if c is None:
        return
    # The class is kept with status 'cancelled' (not deleted), so its history stays correct
    c.status = "cancelled"
    s.commit()
    ok(f"'{c.name}' on {fmt(c.start_time)} is now cancelled ({len(c.registrations)} member(s) were registered).")
