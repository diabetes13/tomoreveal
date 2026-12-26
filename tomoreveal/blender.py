"""To Blender and back (2026-12-24, the user: "make it blender compatible, where you can take the movie and import into
blender and the other way round"; no Qt).

`write` makes a folder with the movie as a Blender scene: `open_in_blender.py` (blender_script.py) builds it from
`scene.json` (camera, colours, opacities and the reveal, frame by frame), the surfaces (.ply) and the tomogram slices
(slice.mp4). `read_back` reads what that script's buttons send: a camera (`camera_part`), objects (`model_of`), a movie
or numbered pictures (`pictures_to_movie`).

Blender's scene: the tomogram's middle at the origin, x y z as in the tomogram (both are right-handed: nothing is
mirrored); one Blender unit is 100 nm (without a voxel size: the longest side is 20 units)."""
import json
import os
import shutil
import uuid

import numpy as np

from . import blender_script as BS
from . import camera
from . import models as M
from . import storyboard as sb
from .common import UserError, __version__, hex2rgb, read_json, short_name
from .overlays import voxel_size

SCRIPT = "open_in_blender.py"
MOST = 6_000_000     # triangles of one surface at most (a lighter copy above)
SLICE_SIDE = 1280    # pixels of the slice pictures' longer side at most
NM_PER_UNIT = 100.0


# ---- places: grid (voxels) <-> Blender

def units(ds, vox):
    """(Blender units per voxel, the grid point at Blender's origin)."""
    unit = float(vox) / 10.0 / NM_PER_UNIT if vox else 20.0 / max(ds.shape)
    return unit, (np.array(ds.shape[::-1], float) - 1.0) / 2.0


def quaternion(R):
    from scipy.spatial.transform import Rotation
    x, y, z, w = Rotation.from_matrix(R).as_quat()
    return np.array([w, x, y, z])


def matrix_keys(mats, frames=None):
    """[[frame, location 3, quaternion 4, scale 3], ...] of 4 x 4 matrices, one per frame; still stretches left out. The
    quaternion never jumps to its opposite (Blender would turn the long way round between two frames)."""
    rows, last = [], None
    for T in mats:
        A = np.asarray(T, float); s = np.linalg.norm(A[:3, :3], axis=0); q = quaternion(A[:3, :3] / np.where(s > 0, s, 1.0))
        if last is not None and q @ last < 0:
            q = -q
        last = q; rows.append(np.r_[A[:3, 3], q, s])
    return [[f, *v] for f, v in keys(rows, 1e-6)]


def keys(values, tol=1e-4):
    """[[frame from 1, value], ...]: only frames whose value differs from a neighbour's (one key: it never changes)."""
    V = [np.atleast_1d(np.asarray(v, float)) for v in values]; n = len(V)
    move = [float(np.abs(V[i + 1] - V[i]).max()) > tol for i in range(n - 1)]
    if not any(move):
        return [[1, _plain(values[0])]]
    # (the first and last frame too; a slow drift below tol per frame is caught by comparing with the last key)
    out, kept = [], None
    for i in range(n):
        if i in (0, n - 1) or (i < n - 1 and move[i]) or move[i - 1] or float(np.abs(V[i] - kept).max()) > tol:
            out.append([i + 1, _plain(values[i])]); kept = V[i]
    return out


def _plain(v):
    a = np.asarray(v, float)
    return round(float(a), 6) if a.ndim == 0 else [round(float(x), 7) for x in a]


# ---- what a frame shows

def camera_matrix(pos, foc, up):
    """Camera to world, as Blender's cameras stand: x right, y up, looking along -z."""
    back = np.asarray(pos, float) - np.asarray(foc, float); back = back / (np.linalg.norm(back) or 1.0)
    y = np.asarray(up, float); y = y - back * float(y @ back); y = y / (np.linalg.norm(y) or 1.0)
    T = np.eye(4); T[:3, :3] = np.c_[np.cross(y, back), y, back]; T[:3, 3] = pos
    return T


def reveal_plane(s, shape):
    """(point, direction) in the grid of the plane above which a frame shows the structures (as Renderer.draw)."""
    nz, ny, nx = shape; cut = s.get("cut") or ("above" if s.get("reveal") else "none"); far = 2.0 * max(shape)
    if s.get("ax") == "any" and s.get("an") is not None:
        n = np.asarray(s["an"], float); n = n / (np.linalg.norm(n) or 1.0); mid = (np.array([nx, ny, nz], float) - 1.0) / 2.0
        return mid + n * {"above": float(s["ak"]) + 0.5, "all": -far}.get(cut, far), n
    i = "xyz".index(s["ax"]) if s.get("ax") in ("x", "y") else 2
    n = np.eye(3)[i]; k = int(s["ak"]) if i < 2 else int(s["k"])
    return n * {"above": k + 0.5, "all": -far}.get(cut, far), n


def plane_matrix(p, n):
    """A matrix whose z runs along n, at p."""
    z = np.asarray(n, float); a = np.eye(3)[0 if abs(z[0]) < 0.9 else 1]; y = np.cross(z, a); y /= np.linalg.norm(y)
    T = np.eye(4); T[:3, :3] = np.c_[np.cross(y, z), y, z]; T[:3, 3] = p
    return T


def _shown(spec, ds, L35, s, k, comp=None):
    """(colour 0..1, opacity) of structure k (or one of its objects) in frame s."""
    from .look import appearance
    from .objects import moves_in
    from .parts import class_spec
    col, op = appearance(spec, ds, L35, s, k, comp); key = ds.classes[k]["key"]
    if not class_spec(spec, ds, k).get("show", True):
        return col, 0.0
    op *= 1.0 - float((s.get("vis") or {}).get(key, 0.0)); op *= float((s.get("pop") or {}).get(key, 1.0))
    for om in moves_in(s):
        if any(q == key and (c is None or c == comp) for q, c in om["items"]):
            op *= 1.0 - float(om.get("fade") or 0.0)
    return tuple(min(1.0, max(0.0, float(v))) for v in col), min(1.0, max(0.0, float(op)))


def left_behind(spec, plan):
    """What the scene does not take along, in plain words (said in the window and in the folder's note)."""
    fr = plan.frames; out = []

    def add(there, words):
        if there:
            out.append(words)
    add(any(f.get("card") for f in fr), "cards and video clips")
    add(any(f.get("blend") for f in fr) or any(float(f.get("card_fade", 1.0)) < 1.0 for f in fr), "dissolves and fades between parts (they become cuts)")
    from .surface_styles import MESH_KINDS, colour_of
    styles = [c.get("style") or {} for c in (spec.get("classes") or {}).values() if isinstance(c, dict) and c.get("show", True)]
    looks = [p.get("look") or {} for p in spec.get("shots") or []]
    styles += [v for lk in looks for v in (lk.get("styles") or {}).values() if isinstance(v, dict)]
    add(any(colour_of(q) is not None for q in styles) or any((m.get("look") or {}).get("colour", "one") != "one" for m in M.models_of(spec))
        or any(lk.get("model_colours") for lk in looks), "colours by height, size, distance or chain (one colour for each structure or model there)")
    add(any(q.get("kind") in MESH_KINDS for q in styles), "mesh and line styles")
    add(any(f.get("crop") for f in fr), "the crop of a slice")
    fx = [f.get("fx") or {} for f in fr]; add(any(k in x for x in fx for k in ("cut", "fade", "pulse", "glow")), "a close-up's effects (growing in, pulse, glow)")
    add(any(lk.get("soften") for lk in looks), "smoother or flat surfaces of single parts")
    add((spec.get("overlays") or {}) or spec.get("annotations"), "text, arrows, the legend and the scale bar")
    add(spec.get("cuts"), "cuts (boxes, planes, wedges)")
    add(spec.get("fills"), "fills")
    add(any(f.get("om") or f.get("om2") for f in fr), "objects that turn or lift")
    add(any(f.get("mch") or f.get("mfx") or f.get("mor") for f in fr), "moving or hidden chains and morphs")
    add(any(f.get("an") is not None and float(f.get("slice") or 0) > 0.05 for f in fr), "slices along a tilted direction")
    add(True, "the look's outlines and shadows (Blender draws with its own light)")
    return out


# ---- writing

def _clipped(mesh, spec, shape):
    cb = sb.clip_box(spec, shape)
    if not cb or not mesh.n_cells:
        return mesh
    (lo, hi) = cb
    for i in range(3):
        for at, side in ((lo[i] - 0.5, 1.0), (hi[i] + 0.5, -1.0)):
            n = [0.0, 0.0, 0.0]; n[i] = side; o = [0.0, 0.0, 0.0]; o[i] = at
            if mesh.n_cells and ((np.asarray(mesh.points)[:, i] - at) * side).min() < 0:
                mesh = mesh.clip(normal=n, origin=o, invert=False)
    return mesh


def _without(ren, ds, k, cids):
    """(the structure's surface without these objects, {object: its surface}); the whole and {} when they can't be told apart."""
    mesh = ds.meshes[k]
    rest = ren._without_objects(mesh, k, cids) if cids and ren is not None else None
    return (mesh, {}) if rest is None else (rest, {c: ds.comp_mesh(k, c, plain=True) for c in cids})


def _file(folder, used, name):
    base = short_name("".join(c if c.isalnum() or c in "-_" else "_" for c in str(name)), 80) or "structure"; fn = base; i = 2
    while fn.lower() in used:
        fn = f"{base}_{i}"; i += 1
    used.add(fn.lower())
    return fn + ".ply"


def surfaces(spec, ds, frames, folder, ren, unit, mid, step):
    """The structures' .ply files and what each shows, frame by frame."""
    from .look import part_style35
    from .parts import class_spec, target_items
    focus = {}
    for f in frames:
        if float(f.get("e") or 0) > 0:
            for key, c in target_items(f.get("target")):
                if c is not None:
                    focus.setdefault(key, set()).add(int(c))
    L = {}; styles = [L.setdefault(json.dumps(f.get("lk") or {}, sort_keys=True, default=str), part_style35(spec, f.get("lk") or {})) for f in frames]
    models = {M.key_of(m): m for m in M.models_of(spec)}; out, used = [], set(); todo = [k for k in ds.meshes if ds.meshes[k] is not None]
    for n, k in enumerate(todo):
        step("Writing the surfaces", n, len(todo)); c = ds.classes.get(k) or {}; key = c.get("key")
        if c.get("background") or not class_spec(spec, ds, k).get("show", True):
            continue
        cids = [] if key in models else sorted(focus.get(key, ()))
        rest, own = _without(ren, ds, k, cids); name = class_spec(spec, ds, k).get("name") or c.get("name") or "structure"
        for comp, mesh, label in [(None, rest, name)] + [(o, m, f"{name}, object {o}") for o, m in own.items()]:
            if mesh is None or not mesh.n_cells:
                continue
            look = [_shown(spec, ds, L35, s, k, comp) for s, L35 in zip(frames, styles)]
            if not any(o > 0.002 for _c, o in look):
                continue
            mesh = _clipped(mesh, spec, ds.shape).triangulate()
            if not mesh.n_cells:
                continue
            if mesh.n_cells > MOST:
                mesh = mesh.decimate(1.0 - MOST / mesh.n_cells)
            fn = _file(folder, used, label); tri = np.asarray(mesh.faces).reshape(-1, 4)[:, 1:]
            if key not in models:
                tri = tri[:, ::-1]  # (our surfaces are wound inwards; Blender takes the outside from the winding)
            else:
                from .models import _winding
                tri = tri if _winding(mesh) > 0 else tri[:, ::-1]
            BS.write_ply(os.path.join(folder, fn), (np.asarray(mesh.points, float) - mid) * unit, tri)
            o = dict(name=label, file=fn, key=key, colour=keys([c_ for c_, _o in look], 1e-3), opacity=keys([o_ for _c, o_ in look], 1e-3))
            if any((f.get("mpl") or {}).get(key) for f in frames):  # (a model's own place in a step)
                S = np.eye(4); S[:3, :3] *= unit; S[:3, 3] = -mid * unit; Si = np.linalg.inv(S)
                o["matrix"] = matrix_keys([S @ np.asarray((f.get("mpl") or {}).get(key) or np.eye(4), float).reshape(4, 4) @ Si for f in frames])
            out.append(o)
    return out


def slices(spec, ds, frames, folder, fps, unit, mid, step):
    """slice.mp4 (one grey picture per frame) and where the slice lies in each; None when no frame shows one."""
    from .chimerax import slice_picture
    from .encode import BT709, ffmpeg_exe, start_ffmpeg
    from PIL import Image
    import subprocess
    if ds.tomo is None or not any(float(f.get("slice") or 0) > 0.05 for f in frames):
        return None
    side = max(ds.shape); r = min(1.0, SLICE_SIDE / side)
    big = [0, 0]; got = {}

    def sig(f):
        return (f.get("k"), f.get("ax"), f.get("ak"), f.get("th"), float(f.get("slice") or 0) > 0.05, f.get("an") is not None, bool(f.get("card")))
    for f in frames:  # (every picture's size first: one size for the movie file)
        q = sig(f)
        if q not in got and not f.get("card"):
            axis = {"x": (1, 0), "y": (2, 0)}.get(f.get("ax"), (2, 1)); got[q] = True
            big = [max(big[0], ds.shape[axis[0]]), max(big[1], ds.shape[axis[1]])]
    W, H = (max(16, int(round(v * r)) // 2 * 2) for v in big); path = os.path.join(folder, "slice.mp4")
    cmd = [ffmpeg_exe(), "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",  # (as movies are: "gray" came out 1.5 % darker)
           "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
           *BT709, "-c:v", "libx264", "-crf", "14", "-g", "10", "-bf", "0", "-pix_fmt", "yuv420p", path]
    with open(os.path.join(folder, "slice.log"), "wb") as log:
        p = start_ffmpeg(cmd, stdin=subprocess.PIPE, stderr=log); last = None; pic = bytes(3 * W * H); T = np.eye(4); mats, ops = [], []; fail = None
        try:
            for i, f in enumerate(frames):
                if i % 25 == 0:
                    step("Writing the tomogram slices", i, len(frames))
                q = sig(f)
                if q != last:
                    last = q; g = None if f.get("card") else slice_picture(spec, ds, f)
                    here = g is not None
                    if here:
                        a, o, u, v = g; h, w = a.shape
                        pic = Image.fromarray(a).resize((W, H), Image.BILINEAR if (w, h) != (W, H) else Image.NEAREST).convert("RGB").tobytes()
                        T = np.eye(4); T[:3, 0] = u * w * unit; T[:3, 1] = v * h * unit; T[:3, 2] = np.cross(u, v)
                        T[:3, 3] = (o - 0.5 * (u + v) - mid) * unit  # (a voxel's picture reaches half a voxel to each side)
                p.stdin.write(pic); mats.append(T); ops.append(float(f.get("slice") or 0) if here else 0.0)
            p.stdin.close()
        except BrokenPipeError:
            fail = "FFmpeg stopped"
        except BaseException:
            p.kill(); p.wait(); raise
        code = p.wait()
    text = open(os.path.join(folder, "slice.log"), encoding="utf-8", errors="replace").read().strip(); os.remove(os.path.join(folder, "slice.log"))
    if code or fail:
        raise UserError(f"The pictures of the slices could not be written: {(text.splitlines() or [fail or 'FFmpeg stopped'])[-1]}")
    return dict(file="slice.mp4", matrix=matrix_keys(mats), opacity=keys(ops, 1e-3))


def write(folder, spec, ds, plan, ren=None, name="movie", with_slice=True, step=lambda what, i, n: None):
    """Write the scene's folder (new, or one written before: its files are replaced, what came back is kept); returns
    (the script's path, [what is not taken along])."""
    out = spec.get("output") or {}; w, h = (int(v) for v in out.get("size", [1920, 1080])); fps = int(out.get("fps", 30))
    frames = plan.frames
    if not frames or all(f.get("card") for f in frames):
        raise UserError("The movie has no part that shows the tomogram, a structure or a model yet.")
    vox = voxel_size(spec, ds); unit, mid = units(ds, vox); st = spec.get("style") or {}
    fr = sb.Framer(ds.shape, w / h, float(st.get("fov", 30)), bool(st.get("ortho", False)))
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, ".writing"); shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    try:
        mats, fovs, tall, reach = [], [], [], [1e9, 0.0]; pose = next(f["pose"] for f in frames if f.get("pose") is not None)
        for f in frames:
            pose = f.get("pose") if f.get("pose") is not None else pose
            pos, foc, up, angle, scale = camera.pose_camera(fr, pose); T = camera_matrix(pos, foc, up)
            d = float(np.linalg.norm(pos - mid)); reach = [min(reach[0], d), max(reach[1], d)]
            T[:3, 3] = (T[:3, 3] - mid) * unit; mats.append(T); fovs.append(angle); tall.append(None if scale is None else 2.0 * scale * unit)
        r = float(np.linalg.norm(np.array(ds.shape))) * unit
        cam = dict(matrix=matrix_keys(mats), clip=[round(max(1e-3 * unit, 0.02 * (reach[0] * unit - r / 2)), 6) if reach[0] * unit > r / 2 else round(0.2 * unit, 6),
                                                   round(reach[1] * unit + 2 * r, 4)])
        cam["height" if fr.ortho else "fov"] = keys(tall if fr.ortho else fovs, 1e-5)
        planes = [reveal_plane(f, ds.shape) for f in frames]
        parts, seen = [], None
        for i, f in enumerate(frames):
            if f.get("part") != seen:
                seen = f.get("part"); p = next((q for q in spec["shots"] if q.get("id") == seen), None)
                parts.append([i + 1, sb.part_name(p, spec, ds) if p else "Part"])
        data = dict(tomoreveal=__version__, id=uuid.uuid4().hex[:12], name=str(name), fps=fps, size=[w, h], frames=len(frames), unit=unit,
                    centre=[float(v) for v in mid], shape=[int(v) for v in ds.shape], angstrom=float(vox or 1.0),
                    background=[float(v) for v in hex2rgb(st.get("bg", "#000000"))], camera=cam, parts=parts,
                    reveal=matrix_keys([plane_matrix((q - mid) * unit, n) for q, n in planes]),
                    objects=surfaces(spec, ds, frames, tmp, ren, unit, mid, step),
                    slice=slices(spec, ds, frames, tmp, fps, unit, mid, step) if with_slice else None)
        BS.write_json(os.path.join(tmp, BS.SCENE), data)
        with open(BS.__file__, encoding="utf-8") as f:
            code = f.read()
        line = 'FOLDER = ""'
        if code.count(line + " ") != 1:
            raise RuntimeError("blender_script.py has no FOLDER line")
        with open(os.path.join(tmp, SCRIPT), "w", encoding="utf-8") as f:
            f.write(code.replace(line, "FOLDER = " + repr(os.path.abspath(folder)), 1))
        lost = left_behind(spec, plan)
        with open(os.path.join(tmp, "READ_ME.txt"), "w", encoding="utf-8") as f:
            f.write(f"{name}: made by TomoReveal {__version__} for Blender.\n\nIn Blender, open the Scripting tab, open {SCRIPT} and press Run. "
                    "Keep the files of this folder together.\n\nIn the 3D view press N and choose the TomoReveal tab to send the camera, "
                    "objects or a rendered movie back.\n\nNot taken along: " + "; ".join(lost) + ".\n")
        for fn in _written_before(folder):
            os.remove(os.path.join(folder, fn))
        for fn in os.listdir(tmp):
            os.replace(os.path.join(tmp, fn), os.path.join(folder, fn))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return os.path.join(folder, SCRIPT), lost


def _written_before(folder):
    """The surfaces an earlier write put here (named in its scene.json), so none stays behind under an old name."""
    try:
        old = [str(o["file"]) for o in read_json(os.path.join(folder, BS.SCENE))["objects"]]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    return [f for f in old if f == os.path.basename(f) and f.endswith(".ply") and os.path.isfile(os.path.join(folder, f))]


# ---- back from Blender

def read_back(path):
    """What a .json written by the script's buttons holds: dict(what="camera" / "objects", ...)."""
    try:
        d = read_json(path)
    except (OSError, ValueError, RecursionError):
        raise UserError(f"{os.path.basename(path)} could not be read. Send it from Blender again.") from None
    if not isinstance(d, dict) or d.get("what") not in ("camera", "objects"):
        raise UserError(f"{os.path.basename(path)} was not sent by TomoReveal's buttons in Blender.")
    return d


def _ratio(d, shape):
    """How many of the shown grid's voxels one voxel of the sent scene is (the volume may be shown at half size now)."""
    try:
        r = np.array(shape, float) / np.array(d["shape"], float)
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        raise UserError("This file was not made by TomoReveal's buttons in Blender. Send your work from the TomoReveal tab there.") from None
    if r.shape != (3,) or not np.isfinite(r).all() or r.min() <= 0 or r.max() / r.min() > 1.1:
        raise UserError("This was made in Blender for another tomogram: its size does not fit this one. Open the project you "
                        "sent to Blender, then add it again.")
    near = [v for v in (0.25, 0.5, 1.0, 2.0, 4.0) if abs(float(np.median(r)) / v - 1.0) < 0.1]
    return near[0] if near else float(np.median(r))


def _places(P, r):
    """Voxel numbers on the shown grid, scaled as everything else in the settings is (parts.bin_spec)."""
    return np.asarray(P, float) * r


def camera_part(d, shape):
    """A camera path part that flies exactly as the camera in Blender did."""
    r = _ratio(d, shape); rows = d.get("frames")
    try:
        fps = float(d.get("fps") or 0); unit = float(d["unit"]); mid = np.array(d["centre"], float); track = []
        for f in rows:
            m = np.array(f["matrix"], float).reshape(3, 4); R = m[:, :3] / np.linalg.norm(m[:, :3], axis=0)
            pos = _places(m[:, 3] / unit + mid, r); mids = _places(mid, r)
            dist = max(float((mids - pos) @ -R[:, 2]), 0.05 * max(shape))  # (it looks at the depth of the tomogram's middle)
            v = [*pos, *(pos - R[:, 2] * dist), *R[:, 1]]
            fov = float(f["fov"]) if f.get("fov") else 0.0; tall = float(f["height"]) / unit * r if f.get("height") else 0.0
            track.append([round(float(x), 5) for x in (*v, fov, tall)])
        ok = len(track) > 1 and fps > 0 and np.isfinite(np.array(track)).all()
    except (KeyError, TypeError, ValueError):
        ok = False
    if not ok:
        raise UserError("The camera from Blender could not be read. Send it again (at least two frames).")
    if len(track) / fps > sb.LONGEST:
        raise UserError(f"The camera from Blender lasts more than {sb.LONGEST / 3600:.0f} hour. Check the frame rate in Blender and send it again.")
    return sb.new_part("path", source=dict(kind="track", items=[]), track=track, seconds=round(len(track) / fps, 4), caption="")


def pictures_to_movie(folder, fps, start=1, out=None):
    """An MP4 of numbered pictures (0001.png, ...) rendered in Blender."""
    from .encode import ffmpeg_exe, start_ffmpeg, video_args
    names = sorted(f for f in os.listdir(folder) if f.lower().endswith(".png") and os.path.splitext(f)[0].isdigit())
    if not names:
        raise UserError(f"There are no numbered pictures (0001.png, 0002.png, ...) in {folder}.")
    nums = [int(os.path.splitext(f)[0]) for f in names]
    if nums != list(range(nums[0], nums[0] + len(nums))):
        gap = next(a + 1 for a, b in zip(nums, nums[1:]) if b != a + 1)
        raise UserError(f"Picture {gap} is missing. Render the pictures in Blender to the end first.")
    out = out or BS.free_name(os.path.dirname(os.path.abspath(folder)), os.path.basename(os.path.normpath(folder)), ".mp4")
    digits = len(os.path.splitext(names[0])[0]); pat = os.path.join(folder.replace("%", "%%"), f"%0{digits}d.png")
    r = start_ffmpeg([ffmpeg_exe(), "-y", "-v", "error", "-framerate", f"{float(fps):g}", "-start_number", str(nums[0]), "-i", pat, *video_args("mp4"), out],
                     run=True, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode or not os.path.isfile(out):
        raise UserError("The pictures could not be made into a movie: " + ((r.stderr or "").strip().splitlines() or ["FFmpeg stopped"])[-1])
    return out


def _true_size(path, d, vox, r):
    """The object's file, or a copy of it in the size it has with today's voxel size. The files are in Å, by the voxel size
    known when the scene was sent (25 Dec 2026: set or corrected since then, the object came back 10 times too small)."""
    try:
        was = float(d.get("angstrom") or 0)
    except (TypeError, ValueError):
        was = 0.0
    k = float(vox) * r / was if vox and np.isfinite(was) and was > 0 else 1.0
    if abs(k - 1.0) < 1e-3:
        return path
    try:
        pts, tri = BS.read_ply(path)
    except (OSError, ValueError):
        raise UserError(f"{os.path.basename(path)} could not be read. Send the objects from Blender again.") from None
    new = BS.free_name(os.path.dirname(path), os.path.splitext(os.path.basename(path))[0] + "_sized", ".ply")
    BS.write_ply(new, pts * k, tri)
    return new


def models_of_back(d, folder, shape, vox=None):
    """[(model settings, colour "#rrggbb")] of the objects sent: each a mesh model at the place it had in Blender. vox: the
    shown voxel size (Å), to keep them inside the volume as every model is (else each Undo would only undo that)."""
    r = _ratio(d, shape); out = []
    if not isinstance(d.get("objects") or [], list):
        raise UserError("The objects from Blender could not be read. Send them again.")
    for o in d.get("objects") or []:
        try:
            fn = os.path.basename(str(o["file"])); path = os.path.join(folder, fn); at = [float(v) for v in _places(o["middle"], r)]
            col = [min(1.0, max(0.0, float(v))) for v in o.get("colour") or (0.7, 0.7, 0.7)][:3]
            if len(at) != 3 or len(col) != 3 or not np.isfinite([*at, *col]).all():
                raise ValueError("three numbers each")
        except (KeyError, TypeError, ValueError):
            raise UserError("The objects from Blender could not be read. Send them again.") from None
        if not os.path.isfile(path):
            raise UserError(f"{fn} is missing beside the file Blender wrote. Keep them together.")
        path = _true_size(path, d, vox, r)
        m = M.new_model(path, str(o.get("name") or "From Blender")); m["place"] = dict(centre=at, rot=[1.0, 0.0, 0.0, 0.0], on=None); m["marker"] = "none"
        if vox:
            half = (lambda b: (np.array(b[1::2]) - np.array(b[0::2])) / 2.0 / float(vox))(M.read(path).mesh.bounds)
            m["place"] = M.kept_inside(m["place"], -half, half, shape)
        srgb = [12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055 for v in col]
        out.append((m, "#" + "".join(f"{int(round(255 * v)):02x}" for v in srgb)))
    if not out:
        raise UserError("No objects came with this file. Select them in Blender and send them again.")
    return out


def find_program(saved=None):
    """Blender on this computer: the one chosen before, on the PATH, or in its usual folders; None when not found."""
    import glob
    if saved and os.path.exists(saved):
        return saved
    p = shutil.which("blender")
    if p:
        return p
    for pat in ("/opt/blender*/blender", os.path.expanduser("~/blender*/blender"), "/snap/bin/blender",
                "/Applications/Blender*.app/Contents/MacOS/Blender", os.path.expanduser("~/Applications/Blender*.app/Contents/MacOS/Blender"),
                "C:/Program Files/Blender Foundation/Blender*/blender.exe"):
        got = sorted(glob.glob(pat))
        if got:
            return got[-1]
    return None
