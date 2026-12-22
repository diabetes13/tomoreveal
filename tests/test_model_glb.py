"""2026-12-15 (handoff/model-closeup-plan.md step 4): a scene saved from ChimeraX as .glb: read in Å, split into pieces
by colour, drawn in the file's colours, highlighted and named like chains, a lighter copy away from the close-up, and
put in the place of the PDB it shows with a size check."""
import copy
import json
import struct

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import models as M, model_detail as D, storyboard as sb
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixtures)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)

pytest.importorskip("gemmi")


def _ball(centre, r, n=12):
    import pyvista as pv
    s = pv.Sphere(radius=r, center=centre, theta_resolution=n, phi_resolution=n).triangulate()
    return np.asarray(s.points, np.float32), s.faces.reshape(-1, 4)[:, 1:].astype(np.uint32)


def write_glb(path, pieces):
    """A binary glTF file with one mesh: pieces = [(points (n, 3) Å, triangles (m, 3), (r, g, b) 0..255)], each
    piece's vertices in its own colour (as ChimeraX writes COLOR_0: linear light, so the sRGB colour given here is
    turned into linear first)."""
    P, F, C, base = [], [], [], 0
    for pts, tri, rgb in pieces:
        c = np.asarray(rgb, float) / 255.0; lin = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
        c8 = np.clip(np.rint(lin * 255), 0, 255).astype(np.uint8)
        P.append(pts); F.append(tri + base); C.append(np.tile(np.r_[c8, 255].astype(np.uint8), (len(pts), 1))); base += len(pts)
    P = np.concatenate(P).astype(np.float32); F = np.concatenate(F).astype(np.uint32).ravel(); C = np.concatenate(C)
    blobs = [P.tobytes(), C.tobytes(), F.tobytes()]; offs, binary = [], b""
    for bl in blobs:
        offs.append(len(binary)); binary += bl + b"\0" * (-len(bl) % 4)
    js = {"asset": {"version": "2.0", "generator": "test"}, "scene": 0, "scenes": [{"nodes": [0]}],
          "nodes": [{"mesh": 0, "name": "model"}],
          "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "COLOR_0": 1}, "indices": 2, "mode": 4}]}],
          "buffers": [{"byteLength": len(binary)}],
          "bufferViews": [{"buffer": 0, "byteOffset": offs[0], "byteLength": len(blobs[0]), "target": 34962},
                          {"buffer": 0, "byteOffset": offs[1], "byteLength": len(blobs[1]), "target": 34962},
                          {"buffer": 0, "byteOffset": offs[2], "byteLength": len(blobs[2]), "target": 34963}],
          "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(P), "type": "VEC3",
                         "min": P.min(0).tolist(), "max": P.max(0).tolist()},
                        {"bufferView": 1, "componentType": 5121, "normalized": True, "count": len(C), "type": "VEC4"},
                        {"bufferView": 2, "componentType": 5125, "count": len(F), "type": "SCALAR"}]}
    j = json.dumps(js).encode(); j += b" " * (-len(j) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(j) + 8 + len(binary)))
        f.write(struct.pack("<II", len(j), 0x4E4F534A)); f.write(j)
        f.write(struct.pack("<II", len(binary), 0x004E4942)); f.write(binary)
    return path


def _near(a, b, tol=6):
    return max(abs(int(a[i:i + 2], 16) - int(b[i:i + 2], 16)) for i in (1, 3, 5)) <= tol


def test_material_colours_nodes_and_a_gltf_with_its_bin(tmp_path):
    """ChimeraX writes a map's surface with a material colour (linear) under a node named after the map, placed by
    the node's matrix; a .gltf keeps its data in a .bin file next to it."""
    pts, tri = _ball((0, 0, 0), 10)
    P = pts.astype(np.float32); F = tri.astype(np.uint32).ravel(); binary = P.tobytes() + F.tobytes()
    js = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
          "nodes": [{"name": "region_7.mrc", "children": [1], "matrix": [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 100, 1]},
                    {"name": "surface", "mesh": 0}],
          "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]}],
          "materials": [{"pbrMetallicRoughness": {"baseColorFactor": [0.7913, 0.6038, 0.4508, 1.0]}}],
          "buffers": [{"byteLength": len(binary), "uri": "scene.bin"}],
          "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(P.tobytes())},
                          {"buffer": 0, "byteOffset": len(P.tobytes()), "byteLength": len(F.tobytes())}],
          "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(P), "type": "VEC3"},
                        {"bufferView": 1, "componentType": 5125, "count": len(F), "type": "SCALAR"}]}
    (tmp_path / "scene.bin").write_bytes(binary); (tmp_path / "scene.gltf").write_text(json.dumps(js))
    mf = M.read(str(tmp_path / "scene.gltf"))
    assert mf.pieces[0]["name"] == "region 7" and mf.pieces[0]["file_name"] == "region_7.mrc" and _near(mf.pieces[0]["colour"], "#e6ccb3", 2)
    assert np.asarray(mf.mesh.points)[:, 2].mean() == pytest.approx(100, abs=0.5)  # (moved by the node's matrix)


@pytest.fixture
def glb(tmp_path):
    """Three balls along Z (88.5 Å from end to end, like the made-up helices), two of them the same colour."""
    a, b, c = _ball((0, 0, 0), 20), _ball((0, 0, 25), 20), _ball((10, 0, 48.5), 20)
    return write_glb(str(tmp_path / "scene.glb"), [(a[0], a[1], (230, 120, 60)), (b[0], b[1], (60, 160, 230)),
                                                  (c[0], c[1], (230, 120, 60))])


def test_reading_a_glb(glb):
    mf = M.read(glb)
    assert mf.kind == "mesh" and mf.chains == ["1", "2"] and "2 pieces" in mf.summary()
    got = {p["colour"] for p in mf.pieces}
    assert len(got) == 2 and all(_near(c, w) for c, w in zip(sorted(got), ("#3ca0e6", "#e6783c")))  # (back to sRGB)
    assert all(p["name"] == "model" or p["name"].startswith("model (") for p in mf.pieces)
    b = np.array(mf.mesh.bounds).reshape(3, 2); assert b[2, 1] - b[2, 0] == pytest.approx(88.5, abs=0.5)  # (Å as saved)
    assert M.new_model(glb)["look"]["colour"] == "file" and M.kind_of("x.GLB") == "mesh"
    assert "*.glb" in M.DIALOG_FILTER


def test_colours_pieces_and_the_legend(glb):
    mf = M.read(glb); far = M.drawn(mf, {})
    m = M.placed(far, mf, {}, 10.0, look={"colour": "file"})
    cols = np.unique(m.point_data["model_rgb"], axis=0)
    assert len(cols) == 2 and np.abs(cols.astype(int) - np.array([[60, 160, 230], [230, 120, 60]])).max() <= 6
    assert "model_rgb" not in M.placed(far, mf, {}, 10.0, look={"colour": "one"}).point_data
    hid = M.placed(far, mf, {}, 10.0, look={"colour": "file", "chains": ["2"], "others": "hide"})
    assert set(np.unique(hid.point_data["chain"])) == {1} and hid.n_points < m.n_points
    grey = M.placed(far, mf, {}, 10.0, look={"chains": ["2"]}); assert "model_dim" in grey.point_data
    rows = M.legend_rows(mf, {"colour": "file", "chain_names": {"2": "the hook"}})
    assert [r[0] for r in rows] == ["model (1)", "the hook"] and _near(rows[0][1], "#e6783c")


def test_a_lighter_copy_away_from_the_close_up(glb, monkeypatch):
    mf = M.read(glb); n = mf.mesh.n_cells
    monkeypatch.setattr(M, "FAR_TRIANGLES", n // 3); monkeypatch.setattr(M, "FIELD_TRIANGLES", n // 6)
    mf.__dict__.pop("_lighter", None)
    far = M.drawn(mf, {})
    assert far.n_cells < n * 0.5 and set(np.unique(far.point_data["chain"])) == {0, 1}
    assert D.close_of({"close": "full"}, "mesh")[0] == "full" and D.close_of({"close": "cartoon"}, "mesh")[0] == "same"
    assert D.close_mesh(mf, "full").n_cells == n


def test_in_the_place_of_its_pdb_with_a_size_check(glb, pdb, tmp_path):
    a, b = M.read(glb), M.read(pdb)
    assert "the same size" in M.size_note(a, b)
    big = write_glb(str(tmp_path / "big.glb"), [(_ball((0, 0, 0), 6)[0] * 3, _ball((0, 0, 0), 6)[1], (200, 200, 200)),
                                                (_ball((0, 0, 0), 6)[0] * 3 + [0, 0, 240], _ball((0, 0, 0), 6)[1], (90, 90, 90))])
    assert "they differ" in M.size_note(M.read(big), b)
    p, g = M.new_model(pdb), M.new_model(glb)
    g["follow"] = p["id"]
    assert M.leader_of([p, g], g) is p and M.leader_of([p, g], p) is None
    p["follow"] = g["id"]; assert M.leader_of([p, g], g) is None  # (a model that follows another can't be followed)


def test_a_glb_follows_the_pdb_in_the_studio(studio_with_model, glb):
    st, p = studio_with_model; ds = st.ds
    g = M.new_model(glb); g["follow"] = p["id"]
    st.set_models([p, g], ds.vox, log=lambda *a: None)
    kp, kg = st.ds.id_of(M.key_of(p)), st.ds.id_of(M.key_of(g))
    assert kp is not None and kg is not None and not st.model_notes
    cp = np.asarray(st.ds.meshes[kp].points).mean(0); cg = np.asarray(st.ds.meshes[kg].points).mean(0)
    assert np.linalg.norm(cp - cg) < 3.0  # (voxels: both on the PDB's place, lined up by their middles)
    assert st.ds.model_info[kg][0]["place"] == p["place"]


def test_the_glb_rows_in_the_window(window, pdb, glb, monkeypatch):
    app, win, errs = window
    from PySide6 import QtCore
    from tomoreveal import gui_models as gm

    def wait():
        if win.worker is not None and win.worker.isRunning():
            loop = QtCore.QEventLoop(); win.worker.finished.connect(loop.quit); loop.exec()
        pump(app, 30)
    win.show_step(win.STEP_MOVIE); pump(app)
    for path in (pdb, glb):
        monkeypatch.setattr(gm, "ask_file", lambda w, path=path: path)
        win.models_box.add_btn.click(); wait()
        if win.clicks.mode is not None:
            win.clicks.end()
    p, g = M.models_of(win.spec)
    win.show_step(win.STEP_STRUCTURES); win.select_structure(M.key_of(g)); pump(app)
    assert win._chain_table.rowCount() == 2 and win._chain_table.horizontalHeaderItem(0).text() == "Piece"
    assert win._legend_chains.isEnabled()
    cb = win._follow_cb; assert cb.toolTip(); j = cb.findData(p["id"])
    cb.setCurrentIndex(j); cb.activated.emit(j); wait()
    assert M.find(win.spec, g["id"])["follow"] == p["id"]
    win.select_structure(M.key_of(g)); pump(app)
    assert "the same size" in win._follow_note.text()
    page = win.inspector.pages["structure"]["page"]
    from PySide6 import QtWidgets as QtW
    assert not any(isinstance(w, QtW.QPushButton) and w.text() == "Fit into an object…" and w.isVisibleTo(page)
                   for w in page.findChildren(QtW.QPushButton))  # (it follows the PDB: no place of its own)
    assert page.minimumSizeHint().width() <= 360
    win.editor.undo(); wait()
    assert "follow" not in M.find(win.spec, g["id"])
    assert not errs, errs


def test_short_names_and_what_is_found(glb, monkeypatch):
    assert M.piece_names(["lowpass_25_open_region_upper_arch_resampled13.mrc", "lowpass_25_open_region__OM_resampled12.mrc",
                          "lowpass_25_open_region__OMCC11.mrc"]) == ["upper arch", "OM", "OMCC11"]
    assert M.piece_names(["3D_model_T.pdb"]) == ["3D model T"]
    mf = M.read(glb); notes = M.glb_notes(mf, "scene")
    assert notes[0][0] == "ok" and notes[0][1].startswith("2 pieces from 1 ChimeraX model (model)") and len(notes) == 1
    monkeypatch.setattr(M, "HEAVY_ATOMS", 10); mf.drawings = {"atoms"}
    warn = M.glb_notes(mf, "scene")[1]
    assert warn[0] == "warn" and "every atom as a ball" in warn[1] and warn[2] == "hide atoms; cartoon; save ~/Desktop/scene.glb center false"
    one = M.read(write_glb(str(__import__("pathlib").Path(glb).with_name("grey.glb")), [(*_ball((0, 0, 0), 20), (200, 200, 200))]))
    assert any("one colour" in t for _k, t, _c in M.glb_notes(one))


def test_the_chimerax_card(window, glb, monkeypatch):
    app, win, errs = window
    from PySide6 import QtCore, QtWidgets
    from tomoreveal import gui_models as gm
    monkeypatch.setattr(gm, "ask_file", lambda w: glb)
    monkeypatch.setattr(gm.ChimeraXGuide, "exec", lambda self: self.show())  # (no modal loop in a test)

    def wait():
        if win.worker is not None and win.worker.isRunning():
            loop = QtCore.QEventLoop(); win.worker.finished.connect(loop.quit); loop.exec()
        pump(app, 30)
    win.show_step(win.STEP_MOVIE); pump(app)
    assert win.models_box.cx_btn.toolTip()
    win.models_box.cx_btn.click(); pump(app); dlg = win._cx_guide
    assert dlg.cmds[0].text() == "save ~/Desktop/my_model.glb center false"
    dlg.name.setText("SU open.glb"); assert dlg.cmds[1].text() == "hide atoms; cartoon; save ~/Desktop/SUopen.glb center false"
    assert all(b.toolTip() for b in dlg.copies) and all(e.toolTip() for e in dlg.cmds)
    dlg.copies[0].click(); assert QtWidgets.QApplication.clipboard().text() == dlg.cmds[0].text()
    dlg.choose.click(); wait()
    if win.clicks.mode is not None:
        win.clicks.end()
    m = M.models_of(win.spec)[0]; assert m["path"] == glb and not dlg.isVisible()
    win.show_step(win.STEP_STRUCTURES); win.select_structure(M.key_of(m)); pump(app)
    assert win._glb_notes and win._glb_notes[0].startswith("2 pieces from 1 ChimeraX model")
    assert win.inspector.pages["structure"]["page"].minimumSizeHint().width() <= 360
    assert not errs, errs


def test_the_whole_mesh_only_in_still_pictures(studio_with_model, glb, monkeypatch):
    """2026-12-20 (the user's window lagged with a 13.7 M triangle .glb): while the user moves something (rough
    pictures) a mesh model is drawn from its light copy; the whole mesh comes back in the still picture."""
    st, p = studio_with_model; ds = st.ds
    monkeypatch.setattr(M, "FAR_TRIANGLES", M.read(glb).mesh.n_cells // 3)
    M.read(glb).__dict__.pop("_lighter", None)
    g = M.new_model(glb); g["look"] = dict(g.get("look") or {}, close="full", close_at=0.02)
    g["place"] = dict(p["place"])
    st.set_models([g], ds.vox, log=lambda *a: None)
    spec = tr.default_spec(st.ds); spec["models"] = [g]; key = M.key_of(g); k = st.ds.id_of(key)
    part = sb.new_part("focus", seconds=2.0); part["target"] = {"items": [{"structure": key, "component": 1}]}
    spec["shots"] = [part]
    f = [x for x in sb.build_plan(copy.deepcopy(spec), st.ds).frames if x.get("phase") == "main"][-1]
    ren = st.ren; full = D.close_mesh(M.read(glb), "full").n_cells

    def cells():
        return ren.actors[k].GetMapper().GetInput().GetNumberOfCells()
    ren.draw(f, spec, (320, 180), preview=True)
    assert cells() >= full * 0.9  # (still: the whole mesh)
    ren.rough = "same"
    ren.draw(f, spec, (320, 180), preview=True)
    assert cells() < full * 0.6  # (moving: the light copy)
    ren.rough = None
    ren.draw(f, spec, (320, 180), preview=True)
    assert cells() >= full * 0.9
