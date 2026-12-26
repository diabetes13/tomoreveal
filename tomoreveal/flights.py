"""How long the automatic camera flights between parts take (moved out of storyboard.py; no Qt)."""
import math

import numpy as np

from .parts import OTHER_TRANSITION

FLIGHT_PER_DEGREE = 0.7 / 90  # 3.6 auto_flight: seconds added per degree the camera turns (90° -> about 1.2 s)
FLIGHT_MAX = 2.0


def auto_flight_seconds(a, b):
    """Seconds of the automatic flight between two poses (3.6): longer when the camera turns more."""
    d_az = abs(((b["az"] - a["az"] + 180.0) % 360.0) - 180.0); d_t = abs(b["tilt"] - a["tilt"])
    return min(FLIGHT_MAX, OTHER_TRANSITION + FLIGHT_PER_DEGREE * math.hypot(d_az, d_t))


CALM_DEG_PER_S = 40.0  # 3.6 path flights: with the gentle ease (peak 1.5 x the mean) this keeps a turn under 2° per frame
CALM_MAX = 4.0


def calm_flight_seconds(fr, a, b, diag):
    """Seconds of the automatic flight into or out of a camera path (3.6, R9): long enough that the view turns less
    than 2° per frame at 30 fps and the camera does not dash across the volume (at most CALM_MAX)."""
    from .camera import pose_camera
    pa, fa, _, _, _ = pose_camera(fr, a); pb, fb, _, _, _ = pose_camera(fr, b)
    da, db = fa - pa, fb - pb
    cosang = float(da @ db) / max(1e-9, float(np.linalg.norm(da) * np.linalg.norm(db)))
    deg = math.degrees(math.acos(min(1.0, max(-1.0, cosang))))
    move = float(np.linalg.norm(pb - pa)) / max(1e-6, diag)
    return min(CALM_MAX, OTHER_TRANSITION + max(deg / CALM_DEG_PER_S, 1.5 * move))
