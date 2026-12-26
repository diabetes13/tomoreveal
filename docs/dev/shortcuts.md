# Keyboard shortcuts (3.6.2, written in Phase 0 of PLAN-3.7)

Every key the window reacts to, and where it works. A key works only where it is listed: the place is the widget
that has the keyboard focus. **No key may do two things in one place.** `tests/test_shortcuts_table.py` checks that
every key the code handles is in this table, and that no place lists one key twice. When a phase adds a key, add a row
here in the same commit.

| Key | Place | What it does | Code |
|---|---|---|---|
| `Ctrl+O` | everywhere (File menu) | Open project | `gui_project.ProjectManager._menus` (`QKeySequence.Open`) |
| `Ctrl+S` | everywhere (File menu) | Save | `gui_project.ProjectManager._menus` |
| `Ctrl+Shift+S` | everywhere (File menu) | Save as | `gui_project.ProjectManager._menus` |
| `Ctrl+Z` | everywhere except text fields (Edit menu, 3.7) | Undo the last change of any kind | `gui.Main._menus` (`QKeySequence.Undo`) |
| `Ctrl+Shift+Z` `Ctrl+Y` | everywhere except text fields (Edit menu, 3.7) | Redo | `gui.Main._menus` |
| `Ctrl+D` | everywhere (Edit menu, 3.7) | Duplicate the selected part | `gui.Main._menus` |
| `Alt+Up` `Alt+Down` | Structures step, not in a text field (PLAN-3.7 5.1) | Move the selected structures up / down in the order | `gui_structures.install` |
| `Esc` | main window | Ends, in this order, the first that is on: a click mode; turning a model with the mouse; editing from above; a drawing tool (back to Select); editing a camera path | `gui.Main.keyPressEvent` |
| `Enter` / `Return` | a number box (2026-12-24) | The number counts; Ctrl+Z in the box then undoes the movie's last change | `gui_widgets._number_keys` |
| `F9` | everywhere (View menu, 2026-12-24) | Side panel on / off | `gui.Main._menus` |
| `Ctrl+Shift+P` | everywhere (View menu, 2026-12-13) | Photo mode on / off | `gui.Main._menus` |
| `Space` | photo mode | Take a picture (saved at once, numbered) | `gui_photo.Photo.key` |
| `Ctrl+F` | everywhere (Edit menu, 2026-12-13) | Search: puts the cursor in the search field of the app bar | `gui_search.install` |
| `↓` `↑` | the search field | Move through the results | `gui_search.SearchBox.keyPressEvent` |
| `Enter` / `Return` | the search field | Go to the chosen result | `gui_search.SearchBox.keyPressEvent` |
| `Esc` | the search field | Close the results and empty the field | `gui_search.SearchBox.keyPressEvent` |
| `Esc` | photo mode, no click mode on | Leave photo mode | `gui_photo.Photo.key` |
| `←` `→` `↑` `↓` | preview | Move the view (pan) | `gui_navigate.Navigator.key` |
| `Shift` + `←` `→` | preview | Turn 15° around the screen's up-down line (upright turning: around the tomogram's Z) | `gui_navigate.Navigator.key` → `gui_turn.key_turn` |
| `Shift` + `↑` `↓` | preview | Turn 15° around the screen's side-to-side line (upright: tilt, 0–180°) | `gui_navigate.Navigator.key` → `gui_turn.key_turn` |
| `Ctrl+Shift` + `←` `→` | preview | Roll the picture 15° | `gui_navigate.Navigator.key` → `gui_turn.key_turn` |
| `X` / `Y` / `Z` held | preview, while left-dragging | Turn only around the tomogram's X / Y / Z axis | `gui_navigate.Navigator.key` / `key_up` → `hold` (`gui_turn.AXES`) |
| `R` held | preview, while left-dragging | Roll only | `gui_navigate.Navigator.key` / `key_up` → `hold` (`gui_turn.AXES`) |
| `+` / `=` | preview | Zoom in (in a close-up: a message instead; its zoom is in its settings) | `gui_navigate.Navigator.key` |
| `-` / `_` | preview | Zoom out (in a close-up: a message instead) | `gui_navigate.Navigator.key` |
| `F` | preview | Fit the selected structure or object | `gui_navigate.Navigator.key` |
| `Home` | preview | Back to the main view | `gui_navigate.Navigator.key` |
| `1` / `3` / `7` | preview | Look from the front / side / top | `gui_navigate.Navigator.key` |
| `Ctrl+1` / `Ctrl+3` / `Ctrl+7` | preview | Look from the back / other side / below | `gui_navigate.Navigator.key` |
| `P` | preview, while a camera path's points are edited (PLAN-3.7 9.3) | + Point from this view: the camera of the preview becomes a point after the selected one | `gui_points.key` (from `gui_navigate.Navigator.key`) |
| `U` | preview, while a camera path's points are edited | Update from this view: the selected point takes the camera of the preview | `gui_points.key` |
| `Delete` / `Backspace` | preview, while a camera path's points are edited and some are selected | Delete the selected points | `gui_points.key` |
| `X` / `Y` / `Z` held | preview, while dragging a camera path's point | Move the point along the tomogram's X / Y / Z only | `gui_overlays.OverlayDrag.move` (reads `Navigator.held`) → `path_edit.drag_target` |
| `Alt` held | preview, while dragging a camera path's point | Move the point nearer or further (along the line of sight) | `gui_overlays.OverlayDrag.move` |
| `C` | preview | Turn around the middle of the segmentation again (forget the point set) | `gui_navigate.Navigator.key` → `reset_pivot` |
| `5` | preview | Look from the other side (half a turn) | `gui_navigate.Navigator.key` → `gui_turn.half_turn` |
| `←` `→` | timeline | Playhead one frame back / on | `gui_timeline.TimelineCanvas.keyPressEvent` |
| `Shift` + `←` `→` | timeline | Playhead one second back / on | `gui_timeline.TimelineCanvas.keyPressEvent` |
| `↑` `↓` | timeline | Previous / next part | `gui_timeline.TimelineCanvas.keyPressEvent` |
| `Home` / `End` | timeline | Playhead to the start / end | `gui_timeline.TimelineCanvas.keyPressEvent` |
| `Ctrl+-` (`Ctrl+_`) / `Ctrl+=` (`Ctrl++`) | timeline | Zoom the timeline out / in | `gui_timeline.TimelineCanvas.keyPressEvent` |
| `Ctrl+0`, `Shift+Z` | timeline | Fit the whole movie in the timeline | `gui_timeline.TimelineCanvas.keyPressEvent` |
| `S` | timeline | Split the part at the playhead (inside a camera flight: go to its nearest end first) | `gui_timeline.TimelineCanvas.keyPressEvent` → `command("split")` |
| `N` | timeline | Next step: a step after the selected part, starting where it ends (2026-12-17) | `gui_timeline.TimelineCanvas.keyPressEvent` → `command("next_step")` |
| `Delete` / `Backspace` | timeline | Delete the selected part (or the selected arrow or label bar) | `gui_timeline.TimelineCanvas.keyPressEvent` |
| `Ctrl+D` | timeline | Duplicate the part | `gui_timeline.TimelineCanvas.keyPressEvent` |
| `Ctrl+Z` | timeline | Undo | `gui_timeline.TimelineCanvas.keyPressEvent` |
| `Ctrl+Shift+Z`, `Ctrl+Y` | timeline | Redo | `gui_timeline.TimelineCanvas.keyPressEvent` |
| `Space` | timeline | Play / pause | `gui_timeline.TimelineCanvas.keyPressEvent` |
| `Esc` | timeline, while moving a block | Cancel the move | `gui_timeline.TimelineCanvas.keyPressEvent` |
| `↓` `→` / `↑` `←` | Explore | Next / previous slice | `gui_explore.ExplorePanel.KEYS` |
| `Page Down` / `Page Up` | Explore | 10 slices on / back | `gui_explore.ExplorePanel.KEYS` |
| `Home` / `End` | Explore | First / last slice | `gui_explore.ExplorePanel.key` |
| `↑` `↓` (`Shift`: ×10) | a number box next to a slider | Step the value | `gui_numbers.NumberEdit.keyPressEvent` |
| `Esc` | a number box next to a slider | Drop what was typed | `gui_numbers.NumberEdit.keyPressEvent` |
| `Esc` | an angle box (Turn around X / Y / Z, Roll) | Give back the angle shown before typing | `gui_viewcube.AngleBox.keyPressEvent` |
| `Esc` | the label editor over the preview | Drop what was typed and close it | `gui_annotations.LabelEditor` |
| `Enter` | the label editor over the preview | Keep the text | `gui_annotations.LabelEditor` (Qt's own) |
| `Enter` / `Return` / `Space` | a list of tick boxes that stays open ("Outline these") | Tick or untick, the list stays open | `gui_movie.StayOpenMenu.keyPressEvent` |
| `Enter` / `Return` | a one-line text field with B / I buttons (PLAN-3.7 13.2: arrow labels, title, structure names) | Keep the text | `gui_richtext._Edit.keyPressEvent` |
| `Ctrl+B` / `Ctrl+I` | a text field with B / I buttons | Bold / italic for the selected words | `gui_richtext._Edit.keyPressEvent` (`QKeySequence.Bold` / `Italic`) |

## Notes found in the survey

- **Fixed in 3.7.1 (merged from `main`):** the Edit menu now gives Undo, Redo and Duplicate in the whole window. Before that:
  **undo and redo worked only while the timeline had the focus.** The Undo and Redo buttons' tooltips say `Ctrl+Z` and
  `Ctrl+Shift+Z`, but after a click in the preview or a panel the keys do nothing. Phase 1 or 4 may make them work in
  the whole window (one `QAction` with the shortcut on the window), if the user agrees; the timeline rows then go.
- The same key does different things in different places (`Home`: main view in the preview, start of the movie on the
  timeline, first slice in Explore). This is allowed: the rule is one meaning **per place**.
- `S`, `Delete` and `Backspace` are taken on the timeline. New keys proposed in the plan must be checked here first.
