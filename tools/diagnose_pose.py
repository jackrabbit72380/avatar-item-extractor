"""Measure what the build did to the legs, instead of guessing from a picture.

    blender -b --factory-startup --python tools/diagnose_pose.py -- "model.blend"

Prints, for the built biped: every leg and arm bone's direction and how far it
leans from vertical, how many points ride each of those bones, where those
points are, and the longest edges in the mesh with the bones their ends ride -
an edge stretched across the crotch, one end on the pelvis and one on a thigh,
is the leg tear as a number.
"""

import math
import sys

import bpy


def arguments():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not argv:
        raise SystemExit("usage: -- <model.blend> [<before-the-pose.blend>]")
    return argv[0], (argv[1] if len(argv) > 1 else None)


def angle_from_down(bone, matrix):
    head = matrix @ bone.head_local
    tail = matrix @ bone.tail_local
    step = tail - head
    if step.length < 1e-9:
        return 0.0
    down = step.normalized()
    return math.degrees(math.acos(max(-1.0, min(1.0, -down.z))))


def measure_stretch(path, before):
    """Compare every edge with its length before the pose was baked in.

    The build reports the worst edge as a ratio; this says which edge it is and
    which bones its ends ride, so a tear is a place on the body and not a number.
    """
    def read(filepath):
        """(edge lengths by vertex pair, rides by vertex, vertex count)."""
        bpy.ops.wm.open_mainfile(filepath=filepath)
        item = next((one for one in bpy.data.objects if one.type == "MESH"), None)
        if item is None:
            return {}, {}, 0
        names = {group.index: group.name for group in item.vertex_groups}
        rides = {}
        for vertex in item.data.vertices:
            if vertex.groups:
                best = max(vertex.groups, key=lambda entry: entry.weight)
                rides[vertex.index] = names.get(best.group, "?")
        lengths = {}
        for edge in item.data.edges:
            one, two = edge.vertices
            lengths[(one, two)] = (item.data.vertices[one].co -
                                   item.data.vertices[two].co).length
        return lengths, rides, len(item.data.vertices)

    now_lengths, rides, now_count = read(path)
    was_lengths, _rides, was_count = read(before)
    if now_count != was_count:
        print("cannot compare: %d vs %d vertices" % (was_count, now_count))
        return
    longest = []
    for (one, two), before_length in was_lengths.items():
        if before_length < 0.01:
            continue
        now = now_lengths.get((one, two)) or now_lengths.get((two, one))
        if not now:
            continue
        ratio = max(now / before_length, before_length / now)
        longest.append((ratio, now, one, two))
    longest.sort(reverse=True)
    print("=== worst 15 edges, posed against authored ===")
    for ratio, now, one, two in longest[:15]:
        print("x%6.2f  %6.2f units  #%d[%s] -- #%d[%s]"
              % (ratio, now, one, rides.get(one, "?"), two,
                 rides.get(two, "?")))


def main():
    path, before = arguments()
    if before:
        measure_stretch(path, before)
        return
    bpy.ops.wm.open_mainfile(filepath=path)
    armature = next((item for item in bpy.data.objects
                     if item.type == "ARMATURE"), None)
    if armature is None:
        raise SystemExit("no armature")
    matrix = armature.matrix_world
    print("=== bones ===")
    for bone in armature.data.bones:
        name = bone.name
        if not any(word in name for word in
                   ("thigh", "calf", "foot", "upperarm", "forearm", "hand",
                    "clavicle", "pelvis", "spine", "chest", "head", "neck")):
            continue
        head = matrix @ bone.head_local
        tail = matrix @ bone.tail_local
        print("%-22s head %7.2f %7.2f %7.2f  tail %7.2f %7.2f %7.2f  "
              "from-down %6.1f deg"
              % (name, head.x, head.y, head.z, tail.x, tail.y, tail.z,
                 angle_from_down(bone, matrix)))

    meshes = [item for item in bpy.data.objects if item.type == "MESH"]
    for item in meshes:
        groups = {group.index: group.name for group in item.vertex_groups}
        counts = {}
        low = {}
        high = {}
        for vertex in item.data.vertices:
            if not vertex.groups:
                continue
            best = max(vertex.groups, key=lambda entry: entry.weight)
            name = groups.get(best.group, "?")
            counts[name] = counts.get(name, 0) + 1
            spot = item.matrix_world @ vertex.co
            box = low.setdefault(name, [1e9, 1e9, 1e9])
            top = high.setdefault(name, [-1e9, -1e9, -1e9])
            for axis in range(3):
                box[axis] = min(box[axis], spot[axis])
                top[axis] = max(top[axis], spot[axis])
        print("=== %s: %d vertices ===" % (item.name, len(item.data.vertices)))
        for name in sorted(counts):
            if not any(word in name for word in
                       ("thigh", "calf", "foot", "pelvis", "spine", "upperarm",
                        "forearm", "hand", "clavicle")):
                continue
            print("%-22s %5d points  z %7.2f..%7.2f  x %7.2f..%7.2f  "
                  "y %7.2f..%7.2f"
                  % (name, counts[name], low[name][2], high[name][2],
                     low[name][0], high[name][0],
                     low[name][1], high[name][1]))

        edges = []
        for edge in item.data.edges:
            first, second = edge.vertices
            one = item.data.vertices[first].co
            two = item.data.vertices[second].co
            edges.append(((one - two).length, first, second))
        edges.sort(reverse=True)

        def ride(index):
            vertex = item.data.vertices[index]
            return ", ".join("%s %.2f" % (groups.get(entry.group, "?"),
                                          entry.weight)
                             for entry in sorted(vertex.groups,
                                                 key=lambda entry: -entry.weight)[:2])

        print("=== longest 15 edges ===")
        for length, first, second in edges[:15]:
            print("%7.2f units  #%d[%s] -- #%d[%s]"
                  % (length, first, ride(first), second, ride(second)))


main()
