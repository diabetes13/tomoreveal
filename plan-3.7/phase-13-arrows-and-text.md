# Phase 13: arrows, shapes and text (R12, R13)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.10.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**Mock-ups first (Stop):** the fill and arrowhead controls; a block arrow and a filled ellipse as stills; the font list, text options and the B / I / x² / x₂ toolbar; a legend row with an italic species name.

## 13.1 Fills (R12)

1. Drawn ellipses and rectangles get **Fill**: none, or a colour (colour wheel) with its own opacity, plus the outline's colour and width separately.
2. New arrow shape **Block arrow**: a wide body with a big head, filled, with its own outline colour. Curved and freehand arrows can also be drawn as filled bodies (the stroke widened into a polygon).
3. **Arrowheads:** triangle (as now), open V, concave (swept back), round dot, bar. Start, end or both already exist (`heads`); head size already exists (`head`).
4. Stored in `a["style"]` with **new names**, because `fill`, `fill_opacity`, `outline` and `head` already mean other things: `shape_fill`, `shape_fill_opacity`, `outline_colour`, `outline_width`, `head_shape`.

## 13.2 Text (R13)

1. **Fonts:** list the fonts installed on the computer, found once in the background and cached in TomoReveal's folder. Scan the usual folders:
   - Linux: `/usr/share/fonts`, `~/.local/share/fonts`, `~/.fonts`
   - macOS: `/System/Library/Fonts`, `/Library/Fonts`, `~/Library/Fonts`
   - Windows: `%WINDIR%\Fonts`, `%LOCALAPPDATA%\Microsoft\Windows\Fonts`

   Read each font's family and style with Pillow (`ImageFont.truetype(...).getname()`), including every face of `.ttc` collections (by index). Group regular, bold, italic and bold italic files per family; a family without an italic file gets a slanted regular. Replace `render.get_font(px, bold)` with `fonts.get(family, px, bold, italic)`. If a project's font is missing on another computer, use the 3.6.2 search order and say so once: copy `render.get_font`'s whole list (DejaVu Sans, Arial, Helvetica, then matplotlib's own DejaVu Sans when matplotlib is installed, then Pillow's font). Leaving out the matplotlib step would change text on computers without system fonts, and with it the golden frames. Drawing stays with Pillow, so movies made without a window (Phase 17) look the same. **Do not bundle fonts** except ones under the SIL Open Font Licence, and only if the user asks.
2. **Options:**
   - family, size (points of the picture height, as today), bold, italic, underline, strike-through
   - colour, outline colour and width (text stroke), soft shadow
   - letter spacing, line spacing, alignment
   - box options (exist), padding, corner roundness
3. **Mixed styles in one text:** a small toolbar above the text field (B, I, x², x₂) styles the selected words, for example a species name such as *Selenomonas sputigena* in italic or nm² with a superscript. Store the text as **styled pieces** (`"runs": [{"text", "b", "i", "sup", "sub"}]`), not as visible marks typed in the text, so "~50 nm" and significance stars (`*`) stay as typed. Draw piece by piece with the right font for each, with line wrapping across pieces. Items without `runs` draw exactly as before.
4. **Where:** text boxes, arrow labels, captions, the title, cards, the legend (its rows and title, so species names can be italic), the colour key (Phase 12) and the scale bar label.
5. **Tests:** pieces round-trip through save and load; a missing font falls back without an error; old projects draw the same pixels (same default font); a `.ttc` file lists all its faces.

**The user's answers (2026-12-09):** the font list is a short list of common fonts installed on the computer plus "More fonts…" (every font, with a search box); legend names get styled words in the structure's Name field; a block arrow is sized by the arrow's width and head size; filled curved arrows taper from tail to head.

**User check:** a filled ellipse, a block arrow; a text box in another font, bold, with an italic species name; open the project on another computer without that font.

---

**Then: release 3.10.0.** Do the [Release step](release-step.md) and go through the 3.10.0 checklist at the end of that file.

[← Phase 12](phase-12-surface-styles.md) · [Index](../PLAN-3.7.md) · [Phase 14 →](phase-14-models.md)
