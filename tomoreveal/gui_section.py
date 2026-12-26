"""PLAN-looks 8.4: the window side of the painted cross-section: + Add a part ▸ Painted cross-section (MovieEditor
calls `add`) and the part's own row, Depth behind the cut. The cut itself is in the Cuts list (Movie step), where it can
be moved, tilted, or set to sweep through the volume during the part."""
from . import section as sec
from .gui_look import _setv, _slider


def add(editor, after=None):
    """A new cross-section part after the part under the playhead, with its cut (one Undo step)."""
    w = editor.win; ds = w.st.ds
    if editor.spec is None or ds is None:
        return
    part, cut = sec.new_section(editor.spec, ds.shape)
    editor.insert(part, after)
    w.say("Added a painted cross-section: the volume cut across and seen from above, with "
          f"{sec.DEPTH:.0f} voxels behind the cut fading into the background. Its cut ({cut['name']}) is in the Cuts "
          "list, where it can be moved or set to sweep through.", "ok")


def section_rows(panel, pid, p, form):
    """Depth behind the cut, in voxels."""
    if sec.section_of(p) is None:
        return
    w = panel.win

    def put(v):
        part = panel.part(pid)
        if part is None:
            return
        if any(w.editor.is_locked(p["id"]) for p in sec.sharing(w.spec, part) or [part]):
            _setv(row, sec.depth_of(part)); return  # (the halves of a split one share the cut: a locked half would change too)
        sec.set_depth(w.spec, part, float(v)); w.schedule(0)
    row = _slider(2, 200, lambda v: f"{v}", put)  # (the unit is in the row's name: "voxels" did not fit the box)
    _setv(row, sec.depth_of(p))
    tip = ("Depth behind the cut: how far behind the cut the structures show, fading into the background; nothing "
           "further shows. The cut itself is in the Cuts list")
    for x in (row, row.s):
        x.setToolTip(tip)
    form.addRow("Depth behind the cut (voxels)", row)
    panel._section_depth = row
