"""Fix set 5, batch 4 (M-02): the helper that makes flat sheets lets go of its mask file before it answers, so the file is
gone afterwards (on Windows it stayed for a day)."""
import os

import numpy as np
import pytest

from tomoreveal import flat_process as fp
from test_flat_process_37 import helper, sheet  # noqa: F401 (fixture)


def left(h):
    return os.listdir(os.path.join(os.environ["TOMOREVEAL_DATA_DIR"], "tmp"))


@pytest.mark.parametrize("half", [False, True])
def test_no_file_is_left_after_a_sheet(helper, half):
    m = sheet()
    for _ in range(2):  # (the helper stays alive between the jobs)
        assert helper.make(m, (0, 0, 0), m.shape, None, 20, 1, half=half) is not None and left(helper) == []
    assert helper.started == 1


def test_no_file_is_left_without_a_sheet_after_an_error_and_after_cancel(helper):
    empty = np.zeros((10, 10, 10), bool)
    try:
        assert helper.make(empty, (0, 0, 0), empty.shape, None, 20, 1) is None
    except fp.FlatFailed:
        pass
    assert left(helper) == []
    with pytest.raises(fp.FlatFailed):  # (a mask of two dimensions: an error in the helper)
        helper.make(np.ones((20, 20), bool), (0, 0, 0), None, None, 20, 1)
    assert left(helper) == []
    with fp.watch(cancelled=lambda: True), pytest.raises(fp.Cancelled):
        helper.make(sheet(), (0, 0, 0), None, None, 20, 1, sleep=30)
    assert left(helper) == []
    assert helper.make(sheet(), (0, 0, 0), sheet().shape, None, 20, 1) is not None and left(helper) == []
