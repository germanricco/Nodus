import functools
import sqlite3

import pytest

from nodus.database.data_check import CHECKS
from nodus.database.database import (
    DamagedDatabaseError,
    Database,
    DatabaseError,
    Migration,
    MigrationError,
    NewerDatabaseError,
    latest_schema_version,
    load_packaged_migrations,
    migration_backups,
)

CREATE_NOTES = Migration(1, "notes", "CREATE TABLE notes (id INTEGER PRIMARY KEY, text TEXT);")
ADD_TAGS = Migration(2, "tags", "CREATE TABLE tags (id INTEGER PRIMARY KEY);")
BROKEN = Migration(2, "broken", "CREATE TABLE half_done (id INTEGER); THIS IS NOT SQL;")
# Rebuilds a table others refer to, as SQLite requires to change a constraint.
PARENT = Migration(
    1,
    "parent",
    "CREATE TABLE parent (id INTEGER PRIMARY KEY);"
    " CREATE TABLE child (id INTEGER PRIMARY KEY,"
    " parent_id INTEGER NOT NULL REFERENCES parent (id) ON DELETE CASCADE);",
)
REBUILD_PARENT = Migration(
    2,
    "rebuild",
    "CREATE TABLE parent_new (id INTEGER PRIMARY KEY, extra TEXT);"
    " INSERT INTO parent_new (id) SELECT id FROM parent;"
    " DROP TABLE parent; ALTER TABLE parent_new RENAME TO parent;",
)
# Leaves a child pointing to a parent that no longer exists.
ORPHAN_CHILDREN = Migration(2, "orphans", "DELETE FROM parent;")


def table_names(database: Database) -> set[str]:
    rows = database.connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    return {row["name"] for row in rows}


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "nodus.db"


class TestPackagedSchema:
    def test_new_database_gets_full_schema(self, db_path):
        database = Database.open(db_path)

        latest = max(m.version for m in load_packaged_migrations())
        assert database.schema_version == latest
        assert {"accounts", "categories", "transactions", "exchange_rates", "settings"} <= (
            table_names(database)
        )
        database.close()

    def test_foreign_keys_are_enforced(self, db_path):
        database = Database.open(db_path)

        with pytest.raises(sqlite3.IntegrityError):
            database.connection.execute(
                "INSERT INTO transactions"
                " (account_id, type, amount_cents, occurred_on, category_id)"
                " VALUES (999, 'expense', 100, '2026-11-05', 999)"
            )
        database.close()

    def test_reopening_is_idempotent(self, db_path):
        Database.open(db_path).close()
        database = Database.open(db_path)

        assert database.schema_version == max(m.version for m in load_packaged_migrations())
        assert migration_backups(database.path) == []
        database.close()


class TestMigrations:
    def test_applies_pending_migrations_in_order(self, db_path):
        database = Database.open(db_path, [ADD_TAGS, CREATE_NOTES])

        assert database.schema_version == 2
        assert {"notes", "tags"} <= table_names(database)
        database.close()

    def test_backs_up_existing_database_before_migrating(self, db_path):
        database = Database.open(db_path, [CREATE_NOTES])
        database.connection.execute("INSERT INTO notes (text) VALUES ('keep me')")
        database.connection.commit()
        database.close()

        database = Database.open(db_path, [CREATE_NOTES, ADD_TAGS])

        assert migration_backups(database.path) == [db_path.with_name("nodus.db.v1.bak")]
        backup = sqlite3.connect(migration_backups(database.path)[0])
        assert backup.execute("PRAGMA user_version").fetchone()[0] == 1
        assert backup.execute("SELECT text FROM notes").fetchone()[0] == "keep me"
        backup.close()
        database.close()

    def test_each_update_keeps_only_the_copy_from_just_before_it(self, db_path):
        """«nodus.db.bak», from before the name carried the version, goes with the rest."""
        Database.open(db_path, [CREATE_NOTES]).close()
        db_path.with_name("nodus.db.bak").write_bytes(b"older")
        Database.open(db_path, [CREATE_NOTES, ADD_TAGS]).close()
        third = Migration(3, "more", "CREATE TABLE more (id INTEGER PRIMARY KEY);")

        Database.open(db_path, [CREATE_NOTES, ADD_TAGS, third]).close()

        assert migration_backups(db_path) == [db_path.with_name("nodus.db.v2.bak")]

    def test_rebuilding_a_referenced_table_keeps_the_rows_that_refer_to_it(self, db_path):
        database = Database.open(db_path, [PARENT])
        with database.transaction():
            database.connection.execute("INSERT INTO parent (id) VALUES (1)")
            database.connection.execute("INSERT INTO child (parent_id) VALUES (1)")
        database.close()

        database = Database.open(db_path, [PARENT, REBUILD_PARENT])

        assert database.connection.execute("SELECT COUNT(*) FROM child").fetchone()[0] == 1
        assert database.connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        database.close()

    def test_migration_that_breaks_references_is_rolled_back(self, db_path):
        database = Database.open(db_path, [PARENT])
        with database.transaction():
            database.connection.execute("INSERT INTO parent (id) VALUES (1)")
            database.connection.execute("INSERT INTO child (parent_id) VALUES (1)")
        database.close()

        with pytest.raises(DatabaseError):
            Database.open(db_path, [PARENT, ORPHAN_CHILDREN])

        database = Database.open(db_path, [PARENT])
        assert database.schema_version == 1
        assert database.connection.execute("SELECT COUNT(*) FROM parent").fetchone()[0] == 1
        database.close()

    def test_failed_migration_is_rolled_back(self, db_path):
        Database.open(db_path, [CREATE_NOTES]).close()

        with pytest.raises(MigrationError):
            Database.open(db_path, [CREATE_NOTES, BROKEN])

        database = Database.open(db_path, [CREATE_NOTES])
        assert database.schema_version == 1
        assert "half_done" not in table_names(database)
        database.close()


def test_corrupt_file_is_damaged_and_left_closed(db_path):
    db_path.write_bytes(b"this is not a sqlite database" * 100)

    with pytest.raises(DamagedDatabaseError):
        Database.open(db_path)
    # Closed: Windows refuses to move a file that is still open.
    db_path.rename(db_path.with_name("aside.db"))


def test_file_with_a_damaged_page_is_damaged(db_path):
    database = Database.open(db_path, [CREATE_NOTES])
    with database.transaction():
        database.connection.executemany(
            "INSERT INTO notes (text) VALUES (?)", [("x" * 500,) for _ in range(200)]
        )
    database.close()
    data = bytearray(db_path.read_bytes())
    data[4096 * 2 : 4096 * 2 + 200] = bytes([255]) * 200
    db_path.write_bytes(bytes(data))

    with pytest.raises(DamagedDatabaseError):
        Database.open(db_path, [CREATE_NOTES])


def test_file_from_a_newer_nodus_is_refused_untouched(db_path):
    Database.open(db_path, [CREATE_NOTES, ADD_TAGS]).close()
    before = db_path.read_bytes()

    with pytest.raises(NewerDatabaseError):
        Database.open(db_path, [CREATE_NOTES])
    assert db_path.read_bytes() == before


def test_file_another_program_holds_is_neither_damaged_nor_newer(db_path, monkeypatch):
    Database.open(db_path, [CREATE_NOTES]).close()
    holder = sqlite3.connect(db_path)
    # Without SQLite's five seconds of retrying, which the app keeps.
    monkeypatch.setattr(sqlite3, "connect", functools.partial(sqlite3.connect, timeout=0))
    holder.execute("PRAGMA locking_mode = EXCLUSIVE")
    holder.execute("BEGIN EXCLUSIVE")
    try:
        with pytest.raises(DatabaseError) as raised:
            Database.open(db_path, [CREATE_NOTES])
        assert type(raised.value) is DatabaseError
    finally:
        holder.rollback()
        holder.close()


def test_closing_leaves_the_file_whole_by_itself(db_path):
    database = Database.open(db_path, [CREATE_NOTES])
    with database.transaction():
        database.connection.execute("INSERT INTO notes (text) VALUES ('kept')")
    database.close()

    assert not db_path.with_name(db_path.name + "-wal").exists()
    copy = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro&immutable=1", uri=True)
    assert copy.execute("SELECT text FROM notes").fetchone()[0] == "kept"
    copy.close()


@pytest.mark.parametrize("released", [1, 2, 3, 4, 5, 6, 7, 8, 9])
def test_migrations_keep_existing_data(db_path, released):
    """A database from an earlier release (schema 1 is v0.4, 2 is v0.5, 3 is v0.6, 4 is
    v0.7 and v0.8, 5 is v0.9, 6 is v0.9.1, 7 is v1.0, 8 is v1.1, 9 is v1.4) with data gets
    the new tables and keeps its rows."""
    migrations = [m for m in load_packaged_migrations() if m.version <= released]
    database = Database.open(db_path, migrations)
    with database.transaction():
        database.connection.execute(
            "INSERT INTO accounts (name, type, currency, initial_balance_cents)"
            " VALUES ('Banco', 'bank', 'ARS', 500)"
        )
    database.close()

    database = Database.open(db_path)

    assert database.schema_version == latest_schema_version()
    assert {
        "recurring_charges",
        "budget_limits",
        "payees",
        "tags",
        "transaction_tags",
        "value_adjustments",
        "account_groups",
        "goals",
        "goal_accounts",
    } <= table_names(database)
    row = database.connection.execute("SELECT name, initial_balance_cents FROM accounts").fetchone()
    assert tuple(row) == ("Banco", 500)
    database.close()


def test_payees_migration_keeps_transactions_without_payee(db_path):
    migrations = [m for m in load_packaged_migrations() if m.version <= 3]
    database = Database.open(db_path, migrations)
    with database.transaction():
        database.connection.execute(
            "INSERT INTO accounts (name, type, currency, initial_balance_cents)"
            " VALUES ('Banco', 'bank', 'ARS', 0)"
        )
        database.connection.execute(
            "INSERT INTO transactions (account_id, type, amount_cents, occurred_on, category_id)"
            " VALUES (1, 'expense', 700, '2026-11-01', 1)"
        )
    database.close()

    database = Database.open(db_path)

    row = database.connection.execute("SELECT amount_cents, payee_id FROM transactions").fetchone()
    assert tuple(row) == (700, None)
    database.close()


def test_refunds_and_tags_migration_keeps_transactions(db_path):
    migrations = [m for m in load_packaged_migrations() if m.version <= 4]
    database = Database.open(db_path, migrations)
    with database.transaction():
        database.connection.execute(
            "INSERT INTO accounts (name, type, currency, initial_balance_cents)"
            " VALUES ('Banco', 'bank', 'ARS', 0)"
        )
        database.connection.execute(
            "INSERT INTO transactions (account_id, type, amount_cents, occurred_on, category_id)"
            " VALUES (1, 'expense', 700, '2026-11-01', 1)"
        )
    database.close()

    database = Database.open(db_path)

    row = database.connection.execute(
        "SELECT amount_cents, refund_of_id FROM transactions"
    ).fetchone()
    assert tuple(row) == (700, None)
    database.close()


def test_charge_currency_migration_takes_the_account_currency(db_path):
    migrations = [m for m in load_packaged_migrations() if m.version <= 5]
    database = Database.open(db_path, migrations)
    with database.transaction():
        for name, currency in (("Banco", "ARS"), ("Ahorro", "USD")):
            database.connection.execute(
                "INSERT INTO accounts (name, type, currency, initial_balance_cents)"
                " VALUES (?, 'bank', ?, 0)",
                (name, currency),
            )
        for account_id in (1, 2):
            database.connection.execute(
                "INSERT INTO recurring_charges (name, amount_cents, account_id, category_id,"
                " frequency, anchor_day, next_due_on) VALUES ('Cargo', 900, ?, 1, 'monthly', 5,"
                " '2026-12-05')",
                (account_id,),
            )
    database.close()

    database = Database.open(db_path)

    rows = database.connection.execute(
        "SELECT amount_cents, currency, last_paid_rate FROM recurring_charges ORDER BY id"
    ).fetchall()
    assert [tuple(row) for row in rows] == [(900, "ARS", None), (900, "USD", None)]
    database.close()


def test_migration_8_keeps_accounts_and_everything_that_refers_to_them(db_path):
    """Rebuilding accounts, rates and charges for wallets, the order and two currencies
    loses nothing: not the movements, charges and adjustments that cascade from accounts."""
    database = Database.open(db_path, [m for m in load_packaged_migrations() if m.version <= 7])
    connection = database.connection
    with database.transaction():
        connection.executescript(
            """
            INSERT INTO accounts (id, name, type, currency, initial_balance_cents, is_archived)
            VALUES (1, 'Banco', 'bank', 'ARS', 500, 0), (2, 'Ahorro', 'savings', 'USD', 0, 1);
            INSERT INTO transactions (account_id, type, amount_cents, occurred_on, category_id)
            VALUES (1, 'expense', 100, '2026-11-01', 1);
            INSERT INTO recurring_charges (name, amount_cents, account_id, category_id,
                frequency, anchor_day, next_due_on, currency, last_paid_rate)
            VALUES ('Netflix', 900, 1, 1, 'monthly', 8, '2026-11-08', 'USD', '1500');
            INSERT INTO value_adjustments (account_id, occurred_on, amount_cents)
            VALUES (2, '2026-11-02', 300);
            INSERT INTO exchange_rates (rate_date, base_currency, quote_currency, rate)
            VALUES ('2026-11-01', 'USD', 'ARS', '1215.5');
            """
        )
    database.close()

    database = Database.open(db_path)
    connection = database.connection

    def rows(sql: str) -> list[tuple]:
        return [tuple(row) for row in connection.execute(sql)]

    accounts = rows(
        "SELECT id, name, type, currency, initial_balance_cents, is_archived, position"
        " FROM accounts ORDER BY id"
    )
    assert accounts == [
        (1, "Banco", "bank", "ARS", 500, 0, 0),
        (2, "Ahorro", "savings", "USD", 0, 1, 0),
    ]
    assert rows("SELECT account_id, amount_cents FROM transactions") == [(1, 100)]
    assert rows("SELECT name, currency, last_paid_rate FROM recurring_charges") == [
        ("Netflix", "USD", "1500")
    ]
    assert rows("SELECT account_id, amount_cents FROM value_adjustments") == [(2, 300)]
    assert rows("SELECT base_currency, rate FROM exchange_rates") == [("USD", "1215.5")]
    # The new values are accepted, and the references still hold.
    with database.transaction():
        connection.execute(
            "INSERT INTO accounts (name, type, currency) VALUES ('MP', 'wallet', 'EUR')"
        )
        connection.execute(
            "INSERT INTO exchange_rates (rate_date, base_currency, quote_currency, rate)"
            " VALUES ('2026-11-01', 'CLP', 'ARS', '1.58')"
        )
    with pytest.raises(sqlite3.IntegrityError), database.transaction():
        connection.execute("DELETE FROM accounts WHERE id = 1")  # it has a movement
    database.close()


class TestInstallmentsMigration:
    """009 adds installments to databases that already hold years of movements."""

    def test_a_version_8_database_with_movements_migrates(self, db_path):
        before = [m for m in load_packaged_migrations() if m.version <= 8]
        old = Database.open(db_path, before)
        old.connection.execute(
            "INSERT INTO accounts (name, type, currency, initial_balance_cents)"
            " VALUES ('Banco', 'bank', 'ARS', 0)"
        )
        category = old.connection.execute(
            "SELECT id FROM categories WHERE kind = 'expense' LIMIT 1"
        ).fetchone()[0]
        old.connection.execute(
            "INSERT INTO transactions (account_id, type, amount_cents, occurred_on, category_id)"
            " VALUES (1, 'expense', 500, '2026-01-01', ?)",
            (category,),
        )
        old.connection.commit()
        old.close()

        database = Database.open(db_path)

        assert database.schema_version == latest_schema_version()
        row = database.connection.execute(
            "SELECT installment_plan_id, installment_number FROM transactions"
        ).fetchone()
        assert tuple(row) == (None, None)
        assert database.connection.execute("PRAGMA foreign_key_check").fetchall() == []
        database.close()

    @pytest.mark.parametrize(
        ("count", "total", "first", "settled"),
        [
            (1, 100, "2026-01-01", None),  # a single payment is not a plan
            (73, 10_000, "2026-01-01", None),
            (6, 5, "2026-01-01", None),  # less than a cent each
            (6, 600, "2026-02-01", "2026-01-01"),  # paid off before it starts
        ],
    )
    def test_the_table_refuses_what_the_model_refuses(self, db_path, count, total, first, settled):
        database = Database.open(db_path)
        with pytest.raises(sqlite3.IntegrityError):
            database.connection.execute(
                "INSERT INTO installment_plans (count, total_cents, first_due_on, settled_on)"
                " VALUES (?, ?, ?, ?)",
                (count, total, first, settled),
            )
        database.close()


class TestAccountGroupsMigration:
    """010 adds account groups to databases whose accounts already hold movements."""

    def test_accounts_keep_everything_and_start_in_no_group(self, db_path):
        old = Database.open(db_path, [m for m in load_packaged_migrations() if m.version <= 9])
        with old.transaction():
            old.connection.execute(
                "INSERT INTO accounts (name, type, currency, initial_balance_cents, position)"
                " VALUES ('Banco', 'bank', 'ARS', 500, 3)"
            )
        old.close()

        database = Database.open(db_path)

        row = database.connection.execute(
            "SELECT name, initial_balance_cents, position, group_id FROM accounts"
        ).fetchone()
        assert tuple(row) == ("Banco", 500, 3, None)
        assert database.connection.execute("PRAGMA foreign_key_check").fetchall() == []
        database.close()

    def test_deleting_a_group_leaves_its_accounts_without_one(self, db_path):
        database = Database.open(db_path)
        connection = database.connection
        with database.transaction():
            connection.execute(
                "INSERT INTO account_groups (id, name, normalized_name)"
                " VALUES (1, 'Bancos', 'bancos')"
            )
            connection.execute(
                "INSERT INTO accounts (name, type, currency, group_id)"
                " VALUES ('B', 'bank', 'ARS', 1)"
            )
        with database.transaction():
            connection.execute("DELETE FROM account_groups WHERE id = 1")

        assert connection.execute("SELECT name, group_id FROM accounts").fetchall()[0][:] == (
            "B",
            None,
        )
        database.close()


def test_goals_migration_and_its_links(db_path):
    """011 adds goals to a v1.5 database; an account deleted later leaves its goals."""
    old = Database.open(db_path, [m for m in load_packaged_migrations() if m.version <= 10])
    with old.transaction():
        old.connection.execute(
            "INSERT INTO accounts (id, name, type, currency) VALUES (1, 'Ahorro', 'savings', 'USD')"
        )
    old.close()

    database = Database.open(db_path)
    connection = database.connection
    with database.transaction():
        connection.execute(
            "INSERT INTO goals (id, name, target_cents, currency) VALUES (1, 'Auto', 100, 'USD')"
        )
        connection.execute(
            "INSERT INTO goal_accounts (goal_id, account_id, share_percent) VALUES (1, 1, 50)"
        )
    with pytest.raises(sqlite3.IntegrityError), database.transaction():
        connection.execute(
            "INSERT INTO goal_accounts (goal_id, account_id, share_percent) VALUES (1, 1, 101)"
        )
    with database.transaction():
        connection.execute("DELETE FROM accounts WHERE id = 1")

    assert connection.execute("SELECT COUNT(*) FROM goal_accounts").fetchone()[0] == 0
    assert connection.execute("SELECT name FROM goals").fetchone()[0] == "Auto"
    database.close()


def refunds_after_012(db_path, before_012: str) -> list[tuple[str, int]]:
    """Runs ``before_012`` on a v1.8 database, migrates it and returns the marked
    refunds category as (name, number of income categories with that name)."""
    old = Database.open(db_path, [m for m in load_packaged_migrations() if m.version <= 11])
    with old.transaction():
        old.connection.executescript(before_012)
    old.close()
    database = Database.open(db_path)
    rows = database.connection.execute(
        "SELECT c.name, (SELECT COUNT(*) FROM categories o WHERE o.kind = 'income'"
        " AND o.name = c.name) AS same FROM categories c WHERE c.is_refunds = 1"
    ).fetchall()
    database.close()
    return [(row["name"], row["same"]) for row in rows]


ACCOUNT_AND_EXPENSE = (
    "INSERT INTO accounts (id, name, type, currency) VALUES (1, 'Banco', 'bank', 'ARS');"
    " INSERT INTO transactions (id, account_id, type, amount_cents, occurred_on,"
    " category_id) VALUES (1, 1, 'expense', 1000, '2026-11-01',"
    " (SELECT id FROM categories WHERE name = 'Supermercado y comida'));"
)


class TestRefundsCategoryMigration:
    """012 marks the refunds category, whatever the user did with «Reembolsos»."""

    def test_the_default_one_is_marked(self, db_path):
        assert refunds_after_012(db_path, "") == [("Reembolsos", 1)]

    def test_a_renamed_one_is_found_by_its_refunds(self, db_path):
        renamed = (
            "UPDATE categories SET name = 'Devoluciones' WHERE name = 'Reembolsos';"
            + ACCOUNT_AND_EXPENSE
            + " INSERT INTO transactions (account_id, type, amount_cents, occurred_on,"
            " category_id, refund_of_id) VALUES (1, 'income', 500, '2026-11-02',"
            " (SELECT id FROM categories WHERE name = 'Devoluciones'), 1);"
        )
        assert refunds_after_012(db_path, renamed) == [("Devoluciones", 1)]

    def test_a_deleted_one_comes_back(self, db_path):
        deleted = "DELETE FROM categories WHERE name = 'Reembolsos';"
        assert refunds_after_012(db_path, deleted) == [("Reembolsos", 1)]

    def test_there_is_only_ever_one(self, db_path):
        refunds_after_012(db_path, "")
        database = Database.open(db_path)
        with pytest.raises(sqlite3.IntegrityError), database.transaction():
            database.connection.execute(
                "UPDATE categories SET is_refunds = 1 WHERE name = 'Sueldo'"
            )
        database.close()


# What Nodus 1.1 to 1.8 could leave in an account in Chilean pesos, which have no cents:
# typed amounts with cents, and purchases in installments split to the cent.
CHILEAN_PESOS_WITH_CENTS = """
INSERT INTO accounts (id, name, type, currency, initial_balance_cents)
    VALUES (1, 'Banco Chile', 'bank', 'CLP', 100040),
           (2, 'Caja', 'cash', 'CLP', 0),
           (3, 'Banco', 'bank', 'ARS', 1055),
           (4, 'Fondo', 'investment', 'CLP', 0);
INSERT INTO transactions (id, account_id, type, amount_cents, occurred_on, category_id)
    VALUES (1, 1, 'expense', 150070, '2026-01-05',
            (SELECT id FROM categories WHERE kind = 'expense' LIMIT 1)),
           (2, 1, 'expense', 60, '2026-01-06',
            (SELECT id FROM categories WHERE kind = 'expense' LIMIT 1)),
           (3, 3, 'expense', 1055, '2026-01-07',
            (SELECT id FROM categories WHERE kind = 'expense' LIMIT 1));
INSERT INTO value_adjustments (account_id, occurred_on, amount_cents, note)
    VALUES (4, '2026-01-08', -25090, ''), (4, '2026-01-09', 40, '');
INSERT INTO recurring_charges (name, amount_cents, account_id, category_id, frequency,
    anchor_day, next_due_on, currency)
    VALUES ('Internet', 999050, 1,
            (SELECT id FROM categories WHERE kind = 'expense' LIMIT 1),
            'monthly', 10, '2026-02-10', 'CLP');
INSERT INTO goals (id, name, target_cents, currency) VALUES (1, 'Viaje', 30000025, 'CLP');
INSERT INTO goal_accounts (goal_id, account_id, share_percent) VALUES (1, 1, 100);
"""

# Two purchases in installments in pesos, one whose total had cents, and one in
# Argentine pesos, which keep theirs.
INSTALLMENTS_WITH_CENTS = """
INSERT INTO installment_plans (id, count, total_cents, first_due_on)
    VALUES (1, 3, 10000000, '2026-01-10'), (2, 2, 100150, '2026-01-10'),
           (3, 3, 10000, '2026-01-10');
INSERT INTO transactions (account_id, type, amount_cents, occurred_on, category_id,
    installment_plan_id, installment_number)
SELECT account, 'expense', amount, '2026-01-10',
       (SELECT id FROM categories WHERE kind = 'expense' LIMIT 1), plan, number
FROM (SELECT 1 AS account, 3333334 AS amount, 1 AS plan, 1 AS number
      UNION ALL SELECT 1, 3333333, 1, 2 UNION ALL SELECT 1, 3333333, 1, 3
      UNION ALL SELECT 1, 50075, 2, 1 UNION ALL SELECT 1, 50075, 2, 2
      UNION ALL SELECT 3, 3334, 3, 1 UNION ALL SELECT 3, 3333, 3, 2
      UNION ALL SELECT 3, 3333, 3, 3);
"""

# A transfer between two accounts in pesos, one from pesos to Argentine pesos, and a
# refund of the expense of 1.500,70.
TRANSFERS_AND_REFUNDS = """
INSERT INTO transactions (account_id, type, amount_cents, occurred_on, transfer_id)
    VALUES (1, 'expense', 20050, '2026-01-11', 'same'),
           (2, 'income', 20050, '2026-01-11', 'same'),
           (1, 'expense', 10090, '2026-01-12', 'cross'),
           (3, 'income', 15055, '2026-01-12', 'cross');
INSERT INTO transactions (account_id, type, amount_cents, occurred_on, category_id,
    refund_of_id)
    VALUES (1, 'income', 150070, '2026-01-13',
            (SELECT id FROM categories WHERE is_refunds = 1), 1);
"""


def updated_from_1_8(db_path, sql: str) -> Database:
    """A database of Nodus 1.8 (schema 13) holding ``sql``, opened by this version."""
    before = [m for m in load_packaged_migrations() if m.version <= 13]
    old = Database.open(db_path, before)
    old.connection.executescript(f"BEGIN; {sql} COMMIT;")
    old.close()
    return Database.open(db_path)


def column(database: Database, sql: str) -> list:
    return [row[0] for row in database.connection.execute(sql)]


class TestWholePesosMigration:
    """014 leaves every amount in Chilean pesos in whole pesos, as the screens already
    showed it: the cents are cut, not rounded."""

    def test_every_chilean_amount_loses_its_cents(self, db_path):
        database = updated_from_1_8(db_path, CHILEAN_PESOS_WITH_CENTS)
        assert column(database, "SELECT initial_balance_cents FROM accounts ORDER BY id") == [
            100000,
            0,
            1055,
            0,
        ]
        assert column(database, "SELECT amount_cents FROM transactions WHERE id = 1") == [150000]
        assert column(database, "SELECT amount_cents FROM value_adjustments ORDER BY id") == [
            -25000,
            100,  # less than a peso, and an adjustment cannot be zero
        ]
        assert column(database, "SELECT amount_cents FROM recurring_charges") == [999000]
        assert column(database, "SELECT target_cents FROM goals") == [30000000]
        database.close()

    def test_a_purchase_in_installments_is_split_in_whole_pesos(self, db_path):
        database = updated_from_1_8(db_path, CHILEAN_PESOS_WITH_CENTS + INSTALLMENTS_WITH_CENTS)
        split = "SELECT amount_cents FROM transactions WHERE installment_plan_id = {}"
        assert column(database, split.format(1) + " ORDER BY installment_number") == [
            3333400,
            3333300,
            3333300,
        ]
        # 1.001,50 in two: the total is cut to 1.001 and the first takes the odd peso.
        assert column(database, split.format(2) + " ORDER BY installment_number") == [
            50100,
            50000,
        ]
        assert column(database, "SELECT total_cents FROM installment_plans ORDER BY id") == [
            10000000,
            100100,
            10000,
        ]
        database.close()

    def test_less_than_a_peso_becomes_one_peso(self, db_path):
        database = updated_from_1_8(db_path, CHILEAN_PESOS_WITH_CENTS)
        assert column(database, "SELECT amount_cents FROM transactions WHERE id = 2") == [100]
        database.close()

    def test_other_currencies_keep_their_cents(self, db_path):
        database = updated_from_1_8(db_path, CHILEAN_PESOS_WITH_CENTS + INSTALLMENTS_WITH_CENTS)
        assert column(database, "SELECT amount_cents FROM transactions WHERE id = 3") == [1055]
        assert column(
            database,
            "SELECT amount_cents FROM transactions WHERE installment_plan_id = 3"
            " ORDER BY installment_number",
        ) == [3334, 3333, 3333]
        database.close()

    def test_transfers_and_refunds_stay_consistent(self, db_path):
        database = updated_from_1_8(db_path, CHILEAN_PESOS_WITH_CENTS + TRANSFERS_AND_REFUNDS)
        legs = "SELECT amount_cents FROM transactions WHERE transfer_id = '{}' ORDER BY id"
        assert column(database, legs.format("same")) == [20000, 20000]
        assert column(database, legs.format("cross")) == [10000, 15055]
        assert column(database, "SELECT amount_cents FROM transactions WHERE refund_of_id = 1") == [
            150000
        ]
        database.close()

    def test_after_the_update_the_data_check_finds_nothing(self, db_path):
        database = updated_from_1_8(
            db_path, CHILEAN_PESOS_WITH_CENTS + INSTALLMENTS_WITH_CENTS + TRANSFERS_AND_REFUNDS
        )
        problems = {
            name: found for name, check in CHECKS.items() if (found := check(database.connection))
        }
        assert problems == {}
        assert database.connection.execute("PRAGMA foreign_key_check").fetchall() == []
        database.close()
