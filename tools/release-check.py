"""Run every check that has to pass before a build becomes a release.

Usage:
    python3 tools/release-check.py "<build folder>"

A build folder is what src/rig_items.py writes: it holds
`extracted for hek users/xbox/data/<item>/models/<item> superhigh.jms` and
`extracted for blender users/<item> - halo.blend`. Pass its root.

Why this exists. Everything that matters about a model has, at some point,
been true of a build that shipped broken: v264 shipped with a pass that changed
nothing, v266 shipped with the shoulder collar 6.75 units from the joint, and
v268 shipped with a collar check that could not fail for that. In each case
some check passed. The checks themselves were not enough - what was missing was
running all of them on the build that was about to be packed. This runs the
ones that answer the skin, the UVW, the collision, the legs and the shoulders,
and exits non-zero if any fails:

    tools/test_halo_skin.py        the compiled .jms, deformation and weights
    tools/test_fp_arm_fit.py       the first-person arm's weights and pose:
                                   rigid between its joints, every glove finger
                                   on its own bone, a grip and elbow+wrist pose
                                   that does not tear (v380)
    tools/test_uvw.py              the compiled .jms texture coordinates stay on
                                   the sheet and the chest keeps its texels
    tools/test_collision_model.py  every body part has a box, and the file is
                                   the one pinned in tools/fixtures
    tools/test_shoulder_gap.py     background seen through the shoulder, by pixel
    tools/test_shoulder_clearance.py  the arm-to-chest distance, by units
    tools/test_arm_seam.py         the sleeve's inboard rim against the chest's
                                   shoulder edge at 90 degrees of shoulder, by
                                   units (v374 lock: at least 0.20 inside it)
    tools/test_shoulder_socket.py  the front-view gap between the chest's
                                   shoulder edge and the raised arm at 80/60,
                                   by units (v382 lock: at most 1.5 wide)
    tools/test_ring_outboard.py    the sleeve's mouth top corner stands at the
                                   shoulder corner, not beside the collar, at
                                   rest (v387 lock: at least 6.75 outboard)
    tools/test_pad_place.py        each shoulder pad's middle at 80/60 against
                                   the item's own arms-out pad middle, by units
                                   (v388 lock: at most 1.2 from it; v387 5.97)
    tools/test_arm_bend.py         the posed arm bends 60 degrees at the elbow
                                   about the hinge its upper arm carries and the
                                   sleeve stays whole (v383 lock: bends 68 from
                                   8, worst edge x2.5 outside the armpit cloth;
                                   since v389 the armpit cloth has its own bar
                                   x6.0, the armpit-bend lock)
    tools/test_armpit_close.py     no see-through hole in the torso under the
                                   arm at 80/60: the side-view cells that were
                                   covered at rest and show background at 80/60
                                   (v388 12.25 square units on the left; v389
                                   lock: at most 3.0, the armpit-close lock)
    tools/test_pad_stays.py        the shoulder pads ride the chest bone
                                   bip01 spine1 whole and do not travel when the
                                   arm is raised (v384 lock: bar 0.5 units)
    tools/test_legs.py --fine     the legs are closed at every half unit, and
                                  their shape is pinned
    tools/test_locked.py           the facts in tools/locked-facts.json that were
                                  true on the build that fixed each fault, set
                                  against this build - one moved fact blocks it
    tools/test_export_identity.py every point stands where the avatar's own
                                  arms-down export draws it

The legs step runs `--fine`, not the pinned one-unit grid: v287 shipped a
see-through window in the right thigh that the unit grid stepped over, so the
grid that decides whether a build ships is now the half-unit sweep.

The renderers are not run here: they make pictures, and a picture is judged by
a person.

The mirror check that used to be the last step is gone from the gate on
purpose. The armour was once expected to match its own mirror image, but the
look authority - the site's arms-down export - is asymmetric by the artist's
hand (28.7 mm at the 95th percentile, 191 mm at worst), and v333 ships that
export's own points. A build that passed the mirror check would sit up to
191 mm away from the picture the user compares against, so the gate now
measures distance to the export itself, which is stricter than symmetry and
is the thing that was actually asked for. tools/test_mirror.py still runs by
hand.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def find(build, ending, folder=None):
    """The first file under the build folder whose name ends this way.

    With ``folder``, a file in a directory of that name wins over one found
    earlier, unless that directory sits inside fp/: since v358 the build
    carries the character model under <item>\\models\\ and the first-person
    arms under <item>\\fp\\models\\, and both files end in superhigh.jms. The
    arms file has no body parts for the boxes to be measured against, so the
    body's own models\\ folder is named, not left to chance.
    """
    fallback = None
    for root, _dirs, files in os.walk(build):
        inside = os.path.normpath(os.path.relpath(root, build)).split(os.sep)
        for name in files:
            if not name.endswith(ending):
                continue
            path = os.path.join(root, name)
            if (folder and inside[-1] == folder
                    and "fp" not in inside[:-1]):
                return path
            if fallback is None:
                fallback = path
    return fallback


def main(argv):
    if len(argv) != 1:
        sys.stderr.write(__doc__)
        return 2
    build = os.path.abspath(argv[0])
    if not os.path.isdir(build):
        sys.stderr.write("no build folder at %r\n" % build)
        return 2
    # The character model, not whichever .jms the folder walk meets first: a
    # build also carries the first-person arms under fp/models, and that file
    # has no body parts for the boxes or the suit's weights to be measured
    # against. Walk order is not stable, so the item's own models folder is
    # named (and fp/models is skipped by find()).
    jms = find(build, "superhigh.jms", folder="models")
    arms = find(build, "fp arms superhigh.jms")
    blend = find(build, "halo.blend")
    if jms is None:
        sys.stderr.write("no superhigh.jms under %r - nothing was built\n" % build)
        return 2
    if blend is None:
        sys.stderr.write("no halo.blend under %r - the shoulder checks cannot run\n"
                         % build)
        return 2
    steps = [("the compiled .jms", [sys.executable,
                                    os.path.join(HERE, "test_halo_skin.py"), jms]),
             ("the UVW", [sys.executable,
                          os.path.join(HERE, "test_uvw.py"), jms]
              + ([arms] if arms else [])),
             ("the collision model", [sys.executable,
                                      os.path.join(HERE, "test_collision_model.py"),
                                      build])]
    steps.append(("the shoulder by pixel", [sys.executable,
                                            os.path.join(HERE, "test_shoulder_gap.py"),
                                            blend]))
    # The pose the fault was seen in: the arm straight out (90 of shoulder, 90
    # of elbow), where the sleeve's mouth must stand inside the chest's
    # shoulder edge. v373 read +0.666 units of open gap on each side and every
    # other check passed; v374 reads -0.298. The bar is in tools/locked-facts.json.
    # The first-person arms: v379's weights ran the upper arm/forearm blend to
    # the wrist, put the whole glove on the wrong bones and left the index,
    # ring and pinky bones driving nothing; this reads weights and pose from
    # the arms' own .jms. The bars are in tools/test_fp_arm_fit.py.
    if arms:
        steps.append(("the first-person arm",
                      [sys.executable, os.path.join(HERE, "test_fp_arm_fit.py"),
                       arms]))
    steps.append(("the arm seam at 90 degrees",
                  [sys.executable, os.path.join(HERE, "test_arm_seam.py"),
                   blend]))
    # The pose the fault was seen in this time: the front view at 80/60, where
    # v381 left a 3.80-unit wedge of background between the chest's shoulder
    # edge and the raised arm in rows z 54.0..55.9 (v382 reads 0.30). The bar is
    # in tools/locked-facts.json.
    steps.append(("the shoulder socket at 80/60",
                  [sys.executable, os.path.join(HERE, "test_shoulder_socket.py"),
                   blend]))
    # Where the pads stand at 80/60: v387 swung them out with the arm to
    # y 14.3, 6.0 units outboard of the item's own arms-out pad middle, with
    # the sleeve drawn out under them as a flat wing; v388 slides the plate
    # rigidly to the shoulder corner and reads 0.77. The bar is in
    # tools/locked-facts.json.
    steps.append(("the pad place at 80/60",
                  [sys.executable, os.path.join(HERE, "test_pad_place.py"),
                   blend]))
    # Where the sleeve's mouth stands when the arm is down: v386 put its top
    # corner at y 6.30, beside the collar, and the held rim drew a flat black
    # wing from the collar to the pad at 80/60; v387 puts it at 6.96, at the
    # shoulder corner. The bar is in tools/locked-facts.json.
    steps.append(("the sleeve mouth outboard at rest",
                  [sys.executable, os.path.join(HERE, "test_ring_outboard.py"),
                   build]))
    # The pose the preview draws, and the arm inside it: the elbow bends 60
    # degrees about the hinge the upper arm carries (the lateral-axis turn it
    # replaces ran along the forearm and twisted the sleeve at the elbow ring).
    # The bar is in tools/locked-facts.json.
    steps.append(("the posed arm bend at 80/60",
                  [sys.executable, os.path.join(HERE, "test_arm_bend.py"),
                   blend]))
    # The hole the user saw in the side view at 80/60: v388's chest armhole
    # ring stood open with 12.25 square units of background showing through
    # the torso under the shoulder; v389 holds the sleeve's inboard wall on the
    # chest and closes it. The bar is in tools/locked-facts.json.
    steps.append(("the armpit closes at 80/60",
                  [sys.executable, os.path.join(HERE, "test_armpit_close.py"),
                   blend]))
    # The pads stay on the shoulder: every pad corner on the chest bone whole,
    # and none of it travels when the arm is raised (v383 carried the pads on
    # the upper arm and they swung up beside the neck). Bar in locked-facts.
    steps.append(("the shoulder pads at 80/60",
                  [sys.executable, os.path.join(HERE, "test_pad_stays.py"),
                   jms]))
    # --fine, not the pinned one-unit grid: the defect v288 had to fix was a
    # window the unit grid stepped over, so the gate that decides whether a
    # build ships has to run the sweep that can see it.
    steps.append(("the legs", [sys.executable,
                               os.path.join(HERE, "test_legs.py"), blend,
                               "--fine"]))
    steps.append(("the shoulder by distance",
                  [sys.executable, os.path.join(HERE, "test_shoulder_clearance.py"),
                   blend]))
    # The armour is symmetric and the item model is built symmetric. The
    # export-identity gate measured against the arms-down export, which is not
    # the model this build ships, so it is the mirror that judges it again.
    steps.append(("the mirror", [sys.executable,
                                 os.path.join(HERE, "test_mirror.py"), blend]))
    # Last, because it is the one that remembers: every fact that was true on
    # the build that fixed a fault is measured again here, and a build that
    # moves one does not ship.
    steps.append(("the locked facts",
                  [sys.executable, os.path.join(HERE, "test_locked.py"), build]))
    failed = 0
    for label, command in steps:
        print("\n== %s" % label)
        done = subprocess.run(command)
        if done.returncode != 0:
            failed += 1
            print("FAIL %s (exit %d)" % (label, done.returncode))
    if failed:
        print("\n%d check(s) failed on this build - do not pack it." % failed)
        return 1
    print("\nall release checks pass on this build")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
