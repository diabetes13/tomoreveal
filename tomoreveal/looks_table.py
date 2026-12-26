"""The looks and the choices of the Look step (no Qt, no code): what each look sets (LOOK_PRESETS), what a setting is when
nothing is said (STYLE35_DEFAULTS: each default draws as before the setting existed), and the lists the window offers.
How the settings are read and used: look.py."""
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
