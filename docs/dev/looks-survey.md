# PLAN-looks Phase 0: survey (2026-12-17)

Checked on branch `release-looks`, made from the tip of `free-rotation` (2aeeb1c, 3.14.0 plus the 2026-12-13 … 12-17
work). The plan's survey was written against `main` (ceb572b); everything below is what this branch has.

## Names from "How looks work" — all present

| Plan name | Where (this branch) | Same as the plan? |
|---|---|---|
| `look.LOOKS`, `LOOK_NOTES`, `LOOK_PRESETS`, `STYLE35_DEFAULTS` | `look.py` | yes; 10 looks (classic, soft, dark, ceramic, ceramic_glass, glass, illustration, tomogram, xray + order) |
| `style35`, `apply_look`, `set_look` | `look.py` | yes |
| `MATERIALS`, `XRAY_OPACITY`, `OUTLINE_COLOURS` (with `"glow"`), `BG_COLOURS` | `look.py` | yes |
| `pastel`, `richer`, `look_appearance`, `appearance`, `style_of`, `shadow_mask`, `outline_edges(lin, bg, ids, thr, xp)` | `look.py` | yes; **new since the plan:** `tuned(rgb, brightness, strength)` (look `brightness` / `colour_strength`, feature `colour_tuning`) — the colour composer must apply it in the same order |
| `gui_presets.TILE_NAMES`, `TILE_LINES`, `saved_presets`, `preset_of`, `apply_preset` | `gui_presets.py` | yes (`preset_of` keeps surface styles by structure name, Phase 12) |
| `Renderer._apply_styles(spec, lk, all_op)` | `render.py` | yes; ceramic, X-ray (`material == "xray"` only with the whole-movie look), per-structure `cartoon` / `dots` / `glossy` |
| `Renderer._effects`, `_effects_with` | `render.py` | yes |
| `_fx_mods` | **`picture_looks.py`**, not `render.py` | returns `gpu_effects.modules(self._fx_gpu)` |
| `_apply_baked_shadows`, `_outlines_and_fade`, `_outlines`, `_vignette_state`, `_background_blur`, `_id_pass`, `_id_look` | `picture_looks.py` | yes |
| `frame_passes.PART_LOOK`, `part_looks`, `LOOK_BLEND` (0.6 s) | `frame_passes.py` | yes |
| `encode.PICTURE_VERSION` | `encode.py` | 2 |
| `parts.rescale_spec`, `flip_spec` | `parts.py` | yes |
| OpenCV | not installed | as the plan says: SciPy / NumPy only |

File sizes now: `gui.py` 2747, `gui_movie.py` 2135, `render.py` 1812, `gui_annotations.py` 1107, `gui_look.py` 636 lines.
New code goes in the plan's new modules.

## X-ray, every place

- `look.py`: `LOOKS` entry, `LOOK_NOTES["xray"]`, `MATERIALS` entry, `XRAY_OPACITY`, `LOOK_PRESETS["xray"]`,
  `look_appearance` (`L35["material"] == "xray"`).
- `render.py` `_apply_styles`: `xray` flag (luminous rather than lit, small glint).
- `gui_presets.TILE_LINES["xray"]`.
- Tests: `test_arrows.py`, `test_closeups.py`, `test_part_style.py`, `test_render_state_37.py`, `test_presets.py`,
  `test_scene_depth.py`.
- `"glow"` outlines (`_outlines`) and close-up glow actors (`glow_actors`) do not depend on X-ray.

## Colour arrays: where set and read

One point array is shown per actor at a time, chosen with `SelectColorArray`; `SetColorModeToDirectScalars`.

| Array | Set in | Read / shown by | Notes |
|---|---|---|---|
| `ao_rgb` (uint8) | `PictureLooks._apply_baked_shadows`: `factor × (actor colour, or _cb_rgb when present)` | the structure's mapper | cache key (mesh id, colour, factor id, cb id) + identity checks of mesh, factor and the VTK array; `ScalarVisibilityOff` when a structure has `no_shadow`, is moving, or is empty |
| `cb_rgb` (uint8) | `render_styles._plain_colours`, from `act._cb_rgb` | the mapper, only when no `ao_rgb` took it | `_cb_rgb` itself is made by `render_styles._colour_by` (measurement colours, or a model's `model_rgb` / `model_dim`, greyed by a part) |
| `model_rgb` (uint8) | `models.colour_mesh` / `placed` (point data of the model surface) | not shown directly by structure actors: `_colour_by` turns it into `_cb_rgb`; **chain actors** (`render_markers.ChainMoves`) show `model_rgb` directly | `model_dim` greys towards 0.68 |
| mesh-line colours | `render_markers` / `render_styles._mesh_style`: per segment from `_cb_rgb` or the actor colour | `line_actors` | "mesh" kinds hide the structure's own actor |

So today the composition is already "colour (or cb) × baked shadow" in one place (`_apply_baked_shadows`), with
`_plain_colours` as the no-shadow branch. Phase 2.1's `shading.vertex_colours` can take over exactly these two places;
chain actors and mesh lines are two more readers of `_cb_rgb` / `model_rgb` to route through it.

## The id pass, caps and side actors

- `_id_pass(size, skip)`: every visible structure actor and close-up object actor gets its own flat colour
  (`40·(i mod 6) + 30` per channel), drawn through `_id_look(a)`: a second `vtkPolyDataMapper` + `vtkProperty` kept
  on the actor (`_id_mapper`, `_id_prop`; unlit, ambient 1, opaque, scalars off, same input and clipping planes,
  same polygon offset). It swaps **mapper and property**, never the shader property — a shader replacement on the
  structure's own mapper would not reach the id pass, which is what the plan's "id pass stays flat" rule needs.
- Hidden during the pass: the slice, scale bar, silhouette, glow and cut actors, **inner (cap) actors, side actors**,
  the any-angle slice actor, crop outline, mesh lines, model markers, blur, chain and morph actors.
- Drawn inside `_flat_pass()` (no shadow or SSAO passes), peeling off, black background; depth kept in `_last_id`.
- Caps: `Renderer._cap_kind(k)` / `_apply_caps` (pale or solid inner actors on the same mesh and planes, back
  faces culled). In the id pass the structure's own actor stands for its inside.

## Other things the plan does not mention, found here

- **Model chain actors and morph actors** (2026-12-16) are extra actors per model; new shading must reach them or
  leave them in the look's plain lighting on purpose.
- `render_markers.ModelSharpen` blur actors are drawn with their own colour; hidden in the id pass.
- `look.tuned` (brightness / colour strength) is a newer colour step.
- The photo mode (`gui_photo`) draws with a `backdrop` flag (slice drawn alone, then the rest transparent): new
  picture passes (paper, floor) must respect `transparent` there too.
