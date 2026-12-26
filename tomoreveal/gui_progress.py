"""The progress line of work in the background, in the message at the bottom of the stage (plan fix3, rule 10). A message about a
problem (something lost, reset, or to be checked) stays readable: the line stands after it, with its Cancel button, and
goes alone when the work ends. Any other message is replaced by the line, as before."""


class ProgressLine:
    """win.working; win.say passes every message through `said`."""

    def __init__(self, win):
        self.win = win; self.lines = {}  # what kind of work -> (text, cancel or None)
        self.problem = None  # (text, action, "err" or "warn") of a problem on show
        self.last = ("", None, None)  # the last message, without any line of work

    def said(self, text, kind, action):
        """A new message: how it is shown now. A problem keeps the line of work that still goes on."""
        self.last = (text, kind, action); self.problem = (text, action, kind) if text and kind in ("err", "warn") else None
        if self.lines and (self.problem or not text):
            return self._now()
        return text, kind, action

    def add(self, text):
        """Something lost or to be checked, said together with the message on show (several at the end of a job are one)."""
        before = self.last if self.win.snack.isVisible() else ("", None, None)
        self.win.say(f"{before[0]} {text}".strip(), "err", before[2])

    def _now(self):
        texts = [t for t, _c in self.lines.values() if t]; cancel = next((c for _t, c in self.lines.values() if c is not None), None)
        text, own, kind = self.problem or ("", None, None)
        acts = (own if isinstance(own, list) else [own] if own else []) + ([("Cancel", cancel)] if cancel is not None else [])
        return " ".join(([text] if text else []) + texts), kind, acts or None

    def show(self, what, text, cancel=None):
        if self.win.snack.isHidden():
            self.problem = None  # closed, or its time was up
        self.lines[what] = (text or "", cancel); self.win.show_message(*self._now())

    def end(self, what):
        """This work ended: only its line goes; a problem stays for the time it had left."""
        if self.lines.get(what) is None:
            return
        snack = self.win.snack; shown = not snack.isHidden() and self.lines[what][0] in snack.label.text(); left = snack.timer.remainingTime()
        del self.lines[what]
        if shown:
            self.win.show_message(*self._now())
            if self.problem and left > 0:
                snack.timer.start(left)
