"""A service for named records has to say how it merges and what a deletion touches."""

import pytest

from nodus.services.classification.named_records import NamedRecordService


def test_a_service_that_leaves_out_merging_cannot_be_made(database):
    class Incomplete(NamedRecordService):
        def _affected(self, record_ids: list[int]) -> int:
            return 0

    with pytest.raises(TypeError, match="merge_many"):
        Incomplete(database, records=None)  # type: ignore[abstract]  # the failure under test
