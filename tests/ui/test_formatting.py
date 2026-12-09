"""Every change shows its sign, also with the amounts hidden (ui/text/formatting.py)."""

from factories import ars

from nodus.ui.text.formatting import signed


def test_a_change_always_shows_its_sign():
    assert signed(ars("1500")) == "+$\xa01.500,00"
    assert signed(ars("-1500")) == "-$\xa01.500,00"


def test_hidden_it_keeps_the_sign_and_the_currency():
    assert signed(ars("1500"), hidden=True) == "+$\xa0••••"
    assert signed(ars("-1500"), hidden=True) == "-$\xa0••••"
