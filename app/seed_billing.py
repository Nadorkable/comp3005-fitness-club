# Sample invoices, line items and payments.
# Looks people up by email so it does not depend on the generated IDs.

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from models import AdminStaff, Invoice, InvoiceLineItem, Member, Payment


def seed_billing(s):
    # Load everyone up front (before building any invoice objects)
    members = {m.email: m for m in s.scalars(select(Member))}
    admins = {a.email: a for a in s.scalars(select(AdminStaff))}

    def member(email):
        return members[email]

    def admin(email):
        return admins[email]

    def item(line_no, service_type, description, quantity, price):
        return InvoiceLineItem(line_no=line_no, service_type=service_type, description=description,
                               quantity=quantity, unit_price=Decimal(price))

    today = date.today()
    olivia = admin("olivia.grant@fitclub.ca")
    marcus = admin("marcus.chen@fitclub.ca")

    # 1) Paid in full: total 95.00, paid in two payments (60.00 + 35.00)
    paid = Invoice(member=member("sara.ahmed@example.com"), admin=olivia, status="paid",
                   issue_date=today - timedelta(days=40), due_date=today - timedelta(days=10))
    paid.items += [item(1, "membership", "Monthly membership (October)", 1, "60.00"),
                   item(2, "class", "Yoga class drop-in", 1, "35.00")]
    paid.payments += [Payment(amount=Decimal("60.00"), method="cash"),
                      Payment(amount=Decimal("35.00"), method="card")]

    # 2) Partly paid: total 150.00, one payment of 50.00 -> balance 100.00
    partial = Invoice(member=member("liam.tremblay@example.com"), admin=olivia, status="partial",
                      issue_date=today - timedelta(days=15), due_date=today + timedelta(days=15))
    partial.items += [item(1, "membership", "Monthly membership (November)", 1, "60.00"),
                      item(2, "pt_session", "Personal training session", 2, "45.00")]
    partial.payments.append(Payment(amount=Decimal("50.00"), method="e-transfer"))

    # 3) Unpaid: total 120.00
    unpaid1 = Invoice(member=member("noor.haddad@example.com"), admin=marcus, status="unpaid",
                      issue_date=today - timedelta(days=5), due_date=today + timedelta(days=25))
    unpaid1.items += [item(1, "membership", "Monthly membership (November)", 1, "60.00"),
                      item(2, "class", "Spin class pack", 2, "20.00"),
                      item(3, "other", "Locker rental", 1, "20.00")]

    # 4) Unpaid: total 105.00
    unpaid2 = Invoice(member=member("ethan.wong@example.com"), admin=marcus, status="unpaid",
                      issue_date=today, due_date=today + timedelta(days=30))
    unpaid2.items += [item(1, "membership", "Monthly membership (December)", 1, "60.00"),
                      item(2, "pt_session", "Personal training session", 1, "45.00")]

    invoices = [paid, partial, unpaid1, unpaid2]
    s.add_all(invoices)
    s.commit()
    print(f"Seeded {len(invoices)} invoices, {sum(len(i.items) for i in invoices)} line items, "
          f"{sum(len(i.payments) for i in invoices)} payments.")
