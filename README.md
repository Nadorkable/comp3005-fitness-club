# Health and Fitness Club Management System

COMP 3005 Final Project (Fall 2026): a command-line app for a fitness club, with PostgreSQL and SQLAlchemy (ORM).

**Team:** Nada Thabet (101244661) · Mahsa Shahabi (101359621)

## Demo video

- **Carleton MediaSpace (recommended, higher quality):** https://mediaspace.carleton.ca/media/COMP+3005+Final+Project+%E2%80%93+Group+20+%E2%80%93+Health++Fitness+Club+Management+System/1_nq6e0fwv
- **YouTube (backup, unlisted; YouTube compresses the video, so the text is less sharp):** https://youtu.be/XO102DkVbo4

Both links open without signing in.

**GitHub repository:** https://github.com/Nadorkable/comp3005-fitness-club

## What it does

Members, trainers and admins log in with their email and each see only their own menu.

| Role    | Operations |
|---------|------------|
| Member  | M1 Registration · M2 Profile Management · M3 Health History · M4 Dashboard · M5 Group Class Registration |
| Trainer | T1 Set Availability · T2 Schedule View · T3 Member Lookup |
| Admin   | A1 Billing & Payment · A2 Class Management · A3 Room Booking |

11 operations in total (the minimum for a team of two is 10). Trainers can only look up members who are registered in their own classes, and nobody but the member can change a member's data.

The database also has a **view** (`member_dashboard`), a **trigger** (`trg_availability_no_overlap`) and an **index** (`idx_health_metric_member_time`).

## Requirements

- Python 3.10 or newer
- PostgreSQL

## Setup

1. Clone the repository and open a terminal in the project folder.
2. Create and activate a virtual environment, then install the packages:
   ```
   python -m venv venv
   venv\Scripts\activate          (Windows)
   source venv/bin/activate       (macOS / Linux)
   pip install -r requirements.txt
   ```
3. Create an empty database called `fitness_club` (in pgAdmin, or with `CREATE DATABASE fitness_club;` in psql).
4. Copy `.env.example` to a new file called `.env` and put your PostgreSQL password in it:
   ```
   DATABASE_URL=postgresql+psycopg2://postgres:YOUR_PASSWORD@localhost:5432/fitness_club
   ```
   `.env` is in `.gitignore`, so your password is never pushed to GitHub.
5. Create the tables, the view and the trigger, and load the sample data:
   ```
   python -m app.setup_db
   ```
   **Warning:** this deletes and recreates every table in `fitness_club`, so any data you added is lost. That also makes it a quick way to start fresh at any time.

There is no `DDL.sql` or `DML.sql`: the ORM creates the tables from the classes in `models/`, and the sample data is inserted as Python objects (`app/seed_*.py`).

## How to run

```
python -m app.main
```

Choose a role on the start screen and log in with one of the sample emails below. Type `q` at any prompt to cancel an action, and `0` to go back or log out.

## Sample logins

| Role    | Email | Good for |
|---------|-------|----------|
| Member  | `sara.ahmed@example.com` | Full dashboard: goals, metrics, past and upcoming classes |
| Member  | `maya.singh@example.com` | No goals and no classes (empty cases) |
| Trainer | `alex.morgan@fitclub.ca` | Upcoming classes, availability slots, and member lookup (Sara and Noor are in his classes) |
| Trainer | `daniel.kim@fitclub.ca` | Availability but no classes (and no clients to look up) |
| Admin   | `olivia.grant@fitclub.ca` | Invoices and payments, class management and room booking |

A new member can also be created from the start screen (option 4).

## Project structure

```
app/       menus and operations (main.py, member_ops.py, trainer_ops.py, admin_ops.py),
           database setup (db.py, setup_db.py, db_view.py, db_trigger.py) and sample data (seed_*.py)
models/    the SQLAlchemy ORM classes, one file per group of tables
docs/      ERD.pdf (ER diagram, mapping and normalization) and the report
```

In the submitted ZIP every document is a PDF: `docs/` has `ERD.pdf` (the full report: ER diagram, mapping and normalization), `ER_Diagram.pdf` (the ER diagram on its own page) and `report/COMP3005_Final_Report.pdf` (the same report under its own name). `ERD.pdf` and `COMP3005_Final_Report.pdf` are also copied to the top folder so they are easy to find. (The GitHub repository also keeps the editable sources: the report `.docx` and `ERD.drawio`.)
