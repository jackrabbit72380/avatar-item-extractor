#!/usr/bin/env python3
"""The front-view gap between the chest's shoulder edge and the raised arm at 80/60.

Usage:
    python3 tools/test_shoulder_socket.py "<blend>" [--bar 1.5]

Why this exists. tools/test_shoulder_gap.py renders the shoulder from forty-five
degrees with the world transparent and counts clear pixels inside the outline;
that count moves little when the arm's own socket closes, because most of what
it counts is the open space between the raised arm and the head. What the eye
sees when an arm is lifted - the wedge of background between the chest's
shoulder edge and the pad and sleeve that swing out with the arm - is in the
front view, in the rows just below the top of the shoulder.

Measured on the v381 build at 80 degrees of shoulder and 60 of elbow, front view
(projected along the model's own forward axis, 0.1-unit cells), the widest
front-view gap between the chest's outermost point and the arm's innermost point
in the rows z 54.0..55.9 is:

    left 3.80 units at z 55.5 - the pad's inboard rim has swung out to y 10.25
    at z 55.4 and the held sleeve rim stops at z 55.1, while the chest's edge
    stands at y 6.8 there; the rows hold 2.49 square units of background.

At rest the same rows show only a slot of 0.1 to 1.5 units. v382 slides the
sleeve's mouth ring 1.2 further up the upper-arm bone and 0.55 outboard, and
the widest row reads 0.30 units at z 54.0 (0.27 square units): the rows z 54.0
up to 56.0 close, and the gap above them (z 56.0 to 57.0, 2.9 to 3.0 units
wide) is the notch that stands open at rest between the collar and the pad.
v381 fails this check and v382 passes.

The bar is the "bar" of the shoulder-socket entry in tools/locked-facts.json,
so the lock and this check cannot drift apart.

Exit 0 when both sides are at or under the bar, 1 when one is over it, 2 on a
setup error (no .blend, no armature or mesh, no lock, Blender failed to report).
"""

import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOCKED = os.path.join(HERE, "locked-facts.json")

SHOULDER = 80.0
ELBOW = 60.0
CELL = 0.1
Z_LOW, Z_HIGH = 54.0, 55.9
Y_LOW, Y_HIGH = 1.0, 14.0


def lock_bar():
    with open(LOCKED, encoding="utf-8") as handle:
        document = json.load(handle)
    for lock in document.get("locks") or []:
        if lock.get("kind") == "shoulder-socket":
            return lock["bar"], lock.get("since", "?")
    return None, None


def inside_blender(argv):
    """The half that runs in Blender: pose, evaluate, project, measure, print."""
    import bpy
    from mathutils import Euler, Matrix

    args = dict(zip(argv[::2], argv[1::2]))
    blend = args["--blend"]
    bpy.ops.wm.open_mainfile(filepath=blend)
    armature = next((item for item in bpy.data.objects
                     if item.type == "ARMATURE"), None)
    if armature is None:
        raise SystemExit("no armature in %s" % blend)
    meshes = [item for item in bpy.data.objects if item.type == "MESH"]
    if not meshes:
        raise SystemExit("no mesh in %s" % blend)

    # The same neutral pose and the same turns the posed preview and the fault
    # were seen in: eighty of shoulder, sixty of elbow.
    for bone in armature.pose.bones:
        bone.rotation_mode = "XYZ"
        bone.rotation_euler = Euler((0.0, 0.0, 0.0))
        bone.location = (0.0, 0.0, 0.0)
        bone.scale = (1.0, 1.0, 1.0)
    for side, sign in (("l", 1.0), ("r", -1.0)):
        bone = armature.pose.bones.get("bip01 %s upperarm" % side)
        if bone is None:
            raise SystemExit("no upperarm bone for the %s side" % side)
        head = bone.matrix.translation.copy()
        bone.matrix = (Matrix.Translation(head)
                       @ Matrix.Rotation(math.radians(SHOULDER * sign), 4, "X")
                       @ Matrix.Translation(-head)) @ bone.matrix
        bpy.context.view_layer.update()
    for side in ("l", "r"):
        bone = armature.pose.bones.get("bip01 %s forearm" % side)
        if bone is None:
            raise SystemExit("no forearm bone for the %s side" % side)
        head = bone.matrix.translation.copy()
        bone.matrix = (Matrix.Translation(head)
                       @ Matrix.Rotation(math.radians(ELBOW), 4, "Y")
                       @ Matrix.Translation(-head)) @ bone.matrix
        bpy.context.view_layer.update()
    bpy.context.view_layer.update()

    width = int(round((Y_HIGH - Y_LOW) / CELL))
    height = int(round((Z_HIGH - Z_LOW) / CELL))
    grid = [[0] * width for _ in range(height)]       # bit 1 torso, bit 2 arm

    graph = bpy.context.evaluated_depsgraph_get()
    for item in meshes:
        names = {group.index: group.name for group in item.vertex_groups}
        pads = set(int(index) for index in (item.get("pad_points") or ()))
        classes = []
        for vertex in item.data.vertices:
            if vertex.index in pads:
                classes.append("arm")
                continue
            best = None
            for entry in vertex.groups:
                if best is None or entry.weight > best.weight:
                    best = entry
            bone = names.get(best.group, "") if best else ""
            if bone.endswith((" upperarm", " forearm", " hand")):
                classes.append("arm")
            else:
                classes.append("torso")
        evaluated = item.evaluated_get(graph)
        drawn = evaluated.to_mesh()
        placed = [evaluated.matrix_world @ vertex.co for vertex in drawn.vertices]
        for polygon in drawn.polygons:
            corners = list(polygon.vertices)
            bit = 1 if classes[corners[0]] == "torso" else 2
            for k in range(1, len(corners) - 1):
                a, b, c = corners[0], corners[k], corners[k + 1]
                (ax, ay, az) = placed[a]
                (bx, by, bz) = placed[b]
                (cx, cy, cz) = placed[c]
                ys, zs = (ay, by, cy), (az, bz, cz)
                if (max(ys) < Y_LOW or min(ys) > Y_HIGH
                        or max(zs) < Z_LOW or min(zs) > Z_HIGH):
                    continue
                den = (by - ay) * (cz - az) - (cy - ay) * (bz - az)
                if abs(den) < 1e-12:
                    continue
                j0 = max(0, int((min(ys) - Y_LOW) / CELL) - 1)
                j1 = min(width - 1, int((max(ys) - Y_LOW) / CELL) + 1)
                i0 = max(0, int((min(zs) - Z_LOW) / CELL) - 1)
                i1 = min(height - 1, int((max(zs) - Z_LOW) / CELL) + 1)
                for j in range(j0, j1 + 1):
                    y = Y_LOW + (j + 0.5) * CELL
                    for i in range(i0, i1 + 1):
                        z = Z_LOW + (i + 0.5) * CELL
                        w1 = ((y - ay) * (cz - az) - (cy - ay) * (z - az)) / den
                        w2 = ((by - ay) * (z - az) - (y - ay) * (bz - az)) / den
                        if w1 >= -1e-9 and w2 >= -1e-9 and w1 + w2 <= 1.0 + 1e-9:
                            grid[i][j] |= bit
        evaluated.to_mesh_clear()

    # One row at a time: the chest's outermost cell, then the arm's innermost
    # cell outboard of it. The cells between them are background.
    worst = 0.0
    worst_z = 0.0
    area = 0.0
    for i in range(height):
        row = grid[i]
        torso = None
        for j in range(width):
            if row[j] & 1:
                torso = j
        if torso is None:
            continue
        arm = None
        for j in range(torso + 1, width):
            if row[j] & 2:
                arm = j
                break
        if arm is None:
            continue
        gap = sum(1 for j in range(torso + 1, arm) if row[j] == 0) * CELL
        if gap > worst:
            worst = gap
            worst_z = Z_LOW + (i + 0.5) * CELL
        area += gap * CELL
    # The left side is measured; the model is built symmetric and the same
    # rows on the right side read the same (test_mirror.py guards that).
    print("SOCKET %.4f %.4f %.1f" % (worst, area, worst_z))


def main(argv):
    blend = None
    bar = None
    argv = list(argv)
    while argv:
        word = argv.pop(0)
        if word == "--bar":
            bar = float(argv.pop(0))
        elif not word.startswith("-") and blend is None:
            blend = word
        else:
            sys.stderr.write(__doc__)
            return 2
    if not blend or not os.path.exists(blend):
        sys.stderr.write("no .blend at %r\n" % blend)
        return 2
    since = "?"
    if bar is None:
        bar, since = lock_bar()
        if bar is None:
            sys.stderr.write("no shoulder-socket entry in %s\n" % LOCKED)
            return 2
    blender = os.environ.get("BLENDER") or os.path.expanduser(
        "~/tools/blender/blender")
    if not os.path.exists(blender):
        blender = "blender"
    environment = dict(os.environ)
    environment["LD_LIBRARY_PATH"] = os.path.expanduser(
        "~/libs/usr/lib/x86_64-linux-gnu")
    done = subprocess.run(
        [blender, "-b", "--factory-startup", "--python-exit-code", "1",
         "--python", os.path.abspath(__file__), "--",
         "--blend", os.path.abspath(blend)],
        capture_output=True, text=True, env=environment)
    found = None
    for line in done.stdout.splitlines():
        if line.startswith("SOCKET "):
            _, worst, area, at_z = line.split()
            found = (float(worst), float(area), float(at_z))
    if found is None:
        sys.stderr.write(done.stdout[-2000:] + done.stderr[-2000:])
        sys.stderr.write("the pose did not report the socket gap\n")
        return 2
    worst, area, at_z = found
    passed = worst <= bar
    print("%s shoulder socket at 80/60 (locked since %s, bar %.2f): widest "
          "front-view gap between the chest's shoulder edge and the raised arm "
          "in rows z %.1f..%.1f is %.2f unit(s) at z %.1f, %.2f square unit(s) "
          "of background" % ("PASS" if passed else "FAIL", since, bar,
                             Z_LOW, Z_HIGH, worst, at_z, area))
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
        inside_blender(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv
                       else [])
        sys.exit(0)
    except ImportError:
        sys.exit(main(sys.argv[1:]))
