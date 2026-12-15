"""2026-12-15 (handoff/model-closeup-plan.md step 5): a model placed in Å and the scale bar agree on screen. The model
is placed with the voxel size as shown (Å per voxel), the bar uses the same voxel size, so a model 8.85 nm long is
8.85 nm by the bar: at full size, at half size (Open smaller), and with a voxel size typed in the Data step."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import models as M, overlays as ov
from tomoreveal import storyboard as sb
from test_models import pdb  # noqa: F401 (fixture)

pytest.importorskip("gemmi")

SIZE = (960, 540)
BAR_NM = 20.0                     # a fixed bar length, much wider than its label, so the recorded box is the bar
ALONG_X = [np.sqrt(0.5), 0.0, np.sqrt(0.5), 0.0]   # a quarter turn about y: the model's Z (its helices) along grid X


def _spec(ds, ortho, typed_nm=None, binned=1):
    spec = tr.default_spec(ds)
    spec["view"] = {"tilt": 0, "az": 0, "zoom": 6.0}          # from the top, close: grid X and Y lie in the picture
    spec["style"]["ortho"] = ortho
    spec["overlays"] = ov.overlay_settings(spec)
    spec["overlays"]["scale_bar"].update(show=True, length_nm=BAR_NM)
    if typed_nm:
        spec.setdefault("data", {})["voxel_size_nm"] = typed_nm
    if binned != 1:
        spec["bin"] = binned
    spec["shots"] = [sb.new_part("hold", seconds=1.0)]
    return spec


def _place(st, spec, pdb):
    """Places the model as the window does: at the middle of the grid, with the voxel size as shown."""
    ds = st.ds; vox = ov.voxel_size(spec, ds)
    nz, ny, nx = ds.shape
    m = M.new_model(pdb); m["marker"] = "none"
    m["place"] = {"centre": [nx / 2.0, ny / 2.0, nz / 2.0], "rot": list(ALONG_X)}
    st.set_models([m], vox, log=lambda *a: None, make_renderer=False); st.ensure_renderer()
    k = next(k for k in st.ds.classes if st.ds.classes[k]["kind"] == "model")
    return m, k, vox


def _draw(st, spec):
    plan = sb.build_plan(copy.deepcopy(spec), st.ds)
    f = plan.frames[len(plan.frames) // 2]
    st.ren.draw(f, spec, SIZE)
    return f


def _bar_px_per_nm(st):
    x0, _, x1, _ = st.ren.last_rects["scale_bar"]["box"]
    assert st.ren.last_rects["scale_bar"]["shown"] and x1 - x0 > 100   # the bar, not its label
    return (x1 - x0) / BAR_NM


def _screen_px(st, a, b):
    (ax, ay), fa = st.ren.project(a); (bx, by), fb = st.ren.project(b)
    assert fa and fb
    return float(np.hypot((bx - ax) * SIZE[0], (by - ay) * SIZE[1]))


def _model_nm_on_screen(st, k):
    """The model's length along grid X, measured on the picture and read with the scale bar (nm)."""
    P = np.asarray(st.ds.meshes[k].points, float); mid = P.mean(0)
    a = np.array([P[:, 0].min(), mid[1], mid[2]]); b = np.array([P[:, 0].max(), mid[1], mid[2]])
    return _screen_px(st, a, b) / _bar_px_per_nm(st)


def _model_nm_in_file(pdb):
    """The drawn model's length along its own Z, from the file (Å -> nm)."""
    mf = M.read(pdb); P = np.asarray(M.drawn(mf, M.new_model(pdb)["look"]).points, float)
    return (P[:, 2].max() - P[:, 2].min()) / 10.0


@pytest.fixture
def demo_studio(demo, needs_3d):
    st = tr.Studio(headless=True)
    st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return st


@pytest.mark.parametrize("ortho", [True, False])
def test_a_model_is_as_long_by_the_bar_as_in_its_file(demo_studio, pdb, ortho):
    st = demo_studio; spec = _spec(st.ds, ortho)
    _, k, vox = _place(st, spec, pdb)
    _draw(st, spec)
    want = _model_nm_in_file(pdb)
    assert want == pytest.approx(9.3, abs=1.5)                   # helices of 60 residues, 1.5 Å each, plus the surface
    # the surface in the grid is the file's length divided by the voxel size
    P = np.asarray(st.ds.meshes[k].points, float)
    assert (P[:, 0].max() - P[:, 0].min()) * vox / 10.0 == pytest.approx(want, rel=0.01)
    if ortho:  # an orthographic picture: every depth has the same scale
        assert _model_nm_on_screen(st, k) == pytest.approx(want, rel=0.02)
    # at the focal point (the bar's reference in a perspective picture): 10 nm across the middle of the view
    _, foc, right, _, _ = st.ren.camera_frame()
    half = 5.0 * 10.0 / vox * np.asarray(right, float) / np.linalg.norm(right)
    assert _screen_px(st, foc - half, foc + half) / _bar_px_per_nm(st) == pytest.approx(10.0, rel=0.02)


def test_half_size_and_a_typed_voxel_size_keep_the_model_and_the_bar_together(demo_studio, pdb):
    st = demo_studio; want = _model_nm_in_file(pdb)
    full = _spec(st.ds, True)
    _, k, vox1 = _place(st, full, pdb); _draw(st, full)
    at_full = _model_nm_on_screen(st, k)
    # Open smaller (half size): the model has half as many voxels, the bar twice the Å per voxel, the same nm
    st.set_bin(2, log=lambda *a: None, make_renderer=False)
    half = _spec(st.ds, True)
    _, k, vox2 = _place(st, half, pdb); _draw(st, half)
    assert vox2 == pytest.approx(2 * vox1)
    assert _model_nm_on_screen(st, k) == pytest.approx(at_full, rel=0.03) == pytest.approx(want, rel=0.03)
    # a voxel size typed in the Data step (one voxel of the tomogram at full size, here 0.8 nm), shown at half size
    typed = _spec(st.ds, True, typed_nm=0.8, binned=2)
    _, k, vox3 = _place(st, typed, pdb); _draw(st, typed)
    assert vox3 == pytest.approx(16.0)
    assert _model_nm_on_screen(st, k) == pytest.approx(want, rel=0.03)
