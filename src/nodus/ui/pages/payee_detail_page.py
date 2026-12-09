"""The page about one payee: its figures, usual category, months and every movement."""

from __future__ import annotations

from nodus.i18n import N_
from nodus.models.transaction import TransactionType
from nodus.models.transaction_filter import TransactionFilter
from nodus.services.classification.payee_service import PayeeSummary
from nodus.services.container import Services
from nodus.ui.actions.payees import delete_payees
from nodus.ui.dialogs.payee_dialogs import MergePayeeDialog, PayeeDialog
from nodus.ui.dialogs.transaction_dialog import TransactionStart
from nodus.ui.event_bus import EventBus
from nodus.ui.navigation import DetailId
from nodus.ui.pages.base.summary_detail_page import NO_MOVEMENTS, SummaryDetailPage
from nodus.ui.theme.theme_manager import ThemeManager
from nodus.ui.widgets.tables.transaction_table import Omit


class PayeeDetailPage(SummaryDetailPage[PayeeSummary]):
    """A payee with the category used most with it; its bars count what was paid to it,
    or what it paid when it pays the user, in that category's color. Deleting it keeps its
    movements."""

    CAPTIONS = (N_("Categoría habitual"),)
    OMIT = Omit.PAYEE

    def __init__(
        self, services: Services, event_bus: EventBus, theme_manager: ThemeManager
    ) -> None:
        super().__init__(DetailId.PAYEE, services, event_bus, theme_manager)

    def load_summary(self, item_id: int) -> PayeeSummary:
        return self._services.payees.summary(item_id, self.recent())

    def name(self, summary: PayeeSummary) -> str:
        return summary.payee.name

    def criteria(self, summary: PayeeSummary) -> TransactionFilter:
        return TransactionFilter(payee_id=summary.payee.id)

    def extra_figures(self, summary: PayeeSummary) -> list[str]:
        category = summary.top_category
        return [category.name if category else NO_MOVEMENTS]

    def reads_as_income(self, summary: PayeeSummary) -> bool:
        return summary.kind is TransactionType.INCOME

    def bar_color(self, summary: PayeeSummary) -> str:
        category = summary.top_category
        return category.color if category else super().bar_color(summary)

    def transaction_start(self, summary: PayeeSummary) -> TransactionStart:
        return TransactionStart(payee=summary.payee.name)

    def has_others(self) -> bool:
        return len(self._services.payees.list_payees()) > 1

    def edit_item(self, summary: PayeeSummary) -> None:
        PayeeDialog(self._services, self._event_bus, summary.payee, parent=self.window()).exec()

    def merge_item(self, summary: PayeeSummary) -> None:
        MergePayeeDialog(
            self._services, self._event_bus, [summary.payee], parent=self.window()
        ).exec()

    def delete_item(self, summary: PayeeSummary) -> bool:
        return delete_payees(self.window(), self._services, self._event_bus, [summary])
