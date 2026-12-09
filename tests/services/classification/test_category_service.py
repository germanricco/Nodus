from datetime import datetime

import pytest
from factories import ars, category_id, charge_draft, expense_draft, services_for, table_rows

from nodus.database.database import Database
from nodus.models.period import Month
from nodus.models.transaction import TransactionType
from nodus.services.app.undo_service import UndoError
from nodus.services.errors import ValidationError

EXPENSE = TransactionType.EXPENSE
INCOME = TransactionType.INCOME


def names(services, kind):
    return [c.name for c in services.categories.list_categories(kind)]


def test_default_categories_by_kind_with_otros_last(services):
    assert names(services, EXPENSE) == [
        "Educación", "Ocio", "Proyectos", "Ropa", "Salud", "Servicios",
        "Supermercado y comida", "Transporte", "Vivienda", "Otros",
    ]  # fmt: skip
    assert names(services, INCOME) == ["Reembolsos", "Sueldo", "Trabajo freelance", "Otros"]


def test_names_sort_ignoring_accents(services):
    services.categories.create("Árboles", EXPENSE, "#000000")

    assert names(services, EXPENSE)[:2] == ["Árboles", "Educación"]


def test_create_top_level_and_subcategory(services):
    viajes = services.categories.create("Viajes", EXPENSE, "#123456")
    hoteles = services.categories.create("Hoteles", EXPENSE, "#654321", parent_id=viajes.id)

    assert hoteles.parent_id == viajes.id
    assert "Hoteles" in names(services, EXPENSE)


def test_duplicate_name_in_same_level_and_kind_is_rejected(services):
    with pytest.raises(ValidationError, match="Ya existe"):
        services.categories.create("ocio", EXPENSE, "#000000")


def test_same_name_is_allowed_in_other_kind(services):
    services.categories.create("Proyectos", INCOME, "#000000")

    assert "Proyectos" in names(services, INCOME)


@pytest.mark.parametrize(
    ("parent_name", "parent_kind", "child_kind"),
    [("Otros", EXPENSE, EXPENSE), ("Sueldo", INCOME, EXPENSE)],
    ids=["system-parent", "kind-mismatch"],
)
def test_invalid_parent_is_rejected(services, parent_name, parent_kind, child_kind):
    parent_id = category_id(services, parent_name, parent_kind)

    with pytest.raises(ValidationError):
        services.categories.create("Hija", child_kind, "#000000", parent_id=parent_id)


def test_subcategory_cannot_have_children(services):
    viajes = services.categories.create("Viajes", EXPENSE, "#123456")
    hoteles = services.categories.create("Hoteles", EXPENSE, "#654321", parent_id=viajes.id)

    with pytest.raises(ValidationError):
        services.categories.create("Lujo", EXPENSE, "#000000", parent_id=hoteles.id)


def test_update_renames_and_recolors(services):
    ocio = category_id(services, "Ocio", EXPENSE)

    services.categories.update(ocio, "Salidas", "#abcdef")

    updated = services.categories.get(ocio)
    assert (updated.name, updated.color) == ("Salidas", "#abcdef")


def test_system_category_cannot_be_edited_or_deleted(services):
    otros = category_id(services, "Otros", EXPENSE)

    with pytest.raises(ValidationError):
        services.categories.update(otros, "Varios", "#000000")
    with pytest.raises(ValidationError):
        services.categories.delete(otros)


@pytest.mark.parametrize(("name", "kind"), [("Otros", EXPENSE), ("Reembolsos", INCOME)])
def test_a_fixed_category_can_change_its_color(services, name, kind):
    """Nodus relies on the name of a system category, not on its color."""
    fixed = category_id(services, name, kind)

    services.categories.recolor(fixed, "#123456")

    recolored = services.categories.get(fixed)
    assert (recolored.name, recolored.color) == (name, "#123456")


def test_delete_moves_transactions_of_category_and_subcategories_to_otros(services, pesos):
    viajes = services.categories.create("Viajes", EXPENSE, "#123456")
    hoteles = services.categories.create("Hoteles", EXPENSE, "#654321", parent_id=viajes.id)
    in_parent = services.transactions.create(
        expense_draft(services, pesos.id, ars("10"), category_id=viajes.id)
    )
    in_child = services.transactions.create(
        expense_draft(services, pesos.id, ars("20"), category_id=hoteles.id)
    )

    services.categories.delete(viajes.id)

    otros = category_id(services, "Otros", EXPENSE)
    assert services.transactions.get(in_parent.id).category_id == otros
    assert services.transactions.get(in_child.id).category_id == otros
    assert "Viajes" not in names(services, EXPENSE)
    assert "Hoteles" not in names(services, EXPENSE)


def test_category_tree_nests_subcategories(services):
    viajes = services.categories.create("Viajes", EXPENSE, "#123456")
    services.categories.create("Hoteles", EXPENSE, "#654321", parent_id=viajes.id)
    services.categories.create("Aéreos", EXPENSE, "#654321", parent_id=viajes.id)

    tree = services.categories.category_tree(EXPENSE)

    assert [node.category.name for node in tree][-3:] == ["Viajes", "Vivienda", "Otros"]
    viajes_node = next(node for node in tree if node.category.id == viajes.id)
    assert [child.name for child in viajes_node.children] == ["Aéreos", "Hoteles"]
    assert all(not node.category.is_subcategory for node in tree)


def test_transaction_count_includes_subcategories(services, pesos):
    viajes = services.categories.create("Viajes", EXPENSE, "#123456")
    hoteles = services.categories.create("Hoteles", EXPENSE, "#654321", parent_id=viajes.id)
    for category in (viajes, hoteles, hoteles):
        services.transactions.create(
            expense_draft(services, pesos.id, ars("10"), category_id=category.id)
        )

    assert services.categories.transaction_count(viajes.id) == 3
    assert services.categories.transaction_count(hoteles.id) == 2


@pytest.mark.parametrize("typed", ["Cómida", "COMIDA", "  comida "])
def test_a_name_that_differs_only_in_case_or_accents_is_the_same(services, typed):
    services.categories.create("Comida", EXPENSE, "#000000")
    with pytest.raises(ValidationError, match="Ya existe"):
        services.categories.create(typed, EXPENSE, "#000000")


def test_the_same_name_is_fine_in_the_other_kind_or_under_another_parent(services):
    viajes = services.categories.create("Viajes", EXPENSE, "#000000")
    services.categories.create("Otros gastos", EXPENSE, "#000000", parent_id=viajes.id)
    services.categories.create("Viajes", INCOME, "#000000")
    services.categories.create("Ocio", EXPENSE, "#000000", parent_id=viajes.id)


def test_renaming_a_category_to_its_own_name_with_accents_is_fine(services):
    comida = services.categories.create("Comida", EXPENSE, "#000000")
    services.categories.update(comida.id, "Cómida", "#000000")
    assert services.categories.get(comida.id).name == "Cómida"


class TestRefundsCategory:
    """Linking a refund to its expense relies on it, so it stays as it is, like «Otros»."""

    def test_it_is_found_by_its_mark(self, services):
        refunds = services.categories.refunds_category()
        assert (refunds.name, refunds.kind, refunds.is_fixed) == ("Reembolsos", INCOME, True)

    @pytest.mark.parametrize("change", ["rename", "delete", "subcategory"])
    def test_it_cannot_change(self, services, change):
        refunds = services.categories.refunds_category()
        with pytest.raises(ValidationError):
            if change == "rename":
                services.categories.update(refunds.id, "Devoluciones", refunds.color)
            elif change == "delete":
                services.categories.delete(refunds.id)
            else:
                services.categories.create("Amigos", INCOME, "#000000", parent_id=refunds.id)
        assert services.categories.refunds_category() == refunds


def test_a_new_database_in_english_names_its_categories_in_english(english, services):
    expenses = names(services, TransactionType.EXPENSE)

    assert "Groceries" in expenses and "Housing" in expenses
    assert expenses[-1] == "Other"
    assert "Refunds" in names(services, TransactionType.INCOME)


def test_a_database_already_used_keeps_the_names_it_has(database, english):
    """Opened again in English, the categories the user knew keep their Spanish names;
    only the fixed ones, which Nodus names, follow the language."""
    path = database.path
    database.close()
    reopened = Database.open(path)
    try:
        services = services_for(reopened)
        assert "Vivienda" in names(services, TransactionType.EXPENSE)
        assert names(services, TransactionType.EXPENSE)[-1] == "Other"
        assert "Refunds" in names(services, TransactionType.INCOME)
    finally:
        reopened.close()


def test_in_spanish_a_fixed_category_keeps_the_name_the_database_has(services, database):
    """Before migration 012, the refunds mark went to the category the user had renamed."""
    with database.transaction() as connection:
        connection.execute("UPDATE categories SET name = 'Devoluciones' WHERE is_refunds = 1")

    assert "Devoluciones" in names(services, TransactionType.INCOME)


class TestMerge:
    """Merging is deleting into a category the user chose instead of «Otros»."""

    def test_moves_movements_charges_and_payee_defaults_then_deletes(self, services, pesos):
        ocio, ropa = (category_id(services, name, EXPENSE) for name in ("Ocio", "Ropa"))
        services.transactions.create(
            expense_draft(services, pesos.id, ars("10"), category_id=ocio, payee_name="Cine")
        )
        services.recurring.create(charge_draft(services, pesos.id, ars("5"), category_id=ocio))
        cine = services.payees.find("Cine")
        services.payees.update(cine.id, "Cine", ocio)

        services.categories.merge(ocio, ropa)

        assert "Ocio" not in names(services, EXPENSE)
        assert services.categories.transaction_count(ropa) == 1
        assert [c.category_id for c in services.recurring.list_charges()] == [ropa]
        assert services.payees.get(cine.id).default_category_id == ropa

    def test_undoing_puts_everything_back_as_it_was(self, services, database, pesos):
        ocio, ropa = (category_id(services, name, EXPENSE) for name in ("Ocio", "Ropa"))
        services.transactions.create(
            expense_draft(services, pesos.id, ars("10"), category_id=ocio, payee_name="Cine")
        )
        services.transactions.create(expense_draft(services, pesos.id, ars("7"), category_id=ropa))
        services.recurring.create(charge_draft(services, pesos.id, ars("5"), category_id=ocio))
        services.payees.update(services.payees.find("Cine").id, "Cine", ocio)
        services.budgets.set_limit(ocio, Month(2026, 11), ars("100"))
        tables = ("categories", "transactions", "recurring_charges", "payees", "budget_limits")
        before = table_rows(database, *tables)

        services.categories.merge(ocio, ropa)
        services.undo.undo()

        assert table_rows(database, *tables) == before

    def test_the_target_without_a_budget_takes_the_merged_one(self, services, database):
        ocio, ropa, salud = (category_id(services, n, EXPENSE) for n in ("Ocio", "Ropa", "Salud"))
        services.budgets.set_limit(ocio, Month(2026, 11), ars("100"))
        services.budgets.set_limit(salud, Month(2026, 11), ars("300"))
        before = table_rows(database, "budget_limits")

        services.categories.merge_many([ocio, salud], ropa)

        assert services.budgets.limits_on(Month(2026, 11)) == {ropa: ars("100")}
        services.undo.undo()
        assert table_rows(database, "budget_limits") == before

    def test_a_target_keeps_its_own_budget(self, services):
        ocio, ropa = (category_id(services, n, EXPENSE) for n in ("Ocio", "Ropa"))
        services.budgets.set_limit(ocio, Month(2026, 11), ars("100"))
        services.budgets.set_limit(ropa, Month(2026, 11), ars("50"))

        services.categories.merge(ocio, ropa)

        assert services.budgets.limits_on(Month(2026, 11)) == {ropa: ars("50")}

    def test_not_undone_once_another_category_took_its_name(self, services, pesos):
        ocio, ropa = (category_id(services, name, EXPENSE) for name in ("Ocio", "Ropa"))
        services.categories.merge(ocio, ropa)
        services.categories.create("ocio", EXPENSE, "#000000")

        with pytest.raises(UndoError, match="Ya hay otra categoría «Ocio»"):
            services.undo.undo()

    def test_not_undone_once_a_moved_movement_moved_on(self, services, pesos):
        ocio, ropa = (category_id(services, name, EXPENSE) for name in ("Ocio", "Ropa"))
        moved = services.transactions.create(
            expense_draft(services, pesos.id, ars("10"), category_id=ocio)
        )
        services.categories.merge(ocio, ropa)
        services.categories.delete(ropa)  # its movements go to «Otros»

        with pytest.raises(UndoError):
            services.undo.undo()
        assert services.transactions.get(moved.id).category_id != ocio

    def test_targets_are_the_other_managed_categories_of_its_kind(self, services):
        vivienda = category_id(services, "Vivienda", EXPENSE)
        alquiler = services.categories.create("Alquiler", EXPENSE, "#000000", vivienda)

        targets = [c.name for c in services.categories.merge_targets(vivienda)]

        assert "Vivienda" not in targets
        assert "Alquiler" not in targets  # its own subcategory
        assert "Otros" not in targets
        assert "Sueldo" not in targets
        assert "Vivienda" in [c.name for c in services.categories.merge_targets(alquiler.id)]

    def test_a_category_with_subcategories_or_of_the_system_cannot_merge(self, services):
        vivienda = category_id(services, "Vivienda", EXPENSE)
        services.categories.create("Alquiler", EXPENSE, "#000000", vivienda)
        otros = next(c for c in services.categories.list_categories(EXPENSE) if c.is_system)
        ocio = category_id(services, "Ocio", EXPENSE)

        assert not services.categories.can_merge(vivienda)
        assert not services.categories.can_merge(otros.id)
        assert services.categories.can_merge(ocio)
        with pytest.raises(ValidationError):
            services.categories.merge(vivienda, ocio)
        with pytest.raises(ValidationError):
            services.categories.merge(otros.id, ocio)

    def test_mergeable_ids_answer_can_merge_for_every_category_at_once(self, services):
        vivienda = category_id(services, "Vivienda", EXPENSE)
        alquiler = services.categories.create("Alquiler", EXPENSE, "#000000", vivienda)
        sueldo = category_id(services, "Sueldo", INCOME)
        # Income keeps a single category of the user's: it has nowhere to go.
        others = [c.id for c in services.categories.list_categories(INCOME) if not c.is_fixed]
        services.categories.delete_many([i for i in others if i != sueldo])

        mergeable = services.categories.mergeable_ids()

        assert alquiler.id in mergeable
        assert category_id(services, "Ocio", EXPENSE) in mergeable
        assert vivienda not in mergeable  # it has a subcategory
        assert sueldo not in mergeable  # alone in its kind
        assert not {c.id for c in services.categories.list_categories() if c.is_fixed} & mergeable
        assert mergeable == {
            c.id
            for c in services.categories.list_categories()
            if services.categories.can_merge(c.id)
        }

    def test_only_into_a_category_of_its_kind(self, services):
        ocio = category_id(services, "Ocio", EXPENSE)
        sueldo = category_id(services, "Sueldo", INCOME)

        with pytest.raises(ValidationError):
            services.categories.merge(ocio, sueldo)
        with pytest.raises(ValidationError):
            services.categories.merge(ocio, ocio)


class TestSeveral:
    def test_deleting_a_parent_with_its_chosen_subcategory_takes_one_copy(
        self, services, pesos, monkeypatch
    ):
        vivienda = category_id(services, "Vivienda", EXPENSE)
        alquiler = services.categories.create("Alquiler", EXPENSE, "#000000", vivienda)
        ocio = category_id(services, "Ocio", EXPENSE)
        for category in (alquiler.id, ocio):
            services.transactions.create(
                expense_draft(services, pesos.id, ars("10"), category_id=category)
            )
        copies: list[datetime] = []
        monkeypatch.setattr(services.backups, "create_before_delete", copies.append)
        assert services.categories.transactions_in([vivienda, alquiler.id, ocio]) == 2

        services.categories.delete_many([vivienda, alquiler.id, ocio])

        assert not {"Vivienda", "Alquiler", "Ocio"} & set(names(services, EXPENSE))
        otros = next(c for c in services.categories.list_categories(EXPENSE) if c.is_system)
        assert services.categories.transaction_count(otros.id) == 2
        assert len(copies) == 1

    def test_merging_several_into_one_of_them(self, services, pesos):
        ocio, ropa, salud = (category_id(services, n, EXPENSE) for n in ("Ocio", "Ropa", "Salud"))
        for category in (ocio, ropa):
            services.transactions.create(
                expense_draft(services, pesos.id, ars("10"), category_id=category)
            )

        services.categories.merge_many([ocio, ropa, salud], ropa)

        assert "Ropa" in names(services, EXPENSE)
        assert not {"Ocio", "Salud"} & set(names(services, EXPENSE))
        assert services.categories.transaction_count(ropa) == 2

    def test_which_can_merge_together(self, services):
        ocio, ropa = category_id(services, "Ocio", EXPENSE), category_id(services, "Ropa", EXPENSE)
        sueldo = category_id(services, "Sueldo", INCOME)
        vivienda = category_id(services, "Vivienda", EXPENSE)
        services.categories.create("Alquiler", EXPENSE, "#000000", vivienda)

        assert services.categories.can_merge_together([ocio, ropa])
        assert not services.categories.can_merge_together([ocio])
        assert not services.categories.can_merge_together([ocio, sueldo])  # two kinds
        assert not services.categories.can_merge_together([ocio, vivienda])  # subcategories
