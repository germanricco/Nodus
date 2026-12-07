"""«Revisar datos»: the rules the services keep when saving, checked over the data already
saved, each told so the user knows what is wrong and how to put it right.

It only reports. Fixing a row on its own could move a balance the user trusts, so the
user does it from the usual screens, or brings back a copy.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from nodus.database.data_check import CHECKS, REFUNDS, ProblemRow
from nodus.database.database import DamagedDatabaseError, Database
from nodus.i18n import N_, _

DAMAGED_FILE = "damaged_file"

_EDIT = N_("Ábrelo desde su página y corrígelo o elimínalo.")
_RESTORE = N_("Si no sabes de dónde salió, restaura una copia de antes de que pasara.")


@dataclass(frozen=True)
class DataRule:
    """A rule over the saved data, told for people: what breaks it and how to fix it."""

    key: str
    title: str
    how_to_fix: str


@dataclass(frozen=True)
class DataProblem:
    """The rows that break ``rule``; none when the problem is the whole file."""

    rule: DataRule
    rows: list[ProblemRow]


def _rule(key: str, title: str, how_to_fix: str = _EDIT) -> DataRule:
    return DataRule(key, title, how_to_fix)


RULES: dict[str, DataRule] = {
    rule.key: rule
    for rule in (
        _rule(
            DAMAGED_FILE,
            N_("El archivo de datos está dañado"),
            N_("Restaura la copia más reciente desde «Restaurar copia…»."),
        ),
        _rule(
            "missing_references",
            N_("Registros que apuntan a algo que ya no existe"),
            _RESTORE,
        ),
        _rule("amount_out_of_range", N_("Montos demasiado grandes o con centavos de más")),
        _rule("date_out_of_range", N_("Fechas que no son válidas")),
        _rule(
            "category_of_other_kind",
            N_("Gastos en una categoría de ingresos, o al revés"),
            N_("Edítalo y elige una categoría de su tipo."),
        ),
        _rule("refund_of_non_expense", N_("Reembolsos de algo que no es un gasto")),
        _rule(
            "refunds_exceed_expense",
            N_("Gastos con más reembolsos que su monto"),
            N_("Revisa sus reembolsos: corrige el monto de alguno o elimina el que sobra."),
        ),
        _rule(
            "transfer_legs",
            N_("Transferencias incompletas"),
            N_("Elimínala y vuelve a anotarla."),
        ),
        _rule(
            "transfer_amounts",
            N_("Transferencias que sacan un monto y ponen otro en la misma moneda"),
            N_("Edítala y corrige el monto."),
        ),
        _rule(
            "transfer_leg_extras",
            N_("Transferencias con beneficiario, reembolso o cuota"),
            N_("Elimínala y vuelve a anotarla."),
        ),
        _rule(
            "installment_plan_rows",
            N_("Compras en cuotas cuyas cuotas no suman el total"),
            N_("Edita la compra desde cualquiera de sus cuotas y guárdala de nuevo."),
        ),
        _rule(
            "category_tree",
            N_("Categorías en un lugar que no corresponde"),
            N_("En Categorías, edítala y elige otra categoría principal, o ninguna."),
        ),
        _rule(
            "system_categories",
            N_("Falta una categoría que Nodus necesita"),
            _RESTORE,
        ),
        _rule(
            "duplicate_names",
            N_("Nombres repetidos"),
            N_("Cambia el nombre de uno de los dos."),
        ),
        _rule(
            "stale_names",
            N_("Beneficiarios, etiquetas o grupos que no se encuentran al buscarlos"),
            N_("Edítalo y guárdalo de nuevo, con un nombre que tenga letras o números."),
        ),
        _rule(
            "budget_category",
            N_("Presupuestos en una subcategoría o en una categoría de ingresos"),
            N_("En Presupuestos, quítalo y ponlo en una categoría principal de gastos."),
        ),
        _rule(
            "goal_accounts",
            N_("Metas sin cuentas, con una tarjeta o con más del 100 % de una cuenta"),
            N_("Edita la meta y revisa sus cuentas y porcentajes."),
        ),
        _rule(
            "value_adjustment_account",
            N_("Cambios de valor en una cuenta que no es de ahorro ni de inversión"),
            _EDIT,
        ),
        _rule(
            "recurring_charge_rules",
            N_("Recurrentes con una categoría de ingresos o en otra moneda que su cuenta"),
            N_("En Recurrentes, edítalo y corrige la categoría o la cuenta."),
        ),
        _rule(
            "exchange_rate_value",
            N_("Cotizaciones que no son un número mayor que cero"),
            N_("Vuelve a cargar la cotización de ese día."),
        ),
    )
}

# What ``system_categories`` names by key, said for people.
_MISSING = {
    "expense": N_("Otros (gastos)"),
    "income": N_("Otros (ingresos)"),
    REFUNDS: N_("Reembolsos"),
}


class DataCheckService:
    """Checks the saved data against ``RULES``, reading only."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def run(self) -> list[DataProblem]:
        """The rules some rows break, in the order of ``RULES``. A damaged file is the only
        problem told, since nothing read from it can be trusted."""
        try:
            self._database.check_integrity()
        except DamagedDatabaseError:
            return [DataProblem(RULES[DAMAGED_FILE], [])]
        connection = self._database.connection
        problems = []
        for key, check in CHECKS.items():
            rows = check(connection)
            if key == "system_categories":
                rows = [replace(row, label=_(_MISSING[row.label])) for row in rows]
            if rows:
                problems.append(DataProblem(RULES[key], rows))
        return problems


def report(problems: list[DataProblem]) -> str:
    """What «Enviar reporte» sends: which rules failed and on how many rows. Never the rows
    themselves, which carry names, days and amounts."""
    lines = [f"{problem.rule.key}: {len(problem.rows)}" for problem in problems]
    return "data_check\n" + "\n".join(lines)
