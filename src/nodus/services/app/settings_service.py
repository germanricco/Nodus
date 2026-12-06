"""User preferences and facts about where the data lives."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from pathlib import Path

from nodus.config.paths import AppPaths, visible_path
from nodus.config.system import windows_animations_on
from nodus.database.database import Database
from nodus.database.repositories.settings_repository import SettingsRepository
from nodus.i18n import SOURCE_LANGUAGE, Language, language_from_code
from nodus.models.currency import HOME_CURRENCY, TOTAL_CURRENCIES, Currency
from nodus.models.palette import PALETTE

# How many recent colors the picker offers: one row with the «+».
RECENT_COLORS = 5
RECENT_COMMANDS = 5


class SettingsService:
    """Reads and saves preferences stored in the user's own database file.

    Keeping them in the database means they travel with the data when the file is copied
    to another computer.
    """

    THEME_KEY = "theme"
    LANGUAGE_KEY = "language"
    CHECK_UPDATES_KEY = "check_updates"
    RATE_SOURCE_KEY = "rate_source"
    LAST_ACCOUNT_KEY = "last_account_id"
    NET_WORTH_CURRENCY_KEY = "net_worth_currency"
    DISMISSED_VERSION_KEY = "dismissed_version"
    LAST_SEEN_VERSION_KEY = "last_seen_version"
    SIDEBAR_COLLAPSED_KEY = "sidebar_collapsed"
    ACCOUNTS_FOLDED_KEY = "accounts_folded"
    FOLDED_GROUPS_KEY = "folded_account_groups"
    FOLDED_CATEGORIES_KEY = "folded_categories"
    FOLDED_ARCHIVES_KEY = "folded_archives"
    AMOUNTS_HIDDEN_KEY = "amounts_hidden"
    REDUCE_MOTION_KEY = "reduce_motion"
    EXTERNAL_BACKUP_KEY = "last_external_backup"
    EXTERNAL_BACKUP_FOLDER_KEY = "external_backup_folder"
    BACKUP_REMINDER_KEY = "backup_reminder"
    BACKUP_REMINDER_DISMISSED_KEY = "backup_reminder_dismissed"
    ACCOUNT_CHART_MONTHS_KEY = "account_chart_months"
    DEFAULT_ACCOUNT_CHART_MONTHS = 12
    WHOLE_LIFE = "all"  # stored for a chart of the account's whole life
    TOUR_OFFERED_KEY = "tour_offered"
    SEEN_NOTICES_KEY = "seen_notices"
    RECENT_COLORS_KEY = "recent_colors"
    RECENT_COMMANDS_KEY = "recent_commands"

    def __init__(self, database: Database, settings: SettingsRepository) -> None:
        self._database = database
        self._settings = settings

    @property
    def data_file(self) -> Path:
        """The SQLite file that holds all of the user's data, where the user can find it."""
        return visible_path(self._database.path)

    @property
    def logs_folder(self) -> Path:
        """Where Nodus writes down what happened, next to the data file."""
        return visible_path(AppPaths(self._database.path.parent).logs_dir)

    def language(self) -> Language | None:
        """The language Nodus speaks with this data, or None if never chosen."""
        return language_from_code(self._settings.get(self.LANGUAGE_KEY))

    def set_language(self, language: Language) -> None:
        """Saves the language for the next start: it applies when Nodus reopens."""
        self._save(self.LANGUAGE_KEY, language.value)

    def startup_language(self, new_data: bool, system: Language) -> Language:
        """The language to open in, saved the first time so it never changes by itself.

        New data takes the system's language. Data from before languages existed was
        used in Spanish, so it stays in Spanish whatever the system speaks.
        """
        language = self.language()
        if language is None:
            language = system if new_data else SOURCE_LANGUAGE
            self.set_language(language)
        return language

    def theme_preference(self) -> str | None:
        """The saved theme ("light", "dark" or "system"), or None if never chosen."""
        return self._settings.get(self.THEME_KEY)

    def set_theme_preference(self, value: str) -> None:
        self._save(self.THEME_KEY, value)

    def check_updates(self) -> bool:
        """Whether to look for a new version on startup; on unless the user turned it off."""
        return self._flag(self.CHECK_UPDATES_KEY, default=True)

    def set_check_updates(self, enabled: bool) -> None:
        self._set_flag(self.CHECK_UPDATES_KEY, enabled)

    def sidebar_collapsed(self) -> bool:
        """Whether the sidebar shows only its icons."""
        return self._flag(self.SIDEBAR_COLLAPSED_KEY, default=False)

    def set_sidebar_collapsed(self, collapsed: bool) -> None:
        self._set_flag(self.SIDEBAR_COLLAPSED_KEY, collapsed)

    def accounts_folded(self) -> bool:
        """Whether the sidebar keeps its list of accounts folded."""
        return self._flag(self.ACCOUNTS_FOLDED_KEY, default=False)

    def set_accounts_folded(self, folded: bool) -> None:
        self._set_flag(self.ACCOUNTS_FOLDED_KEY, folded)

    def archive_folded(self, page: str) -> bool:
        """Whether ``page`` (e.g. "goals") keeps its archived items folded under their
        title; they show until the user folds them."""
        return page in self._list(self.FOLDED_ARCHIVES_KEY)

    def set_archive_folded(self, page: str, folded: bool) -> None:
        pages = set(self._list(self.FOLDED_ARCHIVES_KEY)) - {page}
        self._set_list(self.FOLDED_ARCHIVES_KEY, sorted(pages | ({page} if folded else set())))

    def folded_groups(self) -> set[int]:
        """The account groups the sidebar keeps folded, showing only their subtotal."""
        return {int(part) for part in self._list(self.FOLDED_GROUPS_KEY) if part.isdigit()}

    def set_folded_groups(self, group_ids: set[int]) -> None:
        self._set_list(self.FOLDED_GROUPS_KEY, map(str, sorted(group_ids)))

    def folded_categories(self) -> set[int]:
        """The categories that Categorías shows without their subcategories."""
        return {int(part) for part in self._list(self.FOLDED_CATEGORIES_KEY) if part.isdigit()}

    def set_folded_categories(self, category_ids: set[int]) -> None:
        self._set_list(self.FOLDED_CATEGORIES_KEY, map(str, sorted(category_ids)))

    def recent_colors(self) -> list[str]:
        """The colors outside the palette chosen last for a category or tag, the most
        recent first, so they can be chosen again with one click."""
        return self._list(self.RECENT_COLORS_KEY)

    def add_recent_color(self, color: str) -> None:
        """Puts ``color`` first among the recent ones, unless it is a palette color, which
        is always at hand anyway. Keeps ``RECENT_COLORS``, without repeats."""
        color = color.lower()
        if color in PALETTE:
            return
        recent = [color, *(c for c in self.recent_colors() if c != color)]
        self._set_list(self.RECENT_COLORS_KEY, recent[:RECENT_COLORS])

    def recent_commands(self) -> list[str]:
        """The keys of what was chosen last in the Ctrl+K palette, the most recent first."""
        return self._list(self.RECENT_COMMANDS_KEY)

    def add_recent_command(self, key: str) -> None:
        """Puts ``key`` first among the recent ones; keeps ``RECENT_COMMANDS``."""
        recent = [key, *(k for k in self.recent_commands() if k != key)]
        self._set_list(self.RECENT_COMMANDS_KEY, recent[:RECENT_COMMANDS])

    def seen_notices(self) -> set[str]:
        """The keys of what the user already saw in the notifications (``Notice.items``),
        kept by ``SeenService``."""
        return set(self._list(self.SEEN_NOTICES_KEY, "\n"))

    def set_seen_notices(self, keys: set[str]) -> None:
        self._set_list(self.SEEN_NOTICES_KEY, sorted(keys), "\n")

    def amounts_hidden(self) -> bool:
        """Whether balances and the net worth show as "$ ••••", for privacy."""
        return self._flag(self.AMOUNTS_HIDDEN_KEY, default=False)

    def set_amounts_hidden(self, hidden: bool) -> None:
        self._set_flag(self.AMOUNTS_HIDDEN_KEY, hidden)

    def account_chart_months(self) -> int | None:
        """How many months the balance chart of an account page shows; None is its whole
        life. A year until chosen, so an old account does not flatten the last months."""
        value = self._settings.get(self.ACCOUNT_CHART_MONTHS_KEY)
        if value == self.WHOLE_LIFE:
            return None
        return int(value) if value and value.isdigit() else self.DEFAULT_ACCOUNT_CHART_MONTHS

    def set_account_chart_months(self, months: int | None) -> None:
        stored = self.WHOLE_LIFE if months is None else str(months)
        self._save(self.ACCOUNT_CHART_MONTHS_KEY, stored)

    def reduce_motion(self) -> bool:
        """Whether charts and figures jump to new data instead of moving to it. Until the
        user chooses, it follows Windows's «Show animations» setting."""
        return self._flag(self.REDUCE_MOTION_KEY, default=not windows_animations_on())

    def set_reduce_motion(self, reduced: bool) -> None:
        self._set_flag(self.REDUCE_MOTION_KEY, reduced)

    def last_external_backup(self) -> date | None:
        """The day of the last copy saved outside this computer, or None if never."""
        value = self._settings.get(self.EXTERNAL_BACKUP_KEY)
        return date.fromisoformat(value) if value else None

    def external_backup_folder(self) -> Path | None:
        """Where the last copy outside this computer went, offered again the next time."""
        value = self._settings.get(self.EXTERNAL_BACKUP_FOLDER_KEY)
        return Path(value) if value else None

    def set_external_backup(self, day: date, folder: Path) -> None:
        with self._database.transaction():
            self._settings.set(self.EXTERNAL_BACKUP_KEY, day.isoformat())
            self._settings.set(self.EXTERNAL_BACKUP_FOLDER_KEY, str(folder))

    def backup_reminder(self) -> bool:
        """Whether to remind, at the end of the month, to save a copy outside the PC."""
        return self._flag(self.BACKUP_REMINDER_KEY, default=True)

    def set_backup_reminder(self, enabled: bool) -> None:
        self._set_flag(self.BACKUP_REMINDER_KEY, enabled)

    def tour_offered(self) -> bool:
        """Whether the guided tour was already offered, which happens once."""
        return self._flag(self.TOUR_OFFERED_KEY, default=False)

    def set_tour_offered(self, offered: bool) -> None:
        self._set_flag(self.TOUR_OFFERED_KEY, offered)

    def backup_reminder_dismissed(self) -> str | None:
        """The month ("2026-10") whose reminder the user put off with «Ahora no»."""
        return self._settings.get(self.BACKUP_REMINDER_DISMISSED_KEY)

    def set_backup_reminder_dismissed(self, month: str) -> None:
        self._save(self.BACKUP_REMINDER_DISMISSED_KEY, month)

    def last_account_id(self) -> int | None:
        """The account of the last movement recorded, offered first in the next one."""
        value = self._settings.get(self.LAST_ACCOUNT_KEY)
        return int(value) if value and value.isdigit() else None

    def set_last_account_id(self, account_id: int) -> None:
        self._save(self.LAST_ACCOUNT_KEY, str(account_id))

    def net_worth_currency(self) -> Currency:
        """The currency the dashboard shows the net worth in; pesos until chosen."""
        value = self._settings.get(self.NET_WORTH_CURRENCY_KEY)
        return next((c for c in TOTAL_CURRENCIES if c.value == value), HOME_CURRENCY)

    def set_net_worth_currency(self, currency: Currency) -> None:
        self._save(self.NET_WORTH_CURRENCY_KEY, currency.value)

    def dismissed_version(self) -> str | None:
        """The new version the user chose not to hear about again, if any."""
        return self._settings.get(self.DISMISSED_VERSION_KEY)

    def set_dismissed_version(self, version: str) -> None:
        self._save(self.DISMISSED_VERSION_KEY, version)

    def last_seen_version(self) -> str | None:
        """The last version whose news the user saw, or None if never recorded."""
        return self._settings.get(self.LAST_SEEN_VERSION_KEY)

    def set_last_seen_version(self, version: str) -> None:
        self._save(self.LAST_SEEN_VERSION_KEY, version)

    def rate_source(self) -> str | None:
        """Where the dollar rate comes from ("manual", "bolsa"…), or None if never chosen."""
        return self._settings.get(self.RATE_SOURCE_KEY)

    def set_rate_source(self, source: str) -> None:
        self._save(self.RATE_SOURCE_KEY, source)

    def _flag(self, key: str, default: bool) -> bool:
        value = self._settings.get(key)
        return default if value is None else value != "false"

    def _set_flag(self, key: str, value: bool) -> None:
        self._save(key, "true" if value else "false")

    def _list(self, key: str, separator: str = ",") -> list[str]:
        """A setting saved as a list of texts, in their order, split by ``separator``,
        which none of them has."""
        value = self._settings.get(key) or ""
        return [part for part in value.split(separator) if part]

    def _set_list(self, key: str, values: Iterable[str], separator: str = ",") -> None:
        self._save(key, separator.join(values))

    def _save(self, key: str, value: str) -> None:
        """Stores one setting, in a transaction of its own."""
        with self._database.transaction():
            self._settings.set(key, value)
