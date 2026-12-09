"""Nodus's design scale: the typeface, text sizes, spacing, corners and every other
measure of the interface: icons, controls, lines, windows and charts.

Each text plays a named role and each measure takes a named step instead of a number of
its own, so every page looks alike and the whole look changes from here: another
typeface, roomier cards, rounder corners, larger icons. The stylesheet refers to the
scale as tokens (``$title_size``, ``$space_m``, ``$icon_s``, ``$field_height``); Python
code uses the classes below and ``role_font``. Only the geometry of a single drawing (the
proportions of a chart, the dots of a grip) stays in its widget, marked ``# geometry``.
Light and dark themes share this scale; only colors differ between them (``theme.py``).
"""

from __future__ import annotations

from enum import Enum, IntEnum

from PySide6.QtCore import QEasingCurve
from PySide6.QtGui import QFont

# Nodus brings its own typeface (``ui/fonts``) and uses it on every system, so each screen
# is measured once and text takes the same room on Windows and on any Linux distribution.
FONT_FAMILY = "Source Sans 3"

REGULAR, SEMIBOLD, BOLD = 400, 600, 700


class TextRole(Enum):
    """A kind of text, with its size in points and its weight. Captions (``LABEL``) are
    also written in capitals."""

    DISPLAY = (30, SEMIBOLD)  # the one figure a page is about: the net worth
    TITLE = (20, SEMIBOLD)  # a page's title
    SUBTITLE = (15, SEMIBOLD)  # a dialog's title, the logo
    FIGURE = (18, SEMIBOLD)  # the value of a figure tile
    FIGURE_SMALL = (13, SEMIBOLD)  # the figures of the Dashboard cards
    STRONG = (11, SEMIBOLD)  # amounts in rows, empty states, the way back
    BODY = (10, REGULAR)  # everything else
    # Source Sans 3 is small for its size: below 10 points hints and captions read poorly.
    NOTE = (10, REGULAR)  # hints under a field, badges, small buttons, chart axes
    LABEL = (10, SEMIBOLD)  # card titles, sidebar sections, table headers

    def __new__(cls, size: int, weight: int) -> TextRole:
        # Each role is its own member even when it shares a size and weight with another
        # (NOTE and BODY): with the pair as the value, Enum would make it an alias.
        role = object.__new__(cls)
        role._value_ = len(cls.__members__)
        return role

    def __init__(self, size: int, weight: int) -> None:
        self.size = size
        self.weight = weight


class Space(IntEnum):
    """Gaps and margins in pixels, on a 4 px grid (as Fluent's spacing ramp), plus a
    hairline step for the tightest pairs, such as a value and its caption."""

    XXS = 2
    XS = 4
    S = 8
    M = 12
    L = 16
    XL = 20
    XXL = 24
    XXXL = 32


class Radius(IntEnum):
    """Corner radii in pixels: the larger the surface, the rounder. Something inside
    another rounded thing takes a smaller step, so their corners run parallel. Circles
    and pills take half their height instead."""

    S = 4  # checkboxes, progress bars, chart bars
    M = 6  # fields, segments, menu items: controls inside a larger frame
    L = 8  # buttons, menus, tags, figure tiles
    XL = 12  # cards and panels


class IconSize(IntEnum):
    """Icons, and indicators drawn as one (arrows, check boxes), as squares in pixels:
    the larger the control, the larger its icon."""

    XS = 12  # the arrow of the calendar's month
    S = 14  # the arrow of a list or of the period button
    M = 16  # check boxes
    L = 18  # an icon in a small button or beside a label: «+», «⋯», pay, collapse
    XL = 20  # the icons of the sidebar and the top bar, and the way back


class ControlSize:
    """Controls in pixels: fields, buttons and the parts of lists, bars and sliders.
    Round and square controls give one side."""

    FIELD_HEIGHT = 24  # a field's text line, inside its padding
    TARGET = 24  # the least a click target measures each way (WCAG 2.2, 2.5.8)
    DROP_DOWN_WIDTH = 24  # the arrow's box at the right end of a list
    AMOUNT_SYMBOL_WIDTH = 28  # «$» or «US$» before an amount
    SMALL_BUTTON = 28  # a row's «⋯» and pay buttons
    COLLAPSE_BUTTON = 34  # the sidebar's
    BACK_BUTTON = 36  # the way back of a detail page
    TOP_BAR_BUTTON = 38
    BADGE = 32  # an account's initials
    NOTIFICATION_COUNT = 18  # the count over the bell
    LOGO = 28
    PERIOD_BUTTON_MIN_WIDTH = 130  # so the arrows around it stay put between months
    COLOR_SWATCH = 26
    COLOR_PREVIEW = 28  # the chosen color beside the wheel
    COLOR_WHEEL = 180
    TOGGLE_WIDTH = 44
    TOGGLE_HEIGHT = 24
    PROGRESS_HEIGHT = 8  # a progress bar: an update's download, a budget
    DOT = 12  # a category's color beside its name
    DOT_SMALL = 10  # the same in a dense row, and a tag's chip
    FIRST_LINE = 20  # the heights of a movement's two lines, the same in every column
    SECOND_LINE = 18
    SCROLL_BAR_WIDTH = 10
    SCROLL_HANDLE_MIN_LENGTH = 24
    SLIDER_GROOVE = 6
    SLIDER_HANDLE = 16


class RowRole(IntEnum):
    """The height of a row of a list, by what it holds, as ``TextRole`` sizes text: the
    rows of a role read alike on every page, tables included. A row centers what it
    holds in its height and the rows of a list touch (``row_layout.py``)."""

    SINGLE = 40  # one line: a tag, a category, a rate, a line of a breakdown
    DOUBLE = 52  # a title over its detail, an initial, or a name over its bar
    SIDEBAR = 28  # the sidebar's accounts: navigation, denser on purpose
    DAY = 32  # a day's header, over its first movement in a list in date order


class RowSpace:
    """Room inside a row of a list, in pixels, the same in every list."""

    SIDE = Space.S  # from its edges to its first and last pieces
    GAP = Space.S  # between its pieces
    EDGE = Space.XS  # the least above and below, when wrapped text makes it taller


class Line:
    """Lines in pixels, and how strong the soft ones are."""

    THIN = 1  # dividers, borders, chart grids
    STROKE = 1.5  # the strokes of an icon drawn in code: ticks, a crossed-out switch
    THICK = 2  # the chosen tab's mark, where a dragged row lands, a budget's pace
    DATA = 2.5  # the line of a line chart
    MARK = 3  # the point of a line under the mouse
    SOFT_ALPHA = 90  # opacity (of 255) of a divider inside a list, softer than a border


class Opacity:
    """How opaque a drawn shape is, from 0 to 1, where the theme's colors alone cannot
    say it: a bar that steps back, a fill that fades."""

    FADED = 0.35  # bars and slices other than the one pointed at
    BAR = 0.9  # a chart bar at rest
    OVER = 0.3  # the part of a budget beyond its limit
    GRID = 0.8  # chart grid lines
    AREA = 0.32  # the top of the area under a line, which fades out downwards
    GUIDE = 0.7  # the line that follows the mouse across a chart
    DISABLED = 0.4  # a control that cannot be used
    DRAGGED = 0.85  # a row on the move, so where it lands shows beneath it
    SCRIM = 0.55  # the page dimmed under the guided tour, around what it points at
    BADGE_FILL = 0.18  # the soft circle behind an initial, in the color of its letter
    SHADOW = 0.22  # the shadow of a raised surface (``Elevation``)
    LIFT = 0.12  # the shadow of a button under the mouse (``Lift``), at its highest


class Elevation:
    """A surface raised over the page, such as the guided tour's bubble: one soft shadow,
    in pixels. ``elevate`` in ``widgets/style.py`` applies it."""

    BLUR = 24
    OFFSET = 4  # downwards, as light from above


class Lift:
    """A button under the mouse rising to meet it (``theme/hover.py``): its shadow at
    the highest, in pixels, and how much of it stays while the button is held down."""

    BLUR = 12
    OFFSET = 3  # downwards, as light from above
    HELD = 0.3


class Motion(IntEnum):
    """How long a change takes on screen, in milliseconds: quick for an answer to the
    mouse, slower for data that changes, so the eye can follow it. ``motion_ms`` gives
    the length to use, which is 0 when the user asked for less motion."""

    FAST = 160  # a slice that grows under the mouse
    LAYOUT = 220  # the window's parts making room: the sidebar folding
    SLOW = 450  # charts and figures moving to new data


class Dwell:
    """How long something waits, in milliseconds: a notice on screen, or what follows
    a change. Not a motion: «Reducir animaciones» leaves it as it is, since it is time
    to read or to finish."""

    TOAST = 6000
    TOAST_ACTION = 8000  # with «Deshacer», time to read it and decide
    ATTENTION = 1200  # a card a link led to keeps its accent border, to be found
    # The keyboard waits for its row to be rebuilt: long enough for the rebuild that
    # follows a change, short enough not to catch a row that shows up much later.
    LOST_ROW = 1000


class Easing:
    """The curve of each kind of motion."""

    SETTLE = QEasingCurve.Type.OutCubic  # fast, then slowing into place
    POP = QEasingCurve.Type.OutBack  # overshoots a little, for what answers the mouse


class _MotionPreference:
    """Whether the user asked for less motion; read on every transition, so a change
    applies at once."""

    reduced = False


def set_reduced_motion(reduced: bool) -> None:
    """Turns every transition into a jump to its end (the «Reducir animaciones» choice)."""
    _MotionPreference.reduced = reduced


def motion_ms(step: Motion) -> int:
    """How long ``step`` lasts now: 0 when motion is reduced."""
    return 0 if _MotionPreference.reduced else int(step)


class Tooltip:
    """The box a chart shows under the mouse, in pixels."""

    PADDING = 10
    LINE_SPACING = 3
    OFFSET = 12  # from the point it describes
    MARGIN = 2  # from the chart's edges


class Layout:
    """Windows, panels and the widths given by hand, in pixels."""

    WINDOW_MIN_SIZE = (1100, 700)
    DETAIL_LIST_MIN_HEIGHT = 360  # the movements on an account's page; the page scrolls
    WINDOW_SIZE = (1280, 800)  # on first opening
    SIDEBAR_WIDTH = 260
    SIDEBAR_COLLAPSED_WIDTH = 64
    SIDEBAR_PADDING = Space.M  # around the sidebar's buttons
    HEADER_HEIGHT = 44  # a page's title row
    DIALOG_MIN_WIDTH = 460  # a form
    MESSAGE_MIN_WIDTH = 420  # a dialog of text and buttons, such as an update's
    TITLE_BAR_BUTTONS = 112  # what GNOME's buttons take on each side of a centered title
    COACH_BUBBLE_WIDTH = 340  # the guided tour's bubble beside what it points at
    ERROR_DETAIL_HEIGHT = 120  # the unfolded technical text of an error; it scrolls
    PROBLEM_LIST_MAX_HEIGHT = 320  # what «Revisar datos» found; it scrolls
    NEWS_SIZE = (560, 520)
    HELP_PANEL_WIDTH = 340  # Ayuda, at the right of the window
    PICKER_MIN_SIZE = (780, 520)  # a dialog built around a table, such as the refund's
    NOTIFICATION_PANEL_WIDTH = 340
    UNSEEN_DOT = 8  # the dot of a notification not opened yet
    TOAST_WIDTH = 360  # a notice at the bottom right of the page
    SEARCH_WIDTH = 200
    SEARCH_MIN_WIDTH = 140  # beside the filters of Transacciones
    NUMBER_FIELD_WIDTH = 200  # a rate
    HEX_FIELD_WIDTH = 100
    DAY_FIELD_MIN_WIDTH = 90
    CHANGE_BADGE_MIN_WIDTH = 64
    LIST_MIN_CHARACTERS = 14  # how wide a selector is, in characters of its names
    LIST_INDENT = 18  # a subcategory in a list
    TREE_INDENT = 28  # a subcategory in Categorías, which has room for more
    # The columns of Categorías, the same on every row so the bars and amounts line up.
    SHARE_BAR_WIDTH = 160
    # A category row narrower than this leaves its name the room of its bar, its percent
    # and its «sistema» tag.
    CATEGORY_ROW_ROOM = 640
    SHARE_BAR_MIN_WIDTH = 80  # a bar that stretches with its card, at the least
    SHARE_PERCENT_WIDTH = 48
    SHARE_AMOUNT_WIDTH = 136
    CHECK_COLUMN = 34  # a table's check boxes
    # The columns of a list of movements, the same on every row so dates, categories and
    # amounts line up; only the movement itself stretches.
    MOVEMENT_DATE_WIDTH = 52
    MOVEMENT_CATEGORY_WIDTH = 200
    MOVEMENT_CATEGORY_NARROW_WIDTH = 170  # in a list narrower than NARROW_LIST_WIDTH
    MOVEMENT_AMOUNT_WIDTH = 150
    NARROW_LIST_WIDTH = 900
    PALETTE_WIDTH = 560  # Ctrl+K's
    SETTING_TITLE_MIN_WIDTH = 140  # a setting's title beside its controls, or they go under
    PALETTE_ROWS = 9  # Ctrl+K shows that many results before scrolling
    PALETTE_TOP = 72  # under the top bar
    # What a table keeps for its name or movement before it drops its other columns.
    STRETCH_COLUMN_MIN = 120
    MORE_COLUMN = 32  # a table's «⋯»
    # A figure tile: narrower, its caption and value feel cramped, so FigureRow wraps.
    FIGURE_TILE_MIN_WIDTH = 160
    GRID_CARD_MIN_WIDTH = 360  # a card of CardGrid: its main figure, «de …» and a pill fit
    GRID_MAX_COLUMNS = 3  # with more, a card of CardGrid gets too small


class Chart:
    """Charts in pixels: the size each asks for, and the measures of its marks."""

    BAR_SIZE = (320, 150)
    BAR_MIN_HEIGHT = 120
    BAR_MAX_WIDTH = 22
    BAR_PAIR_GAP = 3  # between the income and expense bars of a month
    STACKED_SIZE = (480, 260)
    STACKED_MIN_HEIGHT = 220
    STACKED_BAR_MAX_WIDTH = 34
    LINE_SIZE = (480, 220)
    LINE_MIN_HEIGHT = 180
    # The chart of a record's page (an account's balance, a goal's savings, a category's
    # months): fixed, so in a short window the page scrolls instead of squeezing it.
    DETAIL_HEIGHT = 220
    PROPORTION_HEIGHT = 10  # the bar split between income and expenses


class Popup:
    """The spacing of what opens over a page: the lists of a combo box or of suggestions,
    and the menus. Every one takes these steps, so changing one here changes them all."""

    PADDING = Space.XS  # between the frame and its first and last option
    RADIUS = Radius.L  # the frame
    ITEM_RADIUS = Radius.M  # the option under the mouse or chosen
    # (top and bottom, sides). A list is denser than a menu: it may hold many choices.
    LIST_ITEM_PADDING = (Space.XS, Space.M)
    MENU_ITEM_PADDING = (Space.S, Space.M)
    DIVIDER_MARGIN = Space.XS  # above and below the line between groups of options
    DIVIDER_HEIGHT = 2 * DIVIDER_MARGIN + Line.THIN
    # A calendar's day: a square big enough to click, and the room around the chosen one.
    CALENDAR_CELL = Space.XXXL
    CALENDAR_CELL_GAP = Space.XXS
    # Between a field and what opens under it: a panel, or a menu that reads as its own.
    PANEL_OFFSET = 6
    MENU_OFFSET = Space.XXS


def rail_inset(size: int) -> int:
    """How far in from the sidebar's padding a square of ``size`` sits to be centered in
    the folded sidebar. The unfolded one keeps it there too, so folding moves nothing
    but the names."""
    return (Layout.SIDEBAR_COLLAPSED_WIDTH - 2 * Layout.SIDEBAR_PADDING - size) // 2


def _measures(scale: type) -> list[tuple[str, int]]:
    """The named measures of a class of the scale."""
    return [(name, value) for name, value in vars(scale).items() if name.isupper()]


def _padding(steps: tuple[int, int]) -> str:
    return " ".join(f"{step}px" for step in steps)


def role_font(role: TextRole) -> QFont:
    """The font of ``role``, for widgets that paint their own text (charts, delegates)."""
    font = QFont(FONT_FAMILY)
    font.setPointSize(role.size)
    font.setWeight(QFont.Weight(role.weight))
    return font


def title_bar_font() -> QFont:
    """About the font of the system's title bar, which is not Nodus's: GNOME writes the
    title in bold at 12 points, so a dialog measures its title with this to fit it."""
    font = QFont()
    font.setPointSize(12)
    font.setBold(True)
    return font


def design_tokens() -> dict[str, str]:
    """The scale as stylesheet tokens: ``font_family``, ``<role>_size`` and
    ``<role>_weight`` for each text role, ``space_<step>``, ``radius_<step>``,
    ``icon_<step>``, each ``ControlSize`` in lowercase (``field_height``…),
    ``line_thin`` and ``line_thick``, the ``Popup`` steps (``popup_padding``…) and the
    paddings of a button with the focus ring (``focus_padding``…)."""
    tokens = {"font_family": f'"{FONT_FAMILY}"'}
    for role in TextRole:
        name = role.name.lower()
        tokens[f"{name}_size"] = f"{role.size}pt"
        tokens[f"{name}_weight"] = str(role.weight)
    tokens.update({f"space_{step.name.lower()}": f"{step}px" for step in Space})
    tokens.update({f"radius_{step.name.lower()}": f"{step}px" for step in Radius})
    tokens.update({f"icon_{step.name.lower()}": f"{step}px" for step in IconSize})
    tokens.update({name.lower(): f"{value}px" for name, value in _measures(ControlSize)})
    tokens.update(line_thin=f"{Line.THIN}px", line_thick=f"{Line.THICK}px")
    tokens.update(
        popup_padding=f"{Popup.PADDING}px",
        popup_radius=f"{Popup.RADIUS}px",
        popup_item_radius=f"{Popup.ITEM_RADIUS}px",
        list_item_padding=_padding(Popup.LIST_ITEM_PADDING),
        menu_item_padding=_padding(Popup.MENU_ITEM_PADDING),
        popup_divider_margin=f"{Popup.DIVIDER_MARGIN}px",
    )
    nav_inset = rail_inset(IconSize.XL) - Line.THIN  # the button's border comes first
    tokens.update(
        focus_padding=_focus_padding(Space.S, Space.L, Line.THIN),
        focus_padding_borderless=_focus_padding(Space.S, Space.L, 0),
        focus_padding_small=_focus_padding(Space.XS, Space.M, Line.THIN),
        focus_padding_segment=_focus_padding(Space.XS, Space.L, 0),
        nav_padding=f"{Space.S}px {Space.M}px {Space.S}px {nav_inset}px",
        nav_padding_collapsed=f"{Space.S}px {nav_inset}px",
        focus_padding_nav=_focus_padding(Space.S, Space.M, Line.THIN, left=nav_inset),
        focus_padding_nav_collapsed=_focus_padding(Space.S, nav_inset, Line.THIN),
        focus_padding_tab=(
            f"{Space.S - Line.THICK}px 0px {Space.S}px 0px"  # the bottom line was there
        ),
    )
    return tokens


def _focus_padding(vertical: int, horizontal: int, border: int, left: int | None = None) -> str:
    """The padding of a button with keyboard focus: its own less what the ring
    (``Line.THICK``) adds to its ``border``, so the button keeps its size. ``left``,
    when the left side differs from the right."""
    extra = Line.THICK - border
    if left is None:
        return f"{vertical - extra}px {horizontal - extra}px"
    return f"{vertical - extra}px {horizontal - extra}px {vertical - extra}px {left - extra}px"
