"""PLAN-looks: shared shading code (no Qt).

Phase 2.1: one colour composer. The colour each surface point is drawn with is made here, in one place, and written into
one point array, "shade_rgb": the structure's colour (or its colours from a measurement or a model's chains) times the
baked soft shadow. It is sent to the graphics card only when one of its inputs changed (about 60 ms at 9 M triangles)."""
import numpy as np

ARRAY = "shade_rgb"


def vertex_colours(act, mesh, col=None, factor=None, cb=None, cb_src=None):
    """Show `mesh` on actor `act` coloured per point, through the array "shade_rgb":
    col: the actor's colour (r, g, b in 0..1), used when there are no colours per point;
    factor: baked soft shadow per point (0..1), or None;
    cb: colours per point, (n, 3) floats in 0..1 (a measurement), or uint8 already in 0..255 (a model's chains), or a
        function giving them (made only when needed); cb_src: what stands for cb when checking for a change (default cb).
    Returns True when the colours were made and sent again (an input changed), False when the ones there were kept."""
    src = cb if cb_src is None else cb_src
    ctup = None if col is None else tuple(np.round(np.asarray(col, np.float32), 4))
    key = (id(mesh), ctup, id(factor), id(src))
    # the identity checks matter: an id() is reused once its object is let go (3.7 1.1, R24), and a mesh may have been
    # coloured by another actor or renderer since (its "shade_rgb" is checked too)
    fresh = getattr(act, "_sh_key", None) != key or getattr(act, "_sh_mesh", None) is not mesh or \
        getattr(act, "_sh_f", None) is not factor or getattr(act, "_sh_src", None) is not src or \
        getattr(act, "_sh_arr", None) is not mesh.GetPointData().GetArray(ARRAY)
    if fresh:
        c = cb() if callable(cb) else cb
        if c is not None and c.dtype == np.uint8 and factor is None:
            rgb = np.ascontiguousarray(c[:, :3])
        else:
            base = (np.asarray(col, np.float32)[None, :] if c is None else c)
            if c is not None and c.dtype == np.uint8:
                base = c[:, :3].astype(np.float32) / 255.0
            fac = None if factor is None else (factor if factor.ndim == 2 else factor[:, None])  # (n,) or (n, 3)
            rgb = np.clip((base if fac is None else fac * base) * 255.0, 0, 255).astype(np.uint8)
            if rgb.shape[0] != mesh.n_points:
                rgb = np.broadcast_to(rgb, (mesh.n_points, 3)).copy()
        mesh.point_data[ARRAY] = rgb
        act._sh_key, act._sh_mesh, act._sh_f, act._sh_src = key, mesh, factor, src
        act._sh_arr = mesh.GetPointData().GetArray(ARRAY)
        act.mapper.SetInputData(mesh)
    m = act.mapper
    m.SetScalarModeToUsePointFieldData(); m.SelectColorArray(ARRAY); m.SetColorModeToDirectScalars(); m.ScalarVisibilityOn()
    return fresh


def forget(act):
    """Drop what vertex_colours remembers about an actor (Renderer.reset_frame_state)."""
    act._sh_key = act._sh_mesh = act._sh_f = act._sh_src = act._sh_arr = None


# ---------------------------------------------------------------------------------------------------------------
# 2.3: how light falls, drawn on the graphics card by a fragment shader replacement (way (A) of the trial,
# docs/dev/looks-survey.md). VTK applies custom replacements to its shader template, before it fills in its own code,
# so only its "//VTK::" tags can be matched; the code goes after the light step and keeps the tag.
# ---------------------------------------------------------------------------------------------------------------
TAG = "//VTK::Light::Impl"
# a light from the upper left, a little towards the viewer, in view space (x right, y up, z towards the viewer)
KEY_LIGHT = np.array([-0.45, 0.55, 0.70]) / np.linalg.norm([-0.45, 0.55, 0.70])
HALF = (KEY_LIGHT + np.array([0.0, 0.0, 1.0])) / np.linalg.norm(KEY_LIGHT + np.array([0.0, 0.0, 1.0]))
# shiny materials (PLAN-looks 2.3 / Phase 7), made here from a few numbers, never from pictures:
# (base light, light from the key light, highlight, highlight power, rim, rim power)
MATCAPS = {"plastic": (0.30, 0.75, 0.55, 48.0, 0.12, 3.0), "jelly": (0.45, 0.55, 0.75, 96.0, 0.40, 2.0),
           "pearl": (0.55, 0.45, 0.30, 16.0, 0.35, 2.5), "metal": (0.15, 0.25, 0.85, 28.0, 0.10, 4.0)}
PEARL_A, PEARL_B = (1.0, 0.86, 0.92), (0.82, 0.92, 1.0)


COOL, WARM = np.array([0.78, 0.86, 1.18]), np.array([1.06, 1.0, 0.90])  # PLAN-looks 8: shadow colour (times the colour)
COOL_TO, WARM_TO = np.array([0.72, 0.80, 1.45]), np.array([1.12, 1.0, 0.80])  # blue-violet and warm light, as brightness x these
COOL_SHARE, WARM_SHARE = 0.35, 0.12  # how far the dark / light step goes towards them at band_hue 1


def cool_shadow(f, dark, hue):
    """PLAN-looks 8: baked shadow factors (n,) turned into colour factors (n, 3): the darker, the cooler."""
    if hue <= 0:
        return f
    t = np.clip((1.0 - f) / max(1e-6, 1.0 - dark), 0.0, 1.0)[:, None]
    return (f[:, None] * (1.0 + (COOL[None, :] - 1.0) * (hue * COOL_SHARE) * t)).astype(np.float32)


MATCAP_VERSION = 1  # change it when the materials change: pictures cached under data_dir()/matcaps are made again


def matcap_layers(n, kind):
    """The shiny material `kind` as two layers for view-space normals `n` (N, 3): (mul, add), each (N, 3) in 0..1. A
    surface of colour `own` is drawn own * mul + add: mul is the light and shade (grey; it carries the colour), add
    the highlight and rim, untinted white (pearl: its sheen is tinted). A normal facing away (seen only at a
    silhouette) counts as facing the camera, as in a picture of a lit sphere looked up by the normal's x and y."""
    n = np.array(n, float, ndmin=2); n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    n[:, 2] = np.abs(n[:, 2])
    b, kd, ks, p, kr, rp = MATCAPS.get(kind, MATCAPS["plastic"])
    d = np.maximum(n @ KEY_LIGHT, 0.0)[:, None]; s = np.maximum(n @ HALF, 0.0)[:, None] ** p
    r = (1.0 - n[:, 2])[:, None] ** rp; one = np.ones((len(n), 3))
    if kind == "jelly":
        mul = (b + kd * d + 0.5 * kr * r) * one; add = (ks * s + 0.5 * kr * r) * one
    elif kind == "pearl":
        t = (0.5 + 0.5 * n[:, 0])[:, None]; tint = np.asarray(PEARL_A) * (1 - t) + np.asarray(PEARL_B) * t
        mul = 0.6 * (b + kd * d) * one; add = 0.4 * tint * (b + kd * d) + ks * s * one + kr * r * tint
    elif kind == "metal":
        env = (0.5 + 0.5 * n[:, 1])[:, None]
        mul = (b + 0.65 * env * env + kd * d + 0.4 * ks * s) * one; add = (0.6 * ks * s + kr * r) * one
    else:
        mul = (b + kd * d) * one; add = (ks * s + kr * r) * one
    return mul, add


def matcap_colour(own, n, kind):
    """Colour (N, 3, 0..1) of a shiny material for surface colours `own` (N, 3) and view-space normals `n` (N, 3).
    The same formula as the shader (shader_code), so the gallery, tests and pictures agree."""
    mul, add = matcap_layers(n, kind)
    return np.clip(np.asarray(own, float) * mul + add, 0.0, 1.0)


def make_matcap(kind, size=256):
    """PLAN-looks 7: the picture of a shiny material, a lit sphere drawn here (never from a picture): (size, size, 6)
    float32, mul (3) and add (3) per pixel, x to the right, y up. Cached under data_dir()/matcaps with MATCAP_VERSION
    in the name. Used for the window's pictures of the materials and the README; the graphics card works the same
    formula out per pixel (shader_code), which needs no texture."""
    import os
    from .project import data_dir
    path = os.path.join(data_dir(), "matcaps", f"{kind}-v{MATCAP_VERSION}-{int(size)}.npz")
    try:
        with np.load(path) as z:
            img = z["img"]
        if img.shape == (size, size, 6):
            return img
    except (OSError, KeyError, ValueError):
        pass
    x = np.linspace(-1.0, 1.0, size); y = np.linspace(1.0, -1.0, size)
    X, Y = np.meshgrid(x, y); r2 = X * X + Y * Y; out = r2 > 1.0
    X[out] /= np.sqrt(r2[out]); Y[out] /= np.sqrt(r2[out])
    n = np.stack([X, Y, np.sqrt(np.maximum(0.0, 1.0 - X * X - Y * Y))], -1).reshape(-1, 3)
    mul, add = matcap_layers(n, kind)
    img = np.concatenate([mul, add], 1).reshape(size, size, 6).astype(np.float32)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp.npz"; np.savez_compressed(tmp, img=img); os.replace(tmp, path)
    except OSError:
        pass  # (a folder that cannot be written: made again next time)
    return img


def matcap_lookup(img, n):
    """(N, 6) layers of picture `img` (make_matcap) for view-space normals `n`, by their x and y (bilinear)."""
    n = np.array(n, float, ndmin=2); n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    size = img.shape[0]
    fx = np.clip((n[:, 0] + 1.0) / 2.0 * (size - 1), 0, size - 1); fy = np.clip((1.0 - n[:, 1]) / 2.0 * (size - 1), 0, size - 1)
    x0 = np.minimum(np.floor(fx).astype(int), size - 2); y0 = np.minimum(np.floor(fy).astype(int), size - 2)
    tx = (fx - x0)[:, None]; ty = (fy - y0)[:, None]
    return (img[y0, x0] * (1 - tx) * (1 - ty) + img[y0, x0 + 1] * tx * (1 - ty) + img[y0 + 1, x0] * (1 - tx) * ty
            + img[y0 + 1, x0 + 1] * tx * ty)


def matcap_picture(kind, colour, size=48):
    """RGBA uint8 picture of a sphere of `colour` in material `kind` (the window's choices, the README)."""
    img = make_matcap(kind, size)
    x = np.linspace(-1.0, 1.0, size); X, Y = np.meshgrid(x, -x)
    rgb = np.clip(np.asarray(colour, float) * img[..., :3] + img[..., 3:], 0, 1)
    a = np.clip((1.0 - np.sqrt(X * X + Y * Y)) * size / 2.0 + 0.5, 0, 1)
    return np.dstack([rgb * 255, a * 255]).round().astype(np.uint8)


# PLAN-looks 9.2 / 9.5 (stage C): Warm-cool and Wax. The light is the look's own light (light_from), in view space;
# a normal facing away (seen only at a silhouette) counts as facing the camera, as for the shiny materials.
WC_BLUE, WC_YELLOW = np.array([0.25, 0.35, 0.85]), np.array([1.0, 0.85, 0.35])  # what cool and warm mix in
WC_COOL, WC_WARM = 0.45, 0.25  # how much: cool = (1 - c) colour + c blue, warm = (1 - w) colour + w yellow
WRAP, WRAP_BASE, WRAP_LIGHT = 0.5, 0.22, 0.88  # Wax: how far the light reaches round, base light, light
WRAP_SHEEN, WRAP_SHEEN_POWER = 0.16, 10.0  # Wax: a broad soft highlight (a little of the colour in it)


WC_LIGHT = np.array([-0.6, 0.6, 0.5]) / np.linalg.norm([-0.6, 0.6, 0.5])  # Warm-cool's own light, more from the side


def light_dir(L35):
    """The look's light in view space (x right, y up, z towards the viewer): look.LOOK_LIGHTS' main light. Warm-cool
    has a light of its own from the upper left and more from the side: with a light from the front, the side of a
    shape we see never faces far enough away from it to turn cool."""
    from .look import LOOK_LIGHTS
    if L35.get("shading") == "warmcool":
        return WC_LIGHT
    v = np.array(LOOK_LIGHTS.get(L35.get("light_from", "front"), LOOK_LIGHTS["front"])[0][0], float)
    return v / np.linalg.norm(v)


def _facing(n):
    n = np.asarray(n, float); return np.concatenate([n[:, :2], np.abs(n[:, 2:3])], 1)


def warmcool_colour(own, n, L):
    """Warm-cool light (NumPy, as the shader draws it): towards the light the colour mixed with warm yellow, away from it
    with cool blue; k = (1 + n.l) / 2 runs smoothly between them, so nothing is ever dark."""
    k = (0.5 + 0.5 * _facing(n) @ np.asarray(L, float))[:, None]
    cool = (1 - WC_COOL) * own + WC_COOL * WC_BLUE; warm = (1 - WC_WARM) * own + WC_WARM * WC_YELLOW
    return np.clip(cool + (warm - cool) * k, 0, 1)


def wrap_colour(own, n, L):
    """Wax light (NumPy, as the shader draws it): the light wraps round the shape ((n.l + w) / (1 + w)) with a broad
    soft highlight."""
    m = _facing(n); L = np.asarray(L, float)
    d = np.clip((m @ L + WRAP) / (1 + WRAP), 0, 1)[:, None]
    h = L + np.array([0.0, 0.0, 1.0]); h /= np.linalg.norm(h)
    s = np.clip(m @ h, 0, 1)[:, None] ** WRAP_SHEEN_POWER
    return np.clip(own * (WRAP_BASE + WRAP_LIGHT * d) + WRAP_SHEEN * s * (0.3 * own + 0.7), 0, 1)


def _v3(v):
    return "vec3(%.6f, %.6f, %.6f)" % tuple(float(x) for x in v)


def _matcap_glsl(kind):
    b, kd, ks, p, kr, rp = MATCAPS.get(kind, MATCAPS["plastic"])
    # (m: the normal, facing away counted as facing the camera, as in matcap_layers)
    head = (f"    vec3 m = vec3(n.xy, abs(n.z));\n"
            f"    float d = max(dot(m, {_v3(KEY_LIGHT)}), 0.0);\n"
            f"    float s = pow(max(dot(m, {_v3(HALF)}), 0.0), {p:.4f});\n"
            f"    float r = pow(1.0 - m.z, {rp:.4f});\n")
    if kind == "jelly":
        body = f"    vec3 col = own * ({b:.4f} + {kd:.4f} * d) + {ks:.4f} * s + {kr:.4f} * r * (own * 0.5 + 0.5);\n"
    elif kind == "pearl":
        body = (f"    vec3 tint = mix({_v3(PEARL_A)}, {_v3(PEARL_B)}, 0.5 + 0.5 * m.x);\n"
                f"    vec3 col = (own * 0.6 + 0.4 * tint) * ({b:.4f} + {kd:.4f} * d) + {ks:.4f} * s + {kr:.4f} * r * tint;\n")
    elif kind == "metal":
        body = (f"    float env = 0.5 + 0.5 * m.y;\n"
                f"    vec3 col = own * ({b:.4f} + 0.65 * env * env + {kd:.4f} * d) + {ks:.4f} * s * (own * 0.4 + 0.6) + {kr:.4f} * r;\n")
    else:
        body = f"    vec3 col = own * ({b:.4f} + {kd:.4f} * d) + {ks:.4f} * s + {kr:.4f} * r;\n"
    return head + body + "    fragOutput0.rgb = clamp(col, 0.0, 1.0);\n"


def shader_code(L35, lit=True):
    """The code put after VTK's light step for these look settings, or None (today's smooth light: nothing replaced).
    lit: the actor is drawn with light (its shader has a normal); without, only steps and flat colour are possible."""
    kind = L35.get("shading", "smooth"); hl = L35.get("highlight", "none")
    if kind not in ("bands", "flat", "matcap", "warmcool", "wrap") and (hl == "none" or not lit):
        return None
    out = [TAG, "  if (diffuseIntensity > 1e-4) {  // TomoReveal looks (shading.shader_code)",
           "    vec3 own = diffuseColor / diffuseIntensity;  // the surface's colour, with its baked shadow"]
    if lit:
        out.append("    vec3 n = normalize(normalVCVSOutput);")
    if kind == "matcap" and lit:
        out.append(_matcap_glsl(L35.get("matcap", "plastic")))
    elif kind == "warmcool" and lit:  # PLAN-looks 9.2
        L = light_dir(L35)
        out += ["    vec3 m = vec3(n.xy, abs(n.z));",
                f"    float k = 0.5 + 0.5 * dot(m, {_v3(L)});",
                f"    vec3 cool = {1 - WC_COOL:.4f} * own + {WC_COOL:.4f} * {_v3(WC_BLUE)};",
                f"    vec3 warm = {1 - WC_WARM:.4f} * own + {WC_WARM:.4f} * {_v3(WC_YELLOW)};",
                "    fragOutput0.rgb = clamp(mix(cool, warm, k), 0.0, 1.0);"]
    elif kind == "wrap" and lit:  # PLAN-looks 9.5
        L = light_dir(L35); h = L + np.array([0.0, 0.0, 1.0]); h /= np.linalg.norm(h)
        out += ["    vec3 m = vec3(n.xy, abs(n.z));",
                f"    float d = clamp((dot(m, {_v3(L)}) + {WRAP:.4f}) / {1 + WRAP:.4f}, 0.0, 1.0);",
                f"    float s = pow(clamp(dot(m, {_v3(h)}), 0.0, 1.0), {WRAP_SHEEN_POWER:.4f});",
                f"    fragOutput0.rgb = clamp(own * ({WRAP_BASE:.4f} + {WRAP_LIGHT:.4f} * d) + {WRAP_SHEEN:.4f} * s * (0.3 * own + 0.7), 0.0, 1.0);"]
    elif kind in ("warmcool", "wrap"):  # (no light on this actor: its colour)
        out.append("    fragOutput0.rgb = own;")
    elif kind == "flat":
        out.append("    fragOutput0.rgb = own;")
    elif kind == "bands" or kind == "matcap":  # (a shiny material on an unlit surface: steps of nothing = its colour)
        nb = float(max(2, min(4, int(L35.get("bands", 3))))) if kind == "bands" else 1.0
        w = max(1e-4, float(L35.get("band_edge", 0.03)) * nb); dark = float(L35.get("band_dark", 0.6))
        if kind == "bands":
            # the light is read back from the colour VTK made (specular is off for these looks), so it works with any
            # number of lights, and in a shader without light (there: fully lit)
            out += ["    float base = max(dot(diffuseColor, vec3(1.0)), 1e-4);",
                    "    float lit = clamp(dot(fragOutput0.rgb - ambientColor, vec3(1.0)) / base, 0.0, 0.9999);",
                    f"    float y = lit * {nb:.1f};",
                    f"    float k = min(floor(y) + smoothstep(1.0 - {w:.4f}, 1.0, fract(y)), {nb - 1:.1f});",
                    f"    fragOutput0.rgb = own * mix({dark:.4f}, 1.0, k / {nb - 1:.1f});"]
            hue = float(L35.get("band_hue", 0.0) or 0.0)
            if hue > 0:  # PLAN-looks 8: the dark step cooler (towards blue-violet), the light one a little warmer
                out += ["    float lum = dot(fragOutput0.rgb, vec3(0.30, 0.59, 0.11));",
                        f"    fragOutput0.rgb = mix(fragOutput0.rgb, lum * {_v3(COOL_TO)}, {hue * COOL_SHARE:.4f} * (1.0 - k / {nb - 1:.1f}));",
                        f"    fragOutput0.rgb = mix(fragOutput0.rgb, lum * {_v3(WARM_TO)}, {hue * WARM_SHARE:.4f} * k / {nb - 1:.1f});"]
        else:
            out.append("    fragOutput0.rgb = own;")
    if lit and hl == "spot":  # a hard white spot where the surface faces the light
        out.append(f"    fragOutput0.rgb = mix(fragOutput0.rgb, vec3(0.97), 0.9 * smoothstep(0.955, 0.97, dot(n, {_v3(HALF)})));")
    elif lit and hl == "rim":  # a light rim round the edge
        out.append("    fragOutput0.rgb = mix(fragOutput0.rgb, own * 0.4 + 0.6, 0.6 * smoothstep(0.55, 0.8, 1.0 - max(n.z, 0.0)));")
    out.append("  }")
    return "\n".join(out) + "\n"


def apply(actors, L35):
    """Put the look's light into every actor's shader (or take it out). Called at the end of Renderer._apply_styles.
    The code is kept on the actor (`_shade_code`): VTK builds a shader again only when it changes."""
    for act in actors:
        if act is None:
            continue
        pr = act.GetProperty(); lit = bool(pr.GetLighting()) and pr.GetInterpolation() != 3  # (3: PBR, other code)
        code = shader_code(L35, lit)
        if code is not None and L35.get("shading", "smooth") == "bands":
            pr.SetSpecular(0.0)  # the steps read the light back from the colour: no highlight in it
        if getattr(act, "_shade_code", None) != code:
            sp = act.GetShaderProperty(); sp.ClearAllFragmentShaderReplacements()
            if code is not None:
                sp.AddFragmentShaderReplacement(TAG, True, code, False)
            act._shade_code = code


_STEPPED = {}  # (id(f), darkest, steps) -> (f, stepped): the same factor gives the same array (nothing re-sent)


def stepped_shadow(f, darkest, steps):
    """PLAN-looks 3: baked shadow factors (darkest..1) in `steps` flat levels from `darkest` to 1, split evenly; 0 or 1
    = `f` as it is (smooth shadows)."""
    steps = int(steps or 0)
    if steps < 2 or not len(f):
        return f
    key = (id(f), round(float(darkest), 4), steps)
    hit = _STEPPED.get(key)
    if hit is not None and hit[0] is f:
        return hit[1]
    span = max(1e-6, 1.0 - float(darkest))
    u = np.clip((np.asarray(f, np.float32) - darkest) / span, 0.0, 1.0)  # 0 deepest .. 1 open
    k = np.minimum(np.floor(u * steps), steps - 1) / (steps - 1)
    out = (darkest + k * span).astype(np.float32)
    if len(_STEPPED) > 256:
        _STEPPED.clear()
    _STEPPED[key] = (f, out)
    return out


_EMPTY = []


def for_id_pass(act):
    """Before the id pass: the actor without its look's shader code (the id picture stays flat with every look).
    Returns the shader property to put back afterwards, or None when nothing was changed."""
    own = act.GetShaderProperty()
    if own is None or not own.GetNumberOfShaderReplacements():
        return None
    if not _EMPTY:
        from vtkmodules.vtkRenderingOpenGL2 import vtkOpenGLShaderProperty
        _EMPTY.append(vtkOpenGLShaderProperty())
    act.SetShaderProperty(_EMPTY[0])
    return own


# ---------------------------------------------------------------------------------------------------------------
# 2.3: a soft shadow on a floor under the scene
# ---------------------------------------------------------------------------------------------------------------
FLOOR_LIGHT = np.array([-0.35, 0.45, 1.0]) / np.linalg.norm([-0.35, 0.45, 1.0])  # from the scene towards the light
FLOOR_DARK = 0.45      # how dark the shadow is where it is deepest
FLOOR_MARGIN = 0.6     # the floor reaches this share of the shown box beyond it on each side
FLOOR_CELLS = 256      # along its longer side
FLOOR_MAX_POINTS = 400_000


def floor_shadow(points_list, z, lo, hi, light_to=FLOOR_LIGHT, cells=FLOOR_CELLS):
    """(shadow 0..1 (ny, nx), origin (x, y), cell size): what the surfaces' points cast on the plane at height z, along
    the light, on a grid over the box (lo, hi) (x and y) widened by FLOOR_MARGIN, blurred softly."""
    from scipy import ndimage
    lo = np.asarray(lo, float)[:2]; hi = np.asarray(hi, float)[:2]; span = np.maximum(hi - lo, 1.0)
    lo = lo - FLOOR_MARGIN * span; hi = hi + FLOOR_MARGIN * span; size = hi - lo
    cell = float(max(size) / cells); nx, ny = int(np.ceil(size[0] / cell)) + 1, int(np.ceil(size[1] / cell)) + 1
    L = np.asarray(light_to, float); lz = max(0.2, L[2]); hits = np.zeros(nx * ny, np.float32)
    total = sum(len(p) for p in points_list); step = max(1, total // FLOOR_MAX_POINTS)
    for pts in points_list:
        p = np.asarray(pts, np.float32)[::step]
        p = p[p[:, 2] > z]
        if not len(p):
            continue
        t = (p[:, 2] - z) / lz
        x = (p[:, 0] - L[0] * t - lo[0]) / cell; y = (p[:, 1] - L[1] * t - lo[1]) / cell
        ok = (x >= 0) & (x < nx) & (y >= 0) & (y < ny)
        hits += np.bincount(y[ok].astype(np.int64) * nx + x[ok].astype(np.int64), minlength=nx * ny).astype(np.float32)
    m = ndimage.binary_closing(hits.reshape(ny, nx) > 0, iterations=2).astype(np.float32)
    m = ndimage.gaussian_filter(m, max(1.5, 0.012 * cells))
    return np.clip(m * 1.6, 0.0, 1.0), lo, cell
