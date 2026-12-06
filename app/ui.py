# Small input/output helpers shared by every menu (Nada + Mahsa).

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy.exc import DBAPIError, SQLAlchemyError


class Cancel(Exception):
    """Raised when the user types 'q' at a prompt, to back out of an action."""


def ask(prompt, required=True, max_len=None):
    """max_len matches the column's VARCHAR size, so too-long text gets a clear message."""
    while True:
        value = input(f"{prompt}: ").strip()
        if value.lower() == "q":
            raise Cancel()
        if max_len is not None and len(value) > max_len:
            print(f"  That's too long (at most {max_len} characters).")
            continue
        if value or not required:
            return value
        print("  This field is required (or type q to cancel).")


def is_number(text):
    # Only plain ASCII digits: str.isdigit() also accepts characters like "²" that int() can't read
    return text.isascii() and text.isdigit()


def ask_int(prompt):
    while True:
        value = ask(prompt)
        if is_number(value):
            return int(value)
        print("  Please enter a whole number.")


def ask_decimal(prompt, required=True, places=None):
    """Reads a number like 62.5. places = the most decimal places allowed (2 for money,
    0 for whole numbers), so nothing is silently rounded when PostgreSQL stores it.
    Range checks (e.g. > 0) are left to the database CHECK constraints."""
    while True:
        value = ask(prompt, required)
        if not value:
            return None
        try:
            number = Decimal(value)
        except InvalidOperation:
            number = None
        if number is None or not number.is_finite():  # rejects text, "nan" and "inf"
            print("  Please enter a number, e.g. 62.5")
            continue
        if places is not None and number.normalize().as_tuple().exponent < -places:
            print("  Please enter a whole number." if places == 0
                  else f"  Use at most {places} decimal place{'s' if places > 1 else ''}, e.g. {Decimal(1).scaleb(-places)}")
            continue
        return number


def ask_date(prompt, required=True):
    while True:
        value = ask(f"{prompt} (YYYY-MM-DD)", required)
        if not value:
            return None
        try:
            return date.fromisoformat(value)
        except ValueError:
            print("  Invalid date. Use the format YYYY-MM-DD, e.g. 2026-12-01.")


def ask_datetime(prompt):
    while True:
        value = ask(f"{prompt} (YYYY-MM-DD HH:MM)")
        try:
            return datetime.strptime(value, "%Y-%m-%d %H:%M")
        except ValueError:
            print("  Invalid date/time. Use the format YYYY-MM-DD HH:MM, e.g. 2026-12-01 14:30.")


def heading(text):
    print()
    print("=" * 60)
    print(f" {text}")
    print("=" * 60)


def ok(text):
    print(f"  [OK] {text}")


def error(text):
    print(f"  [ERROR] {text}")


def print_table(headers, rows):
    """Prints rows (lists/tuples) as a simple aligned table."""
    if not rows:
        print("  (nothing to show)")
        return
    rows = [["" if v is None else str(v) for v in r] for r in rows]
    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)]
    print("  " + "  ".join(h.ljust(w) for h, w in zip(headers, widths)))
    print("  " + "  ".join("-" * w for w in widths))
    for r in rows:
        print("  " + "  ".join(v.ljust(w) for v, w in zip(r, widths)))


def run_safely(s, action, *args):
    """Runs one action. On a cancel or any error it rolls back the transaction and
    explains what happened, then returns to the menu."""
    try:
        action(s, *args)
        s.commit()  # also ends read-only transactions (never sit "idle in transaction")
    except Cancel:
        s.rollback()
        print("  Cancelled.")
    except (SQLAlchemyError, DBAPIError) as e:
        s.rollback()
        detail = str(getattr(e, "orig", e)).splitlines()[0]
        error(f"Database rejected the action: {detail}")
    except Exception as e:  # anything unexpected: undo and stay in the app
        s.rollback()
        error(f"Something went wrong ({type(e).__name__}: {e}). Nothing was saved.")
    if not getattr(action, "is_menu", False):  # sub-menus don't need a pause after them
        input("\nPress Enter to continue...")


def menu(func):
    """Decorator for functions that open a sub-menu (no 'Press Enter' after leaving it)."""
    func.is_menu = True
    return func


def submenu(s, user, title, options):
    """A sub-menu that stays open until 0. options: list of (label, function(s, user))."""
    while True:
        action = choose(title, options)
        if action is None:
            return
        run_safely(s, action, user)


def choose(title, options):
    """options: list of (label, value). Shows a numbered menu, returns the value or None for 0."""
    heading(title)
    for i, (label, _) in enumerate(options, start=1):
        print(f"  {i}) {label}")
    print("  0) Back / Log out")
    while True:
        pick = input("Choose: ").strip()
        if pick == "0":
            return None
        if is_number(pick) and 1 <= int(pick) <= len(options):
            return options[int(pick) - 1][1]
        print("  Not a valid option.")
