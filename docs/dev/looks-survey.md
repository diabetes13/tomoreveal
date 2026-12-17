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

## Phase 2.3 trial: how to draw the shading (2026-12-17)

`benchmarks/shading_trial.py` on `fili_5_seg` (9.0 M triangles), the default movie's first overview turn, 60 frames
at 1920 × 1080, Soft with movie anti-aliasing. Light in 3 steps drawn two ways; median per frame:

| | RTX 4070 SUPER (EGL) | Software (llvmpipe, OSMesa) |
|---|---|---|
| Soft (before) | 126.8 ms | 2.44 s |
| (A) shader replacement | 128.1 ms (+1.3) | 2.44 s (+0.01) |
| (C) 2D pass on the picture | 206.6 ms (+80) | 3.15 s (+0.72) |
| Soft (after, same process) | 128.0 ms | 2.42 s |

**Chosen: (A).** It costs nothing measurable on either renderer; (C) is twice over the 40 ms budget, and it
measures the light after baked shadows and depth fade, so the steps would follow them. (B) is not needed: flat
colour is also done in the shader (`fragOutput0.rgb = own`), with no colour upload per frame.

How (A) is built (`shading.py`):

- One replacement at VTK's `//VTK::Light::Impl` tag. Custom replacements are applied to the shader template before
  VTK fills in its own code, so only `//VTK::` tags can be matched; a string of VTK's expanded code silently matched
  nothing.
- The light is read back from the colour VTK made: `(colour − ambient) / diffuse colour`, with specular off for
  stepped light. That works with any number of lights and in shaders without light (no `diffuse` variable there).
- The surface's own colour, baked shadow included, is `diffuseColor / diffuseIntensity`: uniform-colour actors have
  no `vertexColorVSOutput`.
- VTK rebuilds a shader only when the shader property changes, so the code is kept on the actor (`_shade_code`)
  and replaced only when it differs.
- The id pass swaps in an empty shader property (`shading.for_id_pass`). The id picture was identical with and
  without the swap in the trial (the unlit id property has no diffuse colour, so the code does not run), but the
  swap is kept: `test_the_id_picture_is_the_same_in_every_look_and_with_every_shading` breaks it on purpose and
  sees the difference.
- Covered actors: structures (models included), objects in focus, model chain actors and the morph actor. Mesh
  lines, caps (own flat colour), the slice and helpers are left as they are.
- `shadows._shadow_selftest` draws its sphere with stepped light and a highlight (shadow maps + replacement); a
  broken replacement makes the self-test fail.
- Software and card pictures agree: `tests/data/shading_reference.npz` (made on the RTX 4070 SUPER with
  `python tests/test_shading.py`) matches the software picture within 3 levels on ≥ 99.99 % of pixels for every
  kind (test threshold 99 %; a missing shader drops to 86–89 %).
