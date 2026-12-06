"""Edit ▸ Preferences… (PLAN-3.7 4.1 / 4.4): settings of this computer, kept in QSettings, not in the project.

The picture while you move things: While moving (rough picture, same look / rough picture, Classic look / full
picture), Full picture after (ms), Frames kept (MB of preview frames remembered, so going back over them is instant).
"""
from PySide6 import QtWidgets as QtW

from .look import ROUGH

NOTE = ("While you drag the view, scrub the timeline or move a slider, a quick rough picture follows the mouse. The "
        "full picture comes once you stop. Frames you have seen are kept, so going back over them is instant. Movies "
        "are never made from rough pictures.")


class Preferences(QtW.QDialog):
    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Preferences")
        s = win.settings; mode, after, mb = win.preview_prefs()
        lay = QtW.QVBoxLayout(self)
        box = QtW.QGroupBox("The picture while you move things"); form = QtW.QFormLayout(box); lay.addWidget(box)
        self.moving = QtW.QComboBox()
        for text, value in ROUGH:
            self.moving.addItem(text, value)
        self.moving.setCurrentIndex(max(0, self.moving.findData(mode)))
        self.moving.setToolTip("What the picture shows while you drag the view, scrub the timeline or move a slider. "
                               "'Same look' keeps your colours and see-through membranes and leaves out outlines, depth "
                               "fade and soft screen shadows until you stop. 'Classic look' is the fastest. 'Full picture' "
                               "draws everything every time, so slow looks lag behind the mouse.")
        self.moving.activated.connect(lambda _: s.setValue("preview/while_moving", self.moving.currentData()))
        form.addRow("While moving", self.moving)
        self.after = QtW.QSpinBox(); self.after.setRange(0, 5000); self.after.setSingleStep(50); self.after.setSuffix(" ms")
        self.after.setValue(after)
        self.after.setToolTip("How long after the mouse stops the full picture is drawn. Shorter feels quicker; longer "
                              "avoids drawing the full picture in short pauses of a drag.")
        self.after.valueChanged.connect(lambda v: s.setValue("preview/full_after_ms", int(v)))
        form.addRow("Full picture after", self.after)
        self.kept = QtW.QSpinBox(); self.kept.setRange(0, 64000); self.kept.setSingleStep(100); self.kept.setSuffix(" MB")
        self.kept.setValue(mb)
        self.kept.setToolTip("Memory for preview frames you have already seen, so scrubbing back over them shows them at "
                             "once. 0 keeps none. They are forgotten when a setting they depend on changes.")
        self.kept.valueChanged.connect(lambda v: (s.setValue("preview/frames_mb", int(v)), self._kept_changed()))
        form.addRow("Frames kept", self.kept)
        note = QtW.QLabel(NOTE); note.setWordWrap(True); lay.addWidget(note)
        bb = QtW.QDialogButtonBox(QtW.QDialogButtonBox.Close); bb.rejected.connect(self.reject); lay.addWidget(bb)
        bb.button(QtW.QDialogButtonBox.Close).setToolTip("Close Preferences (changes are kept at once)")
        self.resize(500, 300)

    def _kept_changed(self):
        store = getattr(self.win, "frame_store", None)
        if store is not None:
            store.limit_mb(self.win.preview_prefs()[2])


def open_preferences(win):
    dlg = Preferences(win); win._prefs = dlg  # kept, so tests can reach it
    dlg.show()
    return dlg
