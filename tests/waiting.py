"""How the tests wait for the window's work. (26 Dec 2026: 66 places started a job and then listened for its end; a job
that ended first was waited for without end, and once held up the whole suite for half an hour.)"""
import time

MOST = 120.0  # seconds: longer than any job of these tests


def wait_for_job(worker, most=MOST):
    """Until this worker of the window (or None) has ended and its answer is delivered; fails when it does not end."""
    from PySide6 import QtCore
    if worker is None:
        return
    loop = QtCore.QEventLoop(); late = []; timer = QtCore.QTimer(); timer.setSingleShot(True)
    timer.timeout.connect(lambda: (late.append(1), loop.quit())); worker.finished.connect(loop.quit)  # (listen first, then ask)
    if worker.isRunning():
        timer.start(int(most * 1000)); loop.exec(); timer.stop()
    assert not late, f"the work did not end in {most:.0f} s"
    QtCore.QCoreApplication.processEvents()


def until(app, true, most=30.0):
    """Handle events until true() (True), or for at most so many seconds (False): by the clock, not by a number of rounds."""
    end = time.monotonic() + most
    while not true():
        if time.monotonic() > end:
            return False
        app.processEvents(); time.sleep(0.002)
    return True
