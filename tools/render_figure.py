"""Render the whole built biped, head to boot, in one frame.

Usage:
    blender -b --factory-startup --python tools/render_figure.py -- \
        "model.blend" /tmp/shots [shoulder] [elbow]

This one fits the camera to the whole figure - every mesh piece, head to boots -
and draws it lit, at rest and in a pose, from the front, the side and
three-quarters. tools/render_pose.py is the close-up tool: it zooms on a joint
or a pad on purpose, so its framing is not evidence that the biped is whole.
Pictures that showed no legs or a handless arm were made by fitting the camera
to the object's bound box, which is the undeformed mesh; both tools now measure
the deformed one. The close-up modes of either tool still crop on purpose -
that is what a close-up is - so only an unflagged whole-figure picture is
evidence that the biped is whole.

The joint is turned about its own head in the model's own space, which is what
a joint does, so the pieces below it follow instead of being left behind.
"""
import math
import os
import sys

import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pose_arms import turn_arms


def arguments():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(argv) < 2:
        raise SystemExit("usage: -- <model.blend> <out dir> [shoulder] [elbow]")
    path, out = argv[0], argv[1]
    shoulder = float(argv[2]) if len(argv) > 2 else 0.0
    elbow = float(argv[3]) if len(argv) > 3 else 0.0
    return path, out, shoulder, elbow


def clear_pose(armature):
    for bone in armature.pose.bones:
        bone.rotation_mode = "XYZ"
        bone.rotation_euler = Euler((0.0, 0.0, 0.0))
        bone.location = (0.0, 0.0, 0.0)
        bone.scale = (1.0, 1.0, 1.0)


def turn(armature, name, degrees, axis):
    bone = armature.pose.bones.get(name)
    if bone is None or not degrees:
        return False
    head = bone.matrix.translation.copy()
    spin = Matrix.Rotation(math.radians(degrees), 4, axis)
    bone.matrix = (Matrix.Translation(head) @ spin
                   @ Matrix.Translation(-head)) @ bone.matrix
    bpy.context.view_layer.update()
    return True


def figure_bounds():
    """Every deformed vertex of every mesh piece, in world space.

    An object's bound_box is the undeformed mesh, so a posed arm reaching above
    the rest head is not in it and the camera cuts the hands off at the top of
    the frame. That is what a picture of a model with its arms cut off is: a
    frame that was fitted to the wrong box. This walks the evaluated mesh
    instead.
    """
    low = Vector((1e9, 1e9, 1e9))
    high = Vector((-1e9, -1e9, -1e9))
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for thing in bpy.data.objects:
        if thing.type != "MESH":
            continue
        evaluated = thing.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        for vertex in mesh.vertices:
            point = evaluated.matrix_world @ vertex.co
            low = Vector((min(low[i], point[i]) for i in range(3)))
            high = Vector((max(high[i], point[i]) for i in range(3)))
        evaluated.to_mesh_clear()
    return low, high


def draw(path, low, high, across, name, samples=24):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.render.resolution_x = 620
    scene.render.resolution_y = 1100
    scene.render.film_transparent = False
    if scene.world is None:
        scene.world = bpy.data.worlds.new("figure world")
    if scene.world.node_tree is None:
        scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (
        0.32, 0.34, 0.38, 1.0)
    middle = (low + high) * 0.5
    height = max(high.z - low.z, 0.001)
    camera = bpy.data.objects.get("figure camera")
    if camera is None:
        camera = bpy.data.objects.new("figure camera",
                                      bpy.data.cameras.new("figure camera"))
        scene.collection.objects.link(camera)
    camera.data.type = "ORTHO"
    span_x = max(high.x - low.x, high.y - low.y)
    frame = scene.render.resolution_x / scene.render.resolution_y
    camera.data.ortho_scale = max(height, span_x / frame) * 1.08
    angle = math.radians(across)
    reach = 400.0
    camera.location = (middle.x + reach * math.sin(angle),
                       middle.y - reach * math.cos(angle),
                       middle.z)
    camera.rotation_euler = Euler((math.radians(90), 0, angle))
    scene.camera = camera
    scene.render.filepath = os.path.join(path, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("figure: %s  %.0f x %.0f units" % (name, high.x - low.x, height))


def main():
    path, out, shoulder, elbow = arguments()
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=path)
    armature = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    lamp = bpy.data.objects.new("key", bpy.data.lights.new("key", "SUN"))
    bpy.context.scene.collection.objects.link(lamp)
    lamp.data.energy = 3.0
    lamp.rotation_euler = Euler((math.radians(55), math.radians(15),
                                 math.radians(35)))
    fill = bpy.data.objects.new("fill", bpy.data.lights.new("fill", "SUN"))
    bpy.context.scene.collection.objects.link(fill)
    fill.data.energy = 1.2
    fill.rotation_euler = Euler((math.radians(70), 0, math.radians(200)))
    clear_pose(armature)
    bpy.context.view_layer.update()
    low, high = figure_bounds()
    print("figure: %d mesh object(s), x %.1f-%.1f  y %.1f-%.1f  z %.1f-%.1f"
          % (sum(1 for o in bpy.data.objects if o.type == "MESH"),
             low.x, high.x, low.y, high.y, low.z, high.z))
    for across, label in ((90, "rest front"), (45, "rest quarter"),
                          (0, "rest side")):
        draw(out, low, high, across, "figure-" + label.replace(" ", "-"))
    # The shoulder swings the arm out to the side about the forward axis; the
    # elbow bends the forearm forward about the hinge the upper arm carries
    # (tools/pose_arms.py), so the forearm bends like an arm instead of
    # twisting round its own length.
    turn_arms(armature, shoulder, elbow)
    bpy.context.view_layer.update()
    low, high = figure_bounds()
    for across, label in ((90, "posed front"), (45, "posed quarter"),
                          (0, "posed side")):
        draw(out, low, high, across,
             "figure-%s-%gs-%ge" % (label.replace(" ", "-"), shoulder, elbow))


if __name__ == "__main__":
    main()
