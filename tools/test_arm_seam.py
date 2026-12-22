#!/usr/bin/env python3
"""The sleeve's mouth against the chest's shoulder edge at 90 degrees of shoulder.

Usage:
    python3 tools/test_arm_seam.py "<build>/extracted for blender users/<item> - halo.blend"

Why this exists. With the arm straight out (90 of shoulder, 90 of elbow - the
pose tools/render_pose.py draws for the posed previews), v372 and v373 left a
thin wedge of background between the sleeve's inboard rim and the chest plate's
shoulder edge: on the v373 build the sleeve's inboard rim stood at y 8.777 and
the chest's edge at 8.111, a gap of +0.666 units on each side. Every check in
the gate passed that build. v374 slid the sleeve's mouth 1.6 units further up
Halo's upper-arm bone and the rim now stands inside the chest's edge.

This opens the built .blend, puts it in that pose (the same turns
tools/render_pose.py makes: each upper arm 90 degrees about the model's forward
axis about its own head, each forearm 90 about the lateral axis), reads the
deformed mesh, and measures, per side:

    gap = (inboard-most point carried by the arm chain)
          - (outer-most point of the chest that rides 'bip01 spine1', rest z 50..62)

A negative gap is overlap: the sleeve stands inside the chest's edge. The bar is
the "bar" of the arm-seam entry in tools/locked-facts.json (v374: -0.20), so the
lock and this check cannot drift apart. The v373 build reads +0.666 on both
sides and fails; the v374 build reads -0.298 on both and passes. The rest-pose
gap is printed beside it for information only.

Exit 0 when both sides are at or under the bar, 1 when one is over it, 2 on a
setup error (no .blend, no armature, no lock, Blender failed to report).
"""

import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOCKED = os.path.join(HERE, "locked-facts.json")

SHOULDER = 90.0
ELBOW = 90.0
CHEST_REST = ("bip01 spine1", 50.0, 62.0)


def lock_bar():
    with open(LOCKED, encoding="utf-8") as handle:
        document = json.load(handle)
    for lock in document.get("locks") or []:
        if lock.get("kind") == "arm-seam":
            return lock["bar"], lock.get("since", "?")
    return None, None


def inside_blender(argv):
    """The half that runs in Blender: pose, evaluate, measure, print."""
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

    rest = {}
    for item in meshes:
        names = {group.index: group.name for group in item.vertex_groups}
        for vertex in item.data.vertices:
            best = None
            for entry in vertex.groups:
                if best is None or entry.weight > best.weight:
                    best = entry
            rest[(item.name, vertex.index)] = (
                item.matrix_world @ vertex.co,
                names.get(best.group) if best else None)

    # The same neutral pose and the same turns tools/render_pose.py makes, so
    # this measures the picture the posed preview shows and nothing else.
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

    posed = {}
    graph = bpy.context.evaluated_depsgraph_get()
    for item in meshes:
        evaluated = item.evaluated_get(graph)
        drawn = evaluated.to_mesh()
        for vertex in drawn.vertices:
            posed[(item.name, vertex.index)] = evaluated.matrix_world @ vertex.co
        evaluated.to_mesh_clear()

    chest_bone, z_low, z_high = CHEST_REST
    for side, sign in (("l", 1.0), ("r", -1.0)):
        arm_bones = ("bip01 %s upperarm" % side, "bip01 %s forearm" % side,
                     "bip01 %s hand" % side)
        chest, arm = [], []
        for key, (co, group) in rest.items():
            if group == chest_bone and z_low <= co.z <= z_high:
                chest.append(key)
            elif group in arm_bones and sign * co.y > 0.0:
                arm.append(key)
        if not chest or not arm:
            raise SystemExit("no chest (%d) or arm (%d) points for the %s side"
                             % (len(chest), len(arm), side))
        chest_edge = max(sign * posed[key].y for key in chest)
        arm_rim = min(sign * posed[key].y for key in arm)
        gap = arm_rim - chest_edge
        rest_gap = (min(sign * rest[key][0].y for key in arm)
                    - max(sign * rest[key][0].y for key in chest))
        print("SEAM %s %.4f %.4f %.4f %.4f %d %d"
              % (side, gap, chest_edge, arm_rim, rest_gap, len(chest), len(arm)))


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
            sys.stderr.write("no arm-seam entry in %s\n" % LOCKED)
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
    seams = {}
    for line in done.stdout.splitlines():
        if line.startswith("SEAM "):
            _, side, gap, edge, rim, rest_gap, n_chest, n_arm = line.split()
            seams[side] = (float(gap), float(edge), float(rim),
                           float(rest_gap), int(n_chest), int(n_arm))
    if len(seams) != 2:
        sys.stderr.write(done.stdout[-2000:] + done.stderr[-2000:])
        sys.stderr.write("the pose did not report both seams\n")
        return 2
    passed = all(seams[side][0] <= bar for side in ("l", "r"))
    print("%s arm seam at 90/90 (locked since %s, bar %+.2f):"
          % ("PASS" if passed else "FAIL", since, bar))
    for side, name in (("l", "left"), ("r", "right")):
        gap, edge, rim, rest_gap, n_chest, n_arm = seams[side]
        print("  %s: sleeve inboard rim y %.3f, chest shoulder edge y %.3f, "
              "gap %+.3f (rest %+.3f) - %d chest / %d arm points"
              % (name, rim, edge, gap, rest_gap, n_chest, n_arm))
    print("  a positive gap is background between sleeve and chest; the lock "
          "refuses anything above %+.2f" % bar)
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
        inside_blender(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv
                       else [])
        sys.exit(0)
    except ImportError:
        sys.exit(main(sys.argv[1:]))
