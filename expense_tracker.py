"""
Simple CLI expense tracker.

Program flow
------------
1. On startup, load saved expenses from a JSON file (if one exists).
2. Show a numbered menu and wait for a choice.
3. Validate the choice, then run the matching action.
4. Repeat until the user chooses Exit.
5. On exit, save the current expenses back to the JSON file.

Run:
    python expense_tracker.py
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

# Expenses are stored next to this script so the app can be moved as one folder.
DATA_FILE = Path(__file__).with_name("expenses.json")

# Fixed categories keep reports consistent and make invalid input easy to reject.
CATEGORIES = ("Food", "Transport", "Housing", "Health", "Entertainment", "Other")


def load_expenses():
    """Read the saved expense list. A missing or broken file starts a fresh list."""
    if not DATA_FILE.exists():
        return []

    try:
        with DATA_FILE.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        print("Could not read the saved file. Starting with an empty list.")
        return []

    if not isinstance(data, list):
        print("Saved file has an unexpected shape. Starting with an empty list.")
        return []

    # Drop records that are missing fields or have values this program cannot use.
    expenses = []
    for item in data:
        expense = coerce_expense(item)
        if expense is not None:
            expenses.append(expense)
    return expenses


def coerce_expense(item):
    """Turn one saved record into a clean expense, or return None if it is unusable."""
    if not isinstance(item, dict):
        return None
    try:
        expense = {
            "id": int(item["id"]),
            "date": datetime.strptime(str(item["date"]), "%Y-%m-%d").strftime("%Y-%m-%d"),
            "category": str(item["category"]),
            "amount": round(float(item["amount"]), 2),
            "note": str(item["note"]).strip(),
        }
    except (KeyError, TypeError, ValueError):
        return None

    if expense["id"] < 1 or expense["amount"] <= 0 or not expense["note"]:
        return None
    if expense["category"] not in CATEGORIES:
        return None
    return expense


def save_expenses(expenses):
    """Write the full list to disk. Called after every change and on exit."""
    try:
        with DATA_FILE.open("w", encoding="utf-8") as handle:
            json.dump(expenses, handle, indent=2)
    except OSError as error:
        print(f"Could not save expenses: {error}")


def next_id(expenses):
    """Return an id one higher than the current maximum, or 1 for an empty list."""
    if not expenses:
        return 1
    return max(item["id"] for item in expenses) + 1


def read_menu_choice(prompt, valid_choices):
    """
    Ask for a menu number until the user enters one of the allowed choices.

    Blank input is rejected so a stray Enter does not select an action.
    """
    allowed = {str(choice) for choice in valid_choices}
    while True:
        raw = input(prompt).strip()
        if raw in allowed:
            return int(raw)
        print(f"Please enter one of: {', '.join(str(choice) for choice in valid_choices)}")


def read_non_empty(prompt, max_length):
    """Ask for text that is not blank and not longer than max_length."""
    while True:
        value = input(prompt).strip()
        if not value:
            print("This field cannot be empty.")
            continue
        if len(value) > max_length:
            print(f"Please keep this to {max_length} characters or fewer.")
            continue
        return value


# Digits, an optional dot, and at most two decimal places. No letters or signs.
AMOUNT_PATTERN = re.compile(r"^(?:0|[1-9]\d*)(?:\.\d{1,2})?$")
MAX_AMOUNT = 1_000_000


def read_amount():
    """Ask for a positive amount with at most two decimal places."""
    while True:
        raw = input("Amount: ").strip().replace(",", "")
        if not AMOUNT_PATTERN.match(raw):
            print("Enter a positive amount with at most two decimal places, for example 12.50.")
            continue

        amount = float(raw)
        if amount <= 0:
            print("Amount must be greater than zero.")
            continue
        if amount > MAX_AMOUNT:
            print(f"Amount must be {format_money(MAX_AMOUNT)} or less.")
            continue
        return amount


def read_date():
    """Ask for YYYY-MM-DD. Pressing Enter uses today's date."""
    while True:
        raw = input("Date (YYYY-MM-DD, Enter for today): ").strip()
        if not raw:
            return datetime.now().strftime("%Y-%m-%d")
        try:
            parsed = datetime.strptime(raw, "%Y-%m-%d")
        except ValueError:
            print("Use the format YYYY-MM-DD, for example 2026-12-24.")
            continue
        if parsed.date() > datetime.now().date():
            print("Date cannot be in the future.")
            continue
        return parsed.strftime("%Y-%m-%d")


def read_category():
    """Show the category list and accept only one of those numbers."""
    print("Categories:")
    for index, name in enumerate(CATEGORIES, start=1):
        print(f"  {index}. {name}")
    choice = read_menu_choice("Category number: ", range(1, len(CATEGORIES) + 1))
    return CATEGORIES[choice - 1]


def add_expense(expenses):
    """Collect a validated expense, append it, and save."""
    print("\n--- Add expense ---")
    expense = {
        "id": next_id(expenses),
        "date": read_date(),
        "category": read_category(),
        "amount": read_amount(),
        "note": read_non_empty("Note: ", 80),
    }
    expenses.append(expense)
    save_expenses(expenses)
    print(f"Saved expense #{expense['id']}: {format_money(expense['amount'])} on {expense['date']}.")


def format_money(amount):
    """Format a number as currency with two decimal places."""
    return f"${amount:,.2f}"


def print_table(expenses):
    """Print a simple aligned table. Used by the list and filter screens."""
    if not expenses:
        print("No expenses to show.")
        return

    print(f"{'ID':>4}  {'Date':<12} {'Category':<15} {'Amount':>12}  Note")
    print("-" * 72)
    for item in expenses:
        print(
            f"{item['id']:>4}  {item['date']:<12} {item['category']:<15} "
            f"{format_money(item['amount']):>12}  {item['note']}"
        )
    total = sum(item["amount"] for item in expenses)
    print("-" * 72)
    print(f"Total: {format_money(total)} across {len(expenses)} expense(s)")


def list_expenses(expenses):
    """Show every expense, newest date first."""
    print("\n--- All expenses ---")
    ordered = sorted(expenses, key=lambda item: (item["date"], item["id"]), reverse=True)
    print_table(ordered)


def filter_by_category(expenses):
    """Show only the expenses in one chosen category."""
    print("\n--- Filter by category ---")
    category = read_category()
    matches = [item for item in expenses if item["category"] == category]
    print(f"\n{category}")
    print_table(matches)


def monthly_summary(expenses):
    """Group spending by month and, inside each month, by category."""
    print("\n--- Monthly summary ---")
    if not expenses:
        print("No expenses to summarize.")
        return

    # Build month -> category -> total without importing extra libraries.
    totals = {}
    for item in expenses:
        month = item["date"][:7]
        totals.setdefault(month, {})
        totals[month][item["category"]] = totals[month].get(item["category"], 0) + item["amount"]

    for month in sorted(totals):
        print(f"\n{month}")
        month_total = 0
        for category in CATEGORIES:
            amount = totals[month].get(category, 0)
            if amount:
                print(f"  {category:<15} {format_money(amount):>12}")
                month_total += amount
        print(f"  {'Month total':<15} {format_money(month_total):>12}")


def find_expense(expenses, expense_id):
    """Return the expense with this id, or None if it is not in the list."""
    for item in expenses:
        if item["id"] == expense_id:
            return item
    return None


def delete_expense(expenses):
    """Ask for an id, confirm, then remove that expense."""
    print("\n--- Delete expense ---")
    if not expenses:
        print("There are no expenses to delete.")
        return

    print_table(sorted(expenses, key=lambda item: item["id"]))
    while True:
        raw = input("ID to delete (or 0 to cancel): ").strip()
        if not raw.isdigit():
            print("Enter a whole number.")
            continue
        expense_id = int(raw)
        if expense_id == 0:
            print("Delete cancelled.")
            return
        target = find_expense(expenses, expense_id)
        if target is None:
            print("No expense has that ID.")
            continue
        break

    print(
        f"Delete #{target['id']} {target['date']} {target['category']} "
        f"{format_money(target['amount'])} ({target['note']})?"
    )
    confirm = input("Type yes to confirm: ").strip().lower()
    if confirm != "yes":
        print("Delete cancelled.")
        return

    expenses.remove(target)
    save_expenses(expenses)
    print(f"Deleted expense #{expense_id}.")


def show_menu():
    """Print the main menu. Called at the start of every loop."""
    print(
        "\nExpense Tracker"
        "\n1. Add expense"
        "\n2. View all expenses"
        "\n3. Filter by category"
        "\n4. Monthly summary"
        "\n5. Delete expense"
        "\n6. Exit"
    )


def main():
    """Load data, then loop on the menu until the user exits."""
    print("Expense Tracker")
    print(f"Data file: {DATA_FILE}")
    expenses = load_expenses()
    print(f"Loaded {len(expenses)} expense(s).")

    # Each menu number maps to one function. Exit is handled separately.
    actions = {
        1: add_expense,
        2: list_expenses,
        3: filter_by_category,
        4: monthly_summary,
        5: delete_expense,
    }

    while True:
        show_menu()
        try:
            choice = read_menu_choice("Choose an option: ", range(1, 7))
        except (EOFError, KeyboardInterrupt):
            # Ctrl+C, or Ctrl+Z then Enter on Windows, still leaves the file saved.
            print("\nExiting.")
            save_expenses(expenses)
            return

        if choice == 6:
            save_expenses(expenses)
            print("Goodbye. Your expenses are saved.")
            return

        try:
            actions[choice](expenses)
        except (EOFError, KeyboardInterrupt):
            print("\nReturning to the menu.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nExiting.")
        sys.exit(0)
