# Project rules

These rules apply to every build and every change in this repository.

## One version on GitHub

- The repository has exactly one carrier file: `Extract UNSC Marine Armor Avatar-vNNN.bat`, the newest build. Never keep an old carrier beside it, in the working folder or in git.
- After every build, do this without being asked: delete the old carrier, pack the new one, update the README references, commit, and push. Both branches (`main` and `freebuff/c463833bbbbca614ba4f5908-resume`) end on the same newest commit.
- Push from this sandbox with `tools/push-with-gh.sh <branch>`; a plain `git push` fails because `/usr/bin/gh` does not exist. Check `git ls-remote origin` and the GitHub `main` file list after the push: one `.bat` file, the newest one.
- Old builds stay in git history only; do not restore them as files.

## In-game shaded previews

- Every build reply shows pictures drawn the way the game draws the model: `python3 tools/render_halo_shaded.py "<item> superhigh.jms" "<textures folder>" <out dir> [zoom] [focus x y z]`. It samples each material's own base map through the model's UVs and lights it, with no Blender and no GPU. The light comes from above and to one side, not from the camera: every plate must show its lit and shaded faces.
- Do not use untextured, flat-grey or studio-lit renders as the build preview.
- Look at every picture before showing it. Put each picture on its own line with a blank line before and after, and keep the files small enough to open.
- The previews kept in `docs/shots/` for the newest build are these shaded renders.

## UVW check

- Every build runs `python3 tools/test_uvw.py "<item> superhigh.jms"` before it is packed, and `tools/release-check.py` runs it with the rest of the gate.
- It must pass: every texture coordinate has w = 0 and finite u, v; every corner lies on the sheet (0..1); no face sits on the atlas corner (0,0); no zero-area UV triangles on the base map or the first-person arms (the avatar's face sheet keeps its 506); the chest panel, the V tee and the lower fan keep their measured texels.
- Report the UVW numbers in the build reply.
