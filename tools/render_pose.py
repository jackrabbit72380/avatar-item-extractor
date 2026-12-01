"""Render the built biped in a pose, so the result can be looked at.

The build stands the armour in Halo's rest pose and the numbers only say how
much edges stretch. This opens the .blend the build wrote, turns the shoulder
and elbow the way an animation does, and draws the upper body from four sides.

    blender -b --factory-startup --python tools/render_pose.py -- \
        "model.blend" /tmp/shots 90 90 [close]

The joints are turned about their own head in model space, which is what a
joint does, instead of about a bone's local axis that has to be guessed first.

There is no X server, no GPU and no Halo tag viewer on this machine, so every
"does it look right" answer is a picture from here; Cycles draws it on the CPU.
"""

import math
import os
import sys

import bpy
from mathutils import Euler, Matrix


def arguments():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(argv) < 2:
        raise SystemExit("usage: -- <model.blend> <out dir> [shoulder] [elbow]")
    path = argv[0]
    out = argv[1]
    shoulder = float(argv[2]) if len(argv) > 2 else 0.0
    elbow = float(argv[3]) if len(argv) > 3 else 0.0
    rest = argv[4:]
    close = "close" in rest
    legs = "legs" in rest
    hands = "hands" in rest
    shoulders = "shoulders" in rest
    armpit = "armpit" in rest
    chest = "chest" in rest
    pad = "pad" in rest
    colours = "colours" in rest
    hip = next((float(word.split("=")[1]) for word in rest
                if word.startswith("hip=")), 0.0)
    knee = next((float(word.split("=")[1]) for word in rest
                 if word.startswith("knee=")), 0.0)
    return (path, out, shoulder, elbow, close, colours, hip, knee, legs, hands,
            shoulders, armpit, chest, pad)


def clear_pose(armature):
    for bone in armature.pose.bones:
        bone.rotation_mode = "XYZ"
        bone.rotation_euler = Euler((0.0, 0.0, 0.0))
        bone.location = (0.0, 0.0, 0.0)
        bone.scale = (1.0, 1.0, 1.0)


def turn(armature, name, degrees, axis):
    """Turn a joint about its own head, in the model's own space."""
    bone = armature.pose.bones.get(name)
    if bone is None or not degrees:
        return False
    head = bone.matrix.translation.copy()
    spin = Matrix.Rotation(math.radians(degrees), 4, axis)
    about = Matrix.Translation(head) @ spin @ Matrix.Translation(-head)
    bone.matrix = about @ bone.matrix
    bpy.context.view_layer.update()
    return True


BONE_COLOURS = {
    "clavicle": (0.90, 0.20, 0.20),
    "upperarm": (0.20, 0.75, 0.25),
    "forearm": (0.20, 0.40, 0.95),
    "hand": (0.95, 0.85, 0.15),
    "spine": (0.75, 0.30, 0.85),
    "chest": (0.75, 0.30, 0.85),
    "neck": (0.95, 0.55, 0.10),
    "head": (0.95, 0.55, 0.10),
    "pelvis": (0.35, 0.35, 0.35),
    "thigh": (0.20, 0.80, 0.90),
    "calf": (0.20, 0.85, 0.45),
    "foot": (0.95, 0.35, 0.75),
}


def colour_by_bone(objects):
    """Paint every point with the bone that carries it, so a render says
    which plate follows the arm and which stays on the chest."""
    for item in objects:
        if item.type != "MESH":
            continue
        names = {group.index: group.name for group in item.vertex_groups}
        layer = item.data.color_attributes.get("bone")
        if layer is None:
            layer = item.data.color_attributes.new("bone", "FLOAT_COLOR", "POINT")
        for vertex in item.data.vertices:
            best = None
            for entry in vertex.groups:
                if best is None or entry.weight > best.weight:
                    best = entry
            name = names.get(best.group) if best else None
            tint = (0.5, 0.5, 0.5, 1.0)
            for key, value in BONE_COLOURS.items():
                if name and key in name:
                    tint = (value[0], value[1], value[2], 1.0)
                    break
            layer.data[vertex.index].color = tint
        material = bpy.data.materials.get("bone colours")
        if material is None:
            material = bpy.data.materials.new("bone colours")
            material.use_nodes = True
        nodes = material.node_tree.nodes
        nodes.clear()
        out = nodes.new("ShaderNodeOutputMaterial")
        glow = nodes.new("ShaderNodeEmission")
        tint = nodes.new("ShaderNodeVertexColor")
        tint.layer_name = "bone"
        material.node_tree.links.new(tint.outputs["Color"], glow.inputs["Color"])
        material.node_tree.links.new(glow.outputs["Emission"], out.inputs["Surface"])
        item.data.materials.clear()
        item.data.materials.append(material)


def bounds(objects):
    """The deformed mesh, not the object's bound box.

    bound_box is the undeformed mesh, so a posed arm that reaches above the rest
    head is not in it: the camera gets fitted to a box the pose has already
    left, and the hand goes off the top of the frame. A picture of an arm with
    no hand on it is not a picture of a torn model, it is this bug.
    """
    low = [1e9] * 3
    high = [-1e9] * 3
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for item in objects:
        if item.type != "MESH":
            continue
        evaluated = item.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        for vertex in mesh.vertices:
            world = evaluated.matrix_world @ vertex.co
            for axis in range(3):
                low[axis] = min(low[axis], world[axis])
                high[axis] = max(high[axis], world[axis])
        evaluated.to_mesh_clear()
    return low, high


def camera(low, high, degrees, zoom, at):
    from math import cos, radians, sin
    middle = [(low[a] + high[a]) / 2.0 for a in range(3)]
    tall = max(high[2] - low[2], 0.5)
    wide = max(high[0] - low[0], high[1] - low[1], 0.5)
    frame = (bpy.context.scene.render.resolution_x
             / bpy.context.scene.render.resolution_y)
    shot = bpy.data.objects.get("shot")
    if shot is None:
        data = bpy.data.cameras.new("shot")
        shot = bpy.data.objects.new("shot", data)
        bpy.context.scene.collection.objects.link(shot)
    shot.data.type = "ORTHO"
    # A portrait frame gives ortho_scale to the height, so a span that is wider
    # than the frame is tall needs the scale raised by the frame's own ratio -
    # otherwise a raised arm is cut off at the side of the picture.
    shot.data.ortho_scale = max(tall, wide / frame) * zoom
    spot = [middle[0], middle[1], low[2] + tall * at]
    reach = tall * 3.0
    angle = radians(degrees)
    shot.location = (spot[0] + reach * sin(angle),
                     spot[1] - reach * cos(angle),
                     spot[2])
    shot.rotation_euler = Euler((radians(90), 0.0, angle))
    bpy.context.scene.camera = shot


def light():
    lamp = bpy.data.objects.get("sun")
    if lamp is None:
        data = bpy.data.lights.new("sun", "SUN")
        lamp = bpy.data.objects.new("sun", data)
        bpy.context.scene.collection.objects.link(lamp)
    lamp.data.energy = 4.0
    lamp.rotation_euler = Euler((math.radians(50), 0.0, math.radians(40)))


def main():
    args = arguments()
    (path, out, shoulder, elbow, close, colours, hip, knee, legs, hands,
     shoulders, armpit, chest, pad) = args
    if hands:
        zoom, at = 0.34, 0.38      # the gloves, where a wrist pinches
    elif shoulders:
        zoom, at = 0.40, 0.80      # chest, collar and the pads on the shoulder
    elif pad:
        zoom, at = 0.22, 0.66      # one shoulder pad, close enough to judge
    elif chest:
        zoom, at = 0.58, 0.66      # both pads, the chest plate and the collar
    elif armpit:
        zoom, at = 0.30, 0.68      # the seam the arm bends at, under the pads
    elif legs:
        zoom, at = 0.52, 0.20      # hips, knees, boots
    elif close:
        zoom, at = 0.78, 0.72
    else:
        zoom, at = 1.15, 0.5
    bpy.ops.wm.open_mainfile(filepath=path)
    os.makedirs(out, exist_ok=True)

    armature = next((item for item in bpy.data.objects
                     if item.type == "ARMATURE"), None)
    if armature is None:
        raise SystemExit("no armature in %s" % path)

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 900
    scene.render.resolution_y = 1100
    world = scene.world or bpy.data.worlds.new("world")
    scene.world = world
    world.use_nodes = True
    back = world.node_tree.nodes["Background"]
    back.inputs[0].default_value = (0.16, 0.18, 0.22, 1.0)
    back.inputs[1].default_value = 1.6

    clear_pose(armature)
    # Mirrored, side by side: turning both the same way swings one arm into the
    # chest, which reads as a tear and is only the pose.
    # The shoulder swings the arm out to the side about the forward axis; the
    # elbow is a hinge about the lateral axis, which is the same axis on both
    # sides. Turning the elbow about the forward axis instead rotates the
    # forearm round its own length, which draws a twist that the skeleton never
    # asks for and that is only the harness.
    for side, sign in (("l", 1.0), ("r", -1.0)):
        turn(armature, "bip01 %s upperarm" % side, shoulder * sign, "X")
    for side in ("l", "r"):
        turn(armature, "bip01 %s forearm" % side, elbow, "Y")
    # Legs are not mirrored about Y: a knee bends forward the same way on both
    # sides. A negative hip angle swings the thigh forward, a positive knee
    # angle folds the calf back, which is the shape of a step.
    for side in ("l", "r"):
        turn(armature, "bip01 %s thigh" % side, hip, "X")
    for side in ("l", "r"):
        turn(armature, "bip01 %s calf" % side, knee, "X")
    bpy.context.view_layer.update()

    if colours:
        colour_by_bone(list(bpy.data.objects))
    low, high = bounds(list(bpy.data.objects))
    light()
    for degrees in (0, 90, 180, 270, 45, 315):
        camera(low, high, degrees, zoom, at)
        scene.render.filepath = os.path.join(
            out, "view-%03d-%03d-%03d-%03d-%03d%s.png"
            % (degrees, int(shoulder), int(elbow), int(hip), int(knee),
               "-bone" if colours else ""))
        bpy.ops.render.render(write_still=True)
        print("wrote", scene.render.filepath)


if __name__ == "__main__":
    main()
