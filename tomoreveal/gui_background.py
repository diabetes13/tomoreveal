"""One runner for work in the background: fills, fits and close-up meshes of models (plan fix3, S-1). It adds three things to
gui_widgets.Worker: a queue per kind, a project number, and one place where results are delivered. A result reaches the
settings only in the project and on the data it was made for; while data are loading, a movie is made or nothing can be
shown, it waits."""
import sys
import traceback
from collections import deque

from PySide6 import QtWidgets as QtW

from .gui_widgets import Worker, while_alive

CHANGED = "the project or the data have changed"


class Job:
    """prepare(): called here when the job starts, so with the settings of that moment; returns work(cancelled), which runs in
    the thread, or None when the job is no longer needed. then(result, or the exception): called here with the result.
    stops: False for work that can't be stopped (no Cancel).
    names: keys of the structures of which it uses an object: dropped when their threshold has changed (E-24).
    said: what the user asked for ("The fill"), for the message when it is dropped; "" when nobody asked."""

    def __init__(self, kind, prepare, then, said="", line="", dropped=None, stops=True, names=()):
        self.stops = stops; self.names, self.marks = tuple(names), None; self.kind, self.prepare, self.then, self.said, self.line, self.dropped = kind, prepare, then, said, line, dropped
        self.project = None; self.cancelled = False; self.worker = None
        self.keys = None  # (the masks a preview job makes: gui_fills.make_pending)

    def cancel(self):
        self.cancelled = True


class Background:
    """win.background. Every use is on the window's thread."""

    def __init__(self, win):
        self.win = win; self.project = 0; self.loading = False; self.closed = False
        self.waiting = {}  # kind -> deque of jobs not started
        self.now = {}      # kind -> the job in its thread
        self.ready = []    # [(job, result)] not delivered yet
        self._ending = []  # workers whose result is here and whose thread may still be on its way out
        self._gone = []    # what the user asked for and will not get, for one message

    # ---- asking
    def ask(self, kind, prepare, then, said="", line="", dropped=None, stops=True, names=()):
        """Queue a job; it starts at once when nothing of its kind runs. line: a progress line, with Cancel."""
        return self.put(Job(kind, prepare, then, said, line, dropped, stops, names))

    def put(self, job):
        job.project = self.project; self.mark(job, job.names)
        self.waiting.setdefault(job.kind, deque()).append(job); self._start(job.kind); self._tell()
        return job

    def mark(self, job, names):
        """Remember the thresholds of these structures: another one gives the objects other numbers."""
        job.names, job.marks = tuple(names), self._thresholds(names)

    def _thresholds(self, names):
        ds = self.win.st.ds
        return [(ds.classes.get(ds.id_of(k)) or {}).get("threshold") for k in names] if names and ds is not None else []

    def busy(self, kind):
        """A job of this kind runs, waits for its turn, or waits to be delivered."""
        return kind in self.now or bool(self.waiting.get(kind)) or any(j.kind == kind for j, _r in self.ready)

    def new_project(self):
        """The undo history starts again (New, Open, another grid, a flip): jobs asked for before this are of no use."""
        self.project += 1
        for job in self.now.values():
            job.cancel()

    # ---- starting and delivering
    def can(self):
        """Data are shown, nothing is loading and no movie is being made."""
        w = self.win
        return not (self.closed or self.loading or w.busy or w.gen is not None or w.spec is None or w.st.ds is None)

    def go_on(self, after_load=False):
        """The window may be free again: deliver what waited, then start what waits. after_load: what was dropped is said
        together with the message of the load, not instead of it."""
        if self.closed:
            return
        self._deliver()
        for kind in list(self.waiting):
            self._start(kind)
        self._tell(after_load)

    def _drop(self, job):
        if job.said:
            self._gone.append(job.said)
        if job.dropped is not None:
            job.dropped()

    def _tell(self, after_load=False):
        if self.loading:
            return
        gone, self._gone = list(dict.fromkeys(self._gone)), []
        if gone:
            who = gone[0] + "".join(" and " + g[:1].lower() + g[1:] for g in gone[1:])
            text = f"{who} {'was' if len(gone) == 1 else 'were'} not added: {CHANGED}."
            self.win.working.add(text) if after_load else self.win.say(text, "err")

    def _start(self, kind):
        queue = self.waiting.get(kind)
        while queue and kind not in self.now:
            if queue[0].project != self.project:
                self._drop(queue.popleft()); continue
            if not self.can():
                return
            if queue[0].marks != self._thresholds(queue[0].names):
                self._drop(queue.popleft()); continue
            job = queue.popleft(); work = None if job.cancelled else job.prepare()
            if work is None:
                continue
            self._run(job, work)

    def _run(self, job, work):
        def run(log):
            try:
                return work(lambda: job.cancelled)
            except Exception as exc:  # noqa: BLE001 (the reason is shown by `then`)
                return exc
        self._ending = [w for w in self._ending if not w.isFinished()]
        w = job.worker = Worker(run); self.now[job.kind] = job
        w.done.connect(while_alive(self.win, lambda res: self._ended(job, res)))
        if job.line:
            self.win.working.show(job.kind, job.line, job.cancel if job.stops else None)
        w.start()

    def _ended(self, job, res):
        if self.closed:
            return
        self._ending.append(job.worker)  # (a QThread deleted before its end stops the program)
        self.now.pop(job.kind, None); self.win.working.end(job.kind)
        self.ready.append((job, res)); self.go_on()

    def _deliver(self):
        todo, self.ready = self.ready, []
        for job, res in todo:
            if job.project != self.project:
                self._drop(job)
            elif not self.can():
                self.ready.append((job, res))
            elif job.marks != self._thresholds(job.names):
                self._drop(job)
            else:
                try:
                    job.then(res)
                except Exception:  # noqa: BLE001 (logged and said as any other error; the other results go on)
                    traceback.print_exc(); sys.excepthook(*sys.exc_info())

    # ---- the end
    def close(self):
        """The window closes: nothing is delivered any more, and running threads are waited for (Windows stops the program
        with an error when it ends under a running thread). A fit can't be stopped: it is let end."""
        self.closed = True; self.waiting.clear(); self.ready = []
        for job in self.now.values():
            job.cancel(); job.worker.let_go()
        for w in [j.worker for j in self.now.values()] + self._ending:
            if not w.isFinished():
                self.win.hide(); w.wait()

    def wait(self, kind=None):
        """Tests: wait until nothing of this kind (None: of any) runs, and deliver what can be delivered."""
        def running():
            return [j for k, j in self.now.items() if kind in (None, k)]
        while running():
            running()[0].worker.wait(); QtW.QApplication.processEvents()
        QtW.QApplication.processEvents()
