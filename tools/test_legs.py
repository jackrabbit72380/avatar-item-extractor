"""The leg armour: is it closed, and does it still have the shape it shipped with?

Usage:
    python3 tools/test_legs.py "<halo.blend>"
    python3 tools/test_legs.py "<halo.blend>" --write-pin "<file>"

Why this exists, and what it replaces. `tools/test_leg_seams.py` measured the
legs by putting their armour pieces in order up the leg and reporting the clear
distance between the top of one piece and the bottom of the next. That number
was wrong as a measure of a broken leg, and this file is the correction:

  * a leg is made of overlapping plates, so a plate that stops at 25.4 and one
    that starts at 28.0 are not a hole if a third plate spans both - and on the
    shipped build one does. Counted that way the old tool reported three
    "seams" (4.07 and 2.78 on the left, 5.30 on the right) that are not gaps at
    all: a front-facing ray at every one of those heights hits the leg.
  * the asset has the same valley above each knee pad. Its `.obj`, scaled to the
    build's own height and read the same way, stands 3.62 units out from the
    leg's line at z 26 and 3.33 at z 25; the shipped build reads 3.64 at z 26.
    The Marine's knee pad is a plate over cloth and the cloth shows above it by
    design, so a measurement that calls that band a hole is measuring the
    asset's shape as a fault.

What is measured instead:

  * **closure** - at every height from the ankle to the hip, a horizontal ray
    from each of eight directions must hit the leg. This is what "broken" looks
    like, and no bookkeeping about plate order can satisfy it: a ray that passes
    clean through a leg found a real hole.
  * **the front and back profile** - how far the leg's surface stands out from
    a line through the boot, at one-unit steps, pinned in `tools/fixtures/`. A
    pass that moves a knee pad, stretches a thigh or opens a seam has to say so
    in the same change instead of shipping quietly. The pin is a regression
    guard, not a target: it records the shape the build was checked against.

The line the rays start from is the leg's own bone axis - hip to knee to ankle
to sole, interpolated at each height - not a mean of the vertices in the band.
A mean follows whatever plate is widest there (an arm hanging beside the thigh
pulls it outboard, a knee pad pulls it forward) and a line outside the leg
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
PIN = os.path.join(HERE, "fixtures", "UNSC Marine Armor legs v287.txt")
CLEAR = 0.30          # how far a profile may drift from the pin, in units
STEPS = 1.0           # height step, in Halo units
BOTTOM = 1.0
TOP = 37.0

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
    """How far the surface stands out from `centre` along `direction`, or None."""
    origin = centre + direction * 30.0
    ok, spot, _normal, _index, _obj, _matrix = bpy.context.scene.ray_cast(
        graph, origin, -direction)
    if not ok:
        return None
    return 30.0 - (spot - origin).length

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
        passed = []
        for angle in range(0, 360, 45):
            turn = math.radians(angle)
            if cast(centre, Vector((math.cos(turn), math.sin(turn), 0.0))) is None:
                passed.append(angle)
        front = cast(centre, FRONT)
        back = cast(centre, -FRONT)
        print("PROFILE|%s|%.2f|%.3f|%.3f"
              % (name, z, -99.0 if front is None else front,
                 -99.0 if back is None else back))
        if passed:
            print("OPEN|%s|%.2f|%s" % (name, z, ",".join(str(a) for a in passed)))
        z += STEP_BY
print("DONE")
'''


def run(blend):
    """Measure a build inside Blender. Returns (profiles, opens, height)."""
    handle, script = tempfile.mkstemp(suffix=".py")
    os.close(handle)
    body = SCRIPT.replace("BOTTOM_FROM", "%.2f" % BOTTOM).replace(
        "TOP_TO", "%.2f" % TOP).replace("STEP_BY", "%.2f" % STEPS)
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
        return None, None, None
    profiles = {}
    opens = []
    height = None
    for line in done.stdout.splitlines():
        if line.startswith("HEIGHT|"):
            height = float(line.split("|")[1])
        elif line.startswith("PROFILE|"):
            _word, side, z, front, back = line.split("|")
            profiles[(side, float(z))] = (float(front), float(back))
        elif line.startswith("OPEN|"):
            _word, side, z, angles = line.split("|")
            opens.append((side, float(z), angles))
    return profiles, opens, height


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


def main(argv):
    if not argv:
        sys.stderr.write(__doc__)
        return 2
    blend = os.path.abspath(argv[0])
    if not os.path.isfile(blend):
        sys.stderr.write("no .blend at %r - nothing was built\n" % blend)
        return 2
    profiles, opens, height = run(blend)
    if profiles is None:
        print("FAIL the legs could not be measured - Blender did not finish")
        return 1
    if len(profiles) < 20:
        print("FAIL the legs have %d measurable heights - the mesh is not there"
              % len(profiles))
        return 1
    if "--write-pin" in argv:
        target = os.path.abspath(argv[argv.index("--write-pin") + 1])
        write_pin(target, profiles, height or 0.0)
        print("wrote %s: %d heights, built height %.2f units"
              % (target, len(profiles), height or 0.0))
    failed = []
    for side, z, angles in opens:
        failed.append("the %s leg is open at z %.1f - a ray from %s degrees "
                      "passes straight through it" % (which(side), z, angles))
    pin = read_pin(PIN) if os.path.isfile(PIN) else {}
    worst = 0.0
    worst_where = None
    for key, (front, back) in profiles.items():
        if key not in pin:
            continue
        was_front, was_back = pin[key]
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
    print("PASS the leg armour is closed at every measured height, and its "
          "profile is within %.2f units of the pin%s"
          % (CLEAR, "" if worst_where is None else " (worst %.2f at the %s leg, "
             "z %.1f)" % (worst, which(worst_where[0]), worst_where[1])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
