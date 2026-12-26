"""Continue in ChimeraX (2026-12-18, the user: "after zooming into the segmentation ... I will just do it in ChimeraX and
add that clip here"; no Qt).

`write(...)` makes a folder with a ChimeraX command file (`continue.cxc`) and the structures' surfaces (`.stl`): opened
in ChimeraX it shows the models and the structures where TomoReveal shows them, seen from the same camera (position,
direction, field of view, window size, background), so a movie recorded there starts on TomoReveal's picture and can
come back as a clip (+ Add a part ▸ Video clip…).

ChimeraX's scene: the first model's file coordinates (Å), as ChimeraX opens it; other models are moved there with
`view matrix models`, the structures' surfaces are written in it. Without a model: the tomogram's voxels times the
voxel size (Å), from its first voxel."""
import os

import numpy as np

from . import models as M
from .model_steps import movie_place
from .overlays import voxel_size

STL_MOST = 1_500_000      # triangles of one structure's surface in the file at most (a lighter copy above)
CXC = "continue.cxc"
CLIP = "chimerax_clip.mp4"
NO_VOXEL_SIZE = "Type the voxel size in the Data step first."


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
    om = frame.get("om") or {}
    gone = float(om.get("fade") or 0.0) if any(q == key and c is None for q, c in om.get("items") or []) else 0.0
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
    vox = voxel_size(spec, ds); shown = []  # (P-04: the size typed in the Data step wins over the file's)
    if vox is None:
        raise M.UserError(NO_VOXEL_SIZE)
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
        G = grid_to_model(mf, movie_place(spec, M.key_of(m), ds.shape) or {}, vox)  # (P-14: one never placed stands in the middle)
        Mm = _mpl(frame, M.key_of(m))  # (grid: the model shown = Mm ∘ to_grid; to_grid = G⁻¹)
        to_grid = np.linalg.inv(G) if Mm is None else Mm @ np.linalg.inv(G)
        shown.append((m, mf, to_grid))
    if not shown:
        return _affine(np.eye(3) * vox, np.zeros(3)), []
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


def _form_commands(n, m, own=None):
    """How a model is drawn in TomoReveal, as near as ChimeraX's own commands get."""
    look = m.get("look") or {}; own = own if isinstance(own, str) and own.startswith("#") else None
    if m.get("kind") == "map":  # (its contour level and colour)
        try:
            lvl = look.get("contour"); lvl = M.default_contour(M.read(m["path"])) if lvl is None else float(lvl)
        except (M.UserError, OSError):
            return [f"color #{n} {own}"] if own else []
        return [f"volume #{n} style surface level {lvl:.6g}" + (f" color {own}" if own else "")]
    if m.get("kind") != "atoms":
        return []
    draw = look.get("draw", "surface"); out = []
    if draw == "surface":
        out += [f"hide #{n} atoms,cartoons", f"surface #{n} resolution {M.wanted_resolution(look):g}"]
    elif draw == "tube":
        out += [f"hide #{n} atoms", f"cartoon #{n}"]
    elif draw == "balls":
        out += [f"show #{n} atoms", f"style #{n} sphere", f"hide #{n} cartoons"]
    col = look.get("colour", "one")
    if col == "chain":
        out.append(f"color #{n} bychain")
    elif col == "polymer":
        out.append(f"color #{n} bypolymer")
    elif col == "rainbow":
        out.append(f"rainbow #{n}")
    elif col == "element":
        out.append(f"color #{n} byhetero")
    elif col == "bfactor":
        out.append(f"color bfactor #{n}")
    elif col == "hydrophobic":
        out.append(f"color byattribute kdHydrophobicity #{n} palette cyanmaroon")
    elif own:  # (one colour: the structure's colour in TomoReveal)
        out.append(f"color #{n} {own}")
    return out


def _quote(path):
    return '"' + str(path).replace('"', '\\"') + '"'


def write(folder, spec, ds, frame, cam, size, structures, name="movie"):
    """Write continue.cxc (and the structures' .stl files) into folder; returns the command file's path.
    cam = (pos, focal point, up, vertical view angle, orthographic scale or None) in grid voxels (camera.pose_camera);
    structures = [(name, colour "#rrggbb", opacity 0..1, PolyData in grid voxels)]."""
    os.makedirs(folder, exist_ok=True)
    S, mods = scene_of(spec, ds, frame)
    w, h = (int(v) for v in size)
    lines = [f"# Made by TomoReveal: the picture of {name} at the playhead, to continue in ChimeraX.",
             "# Open this file in ChimeraX (File > Open, or: open <this file>). Then move, turn and change things,",
             "# record your movie and add it to TomoReveal with + Add a part > Video clip.",
             *(["# The tomogram slice is not brought over: only the models and the structures' surfaces."]
               if float(frame.get("slice", 0) or 0) > 0.05 else []),
             "close session", f"windowsize {w} {h}",
             f"set bgColor {(spec.get('style') or {}).get('bg', '#000000')}", "lighting soft", "graphics silhouettes false"]
    n = 0
    for m, mf, T, key in mods:
        n += 1
        lines.append(f"open {_quote(m['path'])}")
        if n > 1:
            nums = [T[0, 0], T[0, 1], T[0, 2], T[0, 3], T[1, 0], T[1, 1], T[1, 2], T[1, 3], T[2, 0], T[2, 1], T[2, 2], T[2, 3]]
            lines.append(f"view matrix models #{n}," + ",".join(f"{v:.6g}" for v in nums))
        lines += _form_commands(n, m, ((spec.get("classes") or {}).get(key) or {}).get("color"))
        lines.append(f"rename #{n} {_quote(m.get('name') or os.path.basename(m['path']))}")
    used = set()
    for sname, colour, opacity, mesh in structures:
        if mesh is None or not mesh.n_cells:
            continue
        base = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(sname)) or "structure"
        fn = base; i = 2
        while fn in used:
            fn = f"{base}_{i}"; i += 1
        used.add(fn)
        part = mesh.triangulate()
        if part.n_cells > STL_MOST:
            part = part.decimate(1.0 - STL_MOST / part.n_cells)
        part = part.copy(); part.points = _apply(S, part.points).astype(np.float32)
        path = os.path.join(folder, fn + ".stl"); part.save(path, binary=True)
        n += 1
        lines += [f"open {_quote(path)}", f"rename #{n} {_quote(sname)}", f"color #{n} {colour}"]
        if opacity < 0.999:
            lines.append(f"transparency #{n} {round(100 * (1 - opacity))}")
    lines += camera_command(cam[0], cam[1], cam[2], S, cam[3], cam[4], (w, h))
    fps = int((spec.get("output") or {}).get("fps", 30))
    clip = os.path.join(folder, CLIP)
    lines += ["", "# To record (turn, move, then stop):",
              f"# movie record size {w},{h}", "# ... your commands, for example: turn y 2 90; wait 90",
              f"# movie encode {_quote(clip)} framerate {fps}"]
    path = os.path.join(folder, CXC)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path
