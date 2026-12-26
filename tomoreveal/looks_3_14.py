"""What 3.14 can draw of the looks, and so which looks a project must name for older versions (E-08). Found by comparing the
two versions' look.py; frozen: later versions add features of their own. 3.14 drew an unknown look as something else and
said nothing. A version that doesn't know a feature says its name, underscores as spaces, so the names read as words."""

LOOKS = ("classic", "soft", "dark", "ceramic", "ceramic_glass", "glass", "illustration", "tomogram", "xray", "custom")
BACKGROUNDS = ("black", "white", "lightgrey", "darkgrey", "gradient", "tomogram", "custom", None)
OUTLINE_COLOURS = ("dark", "black", "shade", "glow", None)
# settings 3.14 doesn't have, with the value that draws as it does (their details, as the number of steps, count for
# nothing without these)
PLAIN = {"shading": "smooth", "highlight": "none", "palette": "own", "outline_outer": 1.0, "depth_tint": "none", "floor": False,
         "shadow_steps": 0, "light_from": "front", "slice_tone": "none", "grey_colours": False, "outline_small": False,
         "family_pull": 0.0, "band_hue": 0.0, "granulation": 0.0, "edge_pool": 0.0, "outline_wobble": 0.0, "paper": 0.0, "glow": 0.0}
STYLES = ("matcap",)  # a structure's own style that 3.14 doesn't have (its other styles are in "surface_styles")


def _dict(v):
    return v if isinstance(v, dict) else {}


def _movie(spec):
    return _dict(_dict(spec.get("look")).get("style35"))


def _parts(spec):
    return [p for p in spec.get("shots") or [] if isinstance(p, dict)]


def new_look(spec):
    L = _movie(spec)
    return (L.get("preset", "classic") not in LOOKS or L.get("outline_colour") not in OUTLINE_COLOURS
            or any(L.get(k, v) not in (v, None) for k, v in PLAIN.items())
            or any(_dict(p.get("look")).get("style") not in LOOKS + (None,) for p in _parts(spec)))


def new_background(spec):
    return _movie(spec).get("background") not in BACKGROUNDS


def new_style(spec):
    own = [_dict(c).get("style") for c in _dict(spec.get("classes")).values()]
    own += [s for p in _parts(spec) for s in _dict(_dict(p.get("look")).get("styles")).values()]
    return any(_dict(s).get("kind") in STYLES for s in own)


def moved_closeup(spec):
    from .storyboard import closeup_pan
    return any(p.get("type") == "focus" and closeup_pan(p) is not None for p in _parts(spec))


FEATURES = {"a_newer_look": ("a look that came after version 3.14", new_look),
            "a_newer_background": ("a background that came after version 3.14", new_background),
            "a_newer_structure_style": ("a structure's own shiny material", new_style),
            "a_close-up_moved_with_the_mouse": ("a close-up moved sideways with the mouse", moved_closeup)}
