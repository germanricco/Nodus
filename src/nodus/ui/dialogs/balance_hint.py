"""The balance of an account under where it is chosen, and what the movement makes it."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtWidgets import QLabel

from nodus.i18n import _
from nodus.models.account import Account
from nodus.models.identity import saved_id
from nodus.models.money import Money
from nodus.models.transaction import Transaction
from nodus.services.accounts.account_service import AccountService
from nodus.services.app.settings_service import SettingsService
from nodus.ui.text.formatting import unbroken
from nodus.ui.widgets.money_label import amount_text
from nodus.ui.widgets.style import style_as_hint


class BalanceHint(QLabel):
    """«Saldo: $ 848.460,85 → $ 823.560,85»: today's balance, the one the bank shows, and
    how it ends up with what is typed; «quedará» when part of the movement is still to
    come. When nothing changes, as when editing without touching the amount, the balance
    is said once."""

    def __init__(self, accounts: AccountService, settings: SettingsService) -> None:
        super().__init__()
        style_as_hint(self)
        self._accounts = accounts
        self._settings = settings

    def show_change(
        self,
        account: Account,
        change: Money | None,
        replaced: Sequence[Transaction],
        still_to_come: bool,
    ) -> None:
        """Says what ``change`` does to ``account`` (None while there is no amount yet).
        ``replaced`` are the movements being edited, which today's balance already has."""
        preview = self._accounts.balance_preview(
            saved_id(account), change or Money.zero(account.currency), replaced
        )
        hidden = self._settings.amounts_hidden()
        now = unbroken(amount_text(preview.now, hidden))
        after = unbroken(amount_text(preview.after, hidden))
        if change is None or preview.after == preview.now:
            self.setText(_("Saldo: {now}").format(now=now))
        elif still_to_come:
            self.setText(_("Saldo: {now} → quedará {after}").format(now=now, after=after))
        else:
            self.setText(_("Saldo: {now} → {after}").format(now=now, after=after))
