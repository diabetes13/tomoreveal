"""PLAN-looks 2.3 trial: light in steps ("bands") drawn two ways, timed on a 60-frame spin at 1920 x 1080 (Soft, movie
settings), against Soft itself.

    python benchmarks/shading_trial.py <data files> [--headless] [--frames 60] [--pictures folder]

(A) a fragment shader replacement on every structure actor (graphics card, no work per frame on the processor), with the
    id pass swapping in an empty shader property; (C) a 2D pass on the finished picture per object: divide each pixel by
    its object's colour (from the id pass), step that light, multiply back, plus one more flat pass standing in for the
    normals a highlight would need. Development tool only.
"""
import argparse
import copy
import json
import os
import sys
import tempfile
import time

LIT = "//VTK::Light::Impl"  # (custom replacements see the template: only VTK's tags can be matched)
BANDS_GLSL = LIT + """
  if (diffuseIntensity > 1e-4) {  // TomoReveal trial: light in steps. The light is read back from the colour, so it
    // works with any number of lights and in shaders without light (there: fully lit); specular is off for these looks
    float base = max(dot(diffuseColor, vec3(1.0)), 1e-4);
    float lit = clamp(dot(fragOutput0.rgb - ambientColor, vec3(1.0)) / base, 0.0, 0.9999);
    float y = lit * %(n).1f;
    float k = min(floor(y) + smoothstep(1.0 - %(w).4f, 1.0, fract(y)), %(n).1f - 1.0);
    float q = mix(%(dark).3f, 1.0, k / (%(n).1f - 1.0));
    fragOutput0.rgb = diffuseColor / diffuseIntensity * q;
  }
"""


def bands_glsl(n=3, edge=0.03, dark=0.6):
    return BANDS_GLSL % dict(n=float(n), w=max(1e-4, edge * n), dark=dark)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="+"); ap.add_argument("--headless", action="store_true")
    ap.add_argument("--frames", type=int, default=60); ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--pictures", default=None)
    a = ap.parse_args()
    os.environ.setdefault("TOMOREVEAL_DATA_DIR", tempfile.mkdtemp(prefix="tomoreveal-trial-"))
    import numpy as np
    import tomoreveal as tr
    from tomoreveal import look as lk
    from tomoreveal.diagnose import renderer_string
    from tomoreveal.storyboard import build_plan
    W, H = (int(x) for x in a.size.split("x"))
    st = tr.Studio(headless=a.headless); st.add_files(a.files, log=lambda *x: None, make_renderer=False)
    ds = st.ds; spec = tr.default_spec(ds); ren = st.ensure_renderer()
    sp = copy.deepcopy(spec); lk.apply_look(sp, "soft"); aa = lk.look_settings(sp)["aa"]["movie"]
    plan = build_plan(sp, ds); ov = next(p for p in sp["shots"] if p["type"] == "overview")
    frames = [f for f in plan.frames if f.get("part") == ov["id"] and f["phase"] == "main"][:a.frames]
    acts = lambda: list(ren.actors.values()) + [x for x in ren.comp_actors.values() if x is not None]

    # (A): the id pass must not see the steps: swap the shader property with the mapper and property
    orig_id_look = ren._id_look
    empty = ren.vtk.vtkShaderProperty() if hasattr(ren.vtk, "vtkShaderProperty") else None
    if empty is None:
        from vtkmodules.vtkRenderingOpenGL2 import vtkOpenGLShaderProperty
        empty = vtkOpenGLShaderProperty()

    def id_look_swapping(act):
        m, pr = orig_id_look(act)
        own = act.GetShaderProperty()
        if own is not empty:
            act._trial_sp = own; act.SetShaderProperty(empty)
        return m, pr

    def put_back():
        for x in acts():
            if getattr(x, "_trial_sp", None) is not None:
                x.SetShaderProperty(x._trial_sp); x._trial_sp = None

    def c_pass(img):
        idimg = ren._last_id[0]
        base = np.zeros(img.shape[:2] + (3,), np.float32); found = np.zeros(img.shape[:2], bool)
        flat = idimg.reshape(-1, 3).astype(np.int32); code = flat[:, 0] * 65536 + flat[:, 1] * 256 + flat[:, 2]
        for c, act in ren._id_actors.items():
            m = (code == c[0] * 65536 + c[1] * 256 + c[2]).reshape(img.shape[:2])
            base[m] = act.GetProperty().GetColor(); found |= m
        rgb = img[..., :3].astype(np.float32) / 255.0
        lit = np.clip((rgb.sum(2) / np.maximum(base.sum(2), 1e-4)), 0, 0.9999)
        k = np.minimum(np.floor(lit * 3), 2); q = 0.6 + 0.4 * k / 2
        out = np.where(found[..., None], base * q[..., None], rgb)
        ren._id_pass((W, H))  # stands for the normals pass a highlight needs
        return (out * 255).astype(np.uint8)

    orig_styles = ren._apply_styles

    def styles_no_specular(*args, **kw):  # the light is read back from the colour: no specular in it
        out = orig_styles(*args, **kw)
        for x in acts():
            x.GetProperty().SetSpecular(0.0)
        return out

    def spin(mode):
        for x in acts():
            sp_ = x.GetShaderProperty(); sp_.ClearAllFragmentShaderReplacements()
            if mode == "A" and x.GetProperty().GetLighting():  # (an unlit shader has no light to step)
                sp_.AddFragmentShaderReplacement(LIT, True, bands_glsl(), False)
        ren._id_look = id_look_swapping if mode == "A" else orig_id_look
        ren._apply_styles = styles_no_specular if mode == "A" else orig_styles
        ren.reset_frame_state(); ren.draw(frames[0], sp, (W, H), aa=aa); put_back()
        ts = []; pic = None
        for i, s in enumerate(frames):
            t = time.perf_counter()
            img = ren.draw(s, sp, (W, H), aa=aa); put_back()
            if mode == "C":
                img = c_pass(img)
            ts.append(time.perf_counter() - t)
            if i == len(frames) // 3:
                pic = img
        if a.pictures:
            from PIL import Image
            os.makedirs(a.pictures, exist_ok=True)
            Image.fromarray(np.asarray(pic)[..., :3]).save(os.path.join(a.pictures, f"{mode}{'_osmesa' if a.headless else ''}.png"))
        ts.sort()
        return dict(mode=mode, frames=len(ts), mean_ms=round(1000 * sum(ts) / len(ts), 1), median_ms=round(1000 * ts[len(ts) // 2], 1),
                    worst_ms=round(1000 * ts[-1], 1))

    for mode in ("soft", "A", "C", "soft"):
        print(json.dumps(spin(mode)), flush=True)
    # the id picture with (A) on, swap in place, must equal the one without
    for x in acts():
        x.GetShaderProperty().ClearAllFragmentShaderReplacements()
    ren._id_look = orig_id_look; ren.draw(frames[len(frames) // 2], sp, (W // 4, H // 4)); plain = ren._id_pass((W // 4, H // 4))[0].copy()
    for x in acts():
        if x.GetProperty().GetLighting():
            x.GetShaderProperty().AddFragmentShaderReplacement(LIT, True, bands_glsl(), False)
    ren._id_look = id_look_swapping; ren.draw(frames[len(frames) // 2], sp, (W // 4, H // 4)); swapped = ren._id_pass((W // 4, H // 4))[0].copy(); put_back()
    ren._id_look = orig_id_look; ren.draw(frames[len(frames) // 2], sp, (W // 4, H // 4)); unswapped = ren._id_pass((W // 4, H // 4))[0].copy()
    print(json.dumps(dict(id_same_with_swap=bool(np.array_equal(plain, swapped)),
                          id_same_without_swap=bool(np.array_equal(plain, unswapped)),
                          renderer=renderer_string(ren.pl.ren_win), headless=a.headless)), flush=True)
    sys.stdout.flush(); os._exit(0)


if __name__ == "__main__":
    main()
