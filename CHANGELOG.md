# Change log

## Not released yet (after 3.15.0)

Brought in from `free-rotation` after 3.15.0: steps, models per part, groups of parts, Continue in ChimeraX.

**Two lines of work are combined here (2026-12-26):** the fixes by DcShepherd (`DSBranch`, "the fixes from the review of
2026-12-23") and the work of 24 to 26 December (below). Where both had fixed the same thing, one way was kept:
- Objects keep the number they have in their file (DSBranch), also when unequal voxels are drawn out to cubes; Undo goes on
  through a flip, another size or another voxel shape, and back at full size what was not changed is exactly as it was.
- Tomograms, segmentations and density maps in another axis order are all turned the right way round.
- A duplicate gets copies of the arrows and texts of its part; those shown through several parts show in the copy as well.
- While a movie is made or files are read, **New**, **Open**, **Import parts** and added files say what has to end first.

**Fixed (2026-12-26): a rare crash with "Treat the voxels as cubes".** Now and then the program was gone without a message
after this box was switched on or off. The 3D picture was closed in the background while the window still used it; the
window now closes it itself, as it already did for a flip and for another size.

**What older projects notice:** a **Hold** right after another part now goes on with that part's last picture. After a
push-in or a zoom-in to a model it stays zoomed in and keeps the model (it zoomed back out), and it keeps the choices the
part before it made for the labels (legend, scale bar and so on). Give the Hold its own view or label choices to change
that. Movie pieces kept for reuse are made again once: balls, sticks and ribbons are rounder. Everything else draws as
before. Projects that use steps, part groups, a model's own place or form per part, or turns about a model's own axis
need this version or later.
A project that is shown flipped or smaller and names single objects (a close-up of one object, for example) needs this
version or later too: older versions refuse it, because they would show other objects. Such a project of an older version
is converted when you open it, and shows the same objects as before. At half size, ranges in slices (the clip box, slice
ranges, cut boxes) hold every slice they held: they are never cut shorter any more. Back at full size, what you did not change is
exactly as it was.
Some pictures change because they were wrong; the list is under "Numbers and scientific statements are right" below.
Density maps stored in another axis order are now drawn the right way round: when you open such a project, a message names
them once, and they need to be fitted or placed again. A project with such a map needs this version or later. Projects
that are shown flipped stay as they are; version 3.15.0 still calls a fitted model fitted while the volume is a mirror
image. Movie pieces kept for reuse are made again once.
Projects with a look, a background or a structure style that 3.14 does not have, or with a close-up moved sideways with the
mouse, need this version or later: 3.14 opened them and drew something else without a word. 3.15.0 refuses them too, because
it does not know these new names. Projects without them still open in 3.14 and 3.15.0.

- **Exporting and importing parts (2026-12-26)**, the sixth and last part of the fixes from that review:
  - **Cuts** from a parts file apply to the imported parts only; before, they cut the other parts too. Your own cuts of the
    whole movie stay off in the imported parts. A cut that a part left behind moves stands where it stood. An imported
    cross-section has a cut of its own. Into its own project, a part has each cut and arrow once, not twice.
  - **Models**: only those that the exported parts show go into the file. They are hidden in the parts that were there, and
    yours in the imported ones. Their colours, forms and places are kept in another project, and a model that follows another
    still does. A model is never matched to a structure of the same name any more.
  - **Single objects** (close-ups, paths, arrows): the file says how many voxels an object has and where it is. If the object
    with that number is another one here, the part shows none, and a message asks you to choose it again; before, it could show
    another object. Parts made with the volume flipped another way: a question comes first.
  - **Groups**: exported parts keep the speed of their group, in a group of their own.
  - **Relative to the clip box** no longer shifts a view that was not shifted.
  - After **Export parts…**, a message says what is not in the file: fills, and what a part takes over from earlier ones.
  - Older versions can read the new files, but not what is new in them: groups, the object check and the flip.
- **The window says what it does (2026-12-26)**, the fifth part of the fixes from that review:
  - **After Undo and Redo** the settings of a cut and of a fill show the values they have again. They kept the undone number,
    and changing the box beside it wrote it back.
  - **Zoom into it** (a model) is one Undo step; after one Undo the model was hidden in its own zoom-in.
  - **Locked parts keep their speed**: a group's speed, **Group parts…** and **Ungroup** are refused when they would change the
    speed of a locked part, and the message names the part. Before, the part changed and the message disappeared at once.
  - **Spin it in this part**: the settings of the spin show in every part that has one, steps and slides too. If the model
    is hidden there, or the part is locked, the button says so and changes nothing.
  - **While a movie is made or files are read**, New, Open, Open recent, Import parts, Revert to saved and a dropped file say
    why they can't go on; nothing happened. **View ▸ Turning** and **Turn around** are off meanwhile: they changed the
    settings.
  - Texts that named the Structures step for the **Cuts** list name the Movie step, where it is.
  - **Continue in ChimeraX** gives a density map its contour level and its colour.
  - A model file with several models (NMR) says that the first is shown. A refused **Same place as** jumps back. The methods
    text says "an opaque slice".
- **Models, reuse, memory and older versions (2026-12-26)**, the fourth part of the fixes from that review:
  - **A model drawn as a tube or balls** stays one when you come close; pieces of a molecular surface appeared in it.
    **Close up ▸ fine surface** gives the surface all over, from the share of the picture you set, whatever the size of the
    movie. A new **Draw as** counts for the close-up at once.
  - **Missing residues**: a tube or ribbon stops at a gap and goes on after it; it ran straight across. Modified nucleotides
    belong to the chain. A piece of fewer than three residues has no ribbon.
  - **Residues with two positions** in the file are drawn once, in the position with the higher occupancy; they had bonds
    that do not exist.
  - **The legend's chains** have the colours of the part on screen, and list the chains that are highlighted there.
  - **Removing a model that others follow** (Same place as) leaves the others where they are, in locked steps too. The
    methods text calls them placed, not fitted.
  - **Position and rotation**: a click in and out of a box changes nothing (it rounded the other numbers, and a fitted model
    counted as moved by hand). A number you type leaves the others exact. **Turn**, beside **Stand on a surface…**, works.
  - **A structure without some of its objects** (while they spin, lift, move apart or fade) is cut at an angle like the
    structure; it came back on the side that was cut away.
  - **Memory**: a moving cut or slice no longer keeps a surface or a picture for every frame.
  - **Reuse unchanged parts** and **Continue**: a changed label choice, a replaced picture on a card, or a replaced clip or
    model file (Continue) is noticed. The movie kept the old pictures.
  - **Clips**: on Windows the file of a clip can be moved, renamed or replaced a moment after it was shown, and a replaced
    file shows its new pictures.
  - A flat sheet's helper program closes its file when it ends, also after an error.
  - Projects with such models, gaps or cuts look different: they were wrong.

- **Cuts, splitting and copying (2026-12-26)**, the third part of the fixes from that review:
  - **A split part plays exactly as before the split**: a moving cut plays its move once over the two halves (each half
    played the whole move), a cut of that part stays on in both, and an object the part turned stays as the second half left
    it. A part put between the halves shows the cut where the first half stopped.
  - **Duplicate, Next step and one close-up per object** keep the cuts that are on in the part only. A duplicate and the
    close-ups per object get the part's arrows and texts too, as copies of their own, and a duplicate of a painted
    cross-section gets a cut of its own.
  - **One close-up per object** from the second half of a split close-up: the camera flies to every object, and each one
    plays the whole movement over the length of that half. It jumped from object to object.
  - **Next step** after a part with a moving cut: the cut stays where the part left it; it played its move again.
  - **Cuts in this part**: a cut added to a part that had its own choice of cuts was never drawn there, and the only cut of
    the movie could not be switched off in one part. A cut that was hidden by this in an older project now shows; switch
    it off in the part's settings if you do not want it.
  - **A group's speed** reaches all of its parts: automatic flights, pauses and times on a camera path, and the tomogram's
    fade. Movies with a faster group get a little shorter, with a slower group a little longer. A copy of a group's last
    part belongs to the group.
  - **Painted cross-sections**: the depth fade follows the cut while it moves.
  - "This also changes locked part 2" is no longer said for a cut that the locked part does not show.
  - Projects with a split part whose cut or object moves, or with a moving cross-section, look different: they were wrong.

- **Numbers and scientific statements are right (2026-12-26)**, the second part of the fixes from that review:
  - **Slides at an angle**: box and straight cuts and the clip box no longer move the plane that reveals the structures, and
    nothing below the clip box is drawn. Cuts that cut the slice cut the tilted slice too. Arrows appear when the plane
    has passed them. **Slice thickness** averages along the plane's direction (it did nothing there). Depth effects use
    the real plane, and a scale bar "on the slice" is left out, as for slides along X and Y.
  - **A cut stays where it is** when a model stands somewhere else in a step: the cut moved with the model.
  - **Objects moved apart keep their colours**: sizes and other measurements stay with their object, every object has its
    mesh lines, and dots and outlines move along.
  - **A cut changes no measurement**: colours by distance or curvature are measured on the whole surfaces.
  - **Curvature** of round objects read 13 to 18 % too high; it is within 5 % now. Colours by curvature shift a little.
  - **Density maps in another axis order** (the header says which) were drawn mirrored or turned; they are put in X, Y, Z
    order. Tomograms and segmentations too.
  - **Continue in ChimeraX…** uses the voxel size you typed, asks for one when there is none, and puts a model that was
    never placed where TomoReveal draws it.
  - **Flipping the volume** keeps a model in its object, standing or lying as before, and flipping back is exact. While the
    volume is a mirror image, a model that was fitted counts as placed, and a message says to fit it again.
  - **The methods text** says when a model was fitted (and moved by hand afterwards), when it is not to scale in some parts
    or through the model it follows, and which other forms it takes; it no longer lists models among the surfaces made from
    the segmentation, gives no nanometres without a voxel size, and gives clip times with pauses and flights.

- **No work is lost (2026-12-25)**, the first part of the fixes from the review of 2026-12-23:
  - **Objects keep their number.** A close-up, camera path, move, arrow or fill of one object stays with that object through
    flips, half and quarter size, and files switched off and on. Chosen objects in a fill stay chosen. An object that is
    too small at half size is named in a message and is back at full size; a part with several objects goes on with the
    others.
  - **A new threshold** (easymode and Ais structures) keeps the objects too: a close-up of one object no longer goes back to
    the whole structure. The value takes effect when the slider rests, as one Undo step, and going back to the old value
    gives the old objects. A message names what is gone or has become one object. While a locked part or arrow names an
    object of the structure, the threshold can't be changed.
  - **Fills, fits and zoom-in meshes** are made one after the other in the background. A second fill or fit waits for the first
    instead of being dropped; a result never lands in another project or in data that were flipped meanwhile, and a message
    says when one was not added. **Cancel** stops only the fills that are being made; stopped fills say so, and can be made
    later.
  - **Open at** half size keeps the clip box, slice ranges, cuts and shifted views; it reset them.
  - **A tomogram of another size**: the same one binned scales places, ranges, object sizes and a typed voxel size along;
    with any other size a message says what was reset and what to check.
  - **A data file you skip** when you open a project stays in the project and comes back with it. **Remove from project**, a
    new button beside **Skip**, forgets the file.
  - Messages about something lost stay readable while a progress line shows beside them.
  - Saving a picture or taking a photo while a movie is made gives a message instead of an error, and closing the window
    during a fit or a fill ends cleanly.

### The window looks like its design

- The left panel, the settings on the right and the timeline are panes of their own, with round corners on the tinted window. The picture lies on a neutral grey, so a white picture has visible edges.
- The step's name stands at the top of the left panel. The timeline's buttons, **Play**, the time and the zoom are one bar above the parts (there were two rows under them).
- The window's greys are neutral and its one accent is amber, so nothing beside the picture tints the colours of your structures. Corners are small, lines thin, the step's name large and light, and times stand in digits of one width. **Make movie** is the only solid button.
- Fields are a little higher, and the text of a number box no longer touches its edge.
- Fixed: the preview cut 6 pixels off each side of the picture (movies and saved pictures were never cut).

### The review of 25 December 2026

Twelve reviewers looked at the newest parts; the twenty points that mattered most are fixed.

**What older projects notice:** *Colour by size* measures each object along its own long axis (a filament along X read half
its length, and another size when it lay across a corner). A structure coloured by a measurement has a piece of its colour
ramp in the legend, and its colour key goes when the structure is hidden. In looks that replace grey, no two structures get
the same colour. Kept movie pieces are made again once.

- **Methods text:** only structures and models that show in the movie are described; a flip (a mirror image, or a turn),
  objects and models moved for the movie, and the glow of a part's look are said; a voxel size nobody set stays a blank
  at half size too; long models are given the resolution they are drawn at.
- **Flip** says when models no longer fit the mirrored volume.
- **A file that says 1 Å per voxel** is doubted in the check list and the Data step, not called known.
- **Objects from Blender** have their true size, also when the voxel size was set or corrected after sending.
- **Movie length** takes arrows, text and labels along; automatic labels also follow a part made longer or shorter.
- **Treat the voxels as cubes** moves everything along (arrows, cuts, clip box, slice numbers, camera points), and Undo goes on.
- **A loop for a slide** no longer flashes the slice at every repeat.
- **Cut structures** are smooth again, and so are structures with an object moved out.
- **The rest of a split part** whose first piece is gone begins where it is: the camera flew to the old start and jumped.
- **Many labels** no longer hold up the window after every change.
- **A damaged .ply model** is refused in words; it closed the program.
- **Advanced options** stay when a choice makes the rows again; a changed Motion or Points go stays in view.
- **Undo beside a message** stays as long as the message. **Search** finds the Advanced commands and opens a part's options.

**The smaller points of that review.** *What older projects notice:* a close-up that spins with **Push in** only comes closer
now (it went in and out). Fills **between** two objects are worked out again: when one lies in the other, the gap round it
is filled. Everything else keeps its settings; the new choices below are for new structures and fills.

- **Names:** lysosomes, autophagosomes, phagophores, multivesicular bodies and other organelles, also in the plural, are known as
  membranes; "membrane protein" and "membrane-bound ribosomes" are not. A names file may be as short as `{"1": "phagophore"}`.
- **Fills:** the gap of a double membrane fills with a click in it, or with *Between* its two membranes. *Leave out the vesicles
  inside it* keeps the inside of the vesicles in a multivesicular body empty.
- **Labels:** up to 8 structures are named, and the message says which are not. Automatic labels stay automatic in a duplicated
  or split part, take a structure's new name, and go with their part. The check list names a part without labels.
- **Looks** are never pictured on a title card. The check list says when two structures have nearly the same colour, and *Give all
  clear colours* says that only the first 9 are easy to tell apart. New projects: a thin edge round the slice number and title.
- **Blender:** the dialog lists what this movie leaves behind; the offer to add what comes back stays; the menu entries stay in
  view once Blender was used; an object that comes back offers to hide the original; damaged files are refused in words.
- **File ▸ New** and Open let go of the old volume before the next is read.
- **Files from others:** Export parts copies only pictures; a compressed map is measured unpacked before it is read; a far too large
  card picture, a damaged record of a stopped movie and a part of many hours no longer stop the program.
- **Window:** Enter in Preferences clears nothing; text fields have an edge in the dark window; Esc after + Add model brings the picture
  back; the upper Make movie button rests in the last step; larger eyes and colour squares, with names for screen readers.
- **Splitting** a part leaves the dissolve of its cut as it was. Many messages say more plainly what to do.

### The last open points of the 3.15.0 review (findings 4 and 7)

**What older projects notice:** in the Painted look the thick and thin stretches of the ink lines lie in other places. Wide and
wobbly outlines have the right colour out to their edge. A fill drawn with *Paint* on the slice follows its opacity.

- **Painted, ink wobble:** the thick and thin stretches stay on the structures while the camera turns, and go along with
  objects and models that move; they stood still on the screen while the outlines turned under them. They keep about the same
  length on the screen at any zoom.
- **Outlines** wider than a pixel were nearly black in places (dashes along membranes) in looks that colour their lines.
- **Fills on the slice** are drawn again only when something about them changes (35-75 ms less a picture on a slice of
  1000 x 1300), and a slide no longer keeps a hidden face for every slice in memory. The opacity of a fill with *Paint* did
  nothing on the slice.
- For developers: the table of looks is `looks_table.py`, the Painted look's colours and families `colour_families.py`.

### The review of 24 December 2026

Eleven reviewers (movie logic, drawing, the window's code, files, design, wording, first use, promises, speed, redundant
code, and a scientist's movies from real sessions) went through the whole program; what they found is fixed.

**What older projects notice**

- **Normal and advanced options:** the window shows the options most movies need. **Advanced** at the top right (also View ▸
  Show advanced options, and the line at the foot of each page that says how many more there are) shows all the others;
  the choice is remembered. An advanced option you have changed always stays in view, so nothing works on the movie out
  of sight, and Search (Ctrl+F) finds them all. Movies and projects are not changed by it.
- **Labels ▸ Label automatically:** an arrow with its name to every structure a part, or the whole movie, shows. The tips
  point at where each structure is seen, the words stand where the picture is empty; while the view turns, the labels
  change with it, and the proteins or chains of a model get their names. They are ordinary arrows: those you change stay
  when you press it again, the others are made anew. One Undo step.
- **Models put together or taken apart:** a model coloured by chain or polymer stopped the movie as soon as two of its
  chains moved at once. Models with hundreds of chains no longer cut every chain out again in each frame.
- **Dissolves and fades through black or white:** a structure hidden or faint in one of the two parts no longer comes up in
  the picture of the other (the segmentation appeared round a model on the way out of it).
- **Objects lifted out of the tomogram:** an object that turns by less than a whole turn now turns back on its way down; it
  came down half turned and jumped to how it stood in the next part.
- **Clay with colour:** the legend shows a structure in colour while a close-up shows it in colour.
- **Zooming into a model is quicker:** while many structures fade at once, their soft shadows were worked out again in every
  frame (4.6 s a frame on a large session, now 0.6 s; the pictures are the same).
- **After a reveal from the side** (along X, Y or an angle) the slice fades out where it stands; it jumped flat across the
  picture for the fade.
- **Labels no longer flicker.** An arrow whose tip goes behind something fades out and in gently (one pixel decided it, and
  on rough or turning structures the label blinked). Labels that meet glide apart instead of jumping.
- **Models, by polymer:** copies of one protein have one colour and one row in the legend also when some residues could not
  be built in a copy (a flagellum's sheath protein had four colours).
- A movie ends on its end card (a close-up no longer comes back after it). Close-up, card, overview is about 1.3 s shorter.
- A cut made for one part is on in that part even where its own list lacked it.
- A close-up that zooms *and* pushes in keeps its zoom.
- Groups of parts with stops on a camera path keep to the group's speed there too.
- Fill clouds, see-through movies, scale bars during flights, and binned score maps change: they were drawn wrongly.
- Movie pieces kept for reuse are made again once.

**Reading files**

- **MRC files stored in another axis order** are read the right way round; a density map used as a model came out as its mirror image.
- **Bytes of older IMOD files** are read as 0 to 255, as IMOD wrote them; the grey values were scrambled.
- **Voxels that are not the same size in every direction** (10 × 10 × 30 Å, MRC files and Dragonfly sessions) are drawn in their true shape, with a note. *Treat the voxels as cubes* (Data step, Size) is for a file whose header is wrong. Tilt series and projects made before stay as they were.

**Movies**

- Splitting or duplicating a part takes its cuts along, and Duplicate its arrows and text; a copied cross-section has a cut of its own.
- Objects you turn, lift or peel away stay so while you move others, and after a split.
- After a trimmed part the movie goes on from its last picture (the camera jumped by up to 180°).
- A dissolve over the end of a part no longer brings hidden structures back. A cut of one part dissolves in and out.
- Spins around X, Y or the screen's line start and stop smoothly; the first Overview keeps one size when it spins.
- **New close-ups fade the other structures** to 25 %, as one faint layer with their outlines, however many lie behind each other. They stay faint from one close-up to the next and shade what is in focus only as much as they show.
- Fills shown as clouds are right with smooth edges (they showed through the slice and the structures). "Fill the inside" fills a vesicle in every slice.
- **The scale bar is true in every frame**: it fades when its length has to change, and a typed length that can't fit is left out and said in the check list. It can have a thin edge.
- Transparent movies show see-through structures at full strength.
- **+ Next step** after the zoom into a model keeps the model (it was gone in the new step).
- **See-through structures in movies with smooth edges (Best) are right.** What was listed last showed through every wall; the preview was right, the movie was not. Fades into a model and glass membranes change most.
- No more flash of one frame where a close-up's other structures are almost faded in or out.
- A large model close up is evenly fine; the nearest part was fine and the rest coarse, a patch on its surface.
- A large model that turns close up is drawn about 10 times faster (its surface was put together again in every frame).
- The zoom into a model avoids other filaments; its outlines and legend rows change smoothly.
- Structures that run out of the tomogram are no longer nearly black along its edge (soft shadows).
- The methods text says how a model was fitted, how masks were smoothed, and what the slice, clips and thresholds really were.

**Your work is safer**

- Two windows can't make a movie of the same name at once, and a movie with missing frames is never called finished.
- A project that can't be used no longer opens as a new movie under its name. **File ▸ Go back to the version before...** opens the version before the last save.
- Save asks first when the project was changed outside the window. Save as, Save picture and Export parts ask before replacing. A movie is never saved over a clip in it; a full disk no longer destroys an old picture.
- **Open at half size and back keeps** the clip box, cuts, model places, slice range and Undo (they were lost). A flip keeps Undo too.
- A clip recorded again in ChimeraX is used at once. A file you skip when opening a project stays in it.
- Files and models larger than the free memory get a plain message. Moving cuts, and opening one project after another, no longer fill the memory.
- TomoReveal no longer closes by itself now and then while a model is placed, seen close up or morphed, and no longer stands still for good with a fill seen exactly from above in orthographic view.
- A name or caption pasted with a line break no longer stops the picture and the movie.
- A project is never saved while it is still being opened.

**Easier to use**

- **The picture stays on the part you edit**: after a new length, a drag or Undo it showed another part.
- **Movie length** above the list of parts: type it, and the parts get longer or shorter together.
- **A structure in one part only**: click its closed eye in that part, or right-click the eye.
- A close-up of what you click keeps the angle you turned to. **Zoom into it** on a model's page makes its zoom-in, and its offer stays until you use it.
- New arrows show at once, their words are kept when you go to another step, and photos have them in full.
- A camera path seen from above shows its points numbered and joined.
- A part you select is shown with its fades done, also in photos. Ctrl+Z works from inside a number box.
- Search knows everyday words (duration, crop, transparent, reorder). A double-click on a structure types its name.
- **View ▸ Side panel** (F9) gives the picture more room. Play is beside the time. Both Add part menus are the same, in groups.
- Drop-downs, number boxes and scroll bars have the design's look; names on the timeline can be read; nothing is cut off in Make movie and Preferences.
- About 80 texts are clearer: right step names, a model is called a model, errors say what to do, buttons say what they do.
- New projects know OM, IM, S-layer and similar names as membranes. Long titles stay on their card.

**Faster**: turning the view in a long movie (139 to 14 ms per picture with 15 parts), HD movies with soft shadows (about 2.5 times), soft shadows after opening a large session (4 s to 0.6 s), moving a cut through a large surface (1.5 s to 0.25 s), the first picture of a close-up, the Look step, adding a part to a long movie, scrubbing.

### Additions to try (24 December 2026)

- **Ready-made movies** (Movie step, ⋮, or the button on the tip card): a **tour** of every structure (title, slices, the
  segmentation revealed, a close-up of each structure with its name, the whole again), a **short teaser**, and a **loop**
  for a slide. They are made for the data that are open; every part can be changed, and Undo brings your own parts back.
- **File ▸ Save contact sheet...**: one page with a numbered picture of every part, its name and time, for a supplementary figure.
- **Give all clear colours** (right-click a structure): colours that are easy to tell apart, also for colour-blind readers.
- **File ▸ Send to Blender...** writes the movie as a Blender scene (surfaces, slices, colours, the reveal and the camera, frame by frame). A TomoReveal tab in Blender sends a rendered movie, the camera or objects back; **Bring back from Blender...** adds them by hand. Not tried in Blender itself yet.
- **Remove specks everywhere...** (right-click a structure): one size for all structures, with a suggestion; the files are not changed.
- The check list of Make movie names a part that would show nothing.

### Earlier in December

- **Zooming into a model fades the other structures too (2026-12-23)**: only the structure under the model went. New zoom-ins fade the rest to 12 % (**Other structures** in the part's settings says how much); what turns into the model keeps its own fade, and the space around the structures fades with them. Zoom-ins made before keep their setting.
- **The view cube on a model (2026-12-23)**: dragging it on a step turned the movie's main view; Top after Front broke a step's camera; in a camera flight, and in a close-up that spins, a click missed the face clicked; and a turn went around whatever stood in front of the model, which swung it out of the picture. Turns now go around the model (or the objects in focus) once zoomed in, and the cube keeps clear of a zoom-in's scale bar.
- **Continue in ChimeraX, reworked (2026-12-23)**: one dialog says what comes along (models, segmentation, tomogram slice, cut as in the picture) and opens ChimeraX. The scene is the picture as drawn: colours, cuts, the slice, outlines, light, a model's form in that part and its chain colours. In ChimeraX a **TomoReveal** panel has buttons to record, turn, rock and go back to TomoReveal's view; the clip is saved beside the files and TomoReveal offers to add it after the part it came from. A model not placed yet was not in ChimeraX's view.
- **Fills close open shapes (2026-12-23)**: a cell wall or membrane that runs out of the picture is filled up to where the segmentation ends, followed through the slices also where the wall was not segmented; so is a clicked space that is open (it was refused). Walls named OM, IM, PG or S-layer count as walls. **Fill inside** is on a structure's menu and page, without a dialog, and the menu and dialog are simpler. Fills made before are unchanged.
- **Every button pressed (2026-12-23)**: a test of every button, menu and choice of the window; what it found is fixed.
  - Two crashes: **Search** followed by clicks on the timeline, and the colour buttons of a title or blank card.
  - On a step or a close-up the arrow keys, 1 / 3 / 7, 5, F, Home, double-click and the right-click menu (Look from,
    Centre here, Straighten, Fit) change that part's own view; they changed the movie's main view. **Use this view for the
    selected part** no longer throws away the angle of a close-up you turned.
  - Parts: + Add a part works right after a part was deleted (also with the slices open, or while playing: an edit now
    stops playback); the settings of a part that is gone close; Undo leaves the settings you are using on screen.
  - **Make movie** is there while the slices are shown, and a tool that asks for a click on the picture switches to it.
  - Models: the **turn** box works; the arrows of every number box count a moment after the click, without Return.
  - Settings that did nothing are gone: a step's transition kind, seconds and overlap (**Change takes** sets them), and
    Other structures and speed of a path through points. The Steadiness slider takes clicks on its bar and arrow keys.
  - Next step and Duplicate leave the view from above. A slide's "a slice number" starts at the slice it is at.
  - Photo mode: no Undo steps left behind, pictures go to the movie folder, File ▸ New ends it, its bar is drawn properly.
  - Save takes the words still being typed in a text box; + Add text no longer closes by itself.
  - Window: typed sizes are exact (2 gave 1.96), "100 %" and "unchanged colour" are not cut off, a changed look is no
    longer ticked as Soft, it fits 1200 px with a text box selected, and small pictures are not covered by the view cube.
- **Three looks fewer (2026-12-23)**: Illustration, On the tomogram and Ceramic with see-through membranes are no
  longer offered; they were nearly the same as Glass membranes, Soft and Ceramic. Projects, parts and saved looks that use
  them open and are drawn as before.
- **Every look on white and on black (2026-12-23)**: colours that would hardly show are made just dark or light enough, see-through membranes show on both, outlines on black are light instead of eating into the objects, and Clay's floor no longer turns grey under a crowded tomogram. **Suit colours to the background** (Look step) switches it off. Classic and looks chosen before are unchanged: choose the look again, or tick the box.
- **Fixes from the review (2026-12-23)**, all in what is new since 3.15.0 unless said otherwise:
  - Groups: **Split** cuts at the playhead in a faster or slower group, both pieces stay in the group and the join no
    longer hitches; arrows and text keep their place in a part when its group plays faster or slower (their times are the
    part's own); moving a part out of a group leaves the other parts of the group alone, and takes in no others; dragging
    a transition's edge or an arrow's bar in a group follows the mouse.
  - Steps: a step that turns, rocks or spins plays the same after a split; **Next step** after a plain Hold keeps the
    model's place, form and colours; a model that follows another goes with it; a model's move ends within the step also
    when **Change takes** is longer, and 0 is a cut.
  - **Continue in ChimeraX…** leaves out what is hidden: no models or structures that are switched off, hidden
    in the part or by a close-up; with the others hidden, a close-up brings just its objects.
  - The fine surface is fine again on long models with a chain drawn its own way or side chains as sticks.
  - A moving cut no longer jumps when the tomogram slice has faded out. Shadows fade out with a whole structure that
    peels away by clicking.
  - The view cube, Home and Straighten leave the movie's main view alone while a locked close-up or step is on screen
    (locked close-ups did this in 3.15.0 too).
  - Removing a model also removes its places, colours, see-through settings and moves from the parts, and the cuts made
    only for it.

- **Heavy models move smoothly (2026-12-20)**: while you turn, pan, zoom or drag, a mesh model whose whole mesh is drawn close up (or as a part's own form) is drawn from its light copy; the whole mesh comes back in the still picture. With the 13.7 M triangle flagella .glb on the TD session this took a moving picture from 0.20 s to 0.08 s on an RTX 4070. Movies are unchanged.
- **Turning a model about its own axis (2026-12-19)**: a model's settings have Turn about its own axis (by the angle beside it, about its long axis through its middle) and Spin it in this part (the selected part spins the model about its own axis). A part's object move can turn objects around their own long axis (a model's as placed, else the object's longest direction).
- **The view from above stays with its path (2026-12-19)**: the plane and the camera's corner picture of a camera path's view from above no longer stay on in every part: selecting another part, moving the playhead onto another part, playing the movie or opening another step ends it.
- **Continue in ChimeraX… (2026-12-18)**: a part's menu (right-click on the timeline or its row) writes a ChimeraX command file (`continue.cxc`) and the shown structures' surfaces (`.stl`) into a folder beside the movie. Opened in ChimeraX it shows the models and the structures from TomoReveal's camera at the playhead (or the part's last picture), with the same window size, view angle and background, so a movie recorded there starts on TomoReveal's picture. The file ends with the commands to record; add the result back with + Add a part ▸ Video clip…. The tomogram slice is not brought over.
- **Models at 2 Å, fine only where seen (2026-12-18)**: a new atomic model asks for a 2 Å molecular surface. From afar the whole model is drawn only as finely as the picture can show (a long model: no finer than 8 Å), and the 2 Å surface is made in pieces of about 48 Å only where the camera is close enough to see the difference, nearest first; moving on, new pieces are made in the background and the ones made before are kept. Models added before keep their resolution.
- **Turning when zoomed in, like ChimeraX (2026-12-18)**: while everything shown fits in the picture, a drag turns around its middle as before; once zoomed in so that it does not, a drag turns around the point on the surface at the middle of the picture, which stays there. This works for the movie's view, close-ups and steps. A centre set by double-clicking still wins.
- **The view cube turns the step or close-up on screen (2026-12-18)**: its arrows and faces used to turn the movie's main view (every part). On a step or a close-up they now turn that part's own view, one Undo step each.
- **Steps rock, spin and turn (2026-12-18)**: a step's settings have **Camera movement**: after its change the camera turns by an angle, spins or rocks around what it looks at (around the screen's up-down line, like ChimeraX's *turn y*; other axes can be chosen). **Move objects** is no longer offered in a step: a model is moved in the picture instead.
- **Groups of parts with one speed (2026-12-18)**: right-click a part, **Group parts…**: from one part to another, at a speed (200 % = twice as fast). The group shows as a coloured bar over the timeline; click it for 25 %–300 % or **Ungroup**, or change the speed in a grouped part's **Group** row. Parts keep their own lengths; transitions, pauses, steps' changes, card fades and assemblies inside follow the speed (clips play at their own speed).
- **Assembly (2026-12-18)**: **Put together…**, **Take apart…** and **Stop** are one **Assembly** menu in a part's model rows, with the order and the time it takes written under it. The part is made long enough for the whole assembly (its chains, the time between them, and a moment after).
- **Moving cuts start at the structures (2026-12-18)**: a cut that closes in from the edges or sweeps in started at the edge of the whole tomogram, so for most of the part it cut nothing and then everything at once. It now starts just outside the structures it cuts (a cut that also takes the tomogram slice away still starts at the edge, where the slice is). **From a start you set** is no longer offered for new moves (parts that use it keep it).
- **Steps, stage 2: the model moves in a step (2026-12-17)**: while a step is on screen, dragging the model's box (move it, or a corner to resize it) or turning it with the mouse changes the model in that step only; the movie's own place stays. Playing, the model moves, turns and grows there smoothly over **Change takes**, and its box and moving chains go with it. The next step keeps it there; a part that is not a step brings it back to its usual place, smoothly. After a drag the picture shows the step once its change is over.
- **Steps, stage 3: chains and colours per step (2026-12-17)**: a chain's own colour and see-through amount (in a part's **Chains** row) no longer jump at the start of a part: they change smoothly, over **Change takes** in a step and over about a second elsewhere; going from red to blue passes through the colours between. Each part's model row also has **coloured**: as set for the model, by chain, by polymer, rainbow, by element, by B-factor or by hydrophobicity (a .glb: as in the file, one colour or by piece), dissolved between parts like the model's form. A Hold keeps the colours of the part before it, and **Next step** copies them.
- **A model drawn its own way in each part (2026-12-17)**: a part's settings have a row per model, **… as**: as set for the model, as from afar, fine surface, cartoon (ribbons), atoms as sticks or atoms as balls, at any size. Between two parts drawn differently (a cartoon, then sticks) the picture changes smoothly from one to the other; in a step it changes over the whole **Change takes**, with the camera. A Hold right after a part keeps its form, and **Next step** copies it.
- **The middle mouse button no longer jumps (2026-12-17)**: moving the view with the middle button (or a right drag) in a close-up, or in the Hold after it, changed the movie's main view, so the picture jumped back and tilted to the overview's angle. It now moves the close-up itself. In a step, the middle button moves the step's own camera, and the first drag on a new step shows the step's picture, not its change.
- **Rounder atoms, sticks and ribbons close up (2026-12-17)**: balls, sticks and cartoon ribbons get more sides when a model is small enough to draw them quickly, so a zoomed-in model no longer looks faceted.

- **Steps (2026-12-17, stage 1)**: **Next step** (beside **Split**, key **N**, or **Edit ▸ Next step from the selected part**) adds a step after the selected part that starts exactly where it ends, with the same things shown and hidden. While the step is on screen, turning, moving or zooming the view sets the step's own camera, and the movie moves there smoothly over **Change takes** (1.5 s), then holds. The close-up's greying and the model stay. Stage 2 (moving the model per step) and stage 3 (chains and looks per step) follow.

- **Peel away the objects you click (2026-12-17)**: **+ Add a part ▸ Peel away…** offers **Objects I click…**: click the objects (Shift-click: a whole structure), press Esc, and they fade away slowly during the part, showing what is behind them, and stay gone afterwards. Any part's **Move an object** has the same **fade away (peel)** choice, with **Come back at the end**.
- **New close-ups hold still (2026-12-17)**: a close-up added in the window no longer orbits; choose orbit, rock or wiggle in its settings when you want motion. Older projects and the command line are unchanged.

- **A Hold keeps a zoomed-in close-up (2026-12-17)**: a **Hold** right after a close-up now goes on with its last picture. After a push-in (as in **Zoom in to a model**) it zoomed back out, and after a zoom-in that turns the segmentation into a model the segmentation came back. The scale bar shown in the close-up stays too, unless the Hold chooses otherwise.

### Fills: fixes from the review of 3.15.0 (2026-12-23)

- **Cuts take fills away too.** A soft cloud, a solid fill and the tint on the slice are cut like the structures: by boxes,
  half cuts, tilted boxes, slabs and wedges. A cut of only some structures cuts only their fills. "Space around the
  structures" is cut when everything shown is. Movies with a fill and a cut look different from 3.15.0.
- A box cut that starts at the tomogram's edge no longer leaves thin slivers of the walls there (structures too).
- **A fill that can't be made** is tried once, and a message says why; its settings say so too. The other fills are still
  made. Before, it was tried again without end and without a word, and one broken fill stopped them all.
- A fill **between two objects** whose object or file is no longer there is left out, with a message.
- A fill is **made again** when a structure's threshold, the voxel size or a name that matters to it changes. Fills kept
  from 3.15.0 are worked out once more.
- The parts list shows how long a part in a faster or slower group takes in the movie, and the methods text names the right
  seconds for a clip after such a group.

## 3.15.0 (2026-12-22)

New looks (Cel shading, Cartoon, Clay with colour, Pastel poster, Shiny, Painted, Warm–cool, Wax), painted
cross-sections, fills, and everything built on `main` after 3.14.0 (models, chains, morphs, photo mode, search, cuts).

### What older projects notice

- Projects that used the **X-ray** look open in **Soft on black**, with a short note that says so.
- The per-structure style **Cartoon** is now called **Outlined** (the value stored in projects is the same).
- Every other look and movie draws as before. Movie pieces kept for reuse from an earlier version are made again once
  (the picture version went up because X-ray settings now draw differently).
- Projects saved with a new feature (a new look setting, a fill, a cross-section, a morph, chains per part and so on)
  need 3.15.0 or later; older versions name the feature they don't know.


### Stage C: Warm–cool and Wax (PLAN-looks 9.2 and 9.5, branch `release-looks`)

Stage C was cut to these two looks (the user, 2026-12-21); Stipple, Risograph, Iridescent, Ink wash and Linocut are
dropped.

**New:**

- **Warm–cool** (Look step, Lit): surfaces facing the light are warm, those facing away cool, so the shape reads
  clearly without dark shadows. Its light comes from the upper left, a little more from the side than the other looks'.
  Thin outlines in a darker shade of each colour, white background.
- **Wax**: soft light that reaches round the sides with a broad soft sheen, and **Glow**: thin parts (membranes, vesicle
  walls) are drawn lighter and a little paler, as if light shone through them; thick parts stay as they are. The
  thickness behind each point is measured once per surface (on the half-size grid, like the soft shadows) and kept.
  The methods text says thin parts were drawn lighter for illustration.
- Look step ▸ Depth and colour ▸ **Light** offers **warm and cool** and **soft, like wax**; **Glow** shows with the wax
  light (or whenever a glow is set).

**What older projects notice:** nothing; every older look draws as before (`glow` 0).

### Stage B, after the user's check: every fill a soft cloud, see-through fills

**New:**

- **Every fill is a soft cloud** (new default): a see-through cloud in 3D in the fill's colour, denser where there is more
  of it, the structures inside still readable (as easymode shows its segmentations). Each cloud's density follows its
  own thickness, so thin vesicle insides show as well as the whole slab; small insides get a finer grid. Show in 3D still
  offers "Only where cut open" and "Always".
- **Space around the structures** (Structures step ▸ Fills ▸ + Add fill): the session's background label when there is
  one (Dragonfly's "background" is the space around the segmented structures), else the space no structure takes; the
  insides of vesicles, the ER and other organelles left out. A sentence in the methods text says how it was made.
- **Fills shown only where cut open are a see-through tint on the slice**: the slice keeps its density, coloured by the
  fill, with a soft edge.
- A fill of no structure gets its legend row at the end of the legend (when a legend name is typed).

**Fixed:**

- Deleting a fill with "Delete this fill" could crash the window (the page holding the button was rebuilt while its
  click ran).
- A fill's face on the slice lay a voxel above it and was drawn before the camera was set: at an angle it slid against
  the slice's grain.

### Stage B, continued: painted cross-sections and fills (PLAN-looks 8.4–8.6 and Phase 10, branch `release-looks`)

**New:**

- **Painted cross-section** (Movie step ▸ + Add a part ▸ **Painted cross-section**): a part that shows a thin slab of the volume face on and nearly flat, its cut faces painted a little lighter than each structure, membranes solid so their cut is a band, and only a chosen depth behind the cut (**Depth behind the cut**, 30 voxels to begin with) fading into the paper. It is in the Painted look by default and works with any look. A cut's **Cut faces** can now also be **painted, a little lighter**.
- **Fills** (Structures step ▸ **Fills** ▸ **+ Add fill**): the empty space inside or between structures filled with a flat colour, for illustration only. A fill never covers a structure, is never measured and is not part of the segmentation; your files are never changed. Fills are kept in the project as instructions and worked out again when it opens (kept on disk, so only once).
  - **Fill the inside of...**: tick structures (vesicle-like ones are ticked to begin with) and choose how: **Automatic**, or one way by name (closed shapes in 3D, holes in each slice, small gaps bridged, mostly surrounded). The dialog counts the objects first ("205 objects can be filled, 36 cannot"); **Show how each was filled** shows every object from above in the colour of its way, with a key, and a click switches one object's fill on or off.
  - **Fill from a click (seen from above)**: click in empty space and it fills up to the walls (membranes and vesicles); Shift-click adds more to the same fill; drag across an opening to close it. When the space is not closed, the fill is not kept: the place where it ran out is marked and **Close gaps up to 30 nm** tries again.
  - **Fill between two objects**: click two objects; the space between them, as seen from above, is filled with a smooth edge.
  - **Draw a region (seen from above)** and **Whole segmented area**: a wash behind everything.
  - A fill shows **only where the volume is cut open**: at the slice, a cut with faces, or a cross-section (there every lumen in the slab is filled). Above the slice the picture is the same with and without fills. **Show in 3D ▸ Always** draws it as a solid shape (it may hide the structures around it).
  - Its colour is its structure's, paler (it follows the structure's colour), or your own; opacity, **paint texture**, and a **legend** row only when you type a name (it ends in "(illustration)"). A fill fades and hides with its structure in each part and close-up.
  - The methods text says what was filled and how, and that fills are not part of the segmentation.
- The background label of a segmentation (Dragonfly's "background", or a label covering more than half the volume) never counts as a wall for fills. Misspelt vesicle names such as "vescles" count as vesicles (fills, colour families).

**Speed** (montage_tomo, 1920 × 1080, NVIDIA RTX 4070 SUPER, cross-section part): 176 ms without fills, 202 ms with five fills (+26 ms). Filling the inside of five structures (241 objects) takes 3 s the first time.

**Not yet:** fills shown "Always" are drawn as a plain surface (no outlines, soft shadows or close-up of their own); per-part eyes for fills (fills follow their structures); after a flip or "Open smaller", a fill with objects switched off by hand switches them on again.

### New looks, stage B: Painted (PLAN-looks Phase 8, branch `release-looks`)

**New:**

- **Painted**, a new look in the **Drawn** group: watercolour washes (soft colours, dark ones lifted) in two shades, with **cool shadows** (the darker shade turns bluer, the lighter one a little warmer), **paint texture** that stays on the structures while the camera moves, **darker paint at the edges** of each shape, **ink outlines of uneven width**, and warm paper with a faint grain. Membranes are see-through.
- **Colour families**: in Painted, the structures are put into families by their names (membranes; filaments; vesicles and organelles; models) and each family's colours are drawn towards one hue. Look step ▸ Depth and colour ▸ **Colour families ▸ Group automatically**; a structure's own family and the family's colour are in its settings (Structures step ▸ In the look ▸ **Colour family**). A family chosen by hand stays. The families are kept with the project; other looks do not use them.
- **New settings in the Look step** (Depth and colour), shown with Painted and usable with any look once it has paint: **Paint texture**, **Darker at the edges**, **Ink wobble**, **Cool shadows** (with the light in flat steps), **Paper texture** (left out of transparent movies) and **Texture in movies**: the texture stays on the structures, or is painted afresh 8 times a second, which flickers like hand-drawn animation (in the movie, the preview and playback alike).
- **New background**: warm paper. **Paper colour** works with both papers.
- Older looks and projects draw exactly as before (golden frames unchanged).

**Speed** (montage_tomo, 1920 × 1080, NVIDIA RTX 4070 SUPER): Soft 128 ms, Painted 161 ms (+33 ms). Software drawing: Soft 1.22 s, Painted 1.42 s. Filling the Look step's gallery on fili_5_seg now takes about 26 s for 14 looks (1.85 s a look), over the plan's 23.55 s.

### New looks, stage A (PLAN-looks, branch `release-looks`)

**What older projects notice:**

- Projects that used the **X-ray** look open in **Soft on black**, with a short note that says so. A custom look with the X-ray material keeps its other settings.
- The per-structure style **Cartoon** is now called **Outlined** (the look called Cartoon is new). Projects store the same value, so nothing changes in them.
- Nothing else changes: every other look and movie draws as before (golden frames unchanged).

**New:**

- **Five new looks** in the gallery, now grouped under **Lit**, **Drawn** and **Classic**:
  - **Cel shading**: each colour in two or three flat shades, dark outlines in a darker shade of each colour, light from the upper left of the picture whichever way the camera turns.
  - **Cartoon**: bright flat colours in two shades, one shiny spot, bold black outlines thicker round the outside, on sky blue.
  - **Clay with colour**: everything grey clay with deep soft shadows and a soft floor shadow; the structures you tick keep their colour, and what a close-up is about fades into colour. A part can choose what is in colour in it. The methods text says which structures kept their colour.
  - **Pastel poster**: pastel colours in two soft shades, soft outlines in a cool dark ink, far things fading into cream paper.
  - **Shiny**: plastic, jelly (see-through), pearl or metal, a fixed studio reflection; the fastest look (about a third of Soft's time per frame on the graphics card). The materials are drawn by TomoReveal itself.
- **New settings in the Look step**, usable with any look: **Light** (smooth, in flat steps, flat colour, shiny material) with **Steps**, **Softness**, **Darkest step**, **Light from**, **Shiny spot**; **Colours** (their own, pastel, bright, clay) with **Paleness** and **Keep in colour**; **Round the outside** (outlines thicker round the outside); **Soft shadows ▸ In two flat steps**; **Paper colour**; **Round off every structure**. New backgrounds: sky blue, cream paper, warm grey. The outline colour "a dark shade of the background" is a cool ink.
- **A structure's own shiny material** (Structures step ▸ Style ▸ Shiny material), used with the Shiny look.
- **Make movie ▸ Keep the background**: with a Transparent MOV, keeps the background colour and the floor shadow in it.
- Parts can take any of the new looks as their own look; the change blends over like the others.

**After the first check on real sessions (the looks were too alike):**

- **The tomogram slice takes part in the look** (Look step ▸ Tomogram slice ▸ **In this look**): as it is, faintly in the background's colour, in clay, darker, or hidden. Clay draws it in clay, Pastel poster and Cartoon in their background's colour, Shiny darker. The slice's own settings stay as they are.
- **Clay with colour keeps the small structures in colour while none are ticked** (Keep in colour ▸ **Small structures, while none are ticked**): the smallest structures that are not membranes or walls, together at most a fifth of the shown volume; a single structure is always in colour. Before, an overview with nothing ticked was grey from edge to edge. The methods text names them.
- **Grey structures get a colour** (Look step ▸ Depth and colour ▸ **Give grey structures a colour**): structures left grey, white or black in Dragonfly get a colour of their own, each a different one, in Cel shading, Cartoon, Clay, Pastel poster and Shiny. Structures with a colour keep theirs.
- **Outlines keep small objects in colour** (Outlines ▸ **Keep small objects in colour**): on objects too small for the outline, such as ribosomes in an overview, the line goes round the outside only. On in the drawn looks.
- **Cel shading** has stronger steps (darkest step 40 %, hard edges).
- **Pastel poster**: less pale (30 %), medium outlines in an **ink line in each colour** (a dark, cool shade of the colour under the line), and far things fade less.
- Older looks and projects draw exactly as before (golden frames unchanged).

**Fixed:**

- A window warned about a missing font that only another project (opened earlier in the same session) used. It now names only fonts the open project uses.

**Speed** (spin of 60 full HD frames on a 9-million-triangle segmentation, NVIDIA RTX 4070 SUPER, Soft about 128 ms per frame): Cel shading about +34 ms, Cartoon +4 to +12 ms, Pastel poster +34 ms, Clay with colour 74 ms, Shiny 43 ms. After the changes above, on montage_tomo (Soft 114 ms): Pastel poster +34 ms, Cel shading +39 ms, Cartoon +19 ms. Software drawing: every new look is as fast as Soft or faster.

- **Window looks, checked step by step (2026-12-17)**:
  - Text buttons such as **+ Add a part**, **+ Add cut**, the **Draw** tools, **Layout boxes** and **Compact** now have the same rounded look as the other buttons, in light and dark. The menu arrow no longer covers "cut", and buttons that had a "▾" in their text no longer show two arrows.
  - On the dark window, tick boxes and round choice buttons were almost invisible when not ticked. They are now drawn clearly in both themes, also in lists and tables (the model's chains).
  - The settings on the right no longer slide under their scroll bar or scroll sideways when **More settings** is open. A model's zoom-in (with its push-in) and the Slices view fit too.
  - Drop-downs in rows that wrap get the width their text needs ("as in the Structures step" was cut to "as in the Struc"). The close-up's **Vignette** row and the **Codec** box in smaller windows show their whole text.
  - The colour squares in the Structures list were cut off at the bottom; they and other colour buttons keep their size.
  - The model's **Chains** table uses the whole width and shows every chain without scroll bars.
  - Remove and close buttons in the model list, close-up items, the drawn frame and the point panel use the design's icon, not a "✕" letter.
  - Pointing at the number in a number box showed "X: change this setting; the preview follows." instead of the box's own explanation. The number now shows the box's explanation. The light direction, **Slow down at the end** and the path's **Structure** button got their own explanations.
  - Adding a model, flipping or binning no longer says "Your movie is ready to play." again.
  - A new camera path said "...should follow., so it is left out"; it now reads properly.

- **Leftover parts of a removed model**: zoom-ins that still pointed at a removed model (older projects; also the old way such parts were stored) are found, and a message offers **Remove them** (one Undo step; locked parts are left alone). Removing a model now finds every kind of zoom part.
- **Chains that leave between parts**: untick a chain in the next part and a message asks how it goes: **Fade**, **Fly away**, **Shrink** or **Sink** (Fade if you don't choose). **Chains go** in the part's settings changes it later. A chain ticked again comes back the same way, run backwards.
- **Put together / take apart a model, one chain after another** (like a suit of armour closing round its wearer): **Put together…** in a part's chain list opens a list of the chains in the order they come, with the time between two chains and how long each takes; **Take apart…** sends them away in that order. **Stop** removes it.
- **Zoom in much closer in a close-up**: up to 50× (was 4×). Past 4× the camera stops moving in and narrows its view instead, so the picture keeps getting bigger without the camera passing into the model.
- **ChimeraX-like looks for atom models**: **Close up** per chain (surface, ribbon, sticks, balls or hidden) in the chain table, so ribbons and surfaces can be mixed; **Side chains** (residues typed like `A:40-60, B:12`) drawn as sticks; **Label a residue…** (click on the model: an arrow labelled like "Lys 42 (A)"); and in each part, a chain's own **opacity** (see-through chains) and **colour**.
- **One model turning into another (morph)**: **Morph** in a part's settings, from one model to another: during the part the shape flows from the first into the second, moving to the second's place, its colour blending. Before the part only the first is shown, after it only the second.
- Projects that use chains going, assembly, chain looks per part or a morph need this version or later.
- **Stress and bug test of these features** (400 random movies, whole movies made twice, very different model sizes):
  - **Fix: a damaged project** (a number or a word where a list of chains belongs) stopped the whole movie; the damaged setting is now left out.
  - **Fix: a morph in a close-up flowed off the picture**: the close-up framed only the first model. It now frames both (no closer than both fit), and the second model is the one in focus at the end.
  - **Fix: a morph between models of very different sizes** (one 60 times smaller) drew nothing until the second model popped in. Each model is now measured on its own grid; shape and size blend evenly.
  - **The morph is ready about 25 times faster** (a 2-million-triangle model: 1.7 s instead of 40 s; a small one: 0.1 s instead of 4 s), so the window no longer stops at the first morph frame.
  - **Fix: a close-up zoomed past 3–4× could put the camera inside a tall model** (the picture was all wall). The camera now stops at the front of what it frames, and the narrowing view does the rest of the zoom.
  - **Fix: splitting a part started its assembly and morph again** in the second piece; the two pieces now play them exactly as the whole part did.
  - **Fix: removing a model left a morph pointing at it** (Undo brings both back).
  - **The methods text** says that chain moves and morphs are illustrations, not measured or simulated movements.
  - A chain hidden in the movie's first part is simply left out (nothing to leave from).
- **Second round of tests, on real models and a real session** (an AlphaFold model, a 315-chain model with 677,000 atoms, both .glb files including the 13.7-million-triangle flagellum, a Dragonfly session; transparent and layer movies, motion blur, `tomoreveal render`, save and open again):
  - **Fix: a morph from the flagellum never got going**: working out its shape took more than 20 minutes (a soup of atom balls). Dense surfaces are now filled from their points: 1.6 s.
  - **The morph no longer jumps from the detailed model to a smooth blob**: over its first and last tenth, the model itself fades out of (and the next one into) the blend, which rests on it meanwhile.
  - **Fix: after a morph, the first model came back** in the flight into the next part, then faded out again.

- **A Photo button** in the bar at the top (beside Make movie) opens and closes photo mode (also View ▸ Photo mode, Ctrl+Shift+P).
- **A close-up turns and zooms with the mouse**: in a close-up (such as a zoom into a model) dragging the picture turns the close-up's own angle, freely in any direction, and the wheel, + / - and Ctrl + right drag change its own zoom. Before, a drag turned the main view (which the close-up ignored, so it stayed seen from above) and zooming was refused. Each drag is one Undo step; the main view never changes. A close-up with a locked view stays as it is.
- **Clip a model** (like ChimeraX's clip planes): **Clip** in a model's settings adds a cut for that model only, in the selected part: **Box** (a box around it, cutting nothing yet: drag its faces in the picture), **Front half** (the half nearest the camera cut away, so its inside shows) or **Thin slab** (a thin slice through its middle, facing the camera). Each is a cut like any other: it shows in the Cuts list and its settings on the right.
- **Hide chains of a model in some parts only**: each part's settings list the chains (or pieces of a .glb) of every model shown in it, with a tick each; untick a chain to leave it out of that part only. The project then needs this version or later.
- **Fix: the eye of a structure in a locked part** printed an error in the terminal and did nothing; it now says the part is locked (as other changes to a locked part do).
- **A model stays inside the tomogram**: dragging its box stops at the volume's edge, and a model put, turned or sized so that part of its box would be outside is moved back in (and made smaller if it is bigger than the volume), with a message.
- **The model's box is only for editing**: it shows in the window, never in the movie.
- **Fixed: a zoom flew all the way in during the flight, then jumped out and zoomed in again.** The flight now ends where the push-in starts. A zoom into a model frames the model itself (its own surface), so it comes much closer.
- **A model outside the tomogram still shows** (it is drawn from its own surface): no more "outside the volume".
- **Removing a model removes its zoom-in parts** and every mention of it in other parts (Undo brings them back). Before, a zoom part kept pointing at a removed model and zoomed into nothing.
- **Locked parts**: a new model is hidden in them too (it doesn't change how they look). With a model's settings open over a locked part, turning the view gives a free view of its own, so you can move and turn the model without unlocking anything.
- **Fixed: making a model smaller said it was outside the volume**, and the model disappeared. A small model is now placed on every voxel it touches.
- **Fixed: a crash after resizing a model and pressing Undo**: placing the model again in the background started while the panels were still being filled.
- **Move and resize a model's box in the picture**: with the model's settings open, its box shows with dashed edges, corner squares and a ring in the middle. Drag inside it to move the model; drag a corner to make it bigger or smaller. The model and its box follow at once, and each drag is one Undo step. **Size** (in its settings) types the same thing; **Real size** puts it back. A model at any other size is not to scale with the tomogram: the message says so, and so does the methods text.
- **+ Add a part ▸ Zoom into a model**: for each model, **Fades in while zooming** or **Zoom first, then it fades in** (the camera flies in to the box, then the box gives way to the model). **When** in the part's settings switches between the two.
- **The scale bar in a zoom-in**: a zoom-in to a model shows the scale bar, and in any close-up that zooms (push-in) the bar picks a new length as the camera comes closer, so it stays 7–35 % of the picture's width instead of growing across it.
- **+ Add model… puts a box in the scene first**: the new model is left out of every part, so a box its size marks it; the click that follows puts the box there (Shift-click fits the model into the object clicked). The message then offers **Zoom into it**: a close-up in which the model itself appears. Parts added later leave it out too, until you choose otherwise in **In which parts of the movie**.
- **Colour by in some parts only**: when a structure is coloured by a measurement, **Colours in which parts of the movie** (under Colour by) lists the parts with tick boxes and Every part / Only this part / From this part on; elsewhere the structure keeps its own colour, blending at the part's edge.
- **The Make movie tiles** (A talk, A paper, …) no longer have pictures.
- **A camera path through points is laid out from above**: adding one (or switching a path to "moves through points") shows the tomogram seen from above with every structure whole; each click puts a point on the top surface under the mouse ("height: on the top surface"; a typed height still works). While editing from above, the lower left corner shows **what the camera sees at the selected point**. New paths start at zoom 0.5× for all points. The "Add point by clicking in the preview" button is gone (clicking from above does it).
- **New camera path points go on a flat plane at the top**: seen from above, the plane shows faintly over the tomogram with its height, and every click puts a point on it, so all points start at one height. **Points go** in the path's settings switches to the top surface under the mouse, and the height of the plane can be typed.
- **Where a path's camera looks from**: **Looks from** in a path through points: the main view's angle (as before), straight above, an angle you set (tilt and turn), or from behind and above, looking ahead along the path.
- **The camera's corner picture** (editing a path from above) no longer shows the legend or other things on the picture.
- **Placing path points is quicker**: the curve through the points was worked out again for every frame (0.55 s per click with a few points, more with many); now 0.06 s.
- **Text size** for text boxes and arrow labels (Font row, in %). **Spacing and corners** (was "More text settings") names its rows letter spacing, line spacing, room round text and corner roundness. An item's **More** is a drop-down menu.
- **Fix: extra pointers (Point at more) ignored the arrow's look**: a block arrow, or an arrow with another head, now points at the other things the same way.
- **Peel away** is a part of its own in **+ Add a part**, no longer under Close-up. **Cut it open** is no longer offered (a cut from **+ Add cut** does the same and more); parts that use it play as before.
- **Fix: exploding two structures at once could stop the picture** ("'Actor' object has no attribute '_shown_mesh'").
- **Fix: the view from above was blank for a new camera path through points** when the tomogram was hidden in that part of the movie (as it is after the first two parts): the structures were left out of the picture, though clicks still found them. Every structure now shows.
- **Fix: a new path's first clicks could land under a structure**: with no points yet, the view from above showed the part at the playhead, whose slice could cut the structures' tops away.
- **Fix: a part's Tomogram and It changes choices were squeezed to one letter**, and **On the picture** showed "legend: as def"; the names now stand beside their choices. The caption box can no longer be stretched tall.
- **Fix: a "Mean of empty slice" warning** from the soft shadows when a structure's surface was empty.
- **Laying out a camera path through points is easier**: a new path says how to begin; **Draw the path** works straight away (it switches to the view from above itself); **All the same height** puts every point at one height (that of the selected points, or the average of all) so the camera flies level. The height strip under the preview has an axis (slices, and the tomogram's thickness in nm), its numbers are readable on the dark window, and the selected point shows its height. The camera side and angle, which only apply to a path that follows a structure, are no longer shown for a path through points; its **Camera distance** says what it does.
- **Fix: settings that went on in a second line were cut in half** (for example Smooth the path and Update from this view in a camera path's settings); such rows now get the room for all their lines.
- **Camera path points are clicked on a fresh view**: **Add point by clicking in the preview** now shows every structure from the main view, which you can turn and zoom freely without changing any part. Before, the clicks went to the part at the playhead, which could show nothing to click (a card, or a part with everything hidden). **+ Point from this view** takes that fresh view; Esc puts the movie's frame back.
- **How a segmentation turns into a model** in a model's close-up (**How**, under Turns into): **Cross-fade** (as before: one fades out as the other fades in), **Sharpen** (the segmentation becomes the model blurred to the tomogram's detail, in the segmentation's colour, which then sharpens into the model) or **Ghost** (the segmentation stays around the model, see-through, and stays in the legend).
- **Fix: thin structures went almost black in close-ups with the Soft lighting.** The soft screen shadows reached 15 % of the whole tomogram (about 330 nm on a large one), which darkened a 10 nm fibre seen close up; their reach now follows what the camera shows.
- **The close-up's "cross-section sweep" is no longer offered**: a cut that moves through the objects does the same and more. Close-ups that already use it play as before and show it as "cross-section sweep (old)".
- **Fix: a typed voxel size was not doubled at half size** (Data step ▸ Open smaller), so models came out twice too big and the scale bar was wrong. The voxel size is now always one voxel of the tomogram at full size, like the file's value, and half or quarter size scales it along. (A project saved at half size with a value typed for the half-size voxels needs that value halved once.)
- **Binned after import**: under the voxel size, **1× / 2× / 4× / 8×** multiply the file's value, for a tomogram binned after its header was written (a Dragonfly session keeps the unbinned size). A line below says how big the tomogram comes out ("1.5 µm × 2.2 µm and 546 nm thick") and turns red when the thickness is unlikely.
- **Models ▸ From ChimeraX…**: a card with the ChimeraX command to copy (as it looks, as a cartoon, as a surface) and the file to choose; after reading, a note says what was found and offers the command to fix a heavy atoms-as-balls file.
- **Scenes saved from ChimeraX as `.glb`** open as models: in Å, split into pieces by ChimeraX model and colour, named after the models, in the file's colours (vertex or material colours, turned from linear light into screen colours as ChimeraX does); pieces can be highlighted, named and listed in the legend. A heavy file is drawn lighter away from its close-up and in full detail close up. **Same place as** puts a model where another one is (a `.glb` where its PDB is) with a size check.
- **ChimeraX-like colours for atomic models**: by polymer, rainbow (each chain's start to end), by element, by B-factor and by hydrophobicity, beside one colour and by chain. **Chains** in the model's settings: tick chains to highlight them (the others greyed or hidden), name them, and list them in the legend.
- **A box marks a model where it is left out**: in the parts of the movie a model is not in, a see-through box its size and turn (or only its edges, a dot, or nothing: **Where it is left out** in the model's settings) shows where it is, and fades as the model fades in. The segmentation gives the context; the model appears in its close-up. New models start with a box; older projects are unchanged. **Put it where I click…** places a model's middle at a click without fitting.
- **Fix: the model's Close up drop-down was squeezed to one letter** in the settings.
- **The fit stays near your click** when the object is much longer than the structure (a membrane, a long fibre): before, it started in the object's middle, which for a cell's membrane is the empty inside (0 % match). Such a fit shows how much of the structure lies inside the object (the shape match of a small piece of a long object said 12 % for a good fit), and its note no longer suggests a binning error.
- The fit's size note adds a hint when the structure and the object differ by about 2×, 3×, 4× or 8×: the tomogram may have been binned after import, so check its voxel size (Data step, Scale).

- **Fit a structure into the object you click**: after **+ Add model…** (a PDB, mmCIF, map or mesh from anywhere; no coordinates needed), click the segmented object it belongs to and it is fitted in by shape. Its settings show the match, a note when the sizes differ, the other good fits (Fit 1 / 2 / 3), End for end and Fit again; moving it by hand still works.

The things put off during PLAN-3.7, built from their mock-ups:

- **Drag a cut in the picture**: a selected cut shows handles over the preview; drag a box's faces, a plane's point along its direction, Shift-drag the whole box. The numbers follow; one Undo step per drag.
- **Solid cut faces**: a cut's **Cut faces** can be **solid**: the opening is closed with a flat face a little darker than the structure (a hollow one shows a ring). Drawn at once, also while the cut moves.
- **Export and import parts** (`.trparts`): right-click a part ▸ **Export parts…**; **File ▸ Import parts…** or drop the file on the window. Structures matched by key, name or colour; positions the same, scaled to this tomogram, or relative to the clip box; the look kept or taken.
- **Lift out** and **Explode** in **Move an object**: objects rise out of the tomogram, turn and come back (a soft shadow on the slice below), or every object moves away from the middle and back.
- **The inset**: a slice crop can show a zoomed-in picture of itself in a corner box, with lines to it.
- **Slide along any angle**: a tilted plane sweeps through the tomogram (the slice resampled on it), set by typed angles or the camera's direction.

From your requests of 2026-12-13:

- **Zooming with the mouse wheel no longer lags** on large segmentations: each wheel step looked for the point under the mouse by testing every triangle (about a quarter of a second per step with several million triangles); it now uses a lookup kept per surface.
- **See-through in one part only**: the Movie step's list under the outline of parts has an opacity box per structure for the selected part (a share of its opacity in the movie; 100 % = as in the rest of the movie). It fades in and out at the part's edges, like hiding.
- **Cuts for moments of the movie, the clip box for all of it**: a cut added while a part is selected is on in that part only (a part's **Cuts in this part** adds it to other parts; the cut's own **In the movie** row: every part, or chosen parts). The clip box is the first entry of the Cuts list, **Whole movie (clip box)**, with its settings on the right; the Data step points to it. **Slices in the movie** stays in the Data step.
- **+ Add cut** offers **Box**, **Half: cut away one side**, **Thin slab** and **Wedge**. A box can be **tilted** (around X, then around Z), so planes and slabs at any angle are boxes; a tilted box's sides at the tomogram's edge stay open. Older plane and slab cuts still work.
- **Draw a box on the picture...** (+ Add cut): frame a spot in the preview and it is cut away, in the selected part; Keep on the right turns it into "keep only this spot".
- **Photo mode** (View ▸ Photo mode, Ctrl+Shift+P): the picture fills the window; turn and zoom, then **Space** (or Take picture) saves a picture at once, numbered in one folder, with the photo settings (format, size, dpi, transparent background). **Slice behind** shows any slice of the tomogram (along Z, X or Y) behind the structures. **Esc** leaves and puts the movie's camera back, unless **Keep this view for the movie** is ticked.
- **Photo mode's Slice behind is a backdrop**: the chosen slice (any number, along Z, X or Y) is drawn behind every structure, from any angle.
- **Colour brightness** and **Colour strength** of the structures (Look step ▸ Depth and colour): lighter or darker, stronger or greyer, for the whole movie.
- A part's tomogram row now says **It changes: quickly, at the start of the part, in … s** or **slowly, across the whole part** (was "Change over the first / over the whole part").
- **Search** (Edit ▸ Find…, Ctrl+F, the field in the top bar): parts, structures, cuts, labels, models, commands and settings; choosing one goes there (a setting is unfolded, scrolled to and highlighted).
- **Picking objects is quicker** on large segmentations (a click went through every triangle).
- **Models from close up**: a model's **Close up** row chooses what it turns into once it fills enough of the picture: a **fine surface** (2.5 Å), a **cartoon** of ribbons (helices and strands, from the file's records or the backbone) or every atom (**sticks** or **balls**). It is made the first time you come close (in the background in the window), then kept. **Turn with the mouse**: a left drag turns the model itself, as in ChimeraX.
- **Drawing or clicking something new shows a fresh view**: + Add a part ▸ Close-up ▸ a region I draw, an object I click and Turn an object, and + Add cut ▸ Draw a box on the picture no longer draw on the part at the playhead. The picture shows every structure with none of a part's effects (a region of the slice: that slice alone, from the top); turning and zooming it changes no part and not the main view. Esc puts the movie's frame back.
- **One slice, zoomed in** and **Close-up ▸ a region of the slice I draw** are one entry: + Add a part ▸ **One slice, zoomed in** asks you to draw the area on the slice (alone, from the top, on a fresh view); the camera flies in and that area fills the picture.
- **XYZ axes beside the view cube**: the tomogram's X, Y and Z arrows are a larger marker of their own next to the cube (View ▸ **XYZ axes** shows or hides it; with it off they are drawn in the cube as before; with the cube off they stay in the corner).
- **From the segmentation to the high-resolution model**: a model's **Lay along a filament…** (Place row) puts it on a filament you click, its longest direction along the filament and its middle on the filament's middle line. + Add a part ▸ Close-up ▸ **zoom in to <model>: the segmentation turns into it** adds a close-up that flies in from far away while that filament fades out and the model fades in (an atomic model shows as a cartoon close up). It is seen from a side where nothing stands in front of it (else the other structures are see-through in that part); the model is in that part only (its tick boxes change that). In the part's settings, **Turns into** shows what fades and when (starts at / done at), and **Keep both** stops it.
- Fixed: a close-up's **camera push-in** did not move in with a freely turned view (new projects): the camera stayed where it started.
- **Cuts and Models are in the Movie step**, under the parts (+ Add cut, the clip box, + Add model…); their settings stay on the right.
- **Which parts a model is in**: a list of the parts with a tick box each (was a drop-down), buttons **Every part**, **Only part N** and **From part N on** (N = the part selected on the timeline), and a sentence saying where it is ("The model is in parts 3 to 6 only. It fades in and out where it starts and stops.").
- Fixed: the settings of an older plane or slab cut could not be opened (an error instead of the page); a cut that took a whole structure away stopped the picture when soft shadows were on.

- **`tomoreveal render` on a computer without a screen** (for example over ssh) now draws on the graphics card when it can draw without a window, as fast as with a screen (8 ms instead of about 60 ms per HD frame on the demo); otherwise on the processor, and it says so. `--headless` still means the processor.

## 3.14.0 (2026-12-09)

### Make again only what changed (PLAN-3.7 Phase 16)

- **Edit ▸ Preferences ▸ Making movies ▸ Reuse unchanged parts of a movie** (off at first): each part of a movie is kept as a finished piece (parts longer than 300 frames in pieces of 300 frames), and after a change only the changed parts and the transitions next to them are made again; the pieces are joined without encoding them again. A piece is reused only when everything that changes its pictures is the same. The frames match a movie made from the start, frame for frame.
- **Pieces kept** (5, 20 or 50 GB, or no limit; the pieces used longest ago go first), **Folder** (TomoReveal's own, or one you choose), **Clear now**, and **File ▸ Clear the movie cache…**.
- The Make movie page says which parts are reused; at the end, how many frames were made and how many reused.

### The movie of a saved project from the command line (PLAN-3.7 Phase 17)

- `tomoreveal render project.tomoreveal` makes the movie that Make movie makes in the window (the same frames), with its settings and methods files, without opening the window. `-o`, `--quality saved/draft/hd/4k`, `--format`, `--parts 2-4`, `--reuse`, `--frames-dir`, `--data-folder` (where moved data files are), `--headless`; several projects in one command are made one after the other.
- Movies are made a little faster: the frames go to the video encoder from a background thread while the next frame is drawn (about 10 % faster with the graphics card, 5 % on the processor).

### From your first try

- **Back to the middle**: after you double-click a structure to turn around it, a button beside the view cube (and in the message) turns around the middle again, as **C** does.
- **Models in some parts only**: a model's settings have **Shown in**, a list of the parts with a tick each (the same as its eye in each part).
- **A part's Tomogram row says what it does**: "as in the Look step (shown)", a **Change** row (over the first … s, or over the whole part) and a line such as "From part 2 (hidden) to shown, over 3 s"; the Change row is greyed out when it can't act (first part, same look as before, right after a close-up).
- **Fly-throughs**: structures fading near the camera no longer flicker (the fades are smooth over time), a fade still on at the end eases out over 0.6 s instead of jumping back, and the legend keeps those structures' rows (no rows closing and moving while the camera passes).

## 3.13.0 (2026-12-09)

### What older projects notice

Nothing: their movies and pictures are unchanged. A project with a model or a video clip can't be opened by TomoReveal 3.12.0 or older: it says it needs a newer TomoReveal instead of leaving the model out. Reading PDB and mmCIF files needs the package gemmi (now in `environment.yml`): run `conda env update -n tomoreveal -f environment.yml` once after updating.

### Models (Phase 14)

- **Data step ▸ Models ▸ + Add model…**: an atomic model (`.pdb`, `.cif`), a density map (`.map`, `.mrc`, `.ccp4`, `.map.gz`) or a mesh (`.obj`, `.stl`, `.ply`, `.vtk`) you have. Click a spot on a structure and the model stands on its surface there (Shift-click: just put it there).
- A model is one more structure: a Structures row, a legend row, eyes per part, close-ups, arrows, cuts, object turns and surface styles.
- Drawn from its own surface (molecular surface at a resolution, backbone tube, atoms as balls; a map at a contour level), in Å scaled by the voxel size; one colour or by chain. Position and rotation can be typed.
- A flip mirrors the model's place, never the model, so a protein keeps its hand. The project keeps the file's path (found again when moved), and the methods file names it.

### Clips (Phase 15)

- **Right-click a part ▸ Export as a clip…**: one part or a stretch of parts saved as a high-quality MP4 (made like a movie, with progress and Cancel), with or without the labels, plus a small `name.clip.json` saying where it came from.
- **+ Add part ▸ Video clip…**: any movie file (MP4, MOV, M4V, AVI, MKV, WebM, MPEG) as a part of the movie. It plays at its own speed; **Fit** (the whole clip, bands in the background colour) or **fill** (edges cut off); this movie's legend, scale bar, slice number and captions are hidden over it unless you choose to show them. Your arrows and text can go on top.
- On the timeline a clip shows small pictures of its frames; drag its left or right end to use less of it (or type **from** and **to**). Split cuts it in two, Join puts it back; fades in and out, and a cut, dissolve or fade to black into the next part.
- The project keeps the clip's path (found again when moved), never the video. The methods file says which seconds are a clip and, from its note, which project it came from.

## 3.12.0 (2026-12-09)

### What older projects notice

Nothing: their movies and pictures are unchanged (texts without a chosen font or styled words are drawn exactly as before). A project using any of the new settings below (mesh styles, colours from a measurement, fonts, styled words, fills, block arrows, other arrowheads, filled arrow bodies) can't be opened by TomoReveal 3.11.0 or older: it says it needs a newer TomoReveal instead of drawing plain surfaces and plain text.

### Mesh styles (Phase 12)

- A structure's **Style** (Structures step) can be **Mesh** (the surface's triangles as lines), **Mesh over surface** (lines over a see-through surface) or **Square mesh** (lines where the surface crosses evenly spaced planes along X, Y and Z), with line width, colour and spacing ("auto" is about a twelfth of a typical object). Lines on the far side, and on the inner wall of hollow objects, are left out. Mesh styles have no soft shadows and no outline.
- A part can give a structure its own style (**Look and effects in this part ▸ Style of**); it blends in at the part's start. Saved looks keep the structures' styles by name; **Open smaller** keeps the spacing in nm.

### Colour by a measurement (Phase 12)

- **Colour by**: height (Z), distance to another structure (within N nm, to its nearest surface), curvature, or the size of each object (diameter or volume); ramps viridis, cividis or magma, reversible. The colours go under the soft shadows.
- **Colour key**: a new label (Labels step), under the legend by default, one bar per coloured structure with the measurement and units. The methods file says what the colours show.

### Shapes and arrows (Phase 13)

- Ellipses and rectangles can have a see-through **Fill** (colour wheel, opacity).
- Arrow shape **Block arrow** (sized by the width and head settings, with its own edge); arrowheads **triangle**, **open V**, **concave**, **round dot**, **bar**.
- Curved and freehand arrows can be drawn as a **filled body** that widens from the tail to the head.

### Text (Phase 13)

- **Styled words**: B / I / x² / x₂ (and Ctrl+B / Ctrl+I) style the selected words of text boxes, arrow labels, captions, the title, card texts and structure names (the legend follows), for italic species names, nm² and CO₂.
- **Fonts**: TomoReveal's own, the common fonts on this computer, or **More fonts…** (every font, with a search box), for text boxes, arrow labels, cards, the legend, slice number, scale bar, title, captions and colour key. The fonts are found once and remembered; a project's font missing on another computer is replaced by TomoReveal's own, and the window says so once.
- Underline, strike-through, an outline round the letters, a shadow, letter and line spacing, and a text box's padding and corner roundness.

## 3.11.0 (2026-12-08)

### What older projects notice

Nothing: their movies and pictures are unchanged. A project using any of the new settings below (cuts, slides along X or Y, peel away, a slice region or crop, slice thickness, moving objects, structures that shrink, sink or pop) can't be opened by TomoReveal 3.10.0 or older: it says it needs a newer TomoReveal instead of showing something different.

### Cuts (10.1)

- **Structures step ▸ Cuts ▸ + Add cut**: a box, a plane, a slab or a wedge, cutting everything or only the structures you tick (cut the outer membrane open and keep the proteins whole). Keep the inside or the outside; set it by typed numbers; a dashed frame shows it in the preview.
- **Cuts in this part** (a part's settings) switches each cut on or off for that part.
- Boxes are drawn as quickly as the clip box (they merge with it); the other cuts are worked out once on the processor.

### Reveals (10.2)

- **Slide along X or Y**: a slide can move a side section of the tomogram across the volume instead of the slice along Z, revealing the structures behind it. Its slice numbers count along that axis (flips and "Open smaller" keep them on the same section); the slice label says "x 120/256". The Slices view stays on Z and says so.
- **Moving cuts**: in a part's settings each cut can grow from nothing, close in from the edges, sweep in from the edge, or move from a start you set, gently or steadily. It waits at its start before the part and stays where it ended afterwards.
- **+ Add a part ▸ Reveal**: slide back (as before), a wall sweeping along X or Y, walls closing in, a box opening.
- A project with a slide along X or Y can't be opened by TomoReveal 3.10.0 or older.

### Reveal the inside (10.3)

- **Close-up ▸ Cut it open…** (and a button in a close-up's settings): a quarter, the top quarter or the near half of a structure, or of just the objects in focus, is cut away on the side facing the camera, opening while the part plays or already open. The cut stays inside a box around what is opened, so the rest stays whole.
- Objects in focus of a close-up are now cut like their structure (10.1 left them whole).
- **Close-up ▸ Peel away…**: a structure fades away slowly over a whole part. A project with one can't be opened by TomoReveal 3.10.0 or older.

### A region of the slice (10.5)

- **Close-up ▸ a region of the slice I draw…**: a close-up part of a region of the tomogram slice (drawn in the preview, or typed), filling the picture, seen from the top, with a scale bar.
- **Slice crop** (any part): the slice only inside a frame; outside it hidden, dimmed or blurred, with an optional outline.
- Projects with either can't be opened by TomoReveal 3.10.0 or older. Flips and "Open smaller" keep them on the same place.

### Slice thickness (10.6)

- **Look step ▸ Slice thickness**: the mean of 3, 5, 7 or 9 neighbouring slices (less noise), in the Slices view, the preview and movies; a part can choose its own. The methods text states it. Projects using it can't be opened by TomoReveal 3.10.0 or older.

### Cut faces (10.4)

- A cut's **Cut faces** can be **pale inside**: what it opens is drawn inside in a pale tint of the structure's colour (quick, also while the cut moves). Solid caps (filled cut faces) come later.

### Turning single objects (Phase 11)

- **Move an object** (a close-up's, overview's or hold's settings): pick one or more objects (or whole structures) in the preview; they turn, spin, rock or wobble around Z, X or Y through their middle while the camera and everything else stay still. A turn leaves them turned in the parts after it.
- **Cut in half, facing the camera**: a plane fixed to the objects, so the cut piece turns with its pale inside showing.
- **+ Add a part ▸ Close-up ▸ Turn an object…**: click an object; a close-up in which it turns once.
- Arrows and text pinned to a moving object follow it. Moving objects are drawn without soft shadows.
- **Hidden ones go by** (any part that hides structures): fade (as always), shrink, sink into the slice, or pop; coming back is the same backwards.
- Projects using either can't be opened by TomoReveal 3.10.0 or older.

## 3.10.0 (2026-12-08)

### What older projects notice

Nothing: no project has locks, split parts or the new camera moves yet, and all play as before. Older versions open a project with locks and simply ignore them. A project with split parts, a camera move older versions don't know (Turn, Wobble, Bank, a close-up turning around another axis, more than one turn or swing) or a clicked turning centre can't be opened by TomoReveal 3.9.0 or older (they say it needs a newer TomoReveal) instead of playing it wrong. A spin or rock around Z, X, Y or the screen's up-down line is written as before, so older versions still play it.

Two things are different when you work on an older project, without changing its movie:

- **Every movie now has two more files beside it**, `name_methods.txt` and `name_settings.json`. The "Replace?" question lists them when they are there already.
- **Dragging a camera path point** now moves it on the plane facing you (hold X, Y or Z for one axis, Alt for nearer or further). Before, it moved parallel to the slice.

### Camera moves (Phase 9)

- **Overviews and close-ups have the same Camera movement choices**: still, **Turn** (by an angle, then stop: the next part starts from the turned view), **Spin** (one or more whole turns, either way round), **Rock** (back and forth, once or more), **Wobble** (the axis circles slowly, like a coin settling) and **Bank** (the picture tilts around the viewing direction and comes back). Close-ups keep Wiggle; their "orbit around it" is now Spin around Z (it plays as before).
- **Axis**: the tomogram's Z, X or Y, the screen's up-down or side-to-side line, the viewing direction, the close-up object's own long axis, or a direction of your own (typed, or two clicks on the picture).
- **Centre**: the middle of what is shown, the whole tomogram, the close-up's objects, or a point you click.
- Turns around any axis but Z keep one distance, so nothing leaves the picture and the size stays steady; Z turns keep "Keep the size steady" as before. Close-ups can start gently.
- Fixed: the second piece of a split part chose its own scale bar length; it now keeps the whole part's.

### Camera path points (Phase 9.3)

- **A table of the points** (x, y, z in voxels or nm, time to the next point, stop here): type a number and the path changes. The selected point's stop time, speed, zoom, field of view and description sit under it.
- **+ Point from this view** (P): move around until the view is right, then press it; the point goes after the selected one. **Update from this view** (U) gives the selected point the view on screen. **Delete** (or the Delete key with the picture selected) removes the selected points.
- **Click the line between two points** to put a new point there (a "+" shows where).
- **Dragging a point** now moves it on the plane facing you, so it never jumps nearer or further; hold **X**, **Y** or **Z** to move it along that axis only, **Alt** to move it nearer or further. Before, it moved parallel to the slice and Alt moved it up and down.
- **Ctrl+click** selects several points; dragging one moves them together, and **Height** lifts or lowers them together.
- **Reverse**, **Even out speeds** and **Smooth the path** (less to more) change the whole path. Each change is one Undo step.

### Fly-through (Phase 9.4)

- **+ Add part ▸ Camera path ▸ Fly-through...**: the camera flies from outside into the tomogram (from the front, the side or above) through **the widest gap** between the structures, or through the middle; it stops inside at the middle or flies on and out the other side, on a gentle curve or a straight line. It becomes an ordinary path through points, so every point can be changed afterwards.
- **Fade structures the camera passes through** (in the fly-through and in every path through points): a structure fades out as the camera comes close to it and comes back once the camera has passed. The whole structure fades, not only the piece near the camera.

### Rotation axis (Phase 9.5)

- **View ▸ Show rotation axis** now draws the axis of every camera movement of overviews and close-ups (turn, spin, rock, wobble, bank; any axis, also the object's own and your own direction), through the move's centre. An axis pointing straight at you shows as a ring.

### Locking

- **Lock a part**: the padlock above its settings, on its timeline block, or right-click its line ▸ Lock. Its settings, timing and length, its view, and the arrows and text shown only in it stay as they are; it can't be moved, trimmed, split or deleted. Structure colours, the look and the order still apply to it, and the window says so when they do.
- **Lock an arrow, text box, shape or label** (right-click ▸ Lock): it can be selected but not moved or changed; a small padlock beside it in the preview.
- **Edit ▸ Lock all parts / Unlock all.**
- Locking and unlocking are undo steps, and undoing an older change never changes a part that is still locked.

### Splitting

- **Split anything, anywhere**: slides, holds, overviews (still, rocking, spinning around any axis) and close-ups (orbit, rock, wiggle, push in, effects) split at the playhead (S, or right-click ▸ Split at the playhead). The two pieces play exactly as the whole part did; the second carries on with no flight or pause. Before, only slides and holds could be split, and the first half stopped abruptly at the cut.
- A piece can be made longer or shorter; changing how it moves asks: Change both halves, or Make this a part of its own.
- **Join with the next part** (right-click) makes two pieces one part again, with their arrows and text.
- During a camera flight, Split first moves the playhead to the nearest end of the flight.
- **Split an arrow's or text box's bar** on the timeline: right-click ▸ Split here.

### A methods paragraph with every movie

- Next to `name.mp4`, every movie (from the window, the command line and the browser) now writes `name_methods.txt`, a paragraph for a paper's methods section filled in from the project, and `name_settings.json`: every setting, the TomoReveal version and the input files with their size and checksum. A value that isn't known is left blank (`____`), never guessed; a sentence about something the movie doesn't use is left out.
- The "Replace?" question before a movie lists these two files too when they are there already.

## 3.9.0 (2026-12-07)

### What older projects notice

- **Nothing in their movies**: older projects play exactly as before.
- **In the window they turn upright, as before**, until you choose **View ▸ Turning ▸ Free**. Two things change for them while you move around: the view now turns around the middle of the segmentation you see, not around the point in the middle of the picture (**View ▸ Turn around ▸ the middle of the picture** brings back the old way), and the Tilt bar goes to 180° (from below). Zooming with the mouse or the keys while a close-up is on screen no longer jumps to the overview.
- TomoReveal 3.8.0 and older open a project with free views and show the nearest upright view instead (no roll, never from below).
- A project that uses one of the new features (an order of the structures, removed structures, a legend order of its own, labels in places of their own) can't be opened by TomoReveal 3.8.0 or older: they say it was saved by a newer TomoReveal, instead of playing it wrongly. From now on, a project that needs something this version doesn't know says which feature.

### Turning freely

- **Turn like a ball** (new projects): drag down past the side to see the tomogram from below, drag near the edge of the picture to roll it. Hold **X**, **Y** or **Z** while dragging to turn around one of the tomogram's axes only, **R** to roll only, **Ctrl** for 15° steps. Keys: Shift + arrows turn 15°, Ctrl + Shift + ← / → roll, Ctrl + 1 / 3 / 7 look from the back, the other side and below, 5 from the other side.
- **The turning centre** is the middle of the segmentation you see, so zooming over the slice and then turning no longer swings everything around a point on the bottom slice. Double-click a structure to turn around it; **C** goes back to the middle. A marker shows the centre while you turn.
- **The view cube** in the corner of the preview: click a face, edge or corner to look from there, use its arrows to turn by 90° and roll, or drag it. A small X / Y / Z marker shows the tomogram's axes and lights up the one you hold. Typed angles (**X**, **Y**, **Z**, **Roll**) under Main view and in a part's own view.
- **View ▸ Turning** (Free / Upright), **View ▸ Straighten** (Z upright again, keeping where you look from), **View ▸ View cube**, **View ▸ Show the box while turning**.
- Every place that takes the current view keeps the whole turn: Use this view, View from here, Lock the view, a close-up's view. The movie follows free views exactly (overviews, rocks and spins, close-ups, flights between parts).
- **No zooming in a close-up**: the wheel, + / − and Ctrl + right drag say that a close-up's zoom is set in its settings (with **Open settings**), instead of changing the main view and jumping back to the overview.

### The Movie step

- **+ Add a part** is one drop-down menu with a small picture for each kind of part, instead of the gallery of tiles. Close-up, Camera path and Card have submenus; a kind that can't be used now is greyed out and says why.

### The default movie

- **After slide up and slide back, only the segmentation.** In a new project, the parts after the first two (the overview) hide the tomogram: it fades out over half a second at the start of the overview. To show it again, select the part and set Tomogram to "as default". Opened projects and the command line's movie are unchanged.

### Structures

- **One order for the structures**: right-click a structure ▸ Move up / down / to top / to bottom (Alt+↑ / Alt+↓), or Sort all by name, by size or as in the file. The legend, lists and menus follow it.
- **Remove a structure from the project** (right-click ▸ Remove from this project...; several at once after Ctrl- or Shift-clicking their rows). It leaves the movie, the legend and every list, and no surface is made for it; your files are not changed. Removed (n) at the foot of the list brings it back. The dialog says first what uses it.

### Labels

- **A part can have its own label places**: Changes apply to: this part, then drag a label or choose its Place (nine places). Every label can do this: legend, slice number, scale bar, title, captions and the orientation marker. Labels glide to their new place during the transition.
- **The legend's own order**, and structures left out of the legend (still shown in the picture).

## 3.8.0 (2026-12-07)

### What older projects notice

Projects from 3.7 and earlier open and play as before, with these exceptions, which change some movies on purpose:

- **Structures that fade in or out** (the eye in one part, or a close-up hiding the others) now take their soft shadows and outlines with them smoothly. Before, the shadows on nearby structures and the outline jumped at the start or the end of the fade. Movies with such fades in the Soft, Glass, Ceramic or X-ray looks change in those frames only.
- **Flat sheets in close-ups**: a close-up of objects drawn as a flat sheet now shows the sheet, cut out around the objects, also when the part has its own "Smoother membranes". Before, it fell back to the ordinary surface.
- **Soft shadows left over from another part** no longer appear in a movie made with the playhead in a close-up.
- The legend keeps the place of hidden rows in older projects (**Empty rows: keep the place**), so their movies don't change; new projects close the gap.

Everything else draws exactly the same frames as before.

### A faster window

- While you turn the view, scrub the timeline or drag a camera slider, the picture follows the mouse as a quick rough picture in your look; the full picture comes a moment after you stop. Only the newest picture is drawn, so the window never falls behind.
- Frames you have seen are kept: scrubbing back over them, or playing a part again, shows them at once.
- **Edit ▸ Preferences...**: While moving (rough picture in the same look, in the Classic look, or the full picture), Full picture after, Frames kept, and Picture effects.
- With an NVIDIA graphics card: the outlines, depth fade, background blur and vignette of the preview can be worked out on the card (install CuPy; see the README). Movies are always made on the processor and stay the same.
- Pictures with outlines no longer send every surface to the graphics card again: on a large session (9 million triangles) a full Soft picture takes 0.014 s instead of 0.30 s, and turning the view gives 62 pictures a second instead of 4.
- On the graphics card, pictures no longer wait for the screen's refresh, and the tomogram slice is sent to the card only when it changes.
- Soft shadows are worked out in the background: right after a change the structures show without them for a moment.
- The Slices view in 3D steps through slices with rough pictures and uses the preview's smoothing.

### Long jobs

- Loading, **Size: half / quarter** and flat sheets show their progress with **Cancel**; cancelling leaves everything as it was.
- Flat sheets are made in a helper process and are 1.7 to 2 times faster. A sheet that runs out of memory gives a message instead of closing TomoReveal, and a sheet that may need more memory than is free asks first (make it at half size, make it anyway, or cancel).
- A part can draw its membranes as flat sheets (**Look and effects in this part ▸ Smoother membranes: flat sheet**); the picture shows the usual surface until they are ready, and Make movie waits for them.
- Large sessions open faster and use less memory: MRC files are read once without a copy, surfaces skip a slow step that changed nothing, and VTK uses every processor core (the largest test session: 10.0 s → 6.4 s).

### The legend

- When a structure is hidden in a part, its legend row fades and the rows below slide up over the same half second (**Empty rows: close the gap**, the default for new projects).

## 3.7.1 (2026-12-06)

Fixes from a quality check of 3.7.0 (damaged files, full disks, folders that can't be written).

- **A damaged Dragonfly session can no longer fill the computer's memory.** A damaged name list could claim a label number in the billions, and loading then took about 1.7 GB more memory every second. Sizes written in a session are now checked against the file before anything is read, and a session too big for the free memory gets a message saying so.
- **Plain messages when a movie can't be written**: a folder you aren't allowed to write into, a full disk, or FFmpeg missing or stopping. The window showed "[Errno 13] Permission denied" and the command line printed a Python error listing.
- **Empty, cut-off or text files** given as a tomogram or segmentation get a plain message instead of "ValueError: ...".
- Messages about damaged sessions no longer end in technical words such as "(ParseError: ...)".
- The Make movie page no longer shows "Estimated file sizes" with nothing under it; it says the sizes are worked out in a moment.

## 3.7.0 (2026-12-05)

### A new window, in six steps

The window was redesigned by DcShepherd. Movies are unchanged: the same settings make the same frames, and projects from 3.6 open as they were.

- **Six steps on a rail** replace the tabs: **Data**, **Structures**, **Movie**, **Look**, **Labels** and **Make movie**. Each has a page on the left with what it offers and **Next** at its foot. Every step can be opened at any time once data is loaded; a tick marks a step that is done, "!" one that needs attention, and a number the things that stop the movie.
- **The settings of what you select are on the right of the picture**: a part (from the timeline or the outline), a structure, a file, a label or arrow, the look, or Make movie. When nothing is selected, the picture takes the room. One thing is selected at a time.
- **The picture and the slices**: **Movie / Slices** above the picture; the Explore tab is now the Slices view, with its settings on the right.
- **The timeline** runs along the whole width of the window. An app bar at the top has the project's name, Undo, Redo, the light / dark button and **Make movie**.

### The steps

- **Data**: **Add files...** (its ▾ has Add tomogram, Add segmentation and Try demo data); a click on a file shows its settings (rename, use as, **Remove**, which asks first). The settings of the data: **Scale** (voxel size), **Orientation** (flip), **Size**, and **Keep only a part** (the clip box and **Slices in the movie**). **Start over** is File ▸ New.
- **Structures**: one row each (eye, colour, name, size) and **All structures** above them; a click shows the structure's settings in sections Appearance, Surface, Style and In the look, with its name, colour and **Add close-up**.
- **Movie**: **Add a part** is a gallery of pictures (Slide up, Reveal, Overview, Close-up, Close-up of what I click, View from here, One slice, Camera path, Hold, Card); a tile that can't be used says why. The outline lists the parts (colour, number, name, length, switch); right-click for Duplicate, Move, Delete. **Reset to the default movie** is in the ⋮ menu; Main view is folded at the foot.
- **Look**: one gallery of every look, drawn from your own data, then **My looks** with **Save this look...** (deleting one asks first), then the background as one row of swatches. The settings are on the right in sections Membranes, Shadows, Outlines, Lighting, Depth and colour, Vignette, Tomogram slice and Preview quality.
- **Labels**: six rows with a switch each (legend, slice number, scale bar, title, captions, orientation marker); a click shows the item's size, position and options. **+ Add arrow**, **+ Add text** and one short row per arrow or text; its settings are on the right. Items clicked in the picture are selected the same way.
- **Make movie**: say what the movie is for (**A talk**, **A paper**, **Over a slide**, **Video editing**, **A quick look**; more than one at once), then name and folder. On the right: a check list (parts, voxel size, surfaces and paths ready, the file can be saved), the estimated sizes, **Make movie**, and **Quality details**. When it is saved, the picture area shows **Your movie is saved** with **Play movie** and **Show folder**.

### Guidance

- Messages appear for a moment at the bottom of the picture, some with a button (Play); they no longer move the picture. While a click in the picture chooses something, a banner at its top says what for (Esc ends it). The first time a step is opened, a card says what it is for; closed cards stay closed for the project. A caution card warns about a voxel size that can't be right.
- The empty window shows **Add files** and **Try demo data**, and where to drop files.
- **One undo for everything**: **Edit ▸ Undo / Redo** (Ctrl+Z works wherever the focus is, except in a text field), also for view changes; **Split**, **Duplicate** and **Delete** are in the Edit menu too.

### The look of the window

- Colours, corners and sizes come from the design (light and dark). Buttons are filled, tonal, outlined or text; the main button of a screen is larger. Icons are drawn by TomoReveal itself (no icon files are downloaded).
- Switches in the rows of labels and parts, sliders with a 12-pixel track and a slim handle, a wavy progress bar while a movie is made, and a turning shape on the picture while files are read. Main buttons round their corners again after a press.
- **View ▸ Less motion** makes every movement instant. The theme button at the top right switches between light and dark; View ▸ Theme still has System.

### The graphics card

- When the NVIDIA graphics card can't be used because its driver was updated while the computer was running (Ubuntu installs such updates by itself), TomoReveal says to restart the computer: in a message, in **Help ▸ Performance** and in `tomoreveal --diagnose`.
- Graphics built into the processor are called that ("the graphics built into your AMD Ryzen 9 9900X 12-Core Processor"), no longer "fast".

### Fixes

- A message that wrapped to two lines moved the picture, also in the middle of a drag.
- **Undo and Redo at the top of the window** worked while a movie was being made (the Edit menu's did not). They changed the settings under the movie, and the Make movie step was then ticked as done for settings the movie was not made with. Every Undo is now greyed out until the movie is finished or cancelled.
- **The settings on the right fit their 360 pixels.** A card, a camera path and the Slices view needed up to 570 pixels and had to be scrolled sideways. Rows of settings now go on in a second line when there is no room.

## 3.6.2 (2026-12-04)

### Fixes from a second code review

These fixes come from a second review, of 3.5.0, made on the `DS_Branch` branch and brought up to 3.6.1. Where 3.6 had already fixed the same thing in its own way, 3.6's fix is kept and only our test was added.

#### Lost work

- **No work is lost around projects.** **Start over** asks about changes that are not saved, like File ▸ New (the button did not). **Revert to saved** asks a question of its own and always goes back to the saved file; before, it offered Save and then ignored it. Closing the window while a movie is being made also asks about unsaved changes; Cancel keeps the window and the movie going.
- **The movie is kept when nothing is shown.** Removing or switching off all data used to drop your movie. It now waits for the next data, can be saved meanwhile, and File ▸ New starts over. Saving while data is loading no longer loses the list of data files. A kept movie that is shown on other data becomes a new project and does not overwrite the old file.
- **Restored work is safe until it is saved.** The autosave is deleted only when a new one has been written, files given on the command line wait for the Restore question and are not loaded over restored work, and a restored project that was never saved stays unsaved. An autosave also records the size and time of its data files, so another file of the same name is not used without asking.
- **A project that can't be opened** no longer takes your open work with it when its data files are missing, and a project that fails while it is read leaves no path behind that Save would write to.
- **Undo works across a change of data.** Adding, removing or switching data, and a load that fails, no longer empty the undo list. It is cleared only for another movie or another grid.
- **Looking does not change a project.** Opening a part, or clicking an item on the picture, no longer marks the project as changed or adds an undo step.
- **New and Open end what is running** (playback, a glide, typing in a label, a threshold that is waiting), which could otherwise raise an error or reach the next project.
- On Windows, a project in a folder whose name changed letter case keeps its names, colours and close-ups.
- **A finished movie is never lost.** When the old movie is open in a video player (on Windows it can't be replaced then), the new one is saved next to it as `name (new).mp4`, with its poster as `name (new)_poster.png`; the window says so, and Play movie opens it. Before, the message named a file that was deleted right after. Of several formats, each one that can be replaced is replaced.
- **An error while a movie is made keeps the work done.** The frames finished so far are kept in whole steps of 300 frames, and Make movie offers to continue. The window is always usable again after an error. The command line starts again, as before, except when only joining the parts failed.

#### Data, surfaces and thresholds

- **What you see always belongs to the data that is loaded.** Surfaces could stay behind, on the wrong side or outside the volume, after a tomogram with another grid was added, after a flip, or when segmentations were switched while new surfaces were being made; such a structure could also stay without a surface. A tomogram file that was written anew is read anew when you add it again. A Dragonfly session added after the tomogram is lined up with it as when both are added together (the picture was not, and lay mirrored against the segmentation). Flipping back is now instant.
- **A part's own smoothing no longer stays on in later parts.** With more than about 24 structures, parts after it could keep the smoother membranes, and the window could keep making the same surfaces again.
- **Changing smoothing or specks never holds up the window,** also when it is changed again while surfaces are being made. If a surface can't be made, the others are still changed, and the message stays.
- **A flip that fails changes nothing.** Before, arrows, frames and points were already moved. The flip belongs to the movie: it stays while its data is removed and added again.
- **A camera path along a structure stays the same path when the volume is flipped:** the same line, in the same direction and beside the same side of the structure (left and right swap when the picture is mirrored). "Above" stays above. A project saved with a flip by 3.5.0 may show such a path the other way round than it did; **Reverse direction** turns it.
- **Thresholds can be undone.** The threshold of a score volume is now part of the movie settings: undo and redo bring it back together with the close-ups it changed, saving right after moving the slider saves the new value, and a file that is removed and added again gets the threshold of the movie. Undoing one rebuilds the surface, so it takes as long as changing it. 3.5.0 can still open these projects.
- **A label file with more than 64 numbers** (an instance segmentation) given without a role, for example dropped on the window, is a segmentation; before, it was taken for a tomogram.

#### Making movies

- **Make movie waits for what you just changed.** New surfaces (smoothing, specks, smoother membranes), a new threshold, the text of a card you are typing and camera paths that are still being worked out are finished first, and the movie then starts by itself; before, it could start with the old ones. Parts that can't be drawn are listed with their reasons before it starts, so you can stop. A camera path that can't be worked out is left out with its reason and no longer stops the other paths. **Cancel** can be clicked while it waits and while the movie is made.
- **Continue only continues the same movie.** An interrupted movie is continued only when the settings, the data and the program are the same; before, other voxels in files of the same name were joined into it. Movies interrupted with 3.6.1 or older start again.
- **Colours look the same in video players.** Movies are now encoded and tagged as BT.709, which HD players expect; before, colours were shifted a little (a red by about 10 of 255 levels). Files keep their size. **File ▸ Merge layer movies** writes its movie the same way, also from layer movies made with 3.6.1, which had no colour tags.
- **Motion blur stops at a cut** instead of blurring the last frame towards the next part.
- **File size estimates:** an error of the encoder is shown instead of "0 MB", and the sizes of Editing and Transparent MOV per minute are shown again.

#### Pictures

- **The same settings give the same picture.** Smooth edges "Off" in a new window was smoothed until the setting was first changed, and making one structure see-through then changed pixels all over the picture. Off now has no smoothing from the start, so pictures drawn with Off look a little sharper than before. **Multisample** is no longer offered: see-through structures can't be drawn with it, and projects that chose it are drawn with Best, which takes about as long. Previews without a choice of their own (the command line's `preview`, the browser, Explore and the preset pictures) use Fast.
- **"Outer edge only" and "no outline" work with every kind of smooth edges.** On Windows the outlines of see-through membranes kept all their inner lines, and with Fast some edges stayed on structures set to have no outline.
- **Depth fade in movies from the first frame.** With Best, the default for movies, the depth fade came one frame late, or never in looks without outlines; movies now get the fade that the preview shows. With outlines on, **Frame a region** over the slice found nothing there, and an arrow set to hide behind things showed through the slice.
- **Clicks use the picture you see.** While file sizes were estimated or preset pictures were drawn, a click in the preview (a camera path point, an arrow, a frame you draw, zooming at the mouse) could land in the wrong place in 3D, and the boxes of the items on the picture could follow another size. The estimates and preset pictures also wait while files are read, a movie is made or the preview plays, and go on afterwards.
- **Flipping the volume no longer gives OpenGL errors:** the old 3D view is closed after the flip, on the window's own thread.
- **The scale bar has the right length** where a camera path changes the field of view (at 60° it was 2.15 times too long).
- **An object in a close-up keeps the look.** With glass or cream membranes, X-ray, a surface style or soft shadows, a single object in focus no longer snaps to its plain colour as the close-up begins. A see-through structure is drawn without its objects in focus, so they are not seen twice through their own glass.
- **A card that dissolves into the next part** shows that part as it is now: with changed colours, the movie's smooth edges and its own background. Before, the first picture was kept, and it was drawn see-through.

#### Motion, transitions, arrows and text

- **A transition that overlaps the start of a slide no longer stops the plan.** Before, there was no preview and no movie.
- **The depth fade glides through every flight.** With the Soft looks it jumped in one frame at the start of a flight to a close-up, the end of the movie kept the close-up's depth, and a depth fade used in one part only pumped while the camera moved. It now changes only where the picture changes at once: at a cut, a dissolve or a card.
- **No more sudden turns between parts.** Flights into and out of camera paths and into an overview that turns around X or Y could turn the picture by up to 180° from one frame to the next. Flights now turn smoothly, and an arc keeps the camera at its distance. In flights to and from camera paths and turning overviews, the camera now takes a slightly different way.
- **A dissolve starts from the picture you see.** On its first frame the part it leaves lost its look, arrows, scale bar and depth fade.
- **Tomogram fades and structures start with the transition.** When a transition overlapped the part before, the tomogram fade of the next part started late, and a close-up after a slide without structures showed none. A card keeps its own fade instead of cutting it short.
- **A close-up that grows, entered by a cut or a dissolve,** no longer leaves its clip plane on every part after it.
- **"Behind" in a follow path from before 3.5** puts the camera behind; it was drawn as "right".
- **A camera path through points no longer rolls the picture** by up to 40° from one frame to the next where the view comes near a top view. Paths through points move a little differently there.
- **Arrows and text without an end time show to the end of their part,** including its pause after; before, they vanished early by the length of the pause before. They never show in transitions, in cards or after the flight back from a close-up. Their bars on the timeline and **Start here** / **End here** use the same clock as the movie.
- **An arrow goes away with what it points at in a close-up:** when its structure is hidden there, or drawn at no opacity. When the close-up only changes the look (glass, X-ray), it stays.
- **Splitting a part keeps its arrows and text.** They vanished in the second half. What shows there now goes on there: an arrow that was fading in or growing goes on doing so. Arrows and text with times in all parts get their list of parts written out. In a part that a transition overlaps, the split is now at the playhead. On the timeline, dragging the end of a bar keeps a start that lies before the part.
- **Arrows that leave the picture in long movies** no longer slow down each preview; before, it could take about 11 s and 1.7 GB of memory each time.

#### Clicks, keys and the window

- **One click mode at a time, and it ends when it should.** Clicking a structure for a close-up, objects of a close-up, points or the object of a camera path, a region to frame, a spot for a new arrow, more pointers of an arrow, moving an arrow's tip, the Draw tools and Edit from above: starting one ends the one before. Esc, its own button, New, Open, loading data and Make movie end it. A mode for one part or arrow also ends when you select or open another part, or when its part or arrow is gone after Delete, Undo or Redo; before, a click could change the wrong part. A click on nothing keeps the mode on. The cross cursor stays over the picture, and a click on the legend or the slice label reaches the mode.
- **Moving around changes the view you see.** In a part with a view of its own, dragging, the wheel and the keys change that part's view also when it is not selected, and the preview says "Changing the view of part 3"; before, the main view changed without any change on screen. Where the main view is not on screen (a close-up, a camera path, a card, or the Main view bars in a part with its own view), changing it shows the overview. A locked part still refuses. Moving the playhead ends a glide at its end view.
- **Undo view change goes back on the view it changed** (the main view or a part's own view) and shows it. Steps of parts that are gone or locked since are skipped, and New and Open start a new list.
- **View ▸ Undo view change is greyed out while a movie is made.** It changed the view of the window, not of the movie.
- **A new arrow or text goes into the part on screen,** which is then selected, so the item is in the list. On a card, which shows no arrows, nothing is added and a message says so.
- **Typing is not interrupted.** The voxel size and an arrow's **from** and **to** take the number after Enter or when you leave the field, instead of at each key (typing "1.36" gave other numbers). A number still being typed counts for Save, Save as, the question about unsaved changes and Make movie.
- **Delete after clicking an arrow's or a text's bar on the timeline** deletes that item, not the part. The **Delete** button still deletes the part.
- **Esc in an arrow's label** drops the typing and closes the field; while you type there, the keys no longer move the view or end a click mode.
- **Playback stops where you click** on the timeline, and with the arrow keys, Home and End; before, it jumped to the frame where playback was.
- **Slow playback in the preview keeps an even step** between the frames it shows, instead of stumbling now and then.
- **Dragging the end of a part is one undo step.** A step could be recorded in the middle of the drag, so the first Undo went to a length you never chose.
- **The settings of a camera path point stay on that point** when points before it are deleted or moved, and they close when the point is gone.
- **The window fits smaller screens.** The timeline's zoom bar is now on the line of text below the buttons, and that text shortens with "…" (the whole text is in its tooltip) instead of making the window wider. The window opens no larger than the screen. Its smallest width goes from 1,450 to 1,050 pixels.
- **The Light theme is light on a Windows in dark mode** (it was dark grey). Light and Dark now also set the title bar and Qt's own dialogs (with Qt 6.8 or later); System follows the desktop.
- Closing the window while surfaces or camera paths are worked out no longer prints "Failed to disconnect" warnings.
- **Quitting in the first seconds is clean.** The test for real shadows runs in the background when the program starts. Closing the window now waits for it (the window is hidden at once), as it does for surfaces and camera paths; before, its answer could come to a window that was gone.
- **The Structures panel is locked while a movie is made,** like the tabs; since it moved into a panel on the right (3.6) it could be changed during the movie.
- **The timeline opens with the zoom it was saved with.** It was set while the window was still being laid out, so up to a tenth more time showed. It also showed a little more time at each opening (1 to 2 %, the two margins of the timeline); now the same time shows again, in a window of any width.

#### Command line

- **Command line:** a wrong `--bg`, `--scale-bar` or `--z` stops at once with a one-line message (before: an error report after loading, or `--z -5` quietly counted from the last slice), and `tomoreveal movie` says which parts are left out of the movie.

#### Tests

- **The tests run several times faster:** windows that a test closed are now deleted (each kept its menus and timers, and later tests went through all of them). On Windows the full suite took 18.5 minutes instead of almost 2 hours. The camera motion test compares angles modulo 360 (an angle of −0.00001° was stored as 360 and failed on Linux). A test checks that surfaces made before are found on disk when the same voxels are read again. The pictures and the camera motion that the tests pin are made again for the fixes above (on Windows), and tests that depended on how fast the computer is (playback, undo after a threshold change) now wait for what they check. Three tests that failed on Linux only are settled: a worker's answer no longer reaches a window that a test deleted, the saved timeline zoom is checked at several widths, and the test that asks for surfaces while the segmentation is replaced no longer depends on how fast the worker is.

- **"Open smaller" that fails changes nothing.** The movie's points, slice numbers, object sizes and objects in focus were scaled before the volume was made smaller; when that failed (for example for lack of memory), the movie stayed at the new size over the old data, and the size setting stayed changed. The settings now change only once the smaller volume is there.
- **On Windows, the legend keeps its size while the preview plays.** Playback draws smaller pictures, and Windows' font is drawn at whole pixels there, so the legend became about 10 % narrower and shorter. Text in those pictures is now measured exactly. Movies are unchanged.
- **Tests on Windows:** the test of the graphics-card retry no longer expects the software-rendering question where software rendering is not installed (Windows has none); it now checks both cases.
- **On Windows, long movies in a folder with accents or symbols in its name are finished.** A movie of more than 300 frames is made in pieces that are joined at the end. In a folder such as "Données" or "µm" the join failed on Windows, because the list of pieces was written in Windows' own text encoding and FFmpeg reads it as UTF-8.

## 3.6.1 (2026-11-28)

- **Large, much-edited Dragonfly segmentations open again.** A multi-ROI that had been edited a lot (for example a U-Net result cleaned up by hand) could be refused with "decoded … labelled voxels … but Dragonfly records …". Dragonfly had freed more pieces of it than its list of free pieces holds; TomoReveal now follows the pieces in their stored order instead, and still checks the voxel and piece counts against what Dragonfly records.

## 3.6.0 (2026-11-26)

What older projects notice: only one fix changes how an older project plays: a spin around X or Y right after a top view no longer swings the picture round first (reported as "the transition rotates the tomogram again" and "the full spin breaks after I rotate"). Older camera paths play as before unless you accept the one-time offer to make them smoother. Everything else new is a setting that older projects do not have, so their movies stay the same; the test movies (golden plan and frames) did not need to be made again.

- **Opening a file again is much faster.** Surfaces are kept on disk (in TomoReveal's own folder, up to 5 GB, never next to your data): a 1.5 GB Dragonfly session opened in 6 s the second time instead of 30 s.
- **Less memory:** a tomogram stays in its own data type (8- or 16-bit) instead of being turned into 32-bit numbers, and counting the structures no longer makes large temporary copies.
- **Data tab ▸ Size: full / half / quarter** ("Open smaller"): shows the tomogram and segmentation at half or a quarter size in each direction, about 8 or 64 times lighter and faster. Arrows, frames, slice numbers and close-ups move along; saved with the project. Large volumes suggest it.
- **Detail per structure:** Structures panel ▸ ⚙ ▸ **Detail: full / half**. Half has about 4 times fewer triangles; on a large segmentation it halved the time of a Soft frame.
- **Help ▸ Performance** (and `tomoreveal --diagnose`): whether your graphics card draws the pictures, the memory used, the graphics card's load, and where the time of one movie frame goes, with a hint when there are very many triangles.
- **Loading tells you what it is doing:** each file with its size and time, each surface ("building surfaces 3/15: Capsid"), and a note when a file is on a slow drive.
- **No silent switch to software drawing.** After a drawing error the graphics card is tried once more with a fresh window; only then are you asked whether to draw on the processor for this session. The error is written to the log.
- **Spins and rocks keep one size.** A turning overview no longer swings closer and further away (the distance changed by up to 62 % during a full spin): Movie tab ▸ overview ▸ **Keep the size steady during the turn** (on for new parts).
- **Turn around what is shown.** **Centre of the turn: middle of what is shown** (new parts) turns around the middle of the clip box even when the view is not fitted to it; before, a clipped tomogram could circle around an empty point. Right-click a structure ▸ **Rotate around this** makes it the centre. View ▸ **Show rotation axis** draws the axis in the preview (never in the movie).
- **Turn around the screen's up-down line:** a new choice for spins and rocks: the volume turns around itself however the view is tilted or rotated.
- **Gentle starts and longer flights.** A rock or spin starts slowly (**Start gently**, on for new parts), and the flight into an overview takes longer when the camera has to turn far (up to 2 s; it was always 0.5 s).
- **Type numbers.** The value beside every slider is a box: type 30 for Tilt and press Enter (Esc cancels, the arrow keys step, Shift ten at a time). The clip box has from and to boxes beside each bar, in voxels or nanometres ("120 nm").
- **Fixed: the camera path drawn in the preview** of a portrait or square movie was drawn for a 16:9 picture.
- **Fixed: a spin around X or Y after a top view swung the picture round first.** Seen from straight above with the view rotated (for example Rotate 90°), the flight into the spin turned the picture 90° and it snapped back when the spin began. Also changes old projects that have this combination (bug fix).
- **Fixed: captions and the legend changed size while the preview played.** Playback draws smaller pictures, and text there was drawn up to half as big again. Movies are unchanged.
- **No more flickering panels.** Ticking a part, locking a view, dragging on the timeline, undo or changing an arrow used to empty and refill the Structures list, the arrows list and the open part's settings. Now only the controls whose values changed are updated; the lists are made again only when parts or structures are added or removed. Ticking a part no longer opens it.
- **A steady legend** (new projects): the box keeps one size for the whole movie, and in a close-up the rows of the other structures fade to faint (or out, if the others are hidden) instead of vanishing and shrinking the box. Text keeps its size in the smaller frames of preview playback.
- **Moving the legend, caption, title, slice number or scale bar** moves a picture of it with the mouse, with the same snapping; the frame is drawn again once when you let go (before, every mouse move drew the whole 3D frame, so it lagged and jumped).
- **Hide structures in some parts only (a Structures panel on the right).** The list of structures is now a panel docked on the right of the preview (it was the Structures tab), with an **eye** per structure. **Eyes hide or show in: the selected part only** hides a structure in the part selected on the timeline; it fades out and back in over half a second at the part's edges, and an orange dot marks it. Switch to **the whole movie** to hide it everywhere (a dot there means it is hidden in some parts). Right-click a structure in the preview ▸ **Hide … in this part** does the same. Each click is one undo step.
- **Orientation arrows.** Look ▸ On the picture ▸ **Orientation (X Y Z)** (or the **Axes** button above the preview) shows three arrows, X red, Y green, Z blue, that turn with the camera, so you always see which way the tomogram lies. Drag it anywhere, change its size, and give the arrows your own labels (for example "tilt axis" or "beam"). It shows in the preview only, unless you tick **also in the movie**.
- **A caption box in any colour:** Captions ▸ **coloured box**, with a colour button next to it (a colour wheel). The text turns black or white, whichever reads.
- **Fixed: without the window** (command line), TomoReveal's own folder was your whole `~/.local/share`, so cached surfaces went to `~/.local/share/surfaces`. They now go to TomoReveal's folder, as in the window.
- **Draw arrows and shapes with the mouse.** A **Draw** toolbar above the preview: **Arrow** (press at the tail, drag, let go where it points; Shift for steps of 15°), **Curved** arrow (drag, then bend it with the yellow handle), **Freehand** arrow (draw it as with a pen; it is smoothed and gets an arrowhead at the end), **Line**, **Ellipse** and **Rectangle** (Shift: circle or square). Each drawing is one undo step. Right-click a line or curve for **Arrowheads** (end, start, both, none); every arrow, shape and text box has **Appear ▸ draw on** (it draws itself over a second).
- **Pinned or on the picture:** the **Follows the structure / Stays on the picture** button next to the tools decides whether the tip of a new drawing is pinned to the structure under it (it then follows that spot when the camera moves, keeping its shape on screen); with arrows or shapes selected, it switches them.
- **Moving an arrow's tip works everywhere.** The tip follows the mouse at once, a crosshair shows where it is, and a note says what it will be pinned to ("pin to: vesicles"); let go over empty space and the arrow stays there on the picture instead of not moving at all. The tip can be grabbed 12 pixels around it, before the camera or the label. Right-click ▸ **Move tip...** then click where it should point. Fixed: a slow drag was sometimes split into two undo steps.
- **Arrows and text as separate movies.** Make movie ▸ **Arrows and text: as separate transparent movies** writes the 3D movie without any overlay, plus `name_arrows.mov` (arrows, text and shapes) and `name_labels.mov` (legend, scale bar, captions, title, slice number): transparent ProRes 4444 of the same length, listed in `name_layers.json`. Laid over the 3D movie they give the usual movie, also during dissolves and fades. Right-click an item ▸ **Separate layer movie** puts it on the other layer. **File ▸ Merge layer movies** (or **Merge layers...** in the Movie tab) lays them back together into `name_merged.mp4` without drawing anything again, with the layers you tick. The scale bar drawn on the slice stays in the 3D movie.
- **Background blur is easy to find.** Every close-up has a row **Blur the background: as in the Look tab / off / light / medium / strong**, next to its camera movement; it no longer hides under the vignette, and choosing it does not switch the vignette on or off. While the preview plays, the blur is shown at the light level (the movie uses your level). The Look tab's group is now **Vignette and background blur**. Older projects draw as before.
- **Calm camera paths at their start and end.** The flight into a camera path took half a second whatever the camera had to turn (up to 10° per frame on the demo: the "haywire" start); it now takes as long as a gentle turn needs (under 2° per frame, at most 4 s), and so does the flight out (new paths: **Ends ▸ calm flights in and out**). **Hold at start / at end** (up to 3 s) keep the camera still at the first and last point; they were ignored for paths. Projects with camera paths from older versions offer once, when opened, to make them smoother (Undo brings the old path back).
- **Lay out a camera path from above.** In a path through points, **Edit from above** shows the tomogram from straight above (the view is locked meanwhile and comes back unchanged afterwards, or press Esc): click to add points, drag them, or **Draw the path** with the mouse (about one point every 30 pixels, which you can move afterwards). **Height** puts new points at one height, or on what you click; a strip under the preview shows every point's height, and you drag a point up or down there. Each point also has its own height (z) in the list. **Play path** flies it.
- **Flat membranes with an even thickness.** Structures panel ▸ ⚙ ▸ **Smoother surface: flat sheet, even thickness (a model)**: a membrane drawn as a smooth sheet of its measured thickness (shown in nanometres, or type your own), with holes and breaks up to **Fill gaps** (1, 3 or 6 voxels) bridged; **Flatness** less / medium / more. Two membranes segmented as separate sheets stay separate. On a test sheet with a bumpy middle it follows the true shape about 2.5 times more closely than "much" smoothing; on the "actual membrane" of a 708 × 1166 × 68 session it took 15 s (then it is kept on disk). It is a model, not the segmentation as it is.
- **Parts have their timeline colour in the Movie tab:** a stripe on each part's line (blue slides, green overviews, red close-ups, purple cards, orange camera paths, grey holds), and in menus that list parts.

## 3.5.0

- **Outlines on some structures only, part by part.** Movie tab ▸ a part ▸ Look and effects in this part ▸ **Outline these**: tick the structures to outline in that part (for example only the cone in a close-up, and everything in the overview). "Every structure" follows the outline boxes in the Structures tab. If outlines are off, picking structures turns them on (medium) in that part.
- **Dragonfly 2025 sessions open.** Sessions saved by Dragonfly 2025 were refused with "not a compressed Dragonfly session (no 'ORSZ' header)": they are laid out differently inside. They now open like older ones, with the names, colours and hidden structures from Dragonfly. A tomogram stored in the session as 16-bit numbers (as Dragonfly 2025 stores 8-bit data) is now used too; before, only 32-bit ones were.
- **A Presets tab.** Every look is shown as a small picture of your own data; click one to use it. **Save the current look as a preset** keeps your own looks (style, lighting, shadows, vignette, blur and background) for every project.
- **New looks:** **Soft on black** (soft shadows, no outlines, black background), **Ceramic** (solid, matte and pale like a porcelain model, with deep soft shadows and cream membranes), **Ceramic with see-through membranes** and **X-ray** (every structure see-through on black, with glowing edges in its own colour; surface "X-ray" and outline colour "glowing" can also be chosen on their own). The Look group now has the **Background** (for example Soft on a black background) and **Membranes** (their own colour, see-through, or solid cream) at the top; shadows, outlines, depth fade, the surface (normal or ceramic) and paler colours are under More settings. The legend shows the colours as they are drawn.
- **Outlines of see-through membranes:** all edges, **the outer edge only** (no lines across a membrane where it folds or where something lies behind it; the new default of the glass looks), or none.
- **Effects in some parts only.** Each part has **Effects in this part**: soft shadows, outlines, depth fade, membranes and shadows on the slice can differ from the Look tab (which sets them for the whole movie), for example no shadows while the segmentation is revealed. The change blends in smoothly. In the Structures tab, each structure can be drawn without soft shadows or without an outline.
- **A whole look per part.** **Look and effects in this part** now starts with **Look**: for example Ceramic in the overview and Ceramic with see-through membranes in a close-up. The background stays the movie's; single effects can still be changed on top.
- **Smoother membranes.** Look tab ▸ **smoother membrane surfaces**, or per structure **Smoother surface** (off / a little / more / much) in the Structures tab: takes away the bumps and ridges a segmentation leaves. Structures cut by the edge of the tomogram stay in place. **Thin parts are kept:** sheets and rods one voxel thick and small objects no longer disappear (before, "much" lost up to half of a thin membrane); only bumps on a surface are smoothed away. **In one part only:** Look and effects in this part ▸ **Smoother membranes**.
- **Changing smoothing no longer freezes the window.** New surfaces are made in the background and swapped in when ready (they took 2 to 4 s each on a large segmentation, during which the window did not answer); the soft shadows are not worked out again for them. The Structures tab follows the Look tab's smoother-membranes box, and the box follows "Treat as membrane".
- **Solid membranes in any colour:** Membranes ▸ **solid colour** (was solid cream) with a colour button next to it (a colour wheel); the same button sets the colour of see-through membranes.
- **Own and locked views.** Slides and holds can have a view of their own (as overviews already could), for example one slice seen from the top and zoomed into one area. **Lock the view of this part** keeps a part's camera as it is: moving around in the preview cannot change it by accident, and changes to the main view leave it alone (a close-up keeps the angle it is seen from). + Add part ▸ **One slice, zoomed in** adds the slice at the playhead seen from the top, ready to zoom, lock and annotate, then go back to the segmentation.
- **Turning around X or Y.** A rocking or spinning overview has **Turn around**: Z (as before), X or Y, so the volume tumbles and shows its top, side and bottom. The camera keeps one distance that fits the volume at every angle.
- **Flip the volume.** Data tab ▸ **Flip X / Y / Z** shows the tomogram and the segmentation flipped (your files are not changed), for example when it looks mirrored compared with another program. Arrows, drawn frames, camera path points, the clip box, slice numbers and the objects in close-ups move along. Saved with the project.
- **Nicer arrows.** Arrows are drawn with smooth edges, as one shape with a clean outline, a head swept back a little and round ends. **Keep it** (right-click an arrow): **on the spot in 3D** (it follows the structure while the camera moves, as before) or **on the picture in 2D** (it stays where it is on the screen). Drag an arrow by its body to move it; drag its tip to point it elsewhere.
- **Coloured text boxes and colours from a colour wheel.** A text box can have a **coloured box** in any colour (the text turns black or white, whichever reads); arrows and text can have any colour (Colour ▸ other colour, or the colour button in their row). A text box can be pinned to the spot next to it in 3D, or kept on the picture.
- **The Presets tab comes before Movie.**
- **Smoother preview playback:** when frames take longer to draw than the movie gives them, the preview shows every n-th frame evenly instead of jumping unevenly, and draws a smaller picture when it is very slow. Soft shadows are no longer worked out again each time a close-up hides or shows a structure (2.6 s → 0.3 s on a large segmentation).
- **If the window ever freezes** for 45 s, where it was stuck is written to the crash log (Help ▸ Show log folder), so a force quit leaves a trace.
- **One label, several pointers.** An arrow or a text box can point at more things: **+ point** (or right-click ▸ Point at more things), then click each of them. An arrow draws a line from its label to each; a text box draws thin leader lines from one side, as in figure callouts. Drag the end of a pointer to move it; right-click it to remove it.
- **Clearer arrows and text list:** shape (or box) and colour are in each row, with a delete button; timing and pointers on the line below.
- **Caption options:** a see-through box (as before), a light box, an outline or no box; colour; bold; and fading in and out.
- **Background blur works as intended:** the objects in focus stay sharp and everything else (the tomogram, other structures) is blurred, more the further it is from them. Before, the depth of field kept only a thin slab sharp, so nearly everything was blurred. A **Blur amount** slider is in the Look tab; the blur no longer needs the vignette.
- **No pulse when the tomogram fades after a split.** The far part of the slice suddenly turned darker the moment it started to fade (with the depth fade of the Soft looks). Splitting a part no longer makes the first half slow to a stop at the join. A part's tomogram setting has **whole part**, to fade it slowly over the whole part, for example while the segmentation is revealed.
- **Fixed: "Could not set shader program" errors** with shadows between structures on NVIDIA cards: the hidden drawing used for outlines now draws without the shadow pass.
- **See-through or hidden, structure by structure, in one close-up.** Under "Other structures", a close-up now has **Each structure**: set any structure to see-through (pale, like the glass membranes) or hidden for that close-up only, for example to look inside a membrane or clear what is in the way. It fades in with the close-up, works with a frame you drew, and hidden structures leave the legend. Other parts and older projects are unchanged.
- **Fewer settings on screen at once.** Each group in the Look and Movie tabs folds: click its title. The Look tab opens with the Look, the tomogram slice and Arrows and text; the rest are folded. A part's less used settings (caption, what is on the picture, zoom, tilt, highlight, effects, vignette, pauses, slowing down at the end) are under **More settings**, and its transition is folded under its heading. The program remembers what you open. Long explanations are now tooltips.
- **The mouse wheel no longer changes settings.** Turning the wheel over a drop-down list, number box or slider scrolls the panel instead.
- **Arrows and text boxes are easy to see on the timeline:** each has its own full-height bar under the parts, labelled with its words and with grips at both ends. A tooltip shows when it is shown.
- **New overviews are still** (no rocking). The default movie in the window ends with a still overview; Rock and Full spin remain in its Camera movement. The command line keeps the rocking overview.
- **Fixed: the field of view of a camera path's points in the movie.** When only the field of view changed, the movie showed the same picture for many frames and then jumped. Motion blur drew those frames with the normal field of view. The flight to the next part snapped back to the normal field of view at once; it now changes gradually.
- **Fixed: clicking in the preview while an arrow or text box was on the picture** wrote an error (KeyError 'ann:...') and did nothing.
- **Fixed: a new close-up could add its object to an earlier close-up.** If "+ Click objects in the preview" was still on for one close-up, later clicks (also those meant for a new close-up) went into that first close-up. Only one way of clicking in the preview is now active at a time, and selecting another part ends it. You can still add objects to a close-up later.
- **Close-ups can hide the other structures:** "Other structures" now offers grey, darker, unchanged colour and **hidden**.
- **Close-up of a frame you draw:** "Frame a region..." in a close-up's settings (or + Add part ▸ Close-up ▸ a region I draw in the preview) lets you drag a frame over the preview; the close-up then shows only what is inside it, for example where two objects touch, instead of whole objects.
- **New close-ups look from the top** (tilt 0°). Close-ups in older projects keep their automatic tilt.
- **Timeline zoom is easy to find:** a zoom bar (−, slider, +, Fit all, Zoom to part, Compact), an overview strip of the whole movie, Ctrl + mouse wheel or touchpad pinch to zoom, the wheel or a two-finger swipe to scroll, Ctrl + minus / plus / 0. The zoom is saved with the project.
- **Easier moving around in the preview:** left drag rotates, **right drag moves** the view (also middle drag or Shift + left drag), the wheel zooms towards the mouse, Ctrl + right drag zooms smoothly, double-click a structure to turn around that point. A **right click** opens a menu (centre here, look from above / the side / the front, fit everything or the clip box, zoom to / hide / show only / close-up of the structure under the mouse, use this view for the selected part, undo and redo view changes). Keys: arrows move, Shift + arrows rotate, + and − zoom, F fits, Home goes back, 1 / 3 / 7 front, side and top view. A **?** button in the preview lists these; View ▸ Moving around in the preview can swap the mouse buttons or the wheel direction.
- **Transitions have a start and an end.** Each part's settings now show "Transition from part 3 to part 4": its kind (camera flight, cut, cross-dissolve, fade through black or white), its length, how gently it **leaves** the previous part and **arrives** at this one (sudden, gentle, very gentle, with a small speed picture), an **overlap** with the end of the previous part or the start of this one, and a straight or arc flight. On the timeline, drag either end of a transition block to set the overlap. New slides, spins and orbits also **slow down at their end** (a setting per part). Older projects keep their transitions and motion exactly.
- **Smoother close-ups.** "Keep zoom steady" (on for new close-ups) keeps the camera at one distance, so the object no longer grows and shrinks while the camera orbits, rocks or wiggles. The new wiggle starts and ends at rest, fits whole cycles so it ends where it began, is calmer by default (5°, speed set from slow to fast), has a new "drift" shape, and also works from the top view without turning the picture. Close-ups in older projects move as before.
- **60 frames per second and motion blur** in Make movie, for extra smooth motion. When the preview cannot keep up while playing, it says so: the movie itself will be smooth.
- **A steady "follow" camera.** Following a membrane no longer shakes. The camera glides on a smoothed rail of its own while it keeps looking at a gently smoothed line along the membrane, stays at a constant height, keeps the tomogram upright (no rolling), turns at most 20° per second (it slows down at sharp bends instead), and starts and stops gently. **Steadiness** chooses close (follows bends), steady (the default) or very steady, with a slider for fine control. The camera can also follow from behind, looking along the path. **Edit as points** turns a follow path into a path through points you can adjust. Follow paths in older projects move as before.
- **A clear, easy camera path through points.**
  - **Drawing:** the path is drawn on top of the preview with thin lines (dashed where hidden, with arrows showing the direction) and numbered points (green S, red E). A small camera mark and a crosshair show where each point looks. None of this goes into the movie.
  - **Editing:** click to add a point after the selected one, drag a point to move the camera (Alt: up and down), drag its crosshair to change where it looks, and double-click a point to look from there.
  - **Each point:** clicking it opens a panel for its **zoom** and **field of view**, with "keep for the next points" or "only here" and "keep the size the same" (a dolly zoom along the path). Ctrl + wheel and Alt + wheel change them.
  - **The list of points:** a description, the zoom (grey with a chain when it is kept from an earlier point), the speed to the next point, and "stop gently".
  - **The whole path:** one zoom for all points, a zoom for the whole part, and Play path.
  - **Motion:** the camera now moves at an even speed and the view never flips.
- **Arrows, pointers and text boxes.**
  - **Arrows:** "+ Add arrow" (Look tab ▸ Arrows and text), or right-click ▸ Add arrow here, then click a spot on a structure. The arrow's tip stays on that spot while the camera moves, and its label is the structure's name, ready to type over. Drag its tail to turn it or make it longer, and drag its tip to another spot. Shapes: arrow, thin arrow, pointer, ring and bracket, in any colour.
  - **Text boxes:** add as many as you like, and drag them into place.
  - **Timing:** each item has its own start and end ("start here" and "end here" use the playhead) and fades in, grows or pops. Its bar on the timeline can be dragged.
  - **Visibility:** arrows hide while their structure is switched off, not yet revealed, outside the clip box, or out of the picture.
  - **Several at once:** Ctrl + click selects several, to align them or give them the same look. Labels never overlap.
  - **Movies:** they are part of every movie format, including the transparent MOV.
- **Looks like ChimeraX and Amira.** A **Look** choice at the top of the Look tab sets several things at once:
  - **Classic:** as before.
  - **Soft:** white background, soft shadows in creases, thin outlines, far things paler. New projects start with Soft.
  - **Glass membranes:** like Soft, with pale see-through membranes.
  - **Illustration:** thick black outlines.
  - **On the tomogram:** the structures over the grey slice.

  Each setting can then be changed on its own (the look then shows "Custom"):
  - **Soft shadows:** strength and reach. They are baked into the surfaces, so they never flicker.
  - **Outlines:** thin, medium or thick, in dark, black or a darker shade, also between touching structures.
  - **See-through membranes** and their opacity. "Treat as membrane" is ticked per structure in the Structures tab, guessed from names such as membrane, ER or vesicle.
  - **Depth fade**, richer colours on white, and matte lighting.

  **Background** now also offers light grey, a gradient and the tomogram slice. Older projects keep the Classic look.
- **Opacity makes a structure see-through.** Lowering a structure's opacity used to make it vanish or only lighten its outline; now it becomes see-through, its outline fades with it, and 0 % hides it completely.

## 3.4.1

- **Fixed a crash with "Shadows between structures"** on NVIDIA graphics cards. VTK's shadow shader failed for everything drawn without lighting (the tomogram slice, outlines, the scale bar, the Flat preset), which filled the terminal with shader errors and could end in a segmentation fault while turning the view. Those items are now drawn in the same colours in a way the shadow shader accepts, and the graphics card self-test checks this too.
- **Fixed: camera path settings could be changed only once.** A second change of the camera distance, side, height or where it looks did nothing and wrote an error to the log.

### Fixes from a code review by DcShepherd

These fixes come from a review of 3.3.0 that DcShepherd made on the `DS_Branch` branch; they are carried over to 3.4.

#### Crashes and lost work

- **A failed or cancelled movie no longer replaces the old poster.** The poster is written as `name_poster.partial.png` and replaces the old one only when the movie has finished (3.4 already did this for the movie itself). If the old movie is open in another program, the message says so and names the new `.partial` movie file.
- **Dragonfly can save a session while TomoReveal has it loaded.** The session file is no longer kept open. If the session was changed on disk, you get a clear message asking you to add it again.
- A damaged or cut-off session gives "the session is damaged" instead of a traceback.
- Reading a large tomogram stored in a session needs about half the memory it did before.
- An 8-bit label file with labels 128 to 255 (for example a 0/255 mask) no longer crashes the load.
- A file that fails to load is no longer kept in the list. Before, every later step failed with the same error until Start over.
- A movie part without a type gives an error that names the part, instead of a KeyError.
- A close-up with a one-voxel clip box or a one-voxel structure no longer crashes.

#### Wrong results

- Dragonfly labels above 32767, and more than 127 plain ROIs, keep their numbers. `extract` writes labels above 32767 as a float32 MRC, because MRC has no 32-bit integer type.
- The tomogram, `--labels` and `--features` that you give on the command line are always used as you gave them. A float label file no longer replaces your tomogram. Opening a project also uses each file as it was saved (labels stay labels).
- Files are recognised better: whole-number float files are labels, a multi-label `__labels` file is not an empty score map, an 8-bit tomogram with a narrow range stays a tomogram, and RGB TIFFs are refused.
- When Dragonfly flipped or binned its copy of your tomogram, score and label files made from your original file are now lined up the same way. A label file on Dragonfly's grid is used as it is, with a note that it can be mirrored.
- The lower face of the clip box also cuts the structures when the slice is hidden, faded, or above the box.
- A tomogram fade that is longer than the fly-in no longer jumps back.
- Explore shows the new mask after you change a score threshold.
- `extract` without `--roi` picks the 3D segmentation, not a one-slice preview.
- The same file typed in another letter case is loaded only once.
- `--frames-dir` writes a PNG for every frame, so pauses are kept in the sequence. A frames folder that still holds frames numbered past the end of the new movie is refused.
- A close-up whose structures are all switched off in the Structures tab is left out with the note "structure switched off in the Structures tab". Before, it showed an empty scene.
- The flight back from the last close-up belongs to the last part that drew frames, not to a later part that was left out.
- The voxel size (the "z = ... nm" readout) follows the current tomogram, or the segmentation when the tomogram has none.
- `inspect` names a property slot without a GUID in the same way that the app reads it.
- Two uploads with the same name in the browser version are both kept.

#### Security

- **The browser version answers only its own page.** Requests from other web pages, and requests with a wrong host name, are refused.
- In the browser version, a bad Content-Length or invalid JSON gets a 400 answer, and a backwards Range gets a 416. Before, a negative Content-Length still ran the request.

#### Windows

- After a preview error, the window no longer switches to software rendering, which crashed the program on Windows. It shows the error instead.
- `environment.yml` uses OpenBLAS, because some MKL versions crash NumPy on Windows.
- A second `tomoreveal app` moves to the next free port instead of sharing the busy one.
- Command output that goes to a file or a pipe no longer crashes on names with characters that the Windows code page does not have.
- JSON files (names next to label files, and `--classes`) are read as UTF-8, with or without a byte-order mark. Names with accents are no longer garbled.
- Running the installer again now also updates the libraries (on Windows and Linux). It also completes a first install that was stopped part way.
- The installer works for a user folder with an apostrophe, such as `O'Brien`. If the shortcuts cannot be made, it says that the installation failed, instead of "Done".

#### Command line

- `movie` and `preview` print label numbers, with the source name when several sources are loaded. `--only`, `--exclude`, `--focus` and `--classes` use these numbers. A number that matches nothing, or that is in two sources, gives an error that lists the structures. `--classes` also accepts names.
- Bad values for `--size`, `--contrast`, `--z-range` and `--clip` give a clear message instead of a traceback, and a backwards `--z-range` or `--clip` is refused.
- `--fps` must be at least 1, and `--fov` between 1 and 179. An odd `--size` prints a note that the size is rounded down.
- `preview -o out` writes `out.png` instead of crashing.
- The `--view` help says to write a negative tilt as `--view=-30:20`.
- `--headless` uses normal off-screen rendering where software rendering is not available, for example on Windows, instead of crashing.

#### Window

- Undo straight after a change no longer also takes back the change before it.
- During a load, the timeline, Play, picking and the Explore page are switched off, so they cannot crash the window.
- Closing the window during playback or during a load no longer gives an error.
- "+ Click a structure" no longer fails when the part it was to follow was undone or deleted. The close-up goes at the playhead.
- After you resize a part on the timeline (or use Undo), its open Duration and Object boxes show the new values.
- The notes in the parts list match the current movie after a change in the Data tab.

#### Tests

- The test suite runs on Windows. Real errors are no longer reported as "3D rendering is not available", the tests no longer write into your real settings, and the real-session tests fail when they find no sessions. A test of the score threshold no longer fails at random when the computer is slow.

## 3.4.0

- **Projects and crash safety (R3).** File > Save / Save as / Open / Open recent / Revert. A project (`.tomoreveal`) stores where the data files are and every setting, not the data. Moved data folders are found again; missing or changed files are listed in one dialog (Locate, Skip, Use it anyway). Your work is autosaved a few seconds after each change; after a crash TomoReveal offers to restore it. Movies are written in pieces, so a movie interrupted by a crash can be continued instead of started again. Errors are written to a log (Help > Show log folder).
- **Legend and slice number on or off (R1)**, also for one part only, and the title and captions too.
- **Move and resize the legend and the other items (R2)** by dragging them in the preview, with snapping to the edges and the centre, and a corner handle for their size. Legend title, one or two columns, box on or off.
- **Scale bar (R8)** from the voxel size of the data (or a value you type when the file header is wrong): flat on the picture, or lying on the slice, where it is exact in every view. Its length is a round number chosen for each part.
- **Title and end cards (R9)** with text, logos and pictures, a colour, gradient or picture background, fades, and a dissolve into the movie.
- **Opacity, threshold, speck removal and smoothing (R6)** for each structure, in the structure's settings (the button next to it), and an opacity for all structures together.
- **Lighting, shadows, smooth edges (R13).** Lighting presets (Simple, Soft, Full, Flat), the light's direction (drag a lit ball) and amounts; structures cast soft shadows on the tomogram slice, with a strength slider; anti-aliasing modes for the preview and the movie. Shadows between structures need a graphics card and are offered only where a self-test passes.
- **Surface styles (R16):** cartoon with outlines, dots, glossy (shiny, metallic, glass). Soft shadows in creases (ambient occlusion) are the Soft lighting preset.
- **Several objects in one close-up (R17):** tick structures or click objects in the preview; "Make a close-up for each" turns them into a quick tour.
- **The other structures during a close-up (R5):** their colour (grey, darker, unchanged) and their opacity; a vignette around the objects in focus, and an optional background blur.
- **Close-up animations (R7):** wiggle, slow push-in, pulsing highlight or glowing outline, a cross-section that sweeps through the objects (with the tomogram slice moving along), and a grow-in reveal.
- **Camera paths (R10):** the camera glides along a structure such as a membrane, or flies through points you set (with pauses). The path is shown in the preview only.
- **MP4 and MOV, transparent MOV, editing MOV (R11)** from one render. The transparent MOV (ProRes 4444) keeps the background see-through for slides and video editing.
- **Smaller files at full resolution (R4):** file size Balanced / Larger / Smaller, and H.265 as an option (about half the size; plays in fewer programs). H.264 stays the default.
- **File size before you make the movie (R12):** estimated from a few frames of your movie, for every quality and format.
- **Tooltips everywhere (R14):** every control explains itself; Help > What is this?, and Help > Show tips on hover to switch them off.
- **Short file names (R15)** in the Data tab: only the part that differs is shown, the shared part once above; right-click to rename a file inside TomoReveal.

## 3.3.0

- **Timeline (T1).** The slider under the preview is now a timeline, as in a video editor. Each part of the movie is a block with its duration; transitions and pauses are shown between them. Add parts where the playhead is (slide up, reveal, overview, close-up, hold) with **+ Add part** or the **+** on the playhead; change durations by dragging the edge of a block; reorder by dragging blocks; split a slide or a hold at the playhead. Parts can come in any order: the camera and the slice fly automatically from one part to the next.
- **Remove parts (T2).** Any part can be deleted, also the default ones, with the Delete button or key or the right-click menu. **Undo** and **Redo** cover every change to the movie settings. **Reset to the default movie** brings back the three default parts.
- **Parts list with drop-down menus (T3).** The Movie tab lists every part as one line that opens to show its settings and closes again. A close-up's structure and object are chosen from drop-down lists (structures with their colours); new parts are added from a drop-down menu. A close-up of a structure that is switched off is kept and skipped, not deleted; changing an easymode threshold turns close-ups of single objects into close-ups of the whole structure instead of deleting them.
- **View from here.** Overview parts can have their own camera position; drag in the preview to set it. Two of them in a row make the camera fly from one view to the other.
- **Play** the movie in the preview, in real time (frames are skipped when drawing is slow).

## 3.2.0

- **Structure names from Dragonfly (F1).** The Structures tab now always shows the names and colours of the segmentation that is switched on.
  - Cause: in 3.1.0 the list of structures could not be rebuilt after the first load. Choosing another segmentation, or dropping another session, kept the names of the first one on screen while the movie already used the new ones.
  - Names, colours and Dragonfly's "visible" flag are now read by the type of each stored property, not by guessing. This also fixes wrong, almost black colours in some training multi-ROIs.
  - Structures that are hidden in Dragonfly, and background structures, are listed in grey with the tick box off. You can switch them on.
  - A label without a name is shown as "label 3 (no name in the session)"; names are never made up.
  - New command `tomoreveal inspect session.ORSSession` prints everything TomoReveal reads from a session.
- **Tomogram opacity (F2).** In the Look tab: show or hide the tomogram slice, and set its opacity. In the Movie tab, each shot can use the default, show, fade or hide the tomogram, with a fade time. Movies without any tomogram are possible.
- **Data tab (F3).** Load a tomogram only, a segmentation only, or both. Several sessions and files can be loaded at the same time.
  - The tomogram is one choice: none, your file, or an image saved in a Dragonfly session. A session alone uses its own image.
  - Every segmentation of every session is listed with a tick box, its number of structures and their names. Segmentations on another grid are greyed out with the reason. Segmentation Wizard previews are hidden.
  - "Add tomogram..." and "Add segmentation..." always treat a file as what you chose; right-click a file to change it. Each file has a Remove button.
  - A structure keeps its name, colour and tick when you add or remove other files.
- **Explore tab (F4).** Go through the slices by hand, with the segmentation on top (filled, outlines or off) or in 3D at that slice. The line below the image shows the slice, the depth in nm, and the grey value and structure under the mouse. Buttons set where the slice sweep of the movie starts and ends, and add a close-up of the structure under the mouse.
- **Dark mode (F5).** View menu or Look tab: System, Light or Dark. The choice is remembered.
- The left side of the window is now in tabs: Data, Structures, Explore, Movie and Look.

## 3.1.0

- The original tomogram file can be used together with a Dragonfly session even when Dragonfly changed the image at import. The program compares the file with the copy stored in the session and lines it up (flipped axes, binning, cropping). The Image list offers both "your file" and "Dragonfly's copy".
- easymode / Ais files made from the original tomogram are lined up in the same way.
- Clip box: keep only a chosen X, Y and Z range of the tomogram in the preview and the movie.
- "Try demo data" button and `tomoreveal demo` command, to check an installation without your own files.
- Label volumes can carry names and colours in a `.json` file with the same name.
- The program is now an installable project (`tomoreveal` command) instead of one script file.

## 3.0

- Desktop window (no browser needed): drop files, drag to rotate, scroll to zoom, click a structure for a close-up, make the movie.
- Installers for Linux, macOS and Windows.

## 2.1

- easymode / Ais score volumes (`<tomogram>__<feature>.mrc`), one structure per file with its own threshold.

## 2.0

- Drag-and-drop app in the web browser with live preview, close-ups of structures and of single objects.

## 1.0

- Command-line script: slice sweep, segmentation reveal, view presets. Reads Dragonfly `.ORSSession` files directly.
