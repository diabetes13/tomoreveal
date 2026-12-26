"""The design's values in one place (3.7 phase 5): colours of the light and dark themes, corners, spacing, sizes and
durations, taken from DcShepherd's tokens.json (TomoReveal design, version 1). 2026-12-26: the greys are
neutral and the one accent is amber (nothing beside the picture tints the structures' colours). No Qt imports: the style
sheet, the palette and the painted widgets read their colours here, at paint time."""

COLOURS = {
  "light": {
    "primary": "#1d1d1d", "on-primary": "#fafafa", "primary-container": "#f0f0f0",
    "on-primary-container": "#1d1d1d", "secondary": "#4a4a4a", "on-secondary": "#fafafa",
    "secondary-container": "#e2e2e2", "on-secondary-container": "#1d1d1d", "tertiary": "#8a5a00",
    "on-tertiary": "#ffffff", "tertiary-container": "#ffd37a", "on-tertiary-container": "#332200",
    "playhead": "#b76900", "error": "#a83836", "on-error": "#fff7f6",
    "error-container": "#fa746f", "on-error-container": "#6e0a12", "surface": "#fcfcfc",
    "surface-dim": "#dadada", "surface-bright": "#fcfcfc", "surface-container-lowest": "#ffffff",
    "surface-container-low": "#f6f6f6", "surface-container": "#f0f0f0", "surface-container-high": "#e9e9e9",
    "surface-container-highest": "#e2e2e2", "on-surface": "#1d1d1d", "on-surface-variant": "#5a5a5a",
    "outline": "#868686", "outline-variant": "#d3d3d3", "inverse-surface": "#1d1d1d",
    "inverse-on-surface": "#a6a6a6", "inverse-primary": "#ffc65c", "scrim": "#000000",
    "stage": "#dcdcdc", "on-stage": "#474747", "part-slide": "#31628d",
    "on-part-slide": "#ffffff", "part-slide-container": "#cfe5ff", "on-part-slide-container": "#001d34",
    "part-overview": "#406743", "on-part-overview": "#ffffff", "part-overview-container": "#c1eec0",
    "on-part-overview-container": "#002108", "part-closeup": "#8b4b5b", "on-part-closeup": "#ffffff",
    "part-closeup-container": "#ffd9df", "on-part-closeup-container": "#390919", "part-path": "#7c5815",
    "on-part-path": "#ffffff", "part-path-container": "#ffdeae", "on-part-path-container": "#281900",
    "part-card": "#655688", "on-part-card": "#ffffff", "part-card-container": "#e9ddff",
    "on-part-card-container": "#201240", "primary-hover": "#363636", "primary-pressed": "#444444",
    "primary-container-hover": "#e8e8e8", "primary-container-pressed": "#e0e0e0", "secondary-container-hover": "#d8d8d8",
    "secondary-container-pressed": "#d0d0d0", "surface-hover": "#efefef", "surface-pressed": "#e6e6e6",
    "surface-container-hover": "#e8e8e8", "disabled-container": "#ebebeb", "disabled-content": "#a9a9a9",
  },
  "dark": {
    "primary": "#ececec", "on-primary": "#161616", "primary-container": "#2a2a2a",
    "on-primary-container": "#ececec", "secondary": "#c4c4c4", "on-secondary": "#2a2a2a",
    "secondary-container": "#3a3a3a", "on-secondary-container": "#f0f0f0", "tertiary": "#ffc65c",
    "on-tertiary": "#332200", "tertiary-container": "#5c4100", "on-tertiary-container": "#ffe2a8",
    "playhead": "#ffa84f", "error": "#fa746f", "on-error": "#490006",
    "error-container": "#871f21", "on-error-container": "#ff9993", "surface": "#1c1c1c",
    "surface-dim": "#121212", "surface-bright": "#333333", "surface-container-lowest": "#000000",
    "surface-container-low": "#242424", "surface-container": "#121212", "surface-container-high": "#2c2c2c",
    "surface-container-highest": "#343434", "on-surface": "#ececec", "on-surface-variant": "#a8a8a8",
    "outline": "#7a7a7a", "outline-variant": "#3d3d3d", "inverse-surface": "#f4f4f4",
    "inverse-on-surface": "#5a5a5a", "inverse-primary": "#7a4f00", "scrim": "#000000",
    "stage": "#0c0c0c", "on-stage": "#c6c6c6", "part-slide": "#9dcbfb",
    "on-part-slide": "#003355", "part-slide-container": "#124a73", "on-part-slide-container": "#cfe5ff",
    "part-overview": "#a5d2a6", "on-part-overview": "#103819", "part-overview-container": "#284f2e",
    "on-part-overview-container": "#c1eec0", "part-closeup": "#ffb1c2", "on-part-closeup": "#541e2d",
    "part-closeup-container": "#6f3443", "on-part-closeup-container": "#ffd9df", "part-path": "#efbf73",
    "on-part-path": "#432c00", "part-path-container": "#604100", "on-part-path-container": "#ffdeae",
    "part-card": "#cfbef6", "on-part-card": "#362857", "part-card-container": "#4d3f6f",
    "on-part-card-container": "#e9ddff", "primary-hover": "#d8d8d8", "primary-pressed": "#c8c8c8",
    "primary-container-hover": "#333333", "primary-container-pressed": "#3a3a3a", "secondary-container-hover": "#454545",
    "secondary-container-pressed": "#4e4e4e", "surface-hover": "#2a2a2a", "surface-pressed": "#333333",
    "surface-container-hover": "#2e2e2e", "disabled-container": "#282828", "disabled-content": "#666666",
  },
}

CORNER = {'corner-none': 0, 'corner-xs': 4, 'corner-sm': 8, 'corner-md': 12, 'corner-lg': 16, 'corner-lg-inc': 20, 'corner-xl': 28, 'corner-xl-inc': 32, 'corner-xxl': 48, 'corner-full': 999}
DURATION = {'dur-fast-spatial': 350, 'dur-default-spatial': 500, 'dur-slow-spatial': 650, 'dur-fast-effects': 150, 'dur-default-effects': 200, 'dur-slow-effects': 300}


def colour(name, dark=False):
    """A colour token of the light or dark theme, as "#rrggbb"."""
    return COLOURS["dark" if dark else "light"][name]


def theme(dark=False):
    """Every colour of one theme: {token name: "#rrggbb"}."""
    return COLOURS["dark" if dark else "light"]
