"""Lighting, shadows, anti-aliasing and surface styles: settings with defaults, and the geometry they need.

spec["look"] = {"lighting": {...}, "shadows": {"slice": {...}, "real": {...}}, "aa": {"preview", "movie"}}
spec["classes"][key]["style"] = {"kind": "normal" | "cartoon" | "dots" | "glossy" | "mesh" | "mesh_surface" | "square_mesh",
                                 ..., "colour_by": {...}} (Phase 12: surface_styles); a part may change it for itself
(part["look"]["styles"][key])
The "default" lighting preset is the lighting of every earlier version, so old movies look the same.
"""
import copy
import functools
import math
import os

import numpy as np

from .kept import Kept

PRESETS = (("Default", "default"), ("Simple", "simple"), ("Soft", "soft"), ("Full", "full"), ("Flat", "flat"))
AA_PREVIEW = (("Off", "off"), ("Fast", "fxaa"))
AA_MOVIE = (("Off", "off"), ("Fast", "fxaa"), ("Best", "ssaa"))  # older projects' "msaa" (Multisample) is drawn as Best
STYLES = (("Normal", "normal"), ("Outlined", "cartoon"),  # (PLAN-looks 4: was "Cartoon"; the look has that name)
          ("Dots", "dots"), ("Glossy", "glossy"),
          ("Mesh", "mesh"), ("Mesh over surface", "mesh_surface"), ("Square mesh", "square_mesh"),  # (the last three: PLAN-3.7 12)
          ("Shiny material", "matcap"))  # PLAN-looks 7: its own shiny material, with the Shiny look's light  # (the last three: PLAN-3.7 12)
GLOSS = {"shiny": (0.0, 0.25, 1.0), "metallic": (0.8, 0.3, 1.0), "glass": (0.0, 0.05, 0.35)}  # metallic, roughness, opacity

DEFAULTS = {
    "lighting": dict(preset="default", azimuth=-45.0, elevation=50.0, follow_camera=False, intensity=1.0, fill=0.35,
                     ambient=0.25, specular=0.2, ssao_radius=0.03, ssao_strength=1.0),
    "shadows": dict(slice=dict(on=False, strength=0.5, softness=3.0), real=dict(on=False, strength=0.6)),
    "aa": dict(preview="off", movie=None),  # movie None: from output.aa (True = "ssaa", as before)
    "vignette": dict(when="never", strength=0.6, size=0.55, softness=0.35, colour="black", shape="round",
                     blur=dict(on=False, strength=0.5)),
}
BLUR_LEVELS = (("light", 0.25), ("medium", 0.5), ("strong", 0.85))  # 3.6: background blur levels (strength values)
VIGNETTE_WHEN = (("never", "never"), ("in close-ups", "closeups"), ("always", "always"))
STYLE_DEFAULTS = dict(kind="normal", outline_width=2, outline_color="black", point_size=4, gloss="shiny")


def look_settings(spec):
    out = copy.deepcopy(DEFAULTS); own = spec.get("look") or {}
    out["lighting"].update(own.get("lighting") or {})
    sh = own.get("shadows") or {}
    out["shadows"]["slice"].update(sh.get("slice") or {}); out["shadows"]["real"].update(sh.get("real") or {})
    out["aa"].update(own.get("aa") or {})
    vg = own.get("vignette") or {}
    out["vignette"].update({k: v for k, v in vg.items() if k != "blur"}); out["vignette"]["blur"].update(vg.get("blur") or {})
    if out["aa"]["movie"] is None:
        out["aa"]["movie"] = "ssaa" if spec.get("output", {}).get("aa", True) else "off"
    return out


def ensure(spec):
    """spec["look"] filled in, for the window, which edits it in place."""
    lk = look_settings(spec); own = spec.setdefault("look", {})
    for k in ("lighting", "shadows", "aa", "vignette"):
        own[k] = lk[k]
    return own


def style_of(spec, key, own=None):
    """A structure's style with defaults; own: a part's own styles ({key: {...}}, PLAN-3.7 12), which win."""
    st = dict(STYLE_DEFAULTS); st.update(((spec.get("classes") or {}).get(key) or {}).get("style") or {})
    if isinstance(own, dict) and isinstance(own.get(key), dict):
        mine = dict(own[key])
        if isinstance(mine.get("colour_by"), dict):  # (a part's "by" keeps the structure's other colour settings)
            mine["colour_by"] = {**(st.get("colour_by") or {}), **mine["colour_by"]}
        st.update(mine)
    return st


def colour_by_in(spec, key, part):
    """True when structure `key` is coloured by a measurement in this part (the Structures step's Colour by, unless the
    part keeps its own colour; or the part's own Colour by)."""
    from .frame_passes import part_look
    from .surface_styles import colour_of
    return colour_of(style_of(spec, key, part_look(part).get("styles"))) is not None


def set_colour_parts(spec, key, show):
    """2026-12-16: the Structures step's Colour by of `key` only in the parts with ids in `show`: the others keep the
    structure's own colour (part["look"]["styles"][key]["colour_by"] = {"by": "own"}, blended at the part's edge like
    any part look). Returns True when a part changed."""
    from .frame_passes import part_look
    from .surface_styles import colour_of
    whole = colour_of(style_of(spec, key))
    changed = False
    for p in spec.get("shots") or []:
        if not p.get("on", True):
            continue
        want = p["id"] in show
        if want == colour_by_in(spec, key, p):
            continue
        cur = part_look(p); styles = dict(cur.get("styles") or {}); mine = dict(styles.get(key) or {})
        if want:
            if whole is None:
                mine["colour_by"] = {"by": "height"}  # (not offered: the list shows only with a Colour by for the movie)
            else:
                mine.pop("colour_by", None)
        else:
            mine["colour_by"] = {"by": "own"}
        if mine:
            styles[key] = mine
        else:
            styles.pop(key, None)
        own = dict(p.get("look") or {}) if isinstance(p.get("look"), dict) else {}
        if styles:
            own["styles"] = styles
        else:
            own.pop("styles", None)
        if own:
            p["look"] = own
        else:
            p.pop("look", None)
        changed = True
    return changed


def aa_mode(v):
    """Anti-aliasing mode from a bool (older callers) or a mode name. Multisample ("msaa", in older projects) is
    drawn as Best: see-through structures can't be drawn multisampled, and switching per frame made the picture jump."""
    if v is True or v == "msaa":
        return "ssaa"
    if not v:
        return "off"
    return v if v in ("off", "fxaa", "ssaa") else "off"


def direction(az, el):
    """Unit vector from the scene towards a light at azimuth az (around z) and elevation el (above the slice plane)."""
    a, e = math.radians(az), math.radians(el)
    return np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])


def camera_direction(az, el):
    """Light position in VTK camera-light coordinates (camera at +z looking at the origin, up +y)."""
    a, e = math.radians(az), math.radians(el)
    return np.array([math.cos(e) * math.sin(a), math.sin(e), math.cos(e) * math.cos(a)])


def to_world(cam_vec, position, focal, up):
    """A camera-light direction in world coordinates."""
    back = np.asarray(position, float) - np.asarray(focal, float); back /= np.linalg.norm(back) or 1.0
    upv = np.asarray(up, float); upv = upv - back * upv.dot(back); upv /= np.linalg.norm(upv) or 1.0
    right = np.cross(upv, back)
    return cam_vec[0] * right + cam_vec[1] * upv + cam_vec[2] * back


def shadow_mask(points_list, k, light_to, shape, softness=3.0, q=4, clip=None):
    """Soft shadow (0..1, (ny, nx)) that structures above slice k cast on it, lit from direction light_to (unit
    vector from the scene towards the light). points_list: vertex arrays (x, y, z) of the visible surfaces.
    Vertices are projected along the light onto the slice and counted on a grid q times coarser, then blurred."""
    from scipy import ndimage
    nz, ny, nx = shape
    L = np.asarray(light_to, float); lz = max(0.15, L[2])  # a light near the horizon would throw endless shadows
    gy, gx = ny // q + 1, nx // q + 1
    hits = np.zeros(gy * gx, np.float32)
    for pts in points_list:
        p = np.asarray(pts, np.float32)
        p = p[p[:, 2] > k + 0.5]
        if clip is not None:
            (x0, y0, _), (x1, y1, z1) = clip
            p = p[(p[:, 0] >= x0 - 0.5) & (p[:, 0] <= x1 + 0.5) & (p[:, 1] >= y0 - 0.5) & (p[:, 1] <= y1 + 0.5) & (p[:, 2] <= z1 + 0.5)]
        if not len(p):
            continue
        t = (p[:, 2] - k) / lz
        x = p[:, 0] - L[0] * t; y = p[:, 1] - L[1] * t
        ok = (x >= 0) & (x < nx) & (y >= 0) & (y < ny)
        idx = (y[ok] / q).astype(np.int64) * gx + (x[ok] / q).astype(np.int64)
        hits += np.bincount(idx, minlength=gy * gx).astype(np.float32)
    m = (hits.reshape(gy, gx) > 0).astype(np.float32)
    if not m.any():
        return None
    m = ndimage.binary_closing(m, iterations=1).astype(np.float32)
    m = ndimage.gaussian_filter(m, max(0.6, float(softness) / q))
    full = ndimage.zoom(m, (ny / gy, nx / gx), order=1)[:ny, :nx]
    out = np.zeros((ny, nx), np.float32); out[:full.shape[0], :full.shape[1]] = full
    return np.clip(out, 0, 1)


def vignette_weight(W, H, cx, cy, size, softness, shape="round"):
    """0 in the clear centre, rising smoothly to 1 towards the edges. cx, cy: centre in pixels."""
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    if shape == "frame":  # follows the frame's proportions
        r = np.sqrt(((x - cx) / (W / 2)) ** 2 + ((y - cy) / (H / 2)) ** 2) / math.sqrt(2)
    else:
        r = np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / (math.hypot(W, H) / 2)
    u = np.clip((r - float(size)) / max(1e-3, float(softness)), 0, 1)
    return u * u * (3 - 2 * u)


# ---------------------------------------------------------------------------------------------------------------
# 3.5 phase 7: segmentation looks like ChimeraX and Amira (spec["look"]["style35"])
# ---------------------------------------------------------------------------------------------------------------
LOOKS = (("Soft", "soft"), ("Soft on black", "dark"), ("Ceramic", "ceramic"),  # (PLAN-looks 11: the gallery's order)
         ("Glass membranes", "glass"),
         ("Clay with colour", "clay"), ("Shiny", "shiny"), ("Warm–cool", "warmcool"), ("Wax", "wax"),
         ("Cel shading", "cel"), ("Cartoon", "cartoon"), ("Pastel poster", "pastel_poster"),
         ("Painted", "painted"), ("Classic", "classic"))
# 2026-12-23: near copies of Ceramic, Glass and Soft, no longer offered; projects and parts that use one are drawn as before
OLD_LOOKS = (("Ceramic with see-through membranes", "ceramic_glass"), ("Illustration", "illustration"), ("On the tomogram", "tomogram"))
LOOK_GROUPS = (("Lit", ("soft", "dark", "ceramic", "glass", "clay", "shiny", "warmcool", "wax")),  # the gallery's headings
               ("Drawn", ("cel", "cartoon", "pastel_poster", "painted")),
               ("Classic", ("classic",)))
LOOK_NOTES = {
    "classic": "Lit colours on black, without soft shadows or outlines.",
    "soft": "White background, soft shadows in creases, thin outlines.",
    "dark": "Soft shadows and gentle lighting on a black background, no outlines.",
    "ceramic": "Solid, matte and pale like a porcelain model: deep soft shadows, cream membranes, no outlines.",
    "ceramic_glass": "Ceramic, with see-through membranes so what is inside them shows.",
    "glass": "Soft, with pale see-through membranes outlined at their outer edge.",
    "illustration": "Thick black outlines and flat light, like a textbook drawing.",
    "tomogram": "The structures over the grey tomogram slice.",
    "cartoon": "Like a children's book: bright flat colours, one shiny spot and bold outlines, thicker round the outside.",
    "clay": "Everything in matte grey clay with deep soft shadows, so the structures you choose stand out in colour.",
    "warmcool": "Like a technical illustration: surfaces facing the light are warm, those facing away cool, so the shape "
                "reads clearly without dark shadows.",
    "wax": "Soft and translucent like wax or jelly sweets: light glows through thin parts, so membranes and vesicles look "
           "alive.",
    "shiny": "Shiny surfaces with a fixed studio reflection: choose plastic, jelly, pearl or metal. Quick to draw.",
    "pastel_poster": "Like a painted poster: pastel colours with soft dark outlines, paler towards the back, on cream paper.",
    "painted": "Soft washes of colour with darker, cooler shadows, ink outlines and a paper texture, like a hand-painted "
               "picture of the inside of a cell.",
    "cel": "Like an animated film: each colour in two or three flat shades instead of a smooth fade, with dark outlines.",
}
GLASS_OUTLINES = (("all edges", "all"), ("outer edge only", "outer"), ("none", "none"))
MATERIALS = (("normal", "normal"), ("ceramic (matte, soft sheen)", "ceramic"))  # (PLAN-looks 1: X-ray removed, without_xray)
MEMBRANE_LOOKS = (("their own colour", "own"), ("see-through (glass)", "glass"), ("solid colour (ceramic)", "cream"))
CREAM = "#efe7d4"
PAPERS = ("paper", "paper_warm")  # backgrounds that are paper: Paper colour, Fade into the paper
BG_COLOURS = {"black": "#000000", "white": "#ffffff", "lightgrey": "#e6e7ea", "darkgrey": "#1c1f26", "gradient": "#ffffff", "tomogram": "#ffffff",
              "sky": "#dcecf7", "paper": "#f6efdf", "clay": "#e9e7e3",
              "paper_warm": "#f3ede0"}  # (PLAN-looks 2.2: sky, paper, clay)
GRADIENT_TOP = "#d4d7dc"
SHADOW_LEVELS = (("none", "none"), ("light", "light"), ("medium", "medium"), ("strong", "strong"))
SHADOW_DARKEST = {"none": 1.0, "light": 0.6, "medium": 0.3, "strong": 0.15}  # brightness in the deepest creases
REACHES = (("short", "short"), ("normal", "normal"), ("long", "long"))
REACH_SCALE = {"short": 0.6, "normal": 1.0, "long": 1.8}
OUTLINES = (("off", "off"), ("thin", "thin"), ("medium", "medium"), ("thick", "thick"))
OUTLINE_PX = {"off": 0.0, "thin": 1.5, "medium": 2.5, "thick": 3.5}  # at 1080 lines, scaled with the frame height
OUTLINE_COLOURS = (("dark", "dark"), ("black", "black"), ("darker shade of each colour", "shade"),
                   ("glowing, in each colour", "glow"), ("a dark shade of the background", "paper"),
                   ("an ink line in each colour", "ink"))
FADES = (("off", "off"), ("light", "light"), ("medium", "medium"), ("strong", "strong"))
FADE_AMOUNT = {"off": 0.0, "light": 0.25, "medium": 0.5, "strong": 0.7}
STYLE35_DEFAULTS = dict(preset="classic", background=None, shadow="none", reach="normal", outline="off", outline_colour="dark",
                        between=False, glass=False, glass_opacity=0.3, glass_colour="#e6dcc4", depth_fade="off", lighting=False,
                        richer=False, glass_outline="all", material="normal", pastel=False, membrane_colour=None,
                        brightness=1.0, colour_strength=1.0,  # (2026-12-13: 1 = the colours as they are)
                        **{  # PLAN-looks 2.2 (each default draws as before)
                            "shading": "smooth", "bands": 3, "band_edge": 0.03, "band_dark": 0.6, "highlight": "none",
                            "palette": "own", "clay_colour": "#c9c5be", "in_colour": None, "matcap": "plastic",  # (in_colour: a list)
                            "outline_outer": 1.0, "depth_tint": "none", "floor": False,
                            # PLAN-looks 3: soft shadows in flat steps (0: smooth), where the look's light comes from
                            "shadow_steps": 0, "light_from": "front",
                            # PLAN-looks 6: how pale the pastel colours are, the paper's own colour (None: cream)
                            "paleness": 0.45, "paper_colour": None,
                            # after stage A (the user's check): the slice in the look, colours for grey structures,
                            # outlines that never swallow small objects
                            "slice_tone": "none", "grey_colours": False, "outline_small": False,
                            # PLAN-looks 8 (Painted): shadow colour, paint texture, darker paint at the edges, wobbly ink,
                            # paper grain, the texture stuck or flickering, colour families {name: {hue, structures, hand}}
                            "family_pull": 0.0, "band_hue": 0.0, "granulation": 0.0, "edge_pool": 0.0, "outline_wobble": 0.0, "paper": 0.0,
                            "texture_motion": "stuck", "families": None,
                            # PLAN-looks 9.5 (Wax): light through thin parts (0: none)
                            "glow": 0.0,
                            # 2026-12-23: colours, see-through membranes, outlines and Clay's floor shadow suited to the
                            # background (apply_look switches it on; missing in older projects: drawn as before)
                            "fit_background": False})
HIGHLIGHTS = (("none", "none"), ("a shiny spot", "spot"), ("a light rim", "rim"))
PALETTES = (("their own", "own"), ("pastel", "pastel"), ("bright", "bright"), ("clay (grey)", "clay"),
            ("watercolour", "watercolour"))
TEXTURE_MOTIONS = (("stays on the structures", "stuck"), ("flickers like hand-drawn animation", "flicker"))
SHINY = (("plastic", "plastic"), ("jelly", "jelly"), ("pearl", "pearl"), ("metal", "metal"))
LIGHT_FROM = (("the viewer", "front"), ("the upper left", "upper_left"))  # both turn with the camera
# camera lights of the looks with matte lighting: (direction in camera space, intensity)
LOOK_LIGHTS = {"front": (((0.0, 0.0, 1.0), 0.7), ((-1.0, 1.0, 1.0), 0.3)),  # a head light and a fill from the upper left
               # (PLAN-looks 3, tuned on the reference sheet: from further to the side, walls facing down the
               # picture were all in the darkest shade)
               "upper_left": (((-0.35, 0.45, 0.82), 0.7), ((0.0, 0.0, 1.0), 0.3))}
SLICE_TONES = (("as it is", "none"), ("in the background colour", "background"), ("in clay", "clay"),
               ("darker", "dim"), ("hidden", "hide"))
LOOK_PRESETS = {
    "classic": dict(background="black", shadow="none", outline="off", between=False, glass=False, depth_fade="off", lighting=False, richer=False),
    "soft": dict(background="white", shadow="medium", outline="thin", outline_colour="dark", between=True, glass=False, depth_fade="medium",
                 lighting=True, richer=True),
    "dark": dict(background="black", shadow="medium", outline="off", between=False, glass=False, depth_fade="medium", lighting=True,
                 richer=False),
    "ceramic": dict(background="white", shadow="strong", reach="long", outline="off", between=False, glass=False, depth_fade="light",
                    lighting=True, richer=False, material="ceramic", pastel=True, membrane_colour=CREAM),
    "ceramic_glass": dict(background="white", shadow="strong", reach="long", outline="off", between=False, glass=True, glass_opacity=0.3,
                          glass_colour=CREAM, glass_outline="outer", depth_fade="light", lighting=True, richer=False, material="ceramic",
                          pastel=True),
    "glass": dict(background="white", shadow="medium", outline="thin", outline_colour="dark", between=True, glass=True, depth_fade="medium",
                  lighting=True, richer=True, glass_outline="outer"),
    "illustration": dict(background="white", shadow="light", outline="thick", outline_colour="black", between=True, glass=True,
                         depth_fade="light", lighting=True, richer=True, glass_outline="outer"),
    "tomogram": dict(background="tomogram", shadow="medium", outline="thin", outline_colour="dark", between=True, glass=False,
                     depth_fade="off", lighting=True, richer=False),
    "cel": dict(background="white", shading="bands", bands=3, band_edge=0.01, band_dark=0.4, grey_colours=True, outline_small=True, highlight="none", palette="own",
                richer=True, outline="medium", outline_colour="shade", outline_outer=1.6, shadow="light", shadow_steps=2,
                between=True, glass=False, depth_fade="off", lighting=True, light_from="upper_left"),
    "cartoon": dict(background="sky", shading="bands", bands=2, band_edge=0.0, band_dark=0.75, highlight="spot", palette="bright",
                    richer=False, outline="thick", outline_colour="black", outline_outer=2.2, shadow="none", between=True,
                    glass=False, depth_fade="off", lighting=True, slice_tone="background", grey_colours=True,
                    outline_small=True),
    "clay": dict(background="clay", palette="clay", clay_colour="#c9c5be", in_colour=["focus", "auto"], slice_tone="clay",
                 grey_colours=True, shading="smooth", material="ceramic",
                 shadow="strong", reach="long", outline="off", floor=True, depth_fade="light", glass=False, lighting=True,
                 pastel=False, richer=True, between=False),
    "pastel_poster": dict(palette="pastel", paleness=0.3, shading="bands", bands=2, band_edge=0.12, band_dark=0.8,
                          outline="medium", outline_colour="ink", outline_outer=1.4, depth_tint="paper", depth_fade="light",
                          slice_tone="background", grey_colours=True, outline_small=True,
                          shadow="light", background="paper", glass=False, membrane_colour=None, lighting=True,
                          richer=False, pastel=False, between=True),
    "painted": dict(shading="bands", bands=2, band_edge=0.10, band_dark=0.72, band_hue=0.6, highlight="none",
                    palette="watercolour", grey_colours=True, outline="medium", outline_colour="shade", outline_outer=1.5,
                    outline_wobble=0.4, outline_small=True, family_pull=0.6, edge_pool=0.5, granulation=0.35, paper=0.25,
                    texture_motion="stuck", shadow="light", depth_fade="light", depth_tint="paper", glass=True,
                    glass_outline="all", glass_opacity=0.55, glass_colour="#e9dcc0", background="paper_warm",
                    lighting=True, richer=False, pastel=False, between=False, slice_tone="background"),
    # (between: no ink lines where structures touch; the darker paint at the edges marks those, and the lines cost
    # 48 ms a frame here)
    # PLAN-looks 9.2 / 9.5 (stage C)
    "warmcool": dict(shading="warmcool", palette="own", outline="thin", outline_colour="shade", shadow="light",
                     background="white", depth_fade="light", lighting=True, light_from="upper_left", richer=False,
                     glass=False, between=False, pastel=False, grey_colours=True),
    # (between: no lines where structures touch; their colours and warm / cool light part them, and the lines cost
    # 60 ms a frame on montage_tomo)
    "wax": dict(shading="wrap", glow=0.8, palette="own", richer=True, outline="off", shadow="light", background="darkgrey",
                depth_fade="light", lighting=True, light_from="upper_left", glass=False, between=False, pastel=False,
                slice_tone="dim", grey_colours=True),
    "shiny": dict(shading="matcap", matcap="plastic", palette="own", richer=False, outline="off", shadow="light",
                  background="darkgrey", depth_fade="light", glass=False, lighting=True, between=False, pastel=False,
                  slice_tone="dim", grey_colours=True),
}
MEMBRANE_WORDS = ("membrane", "er", "envelope", "vesicle")


def style35(spec):
    """The look settings of 3.5. Missing (projects and settings from before 3.5): Classic, which looks as before."""
    out = dict(STYLE35_DEFAULTS); out.update(((spec.get("look") or {}).get("style35")) or {})
    if out.get("background") is None:  # older settings: the background colour of the Look step
        bg = spec.get("style", {}).get("bg", "#000000").lower()
        out["background"] = next((k for k, c in BG_COLOURS.items() if c == bg and k not in ("gradient", "tomogram")), "custom")
    return out


def part_style35(spec, own):
    """The look settings of 3.5 in a part with its own look `own` (storyboard.part_look; {}: the movie's). A whole look
    for the part keeps the movie's background."""
    L35 = style35(spec)
    if not own:
        return L35
    ticked = [k for k in (L35.get("in_colour") or []) if k != "focus"]  # (Clay: the structures ticked in the Look step)
    if own.get("style") in LOOK_PRESETS:
        L35 = {**STYLE35_DEFAULTS, **LOOK_PRESETS[own["style"]], "background": L35["background"], "preset": own["style"],
               "fit_background": L35["fit_background"] and own["style"] != "classic"}
        if L35.get("in_colour") is not None:  # a whole look for the part keeps the ticked structures in colour
            L35["in_colour"] = ticked + [k for k in L35["in_colour"] if k not in ticked]
    L35 = dict(L35, **{k: v for k, v in own.items() if k in ("shadow", "outline", "depth_fade")})
    how = own.get("in_colour")  # PLAN-looks 5: in colour in this part: the structures in focus, the ticked ones, both
    if how in IN_COLOUR_HERE:
        L35["in_colour"] = (ticked if how in ("ticked", "both") else []) + (["focus"] if how in ("focus", "both") else [])
    if "membranes" in own:
        L35.update(glass=own["membranes"] == "glass", membrane_colour=solid_colour(spec) if own["membranes"] == "cream" else None)
    return L35


ROUGH = (("rough picture, same look", "same"), ("rough picture, Classic look (fastest)", "classic"),
         ("full picture", "full"))  # 3.7 4.1 (R36): the preview while something moves (Preferences ▸ While moving)


def rough_style35(L35, kind):
    """The look of a rough preview picture, drawn while the user moves something (3.7 4.1): "same" keeps the colours,
    see-through membranes and baked soft shadows and leaves out the work done after drawing (outlines, depth fade);
    "classic" is the Classic look with the same background. Never used for movies."""
    if kind == "classic":
        return {**STYLE35_DEFAULTS, **LOOK_PRESETS["classic"], "background": L35["background"], "preset": "classic"}
    return dict(L35, outline="off", depth_fade="off")


def solid_colour(spec):
    """The colour chosen for solid membranes ("solid colour"; cream unless another was chosen from the colour wheel)."""
    return ((spec.get("look") or {}).get("style35") or {}).get("solid_colour") or CREAM


def apply_look(spec, name):
    """Choose a look preset: it sets several settings at once (each can still be changed; the look then shows Custom).
    The colour chosen for solid membranes is remembered for the next time "solid colour" is chosen."""
    st = spec.setdefault("look", {}).setdefault("style35", {}); keep = st.get("solid_colour"); paper = st.get("paper_colour")
    fams = st.get("families")
    import copy  # (a preset's lists, Clay's in_colour, must not be shared with the project)
    st.clear(); st.update(STYLE35_DEFAULTS); st.update(copy.deepcopy(LOOK_PRESETS[name])); st["preset"] = name
    st["fit_background"] = name != "classic"  # (Classic: the colours exactly as chosen)
    if keep:
        st["solid_colour"] = keep
    if paper:  # (PLAN-looks 6: a paper colour of your own is kept for the next look on paper)
        st["paper_colour"] = paper
    if fams:  # (PLAN-looks 8: the structures' colour families belong to the project, not to a look)
        st["families"] = fams
    set_background(spec, st["background"])
    return spec


GLOW_THICKNESS = 4.0  # PLAN-looks 9.5: voxels; the glow falls to a third at this thickness
GLOW_PALE = 0.6  # how far towards white the glowing colour goes (a lighter, paler colour of the same hue)


def glow_share(t, glow):
    """How much each point with thickness t behind it glows (n,): glow exp(-t / GLOW_THICKNESS), at most 1."""
    return np.minimum(float(glow) * np.exp(-np.asarray(t, np.float32) / GLOW_THICKNESS), 1.0).astype(np.float32)


def glow_factor(base, t, glow):
    """Colour factors (n, 3) that turn colour `base` ((3,) or (n, 3), 0..1) lighter where the structure is thin: towards
    a paler colour of the same hue, never past white (multiplying the brightness made thin parts neon)."""
    b = np.maximum(np.asarray(base, np.float32), 1e-3); g = glow_share(t, glow)[:, None]
    pale = 1.0 - (1.0 - b) * (1.0 - GLOW_PALE)
    return ((b + g * (pale - b)) / b).astype(np.float32)


XRAY_INSTEAD = "dark"  # PLAN-looks 1 (answer 4): projects that used the removed X-ray look open in Soft on black


def without_xray(spec):
    """PLAN-looks 1: the X-ray look was removed. A whole X-ray look becomes Soft on black; a custom look whose material is
    X-ray keeps its other settings with the normal material; parts with X-ray as their own look get Soft on black.
    Works on a project's settings or a saved look ({"look": ..., "style": ...}). True when something changed."""
    changed = False
    st = (spec.get("look") or {}).get("style35") if isinstance(spec.get("look"), dict) else None
    if isinstance(st, dict) and st.get("preset") == "xray":
        apply_look(spec, XRAY_INSTEAD); changed = True
    elif isinstance(st, dict) and st.get("material") == "xray":
        st["material"] = "normal"; changed = True
    for p in spec.get("shots") or []:
        own = p.get("look") if isinstance(p, dict) else None
        if isinstance(own, dict) and own.get("style") == "xray":
            own["style"] = XRAY_INSTEAD; changed = True
    return changed


KEPT_BY_LOOKS = ("solid_colour", "paper_colour", "families", "fit_background", "preset")  # (no look's own: apply_look)


def set_look(spec, **kw):
    """Change one look setting; the preset becomes "custom" unless the values still match it."""
    st = spec.setdefault("look", {}).setdefault("style35", dict(style35(spec)))
    st.update(kw)
    if "background" in kw or ("paper_colour" in kw and st.get("background") in PAPERS):
        set_background(spec, st.get("background"))
    p = st.get("preset", "classic")
    # (2026-12-23: also a setting the look leaves at its usual value, such as the shading or the brightness of Soft)
    full = {**STYLE35_DEFAULTS, **LOOK_PRESETS.get(p, {})}
    if p in LOOK_PRESETS and (any(st.get(k) != v for k, v in LOOK_PRESETS[p].items())
                              or any(k in full and k not in KEPT_BY_LOOKS and v != full[k] for k, v in kw.items())):
        st["preset"] = "custom"
    return spec


def background_colour(spec, kind):
    """The colour of background `kind`; cream paper may have a colour of its own (PLAN-looks 6: Paper colour)."""
    if kind in PAPERS:
        own = ((spec.get("look") or {}).get("style35") or {}).get("paper_colour")
        if own:
            return own
    return BG_COLOURS[kind]


INK_TINT = (0.86, 0.75, 1.18)  # PLAN-looks 6: the outline ink, a dark shade of the paper turned cool (#4a3f5c on cream)


def paper_ink(bg):
    """Outline colour "a dark shade of the background": the background at 35 %, turned cooler (blue-violet), as an ink
    line on a painted poster. Black stays black."""
    from .common import hex2rgb
    c = [min(255, round(v * 255 * 0.35 * t)) for v, t in zip(hex2rgb(bg), INK_TINT)]
    return "#%02x%02x%02x" % tuple(c)


def set_background(spec, kind):
    style = spec.setdefault("style", {})
    if kind in BG_COLOURS:
        style["bg"] = background_colour(spec, kind)
    if kind == "tomogram":
        style.setdefault("tomogram", {})["show"] = True


# short names of membranes in segmentations; only for new projects made in the window (stored with each structure)
MEMBRANE_NAMES = ("om", "im", "pm", "omm", "imm", "slayer", "bilayer", "tonoplast", "thylakoid", "cristae", "crista", "liposome",
                  "liposomes", "omv", "omvs", "mvb", "mvbs", "ves")


def membrane_name(name):
    """Whether a structure's name says it is a membrane: as `is_membrane`, and the usual short names (2026-12-24: OM, IM,
    S-layer and "vesciles" in real sessions)."""
    import re
    from . import naming  # (25 Dec 2026: lysosomes, autophagosomes, phagophores ...; "membrane protein" is none)
    if naming.particle(name):
        return False
    words = re.findall(r"[a-z]+", (name or "").lower())
    return naming.membranous(name) or is_membrane({}, None, name) or "slayer" in "".join(words) or any(w in MEMBRANE_NAMES or w.startswith("vesc") for w in words)


def mark_membranes(classes, keys=None):
    """Ticks the membranes among these structures by name (new ones: is_membrane's own guess, which older projects keep, knows
    fewer names). A name that guess gets wrong ("membrane protein") is stored as no membrane."""
    for key in list(classes) if keys is None else keys:
        c = classes[key]
        if c.get("membrane") is None:
            yes = membrane_name(c.get("name"))
            if yes or is_membrane({}, None, c.get("name")):
                c["membrane"] = yes


def is_membrane(spec, key, name):
    """Structures drawn see-through with "Glass membranes": ticked per structure, else guessed from the name."""
    c = (spec.get("classes") or {}).get(key) or {}
    if c.get("membrane") is not None:
        return bool(c["membrane"])
    import re
    words = re.findall(r"[a-z]+", (name or "").lower())
    return any(w in MEMBRANE_WORDS or w.startswith("membran") or w.startswith("vesic") for w in words)


def closeup_factor(s, key, component=None):
    """How much of structure `key` (or of one of its objects, `component`) a close-up frame s leaves visible, 0..1:
    the others' opacity and the close-up's own "hide" for this structure, faded in with e. What is in focus (the whole
    structure, or that object) is not one of the others. Glass per structure is not hiding (appearance does it)."""
    from .parts import others_of, target_items
    e, mode = float(s.get("e", 0.0)), s.get("others")
    items = [(k, None if c is None else int(c)) for k, c in target_items(s.get("target"))]
    if e <= 0:
        return 1.0
    focus = (key, None) in items or (component is not None and (key, int(component)) in items) \
        or (isinstance(mode, dict) and key in (mode.get("stay") or ()))
    if not isinstance(mode, dict):  # older settings: grey / hide / keep
        return 0.0 if mode == "hide" and e >= 0.999 and items and not focus else 1.0
    ocol, oop = others_of(mode); f = 1.0
    if items and not focus and not (ocol == "keep" and oop >= 0.999):  # (a region close-up has no others)
        f *= float(mode["layer"]) if "layer" in mode else 1.0 - e * (1.0 - oop)  # (layer: Renderer._draw_others_once)
    if (mode.get("each") or {}).get(key) == "hide":
        f *= 1.0 - e
    return f


def presence(s, key):
    """How far structure `key` is there in frame s while it is being shown or removed, 0..1 (3.7 1.4, R20): hidden in
    this part (the eye, s["vis"]), peeling away (s["om"]), or hidden by a close-up (others at opacity 0, or "hide" for
    this structure). 1 for
    everything else: a structure that only becomes see-through (glass, others at some opacity) has not gone, so its
    shadows and outline stay. Shadows and outlines of a structure that is going are blended out with this."""
    w = 1.0 - float((s.get("vis") or {}).get(key, 0.0))
    cf = closeup_factor(s, key)
    if cf < 0.999 and closeup_factor(dict(s, e=1.0), key) <= 0.002:  # on its way to hidden in this close-up
        w *= cf
    from .objects import moves_in
    for om in moves_in(s):
        if om.get("fade") and any(k == key and c is None for k, c in om.get("items") or []):  # (the whole of it peels away)
            w *= 1.0 - float(om["fade"])
    return max(0.0, min(1.0, w))


def look_appearance(spec, ds, L35, k, unclay=False):
    """(colour, opacity) of structure k as the look draws it, before any close-up: its own colour and opacity, all
    structures' opacity, glass or cream membranes, richer colours on light backgrounds, pastel."""
    from .common import hex2rgb
    from .parts import class_spec
    c = class_spec(spec, ds, k); style = spec.get("style", {})
    op = float(min(1.0, max(0.0, c.get("opacity", 1.0)))) * float(min(1.0, max(0.0, style.get("structures_opacity", 1.0))))
    col = hex2rgb(c.get("color", ds.classes[k]["color"]))
    if L35.get("grey_colours"):  # (after stage A) a grey structure gets a colour of the look's own
        col = grey_colour(spec, ds, k) or col
    mem = (L35["glass"] or L35["membrane_colour"]) and is_membrane(spec, ds.classes[k]["key"], c.get("name", ds.classes[k]["name"]))
    if L35["glass"] and mem:  # glass membranes (3.5): pale and see-through
        col = hex2rgb(L35["glass_colour"]); go = float(L35["glass_opacity"])
        if L35.get("fit_background"):
            col, go = fit_glass(col, go, style.get("bg", "#000000"))
        op *= go
    elif L35["membrane_colour"] and mem:  # solid membranes in one colour (Ceramic: cream)
        col = hex2rgb(L35["membrane_colour"])
    elif L35["richer"] and sum(hex2rgb(style.get("bg", "#000000"))) > 1.5:
        col = richer(col)
    if L35["pastel"] and not mem:
        col = pastel(col)
    pal = L35.get("palette", "own")  # PLAN-looks 2.3: how the look changes the colours
    if pal == "pastel":
        col = pastel(col, float(L35.get("paleness", PASTEL_POSTER)))
    elif pal == "bright":
        col = bright(col)
    elif pal == "watercolour":
        col = watercolour(col)
    fam = family_hue(L35, ds.classes[k]["key"])  # PLAN-looks 8: pulled towards the hue of its colour family
    pull = float(L35.get("family_pull") or 0.0)  # (only in a look that asks for it: the families stay with the project)
    if fam is not None and pull > 0:
        col = towards_hue(col, fam, pull)
    elif pal == "clay" and not unclay and not in_colour(L35, ds.classes[k]["key"], spec, ds):
        col = hex2rgb(L35.get("clay_colour") or CLAY)
    grey = pal == "clay" and not unclay and not in_colour(L35, ds.classes[k]["key"], spec, ds)  # (Clay is meant to be quiet)
    if L35.get("fit_background") and not (L35["glass"] and mem) and not grey:
        col = fit_colour(col, style.get("bg", "#000000"))
    col = tuned(col, L35.get("brightness", 1.0), L35.get("colour_strength", 1.0))
    if L35.get("shading") == "matcap" and material_look(L35, style_of(spec, ds.classes[k]["key"])).get("matcap") == "jelly":
        op *= JELLY_OPACITY  # PLAN-looks 7: jelly is see-through (the glass path: peeling, one layer per wall)
    return col, op


def appearance(spec, ds, L35, s, k, component=None):
    """(colour, opacity) of structure k, or of one of its objects in focus, in frame s: the look (look_appearance) and
    the close-up: the others greyed, darkened or faded, glass or hidden per structure (closeup_factor)."""
    from .common import hex2rgb
    from .parts import others_of, target_items
    col, op = look_appearance(spec, ds, L35, k)
    key = ds.classes[k]["key"]; e, mode = float(s["e"]), s["others"]
    items = [(kk, None if c is None else int(c)) for kk, c in target_items(s["target"]) if ds.id_of(kk) is not None]
    legacy = not isinstance(mode, dict); ocol, oop = others_of(mode)
    keep = (mode == "keep") if legacy else (ocol == "keep" and oop >= 0.999)
    focus = (key, None) in items or (component is not None and (key, int(component)) in items)
    stays = not legacy and key in (mode.get("stay") or ())  # (it turns into the model of this close-up)
    if e > 0 and items and not keep and not focus and not stays:  # one of the others: towards grey, darker, or the background
        if legacy:
            to = (0.27, 0.27, 0.27) if mode == "grey" else hex2rgb(spec.get("style", {}).get("bg", "#000000"))
        else:
            to = (0.27, 0.27, 0.27) if ocol == "grey" else tuple(v * 0.3 for v in col) if ocol == "darken" else col
        col = tuple(a + (b - a) * e for a, b in zip(col, to))
    if e > 0 and focus and L35.get("palette") == "clay" and "focus" in (L35.get("in_colour") or []) \
            and not in_colour(L35, key, spec, ds):  # PLAN-looks 2.3: Clay: what the close-up is about comes into colour
        own = look_appearance(spec, ds, L35, k, unclay=True)[0]
        col = tuple(a + (b - a) * e for a, b in zip(col, own))
    if e > 0 and not legacy and (mode.get("each") or {}).get(key) == "glass":  # see-through in this close-up
        gc, go = hex2rgb(L35["glass_colour"]), float(L35["glass_opacity"])
        if L35.get("fit_background"):
            gc, go = fit_glass(gc, go, spec.get("style", {}).get("bg", "#000000"))
        col = tuple(a + (b - a) * e for a, b in zip(col, gc)); op *= 1.0 - e * (1.0 - go)
    return col, op * closeup_factor(dict(s, target={"items": [{"structure": kk, "component": c} for kk, c in items]}), key, component)


def legend_colour(spec, ds, L35, s, k):
    """The colour a structure's row in the legend shows: as the look draws it, and in Clay, with "what is in focus" in
    colour, in its own colour while a close-up is about it or about some of its objects (25 Dec 2026: grey till then)."""
    from .parts import target_items
    col = look_appearance(spec, ds, L35, k)[0]; e = float(s.get("e") or 0.0); key = ds.classes[k]["key"]
    if e > 0 and L35.get("palette") == "clay" and "focus" in (L35.get("in_colour") or []) and not in_colour(L35, key, spec, ds) \
            and any(ds.id_of(kk) == k for kk, _ in target_items(s.get("target"))):
        own = look_appearance(spec, ds, L35, k, unclay=True)[0]
        col = tuple(a + (b - a) * e for a, b in zip(col, own))
    return col


JELLY_OPACITY = 0.7


def material_look(L35, st):
    """PLAN-looks 7: the look settings for one structure with style `st`: its own shiny material when it has one and the
    look's light is the shiny material; otherwise the look's."""
    if L35.get("shading") == "matcap" and st.get("kind") == "matcap" and st.get("matcap") in dict((d, t) for t, d in SHINY):
        return dict(L35, matcap=st["matcap"])
    return L35


CLAY = "#c9c5be"
IN_COLOUR_HERE = ("focus", "ticked", "both")  # PLAN-looks 5: part["look"]["in_colour"]
PASTEL_POSTER = 0.45
HAZE = "#dfe7ef"  # far things mix towards this pale haze (depth_tint "haze")


def in_colour(L35, key, spec=None, ds=None):
    """Clay: whether structure `key` keeps its own colour (ticked; "focus" is handled per frame in `appearance`).
    "auto" with nothing ticked (after stage A): the small structures, not membranes and not the biggest."""
    chosen = L35.get("in_colour") or []
    if key in chosen:
        return True
    if "auto" in chosen and ds is not None and not [k for k in chosen if k not in ("focus", "auto")]:
        return key in clay_auto(spec, ds)
    return False


def slice_lut(tone, bg, clay=None):
    """(256, 3) colours 0..1 for the grey values of the slice in a look (after stage A): "background" = a faint
    drawing in a dark shade of the background on the background, "clay" = warm grey clay, "dim" = darker."""
    from .common import hex2rgb
    t = np.linspace(0.0, 1.0, 256)[:, None]
    b = np.asarray(hex2rgb(bg or "#ffffff"), float)
    if tone == "background":
        ink = np.asarray(hex2rgb(paper_ink(bg or "#ffffff")), float)
        lo, hi = b + (ink - b) * 0.55, b + (1.0 - b) * 0.35
    elif tone == "clay":
        c = np.asarray(hex2rgb(clay or CLAY), float); lo, hi = c * 0.5, c + (1.0 - c) * 0.55
    elif tone == "dim":
        lo, hi = np.zeros(3), np.full(3, 0.5)
    else:
        lo, hi = np.zeros(3), np.ones(3)
    return lo + (hi - lo) * t


AUTO_SHARE = 0.2  # Clay "auto": the smallest structures, together at most this share of the shown voxels, stay in colour
AUTO_WALLS = ("layer", "wall", "envelope", "cortex")  # (also left in clay: sheets round things, like membranes)


def clay_auto(spec, ds):
    """Keys of the structures Clay keeps in colour when none are ticked: the smallest shown structures that are not
    membranes (or walls), together at most AUTO_SHARE of the shown voxels; at least the smallest one. With a single
    structure, that one."""
    import re
    from .parts import class_spec
    shown = [k for k, c in ds.classes.items() if not c.get("background") and class_spec(spec, ds, k).get("show", True)]
    size = {k: int(ds.classes[k].get("voxels") or 0) for k in shown}
    total = float(sum(size.values())) or 1.0

    def wall(k):
        name = class_spec(spec, ds, k).get("name", ds.classes[k]["name"])
        return is_membrane(spec, ds.classes[k]["key"], name) or any(w in AUTO_WALLS for w in re.findall(r"[a-z]+", (name or "").lower()))
    rest = sorted((k for k in shown if not wall(k)), key=lambda k: size[k])
    out, got = [], 0.0
    for k in rest:
        if out and got + size[k] > AUTO_SHARE * total:
            break
        out.append(k); got += size[k]
    return {ds.classes[k]["key"] for k in out}


GREY_SATURATION = 0.12  # (after stage A) colours paler than this count as grey
GREY_SET = ("#4e79a7", "#e15759", "#59a14f", "#f28e2b", "#b07aa1", "#76b7b2", "#edc948", "#ff9da7", "#9c755f")


def grey_colour(spec, ds, k):
    """A colour for structure k when its own colour is grey (white, grey or black), else None: the n-th grey structure
    gets the n-th colour of GREY_SET, or, when another structure has that one already, the colour farthest from all of
    them (25 Dec 2026: labels 1 and 10 of a file without colours were the same blue)."""
    from .common import hex2rgb
    from .parts import class_spec
    ids = [kk for kk in sorted(ds.classes, key=lambda x: (str(type(x)), x)) if not ds.classes[kk].get("background")]
    if k not in ids:
        return None
    col = _for_greys(tuple(str(class_spec(spec, ds, kk).get("color", ds.classes[kk]["color"])) for kk in ids))[ids.index(k)]
    return None if col is None else hex2rgb(col)


SAME_COLOUR = 0.12  # colours nearer than this (RGB, 0..1) are taken for one


@functools.lru_cache(maxsize=64)
def _for_greys(colours):
    """The colour each grey one of these gets (None for the others)."""
    import colorsys
    from .common import CLEAR_COLOURS, PALETTE, hex2rgb
    grey = [colorsys.rgb_to_hsv(*hex2rgb(c))[1] < GREY_SATURATION for c in colours]
    used = [np.array(hex2rgb(c)) for c, g in zip(colours, grey) if not g]; out, n = [], 0

    def apart(c):
        return min([float(np.linalg.norm(np.array(hex2rgb(c)) - u)) for u in used] or [9.0])
    pool = [c for c in (*GREY_SET, *CLEAR_COLOURS, *PALETTE) if colorsys.rgb_to_hsv(*hex2rgb(c))[1] >= GREY_SATURATION]
    for g in grey:
        if not g:
            out.append(None); continue
        c = GREY_SET[n % len(GREY_SET)]; n += 1
        if apart(c) < SAME_COLOUR:
            c = max(pool, key=apart)
        used.append(np.array(hex2rgb(c))); out.append(c)
    return tuple(out)


def watercolour(rgb):
    """PLAN-looks 8: a watercolour wash: the hue kept, saturation 55-70 %, lightness 60-80 % (dark colours lifted); grey
    stays grey."""
    import colorsys
    h, l, s = colorsys.rgb_to_hls(*[min(1.0, max(0.0, float(c))) for c in rgb])
    s2 = s if s < GREY_SATURATION else 0.55 + 0.15 * s
    return colorsys.hls_to_rgb(h, 0.60 + 0.20 * l, s2)


FAMILY_PULL = 0.6  # (the Painted look's family_pull) how far a structure's hue moves towards its family's hue


def towards_hue(rgb, deg, pull=FAMILY_PULL):
    """The colour with its hue moved `pull` of the way (the short way round) towards `deg`; grey stays grey."""
    import colorsys
    h, l, s = colorsys.rgb_to_hls(*[min(1.0, max(0.0, float(c))) for c in rgb])
    if s < GREY_SATURATION:
        return rgb
    d = ((deg / 360.0 - h + 0.5) % 1.0) - 0.5
    return colorsys.hls_to_rgb((h + pull * d) % 1.0, l, s)


# PLAN-looks 8: colour families. Group automatically by name: (family, hue in degrees, name words / test)
FAMILIES = (("membranes", 40.0), ("filaments", 200.0), ("vesicles and organelles", 290.0), ("models", 130.0))
FILAMENT_WORDS = ("filament", "filaments", "fila", "actin", "microtubule", "microtubules", "mt", "mts", "tubulin", "fibre",
                  "fiber", "flagellum", "flagella", "pilus", "pili")
ORGANELLE_WORDS = ("vesicle", "vesicles", "ves", "granule", "granules", "organelle", "organelles", "mitochondria",
                   "mitochondrion", "endosome", "lysosome", "er", "golgi", "lipid", "droplet", "storage", "capsid",
                   "factory", "factories")


def family_hue(L35, key):
    """The hue (degrees) of the colour family structure `key` is in, or None."""
    for f in (L35.get("families") or {}).values():
        if key in (f.get("structures") or []):
            return float(f.get("hue", 0.0))
    return None


def family_of(spec, key):
    """The name of the colour family structure `key` is in, or None."""
    for name, f in (style35(spec).get("families") or {}).items():
        if key in (f.get("structures") or []):
            return name
    return None


def _families(spec):
    import copy
    return copy.deepcopy(style35(spec).get("families") or {})


def set_family(spec, key, name, hue=None):
    """Put structure `key` in family `name` by hand (None: in none); a family that does not exist yet is made (hue:
    given, else the Group automatically one, else 0). Group automatically leaves it there afterwards."""
    fams = _families(spec)
    for f in fams.values():
        f["structures"] = [k for k in f.get("structures") or [] if k != key]
        f["hand"] = [k for k in f.get("hand") or [] if k != key]
    if name is not None:
        f = fams.setdefault(name, {"hue": float(hue if hue is not None else dict(FAMILIES).get(name, 0.0)),
                                   "structures": [], "hand": []})
        f["structures"].append(key); f["hand"].append(key)
    _put_families(spec, fams)


def set_family_hue(spec, name, hue):
    fams = _families(spec)
    if name in fams:
        fams[name]["hue"] = float(hue) % 360.0
        _put_families(spec, fams)


def _put_families(spec, fams):
    st = spec.setdefault("look", {}).setdefault("style35", {})
    st["families"] = fams or None  # (a structure's family is not part of a look: the look stays as it is)


def auto_family(spec, ds, k):
    """The family Group automatically gives structure id k by its name, or None."""
    import re
    from .parts import class_spec
    key = ds.classes[k]["key"]; name = class_spec(spec, ds, k).get("name", ds.classes[k]["name"])
    if str(key).startswith("model:"):
        return "models"
    from . import naming
    if is_membrane(spec, key, name) and not re.search(r"vesic", (name or "").lower()) and not naming.vesicular(name):
        return "membranes"
    words = re.findall(r"[a-z]+", (name or "").lower())
    if any(w in FILAMENT_WORDS for w in words):
        return "filaments"
    if any(w in ORGANELLE_WORDS or w.startswith(("vesic", "vesc")) or w.startswith("granul") for w in words) or naming.encloses(name):
        return "vesicles and organelles"
    return None


def group_families(spec, ds):
    """Group automatically: every shown structure into a family by its name (membranes; filaments; vesicles, granules
    and organelles; models). Structures put in a family by hand stay where they are; families keep their hue."""
    fams = _families(spec)
    hand = {k for f in fams.values() for k in f.get("hand") or []}
    for f in fams.values():
        f["structures"] = [k for k in f.get("structures") or [] if k in hand]
    for k, c in ds.classes.items():
        if c.get("background") or c["key"] in hand:
            continue
        name = auto_family(spec, ds, k)
        if name is not None:
            f = fams.setdefault(name, {"hue": dict(FAMILIES)[name], "structures": [], "hand": []})
            f["structures"].append(c["key"])
    _put_families(spec, {n: f for n, f in fams.items() if f["structures"] or f.get("hand")})


def bright(rgb):
    """Brighter colours for the Cartoon look: more saturated and lighter, the hue kept, dark colours lifted."""
    import colorsys
    h, s, v = colorsys.rgb_to_hsv(*[min(1.0, max(0.0, float(c))) for c in rgb])
    return colorsys.hsv_to_rgb(h, min(1.0, s * 1.3), 0.35 + 0.65 * v)


def pastel(rgb, amount=0.3):
    """A paler colour, as on a ceramic model: mixed a little towards white."""
    return tuple(c + (1.0 - c) * amount for c in rgb)


def membrane_look(L35):
    """'own' / 'glass' / 'cream' for the Membranes choice of the Look group."""
    return "glass" if L35.get("glass") else "cream" if L35.get("membrane_colour") else "own"


BRIGHTNESS = (0.4, 1.6)       # the Look step's Brightness (40-160 %) and Colour strength (0-200 %) of the structures
COLOUR_STRENGTH = (0.0, 2.0)


def tuned(rgb, brightness=1.0, strength=1.0):
    """2026-12-13: a structure's colour lighter or darker (brightness: below 1 darker, above 1 towards white) and stronger
    or greyer (strength: 0 grey, 1 as it is, 2 twice as saturated). (1, 1) leaves the colour exactly as it is."""
    try:
        b, k = float(brightness), float(strength)
    except (TypeError, ValueError):
        return rgb
    if abs(b - 1.0) < 1e-6 and abs(k - 1.0) < 1e-6:
        return rgb
    import colorsys
    b = min(BRIGHTNESS[1], max(BRIGHTNESS[0], b)); k = min(COLOUR_STRENGTH[1], max(COLOUR_STRENGTH[0], k))
    h, l, sat = colorsys.rgb_to_hls(*[min(1.0, max(0.0, float(v))) for v in rgb])
    l = l * b if b <= 1.0 else l + (1.0 - l) * (b - 1.0)
    return tuple(min(1.0, max(0.0, v)) for v in colorsys.hls_to_rgb(h, min(1.0, l), min(1.0, sat * k)))


FIT_ON_LIGHT, FIT_ON_DARK = 1.5, 2.6  # 2026-12-23: the least contrast (as in web pages: 1 = the same) with the background
FIT_GLASS = 3.0  # ... of a see-through membrane's own colour on a light background (it shows through by a third)
GLASS_ON_DARK = 1.45  # see-through membranes are this much more solid on a dark background


def luminance(rgb):
    """How light a colour looks, 0..1 (sRGB, as web pages work out contrast)."""
    c = np.asarray(rgb, float); lin = np.where(c <= 0.04045, c / 12.92, ((np.maximum(c, 0.04045) + 0.055) / 1.055) ** 2.4)
    return float(lin @ np.array([0.2126, 0.7152, 0.0722]))


def contrast(a, b):
    x, y = luminance(a), luminance(b)
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


def is_dark(bg):
    from .common import hex2rgb
    return luminance(hex2rgb(bg or "#000000")) < 0.18


def fit_colour(rgb, bg, least=None):
    """The colour, only as much darker (on a light background) or lighter (on a dark one) as it takes to be seen there:
    a pale yellow on white, a navy blue on black. A colour that shows well is left alone."""
    from .common import hex2rgb
    b = hex2rgb(bg or "#000000"); dark = is_dark(bg); least = least or (FIT_ON_DARK if dark else FIT_ON_LIGHT)
    if contrast(rgb, b) >= least:
        return tuple(rgb)
    c = np.asarray(rgb, float); to = np.ones(3) if dark else np.zeros(3); lo, hi = 0.0, 1.0
    for _ in range(12):
        m = (lo + hi) / 2
        if contrast(c + (to - c) * m, b) >= least:
            hi = m
        else:
            lo = m
    return tuple(float(v) for v in c + (to - c) * hi)


def fit_glass(rgb, opacity, bg):
    """(colour, opacity) of see-through membranes on this background: a darker tint on a light one, where a pale one
    vanished; more solid on a dark one."""
    if is_dark(bg):
        return fit_colour(rgb, bg), min(1.0, opacity * GLASS_ON_DARK)
    return fit_colour(rgb, bg, FIT_GLASS), opacity


def richer(rgb):
    """Colours that do not wash out on a white background: 15 % more saturation, 10 % darker."""
    import colorsys
    h, s, v = colorsys.rgb_to_hsv(*rgb)
    return colorsys.hsv_to_rgb(h, min(1.0, s * 1.15), v * 0.9)


THREADS = 8  # for the work below; NumPy and SciPy let go of Python's lock
_POOL = None


def in_threads(fn, items):
    """[fn(x) for x in items], in threads kept from one call to the next (starting them anew cost 5 ms a picture).
    fn must not call in_threads itself."""
    global _POOL
    items = list(items)
    if len(items) < 2 or (os.cpu_count() or 1) < 2:
        return [fn(x) for x in items]
    if _POOL is None:
        from concurrent.futures import ThreadPoolExecutor
        _POOL = ThreadPoolExecutor(min(THREADS, os.cpu_count()), thread_name_prefix="picture")
    return list(_POOL.map(fn, items))


def bands(n, parts=THREADS):
    """0..n cut into up to `parts` even pieces: [(from, to)]."""
    e = np.linspace(0, n, min(parts, n) + 1).astype(int)
    return [(int(a), int(b)) for a, b in zip(e[:-1], e[1:]) if b > a]


def blurred(arrs, sigmas, mode="reflect"):
    """[ndimage.gaussian_filter(a, s) for a, s in zip(arrs, sigmas)], the same numbers: the pass along each axis is cut
    into slabs across another axis and run in threads. The arrays (2D or 3D, one shape) are not changed."""
    from scipy import ndimage
    src = list(arrs); out = [np.empty_like(a) for a in src]; spare = [np.empty_like(a) for a in src]
    for ax in range(src[0].ndim):
        cut = 1 if ax == 0 else 0

        def one(job):
            i, (a, b) = job; sl = (slice(a, b),) if cut == 0 else (slice(None), slice(a, b))
            ndimage.gaussian_filter1d(src[i][sl], sigmas[i], axis=ax, output=out[i][sl], mode=mode)
        in_threads(one, [(i, ab) for i in range(len(src)) for ab in bands(src[0].shape[cut])])
        src, out = out, (spare if ax == 0 else src)
    return src


class BakedShadows:
    """Soft shadows (ambient occlusion) baked into the surface colours (plan 3.5 phase 7.2): the occupancy of the shown
    structures, blurred at three distances, sampled a little outside each vertex. Does not depend on the camera, so it
    never flickers in movies, and it works with software rendering."""
    RADII = (2.0, 5.0, 10.0); WEIGHTS = (0.5, 0.3, 0.2); Q = 2  # fields at half resolution

    def __init__(self):
        import threading
        self.lock = threading.RLock()  # 3.7 4.5b: the window works them out in a worker thread
        self.key = None; self.fields = None; self.occ = None
        self._factor = Kept()  # (surface) x (darkest, set key) -> brightness of each point
        self._recent = []      # the set keys whose brightness is kept, the latest last
        self._coarse = {}  # structure -> its occupancy at half resolution (the slow part), kept while its surface stays
        self._sets = []    # the last few sets of shown structures with their blurred fields (close-ups hide and show some)
        self._edt = {}     # PLAN-looks 9.5: structure -> (occupancy key, (origin, distance inside in voxels))
        self._thick = Kept()  # (surface) x occupancy key -> thickness behind each point

    KEEP_SETS = 4      # 3.7 1.4: a fade blends two sets (with and without what goes), so one more is kept
    KEEP_FACTORS = 24  # 25 Dec 2026: the brightness of the points is kept for more sets (it is small, a set's fields are
    #                    up to 1 GB): a zoom into a model fades seven sets in and out, and each was worked out in every frame

    @staticmethod
    def _occ_key(ds, k):
        """What the occupancy of a structure depends on: its voxels (threshold, small specks left out), not how its
        surface is smoothed, so changing the smoothing or a part's own smoothing does not work it out again."""
        c = ds.classes.get(k) or {}
        return (k, id(ds), c.get("threshold"), ds.param(k, "min_object_voxels") if k in ds.classes else 0, k in ds.meshes)

    def _coarse_of(self, ds, k):
        key = self._occ_key(ds, k)
        hit = self._coarse.get(k)
        if hit is not None and hit[0] == key:
            return hit[1]
        sl = ds.bbox.get(k); q = self.Q
        if sl is None:
            self._coarse[k] = (key, None); return None
        m = ds.kept_mask(k, sl).view(np.uint8)
        z0, y0, x0 = sl[0].start, sl[1].start, sl[2].start
        pz, py, px = z0 % q, y0 % q, x0 % q  # align to the coarse grid
        m = np.pad(m, ((pz, (-(m.shape[0] + pz)) % q), (py, (-(m.shape[1] + py)) % q), (px, (-(m.shape[2] + px)) % q)))
        c = m[:, :, ::q] + m[:, :, 1::q]; c = c[:, ::q] + c[:, 1::q]; c = c[::q] + c[1::q]  # voxels inside, of the 8 (Q = 2)
        c = c.astype(np.float32) / np.float32(q ** 3)
        out = ((z0 - pz) // q, (y0 - py) // q, (x0 - px) // q), c
        self._coarse[k] = (key, out)
        return out

    def prepare(self, ds, ks, reach):
        """Blurred occupancy fields for the structures ks (cached until they or the reach change). The last few sets are
        kept, so a close-up that hides a structure and shows it again afterwards does not work them out again."""
        with self.lock:
            return self._prepare(ds, ks, reach)

    def _set_key(self, ds, ks, reach):
        return (tuple(sorted(ks)), reach, id(ds), tuple(self._occ_key(ds, k) for k in sorted(ks)))

    def _prepare(self, ds, ks, reach):
        key = self._set_key(ds, ks, reach)
        if key == self.key:
            return
        for i, (k0, val) in enumerate(self._sets):
            if k0 == key:
                self._sets.append(self._sets.pop(i))
                self.fields, self.occ, self.reach = val; self.key = key
                return
        nz, ny, nx = ds.shape; q = self.Q
        occ = np.zeros(((nz + q - 1) // q, (ny + q - 1) // q, (nx + q - 1) // q), np.float32)
        for k in ks:
            got = self._coarse_of(ds, k)
            if got is None:
                continue
            (Z, Y, X), c = got
            sub = occ[Z:Z + c.shape[0], Y:Y + c.shape[1], X:X + c.shape[2]]
            np.maximum(sub, c[:sub.shape[0], :sub.shape[1], :sub.shape[2]], out=sub)
        s = REACH_SCALE.get(reach, 1.0)
        self.fields = blurred([occ] * 3, [r * s / q for r in self.RADII], mode="constant")  # (outside the tomogram there is
        # nothing: mirrored, a structure that runs out of it was nearly black along the edge, 2026-12-24)
        self.occ = occ; self.key = key; self.reach = s
        self._sets.append((key, (self.fields, occ, s))); del self._sets[:-self.KEEP_SETS]

    def ready(self, ds, sets, reach, meshes, darkest, glow=()):
        """True when the vertex shadows of every mesh are worked out for every set (3.7 4.5b). Never
        waits: while a worker holds the lock, they are not ready."""
        if not self.lock.acquire(blocking=False):
            return False
        try:
            for ks in sets:
                key = self._set_key(ds, ks, reach)
                for m in meshes:
                    if self._factor.get((m,), (round(darkest, 3), key)) is None:
                        return False
            for m, k in glow:  # PLAN-looks 9.5: the thickness behind each point (Wax)
                if self._thick.get((m,), self._occ_key(ds, k)) is None:
                    return False
            return True
        finally:
            self.lock.release()

    def warm(self, ds, sets, reach, meshes, darkest, glow=()):
        """Work out what ready() asks for (in the window's worker thread; SciPy lets go of Python's lock)."""
        for ks in sets:
            with self.lock:
                self._prepare(ds, ks, reach)
                for m in meshes:
                    self._factor_of(m, darkest)
        if len(glow) > 1:
            from concurrent.futures import ThreadPoolExecutor
            with self.lock, ThreadPoolExecutor(3) as ex:  # (three at a time: each needs 20 bytes per coarse voxel)
                list(ex.map(lambda k: self._edt_of(ds, k), {k for _, k in glow}))
        for m, k in glow:
            with self.lock:
                self._thickness(m, ds, k)

    GLOW_REACH, GLOW_STEP = 18.0, 1.5  # voxels: how far behind a point the thickness is looked for, in steps of

    def _edt_of(self, ds, k):
        """Distance to the outside of structure k, in voxels, on the half-size grid (origin in coarse cells)."""
        key = self._occ_key(ds, k); hit = self._edt.get(k)
        if hit is not None and hit[0] == key:
            return hit[1]
        from scipy import ndimage
        got = self._coarse_of(ds, k); out = None
        if got is not None:
            (Z, Y, X), c = got
            d = ndimage.distance_transform_edt(np.pad(c >= 0.5, 1)).astype(np.float32) * self.Q
            out = ((Z - 1, Y - 1, X - 1), d)
        self._edt[k] = (key, out)
        return out

    def thickness(self, mesh, ds, k):
        """PLAN-looks 9.5: how thick structure k is behind each point of its surface `mesh`, in voxels: twice the largest
        distance to the outside met going in along the normal (the middle of a sheet or a blob). Kept per surface."""
        with self.lock:
            return self._thickness(mesh, ds, k)

    def _thickness(self, mesh, ds, k):
        key = self._occ_key(ds, k); hit = self._thick.get((mesh,), key)
        if hit is not None:
            return hit
        from scipy import ndimage
        p = np.asarray(mesh.points, np.float32); got = self._edt_of(ds, k); q = self.Q
        if not len(p) or got is None:
            t = np.full(len(p), 1e3, np.float32)  # (nothing known: no glow)
        else:
            (Z, Y, X), d = got
            n = mesh.point_data.get("Normals")
            if n is None:
                n = mesh.compute_normals(cell_normals=False, auto_orient_normals=False).point_data["Normals"]
            n = np.asarray(n, np.float32)

            def at(pts):  # (a coarse cell i holds voxels i q .. i q + q - 1)
                h = (q - 1) / 2.0
                return ndimage.map_coordinates(d, [(pts[:, 2] - h) / q - Z, (pts[:, 1] - h) / q - Y, (pts[:, 0] - h) / q - X],
                                               order=1, mode="constant", cval=0.0)

            def deepest(i):  # (100 000 points at a time, in threads)
                pi, ni = p[i:i + 100_000], n[i:i + 100_000]
                inward = np.where((at(pi + 1.5 * ni) >= at(pi - 1.5 * ni))[:, None], ni, -ni)
                best = np.zeros(len(pi), np.float32)
                for s in np.arange(0.0, self.GLOW_REACH + 1e-6, self.GLOW_STEP):
                    np.maximum(best, at(pi + s * inward), out=best)
                return (2.0 * best).astype(np.float32)
            t = np.concatenate(in_threads(deepest, range(0, len(p), 100_000)))
        return self._thick.put((mesh,), key, t)

    def factor(self, mesh, darkest):
        """Brightness 0..1 of each vertex of a mesh (1: open, `darkest`: deep in a crease)."""
        with self.lock:
            return self._factor_of(mesh, darkest)

    def factor_in(self, ds, ks, reach, mesh, darkest):
        """`factor` of a mesh among the structures ks. Their fields are only worked out when it is not known yet."""
        with self.lock:
            key = self._set_key(ds, ks, reach); hit = self._factor.get((mesh,), (round(darkest, 3), key))
            if hit is not None:
                self._keep(key); return hit
            self._prepare(ds, ks, reach)
            return self._factor_of(mesh, darkest)

    def _keep(self, key):
        """A set in use: its brightness is kept, and that of the set not used for longest goes."""
        if self._recent and self._recent[-1] == key:
            return
        if key in self._recent:
            self._recent.remove(key)
        self._recent.append(key)
        if len(self._recent) > self.KEEP_FACTORS:
            del self._recent[:-self.KEEP_FACTORS]; kept = set(self._recent)
            self._factor.drop(lambda extra: extra[1] in kept)

    def _factor_of(self, mesh, darkest):
        extra = (round(darkest, 3), self.key); hit = self._factor.get((mesh,), extra); self._keep(self.key)
        if hit is not None:
            return hit
        from scipy import ndimage
        p = np.asarray(mesh.points, np.float32); q = self.Q
        if not len(p):  # 2026-12-15: an empty surface (all of it cut away): nothing to shade ("Mean of empty slice")
            return np.ones(0, np.float32)
        n = mesh.point_data.get("Normals")
        if n is None:
            n = mesh.compute_normals(cell_normals=False, auto_orient_normals=False).point_data["Normals"]
        n = np.asarray(n, np.float32)

        def sample(f, pts):
            return ndimage.map_coordinates(f, [pts[:, 2] / q, pts[:, 1] / q, pts[:, 0] / q], order=1, mode="constant", cval=0.0)
        step = max(1, len(p) // 4000)  # which way is outside: where there is less of the structures
        a = sample(self.occ, p[::step] + 1.5 * n[::step]).mean(); b = sample(self.occ, p[::step] - 1.5 * n[::step]).mean()
        if a > b:
            n = -n
        def shade(i):  # (100 000 points at a time, in threads)
            pi, ni = p[i:i + 100_000], n[i:i + 100_000]
            occ = sum(w * sample(f, pi + ni * r * self.reach) for f, w, r in zip(self.fields, self.WEIGHTS, self.RADII))
            return 1.0 - (1.0 - darkest) * np.clip((occ - 0.16) / 0.34, 0.0, 1.0)
        f = np.concatenate(in_threads(shade, range(0, len(p), 100_000)))
        return self._factor.put((mesh,), extra, f.astype(np.float32))


def outline_edges(lin, bg, ids=None, thr=0.02, xp=np):
    """Outline pixels (H, W bool): where the log of the depth jumps by more than thr to a neighbour (the nearer pixel
    gets the outline), and, with an object-id picture, wherever the object changes (touching structures).
    xp: the array module (NumPy, or CuPy on the graphics card for the preview, 3.7 4.6)."""
    lg = xp.log(xp.maximum(lin, 1e-6)); H, W = lin.shape; edge = xp.zeros((H, W), bool)
    if ids is not None:  # (every structure has one flat colour, more than 30 from the others: another code, another structure)
        ids = ids.astype(xp.int32); ids = ids[..., 0] * 65536 + ids[..., 1] * 256 + ids[..., 2]
    for ax in (0, 1):
        a = [slice(None)] * 2; b = [slice(None)] * 2; a[ax] = slice(0, -1); b[ax] = slice(1, None); a, b = tuple(a), tuple(b)
        jump = xp.abs(lg[a] - lg[b]) > thr
        if ids is not None:
            jump |= ids[a] != ids[b]
        jump &= ~(bg[a] & bg[b])
        nearer_a = lin[a] <= lin[b]
        edge[a] |= jump & nearer_a; edge[b] |= jump & ~nearer_a
    return edge
