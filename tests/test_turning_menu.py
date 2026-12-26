"""Fix set 5, batch 5: View ▸ Turning and Turn around are off while a movie is made (they changed the settings)."""
import copy

from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def test_turning_is_off_while_a_movie_is_made(window):
    app, win, errs = window; acts = [*win.turn_acts.values(), *win.pivot_acts.values(), win.straighten_act]
    win.sync_turning(); assert all(a.isEnabled() for a in acts)
    win.gen = object()
    try:
        win.sync_turning(); assert not any(a.isEnabled() for a in acts)
        h = win.editor.history.pos; was = copy.deepcopy(win.spec)
        for key in ("upright", "free", "upright"):
            win.set_turning(key)
        win.set_pivot_choice("picture"); assert win.editor.history.pos == h and win.spec == was
    finally:
        win.gen = None
    win.sync_turning(); assert all(a.isEnabled() for a in acts)
    win.set_pivot_choice("picture"); assert win.spec["pivot_mode"] == "picture" and not errs, errs
