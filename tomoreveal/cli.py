"""
TomoReveal - slice-sweep and segmentation-reveal movies for cryo-ET tomograms.

    tomoreveal                          open the desktop program
    tomoreveal tomo.mrc seg.ORSSession  open it with these files loaded
    tomoreveal demo                     open it with a small made-up tomogram (checks the installation)

Without the window:
    tomoreveal list    session.ORSSession
    tomoreveal inspect session.ORSSession   (or a folder of sessions; add --json for machine-readable output)
    tomoreveal movie   tomo.mrc --session session.ORSSession --roi SegWiz --view oblique,top --focus "light ves" -o out.mp4
    tomoreveal movie   tomo.mrc --features tomo__membrane.mrc tomo__ribosome.mrc --threshold 0.5 --clip 0,400,0,600,10,50
    tomoreveal preview tomo.mrc --session session.ORSSession --roi SegWiz
    tomoreveal extract session.ORSSession --roi SegWiz -o seg_out --masks
    tomoreveal app                      the same controls in a web browser instead of a window

On Linux, add --headless on a computer without a display or a working graphics driver (needs the conda package mesalib).
If the command "tomoreveal" is not found, use "python -m tomoreveal" in its place.
"""
import argparse
import json
import math
import os
import re
import sys

import numpy as np

from .common import UserError, VIEWS, __version__, hex2rgb, read_json
from . import methods
from .dragonfly import OrsSession, describe_session, guess_roi
from .gui import cmd_demo, cmd_gui, cmd_icon
from .movie import render_movie
from .render import get_font
from .storyboard import build_plan, default_spec, focus_shot, left_out, main_range
from .studio import Studio
from .volumes import write_mrc
from .webapp import cmd_app


def cli_studio(args):
    st = Studio(headless=getattr(args, "headless", False), smooth=getattr(args, "smooth", 15), step=getattr(args, "mesh_step", 1),
                keep_background=getattr(args, "keep_background", False))
    st.default_thr = args.threshold
    paths = [p for p in (getattr(args, "tomogram", None), args.session, args.labels) if p] + list(args.features)
    roi = None
    if args.roi:
        if len(args.roi) > 1:
            raise UserError("give one --roi (use the app or 'all plain ROIs' via --roi __all_rois__ to combine ROIs)")
        roi = args.roi[0]
    info = st.load(paths, roi=roi, as_features=args.features, as_tomogram=[getattr(args, "tomogram", None)], as_labels=[args.labels])
    if not st.can_show:
        raise UserError("nothing to show: give a tomogram and/or a segmentation (--session, --labels, --features)")
    args.class_settings = {}  # structure id -> its --classes entry, found before any renaming
    if args.classes:  # keyed by label number or name
        for t, v in read_json(args.classes).items():
            for k in _structures(st.ds, t, "--classes", missing_ok=True):
                args.class_settings[k] = v; st.ds.classes[k].update({kk: vv for kk, vv in v.items() if kk in ("name", "color")})
    return st, info


def _structures(ds, token, opt, missing_ok=False):
    """Structure ids named by a token: a label number as printed, or a name in any letter case."""
    def show(ks):
        return ", ".join(f"{ds.classes[k]['label']} {ds.classes[k]['name']} ({ds.classes[k]['source_title']})" for k in ks)
    t = str(token).strip()
    hits = [k for k, c in ds.classes.items() if t == str(c.get("label"))]
    if len({ds.classes[k]["source"] for k in hits}) > 1:
        raise UserError(f"{opt} {t}: more than one segmentation has a structure {t}: {show(hits)}. Give the name instead.")
    hits = hits or [k for k, c in ds.classes.items() if t.lower() == c["name"].lower()]
    if not hits and not missing_ok:
        raise UserError(f"{opt} '{t}': no such structure. Available: {show(ds.classes)}")
    return hits


def cli_spec(st, args):
    spec = default_spec(st.ds); ds = st.ds
    def picked(text, opt):
        return {k for t in (text or "").split(",") if t.strip() for k in _structures(ds, t, opt)}
    only, excl, ov = picked(args.only, "--only"), picked(args.exclude, "--exclude"), getattr(args, "class_settings", {})
    for k in ds.classes:
        c = spec["classes"][ds.key_of(k)]
        if only:
            c["show"] = k in only
        if k in excl:
            c["show"] = False
        if "show" in ov.get(k, {}):
            c["show"] = bool(ov[k]["show"])
        if k not in ds.meshes:
            c["show"] = False
    spec["style"].update(bg=args.bg, contrast=list(args.contrast), invert=args.invert, ortho=args.ortho, fov=args.fov)
    spec["view"]["zoom"] = args.zoom
    if getattr(args, "clip", None):
        if len(args.clip) != 6:
            raise UserError("--clip needs six numbers: X0,X1,Y0,Y1,Z0,Z1")
        c = args.clip; spec["clip"] = dict(x=c[0:2], y=c[2:4], z=c[4:6], fit=True)
    if st.match_note:
        print("  " + st.match_note)
    if st.shape_note:
        print("  " + st.shape_note)
    if st.data_note:
        print("  " + st.data_note)
    spec["output"].update(size=list(args.size), aa=not args.no_aa)
    several = len({c["source"] for c in ds.classes.values()}) > 1
    for k in sorted(ds.classes):
        c = spec["classes"][ds.key_of(k)]
        if c["show"]:
            print(f"  class {ds.classes[k]['label']:>3}  {c['color']}  {ds.classes[k]['voxels']:>12,} voxels  {c['name']}"
                  + (f"  ({ds.classes[k]['source_title']})" if several else ""))
    return spec


def parse_views(spec):
    out = []
    for s in spec.split(","):
        s = s.strip()
        if s in VIEWS:
            out.append((s, *VIEWS[s]))
        else:
            try:
                t, a = (float(x) for x in s.split(":")); out.append((f"tilt{t:g}_az{a:g}", t, a))
            except ValueError:
                raise UserError(f"unknown view '{s}'. Presets: {', '.join(VIEWS)}; or TILT:AZIMUTH in degrees, e.g. 30:20")
    return out


def cmd_movie(args):
    st, _ = cli_studio(args); spec = cli_spec(st, args); ds = st.ds
    spec["style"].update(legend=not args.no_legend, slice_label=not args.no_slice_label, title=args.title or "")
    if args.scale_bar:
        from .overlays import set_item, set_show
        set_show(spec, "scale_bar", True)
        if args.scale_bar != "auto":
            set_item(spec, "scale_bar", length_nm=float(args.scale_bar))
    if args.voxel_nm:
        spec["data"] = dict(voxel_size_nm=float(args.voxel_nm))
    spec["z_range"] = list(args.z_range) if args.z_range else None
    formats = [f.strip() for f in (args.format or "mp4").split(",") if f.strip()]
    from .encode import FORMATS
    bad = [f for f in formats if f not in FORMATS]
    if bad:
        raise UserError(f"--format: unknown {', '.join(bad)}; choose from {', '.join(FORMATS)}")
    spec["output"].update(fps=args.fps, formats=formats, codec=args.codec, file_size=args.file_size)
    if args.crf is not None:  # --crf overrides --file-size
        spec["output"]["crf"] = args.crf
    for part in spec["shots"]:  # by type, never by position
        if part["type"] == "slide":
            part["seconds"] = args.sweep_seconds
        elif part["type"] == "overview":
            part.update(on=args.end != "none", motion=args.end, seconds=args.end_seconds, angle=args.rock_angle)
    for name in args.focus or []:
        hits = _structures(ds, name, "--focus")
        if hits[0] not in ds.meshes:
            raise UserError(f"--focus '{name}': no such structure. Available: {', '.join(c['name'] for k, c in ds.classes.items() if k in ds.meshes)}")
        spec["shots"].append(focus_shot({"class": ds.key_of(hits[0])}, ds.classes[hits[0]]["name"], seconds=args.focus_seconds))
    for i, why in left_out(spec, build_plan(spec, ds)):
        print(f"note: part {i} is left out: {why}", file=sys.stderr)
    views = parse_views(args.view); base, ext = os.path.splitext(args.out)
    for name, tilt, az in views:
        out = args.out if len(views) == 1 else f"{base}_{name}{ext or '.mp4'}"
        spec["view"].update(tilt=tilt, az=az)
        fdir = None
        if args.frames_dir:
            fdir = args.frames_dir if len(views) == 1 else os.path.join(args.frames_dir, name)
        def prog(i, n, img, name=name):
            if i % 25 == 0 or i == n:
                print(f"\r  {name}: {i}/{n} frames", end="", flush=True)
        n, secs = render_movie(st.ren, spec, out, frames_dir=fdir, transparent=args.transparent_frames, progress=prog, poster=not args.no_poster,
                               sources=methods.sources(st))
        from .encode import output_paths
        print(f"\r  {n} frames, {secs:.1f} s" + " " * 40)
        for path in output_paths(out, spec["output"]["formats"]).values():
            print(f"  wrote {path}  ({os.path.getsize(path) / 1e6:.1f} MB)")
        print(f"  settings and a methods paragraph: {os.path.basename(methods.paths_for(out)[1])}")


def parts_wanted(text, n):
    """'2-4' or '1,3' (as numbered on the timeline, from 1) -> sorted positions from 0."""
    out = set()
    for bit in (text or "").split(","):
        bit = bit.strip()
        if not bit:
            continue
        try:
            a, _, b = bit.partition("-"); a = int(a); b = int(b) if b else a
        except ValueError:
            raise UserError(f"--parts: '{bit}' is not a part number or a range such as 2-4") from None
        if not (1 <= a <= b <= n):
            raise UserError(f"--parts: the movie has parts 1 to {n} ('{bit}' is outside)")
        out.update(range(a - 1, b))
    return sorted(out)


RENDER_QUALITY = {"draft": (960, 540), "hd": (1920, 1080), "4k": (3840, 2160)}


def _window_pieces():
    """--reuse: the same kept pieces as the window (its Preferences folder and size), else the usual folder."""
    from . import pieces as P
    try:
        from PySide6 import QtCore
        _, folder, gb = P.cache_prefs(QtCore.QSettings("TomoReveal", "TomoReveal").value)
    except Exception:  # noqa: BLE001 (no Qt, or a damaged settings file: the usual folder)
        folder, gb = None, P.DEFAULT_GB
    return dict(dir=folder, limit_gb=gb)


def cmd_render(args):
    """PLAN-3.7 17.1: the movie of saved projects, as Make movie makes it in the window."""
    import re
    import time
    from . import pieces as P
    from .encode import FORMATS, output_paths
    from .estimate import QUALITIES
    from .movie import movie_frames
    from .prepare import make_ready, open_project
    headless = args.headless
    if not headless:
        from .render import card_without_screen, no_screen, use_card_without_screen
        if no_screen():  # no window can open: the graphics card without one (EGL), else the processor
            ok, _ = card_without_screen()
            if ok:
                use_card_without_screen()
            else:
                headless = True
                print("No screen and no graphics card that draws without one: drawing on the processor (slower).")
    for path in args.project:
        t0 = time.time(); name = os.path.basename(path)
        st, spec, data = open_project(path, args.data_folder or (), headless=headless, log=lambda *a: None)
        ui = data.get("ui") or {}
        q = ui.get("quality") if isinstance(ui.get("quality"), int) and 0 <= ui.get("quality", -1) < len(QUALITIES) else 1
        size = RENDER_QUALITY.get(args.quality) or QUALITIES[q][1]
        spec["output"]["size"] = list(size)
        if args.format:
            fm = [f.strip() for f in args.format.split(",") if f.strip()]
            bad = [f for f in fm if f not in FORMATS]
            if bad:
                raise UserError(f"--format: unknown {', '.join(bad)}; choose from {', '.join(FORMATS)}")
            spec["output"]["formats"] = fm
        if args.parts:
            keep = set(parts_wanted(args.parts, len(spec["shots"])))
            for i, p in enumerate(spec["shots"]):
                if i not in keep:
                    p["on"] = False
        movie = re.sub(r"[^\w\-. ]+", "_", ui.get("movie_name") or os.path.splitext(name)[0]).strip() or "tomogram_reveal"
        movie = re.sub(r"\.(mp4|mov)$", "", movie, flags=re.I) + ".mp4"
        folder = os.path.expanduser(ui.get("movie_folder") or os.path.dirname(os.path.abspath(path)))
        out = args.out or os.path.join(folder, movie)
        if args.out and (os.path.isdir(args.out) or args.out.endswith(os.sep)):
            out = os.path.join(args.out, movie)
        if len(args.project) > 1 and args.out and not os.path.isdir(args.out):
            raise UserError("With several projects, -o must be a folder.")
        on = [p for p in spec["shots"] if p.get("on", True)]
        secs = sum(float(p.get("seconds", 0)) for p in on)
        print(f"Project   {name} ({len(on)} part{'s' if len(on) != 1 else ''}, about {secs:.0f} s, {size[0]} \u00d7 {size[1]}, "
              f"{int(spec['output'].get('fps', 30))} fps)", flush=True)
        t1 = time.time(); make_ready(st, spec, log=lambda t: print(f"          {t}", flush=True))
        files = [os.path.basename(s["path"]) for s in methods.sources(st)]
        print(f"Data      {', '.join(files)}", flush=True)
        print(f"Surfaces  ready ({time.time() - t1:.1f} s)", flush=True)
        plan = build_plan(spec, st.ds)
        for i, why in left_out(spec, plan):
            print(f"Left out  part {i} ({why})", flush=True)
        reuse = _window_pieces() if args.reuse else None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        except OSError as exc:
            raise UserError(f"The movie folder could not be made: {os.path.dirname(os.path.abspath(out))} ({exc.strerror or exc}).")
        job = movie_frames(st.ren, spec, out, frames_dir=args.frames_dir, sources=methods.sources(st), reuse=reuse)
        n = len(job); t2 = time.time()
        try:
            told = False
            for i, n, img in job:
                if not told and job.made:  # (the card's name only once something was drawn: asked before, VTK can crash)
                    told = True
                    from .diagnose import card_name, renderer_string
                    try:
                        rw = st.ren.pl.ren_win
                        note = " (without a screen)" if rw.GetClassName() == "vtkEGLRenderWindow" else ""
                        print(f"\rDrawing   {card_name(renderer_string(rw))}{note}", flush=True)
                    except Exception:  # noqa: BLE001
                        pass
                if i % 25 == 0 or i == n:
                    print(f"\rMovie     frame {i} of {n} \u00b7 {time.time() - t2:.0f} s", end="", flush=True)
        except OSError as exc:  # a full disk, a folder that went away, FFmpeg that stopped: a plain message
            job.close(); print()
            raise UserError(f"The movie could not be written: {exc.strerror or exc}.") from exc
        except BaseException:
            job.close(); print(); raise
        print(f"\rMovie     {n} frames in {time.time() - t2:.0f} s" + (f" ({job.made} made, {job.reused} reused)" if job.reused else "") + " " * 20)
        paths = list(job.paths.values())
        print(f"Saved     {paths[0]} ({os.path.getsize(paths[0]) / 1e6:.0f} MB)")
        extra = [os.path.basename(p) for p in paths[1:] + ([job.poster] if job.poster else []) + list(methods.paths_for(paths[0]))]
        print(f"          {', '.join(extra)}")
        if job.note:
            print(f"Note      {job.note}")
        st._drop_renderer()


def cmd_preview(args):
    from PIL import Image, ImageDraw
    st, _ = cli_studio(args); spec = cli_spec(st, args)
    if args.z is not None and not 0 <= args.z < st.ds.shape[0]:
        raise UserError(f"--z needs a slice number from 0 to {st.ds.shape[0] - 1}")
    spec["style"].update(legend=False, slice_label=False)
    views = parse_views(args.view) if args.view != "oblique" else [(n, *v) for n, v in VIEWS.items()]
    size = (640, 360) if args.size[0] >= args.size[1] else (360, 640)
    spec["output"]["size"] = list(size)
    cols = min(4, len(views)); rows = math.ceil(len(views) / cols)
    sheet = Image.new("RGB", (cols * size[0], rows * size[1]), args.bg); font = get_font(20)
    for i, (name, tilt, az) in enumerate(views):
        spec["view"].update(tilt=tilt, az=az)
        plan = build_plan(spec, st.ds); frames = plan.frames
        # halfway through the first slide that shows structures
        reveal = next((p["id"] for p in spec["shots"] if p["type"] == "slide" and p.get("structures") in ("above", "all")
                       and main_range(plan, p["id"])), None)
        idx = [j for j, s in enumerate(frames) if s["part"] == reveal and s["phase"] == "main"] or list(range(len(frames)))
        s = dict(frames[idx[len(idx) // 2]])
        if args.z is not None:
            s["k"] = args.z
        im = Image.fromarray(st.ren.draw(s, spec, size, aa="fxaa")[..., :3])  # no smoothing setting here: Fast
        ImageDraw.Draw(im).text((12, 8), f"--view {name}", fill=(255, 255, 0), font=font)
        sheet.paste(im, ((i % cols) * size[0], (i // cols) * size[1]))
    sheet.save(args.out)
    print(f"wrote {args.out}  ({len(views)} views)")


def cmd_list(args):
    ses = OrsSession(args.session)
    print(f"{args.session}  (Dragonfly {ses.version})")
    for im in ses.images():
        nx, ny, nz = im["dims"]
        print(f"  [image    ] {nx} x {ny} x {nz}  {im['voxel']:.3f} A  {'':19}  {im['title']}")
    for o in ses.objects(args.all):
        nx, ny, nz = o["dims"]
        vox = f"{o['voxels']:>12,} voxels" if o["voxels"] >= 0 else " " * 19
        print(f"  [{o['kind']:9}] {nx} x {ny} x {nz}  {o['voxel']:.3f} A  {vox}  {o['title']}")
        if o["kind"] == "multi-ROI" and args.classes:
            lab, classes = ses.read_multiroi(o)
            cnt = np.bincount(lab.ravel().astype(np.int64), minlength=len(classes) + 1)
            for k, c in classes.items():
                print(f"        {k:>3}  {c['color']}  {cnt[k]:>12,}  {c['name']}")


def _session_paths(target):
    if target == "demo" and not os.path.exists(target):
        raise UserError("The demo data has no Dragonfly session: it is a tomogram file and a label file. "
                        "There is nothing to inspect. Give a .ORSSession file or a folder that holds some.")
    if os.path.isdir(target):
        found = sorted(os.path.join(target, f) for f in os.listdir(target) if f.lower().endswith(".orssession"))
        if not found:
            raise UserError(f"There is no Dragonfly session (.ORSSession file) in the folder {target}. "
                            "inspect only reads Dragonfly sessions.")
        return found
    if not os.path.isfile(target):
        raise UserError(f"File not found: {target}")
    if not target.lower().endswith(".orssession"):
        raise UserError(f"{os.path.basename(target)} is not a Dragonfly session (.ORSSession file). "
                        "inspect only reads Dragonfly sessions; tomograms and label files need no inspection.")
    return [target]


def _fmt_values(v, limit=12):
    if isinstance(v, dict):
        items = [f"{k}: {x}" for k, x in v.items()]
    elif isinstance(v, list):
        items = [f"{x:g}" if isinstance(x, float) else str(x) for x in v]
    else:
        return str(v)
    more = f"  ... ({len(items) - limit} more)" if len(items) > limit else ""
    return ", ".join(items[:limit]) + more


def print_description(d):
    print(f"{d['path']}")
    print(f"  Dragonfly version {d['dragonfly_version']}")
    for o in d["images"] + d["objects"]:
        nx, ny, nz = o["grid"]
        notes = [n for n, on in (("Dragonfly undo copy, skipped", o.get("undo_copy")),
                                 ("single slice, cannot be shown", o.get("single_slice"))) if on]
        line = f"\n  [{o['kind']}] {o['title']}\n    grid {nx} x {ny} x {nz} voxels, {o['voxel_nm']:.3f} nm per voxel"
        if o["kind"] != "image":
            line += f", TotalLabelSize {o['total_label_size']:,}"
        print(line + "".join(f"\n    ({n})" for n in notes))
        if o["kind"] == "multi-ROI":
            print(f"    DataTypesScalarValues: {o['data_types']}  (from {o['data_types_source']})")
            for sl in o["slots"]:
                code = sl["type_code"]
                cs = f", type code {code['one_based']} if numbered from 1 / {code['zero_based']} if from 0" if code else ""
                print(f"    {sl['slot']}: {sl['decoded_as']} ({sl['guid_kind'] or 'no GUID'}{cs}), {sl['size']} entries")
                print(f"      " + (sl["error"] if "error" in sl else _fmt_values(sl["values"])))
        if "error" in o:
            print(f"    PROBLEM: {o['error']}")
        for what, rule in (o.get("rules") or {}).items():
            print(f"    {what}: {rule}")
        if o.get("table"):
            if "decoded_voxels" in o:
                ok = "matches" if o["decoded_voxels"] == o["total_label_size"] else "DOES NOT MATCH"
                print(f"    decoded {o['decoded_voxels']:,} labelled voxels ({ok} TotalLabelSize)")
            print(f"    {'label':>5} | {'voxels':>12} | {'colour':7} | visible | name")
            for r in o["table"]:
                vis = "?" if r["visible"] is None else ("yes" if r["visible"] else "no")
                print(f"    {r['label']:>5} | {r['voxels']:>12,} | {r['colour'] or '-':7} | {vis:7} | {r['name']}")


def cmd_inspect(args):
    paths = _session_paths(args.session)
    descs = [describe_session(p) for p in paths]
    if args.json:
        print(json.dumps(descs if len(descs) > 1 else descs[0], indent=2))
        return
    for i, d in enumerate(descs):
        if i:
            print("\n" + "-" * 70)
        print_description(d)


def cmd_extract(args):
    ses = OrsSession(args.session)
    if args.roi and len(args.roi) > 1:
        objs = [ses.find(r) for r in args.roi]
    else:
        name = args.roi[0] if args.roi else guess_roi(ses.objects())
        objs = [o for o in ses.objects() if o["kind"] == "ROI"] if name == "__all_rois__" else [ses.find(name)]
    lab, classes = ses.read_selection(objs); vox, sizes = objs[0]["voxel"], objs[0]["sizes"]
    print(f"segmentation: {', '.join(o['title'] for o in objs)}  grid {lab.shape[::-1]}  {vox:.3f} A/voxel")
    os.makedirs(args.out, exist_ok=True)
    if lab.dtype.itemsize > 2:  # MRC has no 32-bit integer mode
        print("  note: label numbers above 32767 are written as float32 (whole numbers)")
    write_mrc(os.path.join(args.out, "labels.mrc"), lab.astype(np.float32) if lab.dtype.itemsize > 2 else lab, sizes)
    json.dump({str(k): v for k, v in classes.items()}, open(os.path.join(args.out, "classes.json"), "w"), indent=2)
    cnt = np.bincount(lab.ravel().astype(np.int64), minlength=max(classes, default=0) + 1)
    for k, c in classes.items():
        print(f"  {k:>3}  {c['color']}  {cnt[k]:>12,} voxels  {c['name']}")
        if args.masks and cnt[k]:
            safe = re.sub(r"[^\w\-]+", "_", c["name"]).strip("_") or f"class{k}"
            write_mrc(os.path.join(args.out, f"mask_{k:02d}_{safe}.mrc"), (lab == k).astype(np.int8), sizes)
    print(f"wrote {args.out}/labels.mrc and classes.json" + (" and per-class masks" if args.masks else ""))


def validate_args(args):
    """Values that would fail late with a traceback, or quietly give the wrong movie: a clear message now."""
    size, con, zr, c = (getattr(args, k, None) for k in ("size", "contrast", "z_range", "clip"))
    if size is not None and (len(size) != 2 or min(size) < 16):
        sys.exit("tomoreveal: --size needs WIDTHxHEIGHT, each at least 16, for example 1920x1080")
    if con is not None and (len(con) != 2 or not 0 <= con[0] < con[1] <= 100):
        sys.exit("tomoreveal: --contrast needs LOW,HIGH percentiles with 0 <= LOW < HIGH <= 100, for example 1,99")
    if zr is not None and (len(zr) != 2 or not 0 <= zr[0] <= zr[1]):
        sys.exit("tomoreveal: --z-range needs FIRST,LAST slice numbers (from 0) with FIRST <= LAST, for example 10,40")
    if c is not None and (len(c) != 6 or c[0] > c[1] or c[2] > c[3] or c[4] > c[5]):
        sys.exit("tomoreveal: --clip needs six numbers X0,X1,Y0,Y1,Z0,Z1, each first number at most the second")
    if getattr(args, "fps", 1) < 1:
        sys.exit("tomoreveal: --fps needs at least 1 frame per second")
    if not 1 <= getattr(args, "fov", 30) <= 179:
        sys.exit("tomoreveal: --fov needs an angle from 1 to 179 degrees")
    bg, bar = getattr(args, "bg", None), getattr(args, "scale_bar", None)
    try:
        hex2rgb(bg or "#000000")
    except ValueError:
        sys.exit(f"tomoreveal: --bg needs a colour name or #rrggbb, for example black or #202020 (not {bg})")
    try:
        bar_ok = bar in (None, "auto") or float(bar) > 0
    except ValueError:
        bar_ok = False
    if not bar_ok:
        sys.exit(f"tomoreveal: --scale-bar needs 'auto' or a length in nm, for example 100 (not {bar})")
    if size is not None and (size[0] % 2 or size[1] % 2):
        print(f"note: the size is rounded down to {size[0] // 2 * 2}x{size[1] // 2 * 2} (the video needs even numbers)")
    if getattr(args, "cmd", None) == "preview" and not os.path.splitext(args.out)[1]:
        args.out += ".png"  # the image writer chooses the format by the extension (movies get theirs from --format)


def build_parser():
    ap = argparse.ArgumentParser(prog="tomoreveal", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=__version__)
    ap.add_argument("--diagnose", action="store_true",
                    help="say what draws the pictures (graphics card or processor), the video encoder and the versions, then stop")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("gui", help="open the desktop program (default when no command is given)")
    p.add_argument("files", nargs="*", help="optional tomogram / segmentation files to open straight away")
    p.add_argument("--outdir", default=None, help="folder for finished movies (remembered between sessions)")
    p.add_argument("--headless", action="store_true", help="software rendering on Linux (no graphics card; needs the conda package mesalib)")
    p.set_defaults(func=cmd_gui)

    p = sub.add_parser("icon", help=argparse.SUPPRESS); p.add_argument("path"); p.set_defaults(func=cmd_icon)
    p = sub.add_parser("flat-bench", help=argparse.SUPPRESS)  # 3.7 3.1.1: time and memory of each flat-sheet step
    p.add_argument("files", nargs="+"); p.add_argument("--structure", required=True, help="the structure's name")
    p.add_argument("--gaps", type=int, default=3); p.add_argument("--flatness", type=float, default=3.0)
    p.set_defaults(func=cmd_flat_bench)

    p = sub.add_parser("look-sheet", help=argparse.SUPPRESS)  # PLAN-looks 0.2: the same view in every look, for comparing
    p.add_argument("files", nargs="+", help="data files, or one .tomoreveal project")
    p.add_argument("--out", default="look_sheet.png"); p.add_argument("--size", dest="sheet_size", default="640x360")
    p.add_argument("--looks", default=None, help="comma-separated look names (default: all)")
    p.add_argument("--headless", action="store_true"); p.add_argument("--data-folder", action="append")
    p.set_defaults(func=cmd_look_sheet)
    p = sub.add_parser("demo", help="write a small made-up tomogram + segmentation and open it (checks that the installation works)")
    p.add_argument("--folder", default=None, help="where to write the demo files (default: a temporary folder)")
    p.add_argument("--no-gui", action="store_true", help="only write the files")
    p.add_argument("--outdir", default=None); p.add_argument("--headless", action="store_true")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("app", help="the same controls in a web browser instead of a window")
    p.add_argument("files", nargs="*", help="optional tomogram / segmentation files to open straight away")
    p.add_argument("--port", type=int, default=8765); p.add_argument("--no-browser", action="store_true")
    p.add_argument("--outdir", default="tomoreveal_output", help="folder for finished movies")
    p.add_argument("--headless", action="store_true", help="software rendering on Linux for machines without a display (needs the conda package mesalib)")
    p.set_defaults(func=cmd_app)

    def seg_args(p):
        p.add_argument("--session", help="Dragonfly .ORSSession file")
        p.add_argument("--roi", action="append", help="multi-ROI or ROI name (or a unique part of it)")
        p.add_argument("--labels", help="integer label volume (.mrc/.tif) instead of a session")
        p.add_argument("--features", nargs="+", default=[], help="easymode / Ais score volumes (<tomogram>__<feature>.mrc), one structure each")
        p.add_argument("--threshold", type=float, default=0.5, help="score threshold 0-1 for --features (default 0.5)")
        p.add_argument("--classes", help="classes.json to override names/colours/show")

    def render_args(p):
        p.add_argument("tomogram", help="tomogram (.mrc/.rec/.map/.tif) on the same grid as the segmentation")
        seg_args(p)
        p.add_argument("--view", default="oblique", help=f"comma-separated presets ({', '.join(VIEWS)}) or TILT:AZIMUTH; one output per view. "
                       "For a negative tilt write it with =, for example --view=-30:20")
        p.add_argument("--only", help="comma-separated class names or numbers to show")
        p.add_argument("--exclude", help="comma-separated class names or numbers to hide")
        p.add_argument("--keep-background", action="store_true", help="do not auto-hide the background class")
        p.add_argument("--size", type=lambda s: tuple(int(x) for x in s.lower().split("x")), default=(1920, 1080), help="WxH (default 1920x1080)")
        p.add_argument("--bg", default="#000000", help="background colour (name or #rrggbb)")
        p.add_argument("--contrast", type=lambda s: tuple(float(x) for x in s.split(",")), default=(1.0, 99.0), help="low,high grey-level percentiles")
        p.add_argument("--invert", action="store_true", help="invert tomogram contrast")
        p.add_argument("--smooth", type=int, default=15, help="surface smoothing iterations, 0 = raw voxel surface")
        p.add_argument("--mesh-step", type=int, default=1, help="surface coarseness; 2 or 3 speeds up very large tomograms")
        p.add_argument("--fov", type=float, default=30.0); p.add_argument("--ortho", action="store_true", help="orthographic projection")
        p.add_argument("--zoom", type=float, default=1.0); p.add_argument("--no-aa", action="store_true", help="disable anti-aliasing (faster)")
        p.add_argument("--clip", type=lambda s: [int(x) for x in s.split(",")], metavar="X0,X1,Y0,Y1,Z0,Z1",
                       help="keep only this box of the tomogram (voxel indices from 0, inclusive)")
        p.add_argument("--headless", action="store_true", help="software rendering on Linux for machines without a display (needs the conda package mesalib)")

    p = sub.add_parser("list", help="list the images and segmentations stored in a Dragonfly session")
    p.add_argument("session"); p.add_argument("--classes", action="store_true", help="also list the classes of each multi-ROI")
    p.add_argument("--all", action="store_true", help="include Dragonfly's undo copies"); p.set_defaults(func=cmd_list)

    p = sub.add_parser("inspect", help="print everything TomoReveal reads from a Dragonfly session (for checking structure names)")
    p.add_argument("session", help=".ORSSession file, or a folder of them")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.set_defaults(func=cmd_inspect)

    p = sub.add_parser("extract", help="write labels.mrc, classes.json and optional per-class masks from a session")
    p.add_argument("session"); p.add_argument("--roi", action="append")
    p.add_argument("-o", "--out", default="segmentation_out"); p.add_argument("--masks", action="store_true")
    p.set_defaults(func=cmd_extract)

    p = sub.add_parser("movie", help="render a movie without the app")
    render_args(p)
    p.add_argument("-o", "--out", default="tomogram_reveal.mp4"); p.add_argument("--fps", type=int, default=30)
    p.add_argument("--sweep-seconds", type=float, default=7.0, help="duration of each pass through the slices")
    p.add_argument("--z-range", type=lambda s: tuple(int(x) for x in s.split(",")), help="first,last slice (0-based) to sweep")
    p.add_argument("--end", choices=["rock", "spin", "none"], default="rock", help="camera motion after the reveal")
    p.add_argument("--end-seconds", type=float, default=6.0); p.add_argument("--rock-angle", type=float, default=25.0)
    p.add_argument("--focus", action="append", help="structure name to zoom into and orbit after the overview (repeatable)")
    p.add_argument("--focus-seconds", type=float, default=5.0)
    p.add_argument("--no-legend", action="store_true"); p.add_argument("--no-slice-label", action="store_true")
    p.add_argument("--scale-bar", nargs="?", const="auto", help="draw a scale bar: 'auto' or a length in nm")
    p.add_argument("--voxel-nm", type=float, help="voxel size in nm, when the file's header is wrong")
    p.add_argument("--title", help="text shown bottom-left"); p.add_argument("--crf", type=int, default=None, help="H.264 / H.265 quality, lower = better (overrides --file-size)")
    p.add_argument("--format", default="mp4", help="comma-separated: mp4, mov, mov-transparent, mov-prores (one render writes them all)")
    p.add_argument("--codec", choices=["h264", "h265"], default="h264", help="h265: about half the file size; plays in fewer programs")
    p.add_argument("--file-size", choices=["balanced", "larger", "smaller"], default="balanced",
                   help="smaller files at the same resolution (H.264 / H.265 only)")
    p.add_argument("--frames-dir", help="also save every rendered frame as PNG here")
    p.add_argument("--transparent-frames", action="store_true", help="PNG frames get a transparent background (needs --frames-dir)")
    p.add_argument("--no-poster", action="store_true")
    p.set_defaults(func=cmd_movie)

    p = sub.add_parser("render", help="make the movie of a saved project, without the window",
                       description="Make the movie of a saved TomoReveal project, without the window. It is the same movie as "
                                   "Make movie in the window, with the settings and methods files beside it.")
    p.add_argument("project", nargs="+", help="one or more .tomoreveal project files (made one after the other)")
    p.add_argument("-o", "--out", help="the movie file, or a folder (default: the name and folder saved in the project's "
                                       "Make movie step)")
    p.add_argument("--quality", choices=["saved", "draft", "hd", "4k"], default="saved",
                   help="saved (as in the project), draft (half size, fast), hd (1920 x 1080), 4k (3840 x 2160)")
    p.add_argument("--format", help="mp4, mov, mov-transparent, mov-prores, comma-separated (default: as saved)")
    p.add_argument("--parts", help="only some parts, for example 2-4 or 1,3 (as numbered on the timeline)")
    p.add_argument("--reuse", action="store_true", help="reuse the unchanged parts of earlier movies (as Preferences > "
                                                         "Reuse unchanged parts of a movie; the same kept pieces)")
    p.add_argument("--frames-dir", help="also save every frame as a PNG picture here")
    p.add_argument("--data-folder", action="append", help="where to look for data files that have moved (repeatable); "
                                                           "files with the same name and fingerprint are used")
    p.add_argument("--headless", action="store_true", help="draw on the processor (without a screen, the graphics card is used when it can draw without one)")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("preview", help="contact sheet of stills, one per view preset")
    render_args(p)
    p.add_argument("-o", "--out", default="views_preview.png"); p.add_argument("--z", type=int, help="slice to show")
    p.set_defaults(func=cmd_preview)
    return ap


def cmd_look_sheet(args):
    """Hidden command (PLAN-looks 0.2): a picture of the same view in every look, and turned by 20 degrees."""
    from .look_sheet import make_sheet
    from .render import card_without_screen, no_screen, use_card_without_screen
    try:
        W, H = (int(x) for x in args.sheet_size.lower().split("x"))
    except ValueError:
        raise UserError("--size needs WIDTHxHEIGHT, for example 640x360")
    headless = args.headless
    if not headless and no_screen():
        ok, _ = card_without_screen()
        if ok:
            use_card_without_screen()
        else:
            headless = True
    if len(args.files) == 1 and args.files[0].endswith(".tomoreveal"):
        from .prepare import make_ready, open_project
        st, spec, _ = open_project(args.files[0], args.data_folder or (), headless=headless, log=lambda *a: None)
        make_ready(st, spec, log=lambda *a: None)
    else:
        from .storyboard import default_spec
        st = Studio(headless=headless)
        st.add_files(args.files, log=lambda *a: None, make_renderer=False)
        if not st.can_show:
            raise UserError("nothing to show in these files")
        spec = default_spec(st.ds)
    ren = st.ensure_renderer()
    sheet, looks = make_sheet(ren, spec, st.ds, (W, H), [x.strip() for x in args.looks.split(",")] if args.looks else None)
    sheet.save(args.out)
    print(f"wrote {args.out}  ({len(looks)} looks)")


def cmd_flat_bench(args):
    """Hidden command (PLAN-3.7 3.1.1): time and peak memory of each step of one structure's flat sheet."""
    import resource
    import time
    import tracemalloc
    from . import flat_membrane as fm
    from .studio import Studio
    st = Studio(headless=True)
    st.add_files(args.files, log=lambda *a: None, make_renderer=False); ds = st.ds
    names = {c["name"]: k for k, c in ds.classes.items()}
    if args.structure not in names:
        raise UserError(f"no structure called {args.structure!r}; there are: {', '.join(sorted(names))}")
    k = names[args.structure]; sl = ds.bbox[k]; mask = ds.kept_mask(k, sl)
    print(f"{args.structure}: box {' x '.join(str(s.stop - s.start) for s in sl[::-1])} voxels, {int(mask.sum()):,} in the mask")
    rows, cur = [], {}
    tracemalloc.start()

    def mark(name, i=None, n=None):
        now = time.perf_counter()
        if cur:
            peak = tracemalloc.get_traced_memory()[1]
            rows.append((cur["name"], now - cur["t"], peak))
        tracemalloc.reset_peak(); cur.update(name=name, t=now)
    t0 = time.perf_counter(); info = {}
    pd = fm.flat_surface(mask, [s.start for s in sl], ds.shape, dict(gaps=args.gaps, flatness=args.flatness),
                         ds.param(k, "smoothing"), ds.step, info=info, mark=mark)
    total = time.perf_counter() - t0
    by = {}
    for name, dt, peak in rows:
        a = by.setdefault(name, [0.0, 0, 0]); a[0] += dt; a[1] = max(a[1], peak); a[2] += 1
    print(f"{'step':<14}{'time':>9}{'peak (NumPy)':>15}{'times':>7}")
    for name, (dt, peak, n) in by.items():
        print(f"{name:<14}{dt:>8.2f}s{peak / 1e9:>13.2f} GB{n:>7}")
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1e6 if sys.platform != "darwin" else 1e9)
    print(f"{'total':<14}{total:>8.2f}s   peak of the whole process {rss:.2f} GB")
    print(f"pieces {info.get('pieces')}, thickness {info.get('thickness')}, triangles {pd.n_cells if pd is not None else 0:,}")


def main():
    for stream in (sys.stdout, sys.stderr):  # a pipe or file in the Windows code page: show ? for what it lacks
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    ap = build_parser()
    argv = sys.argv[1:]
    if argv[:1] == ["--diagnose"]:
        from .diagnose import report
        print(report()); return
    if not argv or argv[0] not in ("gui", "app", "icon", "demo", "list", "inspect", "extract", "movie", "render", "preview", "flat-bench", "look-sheet",
                                   "-h", "--help", "--version"):
        argv = ["gui"] + argv  # bare "tomoreveal [files]" opens the desktop program
    args = ap.parse_args(argv)
    if args.cmd == "movie" and args.transparent_frames and not args.frames_dir:
        sys.exit("tomoreveal: --transparent-frames needs --frames-dir")
    validate_args(args)
    try:
        args.func(args)
    except UserError as exc:
        sys.exit(f"tomoreveal: {exc}")
