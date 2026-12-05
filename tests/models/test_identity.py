"""saved_id: the id of a record read from the database, which always has one."""

import pytest

from nodus.models.identity import saved_id
from nodus.models.tag import Tag


def test_a_saved_record_gives_its_id():
    assert saved_id(Tag(id=7, name="Viaje", color="#123456")) == 7


def test_a_record_never_saved_has_no_id_to_give():
    with pytest.raises(ValueError, match="Tag"):
        saved_id(Tag(id=None, name="Viaje", color="#123456"))
