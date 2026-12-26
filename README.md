# TomoReveal

TomoReveal is a desktop application that makes movies from cryo-electron tomograms and their segmentations. A slice moves up through the tomogram. On the way back, the 3D segmentation appears above the slice. Then the camera can rock, spin, or fly to close-ups of the structures that you select.

![TomoReveal with the demo data loaded](docs/images/02-loaded.png)

TomoReveal reads these segmentations:

- Dragonfly sessions (`.ORSSession`). You do not have to export anything from Dragonfly.
- easymode and Ais output (one `name__feature.mrc` file for each structure).
- Label volumes from other programs (`.mrc` or `.tif` that contain whole numbers).

The application is read-only for your data. It does not edit, rename or move tomograms, sessions or segmentations. It writes only the movies, in the folder that you select. It runs on your computer and does not send data to the internet.

This is version 3.15.0. The [change log](CHANGELOG.md) lists the changes in each release.

## Supported platforms

| Operating system | Terminal to use | Status |
|---|---|---|
| Linux | Bash | Tested (installation, tests and the window, with software rendering) |
| Windows 10 or 11 | PowerShell, Miniforge Prompt or Anaconda Prompt | Not tested yet |
| macOS | Terminal with Zsh or Bash | Not tested yet |

Everything is installed into a separate Conda environment named `tomoreveal`. The Python of your system is left as it is.

## Before you start

You need:

- A 64-bit Linux, Windows or macOS computer with a graphical desktop. About 4 GB of free disk space.
- A Conda-compatible installer, for example [Miniforge](https://conda-forge.org/download/). See the [Conda installation instructions](https://docs.conda.io/projects/conda/en/stable/user-guide/install/).
- [Git](https://git-scm.com/downloads). This is not necessary if you download a ZIP archive.
- A tomogram and a segmentation of it. See [Supported files](#supported-files). To try the application first, use the built-in demo data.

Install Conda first if it is not on the computer, and then start a new terminal. This command shows whether Conda is ready:

~~~text
conda --version
~~~

If you do not want to install Conda, use the [installer scripts](#install-without-conda).

## Install and start the application

### Windows PowerShell

In PowerShell, run these commands. Put the address of the repository in the first line.

~~~powershell
git clone PASTE_REPOSITORY_URL_HERE
Set-Location TomoReveal
conda env create -f environment.yml
conda activate tomoreveal
python -m pip install --no-deps -e .
tomoreveal
~~~

### Linux or macOS

In a terminal, run these commands. Put the address of the repository in the first line.

~~~bash
git clone PASTE_REPOSITORY_URL_HERE
cd TomoReveal
conda env create -f environment.yml
conda activate tomoreveal
python -m pip install --no-deps -e .
tomoreveal
~~~

No Git? Download the ZIP archive of the repository and unpack it. Open a terminal in the unpacked folder (the one with `environment.yml` in it) and skip the `git clone` line and the line after it.

The `conda env create` command downloads Python, Qt and the 3D and video libraries. This takes some minutes. FFmpeg for the movie files is included; a separate installation is not necessary.

### Linux: add software rendering

On Linux, also install the Mesa software renderer. TomoReveal uses it when the graphics driver cannot be used, and on computers without a display:

~~~bash
conda install -n tomoreveal -c conda-forge mesalib
~~~

Do not install this package on Windows. There it replaces the graphics driver with slow software rendering for the whole environment.

### Optional: picture effects on an NVIDIA card (Linux)

With an NVIDIA graphics card, the outlines, depth fade and blur of the preview can be worked out on the card, which makes large sessions much smoother. Install CuPy:

~~~bash
conda install -n tomoreveal -c conda-forge cupy-core cuda-nvrtc
~~~

TomoReveal then uses the card by itself (Edit ▸ Preferences ▸ Picture effects). Movies are the same either way.

If `tomoreveal` is not found, this does the same:

~~~text
python -m tomoreveal
~~~

To start the application on a later day, open a terminal and run:

~~~text
conda activate tomoreveal
tomoreveal
~~~

### Install without Conda

The `installers` folder contains scripts that download a small package manager (micromamba), install everything in one folder of your user account, and make a shortcut. Administrator rights are not necessary.

| Operating system | What to do | Result |
|---|---|---|
| Linux | Run `bash installers/install_tomoreveal.sh` in the TomoReveal folder | TomoReveal in the applications menu |
| macOS | Run `bash installers/install_tomoreveal.sh` in the TomoReveal folder | `TomoReveal.command` on the Desktop |
| Windows | Double-click `installers\install_tomoreveal.bat` | TomoReveal on the desktop and in the Start menu |

The Linux script is tested. The macOS and Windows scripts are not tested yet.

### Make sure that the installation is correct

Start the application and click **Try demo data**. Or run this command:

~~~text
tomoreveal demo
~~~

The application writes a small made-up tomogram in a temporary folder and opens it. If you see the tomogram slice with coloured membranes, vesicles, filaments and particles, the installation is correct.

## Make a movie

### The window

The window leads from your files to a finished movie in six steps, but it never forces an order: once data is loaded, every step can be opened at any time.

![The Movie step: the kinds of part and the outline on the left, the picture, the selected part's settings on the right, the timeline below](docs/images/02-loaded.png)

- **The rail** on the left lists the six steps: **Data**, **Structures**, **Movie**, **Look**, **Labels** and **Make movie**. A tick marks a step that is done, "!" one that needs your attention, and a number the things that stop the movie. These are hints; nothing is locked.
- **The left panel** shows what the step offers: files, structures, kinds of part, looks, labels, or what the movie is for. **Next** at its foot opens the following step. A card at its top says what the step is for the first time you open it; close it and it does not come back for this project.
- **The picture** in the middle is the frame of the movie under the playhead. **Slices** above it shows the tomogram slice by slice instead.
- **The settings** of what you selected are on the right: a part, a structure, a file, a label, the look, or Make movie. When nothing is selected, the picture takes the room.
- **The timeline** runs along the bottom.
- Messages appear for a moment at the bottom of the picture, some with a button such as **Play**. While a click in the picture chooses something (a structure for a close-up, points of a path), a banner at the top of the picture says so; Esc ends it.
- **Advanced** at the top right shows every option of the window. Without it you see the options most movies need, and those you changed; a line at the foot of each page says how many more there are. If an option in this guide is not where it says, switch **Advanced** on, or look for it with **Search** (Ctrl+F), which finds it either way.
- **Edit ▸ Undo** (Ctrl+Z) undoes any change: a part, a structure, the look, a label or the view. **Make movie** at the top right goes to the last step.

The short way: drop your files on the window, press **Play** to see the default movie, then **Make movie**.

### Faster window

While you turn the view, scrub the timeline or drag a camera slider, the picture follows the mouse as a quick, rough picture in your look: the same colours and see-through membranes, without outlines, depth fade and soft screen shadows. The full picture comes a moment after you stop. Frames you have already seen are kept, so scrubbing back over them is instant. Soft shadows are worked out in the background; for a moment after a change the structures show without them. Movies are always made from full pictures.

**Edit ▸ Preferences...** sets this for your computer: **While moving** (rough picture in the same look, rough picture in the Classic look, or the full picture every time), **Full picture after** (how long after you stop), **Frames kept** (memory for frames you have seen), and, with an NVIDIA graphics card and CuPy installed, **Picture effects** (worked out on the graphics card or the processor; see [Install](#optional-picture-effects-on-an-nvidia-card-linux)).

![Edit ▸ Preferences: the picture while you move things](docs/images/27-preferences.png)

On a large Dragonfly session (9 million triangles, NVIDIA RTX 4070 SUPER, preview 1008 × 567 pixels):

| | 3.7.1 | 3.8.0 |
|---|---|---|
| Pictures a second while turning the view (Soft look) | 4 | 62 |
| Full picture after you stop (Soft / Glass) | 0.30 / 0.30 s | 0.014 / 0.015 s |
| Opening the session (without drawing) | 10.0 s | 6.4 s |

Long jobs no longer stop the window: loading, **Size: half** and flat sheets show their progress with **Cancel**, and cancelling leaves everything as it was. Flat sheets are made in a separate helper process, so a sheet that runs out of memory gives a message instead of closing TomoReveal.

### Step 1: Data

Drop the files on the window, or use **Add files...** (on the empty picture, or in the **Data** step; its ▾ has **Add tomogram...**, **Add segmentation...** and **Try demo data**). You can drop all files at the same time, and add more later: new files are added to what is loaded. **File ▸ New** unloads everything and begins a new project (it asks first about changes that are not saved). Click a file for its settings on the right; **Remove** there unloads it (it asks first). When nothing is left to show, your movie is kept and comes back with the next data.

![The start: drop files, or try the demo data](docs/images/01-start.png)

| You have | Drop these files |
|---|---|
| A Dragonfly session | The `.ORSSession` file. The tomogram file is optional, because the session contains a copy of the image. |
| easymode or Ais output | The tomogram and the `name__feature.mrc` files |
| A label volume | The tomogram and the label file |
| Only a tomogram | The tomogram. The movie is the slice sweep and the overview. |
| Only a segmentation | The segmentation. The movie shows the structures without a tomogram. |
| A Dragonfly session and easymode output | All of them. The structures of both are shown. |

TomoReveal recognises each dropped file by its content. To choose yourself, use **Add tomogram...** (the file is always used as the tomogram) or **Add segmentation...** (a session, a label volume or easymode files; never used as the tomogram). If a dropped file was recognised wrongly, click it in the Data step and choose **Use as tomogram** or **Use as segmentation** on the right.

Large tomograms and sessions can take a minute to load. While they load, the picture shows a turning shape with **Cancel**, and the Data step says what is happening: each file with its size and time, then each surface ("building surfaces 3/15: Capsid"), and a note when a file is on a slow drive. Surfaces are kept on disk in TomoReveal's own folder (up to 5 GB, never next to your data), so opening the same data again is much faster.

**Size: full / half / quarter** (the settings of the data, on the right in the Data step) shows the tomogram and segmentation at half or a quarter size in each direction: about 8 or 64 times lighter and faster, for very large files. Everything you placed (arrows, frames, cuts, the clip box, models, slice numbers, close-ups) moves along, Undo goes on, and back at full size it is as it was. The choice is saved with the project.

![The Data step: the files on the left, the settings of the data on the right](docs/images/03-data.png)

#### The tomogram and the segmentations

**TOMOGRAM** lists every image that you can show under the segmentation. Only one is used at a time:

- **None**: no tomogram. The structures are drawn on their own.
- **your file**: a tomogram file that you loaded.
- **from Dragonfly session ...**: each image that is saved in a session, also filtered copies that you made in Dragonfly. When you load only a session, its first image is selected for you.

Sometimes the image is changed during the import into Dragonfly: it is cropped, binned, or an axis is flipped. Then the tomogram file and the segmentation are not on the same grid. TomoReveal compares your file with Dragonfly's copy and finds the crop, the binning and the flips. It then puts your file on the grid of the segmentation. A line below the list tells you what it found, for example "cropped to x 60-767, y 150-1315, z 6-73". easymode files that were made from the original tomogram file are put on the Dragonfly grid in the same way. If the file is not the image that was imported, TomoReveal tells you and shows Dragonfly's copy.

**SEGMENTATION** lists every multi-ROI and ROI of each session, and each label or easymode file, with a switch. Next to each one you see how many structures it has and, in grey, their names, so that you can see what you switch on. You can switch on several at the same time; their structures are listed in groups in the Structures step. For each session, TomoReveal switches on the one that looks like the final segmentation. Change it with one click if it chose wrongly.

- A segmentation on another grid than the tomogram is greyed out, with the reason, for example "511 × 720 × 250 voxels, but the tomogram is 512 × 720 × 250".
- The single-slice previews that Dragonfly's Segmentation Wizard leaves in a session, and Dragonfly's undo copies, are not listed. A grey line says how many were left out.
- **Remove** unloads a file or a session. Your files on disk are not touched.

#### Clips

A **clip** is a finished piece of video. **Right-click a part on the timeline ▸ Export as a clip…** saves that part, or a stretch of parts (choose the first and the last), as an MP4 of high quality, with or without the labels; it is made like a movie, with progress and Cancel. Beside it, a small `name.clip.json` notes where it came from (project, parts, size, voxel size).

**Parts to reuse in another project.** **Right-click a part ▸ Export parts…** saves that part, or a stretch of parts, to a `.trparts` file with the arrows and text shown in them, their cuts and models, and (if you tick it) the movie's look; card pictures go into a folder beside it. Parts of a group keep their speed. Fills are not saved, and a part can take over its slice, labels and turned objects from earlier parts; a message says so after the export. **File ▸ Import parts…** (or drop the file on the window) puts them after the part under the playhead, as one Undo step. When something differs, a dialog asks: which structure here stands for each one in the file (matched by name or colour first; **Leave out** skips it), where positions go (**Same voxels**, **Scale to this tomogram**, or **Relative to the clip box**), and whose look to keep. The file's cuts and models apply to the imported parts only, and your own cuts and models stay off there. If the parts were made with the volume flipped another way, a question comes first. If a single object is not the same one here, a message names the part or arrow, so you can choose it again.

**+ Add part ▸ Video clip…** puts a clip, or any other movie file, into this movie after the part under the playhead.
- It plays at its own speed. **Use from / to** (or drag the yellow ends of its block on the timeline) plays a stretch of it; Split cuts it in two.
- **Fit** shows the whole clip, with bands in the background colour when its shape differs; **fill** leaves no bands and cuts off its edges.
- **Labels**: this movie's legend, scale bar, slice number and captions are hidden over it (it has its own), unless you choose to show them. Your arrows and text can be put on top.
- **Fades**: fade in, fade out, and a cut, a dissolve or a fade to black into the next part.
- The project keeps the clip's path, never the video; a moved file is found again like the data files. The methods file says which seconds of the movie are a clip, and from which project when the clip has its note.

![An overview exported as a clip and added to another movie as part 4: its settings, and its frames on the timeline (demo data)](docs/images/38-clips.png)

#### Models

**Movie step ▸ Models ▸ + Add model…** opens a model file you have: an atomic model (`.pdb`, `.cif`), a density map (`.map`, `.mrc`, `.ccp4`, `.map.gz`, for example from EMDB) or a mesh (`.glb`, `.obj`, `.stl`, `.ply`, `.vtk`, for example a scene or surface saved from ChimeraX). The file can be anywhere on your computer and needs no coordinates: its size is in the file (Å in a PDB or mmCIF file, the pixel size in a map's header), and TomoReveal scales it to the tomogram's voxel size. Then **click the segmented object it belongs to** (a ribosome, a membrane protein): TomoReveal turns and moves the structure until it fills that object best, by shape (Shift-click: its middle just goes to the spot; Esc: it stays in the middle of the volume). Its settings then say how well it matches and whether the sizes differ ("The structure is 180 nm long, the object 92 nm"), and offer **Fit 1 / 2 / 3** (the best different ways it fits: a small or blurry blob can fit two ways round), **End for end**, **Fit again**, and the typed **Position** and **Rotation** and **Turn with the mouse** to move it by hand. When the object is much longer than the structure (a membrane, a long fibre), it is fitted near your click. **Stand on a surface…** (the model's axis along the surface's outward direction, for a membrane protein) and **Lay along a filament…** are other ways to place it. **Put it where I click…** just puts its middle at the spot you click.

**Colours** of an atomic model, as in ChimeraX: one colour, by chain, by polymer (chains with the same sequence), a rainbow from each chain's start to its end, by element, by B-factor or by hydrophobicity. **Chains**: tick chains to highlight them (the others are greyed or hidden) and type a name for a chain ("FlaB1"); **List the chains in the legend** then shows a row per chain (or polymer) in its colour with those names. Highlights and colours also apply to the close-up look (cartoon, sticks, fine surface).

**A scene from ChimeraX (`.glb`)**: **Models ▸ From ChimeraX…** shows how, step by step: set the model up in ChimeraX the way you want it (colours, threshold, cartoon or surface, Segger regions), copy the command it offers (`save ~/Desktop/name.glb center false`, or one that first shows a structure as a cartoon or a surface) into ChimeraX's command line, then choose the file it saved. TomoReveal names each piece after its ChimeraX model ("upper arch", "OMCC") and says what it found: how many pieces and how big, and, with a command to copy, when a structure was saved with every atom as a ball (heavy and grainy) or everything is one colour. TomoReveal reads it in Å, as saved, so its size is right; it splits it into **pieces** by colour (a chain, a domain or a region each keeps its own), draws it in the file's colours (or one colour, or a colour per piece), and the Chains table becomes a Pieces table: tick pieces to highlight them, name them, list them in the legend. A heavy file (more than 1.5 million triangles) is drawn from a lighter copy away from its close-up; **Close up ▸ full detail** draws all of it once you come close. **Same place as** puts it where the PDB it shows is (both are lined up by their middles) and says whether their sizes agree ("It is 83 nm long, the other 83 nm: the same size"). Show the PDB in no part, or as a box, and the `.glb` in the close-up.

**Where it is left out** (in the model's settings, under **In which parts of the movie**): in the parts the model is not in, **a box** its size and turn (see-through, edges drawn, in the model's colour), **the box's edges**, **a dot** at its middle (for a model much smaller than the picture) or **nothing** marks where it is, so the segmentation gives the whole cell and the box says where the model sits until the camera flies in (+ Add part ▸ Close-up ▸ zoom in to the model). The marker fades as the model fades in. New models start with a box; models in older projects with nothing.

In the close-up that zooms in to a model, **How** (under **Turns into**) chooses how the segmentation under it turns into the model: **Cross-fade** (one fades out as the other fades in), **Sharpen** (the segmentation becomes the model blurred to the tomogram's detail, which then sharpens) or **Ghost** (the segmentation stays around the model, see-through).

- A model is shown like a structure: a row in the Structures step and the legend, an eye per part, close-ups, arrows, cuts, turning objects and the surface styles all work with it.
- It is drawn from its own surface, made at its own resolution in Å and scaled with the tomogram's voxel size, so its detail is kept even when the tomogram has 10–20 Å voxels.
- **Shown in** (in its Model settings) chooses the parts of the movie it is in: untick a part to leave it out there (the same as its eye in that part).
- Its settings (click it in the Models list or in the Structures step): **Draw as** a molecular surface at a resolution (2 Å for a new model, drawn that finely where the camera is close; 15–20 Å looks like a tomogram's density), a backbone tube or atoms as balls (atomic models); **Contour** (maps); **Colours**: one colour or by chain; **Place by a click…** with the axis that points up and a turn about it; **Position** (voxels) and **Rotation** (degrees) typed.
- **Flip** and **Open at** (Data step) move the model with the tomogram. A flip mirrors where it is, never the model itself, so a protein keeps its hand; it stays in its object, standing or lying as before. While the volume is a mirror image (one or three axes flipped), a fitted model counts as placed: fit it again, or flip back.
- The project keeps the model's path, not its data; a moved file is found again like the data files. The methods file names the model file, how it was drawn, and whether it was fitted, placed or shown not to scale. A density map is read in X, Y, Z order whatever the axis order in its header.

![A made-up two-chain model standing on the membrane, coloured by chain, in a close-up; its Model settings on the right (demo data)](docs/images/37-models.png)
- Reading PDB and mmCIF files needs the package gemmi. It is in `environment.yml`; after updating TomoReveal, run `conda env update -n tomoreveal -f environment.yml` once (or the installer script again).

#### Keep only a part (clip)

In the settings of the data (Data step, on the right), **Keep only a part** keeps only a part of the tomogram, as with the clip box in Dragonfly. Each bar has two handles. Drag them to set the range that you keep along X, Y and Z. The parts outside the range are not shown in the preview or in the movie. The slice moves only through the Z range that you keep, and **Slices in the movie** sets the first and last slice of the slice sweep.

Each bar also has **from** and **to** boxes: type a slice number, or a length such as "120 nm". **Fit the view to the kept part** moves the camera closer. Remove the tick to keep the camera where it is. **Reset** shows the full tomogram again.

### Step 2: Structures

The **Structures** step lists the structures with the names and colours that are saved in the Dragonfly session (or in the `.json` file next to a label volume), one row each: the **eye** that shows or hides it, its colour, its name and its size. **All structures** at the top fades every structure together, for a "ghost" look.

- The **eye** hides or shows a structure. **Eyes hide or show in: the selected part only** (the default) hides it only in the part selected on the timeline: it fades out and back in at the part's edges, and an orange dot marks the eye. Switch to **the whole movie** to hide it everywhere. Right-click a structure in the picture ▸ **Hide … in this part** does the same.
- **Click a row** for the structure's settings on the right: its **Name** (the legend uses it), its **colour**, and **Add close-up**; then
  - **Appearance**: **Opacity** (100 % is solid; lower values let you see through it) and **Threshold** (easymode and Ais structures only: the surface is drawn where the score of the network is above it. It takes effect when the slider rests, is saved with the movie, and Undo brings it back. Close-ups, paths, arrows and fills of one object stay with that object; a message names those whose object is not there at the new threshold).
  - **Surface**: **Smoother surface**: off, a little, more or much takes away the bumps a segmentation leaves (**Smoothing steps**, folded under it, sets how round it is; 0 shows the raw voxel steps). **Flat sheet, even thickness** draws a membrane as a smooth sheet of the thickness measured in the segmentation (or one you type), with holes and breaks up to the **Fill gaps** size bridged. It is a model of the membrane, not the segmentation as it is: use the other levels to show what was segmented. A flat sheet takes a while on large membranes: the settings show its progress, the time so far and **Cancel**, and you can keep working meanwhile. If it may need more memory than your computer has free, TomoReveal offers to make it at half size first. **Flatness: less** keeps membranes that run 2 to 4 voxels apart as two sheets. **Remove specks smaller than** a number of voxels leaves out small separate bits of a noisy segmentation. **Detail**: full, or half (about 4 times fewer triangles, so large structures draw much faster).
  - **Style**: Normal, Outlined (flat colour with dark outlines; called Cartoon in earlier versions), Dots, Glossy (shiny, metallic or glass), the mesh styles, or **Shiny material** (its own plastic, jelly, pearl or metal, with the Shiny look). **Apply to all** gives every structure this style.
    - **Mesh** draws the surface's triangles as lines, so you see what is inside; **Mesh over surface** puts the lines over a see-through surface; **Square mesh** draws lines where the surface crosses evenly spaced planes along X, Y and Z. Set the line width, the line colour and the spacing (**auto** is about a twelfth of a typical object). Lines on the far side, and on the inner wall of hollow objects such as vesicles, are left out, so a mesh still reads as a solid shape. Mesh styles have no soft shadows and no outline.
    - **Colour by** a measurement: **height** (Z), **distance to** another structure (within a number of nm, measured to its nearest surface), **curvature**, or the **size of each object** (its length along its own long axis, or its segmented volume: for a hollow vesicle, its wall). Choose the colour ramp (viridis, cividis or magma) and reverse it if you like. A **colour key** (Labels step) shows what the colours mean, with units, and the methods file says it too.
    - A part can give a structure a style of its own (a part's settings ▸ **Look and effects in this part** ▸ **Style of**), for example a mesh in one close-up only; it blends in at the part's start.
  - **In the look**: **Treat as membrane** (see-through with the glass looks), and whether it has soft shadows and an outline.
- Right-click a row for Settings, Add close-up and Choose colour, and:
  - **Move up**, **Move down** (also **Alt+↑** / **Alt+↓**), **Move to top**, **Move to bottom**, and **Sort all** by name, by size or as in the file. This order is used everywhere: the legend, the close-up and camera path lists and the menus. It does not change the picture.
  - **Remove from this project...**: the structure leaves the movie, the legend, every list and every part, and no surface is made for it. Your files are not changed. Before it goes, TomoReveal lists what uses it: a close-up of only that structure stays in the timeline but is skipped, an arrow pinned to it stays where it is, and a camera path along it keeps its line. **Removed (n)** at the foot of the list shows the removed structures, each with **Bring back**.
- **Select several rows** with Ctrl-click (one more) or Shift-click (all from the last one clicked); then Move and Remove act on all of them.

![The Structures step with the membrane selected](docs/images/04-structures.png)

![A bumpy membrane with holes: as segmented, "much", and a flat sheet](docs/images/26-flat-membrane.png)

![Vesicles drawn as a surface, a mesh, a mesh over the surface and a square mesh (demo data)](docs/images/34-surface-styles.png)

![Colour by a measurement: the membrane by distance to the particles, the vesicles by size with the colour key, by curvature and by height (demo data)](docs/images/35-colour-by.png)

Structures that are hidden in Dragonfly, and the background, are listed in grey with the eye closed. Click the eye to show them anyway. A structure that has no name in the session is shown as "label 3 (no name in the session)".

#### Cuts

In the **Movie** step, under the parts, **Cuts** lists what cuts the picture. The first line is **Whole movie (clip box)**; click it for its settings on the right. **+ Add cut** adds a **Box**, **Half: cut away one side**, a **Thin slab** or a **Wedge: cut open a corner**; click a cut for its settings on the right (the plane and slab rows below are for cuts from older projects):

- **Cuts**: **Everything (all structures and the slice)**, or tick the structures it cuts (and **the slice**); the others stay whole. So the outer membrane can be cut open while the proteins inside stay whole.
- **Keep**: what stays: inside the box or outside it (a hole); the side a plane faces or the other side; inside a slab or outside it; everything but the wedge (cut away) or only the wedge.
- **X**, **Y**, **Z** of a box (**whole**, or from and to in voxels); **Through** (the middle, or a point you type) and **Faces** (across X, Y or Z, or a direction of your own) of a plane or slab; the **Thickness** of a slab; the **Angle** of a wedge, the axis it opens **around**, and how far it is **turned**.
- **Cut faces**: **open (as cut)**, **pale inside** (where the cut opens a structure, the cut material and its inside are drawn in a pale tint of its colour, so the cut is easy to see), or **solid** (the cut is closed with a flat face a little darker than the structure; a hollow structure shows a ring). Not on see-through structures.
- **Drag the cut in the picture**: with a cut selected, its handles show over the preview: drag a box's face (a square) to move that face, a plane's or slab's point along its direction; Shift-drag a box (or drag its ring) to move all of it. The typed numbers follow; one drag is one Undo step; a locked cut stays.
- **Show its frame in the preview**: a dashed outline while you work, never in the movie.
- Boxes (and planes across X, Y or Z) are drawn as quickly as the clip box. The other cuts are worked out once on the processor and kept; the slice is cut by boxes only.

A cut added while a part is selected cuts in that part only. In a part's settings, **Cuts in this part** switches each cut on or off for that part; a cut's own **In the movie** row chooses every part or some parts. Each change is one Undo step.

A cut can also **move** during a part: in the part's settings, **Moves** says how (**Grows from nothing**, **Closes in from the edges** or **Sweeps in from the edge**), **gently** or **steadily**. The cut ends where its own settings put it; before that part it waits at its start, and afterwards it stays where it ended.

#### Reveals

**+ Add part ▸ Reveal** offers:

- **Slide back, revealing the segmentation**: the slice slides down through the tomogram and the structures appear above it (as always).
- **A wall sweeps along X** / **along Y**: a side section of the tomogram sweeps across, and the structures appear behind it. Any slide can do this: **Slide along** Z, X or Y in its settings; its slice numbers then count along that axis (the label reads "x 120/256"). **Any angle**: a plane tilted as you choose (**tilt** from flat, **turn** around Z, or **Use the camera's direction**) sweeps through the tomogram, with the tomogram resampled on it (the label reads "plane 40/301"). These sections are drawn in the movie preview and the movie; the **Slices** view stays on Z and says so.
- **Walls close in**: a new box cut closes in from the edges of the volume to the middle half.
- **A box opens**: a new box cut opens a hole in the middle, growing from nothing.

Change the new cut in the **Cuts** list to choose where the walls stop or how big the hole gets.

#### Reveal the inside

![A quarter cut out of a vesicle with its pale inside, a wall sweeping along X, and a slice crop dimmed outside with a 5-slice average (demo data)](docs/images/32-cuts-reveals.png)

- **+ Add cut** (Movie step) with a close-up selected: **Wedge: cut open a corner** or **Half: cut away one side** opens it in that part. In the cut's settings, tick the structures it cuts (for example only the outer membrane), so what is inside stays whole. Under **Cuts in this part**, **Moves** lets it open while the part plays.
- **+ Add part ▸ Peel away…**: a still part in which a structure fades away slowly over the whole part, leaving what is inside.

Projects that used **Cut it open…** (no longer offered) play as before; their cuts are in the **Cuts** list.

#### A region of the slice

- **+ Add part ▸ One slice, zoomed in**: draw a frame on the slice, shown alone from the top on a fresh view (it was Close-up ▸ a region of the slice I draw…). The camera flies in and that region fills the picture, seen from the top, with the structures hidden and a scale bar. In its settings: the **Slice**, the **Region** (typed in voxels, or **Draw it again…**), **Show the whole slice**, the structures, and the view (tilt, turn, zoom).
- **Slice crop** in any part's settings: draw a frame on the slice; outside it the slice is **hidden**, **dimmed** (how much shows) or **blurred**, with no outline or a white, amber or black one. The camera does not move. **Inset**: a zoomed-in picture of the crop in a corner box (which corner, how wide), with **Lines** from the crop to it; each frame is drawn twice while it shows.

#### Slice thickness

**Look step ▸ Tomogram slice ▸ Slice thickness**: 1 slice (as it is), or the mean of 3, 5, 7 or 9 neighbouring slices: less noise, but detail across the slice blurs over that thickness (the line under it says how many nm). It is used in the Slices view ("5-slice average"), the preview and the movie, along the slice's own axis (X or Y sections too). A part can choose its own (**More settings ▸ Slice thickness**). The methods text written beside each movie states it; say it in figure legends too.

#### Turning single objects

![One filament turned 90° while the rest stays, a vesicle cut in half turning with its inside, and the membrane sinking into the slice (demo data)](docs/images/33-object-turns.png)

- **Move an object**, in a close-up's, overview's or hold's settings: **Pick objects…**, then click the objects in the preview (click one again to take it out; Shift-click takes the whole structure; Esc when done). They **turn** (and stay turned in the parts after it), **spin**, **rock** or **wobble** around Z, X or Y through their middle, gently or steadily, while the camera and everything else stay still.
- **Cut in half, facing the camera**: a plane fixed to the objects, so the cut piece turns with its pale inside showing.
- **Lift out**: the objects rise out of the tomogram (**× their height**), turn around Z while up (**° turn**), and come back (**Go back at the end**; off: they stay up in the parts after it), with a soft **Shadow on the slice** below them. **Explode**: each object of the picked structures moves away from the middle of them all (**× its distance**), and back.
- **+ Add part ▸ Close-up ▸ Turn an object…**: click an object; a close-up in which it turns once.
- Arrows and text pinned to a moving object go with it. Moving objects are drawn without soft shadows.
- **Hidden ones go by**, in any part that hides structures (the eye): **fade** (as always), **shrink**, **sink into the slice**, or **pop**. Coming back after the part is the same backwards.

### The Slices view

![The Slices view](docs/images/05-slices.png)

**Slices**, above the picture, shows the data slice by slice; its settings are on the right. It does not change the movie; **Movie** goes back to the picture.

- Move through the slices with the slider, **Previous** and **Next**, the mouse wheel, or the keys: Down or Right for the next slice, Up or Left for the previous one, Page Down and Page Up for ten slices, Home and End for the first and the last slice.
- **2D slice** shows the slice flat, with the segmentation filled, as outlines, or off. **Overlay opacity** sets how strongly the colours cover the slice. Ctrl + mouse wheel zooms, dragging moves the image, and a double-click shows the whole slice again.
- **3D at this slice** shows the 3D view with the slice at this position, and the structures above the slice, all structures, or none.
- The line below the image shows the slice number, the depth in nm, and under the mouse the position, the grey value and the name of the structure.
- Colours and which structures are shown come from the Structures step. The clip box is drawn as a dashed rectangle, and slices outside the movie's slice range are dimmed.

Three buttons pass what you found to the movie: **Start the slice sweep here**, **End the slice sweep here**, and **Add a close-up of** the structure under the mouse.

### Step 3: Movie

The **Movie** step's **+ Add part** button opens a menu of the kinds of part, each with a small picture: **Slide up**, **Reveal**, **Overview**, **Close-up**, **Close-up of what I click**, **View from here**, **One slice, zoomed in**, **Camera path**, **Hold** and **Card**. Choosing one adds that part after the part under the playhead and selects it; a kind that can't be used now is greyed out and says why (for example "Needs a segmentation"). Close-up, Camera path and Card have a submenu. Under them, **Parts of the movie** lists the parts in order, one line each with its colour, number, name, length and a switch; click a line for its settings on the right, right-click it to duplicate, move or delete it. **Return to the overview at the end** and the eyes of the selected part follow.

To show a structure in one part only, select the part and click the structure's closed eye there, or right-click an open eye ▸ **Show only in this part**.

#### The view
**Main view**, folded at the foot of the Movie step, sets the main view: click a view button, or use the **Tilt**, **Rotate** and **Zoom** bars. Or move around in the preview with the mouse:

| In the preview | Does |
|---|---|
| Left drag | Turns the view like a ball: drag down past the side and you see the tomogram from below |
| Left drag near the edge of the picture | Rolls the picture (a ring shows while you roll) |
| Hold X, Y or Z while dragging | Turns only around the tomogram's X, Y or Z axis (R: roll only; Ctrl: 15° steps) |
| Right drag (or middle drag, or Shift + left drag) | Moves the view sideways and up and down; the spot under the mouse stays under it |
| Mouse wheel | Zooms towards the spot under the mouse (in a close-up it changes that close-up's own zoom) |
| Ctrl + right drag up or down | Zooms smoothly |
| Double-click a structure | The view turns around that spot from now on; **C**, or the **Back to the middle** button that shows beside the view cube, goes back to the middle of the segmentation (Alt + double-click: a point on the slice) |
| Right click (without moving) | A menu: centre here, look from above / the side / the front, fit everything, fit the clip box, zoom to / hide / show only / close-up of the structure under the mouse, add an arrow or text here, use this view for the selected part, undo or redo |
| Arrow keys, Shift + arrow keys, Ctrl + Shift + ← → | Move, turn 15°, roll 15° (click the preview first). On a step or a close-up the keys and the right-click menu change its own view, not the movie's main view |
| + and −, F, Home | Zoom in and out, fit everything, back to the main view |
| 1, 3, 7 | Front, side, top view; with Ctrl: back, other side, bottom; 5: from the other side |

**Turning freely.** New projects turn like a ball: you can turn the tomogram upside down, look from below and roll the picture. The view turns around the middle of the segmentation you see (a small marker shows the centre while you turn), or around a structure you double-clicked; **View ▸ Turn around** can also choose the middle of the picture, as in earlier versions. **View ▸ Turning** switches between **Free** and **Upright** (the tomogram's Z stays up, as in projects from earlier versions), and **View ▸ Straighten** puts Z upright again after a messy turn, keeping where you look from.

![Free turning with the view cube (demo data)](docs/images/28-free-rotation.png)

**The view cube** in the corner of the preview shows where you look from. Click a face, an edge or a corner to look from there; the arrows beside it turn by 90° and the round arrows roll; drag the cube to turn the view. A small X / Y / Z marker (red, green, blue) shows the tomogram's axes, and the axis you hold while dragging lights up. **View ▸ View cube** hides it; it never goes into the movie. Under **Main view**, **X**, **Y**, **Z** and **Roll** boxes take typed angles. **View ▸ Show the box while turning** draws the outline of the tomogram during a turn.

Every bar has a number box beside it: type 30 for Tilt and press Enter (Esc cancels, the arrow keys step, Shift ten at a time). Right-click a structure ▸ **Rotate around this** makes it the centre of the turns; **View ▸ Show rotation axis** draws the axis the part shown or selected turns around, for every camera movement of overviews and close-ups (a ring when it points at you), in the preview only, never in the movie.

The **?** in the corner of the preview lists these. **View ▸ Moving around in the preview** can swap the left and right buttons or turn the mouse wheel the other way.

Moving around changes the view you see: in a part with a view of its own, that part's view (the preview says "Changing the view of part 4"), else the main view. In a close-up, turning, moving and zooming change that close-up (not when its view is locked). Where neither is on screen (a camera path, a card), they change the main view and show the overview. **Edit ▸ Undo** takes back view changes too: there is one history for every change.

Some buttons wait for a click in the preview (a banner at the top of the picture says what for): a structure for a close-up, objects, path points, a region, a spot for an arrow. Only one waits at a time. Esc or the same button ends it, and so do another one, New, Open, loading data and Make movie; one that belongs to a part or an arrow also ends when you select another part.

#### Locking

Lock what is finished, so it can't change by accident:

- **A part**: select it and click **Lock this part** above its settings (or right-click its line ▸ **Lock**). Its settings are greyed out; on the timeline it is striped, with a padlock, and can't be moved, trimmed, split or deleted. Its view is locked too, and arrows and text shown only in that part can't be changed. Playing it and moving the playhead through it work as usual. Click the padlock (on the timeline or above its settings) to unlock it.
- **An arrow, text box, drawn shape or label** (legend, slice number, scale bar, title, caption, orientation marker): right-click it ▸ **Lock**. It can still be selected, but not dragged or changed. A small padlock shows beside it in the preview, never in the movie.
- **Edit ▸ Lock all parts** and **Edit ▸ Unlock all** (which also unlocks arrows, text and labels).

Settings for the whole movie still apply to locked parts, as a master style applies to every slide: structure colours and styles, the Look step, the order of the structures. When such a change reaches a locked part, the window says so ("This also changes locked part 3."). A locked part keeps its speed too: a group's speed, **Group parts…** and **Ungroup** are refused when they would change it. Trying to change something locked does nothing and says "Part 3 is locked. Click its padlock to change it.", with **Unlock**. Locking and unlocking are undo steps; undoing an older change never changes a part that is still locked.

![Part 1 locked (padlock, striped block, greyed settings) and an overview split into parts 3 and 4 (demo data)](docs/images/29-lock-split.png)

#### The timeline

The strip under the preview is the **timeline**. Each part of the movie is a coloured block, in the order in which it plays; its width is its duration. Hatched stretches are the automatic camera flights and pauses between parts. The orange line is the **playhead**: the preview shows the frame under it.

The default movie has three parts: **Slide up through the slices**, **Slide back, revealing the segmentation**, and **Overview**. You can change all of it:

- **Add a part** with **+ Add part** in the Movie step or under the timeline (the same menu), or the small **+** on the playhead. The new part goes directly after the part under the playhead.
- **Start from a ready-made movie**: the ⋮ beside **+ Add part** ▸ **Ready-made movies** makes the parts for your data: a tour of every structure, a short teaser, or a loop for a slide. It replaces the parts you have; Undo brings them back.
- **Remove a part** with **Delete** (or the Delete key). Any part can be removed, also the default ones. **Undo** brings it back. **Reset to the default movie** (the ⋮ beside **+ Add part**, Movie step) starts again from the three default parts.
- **Make a part longer or shorter**: drag the right edge of its block. **Movie length**, above the list of parts, makes all parts longer or shorter together (flights, cards, clips, split and locked parts keep theirs); arrows and text keep their moment of the motion.
- **Move a part**: drag its block to another place.
- **Split** cuts the part under the playhead in two: slides, holds, overviews (still, rocking or spinning) and close-ups (orbit, rock, wiggle, push in, effects). The two pieces play exactly as the whole part did: the second carries on from the first, with no flight or pause between them, and the arrows and text go on in it. Then **+ Add part** puts something between them, for example a hold to stop a spin in the middle, or a close-up. A piece can be made longer or shorter (its stretch plays slower or faster). Changing how a piece moves (camera movement, angle, zoom, wiggle ...) asks first: **Change both halves**, or **Make this a part of its own** (it then plays its movement from the start over its own length). Right-click ▸ **Join with the next part** makes two pieces one part again. During a camera flight the playhead first moves to the nearest end of the flight. Camera paths and cards can't be split yet.
- **Split an arrow's or text box's bar**: right-click the bar ▸ **Split here** (at the playhead): it ends there and a copy goes on.
- Switch a part off in the Movie step's outline to leave it out without removing it.
- Right-click a block for the same actions.

| On the timeline | Does |
|---|---|
| Click or drag on the time scale | Moves the playhead; the preview follows (playback stops there) |
| Click a block | Selects the part; its settings show on the right of the picture |
| Double-click a block | Opens the Movie step with the part's settings |
| Drag the right edge of a block | Changes its duration (0.1 s steps; with Shift 0.5 s) |
| Drag a block sideways | Moves it; Esc cancels |
| Right-click a block | Add part after, Duplicate, Split at the playhead, Join with the next part, Move left, Move right, Switch off, Delete |
| Ctrl + mouse wheel, touchpad pinch, Ctrl + plus / minus | Zooms in time, around the mouse |
| Mouse wheel, Shift + wheel, two-finger swipe, middle drag | Scrolls |
| Ctrl + 0, or Shift + Z | Shows the whole movie (**Fit all**) |
| Drag either end of a transition | Starts it before the previous part ends, or lets it run into the next part (overlap) |
| Left / Right arrow | One frame back / forward (with Shift: one second) |
| Up / Down arrow | Previous / next part |
| Home / End | Start / end of the movie |
| Space | Play / stop |
| Delete | Removes the selected part, or the arrow or text whose bar you clicked last |
| Ctrl+D | Duplicates it |
| S | Splits the part under the playhead |
| Ctrl+Z, Ctrl+Shift+Z (or Ctrl+Y) | Undo, redo |

The keys work while the timeline has the focus (click on it first), so they never change the movie while you type a caption.

**Zoom**: the bar under the timeline, at the right of the line of text, has **−**, a slider, **+**, **Fit all**, **Zoom to part** and **Compact** (lower blocks for long movies). When you are zoomed in, a thin strip above the timeline shows the whole movie with a light box for the part you see: drag the box to scroll, drag its edges to zoom, click elsewhere to jump there. Very short parts merge into a grey "several parts" mark when zoomed out; its tooltip lists them. The zoom is saved with the project. The line of text (time, part and its name) shortens with "…" when there is no room; its tooltip has the whole text.

![The timeline zoomed in, with the overview strip](docs/images/17-timeline-zoom.png)

**Play** plays the movie in the preview from the playhead, in real time. When drawing is slow (large tomograms, software rendering), it skips frames to keep time; the movie file always has every frame.

#### A part's settings

Click a part, on the timeline or in the outline of the Movie step, and its settings show on the right of the picture. Every part has a **Duration**, a **Caption** (text at the bottom while it plays), a **Tomogram** choice (see the next step) and **Transition in** (the seconds of camera flight into it; **automatic**, or 0 to cut straight to it).

| Part | Settings |
|---|---|
| Slide | From (first slice, last slice, where the slice is, a slice number), To, Structures (hidden, above the slice, all, leave as they are), Pause before, Pause after |
| Overview | **Camera movement** (still, turn by an angle, spin, rock, wobble, bank), **Axis** (Z, X, Y, the screen's up-down or side-to-side line, the viewing direction, or your own direction), **Centre** (the middle of what is shown, so a clipped tomogram turns around itself; the whole tomogram; or a point you click), **How far**, **How many**, **Keep the size steady**, **Start gently**, View (main view or own view) |
| Close-up | Structure and Object (or Objects in focus), Other structures (colour and opacity), **Camera movement** (as overviews, plus wiggle; spin around Z is the orbit), **Axis** (also the object's own long axis), **Centre** (the objects or a point you click), Camera push-in, Highlight, Object effect, Zoom, Tilt, Vignette |
| Hold | only the common settings |
| Card | Background, text and picture blocks, Fades (see [Title and end cards](#title-and-end-cards)) |
| Camera path | What the camera follows, or its points; Camera, Looks, Other structures (see [Camera paths](#camera-paths)) |

Each line has a stripe in its part's timeline colour (blue slides, green overviews, red close-ups, purple cards, orange camera paths, grey holds). Every part also has **On the picture**: show or hide the legend, slice number and scale bar during this part only.

**Look and effects in this part** gives a part its own look. Its **Smoother membranes** can be **flat sheet**: the part draws every membrane as a flat sheet, while the rest of the movie keeps the usual surfaces. The picture shows the usual surface until the sheets are ready, and **Make movie** waits for them.

**Transitions.** Each part's settings end with "Transition from part 3 to part 4":

- **Kind**: camera flight, cut, cross-dissolve, fade through black or white, and its length (automatic, or seconds).
- **Leave / arrive**: how gently the camera leaves the previous part and arrives at this one (sudden, gentle, very gentle); the small picture shows the speed.
- **Overlap**: start the transition before the previous part ends, or let this part's own motion start before the transition ends (also by dragging the ends of the transition on the timeline).
- **Flight path**: straight, or an arc a little higher in the middle.

Slides, spins, turns and orbits also have **Slow down at the end**.

**Camera movements.** **Turn** turns by the angle under How far and stops there; the next part starts from the turned view (Turn starts and ends gently; untick to change). **Spin** makes whole turns (How many, and the other way round). **Rock** swings back and forth, **Bank** tilts the picture around the viewing direction and back, and **Wobble** lets the axis circle slowly, leaning by How far; all three end where they began. Turns around any axis but Z keep one distance, so nothing leaves the picture; with Bank the picture is a little smaller for that reason. **Centre ▸ a point I click…** asks for a click on a structure or the slice; **Axis ▸ my own direction…** shows x, y and z boxes and **Click two points** (the camera turns around the line through them).

![A close-up spinning around X, with its axis drawn through the vesicle (View ▸ Show rotation axis; demo data)](docs/images/30-camera-moves.png)

#### Close-ups

- Click a structure in the **Structures** step and press **Add close-up** on the right, or use **+ Add part ▸ Close-up** (or **+ Add part > Close-up of** under the timeline), to add a close-up of all of that structure.
- Choose **+ Add part ▸ Close-up of what I click** (or choose "an object I click in the preview"), then click one object (one vesicle, one filament) to add a close-up of that object only.
- To change what a close-up shows, open it and choose another **Structure** or **Object** from the lists. The caption follows the structure unless you typed your own.
- A close-up of a structure that you switched off in the Data step stays in the list, marked "structure not loaded", and is left out of the movie until the structure is back.
- **Several objects together**: open the close-up, tick whole structures under **Structures in focus**, or click **+ Click objects in the preview** and click objects one by one (click again to take one out, Shift-click for the whole structure, Esc when done). The camera frames all of them; each keeps its colour. **Make a close-up for each** (right-click the part in the outline) turns them into one close-up each, a quick tour.
- **A close-up of a frame you draw**: **Frame a region...** in a close-up's settings (or **+ Add part > Close-up of > a region I draw in the preview**), then drag a frame over the preview: the close-up shows only what is inside it, for example where two objects touch.
- **Other structures**: grey, darker, unchanged colour, or **hidden**, and their opacity.
- New close-ups look from the top (Tilt 0°). **Keep zoom steady** keeps the camera at one distance, so the object does not grow and shrink while the camera moves.
- **Blur the background**: as in the Look step, off, light, medium or strong. The objects in focus stay sharp; what is nearer or further away is blurred. While the preview plays, it shows the light level.
- **Vignette**: darker edges around the objects in focus, as set in the Look step or for this close-up only.

#### Close-up animations

They can be combined:

- **Camera movement: wiggle**: the camera circles slightly around the object, so its 3D shape shows while it stays in place. It starts and ends at rest, and fits whole circles into the close-up so it ends where it began. Choose the size, the speed (slow to fast) and the shape: circle, figure eight, or drift (slow, never repeating).
- **Camera push-in**: the camera moves slowly closer (it never goes so close that the objects leave the picture).
- **Highlight**: the objects pulse brighter, or get a glowing outline.
- **Object effect: cross-section sweep** is no longer offered (2026-12-15): a cut that moves through the objects does the same and more (Movie step, Cuts; a cut can be used only in this close-up). Projects that already use it play as before.
- **Object effect: grow in**: the objects build up from the bottom or from the slice, or fade in.

#### View from here

**+ Add part > View from here** adds a still view with its own camera position, taken from the main view. While the playhead is inside that part (selected or not), dragging and scrolling in the preview change the view of this part only (the preview says "Changing the view of part 4"); its settings also have Tilt, Rotate and Zoom bars. Two of these parts in a row make the camera fly from one position to the other.

#### Camera paths

**+ Add part > Camera path along** a structure makes the camera glide along it, for example along a membrane. TomoReveal finds the middle line of the structure (or of the object you click); **Reverse direction** starts from the other end. If the object is too small or round to follow, it says so: use points instead.

**+ Add part > Camera path through points** makes the camera fly through points that you set: **+ Point from this view** (P) stores where the camera is in the preview, after the selected point; a new path opens the tomogram **seen from above**, where each click puts a point on the top surface under the mouse (or press **Draw the path** and draw it), and a small picture in the corner shows what the camera sees at the selected point. Each point can **stop** the camera for some seconds. In the preview, drag a numbered point to move it, or right-click it to delete it.

For both: **Camera** sets the distance and the side the camera looks from, **Looks** whether it looks at the path or a little ahead and whether it moves at even speed or slows down at the ends. The path is drawn in the preview while the part is selected, never in the movie.

**Fly-through** (+ Add part ▸ Camera path ▸ **Fly-through...**): choose where the camera starts (outside, in front; at the side; above), what it flies through (**the widest gap**, which TomoReveal finds between the structures, or the middle), where it ends (inside, at the middle, or out the other side), a gentle curve or a straight line, and its length. It becomes a path through points that you can change like any other. **Fade structures the camera passes through** (also a tick box of every path through points) fades each structure out as the camera comes close and back in once it has passed.

![Four moments of a fly-through: the camera comes in, passes the vesicle, and the vesicle fades while the camera goes through it (demo data)](docs/images/31-fly-through.png)

**Following a structure calmly**: **Steadiness** chooses close (follows the bends), steady (the default) or very steady, with a slider for fine control. The camera glides on a smoothed rail at a constant height, keeps the picture upright and turns at most 20° per second. **Edit as points** turns the path into a path through points you can adjust.

**Calm ends**: the flights into and out of a camera path take as long as a gentle turn needs (**Ends ▸ calm flights in and out**, on for new paths), and **hold at start / at end** keeps the camera still at the first and last point. Projects with paths from older versions offer once to make them smoother (Undo brings the old path back).

**Edit from above** (a path through points) looks straight down on the tomogram while you lay out the path: click to add points at the **height** you chose (or on what you click), drag them, or **Draw the path** with the mouse (about one point every 30 pixels). A strip under the preview shows each point's height; drag a point up or down there. Your view is back as it was when you switch it off or press Esc. **Play path** flies it.

**The path editor** (a path through points, while its part is selected):

- The path is drawn as a thin line with arrows, the points as numbered circles (green **S**, red **E**), each with a small camera mark and a crosshair where it looks.
- Click on a structure or the slice to add a point after the selected one, or on the line between two points to add one there (a **+** shows where). Drag a point to move the camera on the plane facing you; hold **X**, **Y** or **Z** to move it along that axis only, **Alt** to move it nearer or further. Drag its crosshair to change where it looks. **Ctrl+click** selects several points (dragging one moves them together; Delete removes them). **U** gives the selected point the view on screen. Double-click a point to look from there. Esc ends editing.
- Click a point to open its panel: **Zoom** and **Field of view** at that point, **Keep** this zoom for the next points or only here, and **Keep the size the same** when the field of view changes (a dolly zoom). Ctrl + wheel and Alt + wheel change them.
- The **table of points** in the part's settings shows x, y and z (voxels or nm), the time to the next point (empty: by the length of the way) and **stop**; type a number to change the path. Under it: the selected point's stop time, speed, zoom, field of view and description, **+ Point from this view**, **Update from this view** and **Delete**. **Reverse**, **Even out speeds** and **Smooth the path** (less to more) change the whole path, and **Height** lifts or lowers the selected points together. There is also one zoom for all points and **Play path**.

![The path editor with numbered points](docs/images/19-path-editor.png)

#### Show, fade or hide the tomogram

In the **Look** step, the section **Tomogram slice** on the right sets the default for the whole movie: **Show the tomogram slice**, and its **Opacity** from 0 to 100 %.

Each part of the movie has its own **Tomogram** choice in its settings:

- **as in the Look step**: as set there (what that is now is shown in brackets).
- **shown**: fully visible.
- **faded**: see-through, with the opacity that you set for this part.
- **hidden**: not shown, so only the structures are visible.

**Change** says how it goes from the way the part before showed the tomogram: **over the first** few seconds of this part (0.5 s unless you change it), or **over the whole part**. A line under it says what really happens, for example "From part 2 (hidden) to shown, over 3 s". The Change row is greyed out when it can't do anything: in the first part, when the part before showed the tomogram the same way, and right after a close-up (the flight back already makes the change). For example, set the overview to **hidden** to let the tomogram fade out after the reveal. If you hide the tomogram during a slide up, a grey line warns you that this part then shows nothing.

#### Title and end cards

**+ Add part ▸ Card** (or **+ Add part > Title card**) puts a card with the tomogram's name at the start; **End card (thank you)** puts one at the end; **Blank card** puts one at the playhead. Select the card (its settings are on the right) to set its **background** (a colour, a gradient, a picture, or see-through), its **blocks** of text (with line breaks, size, colour, bold) and pictures (logos with their transparency), and its **fades**: fade in from black, fade out, or dissolve into the next part. Drag the blocks in the preview to place them. Cards hide the legend, slice number and scale bar unless you switch them on for the card.

### Step 4: Look

In the **Look** step, click one of the pictures: each is a look, drawn from your own data at the playhead. The look in use is marked.

The looks come in three groups:

- **Lit**: **Soft** (white background, soft shadows in creases, thin outlines, far things paler; new projects start with Soft), **Soft on black**, **Ceramic** (matte, like porcelain; **Membranes ▸ Show as ▸ see-through** shows what is inside), **Glass membranes** (pale, see-through membranes), **Clay with colour**, **Shiny**, **Warm–cool** and **Wax**.
- **Drawn**: **Cel shading**, **Cartoon**, **Pastel poster** and **Painted**.
- **Classic**: **Classic** (as in earlier versions).

**Illustration**, **On the tomogram** and **Ceramic with see-through membranes** are no longer offered: they were nearly the same as Glass membranes, Soft and Ceramic. Projects that use them are drawn as before.

The five newest:

- **Cel shading**: like an animated film. Each colour in two or three flat shades instead of a smooth fade, with dark outlines in a darker shade of each colour. The light always comes from the upper left of the picture, also while the camera turns. **Light ▸ in flat steps** with **Steps**, **Softness**, **Darkest step** and **Light from**; **Soft shadows ▸ In two flat steps**.
- **Cartoon**: like a children's book. Bright flat colours in two shades, one shiny spot, bold black outlines thicker round the outside (**Round the outside**), on sky blue. **Round off every structure** makes every surface as smooth as it can be.
- **Clay with colour**: everything in matte grey clay with deep soft shadows and a soft shadow on the floor, so the structures you choose stand out in their own colour: **Colours ▸ clay (grey)** and **Keep in colour**, where you tick structures and **What a close-up is about** (it fades into colour as the camera moves in). While none are ticked, **Small structures, while none are ticked** keeps the smallest ones (not membranes or walls) in colour. A part can choose its own (**In colour here**: the structures in focus, the ticked ones, or both). The methods text says which structures kept their colour.
- **Pastel poster**: pastel colours in two soft shades, outlines in a dark shade of each colour (**an ink line in each colour**), the slice drawn faintly on cream paper, far things fading into the paper. **Paleness**, **Paper colour** (a colour of your own) and, on paper, **Fade into the paper**.
- **Shiny**: shiny surfaces with a fixed studio reflection, quick to draw: **Shiny material** plastic, jelly (see-through, so you see inside), pearl or metal. A structure can have a material of its own (Structures step ▸ **Style ▸ Shiny material**). The materials are drawn by TomoReveal itself:

![The four shiny materials, drawn by TomoReveal](docs/images/39-shiny-materials.png)

![The five newest looks on the demo data](docs/images/40-looks-stage-a.png)

Three settings make the looks work on real segmentations, where the slice fills much of the picture, Dragonfly often leaves structures grey, and ribosomes are a few pixels across. Each new look sets them, and they can be used with any look:

- **Tomogram slice ▸ In this look**: the slice as it is, faintly in the background's colour, in clay, darker, or hidden.
- **Give grey structures a colour** (Depth and colour): each grey, white or black structure gets a colour of its own.
- **Keep small objects in colour** (Outlines): on objects too small for the outline, the line goes round the outside only.

**Painted** looks like a watercolour on warm paper: soft colours in two shades with cooler shadows, paint texture that stays on the structures while the camera moves, darker paint at the edges of each shape, ink outlines of uneven width and a faint paper grain. Its settings are in **Depth and colour**: **Paint texture**, **Darker at the edges**, **Ink wobble**, **Cool shadows**, **Paper texture** and **Texture in movies** (stays on the structures, or flickers like hand-drawn animation). Painted also draws **colour families** together: membranes, filaments, vesicles and organelles, and models each lean towards one colour. **Group automatically** sorts the structures by their names; choose a structure's own family, and the family's colour, in its settings (Structures step ▸ In the look ▸ **Colour family**).

![Soft and Painted on the demo data](docs/images/41-painted.png)

**Warm–cool** is lit like a technical illustration: surfaces facing the light are warm, those facing away cool, so the shape reads clearly without dark shadows (**Light ▸ warm and cool**). **Wax** is soft and translucent: the light reaches round the sides, and thin parts such as membranes and vesicle walls glow lighter, as if light shone through them (**Light ▸ soft, like wax**; **Glow** sets how much, 0 % for none). The glow is an illustration: the methods text says so.

![Soft, Warm–cool and Wax on the demo data](docs/images/43-warmcool-wax.png)

**Painted cross-section** (Movie step ▸ + Add part ▸ **Painted cross-section**) shows a thin slab of the volume face on and nearly flat: cut faces a little lighter than each structure, membranes cut as bands, and only **Depth behind the cut** shown, fading into the paper.

**Fills** (Structures step ▸ **Fills** ▸ **+ Add fill**) paint the empty space inside or between structures in a flat colour, for illustration: **Fill inside** on a structure's own menu, or **Inside structures…** (vesicles, ER, and open shapes such as a cell wall that runs out of the picture, closed where the segmentation ends; counted before they are filled; **Show how each was filled** names the way used for each object), **Click where to fill**, seen from above (Shift-click adds more; an open space ends where the segmentation ends, or at a line you draw across it), **Between two objects**, **Draw a region** or **Everything segmented**. A fill never covers a structure, is not part of the segmentation and never changes your files. It shows where the volume is cut open (the slice, a cut with faces, a cross-section), in its structure's colour made paler or your own; give it a legend name if you want a legend row ("(illustration)" is added). The methods text says what was filled.

![A painted cross-section of the demo data with the vesicles' insides filled](docs/images/42-cross-section-fills.png)

The X-ray look was removed: projects that used it open in **Soft on black**, with a short note.
- **My looks**: **Save this look...** keeps the look as it is now, under a name, for every project. Right-click one to delete it (it asks first).
- **Background**: the row of swatches under the looks: black, white, light grey, dark grey, a gradient, the tomogram slice, sky blue, cream paper, warm paper or warm grey.

The settings of the look are on the right, in sections: **Membranes**, **Shadows** (soft shadows; on the tomogram slice; between structures), **Outlines**, **Lighting**, **Depth and colour**, **Vignette**, **Tomogram slice** and **Preview quality**. Change any of them and the look is your own:

![The Look step: the looks drawn from the data, and their settings](docs/images/06-look.png)

- You can change **Soft shadows** (strength and reach; they are part of the surfaces, so they never flicker in movies), **Outlines** (thin, medium, thick; dark, black or a darker shade; also between touching structures), **See-through membranes** (which structures count as membranes: **Treat as membrane** in a structure's settings, Structures step), **Depth fade**, **Richer colours on white backgrounds** and **Matte lighting**. The look is then your own: **Save this look...** keeps it under **My looks**, for every project. **Background**, the row of swatches under the looks, offers black, white, light grey, dark grey, a gradient, the tomogram slice, sky blue, cream paper or warm grey.
- **Opacity** of a structure (Structures step) makes it see-through, and its outline fades with it.

![Classic, Soft and Glass membranes](docs/images/21-looks.png)

- **Lighting** (its own section): the choice **Lighting**: Default is the lighting of earlier versions. Simple uses one light; Soft adds soft shadows in creases (ambient occlusion; it works on the whole picture); Full adds slice shadows; Flat shows colours only. Set the **direction** with the sliders or by dragging on the ball, and **Brightness**, **Fill light**, **Ambient** and **Shininess**. **Light moves with the camera** keeps the light where the viewer is; without it, the light stays in place and highlights move when the camera turns.
- **Shadows**: **Structures cast shadows on the tomogram slice**, with **Strength** and **Softness**, lit from the direction above. **Shadows between structures** needs a graphics card and is offered only where TomoReveal's test of the graphics card passes.
- **Preview quality**: **Smooth edges** in the preview (Off or Fast). The movie has its own choice in Make movie ▸ Quality details (**Smooth edges in the movie**): Off, Fast or Best (the default). Projects that chose Multisample in an earlier version are drawn with Best. Previews without a choice of their own (the command line's `preview`, the browser, the Slices view and the pictures of the looks) use Fast.

### Step 5: Labels

In the **Labels** step, seven rows switch the **legend**, the **slice number**, the **scale bar**, the **title**, the **captions**, the **orientation arrows** (X red, Y green, Z blue; **Axes**) and the **colour key** (for structures coloured by a measurement) on or off; click a row for its settings on the right: its size, **Reset position**, and its own options (the title's text, the legend's title and columns, the scale bar's length, the captions' box). The orientation arrows turn with the camera; they show in the preview only, unless you tick **also in the movie**, and you can give them your own labels. Captions can have a **coloured box** in any colour. Each part can override this for itself (its settings, **On the picture**).

- **Move** an item by dragging it in the preview; drag its corner handle to make it bigger or smaller (hold Shift for steps of 0.1). It snaps to the edges and the centre lines. Right-click an item for Hide, Reset position, Bigger, Smaller, and, for the legend, one or two columns and the box. **Layout boxes** (over the picture, Labels step) shows all items, also hidden ones, as dashed boxes.
- The legend keeps one size for the whole movie (new projects): in a close-up the rows of the other structures fade instead of leaving.
- **Changes apply to: the whole movie / this part** (at the top of every label's settings): with **this part**, moving or resizing a label, its **Place** and the legend's columns are kept for the part selected on the timeline only; the rest of the movie keeps its own. Between parts the label glides to its new place during the transition (at a cut it jumps). **Use the movie's place** takes the part's own place away again.
- **Place**: one of nine places (top left ... bottom right), also from the right-click menu of a label in the picture.
- **Order** (the legend's settings): **as the Structures step**, or **my own order** with ↑ ↓. Untick a structure in the list to leave it out of the legend; it is still shown in the picture.
- **Empty rows** (the legend's settings): when a structure is hidden in a part, its row fades and the rows below slide up to close the gap (**close the gap**, new projects), or the row keeps its place (**keep the place**, projects from earlier versions, so their movies don't change).
- The positions are kept as fractions of the picture, so they stay in place at every quality (Draft, HD, 4K, square, portrait).
- **Scale bar**: its length comes from the voxel size of the data (Data step, settings on the right, **Scale**). The voxel size is one voxel of the tomogram at full size; if the tomogram was binned after its header was written (a Dragonfly session keeps the unbinned size), choose **Binned after import: 2× / 4× / 8×**. The line below it says how big the tomogram comes out at that size, so a wrong value shows at once (tomograms are usually 100–800 nm thick). Many files say 1 Å or 0 by mistake; then a card in the Data and Labels steps warns you, and **Set the voxel size** takes you there. With **automatic length**, a round number (1, 2 or 5 × 10ⁿ nm) is chosen for each part. **Flat on the picture**, the bar is exact at the centre of the view (switch on Orthographic view for an exact bar everywhere); **lying on the slice**, it is exact in every view.

![Orientation arrows and a caption in a coloured box](docs/images/24-orientation.png)

![The Labels step with an arrow selected](docs/images/07-labels.png)

#### Arrows and text

In the **Labels** step, **Arrows and text** lists them, one row each; click one (or the arrow itself in the picture) for its settings on the right: label, shape or box, colour, when it shows, **+ Point at more**, **More...** and **Delete**.

- **+ Add arrow**, then click the spot the arrow should point to (or right-click in the preview ▸ **Add arrow here**). The tip stays on that spot while the camera moves. The label is the structure's name; type over it (Esc drops what you typed). A new arrow or text goes into the part on screen, which is then selected; on a card nothing is added.
- **+ Add text** adds a text box; drag it into place.
- **Draw** them: the **Draw** toolbar over the picture (Labels step) has **Arrow** (press at the tail, drag, let go where it points; Shift for steps of 15°), **Curved** (then drag the yellow handle to bend it), **Freehand** (draw it as with a pen), **Line**, **Ellipse** and **Rectangle** (Shift: circle or square). **Follows the structure / Stays on the picture** decides whether the tip is pinned to the structure under it (it then follows that spot when the camera moves) or stays where it is on the picture; with arrows selected, it switches them.
- In the preview: drag an arrow's tail to turn it or make it longer, and drag its tip to another spot: a crosshair shows where it goes and what it will be pinned to; over empty space the arrow stays there on the picture. Right-click ▸ **Move tip...** then click where it should point. Right-click an arrow or a text box for its shape (arrow, thin arrow, pointer, ring, bracket), box, colour, Duplicate, Copy to another part, Delete, and **Make all arrows look like this one**. Ctrl + click selects several; with several text boxes, **Align** lines them up.
- Lines and curves can have arrowheads at the end, the start, both or none (right-click ▸ **Arrowheads**).
- Each item has its own **from** and **to** time in its part (**Start here** and **End here** take the playhead). It fades in, grows, pops, or **draws itself on**. Its bar on the timeline can be dragged.
- Arrows hide while their structure is switched off, not yet revealed by the slide, outside the clip box, or out of the picture. Labels never cover each other.
- **Shapes and arrows**: an ellipse or rectangle can have a see-through **Fill** in any colour (35 % by default). An arrow's **Shape ▸ Block arrow** is a wide body with a big head, sized by the arrow's width and head settings, with an **Edge** (thin, none, black, white or any colour). **Head**: triangle (as before), open V, concave, round dot or bar. A curved or freehand arrow's **Body ▸ filled body** is one shape that widens from the tail to a big head.
- **Styled words**: in a text box, an arrow's label, a caption (a part's settings), the title, a card text or a structure's **Name** (Structures step), select words and press **B**, **I**, **x²** or **x₂** (or Ctrl+B, Ctrl+I) to make just those words bold, italic, superscript or subscript: *Selenomonas sputigena* in italic, nm², CO₂. The legend follows the structure's name. Typed characters stay as typed (stars, ~).
- **Font**: TomoReveal's own font, the common fonts on your computer, or **More fonts…** (every font, with a search box). Text boxes, arrow labels and cards have it in their settings; the legend, slice number, scale bar, title, captions and colour key in theirs (Labels step). A project opened on a computer without that font uses TomoReveal's own and says so once.
- **Text**: the whole text bold, italic, underlined or struck through, with an outline round the letters (reads over anything) and a soft shadow. **More text settings**: letter and line spacing, and for text boxes the padding and how round the corners are.

![Two arrows with labels](docs/images/20-arrows.png)

![Drawn arrows and shapes; the selected curve shows its handles](docs/images/23-draw.png)

![Left: a text box in another font with an italic species name, nm² and an italic legend row and title; a caption with an outline and shadow. Right: block arrow, five arrowheads, a filled curved arrow and a filled ellipse (demo data)](docs/images/36-arrows-text.png)

### Step 6: Make movie

In the **Make movie** step, say what the movie is for: **A talk** (MP4 in HD), **A paper** (MP4 in 4K), **Over a slide** (a see-through MOV), **Video editing** (a ProRes MOV) or **A quick look** (Draft, fast). You can choose more than one: a talk and a slide, for example, makes both files in one go. Then the name and the folder.

On the right:

- **The check list**: whether every part can be drawn, the voxel size is known, surfaces and camera paths are ready, and the movie can be saved under that name. A stop greys out **Make movie** and says why; when everything is ready it folds to one line, such as "Ready. 21.2 s, about 16 MB."
- **Estimated file sizes** for every quality, a few seconds after you stop changing settings. They come from a few frames of your movie; "rough" ones are scaled from HD.
- **Make movie**.
- **Quality details** (folded) has every choice:

- **Quality**: Draft, HD, 4K, square or portrait.
- **Save as**: tick any of **MP4** (plays everywhere), **MOV** (the same video in a QuickTime file), **Transparent MOV** (see-through background, for putting the movie over a coloured slide or another video; the tomogram slice stays opaque), and **Editing MOV** (large, high quality, for video editing programs). With a Transparent MOV, **Keep the background** keeps the background colour (paper, sky...) and the floor shadow in it instead of leaving them see-through. One render makes all ticked files: `name.mp4`, `name.mov`, `name_transparent.mov`, `name_prores.mov`.
- **File size**: Balanced, Larger (best quality) or Smaller (about a quarter smaller at nearly the same quality). The resolution never changes.
- **Codec**: H.264 plays everywhere. **H.265** gives about half the file size at the same quality; it plays on recent Macs, iPhones and in VLC, but Windows may need the HEVC extension and some PowerPoint versions cannot play it. Check before a talk.
- Transparent backgrounds work in Keynote, Final Cut, Premiere and DaVinci Resolve. Check your presentation program before relying on it.
- **Arrows and text: as separate transparent movies** writes the movie with the 3D picture only, plus `name_arrows.mov` (arrows, text and shapes) and `name_labels.mov` (legend, scale bar, captions, title, slice number): transparent ProRes 4444 of the same length, listed in `name_layers.json`. Lay them over the movie in a video editor, or use **File ▸ Merge layer movies** (or **Merge layers...**) to put them back together into `name_merged.mp4` with the layers you tick, without drawing anything again. Right-click an arrow ▸ **Separate layer movie** puts it on the other layer.
- **Frame rate** 60 frames/s gives smoother motion (files about 1.6 times larger, rendering twice as long). **Motion blur** blurs fast-moving detail a little, as a camera would (never across a cut); it renders 4 pictures per frame, so it is used for the movie only.

**A methods paragraph comes with every movie.** Next to `name.mp4` TomoReveal writes `name_methods.txt`, a paragraph for the methods section of a paper, and `name_settings.json`, every setting of the project with the TomoReveal version and the input files (name, size and a checksum). For the demo:

> Movies were made with TomoReveal 3.15.0. The tomogram (256 × 320 × 48 voxels, 10.0 Å per voxel) was shown as a single opaque slice moving through the volume. Surfaces were made from demo_labels.mrc by marching cubes, with 15 Taubin smoothing steps. Movies were rendered at 1920 × 1080 pixels and 30 frames per second and encoded as H.264 (MP4).

Every value comes from your project. A value TomoReveal doesn't know (a voxel size that was never set, for example) is left as a blank `____` for you to fill in, never guessed; structures with their own smoothing are named, and flat membranes get their thickness. Read it before you use it.

![The Make movie step: what the movie is for, the check list and the estimate](docs/images/08-make.png)

Click **Make movie**. The movie is exactly what the timeline shows. If you have just changed smoothing, a threshold, a card's text or a camera path, it first waits until they are ready, then starts by itself. Parts that can't be drawn are listed first, with the reason, and you can stop there. A wavy bar shows the progress and the time that remains, with **Cancel** beside it. When the movie is complete, the picture area shows **Your movie is saved** with **Play movie** (opens it in your video player) and **Show folder**; the real sizes appear next to the estimates. If the old movie is still open in a video player, the new one is saved next to it as `name (new).mp4`.

Save the movies in a folder that is not your data folder.

![The finished movie](docs/images/09-movie-saved.png)

### Blender

**File ▸ Send to Blender...** writes a folder with the whole movie as a Blender scene: the surfaces with their colours, the tomogram slice, the reveal and the camera, moving frame by frame as they do here, at their true size (1 Blender unit is 100 nm). It opens Blender when it is on the computer; otherwise open `open_in_blender.py` in Blender's **Scripting** tab and press **Run**. Text, the legend, the scale bar, cards, cuts, fills and moving objects are not taken along (the folder's `READ_ME.txt` says what your movie leaves behind).

In Blender's 3D view press **N** and choose the **TomoReveal** tab. Its buttons send your work back: **Render the movie and send it**, **Send the camera** (its flight becomes a part here) and **Send the selected objects** (they become models here, at the same place and size). TomoReveal offers to add what you sent while its window is open; **File ▸ Bring back from Blender...** adds it by hand, and also takes any movie or numbered PNG pictures made in Blender.

This was made without Blender at hand and has not been tried in Blender itself yet.

## Save your work

- **File > Save** (Ctrl+S) saves a project file (`.tomoreveal`). It records where your data files are, which tomogram and segmentations are switched on, and every setting of the movie. It does not copy the data. **File > Open project** (or dropping the project file on the window) brings everything back. The window title shows the project's name, with a * when there are unsaved changes; opening another project, starting over or quitting asks whether to save first. **File > Revert to saved** takes back every change since the last save, and **File > Go back to the version before...** opens the project as it was before it was last saved.
- If you move the data and the project together, the project still finds the files. If a file is missing or has changed, one dialog lists them: **Locate...**, **Skip**, **Remove from project**, or **Use it anyway**. Skipped files are left out but stay in the project; they and their structures and close-ups come back when the file is there again. A file you remove from the project is not asked for again once you save.
- **If TomoReveal crashes**: your tomograms, sessions and segmentation files are only ever read, so a crash cannot damage them. Your settings are autosaved a few seconds after each change and just before a movie starts; when you start TomoReveal again, it offers to **Restore** your work. Restored work counts as not saved until you save it.
- **If a movie is interrupted** (a crash, a power cut, an error), start TomoReveal if needed, restore or open your project, and press **Make movie** with the same name: it offers to **continue** the movie from where it stopped (in whole steps of 300 frames), as long as the settings, the data and the program are the same. A movie is renamed to its final name only when it is complete, so a half-written file never looks like a finished movie.
- **Make again only what changed** (off at first): tick **Edit ▸ Preferences ▸ Making movies ▸ Reuse unchanged parts of a movie**. TomoReveal then keeps each part of a movie as a finished piece, and after you change something it makes only the changed parts again (and the transitions next to them), then joins the pieces without encoding them again. The Make movie page says which parts are reused, and at the end how many frames were made and how many reused. A piece is reused only when everything that changes its pictures is the same: its parts' settings, the movie's look, the size, frame rate and format, the data, and the versions of TomoReveal, VTK and FFmpeg. **Pieces kept** sets the disk space (20 GB unless you change it; the pieces used longest ago go first) and **Folder** where they are kept; **File ▸ Remove kept movie pieces...** removes them all (your movies are not touched). With this on, a stopped movie also goes on from its finished pieces.
- **Help > Show log folder** opens the folder with error logs, useful when reporting a problem.

## Dark mode

The button at the top right switches between a light and a dark window. **View ▸ Theme** also has **System** (follow the desktop). TomoReveal remembers the choice. Light and Dark also set the title bar and the program's own dialogs (with Qt 6.8 or later). The theme changes only the window; the background of the movie is set in the Look step. **View ▸ Less motion** makes every movement in the window instant (the switches, the view glides, the progress wave and the loading shape).

![The dark window](docs/images/10-dark.png)

## Supported files

| Type | Files | Notes |
|---|---|---|
| Tomogram | `.mrc` `.rec` `.map` `.mrcs` `.st` `.tif` `.tiff` | |
| Dragonfly session | `.ORSSession` | Multi-ROIs, ROIs and the saved images |
| Label volume | `.mrc` `.tif` with whole numbers | One number for each structure. Put a `.json` file with the same name next to it to give names and colours: `{"1": {"name": "membrane", "color": "#d7566e"}}` |
| easymode or Ais output | `name__feature.mrc` | One file for each structure. Scores as int8 (0 to 127), uint16 (0 to 255) or float32 (0 to 1). |
| Video clip | `.mp4` `.mov` `.m4v` `.avi` `.mkv` `.webm` `.mpg` | Movie step ▸ **+ Add part ▸ Video clip…**: a part of the movie that plays the file. |
| Model | `.pdb` `.cif` `.mmcif` (atomic models), `.map` `.mrc` `.ccp4` `.map.gz` (density maps), `.glb` `.obj` `.stl` `.ply` `.vtk` (meshes) | Movie step ▸ **+ Add model…**. Coordinates in Å; placed on the tomogram's grid with its voxel size. |

The tomogram and the segmentation must show the same volume, and so must several segmentations that are switched on together. Score files (easymode, Ais) at a different binning of the same volume are resampled; a label file must have the tomogram's own size, else it is listed in grey. For Dragonfly sessions, see [The tomogram and the segmentations](#the-tomogram-and-the-segmentations).

These files are not supported: Dragonfly `.ORSObject` files, Amira `.am`, IMOD `.mod`, and particle coordinate files such as `.star` (models are placed one at a time).

## Update an installation

In a terminal in the TomoReveal folder, run:

~~~text
git pull
conda env update -n tomoreveal -f environment.yml --prune
conda activate tomoreveal
python -m pip install --no-deps -e .
~~~

Without Git, download and unpack the new ZIP archive, and run the last three commands in that folder.

If you used an installer script, run the installer script of the new version again.

On Linux, `--prune` removes the software renderer. Run the command in [Linux: add software rendering](#linux-add-software-rendering) again after an update.

## Troubleshooting

### conda is not recognised

A terminal that was open before Conda was installed does not know about it: start a new one. On Windows, the Miniforge Prompt or Anaconda Prompt always works. On Linux or macOS, this command sets up your shell; start a new terminal after it:

~~~text
conda init
~~~

### The environment already exists

You installed it before. Bring it up to date:

~~~text
conda env update -n tomoreveal -f environment.yml --prune
conda activate tomoreveal
python -m pip install --no-deps -e .
~~~

### tomoreveal is not recognised

The environment is probably not active. From the TomoReveal folder:

~~~text
conda activate tomoreveal
python -m pip install --no-deps -e .
python -m tomoreveal
~~~

### The window is slow

**Help ▸ Performance** shows whether your graphics card draws the pictures, the memory used, the graphics card's load, and where the time of one movie frame goes (`tomoreveal --diagnose` prints the same). For very large data, use **Size: half** in the Data step and **Detail: half** for large structures. If the picture lags behind the mouse, choose **Classic look** under **Edit ▸ Preferences ▸ While moving**. With an NVIDIA card, installing CuPy (see [Install](#optional-picture-effects-on-an-nvidia-card-linux)) makes the full pictures much faster. If drawing with the graphics card fails, TomoReveal tries it once more, and asks before it switches to software drawing for the session.

If TomoReveal says that your NVIDIA graphics card can't be used until you restart the computer, its driver was updated while the computer was running (Ubuntu installs such updates by itself). Restart the computer. Until then, the pictures are drawn by the graphics built into the processor, or by software rendering, which is slower.

### The preview is black, or the application reports a graphics problem

On Linux, the application then changes to software rendering, which is slower but does not use the graphics driver. This needs the package from [Linux: add software rendering](#linux-add-software-rendering). To start with software rendering, run:

~~~text
tomoreveal --headless
~~~

On Windows and macOS, update the graphics driver or the operating system.

### The structure names are not the ones in Dragonfly

Check which segmentation is switched on in the Data step: a session can hold several, for example training data and the final result. To see exactly what TomoReveal reads from a session, run:

~~~text
tomoreveal inspect session.ORSSession
~~~

It prints each image and segmentation in the session, the stored names, colours and visible flags, and which stored property each was read from. Compare it with Dragonfly's Data Properties panel. Give a folder instead of a file to inspect every session in it, and add `--json` for output that other programs can read.

### A segmentation is greyed out, or "grid mismatch"

The tomogram and the segmentation do not show the same volume. Make sure that you selected the tomogram that the segmentation was made from. For a Dragonfly session, load the session without a tomogram file to use Dragonfly's copy of the image.

### A Dragonfly session cannot be read

The `.ORSSession` format is not documented. The reader was made from sessions that Dragonfly 2022.2 saved. For each multi-ROI, the reader compares its result with the voxel count that Dragonfly saved, and stops if they are different. If your session cannot be read, export the multi-ROI from Dragonfly as a TIFF stack and load it as a label volume.

### Linux shows a Qt platform-plugin error

The window needs a desktop. It cannot open over an SSH connection that has no display. To make movies on such a computer, see [Use without the window](#use-without-the-window).

## Use without the window

**The movie of a saved project.** `tomoreveal render` makes exactly the movie that **Make movie** makes in the window (parts, look, labels, arrows, models, clips), with the settings and methods files beside it, without opening the window:

~~~text
tomoreveal render cell_A.tomoreveal
tomoreveal render cell_A.tomoreveal --quality hd --parts 2-4 -o ~/movies/
tomoreveal render talk.tomoreveal short.tomoreveal -o ~/movies/
~~~

- It uses the name, folder and size saved in the project's Make movie step; `-o` gives another file or folder (a folder with several projects, made one after the other), `--quality saved|draft|hd|4k` another size, `--format` other file kinds.
- `--parts 2-4` (or `1,3`) makes only those parts, numbered as on the timeline. `--reuse` reuses unchanged parts of earlier movies, as **Preferences ▸ Reuse unchanged parts of a movie** does. `--frames-dir` also saves every frame as a PNG picture.
- Data files that have moved are found next to the project, as in the window, and in the folders given with `--data-folder` (same name and contents). Otherwise it stops and says which file it can't find.
- It prints what it does: the project, the data, the surfaces, parts left out and why, the progress, and where the files went. Without a screen (over ssh, for example) it draws on the graphics card when the card can draw without a window, else on the processor; `--headless` always uses the processor.

The functions of the older command `tomoreveal movie` (a movie from files and options, without a project) are also available, for example on a computer without a display:

~~~text
tomoreveal list    session.ORSSession
tomoreveal inspect session.ORSSession
tomoreveal movie   tomogram.mrc --session session.ORSSession --view oblique,top --focus "vesicles" -o movie.mp4
tomoreveal movie   tomogram.mrc --features tomogram__membrane.mrc --threshold 0.5 --clip 0,400,0,600,10,50
tomoreveal movie   tomogram.mrc --session session.ORSSession --format mp4,mov-transparent --file-size smaller --scale-bar
tomoreveal extract session.ORSSession --masks -o segmentation_out
tomoreveal --help
~~~

On a Linux computer without a display, add `--headless` to the `movie` command. `--format` takes `mp4`, `mov`, `mov-transparent` and `mov-prores`; `--codec h265` and `--file-size larger|balanced|smaller` set the file size (`--crf` overrides it); `--scale-bar` adds a scale bar (`auto` or a length in nm) and `--voxel-nm` sets the voxel size when the file's header is wrong. `--frames-dir` also saves every frame as a PNG picture. Parts that can't be drawn are left out with a note that says why.

`tomoreveal extract` writes the selected Dragonfly segmentation as `labels.mrc` with the names and colours in `classes.json`.

`tomoreveal inspect` prints what TomoReveal reads from a session; see [The structure names are not the ones in Dragonfly](#the-structure-names-are-not-the-ones-in-dragonfly).

`tomoreveal app` shows the controls in a web browser tab on this computer in place of the window. This older interface does not have the clip bars, the Slices view, the tomogram controls, dark mode, or the features added in 3.4 (projects, overlays, cards, lighting, close-up animations, camera paths, file formats).

## Scope and data safety

- Use this application to make movies of tomograms with segmentations. It does not make or edit segmentations.
- The application does not write to your tomograms, sessions or segmentation files.
- The application does not connect to the internet. The installation downloads the libraries one time.
- The screenshots in this document show made-up demo data.
- The surfaces in the movie are smoothed for display. Do not use the movie for measurements.

## Developer use

The source code is in the `tomoreveal` folder:

| File | Contents |
|---|---|
| `dragonfly.py` | Reader for `.ORSSession` files |
| `volumes.py` | Reading volumes, recognising file types, surfaces |
| `matching.py` | Lining up a tomogram file with Dragonfly's copy |
| `storyboard.py` | Camera, clip box, and the frame-by-frame plan |
| `parts.py` | The parts of the movie: making them, close-up targets, older settings, names |
| `render.py` | Drawing one frame and writing the movie |
| `studio.py` | Program state that the window and the commands share |
| `gui.py` | The desktop window |
| `gui_shell.py`, `gui_inspector.py` | The frame of the window: app bar, rail of six steps, left panel, the settings on the right |
| `gui_widgets.py` | The preview widget, the worker thread and other small widgets of the window |
| `gui_data.py` | The Data step |
| `gui_explore.py`, `explore.py` | The Slices view and its slice drawing |
| `gui_gallery.py`, `gui_presets.py`, `gui_preflight.py` | The Add a part menu, picture tiles (looks, what the movie is for); the check list before the movie |
| `gui_guide.py` | Messages, the click banner, coach cards, the empty start, the rail's ticks |
| `gui_tokens.py`, `gui_theme.py`, `gui_icons.py`, `gui_motion.py` | The design's colours and sizes; light and dark themes and the style sheet; drawn icons; switches, progress and motion |
| `gui_timeline.py` | The timeline under the preview |
| `gui_movie.py` | Editing the movie (add, delete, split, undo) and the outline of the Movie step |
| `project.py`, `gui_project.py` | Project files, finding moved data, autosave, crash log; the File menu |
| `encode.py`, `estimate.py`, `gui_export.py` | Writing movies through FFmpeg in chunks (several formats at once), file size estimates |
| `overlays.py`, `gui_overlays.py` | Legend, slice number, scale bar, title and caption; dragging them in the preview |
| `cards.py`, `gui_cards.py` | Title and end cards |
| `look.py`, `gui_look.py` | Lighting, shadows, anti-aliasing, vignette, surface styles |
| `looks_table.py`, `colour_families.py` | What each look sets and the lists of choices; watercolour colours and colour families |
| `paths.py`, `gui_paths.py` | Camera paths along structures and through points |
| `names.py`, `help_texts.py` | Short file names; every tooltip |
| `cli.py`, `webapp.py`, `demo.py` | Commands, browser interface, demo data |

To run the tests:

~~~text
conda activate tomoreveal
python -m pytest
~~~

The tests use made-up data, including small made-up Dragonfly sessions. To also test real sessions, set `TOMOREVEAL_TEST_DATA` to a folder that contains them (outside the repository); those tests are skipped otherwise. The tests that draw are skipped on a computer where no renderer can start.

## License

TomoReveal is released under the [MIT License](LICENSE).
