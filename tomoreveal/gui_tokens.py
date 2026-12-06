"""The design's values in one place (3.7 phase 5): colours of the light and dark themes, corners, spacing, sizes and
durations, taken from DcShepherd's tokens.json (TomoReveal design, version 1). No Qt imports: the style
sheet, the palette and the painted widgets read their colours here, at paint time."""

COLOURS = {
  "light": {
    "primary": "#406280", "on-primary": "#f6f9ff", "primary-container": "#b8dbfe",
    "on-primary-container": "#2a4e6b", "secondary": "#516170", "on-secondary": "#f6f9ff",
    "secondary-container": "#d4e4f6", "on-secondary-container": "#445362", "tertiary": "#825528",
    "on-tertiary": "#fff7f4", "tertiary-container": "#fcc089", "on-tertiary-container": "#623b0f",
    "playhead": "#b76900", "error": "#a83836", "on-error": "#fff7f6",
    "error-container": "#fa746f", "on-error-container": "#6e0a12", "surface": "#f8f9fe",
    "surface-dim": "#d5dae3", "surface-bright": "#f8f9fe", "surface-container-lowest": "#ffffff",
    "surface-container-low": "#f1f4f9", "surface-container": "#eaeef5", "surface-container-high": "#e4e8f0",
    "surface-container-highest": "#dde3eb", "on-surface": "#2d3339", "on-surface-variant": "#5a6067",
    "outline": "#757b83", "outline-variant": "#adb2ba", "inverse-surface": "#0c0e11",
    "inverse-on-surface": "#9b9da1", "inverse-primary": "#b8dbfe", "scrim": "#000000",
    "stage": "#dfdfdf", "on-stage": "#474747", "part-slide": "#31628d",
    "on-part-slide": "#ffffff", "part-slide-container": "#cfe5ff", "on-part-slide-container": "#001d34",
    "part-overview": "#406743", "on-part-overview": "#ffffff", "part-overview-container": "#c1eec0",
    "on-part-overview-container": "#002108", "part-closeup": "#8b4b5b", "on-part-closeup": "#ffffff",
    "part-closeup-container": "#ffd9df", "on-part-closeup-container": "#390919", "part-path": "#7c5815",
    "on-part-path": "#ffffff", "part-path-container": "#ffdeae", "on-part-path-container": "#281900",
    "part-card": "#655688", "on-part-card": "#ffffff", "part-card-container": "#e9ddff",
    "on-part-card-container": "#201240", "primary-hover": "#4f6e8a", "primary-pressed": "#52718d",
    "primary-container-hover": "#add0f2", "primary-container-pressed": "#aacdef", "secondary-container-hover": "#c8d8ea",
    "secondary-container-pressed": "#c6d6e7", "surface-hover": "#e8e9ee", "surface-pressed": "#e4e5ea",
    "surface-container-hover": "#dbdfe6", "disabled-container": "#e4e5ea", "disabled-content": "#abaeb3",
  },
  "dark": {
    "primary": "#a7caec", "on-primary": "#1e435f", "primary-container": "#325673",
    "on-primary-container": "#cee6ff", "secondary": "#b8c8da", "on-secondary": "#334250",
    "secondary-container": "#2e3d4b", "on-secondary-container": "#b1c1d2", "tertiary": "#f6bb84",
    "on-tertiary": "#4b2800", "tertiary-container": "#663d12", "on-tertiary-container": "#ffdcbf",
    "playhead": "#ffa84f", "error": "#fa746f", "on-error": "#490006",
    "error-container": "#871f21", "on-error-container": "#ff9993", "surface": "#0c0e11",
    "surface-dim": "#0c0e11", "surface-bright": "#272d33", "surface-container-lowest": "#000000",
    "surface-container-low": "#101418", "surface-container": "#151a1f", "surface-container-high": "#1b2025",
    "surface-container-highest": "#20262d", "on-surface": "#e0e6ee", "on-surface-variant": "#a6acb4",
    "outline": "#70767d", "outline-variant": "#42494f", "inverse-surface": "#f8f9fe",
    "inverse-on-surface": "#535559", "inverse-primary": "#406280", "scrim": "#000000",
    "stage": "#111111", "on-stage": "#c6c6c6", "part-slide": "#9dcbfb",
    "on-part-slide": "#003355", "part-slide-container": "#124a73", "on-part-slide-container": "#cfe5ff",
    "part-overview": "#a5d2a6", "on-part-overview": "#103819", "part-overview-container": "#284f2e",
    "on-part-overview-container": "#c1eec0", "part-closeup": "#ffb1c2", "on-part-closeup": "#541e2d",
    "part-closeup-container": "#6f3443", "on-part-closeup-container": "#ffd9df", "part-path": "#efbf73",
    "on-part-path": "#432c00", "part-path-container": "#604100", "on-part-path-container": "#ffdeae",
    "part-card": "#cfbef6", "on-part-card": "#362857", "part-card-container": "#4d3f6f",
    "on-part-card-container": "#e9ddff", "primary-hover": "#9cbfe1", "primary-pressed": "#99bdde",
    "primary-container-hover": "#3e627e", "primary-container-pressed": "#426481", "secondary-container-hover": "#384856",
    "secondary-container-pressed": "#3b4a59", "surface-hover": "#1d1f23", "surface-pressed": "#212427",
    "surface-container-hover": "#252a30", "disabled-container": "#212427", "disabled-content": "#5d6065",
  },
}

CORNER = {'corner-none': 0, 'corner-xs': 4, 'corner-sm': 8, 'corner-md': 12, 'corner-lg': 16, 'corner-lg-inc': 20, 'corner-xl': 28, 'corner-xl-inc': 32, 'corner-xxl': 48, 'corner-full': 999}
SPACE = {'space-1': 4, 'space-2': 8, 'space-3': 12, 'space-4': 16, 'space-5': 20, 'space-6': 24, 'space-8': 32, 'space-10': 40, 'space-12': 48, 'space-16': 64}
SIZE = {'control-xs': 32, 'control-sm': 40, 'control-md': 56, 'row': 48, 'icon': 20, 'icon-lg': 24, 'appbar-height': 56, 'rail-width': 96, 'panel-width': 320, 'timeline-part': 40, 'min-target': 32}
DURATION = {'dur-fast-spatial': 350, 'dur-default-spatial': 500, 'dur-slow-spatial': 650, 'dur-fast-effects': 150, 'dur-default-effects': 200, 'dur-slow-effects': 300}


def colour(name, dark=False):
    """A colour token of the light or dark theme, as "#rrggbb"."""
    return COLOURS["dark" if dark else "light"][name]


def theme(dark=False):
    """Every colour of one theme: {token name: "#rrggbb"}."""
    return COLOURS["dark" if dark else "light"]
