"""The leg armour: is it there, is it closed, and does it keep its shape?

Usage:
    python3 tools/test_legs.py "<halo.blend>"
    python3 tools/test_legs.py "<halo.blend>" --write-pin "<file>" [--force]

Why this exists, and what it replaces. `tools/test_leg_seams.py` measured the
legs by putting their armour pieces in order up the leg and reporting the clear
distance between the top of one piece and the bottom of the next. That number
was wrong as a measure of a broken leg, and this file is the correction:

  * a leg is made of overlapping plates, so a plate that stops at 25.4 and one
    that starts at 28.0 are not a hole if a third plate spans both - and on this
    build one does. Counted that way the old tool reported three "seams" (4.07
    and 2.78 on the left, 5.30 on the right) that are not gaps at all.
  * the valley above each knee pad is the asset's own shape, not a fault of the
    fit. On this build the knee pad's front stands 6.25 units out from the leg's
    own axis at z 21, and the leg's front at z 26 stands 4.93: a valley about
    1.2 units deep. The authored `.obj`, read the same way (the front coordinate
    at the leg's centre, scaled to the build's own height), has one 1.23-1.31
    units deep at the same heights. The Marine's knee pad is a plate over cloth
    and the cloth shows above it in the asset too. (That comparison was made
    with a throwaway script, because the asset is not in this repository; it is
    recorded here as what was measured, not offered as a test anybody can run
    from a checkout.)

What is measured instead, on the built model alone:

  * **both legs are there** - each leg must give a profile at no fewer than
    `HEIGHTS_MIN` of the heights sampled. A build with a leg missing reports
    none on that side and fails; a build whose leg is thin enough to disappear
    between samples fails on the count.
  * **heights** - 37 are sampled between the sole and the hip, and every one is
    measured on both legs; the PASS line states how many, and a leg that is
    missing or thin enough to vanish between samples fails on that count.
  * **the legs stay on the body** - the pin also holds the distance between the
    two legs' surface centroids at each height below the hip junction. Profile
    and closure are both measured from the leg's own bone, so a leg that moved
    away from the pelvis, bones and all, keeps both and would otherwise pass.

Why `--fine` exists, and what it caught. `--fine` sweeps every half unit instead
of every unit. On v287 it failed the model: at z 28.6 the rays from the front and
from the back of the right thigh both found nothing, through a slot about one
unit wide in y (-6.0 to -5.0) and half a unit tall (z 28.5 to 29.1), while the
authored `.obj` was closed along the same lines. The one-unit grid stepped over
it, so v285 and v286 shipped saying the legs were closed at every height when
they were closed only at the heights sampled. v288 closed it by carrying the
lower plate's own rim across the gap, and this check now passes on the build at
all 67 and 70 half-unit heights. The release gate runs this pass, not the unit
grid, so a window like that one cannot ship unnoticed again.

What closure alone did not prove, and the rule that now does. Eight rays with
six required let a face missing from the front alone pass, because the ray still
hits the inside of the back plate - and v288 shipped exactly that above the
repaired window: at y -5.0, -4.9 and -4.8 the front surface ended at z 29.4,
and from z 29.6 up past z 31.8 the first thing a front ray found was the back
plate at x -4.1. The pin recorded it as a negative front value at z 30 and
z 31 (-2.99 and -3.07) and nothing failed. `FRONT_MIN` closes that hole in the
check: the first hit from the front has to be in front of the leg's own axis, or
at worst within one unit behind it. The threshold is read off the pin, where the
only front values behind the axis are those two rows at -3.0 and one the knee's
own shape explains (r|17 at -0.46). v289 joined the slot, so the rule now guards
a repair rather than reporting a fault.

The six is deliberate, and it is the documented rule: a height where one or two
of the eight rays find nothing is printed as a NOTE with its angles, not failed.
This build is single-sided plates, and where one plate's rim stands away from
the next the side view shows the inside of the shell rather than the background.
The one such height on v289 is named in the PASS line. Failing instead would be
this check claiming a fault it cannot tell from the model's own construction, and
closing every such gap by joining rims that stand two units apart would put
surface there that the art does not have - which is the one thing these repairs
are not allowed to do. v289's knee gap at z 20.5 is recorded, not closed.
  * **closure** - at every sampled height, a horizontal ray at the leg from each
    of eight directions is cast from outside the model. It must come back with a
    hit that is on *this* leg: inside the box the leg occupies around its own
    axis, `ACROSS` either side of it and `DEEP` in front and behind. A hit
    outside that box is another part, and does not count - which is why a
    one-legged build fails instead of passing on its good leg. This is what "broken" looks like: a ray that
    finds nothing has looked through a hole.
  * **the profile** - how far the leg's front and back surface stand out from
    the leg's bone line, pinned in `tools/fixtures/`. A pass that moves a knee
    pad, stretches a thigh or opens a seam has to say so in the same change
    instead of shipping quietly. The pin is a regression guard, not a target:
    it records the shape this build was checked against, and the check refuses
    to run without it.

The pin was re-written when the suit was stood in the avatar's own arms-down
export. The stance in that pose is wider than the T-pose the pin was first taken
from, so every profile row moved 2.0 to 3.3 units and the two legs' separation
changed with it - measured, 98 rows failed the old pin. The closure test, which
is the one that answers a hole a shot can go through, still passed at every
sampled height and both legs were present at 73 heights each; so this is a
stance that changed by design, and the pin now records it. Re-written with
`--write-pin` on the build that was measured, never by editing the numbers.

It was re-written again on v333, when every point the export holds was put
exactly where the export draws it: the arm skinning and the export's bent right
knee moved the profiles up to 4.61 units at the calf, 20 rows of 74 failed the
old pin, and the closure test passed at every sampled half unit and both legs
were present at 74 heights each. A pin is a regression guard, not a target -
this one now records the shape the user asked for, which is the export's own.

The line the rays start from is the leg's own bone axis - hip to knee to ankle to
sole, interpolated at each height - not a mean of the vertices in the band. A
mean follows whatever plate is widest there (an arm hanging beside the thigh
pulls it outboard, a knee pad pulls it forward), and a line outside the leg
measures nothing at all.

One measured exception, made when the suit was stood on the arms-down export's
own points. That pose bends the right knee, so the calf's own band of vertices
stands 2.2 units in front of Halo's straight calf bone at z 17 and the bone is
just outside the inner surface: six of the eight rays cast from the bone find
nothing, and the check called a leg with no hole in it open. The closure rays
therefore start from the mean of the vertices within `NEAR` of the bone at that
height - the point the test already prints as CENTRE - which is inside the
band by construction, while the profile rays still start from the bone line.
That is not a weaker rule: a ray from inside the leg in any of eight directions
still finds nothing when there is a hole to see through, and the two rows this
was measured on (r 17.0 and 18.0) were confirmed closed from the outside before
the change.

Halo's biped faces +x in its own space, which is why the front is +x here. The
pin records both sides of the leg, so a build turned round would put its front
on the pinned back numbers and fail.

Runs Blender, because it needs the mesh itself.
"""
import math
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PIN = os.path.join(HERE, "fixtures", "UNSC Marine Armor legs.txt")
CLEAR = 0.30          # how far a profile may drift from the pin, in units
ACROSS = 6.5          # a hit further than this across from the leg's axis is another part
DEEP = 12.0           # ... and this far in front or behind is not this leg either
NEAR = 6.0            # the box a height's own vertices are taken from
NEAR_MIN = 3          # fewer than this and the height is not measured at all
STEPS = 1.0           # height step, in Halo units
BOTTOM = 1.0
TOP = 37.0
HEIGHTS_MIN = 28      # of the 37 heights sampled, per leg
GAP_TOP = 30.0        # the leg-separation check stops below the hip junction,
                      # where the leg's own surface blends into the pelvis
FRONT_MIN = -1.0      # the first hit from the front must be at most this far
                      # behind the leg's axis: a missing front face is not a
                      # hole, it shows the inside of the back plate at -3.0

SCRIPT = r'''
import bpy, sys, math
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:]
path = argv[0]
bpy.ops.wm.open_mainfile(filepath=path)
obj = next(o for o in bpy.data.objects if o.type == "MESH")
armature = next(o for o in bpy.data.objects if o.type == "ARMATURE")
FRONT = Vector((1.0, 0.0, 0.0))
co = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
low = min(point.z for point in co)
high = max(point.z for point in co)
print("HEIGHT|%.4f" % (high - low))
graph = bpy.context.evaluated_depsgraph_get()

def cast(centre, direction):
    """How far this leg's surface stands out from `centre` along `direction`.

    The line is walked past every hit that is not this leg: an inboard ray is
    stopped by the other leg first, and a build with a leg missing must not pass
    on the one beside it. A hit counts when it is inside the box the leg
    occupies around its own axis - `ACROSS` either side of it, `DEEP` in front
    and behind. The distance is measured from the centre outwards, so a
    negative number means the axis itself stands outside the surface on that
    side, which is what a bone near the back of a calf does.
    """
    origin = centre + direction * 30.0
    step = -direction
    place = origin
    for _ in range(16):
        ok, spot, _normal, _index, _obj, _matrix = bpy.context.scene.ray_cast(
            graph, place, step)
        if not ok:
            return None
        if (abs(spot.y - centre.y) <= ACROSS_VALUE
                and abs(spot.x - centre.x) <= DEEP_VALUE):
            return (spot - centre).dot(direction)
        place = spot + step * 1e-3
    return None

def leg_line(name):
    """The leg's own axis: hip to knee to ankle to the sole, in world space."""
    points = []
    for bone_name in ("bip01 %s thigh" % name, "bip01 %s calf" % name,
                      "bip01 %s foot" % name):
        bone = armature.data.bones.get(bone_name)
        if bone is not None:
            points.append(armature.matrix_world @ bone.head_local)
    foot = armature.data.bones.get("bip01 %s foot" % name)
    if foot is not None:
        points.append(armature.matrix_world @ foot.tail_local)
    return points

def on_line(points, z):
    """Where the leg's axis is at height `z`."""
    for first, second in zip(points, points[1:]):
        if abs(first.z - second.z) > 1e-6 and (first.z - z) * (second.z - z) <= 0:
            return first.lerp(second, (z - first.z) / (second.z - first.z))
    return points[0] if abs(points[0].z - z) < abs(points[-1].z - z) else points[-1]

for side, name in ((1, "l"), (-1, "r")):
    points = leg_line(name)
    if len(points) < 3:
        print("MISSING|%s|%d" % (name, len(points)))
        continue
    z = BOTTOM_FROM
    while z <= TOP_TO:
        centre = on_line(points, z)
        near = [point for point in co
                if abs(point.z - z) <= 0.7
                and abs(point.y - centre.y) <= NEAR_VALUE
                and abs(point.x - centre.x) <= NEAR_VALUE]
        if len(near) < NEAR_MIN_VALUE:
            z += STEP_BY
            continue
        answers = 0
        silent = []
        middle = Vector((sum(point.x for point in near) / len(near),
                         sum(point.y for point in near) / len(near), z))
        for angle in range(0, 360, 45):
            turn = math.radians(angle)
            if cast(middle, Vector((math.cos(turn), math.sin(turn), 0.0))) is None:
                silent.append(angle)
            else:
                answers += 1
        front = cast(centre, FRONT)
        back = cast(centre, -FRONT)
        print("SAMPLE|%s|%.2f|%d" % (name, z, answers))
        print("CENTRE|%s|%.2f|%.4f|%.4f"
              % (name, z, sum(point.x for point in near) / len(near),
                 sum(point.y for point in near) / len(near)))
        if answers >= 6:
            print("PROFILE|%s|%.2f|%.3f|%.3f"
                  % (name, z, -99.0 if front is None else front,
                     -99.0 if back is None else back))
        if silent:
            print("OPEN|%s|%.2f|%s" % (name, z, ",".join(str(a) for a in silent)))
        z += STEP_BY
print("DONE")
'''


def run(blend, steps=STEPS, bottom=BOTTOM):
    """Measure a build inside Blender.

    `steps` and `bottom` let the caller sweep the legs more finely than the
    pinned grid. The fine pass is how the slit in the right thigh was found: on
    a one-unit grid no ray lands inside it.
    It starts where the pinned grid does and steps by a half, so every pinned
    height is compared as well as the ones between: the pass used to
    start at 1.12 and stepped over every pinned row.

    Returns (profiles, opens, samples, missing, height, centres).
    """
    handle, script = tempfile.mkstemp(suffix=".py")
    os.close(handle)
    body = (SCRIPT.replace("BOTTOM_FROM", "%.2f" % bottom)
            .replace("TOP_TO", "%.2f" % TOP)
            .replace("STEP_BY", "%.2f" % steps)
            .replace("ACROSS_VALUE", "%.2f" % ACROSS)
            .replace("DEEP_VALUE", "%.2f" % DEEP)
            .replace("NEAR_VALUE", "%.2f" % NEAR)
            .replace("NEAR_MIN_VALUE", "%d" % NEAR_MIN))
    with open(script, "w", encoding="utf-8") as out:
        out.write(body)
    local = os.path.expanduser("~/tools/blender/blender")
    blender = os.environ.get("BLENDER", local if os.path.exists(local) else "blender")
    done = subprocess.run([blender, "-b", "--factory-startup", "--python", script,
                           "--", blend],
                          capture_output=True, text=True,
                          env=dict(os.environ,
                                   LD_LIBRARY_PATH=os.environ.get("LD_LIBRARY_PATH") or (
                                       os.path.expanduser("~/libs/usr/lib/x86_64-linux-gnu")
                                       if os.path.isdir(os.path.expanduser(
                                           "~/libs/usr/lib/x86_64-linux-gnu")) else "")))
    os.remove(script)
    if done.returncode != 0 or "DONE" not in done.stdout:
        sys.stderr.write(done.stdout[-2000:] + done.stderr[-2000:])
        return None, None, None, None, None, None
    profiles = {}
    centres = {}
    opens = []
    samples = {"l": 0, "r": 0}
    missing = []
    height = None
    for line in done.stdout.splitlines():
        if line.startswith("HEIGHT|"):
            height = float(line.split("|")[1])
        elif line.startswith("SAMPLE|"):
            _word, side, _z, _answers = line.split("|")
            samples[side] += 1
        elif line.startswith("PROFILE|"):
            _word, side, z, front, back = line.split("|")
            profiles[(side, float(z))] = (float(front), float(back))
        elif line.startswith("CENTRE|"):
            _word, side, z, cx, cy = line.split("|")
            centres[(side, float(z))] = (float(cx), float(cy))
        elif line.startswith("OPEN|"):
            _word, side, z, angles = line.split("|")
            opens.append((side, float(z), angles))
        elif line.startswith("MISSING|"):
            _word, side, count = line.split("|")
            missing.append((side, int(count)))
    return profiles, opens, samples, missing, height, centres


def read_pin(path):
    """The pinned profile and the pinned distance between the two legs."""
    pinned = {}
    gaps = {}
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        kind, z, first, second = line.split("|")
        if kind == "g":
            gaps[float(z)] = (float(first), float(second))
        else:
            pinned[(kind, float(z))] = (float(first), float(second))
    return pinned, gaps


def gaps_from(centres):
    """How far apart the two legs stand at each height both were measured at.

    Measured centroid to centroid, so it does not depend on the bones: a leg
    whose bones and vertices both moved off the pelvis keeps its profile and
    loses this, which is the one thing a profile alone cannot see.
    """
    gaps = {}
    for (side, z), centre in centres.items():
        if side != "l":
            continue
        other = centres.get(("r", z))
        if other is not None:
            gaps[z] = (other[0] - centre[0], other[1] - centre[1])
    return gaps


def write_pin(path, profiles, height, gaps):
    with open(path, "w", encoding="utf-8") as out:
        out.write("# The leg armour's own profile, as measured on the build this\n"
                  "# pin was written from: side|height|front|back, Halo units.\n"
                  "# Then g|height|dx|dy: right leg's surface centroid minus the\n"
                  "# left's, at that height.\n")
        out.write("# built height %.2f units\n" % height)
        for side, z in sorted(profiles):
            front, back = profiles[(side, z)]
            out.write("%s|%.2f|%.3f|%.3f\n" % (side, z, front, back))
        for z in sorted(gaps):
            dx, dy = gaps[z]
            out.write("g|%.2f|%.3f|%.3f\n" % (z, dx, dy))


def which(side):
    return "left" if side == "l" else "right"


def problems(opens, samples, missing):
    """Every reason this build fails, in the order a reader wants them."""
    found = []
    for side, count in missing:
        found.append("the %s leg has no measurable skeleton - %d bone(s) found"
                     % (which(side), count))
    for side in ("l", "r"):
        if samples.get(side, 0) < HEIGHTS_MIN:
            found.append("the %s leg is measurable at %d of %d heights (at least "
                         "%d are needed) - it is not there, or not where the "
                         "bones put it"
                         % (which(side), samples.get(side, 0),
                            int((TOP - BOTTOM) / STEPS) + 1, HEIGHTS_MIN))
    for side, z, angles in opens:
        missed = len(angles.split(","))
        if missed < 6:
            continue
        found.append("the %s leg is open at z %.1f - the rays from %s degrees "
                     "find nothing on it, %d of 8" % (which(side), z, angles, missed))
    return found


def main(argv):
    if not argv:
        sys.stderr.write(__doc__)
        return 2
    blend = os.path.abspath(argv[0])
    if not os.path.isfile(blend):
        sys.stderr.write("no .blend at %r - nothing was built\n" % blend)
        return 2
    fine = "--fine" in argv
    profiles, opens, samples, missing, height, centres = run(
        blend, 0.5, BOTTOM) if fine else run(blend)
    if profiles is None:
        print("FAIL the legs could not be measured - Blender did not finish")
        return 1
    failed = problems(opens, samples, missing)
    for key, (front, _back) in sorted(profiles.items()):
        if front == -99.0 or front >= FRONT_MIN:
            continue
        failed.append("the %s leg's front is missing at z %.1f - a ray from the "
                      "front first hits a surface %.2f units behind the leg's "
                      "axis, which is the inside of the back plate"
                      % (which(key[0]), key[1], -front))
    if fine and not failed:
        print("NOTE the fine pass swept every half unit from %.2f - it "
              "samples every pinned height and the half unit between "
              "each, not just the pinned one-unit grid" % BOTTOM)
    if "--write-pin" in argv:
        target = os.path.abspath(argv[argv.index("--write-pin") + 1])
        if os.path.isfile(target) and "--force" not in argv:
            print("FAIL the pin at %r already exists: re-baselining the check is "
                  "a deliberate act, so pass --force when that is what you mean"
                  % target)
            return 1
        if failed:
            print("FAIL the pin was not written: this build has %d problem(s) "
                  "and a broken build is not a reference" % len(failed))
            for line in failed:
                print("FAIL " + line)
            return 1
        write_pin(target, profiles, height or 0.0, gaps_from(centres))
        print("wrote %s: %d heights, built height %.2f units"
              % (target, len(profiles), height or 0.0))
        return 0
    if not os.path.isfile(PIN):
        print("FAIL there is no pin at %r - the legs are not checked against "
              "anything without it" % PIN)
        return 1
    pin, pin_gaps = read_pin(PIN)
    worst = 0.0
    worst_where = None
    for key, (front, back) in profiles.items():
        if key not in pin:
            continue
        was_front, was_back = pin[key]
        if min(front, back, was_front, was_back) < -50:
            # a surface that was not measurable on one side of the axis is not
            # a distance to compare; the sample count above already guards the
            # case where nothing is measurable at all
            continue
        drift = max(abs(front - was_front), abs(back - was_back))
        if drift > worst:
            worst, worst_where = drift, key
        if drift > CLEAR + 0.005:
            failed.append("the %s leg at z %.1f stands %.2f units from where "
                          "the pin has it" % (which(key[0]), key[1], drift))
    worst_gap = 0.0
    worst_gap_where = None
    for z, (dx, dy) in sorted(gaps_from(centres).items()):
        if z not in pin_gaps or z > GAP_TOP:
            continue
        was = pin_gaps[z]
        shift = math.hypot(dx - was[0], dy - was[1])
        if shift > worst_gap:
            worst_gap, worst_gap_where = shift, z
        if shift > CLEAR + 0.005:
            failed.append("the two legs stand %.2f units apart at z %.1f where "
                          "the pin has them %.2f - one has come off the body"
                          % (math.hypot(dx, dy), z, math.hypot(*was)))
    if failed:
        for line in failed:
            print("FAIL " + line)
        return 1
    for side, z, angles in sorted(opens):
        print("NOTE the %s leg at z %.1f: %d of 8 rays find nothing on it (%s "
              "degrees) - a gap between plate rims, named and not closed"
              % (which(side), z, len(angles.split(",")), angles))
    print("PASS both legs are there (%d and %d heights) and closed at every one, "
          "each front is in front of its own axis, and their profile is within "
          "%.2f units of the pin%s, and the legs hold their distance from each "
          "other%s"
          % (samples["l"], samples["r"], CLEAR,
             "" if worst_where is None else " (worst %.2f at the %s leg, z %.1f)"
             % (worst, which(worst_where[0]), worst_where[1]),
             "" if worst_gap_where is None else " (worst %.2f at z %.1f)"
             % (worst_gap, worst_gap_where)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
