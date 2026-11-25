# Report sections (Nada): Mapping, Normalization, ORM

These sections go into `docs/ERD.pdf` after Mahsa's ER diagram and assumptions.
They cover the 7 tables behind Nada's operations (M1–M4, A1). Mahsa's 5 tables
(trainer, trainer_availability, room, group_class, class_registration) are added
once her models are merged. The placeholders are marked **[Mahsa's tables]**.

All table and column names below come from the running database (checked with
SQLAlchemy's `inspect()`), so they match the code exactly.

---

## 1. ER → Relational Mapping

### 1.1 Rules we followed

| ER construct | How it became tables | Where we used it |
|---|---|---|
| Strong entity | One table. Each simple attribute becomes a column. The key attribute becomes the primary key. | member, fitness_goal, health_metric, admin_staff, invoice, payment |
| Weak entity + identifying relationship | One table. Its primary key = the owner's primary key + the partial key. The owner's key is also a foreign key with `ON DELETE CASCADE`, since a weak entity can't exist without its owner. | invoice_line_item (owner: invoice, partial key: line_no) |
| 1:N relationship | No extra table. The "1" side's primary key goes into the "N" side's table as a foreign key. | sets, records, billed to, issues, pays |
| Total participation on the N side | That foreign key is declared `NOT NULL`. | every FK in our tables |
| M:N relationship | A separate table holding both foreign keys (plus the relationship's own attributes). | class_registration **[Mahsa's tables]** |
| Derived attribute | Not stored. It's computed by a query when needed. | invoice total (`SUM(quantity × unit_price)`) |

### 1.2 Table by table

| Table | Comes from | Primary key | Foreign keys | Other constraints |
|---|---|---|---|---|
| **member** | entity MEMBER | member_id | none | email UNIQUE, NOT NULL; created_at DEFAULT now() |
| **fitness_goal** | entity FITNESS_GOAL + 1:N *sets* (Member → Goal) | goal_id | member_id → member, NOT NULL, ON DELETE CASCADE | status IN ('active','achieved','abandoned'); target_value > 0; target_date ≥ start_date |
| **health_metric** | entity HEALTH_METRIC + 1:N *records* (Member → Metric) | metric_id | member_id → member, NOT NULL, ON DELETE CASCADE | weight, height, heart rate > 0; 0 < body fat < 100; recorded_at DEFAULT now(); **INDEX** (member_id, recorded_at) |
| **admin_staff** | entity ADMIN | admin_id | none | email UNIQUE |
| **invoice** | entity INVOICE + 1:N *billed to* (Member → Invoice) + 1:N *issues* (Admin → Invoice) | invoice_id | member_id → member, NOT NULL; admin_id → admin_staff, NOT NULL | status IN ('unpaid','partial','paid','void'); due_date ≥ issue_date. The derived total is **not** stored. |
| **invoice_line_item** | **weak** entity INVOICE_ITEM + identifying relationship *contains* | **(invoice_id, line_no)** | invoice_id → invoice, NOT NULL, ON DELETE CASCADE | quantity > 0; unit_price ≥ 0; service_type IN ('membership','class','pt_session','other') |
| **payment** | entity PAYMENT + 1:N *pays* (Invoice → Payment) | payment_id | invoice_id → invoice, NOT NULL, ON DELETE CASCADE | amount > 0; method IN ('card','cash','e-transfer'); paid_at DEFAULT now() |
| trainer, trainer_availability, room, group_class | **[Mahsa's tables]** | | | |
| class_registration | M:N *registers for* (Member ↔ GroupClass) | **[Mahsa's tables]** | | |

### 1.3 Design decisions worth explaining

- **The weak entity.** An invoice line ("2 × personal training session at $45") only means something inside its invoice. Line 1 exists on every invoice. So `line_no` is only a *partial* key, and the real key is `(invoice_id, line_no)`. Deleting an invoice deletes its lines (`ON DELETE CASCADE`). The app picks the next number with `MAX(line_no) + 1` within that invoice.
- **Health history is insert-only.** Each measurement is a new `health_metric` row with its own timestamp. Old rows are never updated, which is what the spec means by "do not overwrite". The index on `(member_id, recorded_at)` serves the two queries that read this table: "this member's history, newest first" and "this member's latest metric".
- **The invoice total is derived.** It's always computed as `SUM(quantity × unit_price)` over the invoice's lines, and the amount paid as `SUM(amount)` over its payments. Storing either one would duplicate information (see 2.2).
- **Delete behaviour.** Goals, metrics, line items and payments are owned by their parent, so they cascade. Invoices do **not** cascade from member or admin_staff: financial records must not disappear when a person is removed, so the database refuses that delete instead.

---

## 2. Normalization

### 2.1 Functional dependencies and normal form

Notation: `X → Y` means "X determines Y". All tables have atomic columns (no lists, no repeating groups), so all are in **1NF**.

| Table | Functional dependencies | Candidate keys | Highest NF |
|---|---|---|---|
| member | member_id → first_name, last_name, email, date_of_birth, gender, phone, created_at<br>email → member_id | member_id, email | BCNF |
| fitness_goal | goal_id → member_id, goal_type, target_value, unit, start_date, target_date, status | goal_id | BCNF |
| health_metric | metric_id → member_id, recorded_at, weight_kg, height_cm, heart_rate_bpm, body_fat_pct | metric_id | BCNF |
| admin_staff | admin_id → first_name, last_name, email<br>email → admin_id | admin_id, email | BCNF |
| invoice | invoice_id → member_id, admin_id, issue_date, due_date, status | invoice_id | BCNF |
| invoice_line_item | (invoice_id, line_no) → service_type, description, quantity, unit_price | (invoice_id, line_no) | BCNF |
| payment | payment_id → invoice_id, amount, method, paid_at | payment_id | BCNF |

**2NF (no partial dependencies).** Only `invoice_line_item` has a composite key. None of its non-key columns depends on just `invoice_id` or just `line_no`: two lines on the same invoice have different descriptions, quantities and prices. Information that *does* depend on the invoice alone (member, admin, dates, status) lives in `invoice`, not repeated on every line. Every other table has a single-column key, so a partial dependency is impossible there.

**3NF (no transitive dependencies).** In every table, the only determinants are candidate keys (the primary key, and `email` in member/admin_staff). No non-key column determines another non-key column. For example, the member's name is not copied into `invoice`; it's reached through `member_id`. Since every determinant is a candidate key, the tables are actually in **BCNF**, which is stronger than the required 3NF.

### 2.2 Redundancy we deliberately avoided

- **No stored invoice total or balance.** If `invoice` had a `total` column, then `total` would depend on the line items, not on `invoice_id` alone. Adding a line without updating the total would leave the data inconsistent (an update anomaly). Computing it with `SUM()` makes that impossible.
- **No stored line amount.** `quantity × unit_price` is derived, so it isn't a column.
- **No copied member details** in invoices, goals or metrics. Only the `member_id` foreign key is stored.

### 2.3 Assumptions behind the dependencies

- `goal_type` is free text, so it does **not** determine `unit`. A member can set "target weight" in kg or in lb, so the unit is a property of each goal. If goal types were a fixed list with a fixed unit each, `goal_type → unit` would be transitive, and we would move it into its own lookup table.
- `invoice.status` stores the state of the bill (including `void`, which can't be derived from the payments). It's only changed by the app inside the same transaction that inserts a payment, so it always agrees with the payments.
- `(member_id, recorded_at)` would also identify a health metric in practice, but it isn't declared UNIQUE. Two readings logged in the same second are allowed, so `metric_id` is the key.

**[Mahsa's tables]:** trainer, trainer_availability, room, group_class, class_registration go here, in the same format.

---

## 3. ORM: How SQLAlchemy Was Used (bonus section)

We built the whole application with **SQLAlchemy 2.0**, Python's ORM, connected to PostgreSQL through the `psycopg2` driver. Every table is defined as a Python class in `models/`, using SQLAlchemy's declarative mapping (`Mapped[...]` type hints with `mapped_column()`). Primary keys, foreign keys, `UNIQUE`, `NOT NULL`, `CHECK` constraints, defaults and the index are all declared on those classes. Running `python -m app.setup_db` calls `Base.metadata.create_all(engine)`, which generates and runs the `CREATE TABLE` statements from the classes. **That replaces DDL.sql.** The seed files (`app/seed_core.py`, `app/seed_billing.py`, Mahsa's `app/seed_schedule.py`) build Python objects and save them with `session.add_all()` / `session.commit()`. **That replaces DML.sql.**

Every operation in the app reads and writes through the ORM session. Inserts are `s.add(obj)`. Updates change attributes on a loaded object, and `s.commit()` sends the `UPDATE`. Lookups use `s.get(Model, id)` or `select(Model).where(...)`. Aggregates such as invoice totals use `func.sum()` inside `select()`. Relationships are mapped with `relationship()` and `back_populates`, so related rows are reached as Python attributes (`member.goals`, `invoice.items`, `invoice.payments`). `cascade="all, delete-orphan"` makes children follow their parent, matching the `ON DELETE CASCADE` foreign keys. Raw SQL appears in only two places, where the ORM has no equivalent: the **view** (`member_dashboard`) and the **trigger** (`trg_availability_no_overlap`). Both are created with `text()` in `setup_db`. The spec allows this ("Direct SQL queries may be used in limited cases where ORM support is impractical").

### 3.1 Mapped entities

| Class (file) | Table | Relationships |
|---|---|---|
| `Member` (models/member.py) | member | goals, metrics (1:N, cascade); invoices (1:N); registrations (1:N, Mahsa) |
| `FitnessGoal` (models/member.py) | fitness_goal | member (N:1) |
| `HealthMetric` (models/member.py) | health_metric | member (N:1) |
| `AdminStaff` (models/admin.py) | admin_staff | invoices (1:N); classes (1:N, Mahsa) |
| `Invoice` (models/billing.py) | invoice | member, admin (N:1); items, payments (1:N, cascade, **eager**) |
| `InvoiceLineItem` (models/billing.py) | invoice_line_item | invoice (N:1); **composite primary key** |
| `Payment` (models/billing.py) | payment | invoice (N:1) |
| `Trainer`, `TrainerAvailability`, `Room`, `GroupClass`, `ClassRegistration` | **[Mahsa's tables]** | |

### 3.2 Code samples

**An entity with a 1:N relationship, a constraint and the index** (`models/member.py`):
```python
class HealthMetric(Base):
    __tablename__ = "health_metric"
    __table_args__ = (
        CheckConstraint("weight_kg > 0", name="ck_metric_weight_pos"),
        Index("idx_health_metric_member_time", "member_id", "recorded_at"),
    )
    metric_id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.member_id", ondelete="CASCADE"))
    recorded_at: Mapped[datetime] = mapped_column(server_default=func.now())
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    member: Mapped["Member"] = relationship(back_populates="metrics")
```

**The weak entity: a composite primary key** (`models/billing.py`):
```python
class InvoiceLineItem(Base):
    __tablename__ = "invoice_line_item"
    invoice_id: Mapped[int] = mapped_column(
        ForeignKey("invoice.invoice_id", ondelete="CASCADE"), primary_key=True)
    line_no: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
```

**Eager loading.** Viewing an invoice always needs its lines and payments, so they're loaded together (`lazy="selectin"` runs one extra `SELECT … WHERE invoice_id IN (…)` instead of one query per row). Other relationships keep the default lazy loading, so they're only queried when they're used:
```python
items: Mapped[list["InvoiceLineItem"]] = relationship(
    back_populates="invoice", cascade="all, delete-orphan",
    order_by="InvoiceLineItem.line_no", lazy="selectin")
```

**Operations through the ORM** (`app/member_ops.py`, `app/admin_ops.py`):
```python
# M1 insert
s.add(Member(first_name=..., last_name=..., email=email, date_of_birth=dob))
s.commit()

# M2 update: change the attribute, commit() sends the UPDATE
m = s.get(Member, user.member_id)
m.phone = phone
s.commit()

# M2 insert through a relationship (member_id is filled in automatically)
m.goals.append(FitnessGoal(goal_type=..., target_value=..., unit=...))

# M3 query: newest first, uses the index
select(HealthMetric).where(HealthMetric.member_id == user.member_id) \
                    .order_by(HealthMetric.recorded_at.desc())

# A1 derived total: SUM(quantity * unit_price), never stored
select(func.coalesce(func.sum(InvoiceLineItem.quantity * InvoiceLineItem.unit_price), 0)) \
    .where(InvoiceLineItem.invoice_id == invoice_id)
```

**Schema creation and seeding** (`app/setup_db.py`):
```python
Base.metadata.drop_all(engine)
Base.metadata.create_all(engine)   # CREATE TABLE ... from the classes (replaces DDL.sql)
create_triggers(engine)            # raw SQL via text(): no ORM equivalent
create_view(engine)                # raw SQL via text(): no ORM equivalent
with SessionLocal() as s:
    seed_core(s); seed_schedule(s); seed_billing(s)   # ORM objects (replaces DML.sql)
```

### 3.3 Error handling and transactions

Every menu action runs inside `run_safely()` (`app/ui.py`). If PostgreSQL rejects a statement, for example a `CHECK` or `UNIQUE` violation, SQLAlchemy raises an exception. The app calls `session.rollback()` and shows the database's message, so nothing half-done is saved and the app never crashes. After each action the transaction is committed, so the app never holds locks while waiting at a menu.
