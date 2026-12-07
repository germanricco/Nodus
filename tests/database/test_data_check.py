"""The checks of «Revisar datos»: each finds the rows that break one rule the services keep
when saving, reading the rows as they are and never building a model from them."""

from datetime import date

import pytest
from demo_data import load_demo_data

from nodus.database.data_check import CHECKS, ProblemRow

PLAIN_EXPENSE = (
    "SELECT id FROM transactions WHERE type = 'expense' AND transfer_id IS NULL"
    " AND installment_plan_id IS NULL ORDER BY id LIMIT 1"
)
REFUND = "SELECT id FROM transactions WHERE refund_of_id IS NOT NULL ORDER BY id LIMIT 1"
SAME_CURRENCY_TRANSFER = (
    "SELECT t.transfer_id FROM transactions t JOIN accounts a ON a.id = t.account_id"
    " WHERE t.transfer_id IS NOT NULL GROUP BY t.transfer_id"
    " HAVING COUNT(DISTINCT a.currency) = 1 ORDER BY MIN(t.id) LIMIT 1"
)


@pytest.fixture
def connection(services, database):
    """The demo data, which keeps every rule: each test breaks one row of it."""
    load_demo_data(services, date.today())
    yield database.connection
    database.connection.rollback()


def found(connection, key: str) -> set:
    return {row.id for row in CHECKS[key](connection)}


def one(connection, sql: str, *params):
    return connection.execute(sql, params).fetchone()[0]


def category(connection, name: str) -> int:
    return one(connection, "SELECT id FROM categories WHERE name = ?", name)


def test_the_demo_data_keeps_every_rule(connection):
    assert {key: CHECKS[key](connection) for key in CHECKS} == {key: [] for key in CHECKS}


def test_a_row_a_model_would_reject_does_not_stop_the_check(connection):
    expense = one(connection, PLAIN_EXPENSE)
    connection.execute("UPDATE transactions SET occurred_on = 'mañana' WHERE id = ?", (expense,))
    connection.execute("UPDATE exchange_rates SET rate = 'mucho'")

    for check in CHECKS.values():
        check(connection)


def test_a_movement_is_named_by_its_day_account_and_payee(connection):
    expense = one(connection, PLAIN_EXPENSE)
    connection.execute(
        "UPDATE transactions SET amount_cents = 10000000000001 WHERE id = ?", (expense,)
    )
    day, account, payee, name = connection.execute(
        "SELECT t.occurred_on, a.name, p.name, c.name FROM transactions t"
        " JOIN accounts a ON a.id = t.account_id LEFT JOIN payees p ON p.id = t.payee_id"
        " JOIN categories c ON c.id = t.category_id WHERE t.id = ?",
        (expense,),
    ).fetchone()

    [row] = CHECKS["amount_out_of_range"](connection)

    shown = date.fromisoformat(day).strftime("%d/%m/%Y")
    assert (row.table, row.id, row.label) == (
        "transactions",
        expense,
        f"{shown} · {account} · {payee or name}",
    )


def test_amount_out_of_range(connection):
    expense = one(connection, PLAIN_EXPENSE)
    connection.execute(
        "UPDATE transactions SET amount_cents = 10000000000001 WHERE id = ?", (expense,)
    )
    chile = connection.execute(
        "INSERT INTO accounts (name, type, currency, initial_balance_cents)"
        " VALUES ('Chile', 'cash', 'CLP', 150)"
    ).lastrowid

    assert found(connection, "amount_out_of_range") == {expense, chile}


def test_date_out_of_range(connection):
    expense = one(connection, PLAIN_EXPENSE)
    connection.execute(
        "UPDATE transactions SET occurred_on = '1899-12-31' WHERE id = ?", (expense,)
    )
    charge = one(connection, "SELECT MIN(id) FROM recurring_charges")
    connection.execute(
        "UPDATE recurring_charges SET next_due_on = '2026-13-01' WHERE id = ?", (charge,)
    )

    assert found(connection, "date_out_of_range") == {expense, charge}


def test_category_of_other_kind(connection):
    expense = one(connection, PLAIN_EXPENSE)
    salary = one(connection, "SELECT id FROM categories WHERE kind = 'income' ORDER BY id LIMIT 1")
    connection.execute("UPDATE transactions SET category_id = ? WHERE id = ?", (salary, expense))

    assert found(connection, "category_of_other_kind") == {expense}


def test_refund_of_non_expense(connection):
    refund = one(connection, REFUND)
    income = one(
        connection,
        "SELECT id FROM transactions WHERE type = 'income' AND transfer_id IS NULL"
        " AND refund_of_id IS NULL ORDER BY id LIMIT 1",
    )
    connection.execute("UPDATE transactions SET refund_of_id = ? WHERE id = ?", (income, refund))

    assert found(connection, "refund_of_non_expense") == {refund}


def test_refunds_exceed_expense(connection):
    refund = one(connection, REFUND)
    expense, amount = connection.execute(
        "SELECT e.id, e.amount_cents FROM transactions r JOIN transactions e"
        " ON e.id = r.refund_of_id WHERE r.id = ?",
        (refund,),
    ).fetchone()
    connection.execute(
        "UPDATE transactions SET amount_cents = ? WHERE id = ?", (amount + 1, refund)
    )

    assert found(connection, "refunds_exceed_expense") == {expense}


def test_transfer_legs(connection):
    lone, other = connection.execute(
        "SELECT transfer_id, MAX(id) FROM transactions WHERE transfer_id IS NOT NULL"
        " GROUP BY transfer_id ORDER BY MIN(id) LIMIT 1"
    ).fetchone()
    connection.execute("DELETE FROM transactions WHERE id = ?", (other,))
    same = one(
        connection,
        "SELECT transfer_id FROM transactions WHERE transfer_id IS NOT NULL AND transfer_id <> ?"
        " ORDER BY id LIMIT 1",
        lone,
    )
    connection.execute(
        "UPDATE transactions SET account_id = (SELECT MIN(account_id) FROM transactions"
        " WHERE transfer_id = ?) WHERE transfer_id = ?",
        (same, same),
    )

    assert found(connection, "transfer_legs") == {lone, same}


def test_transfer_amounts(connection):
    transfer = one(connection, SAME_CURRENCY_TRANSFER)
    connection.execute(
        "UPDATE transactions SET amount_cents = amount_cents + 1"
        " WHERE transfer_id = ? AND type = 'income'",
        (transfer,),
    )

    assert found(connection, "transfer_amounts") == {transfer}


def test_transfer_leg_extras(connection):
    leg = one(connection, "SELECT MIN(id) FROM transactions WHERE transfer_id IS NOT NULL")
    connection.execute(
        "UPDATE transactions SET payee_id = (SELECT MIN(id) FROM payees) WHERE id = ?", (leg,)
    )

    assert found(connection, "transfer_leg_extras") == {leg}


def test_installment_plan_rows(connection):
    plan = one(connection, "SELECT MIN(id) FROM installment_plans")
    connection.execute(
        "UPDATE transactions SET amount_cents = amount_cents + 1"
        " WHERE installment_plan_id = ? AND installment_number = 1",
        (plan,),
    )

    assert found(connection, "installment_plan_rows") == {plan}


def test_category_tree(connection):
    child, parent = connection.execute(
        "SELECT id, parent_id FROM categories WHERE parent_id IS NOT NULL ORDER BY id LIMIT 1"
    ).fetchone()
    grandchild = connection.execute(
        "INSERT INTO categories (name, kind, color, parent_id)"
        " VALUES ('Nieta', 'expense', '#000000', ?)",
        (child,),
    ).lastrowid
    other_kind = connection.execute(
        "INSERT INTO categories (name, kind, color, parent_id)"
        " VALUES ('Rara', 'income', '#000000', ?)",
        (parent,),
    ).lastrowid
    others = one(connection, "SELECT id FROM categories WHERE is_system = 1 AND kind = 'expense'")
    under_others = connection.execute(
        "INSERT INTO categories (name, kind, color, parent_id)"
        " VALUES ('Sub', 'expense', '#000000', ?)",
        (others,),
    ).lastrowid

    assert found(connection, "category_tree") == {grandchild, other_kind, under_others}


def test_system_categories(connection):
    connection.execute("UPDATE categories SET is_system = 0 WHERE kind = 'income'")
    connection.execute("UPDATE categories SET is_refunds = 0")

    assert {row.label for row in CHECKS["system_categories"](connection)} == {
        "income",
        "refunds",
    }


def test_duplicate_names(connection):
    first, second = (
        row[0] for row in connection.execute("SELECT id FROM accounts ORDER BY id LIMIT 2")
    )
    name = one(connection, "SELECT name FROM accounts WHERE id = ?", first)
    connection.execute("UPDATE accounts SET name = ? WHERE id = ?", (f" {name.upper()}!", second))
    child = one(connection, "SELECT MIN(id) FROM categories WHERE parent_id IS NOT NULL")
    sibling = connection.execute(
        "INSERT INTO categories (name, kind, color, parent_id)"
        " SELECT name || 'é', kind, color, parent_id FROM categories WHERE id = ?",
        (child,),
    ).lastrowid
    connection.execute(
        "UPDATE categories SET name = (SELECT name FROM categories WHERE id = ?) || 'e'"
        " WHERE id = ?",
        (child, child),
    )

    assert found(connection, "duplicate_names") == {first, second, child, sibling}


def test_stale_names(connection):
    payee = one(connection, "SELECT MIN(id) FROM payees")
    connection.execute("UPDATE payees SET normalized_name = 'otro' WHERE id = ?", (payee,))
    tag = connection.execute(
        "INSERT INTO tags (name, normalized_name, color) VALUES ('¡¡', '', '#000000')"
    ).lastrowid

    assert found(connection, "stale_names") == {payee, tag}


def test_budget_category(connection):
    budget = one(connection, "SELECT MIN(id) FROM budget_limits")
    sub = one(
        connection,
        "SELECT MIN(id) FROM categories WHERE parent_id IS NOT NULL AND kind = 'expense'"
        " AND id NOT IN (SELECT category_id FROM budget_limits)",
    )
    connection.execute("UPDATE budget_limits SET category_id = ? WHERE id = ?", (sub, budget))

    assert found(connection, "budget_category") == {budget}


def test_goal_accounts(connection):
    goal, account = connection.execute(
        "SELECT goal_id, account_id FROM goal_accounts ORDER BY goal_id LIMIT 1"
    ).fetchone()
    card = one(connection, "SELECT MIN(id) FROM accounts WHERE type = 'credit_card'")
    connection.execute(
        "INSERT INTO goal_accounts (goal_id, account_id, share_percent) VALUES (?, ?, 10)",
        (goal, card),
    )
    second = connection.execute(
        "INSERT INTO goals (name, target_cents, currency) VALUES ('Otra', 100, 'ARS')"
    ).lastrowid
    connection.execute(
        "INSERT INTO goal_accounts (goal_id, account_id, share_percent) VALUES (?, ?, 100)",
        (second, account),
    )
    empty = connection.execute(
        "INSERT INTO goals (name, target_cents, currency) VALUES ('Vacía', 100, 'ARS')"
    ).lastrowid

    sharing = {
        row[0]
        for row in connection.execute(
            "SELECT s.goal_id FROM goal_accounts s JOIN goals g ON g.id = s.goal_id"
            " WHERE s.account_id = ? AND g.is_archived = 0",
            (account,),
        )
    }
    assert found(connection, "goal_accounts") == {goal, empty} | sharing
    assert second in sharing


def test_goal_accounts_leave_aside_archived_goals(connection):
    account = one(connection, "SELECT account_id FROM goal_accounts ORDER BY goal_id LIMIT 1")
    archived = connection.execute(
        "INSERT INTO goals (name, target_cents, currency, is_archived)"
        " VALUES ('Vieja', 100, 'ARS', 1)"
    ).lastrowid
    connection.execute(
        "INSERT INTO goal_accounts (goal_id, account_id, share_percent) VALUES (?, ?, 100)",
        (archived, account),
    )

    assert found(connection, "goal_accounts") == set()


def test_value_adjustment_account(connection):
    bank = one(connection, "SELECT MIN(id) FROM accounts WHERE type = 'bank'")
    adjustment = connection.execute(
        "INSERT INTO value_adjustments (account_id, occurred_on, amount_cents)"
        " VALUES (?, '2026-11-01', 500)",
        (bank,),
    ).lastrowid

    assert found(connection, "value_adjustment_account") == {adjustment}


def test_recurring_charge_rules(connection):
    first, second = (
        row[0] for row in connection.execute("SELECT id FROM recurring_charges ORDER BY id LIMIT 2")
    )
    salary = one(connection, "SELECT id FROM categories WHERE kind = 'income' ORDER BY id LIMIT 1")
    connection.execute("UPDATE recurring_charges SET category_id = ? WHERE id = ?", (salary, first))
    connection.execute("UPDATE recurring_charges SET currency = 'EUR' WHERE id = ?", (second,))

    assert found(connection, "recurring_charge_rules") == {first, second}


def test_exchange_rate_value(connection):
    ids = [
        row[0] for row in connection.execute("SELECT id FROM exchange_rates ORDER BY id LIMIT 3")
    ]
    for rate_id, value in zip(ids, ("-1", "Infinity", "abc"), strict=True):
        connection.execute("UPDATE exchange_rates SET rate = ? WHERE id = ?", (value, rate_id))

    assert found(connection, "exchange_rate_value") == set(ids)


def test_missing_references(connection):
    connection.execute("PRAGMA foreign_keys = OFF")
    orphan = connection.execute(
        "INSERT INTO recurring_charges (name, amount_cents, account_id, category_id, frequency,"
        " anchor_day, next_due_on) VALUES ('Huérfano', 100, 999, 999, 'monthly', 1, '2026-12-01')"
    ).lastrowid
    connection.execute("PRAGMA foreign_keys = ON")

    assert CHECKS["missing_references"](connection) == [
        ProblemRow("recurring_charges", orphan, "Huérfano")
    ]
