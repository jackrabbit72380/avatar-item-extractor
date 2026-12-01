"""Try smaller and tucked-in shoulder collars on a built .blend, and count
how much of the collar can be seen.

Usage (through Blender, no arguments beyond the blend and an output folder):
    blender -b --factory-startup --python tools/collar_sweep.py -- "<blend>" /tmp/sweep

This is a measurement, not a build. The collar is a closed icosphere of its
own: 42 points per side, every one of them at weight 1.0 on that side's
clavicle, its middle 1.6 units under the joint. So it can be scaled about the
joint or moved, exactly as a rebuild at that size and place would be, and the
result can be seen without waiting for a build.

Each candidate gets the same two fixed views the other tools use - rest at
three-quarters and the eighty/sixty pose from the shoulder camera - with the
collar's faces carrying a magenta probe material. Counting the magenta pixels
in each picture says how much of the collar a person standing in front of the
model can see. Zero is a collar that is entirely hidden behind the plates and
plugs the socket from inside; any number is a piece of new geometry on show.

It writes the pictures and a line per candidate; tools/collar_sweep_count.py
does the counting and prints the table. Use tools/test_shoulder_gap.py on the
chosen size's build for the gap itself - visibility alone does not close a
socket.
"""
import math
import os
import sys

import bpy
from mathutils import Euler, Matrix, Vector

RES = (760, 820)
ORTEO = 30.0
CAM_Z = 57.0
CAM_DIST = 120.0
WINDOW_MAGENTA = (200, 60, 200)


def collar_points(obj, armature):
    """The collar: small closed components, every point at 1.0 on a clavicle."""
    mesh = obj.data
    names = {g.index: g.name for g in obj.vertex_groups}
    clavicles = [g.index for g in obj.vertex_groups if g.name.endswith("clavicle")]
    joints = {}
    for side in ("l", "r"):
        bone = armature.pose.bones["bip01 %s upperarm" % side]
        joints[side] = obj.matrix_world.inverted() @ (armature.matrix_world @ bone.head)
    adj = {i: set() for i in range(len(mesh.vertices))}
    for edge in mesh.edges:
        a, b = edge.vertices
        adj[a].add(b)
        adj[b].add(a)
    seen = [False] * len(mesh.vertices)
    points = {}
    for start in range(len(mesh.vertices)):
        if seen[start]:
            continue
        stack = [start]
        seen[start] = True
        group = []
        while stack:
            v = stack.pop()
            group.append(v)
            for w in adj[v]:
                if not seen[w]:
                    seen[w] = True
                    stack.append(w)
        if not 20 <= len(group) <= 60:
            continue
        on_clavicle = all(
            any(g.group in clavicles and g.weight > 0.99
                for g in mesh.vertices[v].groups)
            for v in group)
        if not on_clavicle:
            continue
        middle = Vector((0.0, 0.0, 0.0))
        for v in group:
            middle += mesh.vertices[v].co
        middle /= len(group)
        for side, joint in joints.items():
            if (middle - joint).length < 6.0:
                points[side] = (group, middle, joint)
                break
    return points


def main(argv):
    blend, out = argv[0], argv[1]
    os.makedirs(out, exist_ok=True)
    # Two axes, because they answer different questions. Scaling about the
    # joint is a smaller collar built in the same place. Dropping it further is
    # the same collar built lower: its dome goes behind the pad while its bulk
    # stays in the armpit, where the gap is.
    # A candidate is either scale:drop:cut (the whole ball shrunk, moved down,
    # or cut off) or sx:sy:sz:drop (the ball squashed along the body's own
    # axes). The second is for shaping it to the plates rather than shrinking
    # it, which the first three cannot do without reopening the socket.
    candidates = [(1.0, 0.0, 9.9), (1.0, 0.0, 1.5), (1.0, 0.0, 0.5), (1.0, 0.0, -0.5)]
    if len(argv) > 2 and argv[2].strip():
        candidates = [tuple(float(n) for n in pair.split(":"))
                      for pair in argv[2].split(",")]
    for candidate in candidates:
        if len(candidate) == 4:
            sx, sy, sz, drop = candidate
            scale, cut = 1.0, 9.9
        else:
            scale, drop, cut = candidate
            sx = sy = sz = scale
        bpy.ops.wm.open_mainfile(filepath=blend)
        obj = next(o for o in bpy.data.objects if o.type == "MESH")
        armature = next(o for o in bpy.data.objects if o.type == "ARMATURE")
        points = collar_points(obj, armature)
        if len(points) != 2:
            print("candidate %s: found %d collar(s), not 2 - skipped"
                  % (candidate, len(points)))
            continue
        probe = bpy.data.materials.new("collar probe")
        probe.use_nodes = True
        nodes = probe.node_tree.nodes
        nodes.clear()
        emit = nodes.new("ShaderNodeEmission")
        emit.inputs[0].default_value = (1.0, 0.0, 1.0, 1.0)
        emit.inputs[1].default_value = 1.0
        out_node = nodes.new("ShaderNodeOutputMaterial")
        probe.node_tree.links.new(emit.outputs[0], out_node.inputs[0])
        index = len(obj.data.materials)
        obj.data.materials.append(probe)
        moving = []
        down = Vector((0.0, 0.0, -drop))
        for side, (group, middle, joint) in points.items():
            for v in group:
                mesh_vert = obj.data.vertices[v]
                offset = mesh_vert.co - joint
                mesh_vert.co = joint + Vector((offset.x * sx, offset.y * sy,
                                               offset.z * sz)) + down
                moving.append(v)
        # The top of the ball is what stands above the pad at rest. Cutting it
        # off leaves the bulk at the joint - where the gap opens - and removes
        # the dome. cut is measured above the joint, in object units; 9.9 keeps
        # the whole ball. Both joints sit at the same height on this rig.
        top = max(joint[2] for _g, _m, joint in points.values())
        doomed = []
        for poly in obj.data.polygons:
            if not all(v in moving for v in poly.vertices):
                continue
            poly.material_index = index
            if cut < 9.0:
                peak = max(obj.data.vertices[v].co[2] for v in poly.vertices)
                if peak > top + cut:
                    doomed.append(poly.index)
        if doomed:
            import bmesh
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            bm.verts.ensure_lookup_table()
            bm.faces.ensure_lookup_table()
            faces = [bm.faces[i] for i in doomed]
            bmesh.ops.delete(bm, geom=faces, context="FACES")
            bm.to_mesh(obj.data)
            bm.free()
            print("cut %0.1f above the joint: removed %d face(s)" % (cut, len(doomed)))
        scene = bpy.context.scene
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = 8
        scene.render.resolution_x, scene.render.resolution_y = RES
        scene.render.film_transparent = True
        camera = bpy.data.objects.new("sweep camera", bpy.data.cameras.new("sweep"))
        scene.collection.objects.link(camera)
        camera.data.type = "ORTHO"
        camera.data.ortho_scale = ORTEO
        lamp = bpy.data.objects.new("sweep lamp", bpy.data.lights.new("sweep", "SUN"))
        scene.collection.objects.link(lamp)
        lamp.data.energy = 4.0
        angle = math.radians(45.0)
        camera.location = (CAM_DIST * math.sin(angle), -CAM_DIST * math.cos(angle), CAM_Z)
        camera.rotation_euler = Euler((math.radians(90), 0, angle))
        scene.camera = camera
        tag = "%03d-%03d-%03d-%02d" % (round(sx * 100), round(sy * 100),
                                       round(sz * 100), round(drop * 10))
        saved = os.path.join(out, "cand-%s.blend" % tag)
        bpy.ops.wm.save_as_mainfile(filepath=saved)
        scene.render.filepath = os.path.join(out, "rest-%s.png" % tag)
        bpy.ops.render.render(write_still=True)
        for side, sign in (("l", 1.0), ("r", -1.0)):
            bone = armature.pose.bones["bip01 %s upperarm" % side]
            head = bone.matrix.translation.copy()
            bone.matrix = (Matrix.Translation(head)
                           @ Matrix.Rotation(math.radians(80 * sign), 4, "X")
                           @ Matrix.Translation(-head)) @ bone.matrix
        for side in ("l", "r"):
            bone = armature.pose.bones["bip01 %s forearm" % side]
            head = bone.matrix.translation.copy()
            bone.matrix = (Matrix.Translation(head)
                           @ Matrix.Rotation(math.radians(60), 4, "Y")
                           @ Matrix.Translation(-head)) @ bone.matrix
        bpy.context.view_layer.update()
        bpy.context.view_layer.update()
        scene.render.filepath = os.path.join(out, "posed-%s.png" % tag)
        bpy.ops.render.render(write_still=True)
        print("candidate %s written" % (candidate,))
    return 0


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    sys.exit(main(argv))
