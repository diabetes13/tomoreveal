"""Continue in ChimeraX… (2026-12-18): the picture at the playhead written as a ChimeraX command file (chimerax.py), so
a movie recorded there starts where TomoReveal's picture is, and comes back as a clip."""
import os

from PySide6 import QtWidgets as QtW

from . import camera, chimerax as CX, parts, storyboard as sb
from .overlays import voxel_size


def ask_folder(win, start):
    """The folder to write into, or None (Cancel). Tests replace this."""
    d = QtW.QFileDialog.getExistingDirectory(win, "Save the ChimeraX files in", start or os.path.expanduser("~"))
    return d or None


def frame_for(win, pid=None):
    """The plan frame to continue from: the playhead's, or (pid outside it) part pid's last picture."""
    plan = win.editor.plan
    if plan is None or not plan.frames:
        return None
    i = min(max(0, win.frame), len(plan.frames) - 1)
    if pid is not None and plan.frames[i].get("part") != pid:
        idx = [j for j, f in enumerate(plan.frames) if f.get("part") == pid and f.get("phase") in ("main", "pause")]
        if idx:
            i = idx[-1]
    return plan.frames[i]


def structures_in(win, frame):
    """[(name, colour, opacity, surface in grid voxels)] of the structures this frame shows (models are opened from
    their own files)."""
    spec, ds = win.spec, win.st.ds; out = []
    for k, mesh in ds.meshes.items():
        c = ds.classes.get(k) or {}
        if c.get("kind") == "model" or c.get("background") or mesh is None:
            continue
        cs = parts.class_spec(spec, ds, k)
        name, colour = cs.get("name") or c.get("name") or "structure", cs.get("color", "#cccccc")
        op = float(cs.get("opacity", 1.0) if isinstance(cs.get("opacity", 1.0), (int, float)) else 1.0)
        w = CX.share_shown(spec, ds, frame, k)  # (2026-12-23: also what a close-up hides or fades)
        own = [] if w >= 0.999 else [o for o in CX.focus_objects(ds, frame, k) if CX.share_shown(spec, ds, frame, k, o)]
        meshes = [x for x in (ds.comp_mesh(k, o) for o in own) if x is not None and x.n_cells]
        if w:  # (see-through, with its objects in focus on top of it: as in the picture)
            out.append((name, colour, op * w, mesh))
        if meshes:
            import pyvista as pv
            out.append((name, colour, op, meshes[0] if len(meshes) == 1 else pv.merge(meshes)))
    return out


def continue_in(win, pid=None):
    """Write the ChimeraX files for the picture at the playhead (or part pid's last picture); returns the command
    file's path, or None."""
    if win.spec is None or win.st.ds is None:
        return None
    f = frame_for(win, pid)
    if f is None or f.get("card"):
        win.say("Put the playhead on a part that shows the tomogram or a model (not a card or a clip) first.", "err")
        return None
    out = win.spec.get("output") or {}; w, h = out.get("size", [1920, 1080]); st = win.spec.get("style") or {}
    fr = sb.Framer(win.st.ds.shape, w / h, float(st.get("fov", 30)), bool(st.get("ortho", False)))
    cam = camera.pose_camera(fr, f["pose"])
    shown = structures_in(win, f)
    if voxel_size(win.spec, win.st.ds) is None:
        win.say(CX.NO_VOXEL_SIZE, "err"); return None
    if not shown and not CX.scene_of(win.spec, win.st.ds, f)[1]:
        win.say("This picture shows no structure or model to bring into ChimeraX. Put the playhead where one shows first.", "err")
        return None
    start = os.path.expanduser(win.folder_le.text().strip()) if hasattr(win, "folder_le") else ""
    folder = ask_folder(win, start)
    if not folder:
        return None
    stem = (win.name_le.text().strip() if hasattr(win, "name_le") else "") or "movie"
    stem = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in os.path.splitext(stem)[0]) or "movie"
    sub = os.path.join(folder, f"{stem}_chimerax")
    try:
        path = CX.write(sub, win.spec, win.st.ds, f, cam, (w, h), shown, name=stem)
    except OSError as exc:
        win.say(f"The ChimeraX files could not be written in {folder}: {exc.strerror or exc}", "err")
        return None
    cmd = f'open "{path}"'

    def copy():
        QtW.QApplication.clipboard().setText(cmd)
        win.say("Copied. Paste it into ChimeraX's command line.", "ok")
    win.say(f"Saved {CX.CXC} in {sub}. In ChimeraX, open it: the same view. Record your movie (the file says how), then "
            "add it here with + Add a part ▸ Video clip…", "ok", ("Copy the open command", copy))
    win._chimerax_last = path
    return path
