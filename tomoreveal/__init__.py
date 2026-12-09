"""TomoReveal: slice-sweep and segmentation-reveal movies for cryo-ET tomograms.

The names below are loaded when first used (PEP 562), so a helper process that needs one module (flat sheets) does
not load VTK, the renderer and the rest of the app."""
import importlib

from .common import __version__, UserError, VIEWS

_WHERE = {"OrsSession": "dragonfly", "Dataset": "volumes", "load_volume": "volumes", "write_mrc": "volumes",
          "apply_match": "matching", "match_volume": "matching", "build_timeline": "storyboard", "clip_box": "storyboard",
          "default_spec": "storyboard", "focus_shot": "storyboard", "merge_settings": "storyboard",
          "movie_frames": "movie", "render_movie": "movie", "Renderer": "render", "make_demo": "demo", "Studio": "studio"}

__all__ = ["__version__", "UserError", "VIEWS", "OrsSession", "Dataset", "load_volume", "write_mrc", "apply_match", "match_volume",
           "build_timeline", "clip_box", "default_spec", "focus_shot", "merge_settings", "Renderer", "movie_frames", "render_movie", "make_demo", "Studio"]


def __getattr__(name):
    if name in _WHERE:
        value = getattr(importlib.import_module("." + _WHERE[name], __name__), name)
    else:
        try:  # tomoreveal.<module> without importing it first, as before
            value = importlib.import_module("." + name, __name__)
        except ModuleNotFoundError:
            raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None
    globals()[name] = value
    return value
