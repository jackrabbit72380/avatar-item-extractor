#!/usr/bin/env python3
"""No see-through hole in the torso under the arm at 80/60.

Usage:
    python3 tools/test_armpit_close.py "<blend>" [--bar 3.0]

Why this exists. The side view of the v388 build at 80 degrees of shoulder and
60 of elbow (docs/shots/v388-posed-side-armpit.png) shows a see-through hole in
the torso under the shoulder: the chest's armhole ring is open and nothing is
behind it, so the background shows through the body. The user saw it and said
there can not be holes in his body under his arms.

What it measures, on the built .blend through tools/pose_arms.py (the same
turns tools/test_arm_bend.py and the posed previews use): the body mesh is
projected along the model's side axis (y) onto the x-z plane, 0.1-unit cells,
at rest and at 80/60. The hole is the set of cells that are covered by the
model at rest and show nothing at 80/60 - cells that were body and are now
background. It is counted in the two armpit windows:

    left   x -3.4 .. 2.4, z 48.6 .. 55.0   (3.4 behind .. 2.4 in front)
    right  the same mirrored: x -2.4 .. 3.4

v388 reads 12.25 square units on the left (x -2.2 .. 1.6, z 49.8 .. 53.0): the
chest's armhole ring, open from the top of the hanging sleeve's hold down to
the armpit. v389 holds the sleeve's inboard wall on the chest across the whole
wall and reads under 2 square units; v390 reads 2.78 left / 2.84 right. v391
lets the sleeve's lower inboard wall hang 3.0 units lower at rest, hidden in
the armpit behind the pad and the sleeve's own outer wall, so the held cloth
still covers the chest's armhole rim at 80/60 and reads 0.00 left / 0.00 right:
the bar is 0.00 since v391.

The bar is the "bar" of the armpit-close entry in tools/locked-facts.json, so
the lock and this check cannot drift apart.

Exit 0 when both sides are at or under the bar, 1 when one is over it, 2 on a
setup error (no .blend, no armature or mesh, no lock, Blender failed to report).
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOCKED = os.path.join(HERE, "locked-facts.json")

SHOULDER = 80.0
ELBOW = 60.0
CELL = 0.1
X_MIN, X_MAX = -3.5, 3.5
Z_MIN, Z_MAX = 48.6, 55.0
# The two armpit windows in columns of the grid above.
LEFT = (-3.4, 2.4)
RIGHT = (-2.4, 3.4)


def lock_bar():
    with open(LOCKED, encoding="utf-8") as handle:
        document = json.load(handle)
    for lock in document.get("locks") or []:
        if lock.get("kind") == "armpit-close":
            return lock["bar"], lock.get("since", "?")
    return None, None


def inside_blender(argv):
    """The half that runs in Blender: pose, evaluate, project, measure, print."""
    import bpy
    from mathutils import Euler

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
    body = max(meshes, key=lambda item: len(item.data.vertices))

    width = int(round((X_MAX - X_MIN) / CELL))
    height = int(round((Z_MAX - Z_MIN) / CELL))

    def cover(placed, mesh):
        # The mesh's own triangles, not a fan of each n-gon: a fan across the
        # ring-shaped armhole trim (one concave n-gon) would fill the armhole
        # with cloth that is not there and hide the hole this check is for.
        mesh.calc_loop_triangles()
        grid = [bytearray(width) for _ in range(height)]
        for tri in mesh.loop_triangles:
            a, b, c = tri.vertices
            ax, az = placed[a].x, placed[a].z
            bx, bz = placed[b].x, placed[b].z
            cx, cz = placed[c].x, placed[c].z
            if (max(ax, bx, cx) < X_MIN or min(ax, bx, cx) > X_MAX
                    or max(az, bz, cz) < Z_MIN or min(az, bz, cz) > Z_MAX):
                continue
            den = (bx - ax) * (cz - az) - (cx - ax) * (bz - az)
            if abs(den) < 1e-12:
                continue
            i0 = max(0, int((min(ax, bx, cx) - X_MIN) / CELL) - 1)
            i1 = min(width - 1, int((max(ax, bx, cx) - X_MIN) / CELL) + 1)
            k0 = max(0, int((min(az, bz, cz) - Z_MIN) / CELL) - 1)
            k1 = min(height - 1, int((max(az, bz, cz) - Z_MIN) / CELL) + 1)
            for i in range(i0, i1 + 1):
                x = X_MIN + (i + 0.5) * CELL
                for k in range(k0, k1 + 1):
                    z = Z_MIN + (k + 0.5) * CELL
                    w1 = ((x - ax) * (cz - az) - (cx - ax) * (z - az)) / den
                    w2 = ((bx - ax) * (z - az) - (x - ax) * (bz - az)) / den
                    if w1 >= -1e-9 and w2 >= -1e-9 and w1 + w2 <= 1.0 + 1e-9:
                        grid[k][i] = 1
        return grid

    rest = cover([body.matrix_world @ vertex.co for vertex in body.data.vertices],
                 body.data)

    for bone in armature.pose.bones:
        bone.rotation_mode = "XYZ"
        bone.rotation_euler = Euler((0.0, 0.0, 0.0))
        bone.location = (0.0, 0.0, 0.0)
        bone.scale = (1.0, 1.0, 1.0)
    sys.path.insert(0, HERE)
    from pose_arms import turn_arms
    turn_arms(armature, SHOULDER, ELBOW)
    bpy.context.view_layer.update()

    graph = bpy.context.evaluated_depsgraph_get()
    evaluated = body.evaluated_get(graph)
    drawn = evaluated.to_mesh()
    posed = cover([evaluated.matrix_world @ vertex.co for vertex in drawn.vertices],
                  drawn)
    evaluated.to_mesh_clear()

    def hole(low, high):
        count = 0
        for k in range(height):
            for i in range(width):
                x = X_MIN + (i + 0.5) * CELL
                if low <= x <= high and rest[k][i] and not posed[k][i]:
                    count += 1
        return count * CELL * CELL

    print("ARMPIT %.4f %.4f" % (hole(*LEFT), hole(*RIGHT)))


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
    since = "command line"
    if bar is None:
        bar, since = lock_bar()
        if bar is None:
            sys.stderr.write("no armpit-close entry in %s\n" % LOCKED)
            return 2
    if not blend or not os.path.exists(blend):
        sys.stderr.write("no .blend at %r\n" % blend)
        return 2
    blender = os.environ.get("BLENDER") or os.path.expanduser("~/tools/blender/blender")
    if not os.path.exists(blender):
        blender = "blender"
    environment = dict(os.environ)
    environment["LD_LIBRARY_PATH"] = os.path.expanduser("~/libs/usr/lib/x86_64-linux-gnu")
    done = subprocess.run(
        [blender, "-b", "--factory-startup", "--python-exit-code", "1",
         "--python", os.path.abspath(__file__), "--", "--blend", os.path.abspath(blend)],
        capture_output=True, text=True, env=environment)
    left = right = None
    for line in done.stdout.splitlines():
        if line.startswith("ARMPIT "):
            _, left, right = line.split()
            left, right = float(left), float(right)
    if left is None:
        sys.stderr.write(done.stdout[-2000:] + done.stderr[-2000:])
        sys.stderr.write("the blender run did not report the armpit hole\n")
        return 2
    passed = left <= bar and right <= bar
    print("%s armpit close at %g/%g (locked since %s, bar %.2f square units): "
          "side-view hole under the arm %.2f left, %.2f right"
          % ("PASS" if passed else "FAIL", SHOULDER, ELBOW, since, bar, left, right))
    for side, value in (("left", left), ("right", right)):
        if value > bar:
            print("  %s hole %.2f square units is over the bar %.2f" % (side, value, bar))
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
        inside_blender(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
        sys.exit(0)
    except ImportError:
        sys.exit(main(sys.argv[1:]))
