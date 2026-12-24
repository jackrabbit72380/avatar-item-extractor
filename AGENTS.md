# Project rules

These rules apply to every build and every change in this repository.

## One version on GitHub

- The repository has exactly one carrier file: `Extract UNSC Marine Armor Avatar-vNNN.bat`, the newest build. Never keep an old carrier beside it, in the working folder or in git.
- After every build, do this without being asked: delete the old carrier, pack the new one, update the README references, commit, and push. Both branches (`main` and `freebuff/c463833bbbbca614ba4f5908-resume`) end on the same newest commit.
- Push from this sandbox with `tools/push-with-gh.sh <branch>`; a plain `git push` fails because `/usr/bin/gh` does not exist. Check `git ls-remote origin` and the GitHub `main` file list after the push: one `.bat` file, the newest one.
- Old builds stay in git history only; do not restore them as files.

## In-game shaded previews

- Every build reply shows pictures of the model with its own base maps on it and a light on it, the way the game draws it: Blender Cycles renders of the built `.blend` from the build folder, with `tools/render_figure.py` for the whole figure and `tools/render_pose.py` for close-ups:
  `blender -b --factory-startup --python tools/render_figure.py -- "<build>/extracted for blender users/UNSC Marine Armor - halo.blend" <out dir> [shoulder] [elbow]`
  `blender -b --factory-startup --python tools/render_pose.py -- "<build>/extracted for blender users/UNSC Marine Armor - halo.blend" <out dir> 0 0 [chest|legs|hands|shoulders|...]`
  The camera at 90 degrees is the front of the model; 0 degrees is its side.
- Do not use untextured, flat-grey or flat per-face colour renders as the build preview. `tools/render_halo_shaded.py` draws flat per-face colour with no soft shading and reads unshaded; do not use it for build previews.
- Look at every picture before showing it. Put each picture on its own line with a blank line before and after, and keep the files small enough to open.
- The previews kept in `docs/shots/` for the newest build are these shaded renders.

## UVW check

- Every build runs `python3 tools/test_uvw.py "<item> superhigh.jms"` before it is packed, and `tools/release-check.py` runs it with the rest of the gate.
- It must pass: every texture coordinate has w = 0 and finite u, v; every corner lies on the sheet (0..1); no face sits on the atlas corner (0,0); no zero-area UV triangles on the base map or the first-person arms (the avatar's face sheet keeps its 506); the chest panel, the V tee and the lower fan keep their measured texels.
- Report the UVW numbers in the build reply.

## Locked fixes

- `tools/locked-facts.json` holds the facts that were true on the build that fixed each fault, with the version that fixed it: the first-person arm bending only at its joints with each glove finger on its own chain (v380), the base maps (v371), the chest front on the container's own plate and inset paint with the 32 sternum-panel triangles upright on the sheet's own shield patch - 16 shield triangles on the grey window with its flat dark bottom line (v375, v377) and 16 fan triangles on the bezel's round bottom rivet column (v377), the body's counts and zero-area UVW bars (v371), the frozen body mesh (v378), the model's own shape kept - torso and helmet depth and width, no squish (v385; torso width re-locked in v386 at 16.222, the chest plate's own edge, the shoulder pads no longer riding spine1), the back at most 4.7 units behind the spine1 axis with the whole model set 1.709 units forward, rigidly, so the back stands 4.594 behind it (v385; v378's and v381's squishes of the back plate and the helmet's rear are undone), the pinned collision model (v382, every box with the model 1.709 units forward since v385, the shoulder pads' boxes back on the arms since v386, re-locked in v387 as the sleeve's mouth ring slid 5.1 up, 1.2 outboard, was 5.2 and 0.55), the shoulder socket at 80/60 at most 1.5 units wide (v382), the sleeve seam at 90/90 (v374), the posed arm bending 60 degrees at the elbow about the hinge its upper arm carries with no tear or seam split (v383), the shoulder pads riding their own arm whole at the item's own place: every pad corner on its side's upper arm bone at weight 1.0 and none on another bone, turning with the arm about Halo's shoulder joint (v386, bar 0 corners off; v384 and v385 held every pad corner on the chest bone bip01 spine1, 2.4 units higher, where the user saw squished shoulders and arms not connected to the body), and the sleeve's mouth ring standing at the shoulder corner, not beside the collar: its top corner - the highest arm vertex that shares its weight with spine1 - at least 6.75 units outboard of the midline on each side at rest (v387, bar 6.75; v386 read 6.30 beside the collar and fails, v387 reads 6.96 - every other bar passed on v386, where the held rim drew a flat black wing from the collar to the pad at 80/60). The body digest was re-locked in v387 for the ring's slide (chest, left arm, right arm and waist entries as printed by --write).
- Every build runs `python3 tools/test_locked.py "<build folder>"`, `python3 tools/test_arm_seam.py "<blend>"`, `python3 tools/test_shoulder_socket.py "<blend>"`, `python3 tools/test_arm_bend.py "<blend>"` and `python3 tools/test_pad_stays.py "<model superhigh.jms>"` and `python3 tools/test_ring_outboard.py "<build folder>"`; `tools/release-check.py` runs them all. A build that moves a locked fact fails the gate and is not packed.
- Never edit a value in `tools/locked-facts.json` by hand, lower a bar, or re-lock to make a build pass. When a fix deliberately changes the model, re-lock with `python3 tools/test_locked.py "<build folder>" --write`, read the change it reports, and say in the README section for that build what moved and why.
- A new fix adds its fact to the lock in the same build: measure it on the passing build, name the version that fixed it, and add a check that fails on the build before the fix (for the seam, v373 reads +0.666 and v374 reads -0.298).
- The body digest skips one box (x 3..6.5, y -9..-2.5, z 25..31) and nothing else: the right-thigh plug pass does not repeat point for point between runs (v372 and v372b differ in 48 vertex lines there only), and the count of skipped lines is locked too.
- Do not weaken `tools/test_locked.py` or `tools/test_arm_seam.py`: they are the lock.
