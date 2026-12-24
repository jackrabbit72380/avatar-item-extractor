#!/usr/bin/env python3
"""Where each shoulder pad stands at 80/60, against the item's own arms-out model.

Usage:
    python3 tools/test_pad_place.py "<blend>" [--bar 1.2]

Why this exists. The item ships two exports of one armour mesh: MyAvatar.glb
with its arms out (the T-pose it was drawn in) and MyAvatar_arms_down.glb with
its arms down (the pose the built model stands in at rest). tools/
render_pose.py lifts the built shoulders 80 degrees and bends the elbows 60 to
compare it with the item's own arms-out model, and until v388 the shoulder
pads did not match. The pads ride the upper arms whole, and the arms-down
export draws them on the arms, five units down the bone from Halo's shoulder
joint - so when the arm lifts 80 degrees about that joint the plate swings out
with it. Measured on the v387 build at 80/60, the left pad's middle stood at
y 14.31, z 56.49 and the right at y -14.33, z 56.54, against the item's own
arms-out pad middle at y 8.34, z 56.36 (95 built pad points matched to the
T-pose export, scaled to the build's units, left arm): 5.97 units outboard,
with the sleeve drawn out under the plate as a flat black wing from the chest
to the arm. The user: fix the arms properly.

What it measures, on the built .blend through tools/pose_arms.py (the same
turn tools/render_pose.py draws and tools/test_shoulder_socket.py measures):

  * the pad: the small pieces standing at the top of each arm, whole on that
    side's upper arm bone at weight 1.0 (four to thirty points each, 12 pieces
    a side, 95 and 96 points on the built model - found by where they stand
    and what they ride, never by the pad_points tag),
  * the pad's middle: the mean of its posed points at 80/60,
  * the distance in the y-z plane (lateral, up) from that middle to the
    item's own arms-out pad middle, mirrored on the right: y 8.34, z 56.36.

The bar is the "bar" of the pad-place entry in tools/locked-facts.json, so
the lock and this check cannot drift apart. v387 reads 5.97 and fails; v388
slides the pad rigidly to the shoulder corner beside the collar and reads
0.77 (pad points: 95 left, 96 right).

Exit 0 when both pads are at or under the bar, 1 when one is over it, 2 on a
setup error (no .blend, no armature or mesh, no pad found, no lock, Blender
failed to report).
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
# The item's own arms-out (T-pose) pad middle in the build's frame: MyAvatar.glb
# has the pad at y 6.01..10.82, z 53.22..57.77, middle y 8.34, z 56.36 (left
# side, 95 points matched to the built pad, scaled x51.312 to the build).
TPOSE_PAD_Y = 8.34
TPOSE_PAD_Z = 56.36


def lock_bar():
    with open(LOCKED, encoding="utf-8") as handle:
        document = json.load(handle)
    for lock in document.get("locks") or []:
        if lock.get("kind") == "pad-place":
            return lock["bar"], lock.get("since", "?")
    return None, None


def inside_blender(argv):
    """The half that runs in Blender: pose, evaluate, find the pads, measure."""
    import bpy
    from mathutils import Euler, Vector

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

    for bone in armature.pose.bones:
        bone.rotation_mode = "XYZ"
        bone.rotation_euler = Euler((0.0, 0.0, 0.0))
        bone.location = (0.0, 0.0, 0.0)
        bone.scale = (1.0, 1.0, 1.0)
    sys.path.insert(0, HERE)
    from pose_arms import turn_arms
    turn_arms(armature, SHOULDER, ELBOW)
    bpy.context.view_layer.update()

    rest = {}
    posed = {}
    graph = bpy.context.evaluated_depsgraph_get()
    for item in meshes:
        names = {group.index: group.name for group in item.vertex_groups}
        mesh = item.data
        parent = list(range(len(mesh.vertices)))

        def find(index):
            while parent[index] != index:
                parent[index] = parent[parent[index]]
                index = parent[index]
            return index

        def weld(first, second):
            first, second = find(first), find(second)
            if first != second:
                parent[second] = first

        for edge in mesh.edges:
            weld(edge.vertices[0], edge.vertices[1])
        spots = {}
        for vertex in mesh.vertices:
            point = item.matrix_world @ vertex.co
            key = (round(point.x, 4), round(point.y, 4), round(point.z, 4))
            if key in spots:
                weld(spots[key], vertex.index)
            else:
                spots[key] = vertex.index
        pieces = {}
        for index in range(len(mesh.vertices)):
            pieces.setdefault(find(index), []).append(index)
        evaluated = item.evaluated_get(graph)
        drawn = evaluated.to_mesh()
        for side in ("l", "r"):
            bone = "bip01 %s upperarm" % side
            joint = item.matrix_world @ armature.data.bones[bone].head_local
            for members in pieces.values():
                if not 25 <= len(members) <= 1200:
                    continue
                whole = True
                for index in members:
                    vertex = mesh.vertices[index]
                    own = 0.0
                    for entry in vertex.groups:
                        if names.get(entry.group, "") == bone:
                            own += entry.weight
                        elif entry.weight > 1e-6:
                            whole = False
                            break
                    if not whole or own < 0.999:
                        whole = False
                        break
                if not whole:
                    continue
                sign = 1.0 if side == "l" else -1.0
                # Where the piece stands at rest decides whether it is a pad:
                # a plate of 25 to 1200 welded points, whole on that upper arm,
                # with its middle within 9 units of the joint and at or under
                # its head (the rule tools/test_pad_stays.py and
                # tools/test_halo_skin.py find a pauldron by). Where it is
                # posed is what is measured.
                rest_points = [item.matrix_world @ mesh.vertices[index].co
                               for index in members]
                middle_rest = sum(rest_points, Vector()) / len(rest_points)
                if (sign * middle_rest.y <= 0.0
                        or (middle_rest - joint).length > 9.0
                        or middle_rest.z > joint.z):
                    continue
                rest.setdefault(side, []).extend(rest_points)
                posed.setdefault(side, []).extend(
                    evaluated.matrix_world @ drawn.vertices[index].co
                    for index in members)
        evaluated.to_mesh_clear()
    del rest
    for side, sign in (("l", 1.0), ("r", -1.0)):
        points = posed.get(side) or []
        if not points:
            print("PADPLACE %s none" % side)
            continue
        middle = sum(points, Vector()) / len(points)
        off_y = middle.y - sign * TPOSE_PAD_Y
        off_z = middle.z - TPOSE_PAD_Z
        print("PADPLACE %s %d %.4f %.4f %.4f %.4f %.4f" % (
            side, len(points), middle.y, middle.z, off_y, off_z,
            math.hypot(off_y, off_z)))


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
            sys.stderr.write("no pad-place entry in %s\n" % LOCKED)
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
    found = {}
    for line in done.stdout.splitlines():
        if line.startswith("PADPLACE "):
            parts = line.split()
            if parts[2] != "none":
                found[parts[1]] = (int(parts[2]),) + tuple(float(x) for x in parts[3:])
    if sorted(found) != ["l", "r"]:
        sys.stderr.write(done.stdout[-2000:] + done.stderr[-2000:])
        sys.stderr.write("the pose did not report both pads\n")
        return 2
    worst = 0.0
    lines = []
    for side in ("l", "r"):
        count, my, mz, off_y, off_z, distance = found[side]
        worst = max(worst, distance)
        lines.append("%s pad %d point(s), middle y %.2f, z %.2f, %.2f from the "
                     "item's own arms-out pad middle" % (side, count, my, mz, distance))
    passed = worst <= bar
    print("%s pad place at 80/60 (locked since %s, bar %.2f): %s" % (
        "PASS" if passed else "FAIL", since, bar, "; ".join(lines)))
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
        inside_blender(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv
                       else [])
        sys.exit(0)
    except ImportError:
        sys.exit(main(sys.argv[1:]))
