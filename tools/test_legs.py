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
  * **heights** - 37 are sampled, and a height is measured only when the leg's
    own vertices give the line something to aim at; on this build 32 of the 37
    are measured on each leg, and the PASS line says how many, so a leg that is
    mostly unmeasurable cannot pass on a handful of samples.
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

The line the rays start from is the leg's own bone axis - hip to knee to ankle
to sole, interpolated at each height - not a mean of the vertices in the band. A
mean follows whatever plate is widest there (an arm hanging beside the thigh
pulls it outboard, a knee pad pulls it forward), and a line outside the leg
measures nothing at all.

Halo's biped faces +x in its own space, which is why the front is +x here. The
pin records both sides of the leg, so a build turned round would put its front
on the pinned back numbers and fail.

Runs Blender, because it needs the mesh itself.
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PIN = os.path.join(HERE, "fixtures", "UNSC Marine Armor legs.txt")
CLEAR = 0.30          # how far a profile may drift from the pin, in units
ACROSS = 4.5          # a hit further than this across from the leg's axis is another part
DEEP = 12.0           # ... and this far in front or behind is not this leg either
STEPS = 1.0           # height step, in Halo units
BOTTOM = 1.0
TOP = 37.0
HEIGHTS_MIN = 28      # of the 37 heights sampled, per leg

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
                and abs(point.y - centre.y) <= 4.0 and abs(point.x - centre.x) <= 4.0]
        if len(near) < 8:
            z += STEP_BY
            continue
        answers = 0
        silent = []
        for angle in range(0, 360, 45):
            turn = math.radians(angle)
            if cast(centre, Vector((math.cos(turn), math.sin(turn), 0.0))) is None:
                silent.append(angle)
            else:
                answers += 1
        front = cast(centre, FRONT)
        back = cast(centre, -FRONT)
        print("SAMPLE|%s|%.2f|%d" % (name, z, answers))
        if answers >= 6:
            print("PROFILE|%s|%.2f|%.3f|%.3f"
                  % (name, z, -99.0 if front is None else front,
                     -99.0 if back is None else back))
        if silent:
            print("OPEN|%s|%.2f|%s" % (name, z, ",".join(str(a) for a in silent)))
        z += STEP_BY
print("DONE")
'''


def run(blend):
    """Measure a build inside Blender.

    Returns (profiles, opens, samples, missing, height).
    """
    handle, script = tempfile.mkstemp(suffix=".py")
    os.close(handle)
    body = (SCRIPT.replace("BOTTOM_FROM", "%.2f" % BOTTOM)
            .replace("TOP_TO", "%.2f" % TOP)
            .replace("STEP_BY", "%.2f" % STEPS)
            .replace("ACROSS_VALUE", "%.2f" % ACROSS)
            .replace("DEEP_VALUE", "%.2f" % DEEP))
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
        return None, None, None, None, None
    profiles = {}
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
        elif line.startswith("OPEN|"):
            _word, side, z, angles = line.split("|")
            opens.append((side, float(z), angles))
        elif line.startswith("MISSING|"):
            _word, side, count = line.split("|")
            missing.append((side, int(count)))
    return profiles, opens, samples, missing, height


def read_pin(path):
    pinned = {}
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        side, z, front, back = line.split("|")
        pinned[(side, float(z))] = (float(front), float(back))
    return pinned


def write_pin(path, profiles, height):
    with open(path, "w", encoding="utf-8") as out:
        out.write("# The leg armour's own profile, as measured on the build this\n"
                  "# pin was written from: side|height|front|back, Halo units.\n")
        out.write("# built height %.2f units\n" % height)
        for side, z in sorted(profiles):
            front, back = profiles[(side, z)]
            out.write("%s|%.2f|%.3f|%.3f\n" % (side, z, front, back))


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
        found.append("the %s leg is open at z %.1f - the ray from %s degrees "
                     "finds nothing on it" % (which(side), z, angles))
    return found


def main(argv):
    if not argv:
        sys.stderr.write(__doc__)
        return 2
    blend = os.path.abspath(argv[0])
    if not os.path.isfile(blend):
        sys.stderr.write("no .blend at %r - nothing was built\n" % blend)
        return 2
    profiles, opens, samples, missing, height = run(blend)
    if profiles is None:
        print("FAIL the legs could not be measured - Blender did not finish")
        return 1
    failed = problems(opens, samples, missing)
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
        write_pin(target, profiles, height or 0.0)
        print("wrote %s: %d heights, built height %.2f units"
              % (target, len(profiles), height or 0.0))
        return 0
    if not os.path.isfile(PIN):
        print("FAIL there is no pin at %r - the legs are not checked against "
              "anything without it" % PIN)
        return 1
    pin = read_pin(PIN)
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
    if failed:
        for line in failed:
            print("FAIL " + line)
        return 1
    print("PASS both legs are there (%d and %d heights) and closed at every one, "
          "and their profile is within %.2f units of the pin%s"
          % (samples["l"], samples["r"], CLEAR,
             "" if worst_where is None else " (worst %.2f at the %s leg, z %.1f)"
             % (worst, which(worst_where[0]), worst_where[1])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
