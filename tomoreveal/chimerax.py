"""Continue in ChimeraX (2026-12-18, the user: "after zooming into the segmentation ... I will just do it in ChimeraX and
add that clip here"; no Qt).

`write(...)` makes a folder with a ChimeraX command file (`continue.cxc`) and the structures' surfaces (`.stl`): opened
in ChimeraX it shows the models and the structures where TomoReveal shows them, seen from the same camera (position,
direction, field of view, window size, background, outlines), with the tomogram slice, and a small TomoReveal panel whose
buttons record a clip, which the window then offers to add (2026-12-23; before: commands to type).

ChimeraX's scene: the first model's file coordinates (Å), as ChimeraX opens it; other models are moved there with
`view matrix models`, the structures' surfaces are written in it. Without a model: the tomogram's voxels times the
voxel size (Å), from its first voxel."""
import errno
import os
import re

import numpy as np

from . import models as M
from .common import UserError, hex2rgb, short_name
from .overlays import voxel_size

STL_MOST = 1_500_000      # triangles of one structure's surface in the file at most (a lighter copy above)
CXC = "continue.cxc"
CLIP = "chimerax_clip.mp4"
SLICE = "tomogram_slice.mrc"


def _affine(A, b):
    T = np.eye(4); T[:3, :3] = A; T[:3, 3] = b
    return T


def grid_to_model(mf, place, vox):
    """4 x 4 (column vectors) taking grid voxels (x y z) to the model file's coordinates (Å): models.from_grid."""
    R = M.rot_of(place); c = np.asarray((place or {}).get("centre") or (0, 0, 0), float)
    k = float(vox) / M.scale_of(place)
    A = k * R.T  # (from_grid: (p - c) * k @ R + centre, i.e. A p + b with A = k Rᵀ)
    return _affine(A, mf.centre() - A @ c)


def _apply(T, pts):
    pts = np.asarray(pts, float)
    return pts @ T[:3, :3].T + T[:3, 3]


def _mpl(frame, key):
    try:
        return np.asarray((frame.get("mpl") or {})[key], float).reshape(4, 4)
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def share_shown(spec, ds, frame, k, component=None):
    """How much of structure k (or of one of its objects) this frame shows, 0..1: 0 when it is switched off, hidden in
    the part or the close-up, or peeled away; else its see-through share in this part. A structure a slide has not
    revealed yet counts as shown (the slice is not brought over, the structures are what there is to go on with)."""
    from .look import closeup_factor
    from .parts import class_spec
    key = ds.classes[k]["key"]
    if not class_spec(spec, ds, k).get("show", True):
        return 0.0
    if float((frame.get("vis") or {}).get(key, 0.0)) >= 0.5:
        return 0.0
    from .objects import moves_in
    gone = max([float(om.get("fade") or 0.0) for om in moves_in(frame) if any(q == key and c is None for q, c in om["items"])], default=0.0)
    w = float((frame.get("pop") or {}).get(key, 1.0)) * closeup_factor(frame, key, component) * (1.0 - gone)
    return w if w >= 0.02 else 0.0


def focus_objects(ds, frame, k):
    """The objects of structure k a close-up frame is about (their numbers)."""
    from .parts import target_items
    if float(frame.get("e") or 0.0) <= 0:
        return []
    return [int(c) for q, c in target_items(frame.get("target")) if q == ds.classes[k]["key"] and c is not None]


def scene_of(spec, ds, frame):
    """(grid -> scene 4 x 4, [(model settings, ModelFile, model -> scene 4 x 4, model key)]) for this frame: the first
    shown model is the scene; each model's own place in a step (frames "mpl") counts."""
    shown = []
    for m in M.models_of(spec):
        k = ds.id_of(M.key_of(m)) if hasattr(ds, "id_of") else None
        if k is None or not os.path.exists(str(m.get("path") or "")):
            continue
        if not max(share_shown(spec, ds, frame, k, c) for c in [None, *focus_objects(ds, frame, k)]):
            continue  # (2026-12-23: a model hidden in the part, or switched off, was opened too)
        try:
            mf = M.read(m["path"])
        except (M.UserError, OSError):
            continue
        from .model_steps import movie_place
        place = movie_place(spec, M.key_of(m), ds.shape) or {}  # (2026-12-23: a model not placed yet stands in the
        G = grid_to_model(mf, place,                            # middle; the camera looked elsewhere in ChimeraX)
                          ds.model_info[k][1] if k in getattr(ds, "model_info", {}) else voxel_size(spec, ds))
        Mm = _mpl(frame, M.key_of(m))  # (grid: the model shown = Mm ∘ to_grid; to_grid = G⁻¹)
        to_grid = np.linalg.inv(G) if Mm is None else Mm @ np.linalg.inv(G)
        shown.append((m, mf, to_grid))
    if not shown:
        return _affine(np.eye(3) * float(voxel_size(spec, ds) or 1.0), np.zeros(3)), []
    S = np.linalg.inv(shown[0][2])  # grid -> the first model's file coordinates
    return S, [(m, mf, S @ tg, M.key_of(m)) for m, mf, tg in shown]


def camera_command(pos, foc, up, S, angle, scale, size):
    """ChimeraX commands for the camera at pos looking at foc (grid), in the scene S; angle: TomoReveal's vertical view
    angle (degrees), or scale: the orthographic half height (voxels)."""
    p, f, u = _apply(S, [pos, foc, np.asarray(foc, float) + np.asarray(up, float)])
    back = p - f; dist = float(np.linalg.norm(back)); back /= dist or 1.0
    y = (u - f) - back * float((u - f) @ back); y /= np.linalg.norm(y) or 1.0
    x = np.cross(y, back)
    R = np.c_[x, y, back]
    w, h = size; out = []
    if scale is None:
        hfov = 2 * np.degrees(np.arctan(np.tan(np.radians(float(angle)) / 2) * w / h))  # (ChimeraX: horizontal)
        out.append(f"camera mono fieldOfView {hfov:.4f}")
    else:
        width = 2.0 * float(scale) * (w / h) * float(np.linalg.norm(S[:3, 0]))
        out.append(f"camera ortho fieldWidth {width:.4f}")
    nums = [R[0, 0], R[0, 1], R[0, 2], p[0], R[1, 0], R[1, 1], R[1, 2], p[1], R[2, 0], R[2, 1], R[2, 2], p[2]]
    out.append("view matrix camera " + ",".join(f"{v:.6g}" for v in nums))
    out.append(f"cofr {f[0]:.4f},{f[1]:.4f},{f[2]:.4f}")
    return out


def model_form(spec, ds, frame, m, cam):
    """How the picture draws an atomic model: "surface", "tube", "balls", "cartoon", "sticks" or "mix" (some chains their
    own way): the part's own form, else the close-up look once the model fills enough of the picture."""
    from . import model_detail as D
    look = m.get("look") or {}; key = M.key_of(m); lk = frame.get("lk") if isinstance(frame.get("lk"), dict) else {}
    form = (lk.get("models") or {}).get(key) if isinstance(lk.get("models"), dict) else None
    if form is None:
        how, at = D.close_of(look, "atoms"); k = ds.id_of(key); b = ds.bbox.get(k) if k is not None else None
        if how != "same" and b is not None:
            lo = [b[2].start, b[1].start, b[0].start]; hi = [b[2].stop, b[1].stop, b[0].stop]
            form = how if D.share_of_picture(lo, hi, cam[0], cam[3], cam[4]) >= at else None
    return look.get("draw", "surface") if form in (None, "far") else form


FORM_COMMANDS = {  # after everything of the model is hidden
    "surface": ("surface #{n}{c} resolution {res:g}",), "tube": ("cartoon #{n}{c}",), "cartoon": ("cartoon #{n}{c}",),
    "sticks": ("show #{n}{c} atoms", "style #{n}{c} stick"), "balls": ("show #{n}{c} atoms", "style #{n}{c} sphere")}


def _chain_spec(ids):
    """"/A,B" of chain ids ChimeraX can read ("" when one can't be written: letters and digits only)."""
    ids = [str(i) for i in ids]
    return "/" + ",".join(ids) if ids and all(i.isalnum() for i in ids) else ""


def _form_commands(n, m, own=None, mf=None, form=None, colours=None, hidden=()):
    """How a model is drawn in TomoReveal, as near as ChimeraX's own commands get. form: model_form; colours: the
    part's own {colour, chains}; hidden: chain ids left out of the picture."""
    look = dict(m.get("look") or {}); kind = m.get("kind", "atoms"); one = _colour(own, None) if isinstance(own, str) else None
    if colours:
        look.update(colour=colours.get("colour") or look.get("colour", "one"), chains=colours.get("chains") or [], others="grey")
    if kind == "map":
        level = look.get("contour")
        if level is None and mf is not None:
            level = M.default_contour(mf)
        return ["volume #%d style surface step 1%s%s" % (n, "" if level is None else f" level {float(level):.6g}",
                                                         f" color {one}" if one else "")]
    col = look.get("colour", "file" if kind == "mesh" else "one")
    if kind != "atoms":  # (a .glb keeps the colours in its file)
        return [f"color #{n} {one}"] if one and col == "one" else []
    form = form or look.get("draw", "surface"); res = M.wanted_resolution(look)
    out = [f"hide #{n} atoms,cartoons,surfaces"]
    out += [c.format(n=n, c="", res=res) for c in FORM_COMMANDS.get(form if form != "mix" else look.get("draw", "surface"), FORM_COMMANDS["surface"])]
    if form == "mix":
        for ch, how in (look.get("chain_draw") or {}).items() if isinstance(look.get("chain_draw"), dict) else ():
            c = _chain_spec([ch])
            if c and how in FORM_COMMANDS:
                out += [f"hide #{n}{c} atoms,cartoons,surfaces"] + [x.format(n=n, c=c, res=res) for x in FORM_COMMANDS[how]]
    chains = list(getattr(mf, "chains", None) or []); pal = M.CHAIN_COLOURS
    if col in ("chain", "polymer") and chains and all(_chain_spec([c]) for c in chains):  # TomoReveal's own colours
        ent = list(getattr(mf, "entity", None) or range(len(chains)))
        by = {}
        for i, c in enumerate(chains):
            by.setdefault(pal[(i if col == "chain" else int(ent[i]) if i < len(ent) else 0) % len(pal)], []).append(c)
        out += [f"color #{n}{_chain_spec(cs)} {rgb} target acs" for rgb, cs in by.items()]
    elif col in ("chain", "polymer"):
        out.append(f"color #{n} by{col}")
    elif col == "rainbow":
        out.append(f"rainbow #{n} chains palette {':'.join(M.RAINBOW)}")
    elif col == "element":
        out.append(f"color #{n} byelement")
    elif col == "bfactor":
        out.append(f"color bfactor #{n}")
    elif col == "hydrophobic":
        out.append(f"color byattribute kdHydrophobicity #{n} palette {':'.join(M.HYDRO)}")
    elif one:  # (one colour: the structure's colour in TomoReveal)
        out.append(f"color #{n} {one}")
    want = [c for c in look.get("chains") or [] if c in chains]
    rest = [c for c in chains if c not in want] if want and len(want) < len(chains) else []
    if rest and _chain_spec(rest):  # highlighted chains: the others grey or hidden
        out.append(f"hide #{n}{_chain_spec(rest)} atoms,cartoons,surfaces" if look.get("others") == "hide"
                   else f"color #{n}{_chain_spec(rest)} #b8b8b8 target acs")
    gone = [c for c in hidden or () if c in chains]
    if gone and _chain_spec(gone):
        out.append(f"hide #{n}{_chain_spec(gone)} atoms,cartoons,surfaces")
    return out


def look_commands(spec):
    """The light and the outlines nearest to the look: soft light on dull surfaces (compared with TomoReveal's own
    pictures in ChimeraX 1.10; "lighting soft" alone is much paler)."""
    from .look import OUTLINE_PX, style35
    L = style35(spec); out = []
    if L.get("shading") == "flat" or (L.get("shading") == "bands"):
        out.append("lighting flat")
    elif L.get("shadow", "none") == "none":
        out.append("lighting simple")
    else:
        out += ["lighting soft", "lighting intensity 0.3 ambientIntensity 1.1"]
    out.append("lighting depthCue " + ("false" if L.get("depth_fade", "off") == "off" else "true"))
    out.append("material " + ("shiny" if L.get("shading") == "matcap" else "dull"))
    px = OUTLINE_PX.get(L.get("outline", "off"), 0.0)
    out.append(f"graphics silhouettes true width {px:g} color {'#000000' if L.get('outline_colour') == 'black' else '#26262c'}"
               if px and L.get("outline_colour") != "glow" else "graphics silhouettes false")
    return out


def slice_picture(spec, ds, frame):
    """(grey picture (rows, columns) uint8, its first pixel in the grid (x y z), the grid's directions of its columns and
    rows) of the tomogram slice this frame shows, inside the clip box; None without one (or for a tilted slice)."""
    from .parts import mean_slice
    from .storyboard import clip_box
    if ds.tomo is None or float(frame.get("slice", 0) or 0) <= 0.05 or frame.get("an"):
        return None
    st = spec.get("style") or {}; con = st.get("contrast") or (1, 99); lo, hi = ds.levels(con[0], con[1])
    ax = {"x": 0, "y": 1, 0: 0, 1: 1}.get(frame.get("ax"), 2)
    top = np.array(ds.shape[::-1]) - 1; k = int(np.clip(round(float(frame.get("ak", 0) if ax != 2 else frame["k"])), 0, top[ax]))
    if ax == 2:
        g = np.asarray(mean_slice(ds.tomo, k, int(frame.get("th") or 1)), np.float32)
    else:
        g = np.asarray(ds.tomo[:, :, k] if ax == 0 else ds.tomo[:, k, :], np.float32)
    from .volumes import greys
    g = greys(g, lo, hi if hi > lo else lo + 1.0, st.get("invert"))
    u, v = {0: (1, 2), 1: (0, 2), 2: (0, 1)}[ax]; E = np.eye(3); o = np.zeros(3); o[ax] = k
    cb = clip_box(spec, ds.shape)
    if cb:
        a = np.clip(np.floor(np.asarray(cb[0], float)), 0, top).astype(int); b = np.clip(np.ceil(np.asarray(cb[1], float)), 0, top).astype(int)
        g = g[a[v]:b[v] + 1, a[u]:b[u] + 1]; o[u], o[v] = a[u], a[v]
    return (g, o, E[u], E[v]) if g.size else None


def _matrix(n, T):
    return f"view matrix models #{n}," + ",".join(f"{T[i, j]:.6g}" for i in range(3) for j in range(4))


def clip_file(folder):
    """The next free name for the clip recorded in ChimeraX: one already in the movie is never written over."""
    p = os.path.join(folder, CLIP); i = 2
    while os.path.exists(p):
        p = os.path.join(folder, CLIP.replace(".mp4", f"_{i}.mp4")); i += 1
    return p


def panel_commands(size, clip, fps):
    """The TomoReveal panel in ChimeraX: buttons that record the clip and go back to this view."""
    w, h = size; t = 'buttonpanel "TomoReveal"'
    rows = (("Back to TomoReveal's view", "view tomoreveal 40"),
            ("Start recording", f"movie reset; movie record size {w},{h} supersample 3"),
            ("Turn once around", "turn y 2 180; wait 180"), ("Rock", "turn y 0.5 40; wait 40; turn y -0.5 80; wait 80; turn y 0.5 40; wait 40"),
            ("Stop and send the clip to TomoReveal", f"movie stop; movie encode {_quote(clip)} format h264 framerate {fps} quality higher"))
    return [f"{t} columns 1"] + [f'{t} add "{name}" command {_button(cmd)}' for name, cmd in rows]


def find_program(saved=None):
    """ChimeraX on this computer: the one chosen before, on the PATH, or in its usual folder; None when not found."""
    import glob
    import shutil
    if saved and os.path.exists(saved):
        return saved
    for name in ("chimerax", "ChimeraX", "chimerax-daily"):
        p = shutil.which(name)
        if p:
            return p
    for pat in ("/opt/*/[cC]himera[xX]*/bin/ChimeraX", "/usr/lib/ucsf-chimerax/bin/ChimeraX", "/Applications/ChimeraX*.app/Contents/MacOS/ChimeraX",
                os.path.expanduser("~/Applications/ChimeraX*.app/Contents/MacOS/ChimeraX"),
                "C:/Program Files/ChimeraX*/bin/ChimeraX.exe"):
        got = sorted(glob.glob(pat))
        if got:
            return got[-1]
    return None


def _quote(path):
    """A path as ChimeraX's open and movie commands read it: taken as it is (no escapes) up to a quotation mark with a
    space, a semicolon or the end of the line after it."""
    p = str(path).replace("\\", "/") if os.sep == "\\" else str(path)
    if any(c.isspace() and c != " " or ord(c) < 32 for c in p):
        raise UserError(f"ChimeraX can't open {p!r}: there is a line break or a tab in its name. Rename the file or its folder.")
    for q in ('"', "'"):
        if not re.search(q + r"[\s;]", p):
            return f"{q}{p}{q}"
    raise UserError(f"ChimeraX can't open {p}: it can't read these quotation marks in a name. Rename the file or its folder.")


def _label(name):
    """A name as a command's text (2026-12-24: names come with a project, and one with quotation marks or a line break
    could end the command and start another): marks that end a text become their curly likes, line breaks spaces."""
    s = "".join(c if c.isprintable() else " " for c in str(name)).replace(";", ",").replace('"', "\u201d").replace("'", "\u2019")
    return f'"{s.strip() or "structure"}"'


def _colour(c, default="#000000"):
    """A colour of the project as #rrggbb, whatever its text says."""
    try:
        return "#" + "".join(f"{int(round(255 * v)):02x}" for v in hex2rgb(str(c)))
    except ValueError:
        return default


def _button(cmd):
    """A command inside a button's own quotation marks (there ChimeraX does read escapes)."""
    return '"' + cmd.replace("\\", "\\\\").replace('"', "\\x22") + '"'


def write(folder, spec, ds, frame, cam, size, structures, name="movie", clip=None, models=True, with_slice=True):
    """Write continue.cxc (and the structures' .stl files, the slice's .mrc file) into folder; returns the command
    file's path. cam = (pos, focal point, up, vertical view angle, orthographic scale or None) in grid voxels
    (camera.pose_camera); structures = [(name, colour "#rrggbb", opacity 0..1, PolyData in grid voxels)]; clip: where the
    panel's last button saves the movie; models / with_slice False: without the models / the slice."""
    os.makedirs(folder, exist_ok=True)
    S, mods = scene_of(spec, ds, frame); clip = clip or clip_file(folder)
    w, h = (int(v) for v in size); fps = int((spec.get("output") or {}).get("fps", 30))
    lines = [f"# Made by TomoReveal: the picture of {_label(name)[1:-1]} at the playhead, to continue in ChimeraX.",
             "# Open this file in ChimeraX (File > Open). It closes what is open there. The TomoReveal panel's buttons",
             "# record a clip of what you do; TomoReveal then offers to add it to the movie.",
             "close session", f"windowsize {w} {h}",
             f"set bgColor {_colour((spec.get('style') or {}).get('bg'))}", *look_commands(spec)]
    n = 0
    colours = ((frame.get("lk") or {}) if isinstance(frame.get("lk"), dict) else {}).get("model_colours") or {}
    for m, mf, T, key in mods if models else ():
        n += 1
        lines.append(f"open {_quote(m['path'])}")
        if n > 1:
            lines.append(_matrix(n, T))
        lines += _form_commands(n, m, ((spec.get("classes") or {}).get(key) or {}).get("color"), mf,
                                model_form(spec, ds, frame, m, cam) if m.get("kind", "atoms") == "atoms" else None,
                                colours.get(key), (frame.get("mch") or {}).get(key) or ())
        op = share_shown(spec, ds, frame, ds.id_of(key))
        op = max([op] + [share_shown(spec, ds, frame, ds.id_of(key), c) for c in focus_objects(ds, frame, ds.id_of(key))])
        if op < 0.999:
            lines.append(f"transparency #{n} {round(100 * (1 - op))} target acs")
        lines.append(f"rename #{n} {_label(m.get('name') or os.path.basename(m['path']))}")
    used = set()
    for sname, colour, opacity, mesh in structures:
        if mesh is None or not mesh.n_cells:
            continue
        base = short_name("".join(c if c.isalnum() or c in "-_" else "_" for c in str(sname))) or "structure"
        fn = base; i = 2
        while fn in used:
            fn = f"{base}_{i}"; i += 1
        used.add(fn)
        part = mesh.triangulate()
        if part.n_cells > STL_MOST:
            part = part.decimate(1.0 - STL_MOST / part.n_cells)
        part = part.copy(); part.points = _apply(S, part.points).astype(np.float32)
        path = os.path.join(folder, fn + ".stl"); part.save(path, binary=True)
        if not os.path.exists(path) or os.path.getsize(path) < 84 + 50 * part.n_cells:  # (VTK only prints it: a full disk)
            raise OSError(errno.EIO, f"The surface of {short_name(sname, 60)} could not be written. Free some disk space or choose another folder.")
        n += 1
        lines += [f"open {_quote(path)}", f"rename #{n} {_label(sname)}", f"color #{n} {_colour(colour, '#888888')}"]
        if opacity < 0.999:
            lines.append(f"transparency #{n} {round(100 * (1 - opacity))}")
    got = slice_picture(spec, ds, frame) if with_slice else None
    if got is not None:
        import mrcfile
        g, o, u, v = got; s = float(np.linalg.norm(S[:3, 0])); path = os.path.join(folder, SLICE)
        with mrcfile.new(path, overwrite=True) as f:
            f.set_data(g[None].astype(np.float32)); f.voxel_size = s
        R = S[:3, :3] / s; T = _affine(R @ np.c_[u, v, np.cross(u, v)], S[:3, :3] @ o + S[:3, 3])
        n += 1
        lines += [f"open {_quote(path)}",
                  f"volume #{n} style image region all step 1 level 0,1 level 255,1 color black color white "
                  "imageMode \"full region\" dimTransparency false", _matrix(n, T), f"rename #{n} \"tomogram slice\""]
    lines += camera_command(cam[0], cam[1], cam[2], S, cam[3], cam[4], (w, h))
    lines += ["view name tomoreveal"] + panel_commands((w, h), clip, fps)
    path = os.path.join(folder, CXC)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path
