"""The window lets go of the movie files of clips when it is not reading them (M-03): on Windows a file that is open can't
be moved, renamed or replaced."""
from PySide6 import QtCore as QtC

from . import clips

IDLE = 1.0  # seconds without a picture asked for


class ClipFiles(QtC.QObject):
    def __init__(self, win):
        super().__init__(win); self.win = win; clips.keep(self)  # (playing and scrubbing read on from picture to picture)
        self.timer = QtC.QTimer(self); self.timer.setInterval(500); self.timer.timeout.connect(self.tick); self.timer.start()

    def tick(self):
        if self.win.gen is None:  # (while a movie is made the readers stay)
            clips.let_go(IDLE, {p.get("path") for p in clips.clips_of(self.win.spec or {})})

    def all(self):
        clips.close_all()

    def close(self):
        self.timer.stop(); clips.leave(self); clips.close_all()
