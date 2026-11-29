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
