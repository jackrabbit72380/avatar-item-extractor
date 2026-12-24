#!/usr/bin/env python3
"""The posed arm bends at the elbow about the hinge its upper arm carries, and holds together.

Usage:
    python3 tools/test_arm_bend.py "<blend>" [--bar 2.5] [--wedge-bar 6.0]

Why this exists. The posed previews at 80 degrees of shoulder and 60 of elbow
showed the forearms wrenched round at the elbow: the pose tools turned each
forearm 60 degrees about the model's lateral axis after the shoulder had lifted
the arm out to the side. That axis lies almost along the forearm, so the turn
twisted the sleeve 60 degrees about the bone at the elbow ring while the
skeleton itself barely bent - 9.3 degrees between the upper arm and the
forearm, against 8.0 at rest. v382's posed quarter picture showed the broken
arm, and no check here said so.

What it measures, on the built .blend through tools/pose_arms.py (the same
turns tools/render_pose.py and tools/render_figure.py draw, and the same pose
the shoulder checks measure):

  * the elbow angle: the angle between the upper arm and the forearm on each
    side must read the rest angle plus the 60 degrees of bend (8.0 + 60 =
    68.0, within 1.5): the lateral-axis turn read 9.3 and fails;
  * the sleeve holds: no edge of the body mesh stretches past the bar (v382
    reads x2.158), no edge stretches past x3.00 (torn), and no two points that
    sit at one position at rest are drawn apart (seam split 0);
  * since v389 the armpit cloth is measured apart from the rest. The sleeve's
    inboard wall under the shoulder is held on the chest so the chest's armhole
    ring is covered when the arm is out (tools/test_armpit_close.py); that wall
    stretches with the lift. The armpit cloth is the edges with both ends on
    arm points and at least one end sharing weight with spine1: the bar 2.5
    and 0 torn above hold for every other edge, and the armpit cloth has its
    own bar (the "armpit-bend" entry, 6.0) with 0 edges above it.

The bars are the "bar" of the arm-bend and armpit-bend entries in
tools/locked-facts.json, so the lock and this check cannot drift apart.

Exit 0 when both sides bend and the mesh holds, 1 when one does not, 2 on a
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
BEND_TOLERANCE = 1.5


def lock_bar(kind="arm-bend"):
    with open(LOCKED, encoding="utf-8") as handle:
        document = json.load(handle)
    for lock in document.get("locks") or []:
        if lock.get("kind") == kind:
            return lock["bar"], lock.get("since", "?")
    return None, None


def inside_blender(argv):
    """The half that runs in Blender: pose, evaluate, measure, print."""
    import bpy
    from mathutils import Euler

    args = dict(zip(argv[::2], argv[1::2]))
    blend = args["--blend"]
    wedge_bar = float(args["--wedge-bar"])
    bpy.ops.wm.open_mainfile(filepath=blend)
    armature = next((item for item in bpy.data.objects
                     if item.type == "ARMATURE"), None)
    if armature is None:
        raise SystemExit("no armature in %s" % blend)
    meshes = [item for item in bpy.data.objects if item.type == "MESH"]
    if not meshes:
        raise SystemExit("no mesh in %s" % blend)
    body = max(meshes, key=lambda item: len(item.data.vertices))

    rest_angle = {}
    for side in ("l", "r"):
        upper = armature.data.bones["bip01 %s upperarm" % side]
        fore = armature.data.bones["bip01 %s forearm" % side]
        first = (upper.tail_local - upper.head_local).normalized()
        second = (fore.tail_local - fore.head_local).normalized()
        rest_angle[side] = math.degrees(first.angle(second))

    for bone in armature.pose.bones:
        bone.rotation_mode = "XYZ"
        bone.rotation_euler = Euler((0.0, 0.0, 0.0))
        bone.location = (0.0, 0.0, 0.0)
        bone.scale = (1.0, 1.0, 1.0)
    sys.path.insert(0, HERE)
    from pose_arms import turn_arms
    turn_arms(armature, SHOULDER, ELBOW)
    bpy.context.view_layer.update()

    for side in ("l", "r"):
        upper = armature.pose.bones["bip01 %s upperarm" % side]
        fore = armature.pose.bones["bip01 %s forearm" % side]
        first = (upper.tail - upper.matrix.translation).normalized()
        second = (fore.tail - fore.matrix.translation).normalized()
        print("ELBOW %s %.4f %.4f" % (side, math.degrees(first.angle(second)),
                                       rest_angle[side]))

    rest = [body.matrix_world @ vertex.co for vertex in body.data.vertices]
    graph = bpy.context.evaluated_depsgraph_get()
    evaluated = body.evaluated_get(graph)
    drawn = evaluated.to_mesh()
    posed = [evaluated.matrix_world @ vertex.co for vertex in drawn.vertices]
    evaluated.to_mesh_clear()

    names = {group.index: group.name for group in body.vertex_groups}
    on_arm = [False] * len(rest)
    held_arm = [False] * len(rest)
    for vertex in body.data.vertices:
        arm = heavy = chest = False
        for entry in vertex.groups:
            bone = names.get(entry.group, "")
            if bone.endswith((" upperarm", " forearm", " hand")):
                if entry.weight > 1e-6:
                    arm = True
                if entry.weight >= 0.5:
                    heavy = True
            if bone == "bip01 spine1" and entry.weight >= 0.01:
                chest = True
        on_arm[vertex.index] = arm
        held_arm[vertex.index] = heavy and chest
    worst = 0.0
    torn = 0
    over = 0
    wedge_worst = 0.0
    wedge_over = 0
    wedge_torn = 0
    for edge in body.data.edges:
        a, b = edge.vertices
        was = (rest[a] - rest[b]).length
        if was < 0.2:
            continue
        ratio = (posed[a] - posed[b]).length / was
        if on_arm[a] and on_arm[b] and (held_arm[a] or held_arm[b]):
            if ratio > wedge_worst:
                wedge_worst = ratio
            if ratio > 3.0:
                wedge_over += 1
            if ratio > wedge_bar:
                wedge_torn += 1
            continue
        if ratio > worst:
            worst = ratio
        if ratio > 2.0:
            over += 1
        if ratio > 3.0:
            torn += 1
    buckets = {}
    for index, point in enumerate(rest):
        key = (round(point.x, 4), round(point.y, 4), round(point.z, 4))
        buckets.setdefault(key, []).append(index)
    split = 0
    widest = 0.0
    for group in buckets.values():
        if len(group) < 2:
            continue
        for x in range(len(group)):
            for y in range(x + 1, len(group)):
                apart = (posed[group[x]] - posed[group[y]]).length
                if apart > widest:
                    widest = apart
                if apart > 1e-4:
                    split += 1
    print("ARM %d %.4f %d %d %.4f" % (over, worst, torn, split, widest))
    print("WEDGE %.4f %d %d" % (wedge_worst, wedge_over, wedge_torn))


def main(argv):
    blend = None
    bar = None
    wedge_bar = None
    while argv:
        word = argv.pop(0)
        if word == "--bar":
            bar = float(argv.pop(0))
        elif word == "--wedge-bar":
            wedge_bar = float(argv.pop(0))
        elif not word.startswith("-") and blend is None:
            blend = word
        else:
            sys.stderr.write(__doc__)
            return 2
    if bar is None:
        bar, since = lock_bar()
        if bar is None:
            sys.stderr.write("no arm-bend lock in %s\n" % LOCKED)
            return 2
    else:
        since = "command line"
    if wedge_bar is None:
        wedge_bar, _ = lock_bar("armpit-bend")
        if wedge_bar is None:
            sys.stderr.write("no armpit-bend lock in %s\n" % LOCKED)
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
         "--python", os.path.abspath(__file__), "--", "--blend", os.path.abspath(blend),
         "--wedge-bar", str(wedge_bar)],
        capture_output=True, text=True, env=environment)
    elbows = {}
    arm = None
    wedge = None
    for line in done.stdout.splitlines():
        if line.startswith("ELBOW "):
            _, side, angle, rest_angle = line.split()
            elbows[side] = (float(angle), float(rest_angle))
        elif line.startswith("ARM "):
            _, over, worst, torn, split, widest = line.split()
            arm = (int(over), float(worst), int(torn), int(split), float(widest))
        elif line.startswith("WEDGE "):
            _, wedge_worst, wedge_over, wedge_torn = line.split()
            wedge = (float(wedge_worst), int(wedge_over), int(wedge_torn))
    if len(elbows) != 2 or arm is None or wedge is None:
        sys.stderr.write(done.stdout[-2000:] + done.stderr[-2000:])
        sys.stderr.write("the blender run did not report both elbows, the arm and the armpit cloth\n")
        return 2
    problems = []
    for side in ("l", "r"):
        angle, rest_angle = elbows[side]
        wanted = rest_angle + ELBOW
        if abs(angle - wanted) > BEND_TOLERANCE:
            problems.append("%s elbow reads %.2f, wanted %.2f" %
                            (side, angle, wanted))
    over, worst, torn, split, widest = arm
    wedge_worst, wedge_over, wedge_torn = wedge
    if worst > bar:
        problems.append("worst edge x%.3f (outside the armpit cloth) is over the bar x%.2f" % (worst, bar))
    if torn:
        problems.append("%d torn edge(s) outside the armpit cloth" % torn)
    if wedge_worst > wedge_bar:
        problems.append("worst armpit cloth edge x%.3f is over the bar x%.2f" % (wedge_worst, wedge_bar))
    if wedge_torn:
        problems.append("%d armpit cloth edge(s) over x%.2f" % (wedge_torn, wedge_bar))
    if split:
        problems.append("%d seam split(s)" % split)
    passed = not problems
    print("%s arm bend at %g/%g (locked since %s, bar x%.2f; armpit cloth bar x%.2f since v389): "
          "elbows %.2f / %.2f degrees (rest %.2f + %g of bend), worst edge x%.3f, "
          "%d edge(s) over x2.00, %d torn, %d seam split(s), widest %.4f; armpit cloth "
          "x%.3f, %d edge(s) over x3.00, %d over the bar"
          % ("PASS" if passed else "FAIL", SHOULDER, ELBOW, since, bar, wedge_bar,
             elbows["l"][0], elbows["r"][0], elbows["l"][1], ELBOW,
             worst, over, torn, split, widest, wedge_worst, wedge_over, wedge_torn))
    for problem in problems:
        print("  " + problem)
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
        inside_blender(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
        sys.exit(0)
    except ImportError:
        sys.exit(main(sys.argv[1:]))
