"""Fix set 5, batch 5: a refused "Same place as" jumps back to its own place."""
import copy

from PySide6 import QtWidgets as QtW

from tomoreveal import gui_models as gm, models as M
from test_models import pdb  # noqa: F401 (fixture)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)
from test_zoom_one_step import placed, said  # noqa: F401 (fixture)


def test_a_refused_follow_jumps_back(placed, pdb):
    app, win, mid, key = placed; lead = M.models_of(win.spec)[0]; a, b = (dict(copy.deepcopy(lead), id=i, name=i) for i in ("m2", "m3"))
    a["follow"] = mid; a.pop("place"); win.spec["models"] += [a, b]; host = QtW.QWidget(); form = QtW.QFormLayout(host)
    gm.follow_row(win, form, mid); cb = win._follow_cb; i = cb.findData("m3"); cb.setCurrentIndex(i); cb.activated.emit(i)
    assert not M.find(win.spec, mid).get("follow") and "keeps its own" in said(win) and cb.currentIndex() == 0
