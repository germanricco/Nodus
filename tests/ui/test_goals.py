from datetime import date
from decimal import Decimal

import pytest
from boxes import saying_yes
from factories import TODAY, ars, expense_draft, in_view, income_draft, usd
from menus import run_action, texts
from PySide6.QtCore import Qt

from nodus.models.account import AccountType
from nodus.models.currency import Currency
from nodus.models.goal import Goal, GoalProgress, GoalShare, GoalState
from nodus.models.period import Month
from nodus.services.app.notification_service import NoticeKind
from nodus.services.planning.goal_service import GoalDraft
from nodus.ui.dialogs import confirm as confirm_dialog
from nodus.ui.dialogs.goal_dialog import GoalDialog, ShareRow
from nodus.ui.navigation import DetailId, PageId
from nodus.ui.pages import accounts_page, goals_page
from nodus.ui.pages.accounts_page import AccountsPage
from nodus.ui.pages.goals_page import GoalsPage
from nodus.ui.widgets.charts.goal_bar import goal_sentence
from nodus.ui.widgets.money_label import month_change_text


@pytest.fixture
def page(qtbot, services, event_bus, theme_manager) -> GoalsPage:
    goals = GoalsPage(services, event_bus, theme_manager)
    qtbot.addWidget(goals)
    in_view(goals, event_bus, theme_manager)
    goals.refresh()
    return goals


def make_goal(services, account, percent=100, target="2000", on=date(2027, 3, 31), name="Viaje"):
    draft = GoalDraft(name, usd(target), on, (GoalShare(account.id, percent),))
    return services.goals.create(draft, TODAY)


def share_row(dialog: GoalDialog, account_id: int) -> ShareRow:
    """The row of ``account_id`` in the dialog's shares, which the test knows is there."""
    row = dialog.shares_input.row_for(account_id)
    assert row is not None
    return row


def progress(state, eta=None, needed="295", remaining="1180"):
    return GoalProgress(
        state, usd("2000"), usd("820"), usd(remaining), usd(needed) if needed else None,
        usd("300"), eta, usd("20"),
    )  # fmt: skip


GOAL = Goal(1, "Viaje", usd("2000"), date(2027, 3, 31), (GoalShare(1, 100),))


class TestSentences:
    @pytest.mark.parametrize(
        ("state", "eta", "expected"),
        [
            (
                GoalState.ON_TRACK,
                Month(2027, 2),
                "Vas bien: a este ritmo llegas en febrero de 2027.",
            ),
            (
                GoalState.BEHIND,
                Month(2027, 8),
                "A este ritmo llegas en agosto de 2027, 5 meses tarde. "
                "Para llegar a tiempo hacen falta US$\xa0295,00 por mes.",
            ),
            (
                GoalState.BEHIND,
                None,
                "Tu ahorro no viene creciendo en los últimos meses. "
                "Para llegar a tiempo hacen falta US$\xa0295,00 por mes.",
            ),
            (
                GoalState.OVERDUE,
                None,
                "La fecha pasó y faltan US$\xa01.180,00. Cambia la fecha o el objetivo.",
            ),
            (
                GoalState.NO_HISTORY,
                None,
                "Todavía no hay 3 meses para medir tu ritmo. "
                "Para llegar a tiempo hacen falta US$\xa0295,00 por mes.",
            ),
            (GoalState.REACHED, None, "Alcanzada."),
        ],
    )
    def test_each_state_says_where_it_stands(self, state, eta, expected):
        assert goal_sentence(GOAL, progress(state, eta)) == expected

    def test_without_a_date(self):
        sentence = goal_sentence(GOAL, progress(GoalState.NO_DATE, Month(2027, 6), needed=None))

        assert sentence == "A este ritmo llegas en junio de 2027."

    def test_reached_on_a_day(self):
        reached = Goal(1, "Viaje", usd("2000"), None, (), reached_on=date(2027, 3, 12))

        assert goal_sentence(reached, progress(GoalState.REACHED)) == "Alcanzada el 12/03/2027."

    def test_hidden_amounts_keep_the_percent(self):
        shown = progress(GoalState.OVERDUE)

        assert "••••" in goal_sentence(GOAL, shown, hidden=True)


class TestPage:
    def test_empty_offers_to_add_one(self, page):
        assert page.cards == []
        assert page.create_button.text() == "Agregar meta"

    def test_followed_goals_share_a_grid_and_the_archived_fold_apart(self, services, page, savings):
        """The reached goal goes after the one still followed, in the same grid; the
        archived one under its own title, which folds it and remembers it."""
        archived = make_goal(services, savings, 100, name="Auto")
        services.goals.set_archived(archived.id, True)  # which frees the account
        make_goal(services, savings, 40, target="100", name="Regalo")
        make_goal(services, savings, 60)
        page.refresh()

        assert [card.goal.name for card in page.cards] == ["Viaje", "Regalo", "Auto"]
        assert page.archived.toggle.text() == "ARCHIVADAS (1)  ▾"
        assert page.archived.content.cards[0].goal.name == "Auto"

        page.archived.toggle.click()
        assert services.settings.archive_folded("goals")
        assert not page.archived.content.isVisibleTo(page)
        page.refresh()
        assert page.archived.toggle.text() == "ARCHIVADAS (1)  ▸"
        assert not page.archived.content.isVisibleTo(page)

    def test_a_card_says_how_far_it_got_and_by_when(self, services, page, savings):
        make_goal(services, savings)
        page.refresh()

        [card] = page.cards
        assert card.context_label.text() == "Ahorro (100\xa0%) · para marzo de 2027"
        assert card.saved_label.text() == "US$\xa0500,00"
        assert card.target_label.text() == "de US$\xa02.000,00"
        assert card.percent_label.text() == "25\xa0%"
        assert card.pill.text() == "Atrasada"  # nothing saved since January

    def test_without_a_rate_it_offers_to_load_it(self, services, page, savings):
        pesos = services.accounts.create("Banco", AccountType.BANK, Currency.ARS, ars("1000"))
        services.goals.create(
            GoalDraft("Viaje", usd("2000"), None, (GoalShare(pesos.id, 100),)), TODAY
        )
        page.refresh()

        [card] = page.cards
        assert card.pill.text() == "Sin cotización"
        assert card.saved_label.text() == "—"
        assert card.rate_button.isVisibleTo(card)

    def test_grows_with_the_balance(self, services, event_bus, page, savings):
        make_goal(services, savings)
        services.transactions.create(income_draft(services, savings.id, usd("500"), on=TODAY))
        event_bus.transactions_changed.emit()

        assert page.cards[0].saved_label.text() == "US$\xa01.000,00"

    def test_hidden_amounts(self, services, event_bus, page, savings):
        make_goal(services, savings)
        services.settings.set_amounts_hidden(True)
        event_bus.amounts_hidden_changed.emit(True)

        card = page.cards[0]
        assert (card.saved_label.text(), card.target_label.text()) == (
            "US$\xa0••••",
            "de US$\xa0••••",
        )
        assert card.percent_label.text() == "25\xa0%"

    def test_archive_and_delete(self, monkeypatch, services, page, savings):
        goal = make_goal(services, savings)
        page.refresh()
        page.toggle_archived(page.cards[0].goal)
        assert services.goals.get(goal.id).is_archived

        texts: list[str] = []
        monkeypatch.setattr(confirm_dialog, "confirm", saying_yes(texts))
        page.delete(services.goals.get(goal.id))

        assert services.goals.list_goals() == []
        assert "Las cuentas y sus movimientos no se tocan." in texts[0]
        assert services.accounts.balance(savings.id, TODAY) == usd("500")


class TestDialog:
    def dialog(self, qtbot, services, event_bus, **kwargs) -> GoalDialog:
        dialog = GoalDialog(services, event_bus, **kwargs)
        qtbot.addWidget(dialog)
        return dialog

    def test_creates_a_goal(self, qtbot, services, event_bus, savings):
        dialog = self.dialog(qtbot, services, event_bus)
        dialog.name_input.setText("Viaje")
        dialog.currency_input.setCurrentIndex(dialog.currency_input.findData(Currency.USD))
        dialog.target_input.line_edit.setText("2.000")
        share_row(dialog, savings.id).check.setChecked(True)

        with qtbot.waitSignal(event_bus.goals_changed):
            qtbot.mouseClick(dialog.save_button, Qt.MouseButton.LeftButton)

        [goal] = services.goals.list_goals()
        assert (goal.name, goal.target, goal.target_date) == ("Viaje", usd("2000"), None)
        assert goal.shares == (GoalShare(savings.id, 100),)

    def test_says_what_each_account_adds_and_what_it_takes(
        self, qtbot, services, event_bus, savings
    ):
        dialog = self.dialog(qtbot, services, event_bus)
        dialog.currency_input.setCurrentIndex(dialog.currency_input.findData(Currency.USD))
        dialog.target_input.line_edit.setText("2500")
        dialog.dated_input.setChecked(True)
        dialog.date_input.set_day(date(2027, 3, 31))
        row = share_row(dialog, savings.id)
        row.check.setChecked(True)
        row.percent_input.setText("50")

        assert row.hint.text() == "aporta US$\xa0250,00 hoy"
        assert dialog.summary_label.text() == (
            "Para llegar a US$\xa02.500,00 en marzo de 2027 hacen falta unos US$\xa0562,50 por mes."
        )

    def test_says_how_much_of_an_account_is_free(self, qtbot, services, event_bus, savings):
        make_goal(services, savings, 60)

        dialog = self.dialog(qtbot, services, event_bus)

        row = share_row(dialog, savings.id)
        assert row.hint.text() == "quedan 40\xa0% libres"
        assert row.percent_input.text() == "40"

    def test_a_ticked_account_offers_the_part_that_covers_the_target(
        self, qtbot, services, event_bus, savings
    ):
        dialog = self.dialog(qtbot, services, event_bus)
        dialog.currency_input.setCurrentIndex(dialog.currency_input.findData(Currency.USD))
        balance = services.accounts.balance(savings.id)
        dialog.target_input.line_edit.setText(str(balance.cents // 400))  # a quarter
        row = share_row(dialog, savings.id)

        row.check.setChecked(True)

        assert row.percent_input.text() == "25"
        assert dialog.summary_label.text() == "Ya está cubierta: tus cuentas ya suman el objetivo."

    def test_a_new_target_offers_again_unless_the_user_typed_a_part(
        self, qtbot, services, event_bus, savings
    ):
        dialog = self.dialog(qtbot, services, event_bus, account=savings)
        dialog.currency_input.setCurrentIndex(dialog.currency_input.findData(Currency.USD))
        balance = services.accounts.balance(savings.id)
        row = share_row(dialog, savings.id)
        assert row.percent_input.text() == "100"  # no target yet

        dialog.target_input.line_edit.setText(str(balance.cents // 200))  # a half
        assert row.percent_input.text() == "50"

        row.percent_input.clear()
        qtbot.keyClicks(row.percent_input, "70")  # the user's own part
        dialog.target_input.line_edit.setText(str(balance.cents // 400))
        row.check.setChecked(False)
        row.check.setChecked(True)

        assert row.percent_input.text() == "70"

    def test_too_much_of_an_account_shows_under_the_accounts(
        self, qtbot, services, event_bus, savings
    ):
        make_goal(services, savings, 60)
        dialog = self.dialog(qtbot, services, event_bus)
        dialog.name_input.setText("Auto")
        dialog.target_input.line_edit.setText("100")
        row = share_row(dialog, savings.id)
        row.check.setChecked(True)
        row.percent_input.setText("50")

        dialog.save_button.click()

        assert dialog.field_error(dialog.shares_input) == (
            "«Ahorro» ya tiene 60\xa0% en «Viaje»: quedan 40\xa0%."
        )

    def test_edits_keep_its_accounts(self, qtbot, services, event_bus, savings):
        goal = make_goal(services, savings, 60)

        dialog = self.dialog(qtbot, services, event_bus, goal=goal)
        dialog.target_input.line_edit.setText("3.000")
        dialog.save_button.click()

        updated = services.goals.get(goal.id)
        assert (updated.target, updated.shares) == (usd("3000"), (GoalShare(savings.id, 60),))
        assert updated.target_date == date(2027, 3, 31)

    def test_already_covered(self, qtbot, services, event_bus, savings):
        dialog = self.dialog(qtbot, services, event_bus, account=savings)
        dialog.currency_input.setCurrentIndex(dialog.currency_input.findData(Currency.USD))
        dialog.target_input.line_edit.setText("400")

        assert dialog.summary_label.text() == "Ya está cubierta: tus cuentas ya suman el objetivo."

    def test_other_currencies_need_a_rate(self, qtbot, services, event_bus, savings):
        dialog = self.dialog(qtbot, services, event_bus, account=savings)
        dialog.currency_input.setCurrentIndex(dialog.currency_input.findData(Currency.ARS))
        dialog.target_input.line_edit.setText("1.000.000")
        assert "cotización" in dialog.summary_label.text()

        services.exchange_rates.set_rate(TODAY, Decimal("1000"))
        dialog.target_input.line_edit.setText("2.000.000")

        assert share_row(dialog, savings.id).hint.text() == "aporta $\xa0500.000,00 hoy"


class TestFromAnAccount:
    def test_savings_accounts_offer_a_goal(
        self, qtbot, services, event_bus, theme_manager, savings
    ):
        services.accounts.create("Banco", AccountType.BANK, Currency.ARS, ars("0"))
        page = AccountsPage(services, event_bus, theme_manager)
        qtbot.addWidget(page)
        page.refresh()

        offers = {
            row.account.name: "Usar en una meta…" in [a.text for a in row.row_actions()]
            for row in page.findChildren(accounts_page.AccountRow)
        }

        assert offers == {"Ahorro": True, "Banco": False}

    def test_opens_the_form_with_the_account_ticked(
        self, monkeypatch, qtbot, services, event_bus, theme_manager, savings
    ):
        opened = []
        monkeypatch.setattr(GoalDialog, "exec", lambda dialog: opened.append(dialog))
        page = AccountsPage(services, event_bus, theme_manager)
        qtbot.addWidget(page)
        page.refresh()
        [row] = page.findChildren(accounts_page.AccountRow)

        next(a for a in row.row_actions() if a.text == "Usar en una meta…").callback()

        assert opened[0].shares_input.shares() == (GoalShare(savings.id, 100),)


def test_spending_lowers_it(services, savings):
    goal = make_goal(services, savings)
    services.transactions.create(expense_draft(services, savings.id, usd("100"), on=TODAY))

    assert services.goals.progress(goal, TODAY).saved == usd("400")


def notice_kinds(services, day) -> list[NoticeKind]:
    return [n.kind for n in services.notifications.notices(day)]


class TestDetail:
    @pytest.fixture
    def detail(self, window, services, savings):
        goal = make_goal(services, savings, 60, on=date(2030, 12, 31))
        page = window.detail(DetailId.GOAL)
        window.show_detail(DetailId.GOAL, goal.id)
        return page

    def test_a_click_on_the_card_opens_it(self, qtbot, window, services, savings):
        goal = make_goal(services, savings)
        window.show_page(PageId.GOALS)
        [card] = window.page(PageId.GOALS).cards

        qtbot.mouseClick(card, Qt.MouseButton.LeftButton)

        detail = window.detail(DetailId.GOAL)
        assert window.current_page is detail
        assert detail.title_label.text() == "Viaje"
        assert detail.goal.id == goal.id
        assert window.sidebar.nav_button(PageId.GOALS).isChecked()

    def test_figures_and_accounts(self, detail):
        assert detail.saved_label.text() == "US$\xa0300,00"
        assert detail.remaining_label.text() == "US$\xa01.700,00"
        assert detail.target_note.text() == "para diciembre de 2030"
        [row] = detail.account_rows
        assert row.counted_label.text() == "US$\xa0300,00"

    def test_the_chart_marks_the_target(self, detail):
        assert detail.chart.reference() == usd("2000").cents
        assert detail.chart.points()[-1].value == usd("300").cents

    def test_an_account_opens_its_page(self, window, detail, savings):
        detail.account_rows[0].clicked.emit()

        assert window.current_page is window.detail(DetailId.ACCOUNT)
        assert window.detail(DetailId.ACCOUNT).account.id == savings.id

    def test_deleting_goes_back_to_the_list(self, monkeypatch, window, services, detail):
        monkeypatch.setattr(confirm_dialog, "confirm", lambda *_args: True)

        detail.delete()

        assert services.goals.list_goals() == []
        assert window.current_page is window.page(PageId.GOALS)

    @pytest.mark.parametrize(
        ("change", "text"),
        [
            (usd("50"), "+US$\xa050,00 este mes"),
            (usd("-150"), "-US$\xa0150,00 este mes"),
            (usd("0"), "Sin cambios este mes"),
        ],
    )
    def test_this_months_change(self, change, text):
        assert month_change_text(change, hidden=False) == text


class TestAccountGoals:
    def test_an_account_names_the_goals_it_fills(self, window, services, savings):
        goal = make_goal(services, savings, 60)
        account_page = window.detail(DetailId.ACCOUNT)
        window.show_detail(DetailId.ACCOUNT, savings.id)

        assert account_page.goals_line.isVisible()
        [link] = [
            b for b in account_page.goals_line.findChildren(goals_page.QPushButton) if b.isVisible()
        ]
        assert link.text() == "Viaje (60\xa0%)"
        link.click()
        assert window.current_page is window.detail(DetailId.GOAL)
        assert window.detail(DetailId.GOAL).goal.id == goal.id

    def test_not_when_it_fills_none(self, window, savings):
        window.show_detail(DetailId.ACCOUNT, savings.id)

        assert not window.detail(DetailId.ACCOUNT).goals_line.isVisible()


class TestReachedNotice:
    def test_announced_once_until_seen(self, services, savings):
        today = date.today()
        goal = services.goals.create(
            GoalDraft("Viaje", usd("400"), None, (GoalShare(savings.id, 100),)), today
        )

        assert NoticeKind.GOAL_REACHED in notice_kinds(services, today)
        [notice] = [
            n for n in services.notifications.notices(today) if n.kind is NoticeKind.GOAL_REACHED
        ]
        assert notice.title == "Alcanzaste «Viaje»"
        services.goals.mark_seen(goal.id)
        assert NoticeKind.GOAL_REACHED not in notice_kinds(services, today)

    def test_ver_meta_opens_it_and_clears_the_bell(self, window, services, event_bus, savings):
        goal = services.goals.create(
            GoalDraft("Viaje", usd("400"), None, (GoalShare(savings.id, 100),)), date.today()
        )
        event_bus.goals_changed.emit()
        window.open_notifications()
        [row] = [
            r for r in window.notification_panel.rows if r.notice.kind is NoticeKind.GOAL_REACHED
        ]
        assert texts(row.row_actions()) == ["Ver meta", "Quitar el aviso"]

        run_action(row.row_actions(), "Ver meta")

        assert window.current_page is window.detail(DetailId.GOAL)
        assert services.goals.get(goal.id).reached_seen
        assert services.goals.get(goal.id).reached_on == date.today()


class TestBarsAcrossRefreshes:
    """Every refresh builds the rows anew; a bar starts where the one it replaces was."""

    def test_hiding_amounts_leaves_the_bar_still(
        self, qtbot, page, services, event_bus, animations
    ):
        account = services.accounts.create("Ahorro", AccountType.BANK, Currency.USD, usd("500"))
        make_goal(services, account)
        page.refresh()
        page.show()
        qtbot.waitUntil(lambda: page.cards[0].bar.progress == 1)

        services.settings.set_amounts_hidden(True)
        event_bus.amounts_hidden_changed.emit(True)

        assert page.cards[0].bar.progress == 1

    def test_a_new_figure_moves_from_the_old_one(
        self, qtbot, page, services, event_bus, animations
    ):
        account = services.accounts.create("Ahorro", AccountType.BANK, Currency.USD, usd("500"))
        make_goal(services, account)
        page.refresh()
        page.show()
        qtbot.waitUntil(lambda: page.cards[0].bar.progress == 1)

        services.transactions.create(income_draft(services, account.id, usd("500"), TODAY))
        event_bus.transactions_changed.emit()

        bar = page.cards[0].bar
        assert bar.progress < 1
        assert bar.shown_fraction == pytest.approx(0.25, abs=0.05)  # from 25 % toward 50 %
        qtbot.waitUntil(lambda: bar.progress == 1)
        assert bar.shown_fraction == 0.5
