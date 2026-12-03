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
five that answer the skin, the collision, the legs and the shoulders, and exits
non-zero if any fails:

    tools/test_halo_skin.py        the compiled .jms, deformation and weights
    tools/test_collision_model.py  every body part has a box, and the file is
                                   the one pinned in tools/fixtures
    tools/test_shoulder_gap.py     background seen through the shoulder, by pixel
    tools/test_shoulder_clearance.py  the arm-to-chest distance, by units
    tools/test_legs.py --fine     the legs are closed at every half unit, and
                                  their shape is pinned

The legs step runs `--fine`, not the pinned one-unit grid: v287 shipped a
see-through window in the right thigh that the unit grid stepped over, so the
grid that decides whether a build ships is now the half-unit sweep.

The renderers are not run here: they make pictures, and a picture is judged by
a person.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def find(build, ending):
    """The first file under the build folder whose name ends this way."""
    for root, _dirs, files in os.walk(build):
        for name in files:
            if name.endswith(ending):
                return os.path.join(root, name)
    return None


def main(argv):
    if len(argv) != 1:
        sys.stderr.write(__doc__)
        return 2
    build = os.path.abspath(argv[0])
    if not os.path.isdir(build):
        sys.stderr.write("no build folder at %r\n" % build)
        return 2
    jms = find(build, "superhigh.jms")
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
             ("the collision model", [sys.executable,
                                      os.path.join(HERE, "test_collision_model.py"),
                                      build])]
    steps.append(("the shoulder by pixel", [sys.executable,
                                            os.path.join(HERE, "test_shoulder_gap.py"),
                                            blend]))
    # --fine, not the pinned one-unit grid: the defect v288 had to fix was a
    # window the unit grid stepped over, so the gate that decides whether a
    # build ships has to run the sweep that can see it.
    steps.append(("the legs", [sys.executable,
                               os.path.join(HERE, "test_legs.py"), blend,
                               "--fine"]))
    steps.append(("the shoulder by distance",
                  [sys.executable, os.path.join(HERE, "test_shoulder_clearance.py"),
                   blend]))
    # The armour is symmetric and the built biped is not - 28.7 mm at the 95th
    # percentile against the item's 0.01 - and that fault shipped because no
    # gate measured it. This one does, and names the plates it belongs to.
    steps.append(("the mirror", [sys.executable,
                                 os.path.join(HERE, "test_mirror.py"), blend]))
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
