#!/usr/bin/env python3
"""Where each shoulder pad stands at rest, against the item's own arms-down export.

Usage:
    python3 tools/test_pad_place.py "<blend>" [--bar 1.2]

Why this exists. The look authority for this armour is the site's own
arms-down export, ``artifacts/input/MyAvatar_arms_down.glb``: the picture the
user compares every build against. It draws the two shoulder pads on the arms
at the shoulder corners (welded 102-point pieces: left middle y 8.87, z 51.64;
right middle y -10.19, z 51.59, in the build's units, scaled x52.034 and
floor-aligned; the export is hand-posed, so the two sides are not mirror
numbers). The built rest model must stand on that export's points, and the
pads must stand there too. tools/test_export_identity.py was the gate for that
picture until v384; the mirror check replaced it and nothing measured the pads
against the arms-down export any more.

v388 slid every pad rigidly 1.43 units inboard and 5.14 up Halo's upper-arm
bone, to the rest place from which an 80-degree shoulder turn lands its middle
on the item's arms-out (T-pose) pad middle (y 8.34, z 56.36). That rest place
is beside the collar, a full pad height (5.1 units) above the arms-down
export's pads: at rest the pads stood up beside the neck and in the game's own
arm poses they hung off the shoulders, and the user compared the model with
the original and said it must look exactly like the original. The T-pose pad
middle was measured in the arms-down export's frame, but the fit onto Halo's
skeleton moves the shoulder joint 2.5 units outboard and 2.8 up, so a pad at
the arms-down place can not also land on the T-pose export's absolute middle
when it turns 80 degrees - the two targets cannot both hold. The user's look
authority, the arms-down export, wins: v390 removes the v388 slide and the
pads stand where the original draws them.

What it measures, on the built .blend through tools/pose_arms.py (the same
turn tools/render_pose.py draws and tools/test_shoulder_socket.py measures):

  * the pad: the small pieces standing at the top of each arm, whole on that
    side's upper arm bone at weight 1.0 (25 to 1200 welded points, at most 18
    units across, middle within 9 units of the joint and at or under its
    head - the rule tools/test_pad_stays.py and tools/test_halo_skin.py find a
    pauldron by, never the pad_points tag),
  * at rest: the pad middle's distance in the y-z plane from the item's own
    arms-down pad middle (the plane across the body; the model stands 1.709
    units forward of the export along x),
  * at 80/60: the pad middle must be the rest middle turned 80 degrees about
    Halo's shoulder joint (-0.82, +-9.02, 56.92) - the plate turns with its
    arm and is not left standing on the chest.

The bar is the "bar" of the pad-place entry in tools/locked-facts.json, so the
lock and this check cannot drift apart. v389 reads 5.18 left / 5.58 right from
the original pad place and fails; v390 reads 0.64 left / 0.62 right. The v388
check compared the pad middle at 80/60 with the arms-out export's absolute
middle (y 8.34, z 56.36); v389 read 0.77 there and v390 reads 5.97, and that
target is the one v390 retires with the slide it asked for.

Exit 0 when both pads stand at the original's place at rest and turn with the
arm, 1 when one is over a bar, 2 on a setup error (no .blend, no armature or
mesh, no pad found, no lock, Blender failed to report).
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
# The item's own arms-down export pad middle in the build's frame and axes:
# artifacts/input/MyAvatar_arms_down.glb, mat mesh, welded pieces of 102 points
# on shape_27/shape_29/shape_30 (the pauldrons), evaluated at SCALE 52.034 and
# floor-aligned: left bounds y 6.226..10.726, z 48.829..54.826, middle
# (-1.752, 8.871, 51.638); right bounds y -11.916..-7.900, z 48.266..54.870,
# middle (-2.741, -10.185, 51.594).
ORIGINAL_PAD = {"l": (8.87, 51.64), "r": (-10.19, 51.59)}
# The pad middle at 80/60 must be its rest middle turned the shoulder turn about
# the joint: a rigid plate on the upper arm lands within a hundredth of it; a
# plate held on the chest (v384, v385) stays put and reads about 0.9 here at
# the v389 rest place and more than 6 at the arms-down place.
TURN_BAR = 0.1


def lock_bar():
    with open(LOCKED, encoding="utf-8") as handle:
        document = json.load(handle)
    for lock in document.get("locks") or []:
        if lock.get("kind") == "pad-place":
            return lock["bar"], lock.get("since", "?")
    return None, None


def inside_blender(argv):
    """The half that runs in Blender: find the pads at rest, pose, measure."""
    import bpy
    from mathutils import Euler, Matrix, Vector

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
    bpy.context.view_layer.update()

    joints = {}
    for side in ("l", "r"):
        bone = armature.data.bones.get("bip01 %s upperarm" % side)
        if bone is None:
            raise SystemExit("no upper arm bone for the %s side" % side)
        joints[side] = armature.matrix_world @ bone.head_local

    rest = {}
    indices = {}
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
        for side in ("l", "r"):
            bone = "bip01 %s upperarm" % side
            joint = joints[side]
            sign = 1.0 if side == "l" else -1.0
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
                corners = [item.matrix_world @ mesh.vertices[index].co
                           for index in members]
                low = Vector([min(point[step] for point in corners)
                              for step in range(3)])
                high = Vector([max(point[step] for point in corners)
                               for step in range(3)])
                if (high - low).length > 18.0:
                    continue
                middle = sum(corners, Vector()) / len(corners)
                if (sign * middle.y <= 0.0
                        or (middle - joint).length > 9.0
                        or middle.z > joint.z):
                    continue
                rest.setdefault(side, []).extend(corners)
                indices.setdefault(side, []).append((item, members))

    sys.path.insert(0, HERE)
    from pose_arms import turn_arms
    turn_arms(armature, SHOULDER, ELBOW)
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    posed = {}
    for side, entries in indices.items():
        points = []
        for item, members in entries:
            evaluated = item.evaluated_get(graph)
            drawn = evaluated.to_mesh()
            points.extend(evaluated.matrix_world @ drawn.vertices[index].co
                          for index in members)
            evaluated.to_mesh_clear()
        posed[side] = points

    for side, sign in (("l", 1.0), ("r", -1.0)):
        points = rest.get(side) or []
        if not points:
            print("PADPLACE %s none" % side)
            continue
        middle = sum(points, Vector()) / len(points)
        want_y, want_z = ORIGINAL_PAD[side]
        off_y = middle.y - want_y
        off_z = middle.z - want_z
        joint = joints[side]
        spin = Matrix.Rotation(math.radians(SHOULDER * sign), 3, "X")
        turned = joint + spin @ (middle - joint)
        shown = sum(posed.get(side) or [], Vector()) / max(1, len(posed.get(side) or []))
        turn = math.hypot(shown.y - turned.y, shown.z - turned.z)
        print("PADPLACE %s %d %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f" % (
            side, len(points), middle.y, middle.z, off_y, off_z,
            math.hypot(off_y, off_z), shown.y, shown.z, turn))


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
    worst_turn = 0.0
    lines = []
    for side in ("l", "r"):
        (count, my, mz, off_y, off_z, distance,
         shown_y, shown_z, turn) = found[side]
        worst = max(worst, distance)
        worst_turn = max(worst_turn, turn)
        lines.append("%s pad %d point(s), rest middle y %.2f, z %.2f, %.2f from "
                     "the original's arms-down pad middle; at 80/60 y %.2f, "
                     "z %.2f, %.3f from its rest turn about the joint"
                     % (side, count, my, mz, distance, shown_y, shown_z, turn))
    passed = worst <= bar and worst_turn <= TURN_BAR
    print("%s pad place (locked since %s, bar %.2f units from the original's "
          "arms-down pad place; turn bar %.2f): %s" % (
              "PASS" if passed else "FAIL", since, bar, TURN_BAR, "; ".join(lines)))
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
        inside_blender(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv
                       else [])
        sys.exit(0)
    except ImportError:
        sys.exit(main(sys.argv[1:]))
