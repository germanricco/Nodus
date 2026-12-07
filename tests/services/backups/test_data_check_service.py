"""«Revisar datos»: every check has a rule the user can read, and what is sent in a report
says which rules failed and how many rows, never what those rows are."""

from datetime import date

import pytest
from demo_data import load_demo_data

from nodus.database.data_check import CHECKS
from nodus.database.database import DamagedDatabaseError
from nodus.services.backups.data_check import DAMAGED_FILE, RULES, report


@pytest.fixture
def demo(services, database):
    load_demo_data(services, date.today())
    yield database.connection
    database.connection.rollback()


def test_every_check_has_its_rule_and_every_rule_its_check():
    assert set(RULES) == set(CHECKS) | {DAMAGED_FILE}
    for rule in RULES.values():
        assert rule.title and rule.how_to_fix


def test_healthy_data_has_no_problems(services, demo):
    assert services.data_check.run() == []


def test_finds_a_broken_row_with_its_rule(services, demo):
    payee = demo.execute("SELECT MIN(id) FROM payees").fetchone()[0]
    demo.execute("UPDATE payees SET normalized_name = 'otro' WHERE id = ?", (payee,))

    [problem] = services.data_check.run()

    assert problem.rule is RULES["stale_names"]
    assert [row.id for row in problem.rows] == [payee]


def test_a_missing_category_is_named_for_people(services, demo):
    demo.execute("UPDATE categories SET is_refunds = 0")

    [problem] = services.data_check.run()

    assert [row.label for row in problem.rows] == ["Reembolsos"]


def test_a_damaged_file_is_the_only_problem_told(monkeypatch, services, database, demo):
    def damaged():
        raise DamagedDatabaseError("broken page")

    monkeypatch.setattr(database, "check_integrity", damaged)

    [problem] = services.data_check.run()

    assert problem.rule is RULES[DAMAGED_FILE]


def test_the_report_names_rules_and_counts_but_no_data(services, demo):
    name = demo.execute("SELECT name FROM accounts ORDER BY id LIMIT 1").fetchone()[0]
    demo.execute("UPDATE accounts SET name = ? WHERE id = (SELECT MAX(id) FROM accounts)", (name,))
    demo.execute("UPDATE exchange_rates SET rate = '-1'")
    problems = services.data_check.run()

    text = report(problems)

    rates = demo.execute("SELECT COUNT(*) FROM exchange_rates").fetchone()[0]
    assert "duplicate_names: 2" in text
    assert f"exchange_rate_value: {rates}" in text
    for problem in problems:
        for row in problem.rows:
            assert row.label not in text
