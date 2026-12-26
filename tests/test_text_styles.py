"""PLAN-3.7 Phase 13 (R12, R13): filled shapes, new arrows and arrowheads, and text with a chosen font and styled words
(bold, italic, superscript, subscript) in text boxes, arrow labels, captions, the title, cards and the legend."""
import copy
import json
import os

import numpy as np
import pytest
from PIL import Image

import tomoreveal as tr
from tomoreveal import annotations as an
from tomoreveal import fonts, textruns
from tomoreveal import overlays as ov
from tomoreveal import project as pj
from tomoreveal import storyboard as sb
from test_tidy_panels import pump, window  # noqa: F401 (fixture)

ITALIC = [{"text": "Cell wall of "}, {"text": "Selenomonas sputigena", "i": True}]


def _frame(spec, ds):
    p = sb.new_part("overview", motion="none", seconds=1.0); spec["shots"] = [p]
    return sb.build_plan(copy.deepcopy(spec), ds).frames[25]


def _keys(ds):
    return {c["name"]: c["key"] for c in ds.classes.values()}


# ---- styled pieces

def test_pieces_need_to_spell_the_text():
    t = "Cell wall of Selenomonas sputigena"
    assert textruns.pieces(t, ITALIC)[1] == dict(text="Selenomonas sputigena", b=False, i=True, sup=False, sub=False)
    assert textruns.pieces(t + "!", ITALIC) == [dict(text=t + "!", b=False, i=False, sup=False, sub=False)]  # changed elsewhere
    assert textruns.pieces("", None) == [] and textruns.pieces("a", "junk")[0]["text"] == "a"
    assert textruns.clean([{"text": "a"}, {"text": "b", "i": False}, {"text": ""}, {"text": "c", "i": True}]) == \
        [{"text": "ab"}, {"text": "c", "i": True}]
    assert textruns.styled(ITALIC) and not textruns.styled([{"text": "x"}]) and not textruns.styled(None)


def test_a_block_lays_out_lines_superscripts_and_spacing():
    plain = textruns.Block("nm2", None, None, 20)
    sup = textruns.Block("nm2", [{"text": "nm"}, {"text": "2", "sup": True}], None, 20)
    assert sup.width < plain.width  # the 2 is smaller
    two = textruns.Block("one\ntwo", None, None, 20)
    assert two.height > 1.8 * plain.height
    assert textruns.Block("abc", None, None, 20, letter=0.3).width > textruns.Block("abc", None, None, 20).width
    img = Image.new("RGBA", (200, 80), (0, 0, 0, 0))
    textruns.Block("Selenomonas", [{"text": "Selenomonas", "i": True}], None, 20, underline=True).draw(img, 4, 4, (255, 255, 255, 255))
    assert np.asarray(img)[..., 3].sum() > 0


# ---- fonts

def test_fonts_are_grouped_by_family_and_collections_list_every_face(tmp_path):
    from PIL import ImageFont
    assert fonts._kind("Bold Italic") == ("bolditalic", 0) and fonts._kind("Black")[0] == "bold"
    assert fonts._kind("Regular")[1] < fonts._kind("Medium")[1] < fonts._kind("Light")[1]
    t = fonts.table()
    ttc = next((f[0] for fam in t.values() for f in fam.values() if f and f[0].lower().endswith(".ttc")), None)
    if ttc is not None:  # a .ttc collection: every face, by index
        faces = fonts.faces_of(ttc)
        assert len(faces) >= 2 and [i for _f, _s, i in faces] == list(range(len(faces)))
        assert ImageFont.truetype(ttc, 10, index=faces[-1][2]).getname()[0] == faces[-1][0]
    assert fonts.common()[0] == "DejaVu Sans" and set(fonts.common()[1:]) <= set(t)


def test_a_missing_font_falls_back_and_is_named(monkeypatch):
    monkeypatch.setattr(fonts, "_MISSING", set())
    f, slant = fonts.face("No Such Font Anywhere", 20)
    ref, _ = fonts.face(None, 20)
    assert f.getname() == ref.getname() and not slant
    assert fonts.missing() == ["No Such Font Anywhere"]
    assert fonts.face(None, 20, italic=True)[0].getname()[1].lower() in ("oblique", "italic") or fonts.face(None, 20, italic=True)[1]


def test_the_font_table_is_kept_in_tomoreveals_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path))
    d = tmp_path / "fonts"; d.mkdir()
    import shutil
    src = fonts.table()["DejaVu Sans"]["regular"][0] if "DejaVu Sans" in fonts.table() else None
    if src is None:
        pytest.skip("DejaVu Sans is not installed as a system font here")
    shutil.copy(src, d / "Own-Regular.ttf")
    monkeypatch.setattr(fonts, "folders", lambda: [str(d)]); monkeypatch.setattr(fonts, "_TABLE", None)
    t = fonts.table()
    assert list(t) == ["DejaVu Sans"] and (tmp_path / "fonts.json").exists()
    saved = json.loads((tmp_path / "fonts.json").read_text(encoding="utf-8"))
    assert saved["fonts"] == t
    monkeypatch.setattr(fonts, "_TABLE", None); monkeypatch.setattr(fonts, "scan", lambda *a: pytest.fail("scanned again"))
    assert fonts.table() == t  # read from the cache


# ---- the project

def test_styles_are_a_project_feature_and_survive_save_and_load(demo, tmp_path):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    ds = st.ds; spec = tr.default_spec(ds)
    spec["annotations"] = [an.new_text("Cell wall of Selenomonas sputigena"), an.new_arrow([120, 160, 30], label="here")]
    assert pj.requires_of(spec) == [] and not an.styles_used(spec)
    for change in (lambda s: s["annotations"][0].__setitem__("runs", ITALIC),
                   lambda s: s["annotations"][0]["style"].__setitem__("font", "Liberation Serif"),
                   lambda s: s["annotations"][1]["style"].__setitem__("shape", "block"),
                   lambda s: s["annotations"][1]["style"].__setitem__("head_shape", "dot"),
                   lambda s: s["classes"][_keys(ds)["vesicles"]].update(name="S. sputigena vesicles",
                                                                       name_runs=[{"text": "S. sputigena", "i": True}, {"text": " vesicles"}]),
                   lambda s: ov.set_item(s, "caption", font="Lato")):
        s = copy.deepcopy(spec); change(s)
        assert an.styles_used(s) and pj.requires_of(s) == ["text_styles"], s
    s = copy.deepcopy(spec); s["annotations"][0]["runs"] = ITALIC; s["annotations"][0]["style"]["line_spacing"] = 1.4
    data = pj.make_project(pj.source_state(st), s)
    path = tmp_path / "p.tomoreveal"; pj.write_atomic(str(path), data)
    back = pj.migrate_project(json.loads(path.read_text(encoding="utf-8")))
    a = back["spec"]["annotations"][0]
    assert a["runs"] == ITALIC and a["style"]["line_spacing"] == 1.4 and "text_styles" in back.get("requires", [])


# ---- drawing

def test_old_texts_draw_as_before_and_styled_ones_differ(studio):
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); t = an.new_text("Cell wall of Selenomonas sputigena", x=0.05, y=0.1); spec["annotations"] = [t]
    t["style"]["box"] = "light"  # (a dark box does not show on the black background)
    f = _frame(spec, ds)
    assert not an.rich(t["style"], t.get("runs"))
    base = ren.draw(f, spec, (480, 270))
    t["runs"] = [{"text": "Cell wall of Selenomonas sputigena"}]  # nothing styled: the old drawing
    assert np.array_equal(ren.draw(f, spec, (480, 270)), base)
    t["style"]["line_spacing"] = 1.0; t["style"]["padding"] = 1.0; t["style"]["corner"] = 1.0  # the defaults: still old
    assert not an.rich(t["style"], t["runs"]) and np.array_equal(ren.draw(f, spec, (480, 270)), base)
    t["runs"] = ITALIC
    it = ren.draw(f, spec, (480, 270)); assert not np.array_equal(it, base)
    t["style"]["font"] = "No Such Font Anywhere"  # missing: falls back, no error
    assert ren.draw(f, spec, (480, 270)).shape == base.shape
    del t["runs"]; t["style"].pop("font")
    for k, v in (("underline", True), ("text_outline", "#000000"), ("shadow", True), ("corner", 3.0), ("padding", 2.0)):
        t["style"][k] = v
        assert not np.array_equal(ren.draw(f, spec, (480, 270)), base), k
        t["style"].pop(k)
    assert np.array_equal(ren.draw(f, spec, (480, 270)), base)


def test_title_caption_legend_and_labels_take_styled_words(studio):
    ds, ren = studio.ds, studio.ren; keys = _keys(ds)
    spec = tr.default_spec(ds); spec["style"]["title"] = "Selenomonas sputigena, cell 3"
    a = an.new_arrow([120, 160, 30], label="CO2 pocket"); spec["annotations"] = [a]
    f = _frame(spec, ds); p = spec["shots"][0]; p["caption"] = "outer membrane"
    f = sb.build_plan(copy.deepcopy(spec), ds).frames[25]
    base = ren.draw(f, spec, (640, 360))
    other = next(n for n in ("DejaVu Serif", "Times New Roman", "Georgia", *fonts.table()) if n in fonts.table())  # (one this computer has)
    for change in (lambda s: s["style"].__setitem__("title_runs", [{"text": "Selenomonas sputigena", "i": True}, {"text": ", cell 3"}]),
                   lambda s: s["shots"][0].__setitem__("caption_runs", [{"text": "outer", "b": True}, {"text": " membrane"}]),
                   lambda s: s["classes"][keys["vesicles"]].__setitem__("name_runs", [{"text": "vesi", "i": True}, {"text": "cles"}]),
                   lambda s: s["annotations"][0]["label"].__setitem__("runs", [{"text": "CO"}, {"text": "2", "sub": True}, {"text": " pocket"}]),
                   lambda s: ov.set_item(s, "legend", font=other)):
        s = copy.deepcopy(spec); change(s)
        assert not np.array_equal(ren.draw(f, s, (640, 360)), base)
    assert np.array_equal(ren.draw(f, spec, (640, 360)), base)


def test_fills_block_arrows_heads_and_filled_bodies(studio):
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds)
    e = an.new_drawn("ellipse", [[0.2, 0.2], [0.5, 0.6]]); c = an.new_drawn("curve", [[0.6, 0.8], [0.7, 0.5], [0.9, 0.3]])
    a = an.new_arrow([128, 160, 30]); spec["annotations"] = [e, c, a]
    f = _frame(spec, ds); base = ren.draw(f, spec, (480, 270))
    e["style"]["shape_fill"] = "#ffd23f"
    filled = ren.draw(f, spec, (480, 270)); assert not np.array_equal(filled, base)
    e["style"]["shape_fill_opacity"] = 0.9
    assert np.abs(ren.draw(f, spec, (480, 270)).astype(int) - base).sum() > np.abs(filled.astype(int) - base).sum()  # more solid
    e["style"].pop("shape_fill"); e["style"].pop("shape_fill_opacity")
    pics = {}
    for h, _ in an.HEAD_SHAPES:
        a["style"]["head_shape"] = an.HEAD_SHAPES[[x[1] for x in an.HEAD_SHAPES].index(_)][1]
        pics[_] = ren.draw(f, spec, (480, 270))
    assert np.array_equal(pics["triangle"], base)  # the old head
    assert len({p.tobytes() for p in pics.values()}) == len(an.HEAD_SHAPES)
    a["style"].pop("head_shape"); a["style"]["shape"] = "block"
    block = ren.draw(f, spec, (480, 270)); assert not np.array_equal(block, base)
    a["style"]["outline_colour"] = "#ffffff"; assert not np.array_equal(ren.draw(f, spec, (480, 270)), block)
    a["style"]["shape"] = "arrow"; a["style"].pop("outline_colour")
    c["style"]["body"] = "filled"
    assert not np.array_equal(ren.draw(f, spec, (480, 270)), base)
    c["style"].pop("body")
    assert np.array_equal(ren.draw(f, spec, (480, 270)), base)


def test_a_filled_body_tapers_from_tail_to_head():
    line = np.array([[float(x), 100.0] for x in range(20, 300, 4)])
    poly = np.asarray(an._filled_body(line, 8.0, 30.0, 18.0, True))
    xs, ys = poly[:, 0], poly[:, 1]
    near_tail = np.ptp(ys[np.abs(xs - 40) < 6]); middle = np.ptp(ys[np.abs(xs - 160) < 6])
    assert near_tail < middle  # widens towards the head


def test_cards_take_a_font_and_styled_words(studio):
    from tomoreveal import cards
    ds = studio.ds
    p = sb.new_part("card"); blk = dict(kind="text", text="Selenomonas sputigena", x=0.5, y=0.5, size=2.0); p["blocks"] = [blk]
    blk["text"] = "Selenomonas sputigena"; base = np.asarray(cards.draw_card(p, (480, 270), studio.ren._font)[0])
    blk["runs"] = [{"text": "Selenomonas sputigena", "i": True}]
    assert not np.array_equal(np.asarray(cards.draw_card(p, (480, 270), studio.ren._font)[0]), base)
    blk.pop("runs")
    assert np.array_equal(np.asarray(cards.draw_card(p, (480, 270), studio.ren._font)[0]), base)


# ---- the window

def test_text_rows_in_the_window_and_one_undo_each(window):
    app, win, errs = window
    from tomoreveal import gui_richtext as gr
    from PySide6.QtGui import QTextCursor
    pid = win.spec["shots"][-1]["id"]
    t = an.new_text("Cell wall of Selenomonas sputigena", parts=[pid]); win.spec["annotations"] = [t]; win.editor.commit(select=pid)
    win.show_step(win.STEP_LABELS); win.select_label(("ann", t["id"])); pump(app)
    ap = win.ann_panel; h0 = win.editor.history.pos
    page = win.inspector.pages["label"]["page"]
    assert page.minimumSizeHint().width() <= 360
    fld = ap.text_field; ed = fld.edit
    cur = ed.textCursor(); cur.setPosition(13); cur.setPosition(34, QTextCursor.KeepAnchor); ed.setTextCursor(cur)
    fld.btn["i"].click(); win.editor.record_pending(); pump(app)
    b = an.find(win.spec, t["id"])
    assert b["runs"] == ITALIC and b["text"] == "Cell wall of Selenomonas sputigena"
    assert win.editor.history.pos == h0 + 1
    box = next(w for w in ap.details.findChildren(gr.FontBox))
    fam = fonts.common()[1] if len(fonts.common()) > 1 else None
    if fam:
        box.setCurrentIndex(box.findData(fam)); box.activated.emit(box.currentIndex()); win.editor.record_pending(); pump(app)
        assert an.find(win.spec, t["id"])["style"]["font"] == fam
    gr_ask = gr.ask_font
    try:
        gr.ask_font = lambda *a: "DejaVu Sans"
        box = next(w for w in ap.details.findChildren(gr.FontBox))
        box.setCurrentIndex(box.findData(gr.MORE)); box.activated.emit(box.currentIndex()); win.editor.record_pending(); pump(app)
        assert "font" not in an.find(win.spec, t["id"])["style"]  # TomoReveal's own font = no font stored
    finally:
        gr.ask_font = gr_ask
    while win.editor.history.pos > h0:
        win.editor.undo()
    pump(app)
    b = an.find(win.spec, t["id"])
    assert "runs" not in b and "font" not in b["style"]
    # a shape's fill row and an arrow's shape rows also fit
    e = an.new_drawn("ellipse", [[0.2, 0.2], [0.5, 0.6]], parts=[pid]); e["style"]["shape_fill"] = "#ffd23f"
    a = an.new_arrow([128.0, 160.0, 20.0], parts=[pid]); a["style"]["shape"] = "block"
    win.spec["annotations"] += [e, a]; win.editor.commit(select=pid)
    for x in (e, a):
        win.select_label(("ann", x["id"])); pump(app)
        assert page.minimumSizeHint().width() <= 360, x["kind"]
    assert not errs, errs


def test_structure_names_take_italic_words(window):
    app, win, errs = window
    from PySide6.QtGui import QTextCursor
    ds = win.st.ds; kv = next(ds.classes[k]["key"] for k in ds.meshes if ds.classes[k]["name"] == "vesicles")
    win.select_structure(kv); pump(app)
    fld = win.sname_le; ed = fld.edit
    cur = ed.textCursor(); cur.setPosition(0); cur.setPosition(4, QTextCursor.KeepAnchor); ed.setTextCursor(cur)
    fld.btn["i"].click(); win.editor.record_pending(); pump(app)
    assert win.spec["classes"][kv]["name_runs"] == [{"text": "vesi", "i": True}, {"text": "cles"}]
    win.editor.undo(); pump(app)
    assert not win.spec["classes"][kv].get("name_runs")
    assert not errs, errs


def test_the_window_names_only_missing_fonts_its_project_uses(window, monkeypatch):
    """fonts.missing() is for the whole program: a font another project asked for is not named in this window."""
    from test_tidy_panels import pump
    app, win, errs = window
    monkeypatch.setattr(fonts, "_MISSING", {"Font Of Another Project"})
    win._fonts_said = set(); win.snack.label.setText(""); win.font_note(); pump(app)
    assert "Font Of Another Project" not in win.snack.label.text()
    win.spec.setdefault("style", {})["font"] = "Font Of Another Project"; win.font_note(); pump(app)
    assert "Font Of Another Project" in win.snack.label.text()
    win.spec["style"].pop("font")
    assert not errs, errs


from test_tidy_panels import window  # noqa: E402,F401 (fixture)
