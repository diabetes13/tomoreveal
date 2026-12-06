# Answers to the Phase 0 questions (PLAN-3.7, section 0.3)

Given by the user on 2026-12-06, in their own words where it matters. "Default" means the plan's default was taken.
Where an answer changes the plan, the phase it touches is named.

## Requests

1. **(R3) What moves in a reveal.** The **clip box walls closing or opening**, revealing what is inside, not the
   segmentation appearing slice by slice. Main feature: along all three axes (X, Y, Z). Advanced feature: at any angle.
   → Phase 10.
2. **(R5) Roll.** Both: a continuous turn (**Spin**) and tilting the picture around the viewing direction (**Bank**).
   → Phase 9.
3. **(R8) Camera path points.** The paths themselves are fine; adding points and making a custom path is not user
   friendly. The user's guess: adding a point has to work out a depth (Z height) in 3D. Wanted: **draw or place the
   points on a plane (for example one slice) first; once the path is drawn, change the camera height, angle and tilt.**
   Check all of: adding in the right place, dragging, depth (points too far or too near), selecting, deleting, timing,
   and the path's shape. → Phase 9 (9.3 grows: "draw on a slice, then lift" becomes the main way to make a path).
4. **(R4) Flying.** Default: a flight path now; keyboard flying later, in an advanced version (Stretch after 4.7).
5. **(R9) What a lock covers.** Both: a whole part and single items. → Phase 6.
6. **(R11) Zoomed-out slice, cropped.** "Like how I have a zoomed-in version of an object": a **close-up of a region of
   the tomogram slice**, to show a feature in the tomogram by zooming into it. This is closest to (b), a zoomed-in view,
   but as its own close-up part rather than a picture-in-picture inset. Confirm with a mock-up before building.
   → the phase that holds R11.
7. **(R20) Shown and then removed.** All four (pop, shadows jumping, outlines flashing, legend jumping), in every case
   (eye per part, close-up hiding others). Default. → Phase 1.
8. **(R24) Shadows spreading.** Test all three (soft shadows in creases, shadows on the slice, shadows between
   structures): **all three have happened** to the user. → Phase 1.
9. **(R25) Export and import.** The user means a **clip**: make a part of the movie in one session, save it, and bring it
   into **another session as a clip** (a finished piece of video on the timeline), not as editable settings. So the
   "finished movie as a video clip on the timeline" is the **main** feature of Phase 15, not a Stretch. Re-editable parts
   for the same tomogram may stay as a smaller extra; ask before building them.
10. **(R7) Models.** Open only model files the user already has; no download by ID. The user will find an example file
    later. Particle lists and the hand test: not now. → Phase 14 (files only).
11. **(R2) Object turns.** **In place** first. The user also likes **lift out of the tomogram and turn beside it**
    (keep it in the plan, after in place). **New: the user chooses the axis of rotation.** → Phase 11.

## The window

12. **(R36) While dragging.** Default: plain look without outlines; full picture 150 ms after the drag stops; both
    changeable in Preferences. → Phase 4.
13. **Slow actions.** Default: measure all of them on the demo data. → Phase 4.
14. **Computers.** Linux only (no Windows, no Mac). Measured by Claude Code on the user's computer, 2026-12-06:
    - AMD Ryzen 9 9900X (12 cores, 24 threads), 60 GB RAM, NVIDIA RTX 4070 SUPER + the processor's own graphics.
    - `tomoreveal --diagnose` (3.7.1): the NVIDIA card could not be used because its driver had been updated without a
      restart (`nvidia-smi`: driver/library version mismatch, 595.99 running, 595.112 installed). TomoReveal said so
      itself. Graphics numbers must be measured again after a restart.
    - Opening a session (reading + surfaces, no drawing, empty surface cache), 3.7.1:

      | Session | File | Grid | Structures | Time | Peak memory |
      |---|---|---|---|---|---|
      | sele7_segmentation | 1.8 GB | 250 × 720 × 512 | 7 | 10.0 s | 2.5 GB |
      | fili_5_seg | 1.6 GB | 250 × 720 × 511 | 6 | 8.7 s | 2.1 GB |
      | montage_tomo | 1.0 GB | 68 × 1166 × 708 | 10 | 4.5 s | 1.1 GB |

## Testing, releases and rendering

15. **Automatic tests on GitHub.** That is a GitHub Action: **no**. Claude Code runs every test on the user's computer,
    and also **tries the app through its real window** (clicking through the steps), because a code-only check can only
    go so far. No CI in Phase 0. Windows and macOS: none to try.
16. **(R40, R42) NVIDIA speed-up and live 3D view.** Decide after Phase 4 (default). **2026-12-07: "Yes, plan them"** → `docs/dev/plan-gpu-live-3d.md` (measure on the card after the restart first; a gate for each part).
17. **(R28) Spartan.** Not needed: the user does not want movies made on Spartan. Phase 17 keeps the command line work
    but drops the cluster part unless the user asks again.
18. **Releases.** Six releases, in the order given (default).
19. **(R31) Web page or model file.** Not now; **ask the user again** before Phase 18. Until then the plan's default
    (a GLB file) stands.
