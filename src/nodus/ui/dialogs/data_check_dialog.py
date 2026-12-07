"""What «Revisar datos» found: each rule some rows break, a few of those rows, and how to
put them right, with «Enviar reporte» for a problem the user cannot explain."""

from __future__ import annotations

from html import escape
from typing import cast

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from nodus.i18n import N_, _
from nodus.links import bug_report_url
from nodus.services.backups.data_check import DataProblem, report
from nodus.ui.browser import open_url
from nodus.ui.dialogs.user_error import UserErrorDialog
from nodus.ui.theme.design import Layout, Space
from nodus.ui.widgets.style import scrolling, secondary_button

MOST_EXAMPLES = 5
WHAT = N_("Hay problemas en tus datos")
HOW = N_(
    "Nodus no cambió nada. Abajo está qué encontró y cómo arreglarlo. Si no sabes de dónde"
    " salió, envía el reporte: dice qué reglas fallaron, nunca tus datos."
)


def problems_html(problems: list[DataProblem]) -> str:
    """Each problem: its rule, how many rows, the first ``MOST_EXAMPLES`` and the fix."""
    blocks = []
    for problem in problems:
        rows = problem.rows
        lines = [f"<b>{escape(_(problem.rule.title))}</b>"]
        lines += [f"· {escape(row.label)}" for row in rows[:MOST_EXAMPLES] if row.label]
        if len(rows) > MOST_EXAMPLES:
            lines.append(escape(_("y {count} más").format(count=len(rows) - MOST_EXAMPLES)))
        lines.append(f"<i>{escape(_(problem.rule.how_to_fix))}</i>")
        blocks.append("<br>".join(lines))
    return "<br><br>".join(blocks)


class DataCheckDialog(UserErrorDialog):
    """The problems found, in a list that scrolls when long."""

    def __init__(self, problems: list[DataProblem], parent: QWidget | None = None) -> None:
        super().__init__(_("Revisar datos"), _(WHAT), _(HOW), parent=parent)
        self.list_label = QLabel(problems_html(problems))
        self.list_label.setTextFormat(Qt.TextFormat.RichText)
        self.list_label.setWordWrap(True)
        self.list_label.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.list_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.list_label.setObjectName("ProblemList")
        self._scroll = scrolling(self.list_label, horizontal=False)
        self._scroll.viewport().setObjectName("ProblemList")
        # As tall as the list at the dialog's width, up to a height past which it scrolls.
        width = Layout.MESSAGE_MIN_WIDTH - 2 * Space.XXL
        needed = self.list_label.heightForWidth(width)
        self._scroll.setFixedHeight(min(needed, Layout.PROBLEM_LIST_MAX_HEIGHT))
        layout = cast(QVBoxLayout, self.layout())
        layout.insertWidget(layout.indexOf(self.detail), self._scroll)
        self.report_button = secondary_button(
            _("Enviar reporte"), lambda: open_url(bug_report_url(report(problems)))
        )
        self.report_button.setToolTip(
            _("Abre el formulario de comentarios con el reporte; lo lees antes de enviarlo")
        )
        self.buttons.insertWidget(self.buttons.indexOf(self.close_button), self.report_button)
