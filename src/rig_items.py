"""Rig extracted avatar items onto the Halo CE skeleton and FP arms.

Runs inside Blender (``blender --background --python rig_items.py -- ...``).
The two rig files are the ones Halo CE itself ships: the 19-bone ``bip01``
biped and the 37-bone ``frame`` first-person arms. Point this script at them
and at an ``extracted`` folder made by Extract-AvatarItem; it merges the item
geometry, fits it to the biped, skins it without any hand work, and writes a
.blend, an .fbx and Halo's own .jms text model.

Nothing here asks a question. Missing parts come from whatever the item itself
does not cover: the base body, hands and head are taken from the catalogue's
body items when one is present, and left absent when it is not.

Usage:
    blender -b --python rig_items.py -- --items extracted --rig "master chief skeleton.blend"
        [--fp "fp arms.blend"] [--out rigged] [--no-fbx] [--no-jms] [--name NAME]
        [--port "MyAvatar.glb"] [--port-pose "MyAvatar_arms_down.glb"]
        [--keep-shape] [--eyes-forward]

``--port`` takes an avatar exported by 360sona and puts its body under the item:
the head, the face and the patch of neck an item like the Marine armour leaves
bare. The item itself is untouched - its geometry, UVs, masks and decal are the
ones its container gave, and the export's own copy of the item is left out.
"""

import json
import math
import os
import shutil
import struct
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

# Blender does not put the script's folder on the path, and the pose maths lives
# next to this file because the carrier ships src/ and nothing else.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import halo_pose
import hek_scripts
import shader_guard
from mathutils import Matrix, Quaternion, Vector, kdtree

# The .jms is positional and carries no section markers, so one wrong count shifts
# everything after it and the file still reads as text. It is checked as it is
# written, by the same reading tool.exe has to do, so a broken export is caught
# here instead of at compile time.
try:
    from jms_check import (BIPED_NODE_CHECKSUM, BIPED_NODES,
                           BIPED_NODE_ORDER, check_jms, fp_arm_node_problem)
except ImportError:  # run from somewhere that has not put this folder on the path
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from jms_check import (BIPED_NODE_CHECKSUM, BIPED_NODES,
                           BIPED_NODE_ORDER, check_jms, fp_arm_node_problem)

# The avatar's own body comes from a .glb, read without bpy so the reading and
# the choosing can be tested on their own. The TIFF writer is extraction's own,
# because Blender's Python has no Pillow and the HEK maps are the same format.
try:
    import face_eyes
    import glb_model
    from extract_items import organise, tiff_bytes
except ImportError:  # run from somewhere that has not put this folder on the path
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import face_eyes
    import glb_model
    from extract_items import organise, tiff_bytes

# The biped is authored in Halo units: 100 units is a metre (0.03048 m each),
# so a 1.83 m figure stands 60 units tall with its feet on z = 0.
HALO_UNITS_PER_METRE = 100.0 / 3.048

# The biped's arms. They are the seam the first-person set is cut on: Halo's
# in-game hands are their own model, and the fingers exist nowhere else.
# The arms proper: shoulder to hand, the bones Halo's first-person rig has.
ARM_BONES = (
    "bip01 l upperarm", "bip01 l forearm", "bip01 l hand",
    "bip01 r upperarm", "bip01 r forearm", "bip01 r hand",
)

# Shoulder armour hangs off the clavicles, and Halo's own first-person arms
# carry their shoulder pads, so a shell that is mostly on a clavicle is arm
# armour too. Halo's rig has no clavicle to give it, so it rides the upper arm -
# the bone that moves the shoulder - and stays on the shoulder where it belongs.
SHOULDER_BONES = {
    "bip01 l clavicle": "bip01 l upperarm",
    "bip01 r clavicle": "bip01 r upperarm",
}
ARM_WEIGHTS = ARM_BONES + tuple(SHOULDER_BONES)

# How much of a vertex has to belong to the arms before it is part of them. The
# body is skinned by distance, so every plate near a shoulder carries some arm
# weight; without a floor, one arm bone's 15% share dragged whole torso plates
# into the first-person set, where they hung scattered around the arm.
ARM_SHARE = 0.5
# Stamped into the log, report.txt and every READ ME block, so a file on disk
# can say which build made it instead of being guessed at from its contents.
VERSION = "391"
BUILD = (
    "the armpits have no see-through hole at 80/60: the sleeve's lower "
    "inboard wall hangs down into the armpit at rest, hidden behind the "
    "shoulder pad and beside the chest - up to 3.0 units lower, full from "
    "z 46.0 to 51.5, fading out by z 54.0 and nothing below z 45.2 or "
    "outboard of |y| 9.5 - so the cloth held on the chest still "
    "covers the chest's armhole ring when the shoulder is out 80 degrees "
    "and the elbow bent 60: the side-view hole reads 0.00 left / 0.00 right "
    "(v390 read 2.78 / 2.84; the armpit-close bar is now 0.00); the armpit "
    "cloth worst edge stays x5.626 (23 edges over x3.00, 0 over x6.0) and "
    "every other edge reads x1.109; the sleeve's mouth ring, the pads at "
    "their arms-down place, the rest of the weights, the skeleton, UVW, fp "
    "arms, scripts, shaders and maps are v390's")

# Tool reads a model's LOD from the last word of the .jms file name, and only
# the superhigh LOD's markers reach the compiled gbxmodel. A name with no LOD
# word leaves that to Tool's own default, which nothing documents as superhigh,
# so the word is always written. Tool takes it back off, and the permutation
# keeps the name in front of it ("UNSC Marine Armor", "UNSC Marine Armor - fp
# arms") - the tag is still named after the source folder.
MODEL_LOD = "superhigh"

# How far the thumb guard's chain is carried back into the palm, in Halo units -
# about the length of the thumb's own base bone. The guard sits proud of the
# palm and Halo's thumb bone runs outside it, so a guard weighted wholly to the
# thumb swings off the hand when the thumb bends, and one weighted wholly to the
# hand leaves the thumb dead. Carrying the chain back lets the palm own the
# guard's root, and because it is one chain the guard still takes two weights a
# vertex - a .jms carries two, and dropping one of a pair is what tore the plate.
SEAT_REACH = 1.2

# How far past Halo's own fingertips an arm's end is laid, in Halo units. A
# glove that stops exactly at a finger bone's tip leaves that tip standing out
# of the end of the finger, so the glove gets a little room to enclose it.
FINGER_MARGIN = 0.6

# Which bones deform what, by Blender bone name. Used for the fallback skin.
DEFORM_BONES = (
    "bip01 pelvis", "bip01 spine", "bip01 spine1", "bip01 neck", "bip01 head",
    "bip01 l clavicle", "bip01 l upperarm", "bip01 l forearm", "bip01 l hand",
    "bip01 r clavicle", "bip01 r upperarm", "bip01 r forearm", "bip01 r hand",
    "bip01 l thigh", "bip01 l calf", "bip01 l foot",
    "bip01 r thigh", "bip01 r calf", "bip01 r foot",
)

# A Halo biped's model must carry two markers or the engine will not take the
# character: it prints "the biped '<path>' has no 'head' marker" and then the
# same for the body. Neither is a per-item decoration - they are where Halo
# looks for the character's head and torso - so both sit on the biped's own
# bones, at the bone's own pivot and with its own orientation. Nothing is
# invented: the marker is the joint.
BIPED_MARKERS = (
    ("head", "bip01 head"),
    ("body", "bip01 spine1"),
)


# The NXE avatar skeleton, the 71 joints the 2008 editor's executable carries
# (its SKELETON_NXE table, decoded). Each entry is
# (parent, x, y, z, quaternion x, y, z, w): model space, y up, metres, in the
# bind pose - a T-pose whose arms run out along x. Feet sit at y = 0.0185.
NXE_JOINTS = (
    (255, 0.0000, 0.7552, -0.0087, 0.0000, 0.0000, 0.0000, 1.0000),  # 0
    (0, 0.0000, 0.7552, -0.0087, 0.0000, 0.0000, 0.0000, 1.0000),  # 1
    (0, 0.0901, 0.6479, 0.0000, 0.0000, 0.0000, 0.0000, 1.0000),  # 2
    (0, -0.0901, 0.6479, 0.0000, 0.0000, 0.0000, 0.0000, 1.0000),  # 3
    (0, 0.0000, 0.7858, -0.0087, 0.0000, 0.0000, 0.0000, 1.0000),  # 4
    (1, 0.0000, 0.8470, -0.0164, 0.0000, 0.0000, 0.0000, 1.0000),  # 5
    (2, 0.0901, 0.3792, -0.0130, 0.0000, 0.0000, 0.0000, 1.0000),  # 6
    (2, 0.0901, 0.5136, -0.0065, 0.0000, 0.0000, 0.0000, 1.0000),  # 7
    (3, -0.0901, 0.3792, -0.0130, 0.0000, 0.0000, 0.0000, 1.0000),  # 8
    (3, -0.0901, 0.5136, -0.0065, 0.0000, 0.0000, 0.0000, 1.0000),  # 9
    (1, 0.0000, 0.8164, -0.0138, 0.0000, 0.0000, 0.0000, 1.0000),  # 10
    (6, 0.0959, 0.1195, -0.0384, 0.0000, 0.0000, 0.0000, 1.0000),  # 11
    (5, 0.0074, 0.9694, -0.0021, 0.0000, 0.0000, 0.0000, 1.0000),  # 12
    (6, 0.0930, 0.2494, -0.0257, 0.0000, 0.0000, 0.0000, 1.0000),  # 13
    (5, 0.0000, 1.0208, -0.0352, 0.0000, 0.0000, 0.0000, 1.0000),  # 14
    (8, -0.0959, 0.1195, -0.0384, 0.0000, 0.0000, 0.0000, 1.0000),  # 15
    (5, -0.0074, 0.9694, -0.0021, 0.0000, 0.0000, 0.0000, 1.0000),  # 16
    (8, -0.0930, 0.2494, -0.0257, 0.0000, 0.0000, 0.0000, 1.0000),  # 17
    (5, 0.0000, 0.8904, -0.0211, 0.0000, 0.0000, 0.0000, 1.0000),  # 18
    (14, -0.0000, 1.1391, -0.0124, 0.0000, 0.0000, 0.0000, 1.0000),  # 19
    (12, 0.1250, 0.9695, -0.0300, 0.0000, 0.0000, 0.0000, 1.0000),  # 20
    (11, 0.1037, 0.0185, 0.0959, 0.0000, 0.0000, 0.0000, 1.0000),  # 21
    (16, -0.1250, 0.9695, -0.0300, 0.0000, 0.0000, 0.0000, 1.0000),  # 22
    (15, -0.1037, 0.0185, 0.0959, 0.0000, 0.0000, 0.0000, 1.0000),  # 23
    (14, -0.0000, 1.0602, -0.0276, 0.0000, 0.0000, 0.0000, 1.0000),  # 24
    (20, 0.2946, 0.9655, -0.0294, 0.0000, 0.0000, 0.0000, 1.0000),  # 25
    (20, 0.2098, 0.9675, -0.0297, 0.0000, 0.0000, 0.0000, 1.0000),  # 26
    (20, 0.1250, 0.9695, -0.0300, 0.0000, 0.0000, 0.0000, 1.0000),  # 27
    (22, -0.2946, 0.9655, -0.0294, 0.0000, 0.0000, 0.0000, 1.0000),  # 28
    (22, -0.2098, 0.9675, -0.0297, 0.0000, 0.0000, 0.0000, 1.0000),  # 29
    (22, -0.1250, 0.9695, -0.0300, 0.0000, 0.0000, 0.0000, 1.0000),  # 30
    (25, 0.3974, 0.9631, -0.0279, 0.0000, 0.0000, 0.0000, 1.0000),  # 31
    (25, 0.3717, 0.9637, -0.0283, 0.0000, 0.0000, 0.0000, 1.0000),  # 32
    (25, 0.4488, 0.9618, -0.0271, 0.0000, 0.0000, 0.0000, 1.0000),  # 33
    (28, -0.3974, 0.9631, -0.0279, 0.0000, 0.0000, 0.0000, 1.0000),  # 34
    (28, -0.3717, 0.9637, -0.0283, 0.0000, 0.0000, 0.0000, 1.0000),  # 35
    (28, -0.4488, 0.9618, -0.0271, 0.0000, 0.0000, 0.0000, 1.0000),  # 36
    (33, 0.5572, 0.9332, 0.0153, 0.0000, 0.0000, 0.0000, 1.0000),  # 37
    (33, 0.5590, 0.9343, -0.0159, 0.0000, 0.0000, 0.0000, 1.0000),  # 38
    (33, 0.5523, 0.9312, -0.0457, 0.0000, 0.0000, 0.0000, 1.0000),  # 39
    (33, 0.5391, 0.9268, -0.0737, 0.0000, 0.0000, 0.0000, 1.0000),  # 40
    (33, 0.5228, 0.7769, -0.0271, 0.0000, 0.0000, 0.0000, 1.0000),  # 41
    (33, 0.5598, 0.8508, -0.0271, 0.0000, 0.0000, 0.0000, 1.0000),  # 42
    (33, 0.4488, 0.9618, -0.0172, 0.0000, 0.0000, 0.0000, 1.0000),  # 43
    (36, -0.5572, 0.9332, 0.0153, 0.0000, 0.0000, 0.0000, 1.0000),  # 44
    (36, -0.5590, 0.9343, -0.0159, 0.0000, 0.0000, 0.0000, 1.0000),  # 45
    (36, -0.5523, 0.9312, -0.0457, 0.0000, 0.0000, 0.0000, 1.0000),  # 46
    (36, -0.5391, 0.9268, -0.0737, 0.0000, 0.0000, 0.0000, 1.0000),  # 47
    (36, -0.5228, 0.7769, -0.0271, 0.0000, 0.0000, 0.0000, 1.0000),  # 48
    (36, -0.5598, 0.8508, -0.0271, 0.0000, 0.0000, 0.0000, 1.0000),  # 49
    (36, -0.4488, 0.9618, -0.0172, 0.0000, 0.0000, 0.0000, 1.0000),  # 50
    (37, 0.6041, 0.9332, 0.0157, 0.0000, 0.0000, 0.0000, 1.0000),  # 51
    (38, 0.6087, 0.9343, -0.0160, 0.0000, 0.0000, 0.0000, 1.0000),  # 52
    (39, 0.6000, 0.9312, -0.0461, 0.0000, 0.0000, 0.0000, 1.0000),  # 53
    (40, 0.5794, 0.9268, -0.0741, 0.0000, 0.0000, 0.0000, 1.0000),  # 54
    (43, 0.5142, 0.9246, 0.0323, 0.0000, 0.0000, 0.0000, 1.0000),  # 55
    (44, -0.6041, 0.9332, 0.0157, 0.0000, 0.0000, 0.0000, 1.0000),  # 56
    (45, -0.6087, 0.9343, -0.0160, 0.0000, 0.0000, 0.0000, 1.0000),  # 57
    (46, -0.6000, 0.9312, -0.0461, 0.0000, 0.0000, 0.0000, 1.0000),  # 58
    (47, -0.5794, 0.9268, -0.0741, 0.0000, 0.0000, 0.0000, 1.0000),  # 59
    (50, -0.5142, 0.9246, 0.0323, 0.0000, 0.0000, 0.0000, 1.0000),  # 60
    (51, 0.6379, 0.9332, 0.0157, 0.0000, 0.0000, 0.0000, 1.0000),  # 61
    (52, 0.6439, 0.9343, -0.0160, 0.0000, 0.0000, 0.0000, 1.0000),  # 62
    (53, 0.6345, 0.9312, -0.0461, 0.0000, 0.0000, 0.0000, 1.0000),  # 63
    (54, 0.6090, 0.9268, -0.0741, 0.0000, 0.0000, 0.0000, 1.0000),  # 64
    (55, 0.5463, 0.9072, 0.0518, 0.0000, 0.0000, 0.0000, 1.0000),  # 65
    (56, -0.6379, 0.9332, 0.0157, 0.0000, 0.0000, 0.0000, 1.0000),  # 66
    (57, -0.6439, 0.9343, -0.0160, 0.0000, 0.0000, 0.0000, 1.0000),  # 67
    (58, -0.6345, 0.9312, -0.0461, 0.0000, 0.0000, 0.0000, 1.0000),  # 68
    (59, -0.6090, 0.9268, -0.0741, 0.0000, 0.0000, 0.0000, 1.0000),  # 69
    (60, -0.5463, 0.9072, 0.0518, 0.0000, 0.0000, 0.0000, 1.0000),  # 70
)


def nxe_armature(name="NXE skeleton"):
    """Build the 71-joint NXE skeleton, its soles on the avatar floor (y = 0)."""
    data = bpy.data.armatures.new(name)
    rig = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    sole = min(joint[2] for joint in NXE_JOINTS)
    bones = []
    for index, (parent, x, y, z, qx, qy, qz, qw) in enumerate(NXE_JOINTS):
        bone = data.edit_bones.new("nxe %02d" % index)
        bone.head = (x, y - sole, z)
        # Every bind rotation in this table is the identity, so the tail comes
        # from the first child that is not sitting on the joint.
        bone.tail = bone.head + (Quaternion((qw, qx, qy, qz))
                                 @ Vector((0.0, 0.04, 0.0)))
        bones.append(bone)
    for index, (parent, _x, _y, _z, _qx, _qy, _qz, _qw) in enumerate(NXE_JOINTS):
        if 0 <= parent < len(bones):
            bones[index].parent = bones[parent]
            bones[index].use_connect = False
    for index, entry in enumerate(NXE_JOINTS):
        head = bones[index].head
        children = [bones[child].head for child, other in enumerate(NXE_JOINTS)
                    if other[0] == index]
        if not children:
            continue
        farthest = max(children, key=lambda point: (point - head).length)
        if (farthest - head).length > 0.005:
            bones[index].tail = farthest
    bpy.ops.object.mode_set(mode="OBJECT")
    log("NXE skeleton: %d joints" % len(rig.data.bones))
    return rig


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parsed = {"items": "extracted", "rig": None, "fp": None, "out": "rigged",
              "fbx": True, "jms": True, "name": None, "port": None,
              "port_pose": None,
              "keep_shape": False, "eyes_forward": True, "stand": True,
              "limbs": False, "tag_prefix": True}
    index = 0
    while index < len(argv):
        word = argv[index]
        if word in ("--items", "--rig", "--fp", "--out", "--name", "--port",
                    "--port-pose"):
            parsed["port_pose" if word == "--port-pose" else word[2:]] = \
                argv[index + 1]
            index += 2
        elif word == "--no-fbx":
            parsed["fbx"] = False
            index += 1
        elif word == "--no-jms":
            parsed["jms"] = False
            index += 1
        elif word == "--keep-shape":
            parsed["keep_shape"] = True
            index += 1
        elif word == "--stand":
            parsed["stand"] = True
            index += 1
            index += 1
        elif word == "--t-pose":
            parsed["stand"] = False
            index += 1
        elif word == "--fit-limbs":
            parsed["limbs"] = True
            index += 1
        elif word == "--eyes-forward":
            parsed["eyes_forward"] = True
            index += 1
        elif word == "--tag-prefix":
            parsed["tag_prefix"] = True
            index += 1
        elif word == "--plain-tags":
            parsed["tag_prefix"] = False
            index += 1
        else:
            index += 1
    return parsed


# Whether a shader tag is asked for by its bare name or with the item in front.
# tool.exe matches the name character for character against a tag's own name, so
# the two spellings are two different tags: an item that asks for "<item> body"
# draws WHITE where only a tag called "body" exists, and the other way round.
# The item's name in front is the default, because it is unique across a tags
# folder that may hold several items; --plain-tags asks for "body" and "face"
# alone, for a set of tags already named that way.
TAG_PREFIX = [True]


def tag_name(stem, part):
    """The name this model asks tool.exe for: "face", or "<item> face".

    Lower case, always: a Halo tag path carries none - the HEK's own guide says
    "always use lower-case names" - and this string is a tag's name, not a
    label. tool.exe looks the shader up by the name the .jms spells, so a model
    that asks for "UNSC Marine Armor face" is asking for a tag with capitals in
    it, and a tags folder holding "unsc marine armor face.shader_model" answers
    that with the empty shader - the white surface. The item's title keeps its
    capitals everywhere else (folders, files, the .blend); only the shader name
    drops them.
    """
    if TAG_PREFIX[0]:
        return ("%s %s" % (stem, part)).lower()
    return part.lower()


# The carrier .bat streams every [rig] line as Blender writes it, so the
# percentage below is what a player watches while a body is skinned. Python
# buffers a pipe in blocks, so without the flush the numbers would arrive all at
# once at the end - a counter that only counts after the wait is over.
_PROGRESS = [0.0]


def log(message):
    print("[rig] %s" % message, flush=True)


def progress(share, message):
    """Where the run has got to, for the window that is waiting on it.

    Every item's rigging is one share of the whole pass, so a folder of twenty
    items counts through 0-100 once rather than twenty times, and the same
    number says the same thing however many items there are. The skinning is
    most of the time - the tear search runs thirteen whole-body poses - so it
    owns the middle of each item's share and the number moves while it works.
    """
    _PROGRESS[0] = max(0.0, min(1.0, share))
    print("[rig] %3d%%  %s" % (int(round(_PROGRESS[0] * 100.0)), message),
          flush=True)


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def append_from(path, wanted_types=None):
    """Append every object of a rig file into the current scene."""
    if not path or not os.path.exists(path):
        return []
    with bpy.data.libraries.load(path, link=False) as (source, target):
        target.objects = [name for name in source.objects]
    added = []
    for object_data in target.objects:
        if object_data is None:
            continue
        if wanted_types and object_data.type not in wanted_types:
            continue
        bpy.context.scene.collection.objects.link(object_data)
        added.append(object_data)
    return added


def biped_armature(objects):
    for object_data in objects:
        if object_data.type == "ARMATURE":
            # Halo's own biped, kept at Halo's own proportions - its bones must
            # stay where the animation expects them. On a 360sona body, whose
            # head is large and whose legs are short, that leaves some bones
            # outside the silhouette: opened in Blender they drew as solid
            # octahedra over the armour, which reads as broken geometry rather
            # than a skeleton. Drawn as sticks and not in front, the body covers
            # the bones that are inside it and the rest reads as the rig it is.
            object_data.data.display_type = "STICK"
            object_data.show_in_front = False
            return object_data
    return None


# ------------------------------------------------------------------ the items

def catalogue_items(items_dir):
    """Every parsed model in the catalogue, in catalogue order."""
    path = os.path.join(items_dir, "catalogue.json")
    if not os.path.exists(path):
        log("no catalogue.json in %s" % items_dir)
        return []
    with open(path, "r", encoding="utf-8") as handle:
        catalogue = json.load(handle)
    found = []
    for record in catalogue.get("items", []):
        model = record.get("model") or {}
        obj = record.get("obj")
        if not model.get("parses") or not obj:
            continue
        full = os.path.join(items_dir, obj.replace("/", os.sep))
        if os.path.exists(full):
            found.append((record, full))
    log("%d of %d catalogue items have geometry"
        % (len(found), len(catalogue.get("items", []))))
    return found


def bind_decal(object_data):
    """Show the item with its decal in Blender: bind the blended map.

    Extraction writes `<item> base map + decal.png` beside the item's own map:
    the base map with the decal blended over it by its own alpha, which is the
    form Halo CE can show - shader_model has one colour layer and no second
    texture to blend at run time. The .obj names the plain map, because the OBJ
    carries what the pack stores; the blend is what puts the decal on the item a
    person opens, and the plain map stays beside it untouched. Both files are in
    every folder - Blender, Max and both HEK bitmaps folders - so the shader can
    be pointed at either.
    """
    bound = 0
    for material in object_data.data.materials:
        if material is None or not getattr(material, "use_nodes", False):
            continue
        tree = getattr(material, "node_tree", None)
        if not tree:
            continue
        for node in tree.nodes:
            image = getattr(node, "image", None)
            if image is None:
                continue
            path = bpy.path.abspath(image.filepath) if image.filepath else ""
            if not path.lower().endswith(" base map.png"):
                continue
            candidate = path[:-len("base map.png")] + "base map + decal.png"
            if not os.path.exists(candidate):
                continue
            fresher = bpy.data.images.load(candidate, check_existing=True)
            if fresher is image:
                continue
            node.image = fresher
            bound += 1
    if bound:
        log("decal: bound <item> base map + decal.png in %d material(s)"
            % bound)
    return bound


def repainted_share(base, blended, step=3):
    """How much of a base map the decal blend repaints, as a share of its texels.

    Kept for measurement only. The blend is now the item's own paint (the
    Marine armour's decal is its camouflage layer and its badges, read in the
    set its record names and carried across the geometry onto the base map's
    set), so it changes about two fifths of the sheet by more than 15/255 and
    that is the item, not a fault. v343..v370 refused a blend over 25% because
    the blend of that time pasted the decal's layout 1:1 onto another one.
    """
    width = int(base.size[0])
    height = int(base.size[1])
    if not width or not height or [int(v) for v in blended.size] != [width, height]:
        return 0.0
    one = list(base.pixels)
    two = list(blended.pixels)
    count = width * height
    took = len(range(0, count, max(1, step)))
    changed = 0
    for index in range(0, count, max(1, step)):
        at = index * 4
        if max(abs(one[at + k] - two[at + k]) for k in range(3)) > 0.06:
            changed += 1
    return changed / float(took) if took else 0.0


def prepare(object_data):
    """Make the item open correctly: smooth shading, images inside the file.

    The OBJ carries per-vertex normals and `s 1`, but an importer can still bring
    the faces in flat, and a faceted garment reads as a shading bug rather than
    as the item. Shading is therefore set here as well.

    The colour image is packed into the .blend for the same reason: an unpacked
    image is a broken link the moment the file is moved on its own, and the item
    then opens white with no colour at all.
    """
    bind_decal(object_data)
    mesh_data = object_data.data
    for polygon in mesh_data.polygons:
        polygon.use_smooth = True
    packed = 0
    for material in mesh_data.materials:
        if material is None or not getattr(material, "use_nodes", False):
            continue
        tree = getattr(material, "node_tree", None)
        if not tree:
            continue
        for node in tree.nodes:
            image = getattr(node, "image", None)
            if image is None or getattr(image, "packed_file", None):
                continue
            try:
                image.pack()
                packed += 1
            except (RuntimeError, AttributeError):
                pass
    log("prepared %s: smooth shading, %d image(s) packed"
        % (object_data.name, packed))


def apply_uv_sets(object_data, record):
    """Every UV set the item declares, as a named layer on the mesh.

    An OBJ carries one texture coordinate per corner, so the import brings in
    only the set the item binds its first texture slot to. The extractor writes
    the remaining sets into the catalogue, and they become real UV layers here -
    uv0, uv1, uv2 - so a map that belongs on a later set has somewhere to go.
    """
    layers = object_data.data.uv_layers
    if layers.active:
        layers.active.name = "uv0"
    # A UV set is one coordinate per point, so a corner takes the coordinate
    # of the point it stands on. Read by corner position instead, a set lands
    # on the wrong points as soon as the mesh has more corners than points.
    point_of = [loop.vertex_index for loop in object_data.data.loops]
    added = 0
    for index, pairs in enumerate(record.get("uv_sets") or [], 1):
        layer = layers.new(name="uv%d" % index)
        for corner, point in enumerate(point_of):
            if point < len(pairs):
                layer.data[corner].uv = (pairs[point][0], pairs[point][1])
        added += 1
    if added:
        log("%s: %d UV set(s) added (%s)"
            % (object_data.name, added,
               ", ".join(layer.name for layer in layers)))
    # uv0 is the set the base colour names, exactly as the model stores it.
    # On the Marine armour that set repeats the 256x128 sheet at whole-tile
    # offsets (u -3.63..3.96, v -3.00..4.63); no triangle crosses a tile edge
    # (0 of 4,876), so wrapping a corner into 0..1 samples the same texel. The
    # layer the .jms writes is then on the sheet in every tool that reads it,
    # whether its sampler wraps or clamps. The set that sits wholly inside
    # 0..1 on this item is a front projection that the figure's outline covers
    # the sheet with; v341 promoted it as the 'in-sheet' set and the suit drew
    # on the wrong panels from then until v370.
    base = layers.get("uv0")
    if base is None or not point_of:
        return
    moved = 0
    for corner in range(len(point_of)):
        uv = base.data[corner].uv
        u, v = uv.x - math.floor(uv.x), uv.y - math.floor(uv.y)
        if abs(u - uv.x) > 1e-7 or abs(v - uv.y) > 1e-7:
            base.data[corner].uv = (u, v)
            moved += 1
    if moved:
        log("%s: uv0 wrapped onto the sheet - %d corner(s) stood tiles away "
            "from the tile they sample" % (object_data.name, moved))


def import_obj(path):
    before = set(bpy.data.objects)
    # No axis conversion on import: to_halo_space maps the points itself, so
    # the item's own axes stay exactly as the extractor wrote them.
    bpy.ops.wm.obj_import(filepath=path, up_axis="Y", forward_axis="Y")
    fresh = [object_data for object_data in bpy.data.objects if object_data not in before]
    meshes = [object_data for object_data in fresh if object_data.type == "MESH"]
    log("imported %s (%s)"
        % (os.path.basename(path),
           ", ".join("%d verts" % len(item.data.vertices) for item in meshes) or "no mesh"))
    return meshes


def name_item_materials(meshes, bitmap):
    r"""The item's own materials carry the name of the bitmap they wrap.

    The .mtl the extractor writes names one material per triangle batch -
    ``batch_0``, ``batch_1`` - because that is what those triangles are in the
    file. A .jms carries no other link to a shader: tool.exe reads a material
    name and looks for a ``shader_model`` called after it, so a material left as
    ``batch_0`` asks for a shader named after the importer's batch number, and
    the empty one tool offers to make for it lands in the root of ``tags\``
    under that name. Named after its own bitmap, the shader a user makes is
    called what the map it wraps is called: `<item> base map` for the item's
    surface, `<item> face` and `<item> body` for the ported sheets. The spaces
    stay in the name - a .jms material is a tab-separated field, and Halo's own
    materials carry spaces (`ring dusk` in the HEK's own skybox guide) - so the
    name in the .jms is the name of the .bitmap. An item in several batches
    keeps them apart with the batch number, `<bitmap> 0` and `<bitmap> 1`,
    because each material still needs a shader of its own.
    """
    batches = []
    for object_data in meshes:
        for slot in object_data.material_slots:
            material = slot.material
            if material is None or any(material is seen for _, seen in batches):
                continue
            tail = material.name[len("batch_"):]
            if material.name.startswith("batch_") and tail.isdigit():
                batches.append((int(tail), material))
    if not batches:
        return []
    batches.sort(key=lambda pair: pair[0])
    several = len(batches) > 1
    named = []
    for index, material in batches:
        was = material.name
        # Lower case, because this name is the shader tag's name: tool.exe
        # finds the tag by the spelling in the .jms, and a tag path carries no
        # capitals.
        material.name = (("%s %d" % (bitmap, index) if several else bitmap)
                         .lower())
        named.append("%s (was %s)" % (material.name, was))
    log("item material %s" % ", ".join(named))
    return [material for _, material in batches]


def item_stem(record):
    """The one name this item is written under, in every folder.

    Extraction names it once - its title, or extractedN when nothing titles it -
    and the .obj's own name is the fallback for a catalogue written by a build
    that did not record it.
    """
    return record.get("stem") or os.path.splitext(
        os.path.basename(record.get("obj") or record["id"]))[0]


def uv_tris(mesh):
    """A mesh's triangles as (u, v) triples, skipping any a short uv list lacks."""
    uvs = mesh.get("uvs") or []
    out = []
    for triangle in mesh["triangles"]:
        if any(index >= len(uvs) for index in triangle):
            continue
        out.append(tuple(tuple(uvs[index]) for index in triangle))
    return out


def skull_uvs(mesh, pixels, width, height):
    """The UV triangles of the skull - the part of a head no sheet paints.

    A 360sona head is painted where a face is and left bare everywhere else:
    white padding, the exporter's flat grey, and the inside of a skull whose
    faces are wound the other way. Two rules find those places, and both are
    needed. A triangle whose face points forward is the face and is left out
    whole, which keeps the eyes and everything painted on them. Some of the
    skull is wound the other way and points forward by its normal, so a triangle
    also counts when the sheet has nothing painted where it reads AND its
    position is behind the head's middle: the colour says it is bare, the
    position says it is not the face.

    Not every bare texel of the head, which was tried and which stamped flat
    skin across the forehead of an avatar whose sheet is pale there as part of
    its own face paint.
    """
    points = mesh["positions"]
    uvs = mesh["uvs"]
    used = {int(index) for triangle in mesh["triangles"] for index in triangle}
    if not used or not uvs:
        return []
    depths = [points[index][2] for index in used if index < len(points)]
    middle = (min(depths) + max(depths)) / 2.0 if depths else 0.0
    skull = []
    for triangle in mesh["triangles"]:
        if any(index >= len(uvs) or index >= len(points) for index in triangle):
            continue
        one, two, three = (points[int(index)] for index in triangle)
        edge_one = [two[axis] - one[axis] for axis in range(3)]
        edge_two = [three[axis] - one[axis] for axis in range(3)]
        cross = (edge_one[1] * edge_two[2] - edge_one[2] * edge_two[1],
                 edge_one[2] * edge_two[0] - edge_one[0] * edge_two[2],
                 edge_one[0] * edge_two[1] - edge_one[1] * edge_two[0])
        length = (cross[0] ** 2 + cross[1] ** 2 + cross[2] ** 2) ** 0.5
        if length <= 0:
            continue
        behind = (one[2] + two[2] + three[2]) / 3.0 <= middle
        take = (cross[2] / length) <= 0.3
        if not take and behind and pixels is not None:
            corners = [uvs[int(index)] for index in triangle]
            x = min(width - 1, max(0, int(sum(corner[0] for corner in corners)
                                      / 3.0 * width)))
            y = min(height - 1, max(0, int(sum(corner[1] for corner in corners)
                                       / 3.0 * height)))
            at = (y * width + x) * 4
            red, green, blue = pixels[at], pixels[at + 1], pixels[at + 2]
            take = (max(red, green, blue) >= 100 and max(red, green, blue)
                    - min(red, green, blue) <= 30)
        if take:
            skull.append(tuple(tuple(uvs[int(index)]) for index in triangle))
    return skull


def port_material(mesh, stem, out, model, eyes_forward=False, tone=None,
                  hair_tone=None, scalp_uvs=None, scalp_tone=None,
                  tone_mask=None, outside_mask=None):
    """A Blender material for one ported mesh, and the pixels it needs.

    The image is written beside the item as `<stem> <material>.png` so the .blend
    can pack it like every other texture, and the same pixels are handed back as
    raw RGBA for the `.tif` that tool.exe compiles. They are the same image the
    export carried: nothing is resampled, and its size is reported when it is not
    a power of two, because a bitmap compiler cannot take one that is not.
    """
    name = mesh["material"]
    source = mesh.get("image")
    if source is None or source >= len(model["images"]):
        log("port: %s carries no image, so its material is a flat colour" % name)
        return bpy.data.materials.new("%s %s" % (stem, name)), None
    image = model["images"][source]
    rgba, width, height = glb_model.decode_png(image["data"])
    picture = os.path.join(out, "%s %s.png" % (stem, name))
    written = image["data"]
    # A painted face keeps its gaze wherever the artist left it, and these faces
    # are drawn with the pupil at one end of the eye: under Halo's helmet the
    # avatar then looks off to one side in every frame. --eyes-forward draws the
    # painted eye again, finer: one smooth lash at the weight it was painted with
    # and one pupil in the middle of it. That is opt-in because it changes art.
    if eyes_forward and "face" in name.lower():
        rgba, notes = face_eyes.centre_pupils(rgba, width, height, force=True)
        for line in notes:
            log("port: %s" % line)
        written = face_eyes.png_bytes(rgba, width, height)
    # The halves of one face are painted on two sheets and the two are not
    # graded alike, so the head came out two colours: warm and bright on one
    # side, dull and grey on the other. Both are brought to the one tone.
    #
    # This runs BEFORE the holes are filled, and the order is the whole of it.
    # match_tone measures the sheet it is given, and a filled sheet is mostly
    # fill: the grey it paints over is 40% of the picture and every filled texel
    # is seeded from the paint next to it, so the median the gain is worked out
    # from is the smear and not the face. Measured on the two halves of this
    # head, filling first left the join at 28 levels of colour either side
    # (221,145,79 against 197,149,107) where the file itself has 6 - the pass
    # meant to make one tone was drawing the two-tone line it was added to
    # remove. Measuring the painted sheet first and filling afterwards, from the
    # skin the gain has just matched, leaves 8: the file's own difference.
    if "face" in name.lower() and tone:
        rgba, gain = glb_model.match_tone(rgba, width, height, tone, mask=tone_mask)
        if gain:
            log("port: %s painted x%.2f x%.2f x%.2f on to %s, the skin tone "
                "of the whole face" % ((name,) + gain + (tone,)))
            written = face_eyes.png_bytes(rgba, width, height)
    # A face sheet arrives with holes in it: the exporter leaves flat grey where
    # it painted nothing, and 41% of the pieces of a head read that grey, so the
    # face shows blank patches. The holes are filled from the skin around them -
    # nothing is drawn that was not painted somewhere on the same face. After
    # the eye pass, not before: on a filled sheet the eye pass reads the smooth
    # skin next to the cheek as an eye and stamps one on to the chin.
    if "face" in name.lower():
        rgba, filled = glb_model.fill_unpainted(rgba, width, height)
        if filled:
            log("port: %s had %d unpainted texels of %d, filled from the skin "
                "around them" % (name, filled, width * height))
            written = face_eyes.png_bytes(rgba, width, height)
    # Hair is handed over flat grey. Its colour is not lost from the file, it was
    # never in it: the site mixes the hair colour when it draws the avatar, and
    # the sheet it shares is the value a normal map is stored on. Left alone the
    # hair - which is the whole back of the head under a helmet - draws as a
    # white blob. The same hair IS painted on the face, as brows and beard, so
    # the grey is painted in the colour those are drawn in.
    if hair_tone and "hair" in name.lower():
        rgba, hair_gain = glb_model.tint_base(rgba, width, height, hair_tone)
        if hair_gain:
            log("port: %s is painted in the site's untinted hair base - the "
                "hair's own colour is mixed in when the avatar is drawn, and "
                "never baked into the file - so the sheet is brought "
                "x%.2f x%.2f x%.2f on to %s, the colour its own brows and beard "
                "are drawn in" % ((name,) + hair_gain + (hair_tone,)))
            written = face_eyes.png_bytes(rgba, width, height)
        else:
            rgba, painted = glb_model.paint_blank(rgba, width, height, hair_tone)
            if painted:
                log("port: %s arrived unpainted - the hair colour is the site's, "
                    "not the file's - so its %d flat grey texels are painted in "
                    "%s, the colour the face's own brows and beard are drawn in"
                    % (name, painted, hair_tone))
                written = face_eyes.png_bytes(rgba, width, height)
    # The back of the head. Nothing paints it and nothing covers it: the white
    # there is the sheet's padding, not paint, and only the geometry says which
    # texels are the skull - so the rear triangles' texels are painted in the
    # face's own skin. It is skin, not hair: the hair the export carries is
    # dropped with the costume, and a bare head under a helmet is the head.
    if scalp_uvs and scalp_tone:
        rgba, dashed = glb_model.paint_uv_patch(rgba, width, height, scalp_uvs,
                                                scalp_tone, bare_spread=34)
        if dashed:
            log("port: %s carries bare texels - the padding's white and the "
                "exporter's flat grey, where no sheet paints anything - so the "
                "%d of them the head reads are painted in %s, the face's own "
                "skin"
                % (name, dashed, scalp_tone))
            written = face_eyes.png_bytes(rgba, width, height)
    # The last of the two-tone: each half's UVs run to its island's edge, so the
    # join is one texel of skin and then padding - a pale line down the nose
    # however well the two sheets are matched. The paint is grown into the
    # padding so the edge a mesh samples is paint.
    if "face" in name.lower():
        rgba, bled = glb_model.bleed_padding(rgba, width, height)
        if bled:
            log("port: %s grew its paint %d texels out into the sheet's padding, "
                "so the edge of the head samples paint instead of padding"
                % (name, bled))
            written = face_eyes.png_bytes(rgba, width, height)
    # Everything the head's own triangles do not read is padding, and a welded
    # seam can leave a corner reading it: laid down in skin, no stray corner can
    # show white on the head.
    # The skin sheets alike, not the face alone: a face padded in skin and a
    # body padded in the exporter's own pale fill are two files that read as two
    # skin tones in a bitmaps folder, even though the texels either mesh reads
    # are the same colour in both. Every sheet that is skin - the face, the body
    # under it - is laid down in the skin it is painted in, measured on its own
    # texels, so opening the two side by side shows one skin.
    skin_sheet = "face" in name.lower() or "body" in name.lower()
    if skin_sheet and outside_mask is not None:
        own = glb_model.skin_tones(rgba, width, height, outside_mask)
        own = own or scalp_tone
        if own:
            unread = sum(1 for texel in outside_mask if not texel)
            rgba = glb_model.paint_outside(rgba, width, height, outside_mask, own)
            log("port: %s laid the %d texels its own triangles do not read down "
                "in %s, the skin it is painted in" % (name, unread, own))
            written = face_eyes.png_bytes(rgba, width, height)
    with open(picture, "wb") as handle:
        handle.write(written)
    if not (glb_model.power_of_two(width) and glb_model.power_of_two(height)):
        log("port: %s is %dx%d, which tool.exe cannot compile: a bitmap has to "
            "be a power of two a side" % (os.path.basename(picture), width, height))
    # Loaded fresh and packed: with check_existing Blender hands back the copy
    # of this sheet it read earlier in the session, and every paint pass after
    # that - the tone, the fill, the skin on the bare skull - stayed on disk and
    # out of the .blend, which is why a head kept a bare patch the sheet no
    # longer had. A reload before packing makes the blend carry what was
    # actually painted.
    loaded = bpy.data.images.load(picture, check_existing=False)
    loaded.reload()
    loaded.pack()
    # The bitmap this material wraps is `<item> <name>.png` / `.tif`, so the
    # material, its shader and that map all answer to one name.
    material = bpy.data.materials.new("%s %s" % (stem, name))
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = loaded
    texture.location = (-320, 0)
    surface = next((node for node in nodes if node.type == "BSDF_PRINCIPLED"), None)
    if surface is not None:
        links.new(texture.outputs["Color"], surface.inputs["Base Color"])
        # The avatar's face and body are painted, not plastic: the export stores
        # one colour per texel and no roughness, metalness or specular at all.
        # A default Principled BSDF still gives it a 0.5 roughness sheen and a
        # half-strength specular highlight, which is what made a ported face read
        # as a shiny mask under Blender's lights. Halo's shader_model has no
        # roughness channel either - it lights the base map and nothing else - so
        # the material is set to match: fully rough, no metal, no specular.
        for socket_name, value in (("Metallic", 0.0), ("Roughness", 1.0),
                                   ("Specular IOR Level", 0.0),
                                   ("Specular", 0.0)):
            socket = surface.inputs.get(socket_name)
            if socket is not None:
                socket.default_value = value
    else:
        output = next((node for node in nodes
                       if node.type == "OUTPUT_MATERIAL"), None)
        if output is not None:
            links.new(texture.outputs["Color"], output.inputs["Surface"])
    log("port: %s binds %s (%dx%d)"
        % (name, os.path.basename(picture), width, height))
    return material, (name, rgba, width, height)


def mesh_box_of(objects):
    """(low, high) per axis over every vertex of these objects, or None.

    Read from the vertices themselves, not through the object's matrix: this is
    the same space ``tallest`` above is read in, and the avatar's export is in
    it too. The comparison that uses it is by extents, so a rotation the
    importer put on the object does not matter.
    """
    points = [vertex.co for obj in objects for vertex in obj.data.vertices]
    if not points:
        return None
    return ([min(point[axis] for point in points) for axis in range(3)],
            [max(point[axis] for point in points) for axis in range(3)])


def shared_tone(pixels, width, height, other, ref):
    """Bring the second half to the first half's tone when both share one sheet.

    Two islands on one picture, painted at different brightness, read as a
    two-tone face exactly as two sheets do - and there is no sheet-to-sheet gain
    that can touch it, because scaling the image scales both halves together.
    The halves are two meshes over the same pixels, so the correction is the one
    used across two sheets, with the same image on both sides: the second half's
    island is measured against what the first half paints at the same place on
    the head, in bands of 32 texels, and scaled to it. The first half's island is
    not touched.

    Returns (pixels or None, sentence or None): the pixels to write back when the
    correction ran, and the line to log.
    """
    result = glb_model.tone_bands(pixels, width, height, other, pixels,
                                  width, height, ref)
    if not result:
        gap = glb_model.join_difference(pixels, width, height, other, pixels,
                                        width, height, ref)
        if not gap:
            return None, None
        return None, ("the two halves differ by %.1f level(s) in bands where the "
                      "eye reads a join, and the correction could not run on "
                      "this sheet" % gap[0])
    out_pixels, was, now, bands = result
    if now > 6.0:
        return out_pixels, ("%d band(s) of 32 texels: the two halves differ by "
                            "%.1f level(s) from %.1f, and the correction could "
                            "not close it - the join will show"
                            % (bands, now, was))
    return out_pixels, ("%d band(s) of 32 texels: the two halves differ by %.1f "
                        "level(s) from %.1f on the one sheet they share - one "
                        "tone" % (bands, now, was))


def import_port(path, stem, out, eyes_forward=False, item_box=None,
                item_head=False, pose=None):
    """The avatar's own head and neck, as meshes to join under the item.

    The export is in the space the items are authored in - y-up metres, the
    avatar's own T-pose - so nothing is scaled or moved here: the head lands
    where the avatar's head is, which is where the item's collar expects it. The
    meshes come back unskinned; ``skin`` binds them to the biped and to the NXE
    skeleton with everything else, so a body under an item needs no name map and
    no weights carried across from the file.
    """
    model = glb_model.read(path)
    for note in model.get("broken") or []:
        log("the .glb is not a body: %s - a mesh that thin is a broken export, "
            "and the avatar it stands for cannot be measured or trusted" % note)
    # Is the item worn over the whole body, rather than on one part of it? Its
    # own box answers that: a costume reaches as far up and down the avatar as
    # the avatar does, where a hat or a pair of boots covers a fraction of it.
    # Both are in the same metres - the item as its container authored it, the
    # avatar as it exported itself - so the two heights compare directly.
    heights = [point[1] for mesh in model["meshes"] for point in mesh["positions"]]
    avatar_height = (max(heights) - min(heights)) if heights else 0.0
    item_height = ((item_box[1][1] - item_box[0][1]) if item_box else 0.0)
    costume = avatar_height > 0.0 and item_height >= 0.90 * avatar_height
    if costume:
        log("port: the item is a costume (%.2f m over a %.2f m avatar), so it is "
            "worn instead of clothes" % (item_height, avatar_height))
    kept, skipped = glb_model.choose(model, stem, item_box=item_box,
                                     costume=costume,
                                     also_skip=("head",) if item_head else ())
    if item_head:
        # The item has a head and a face of its own - a costume's export carries
        # both. The avatar's head is then a SECOND head inside the first: a
        # slightly different size and angle, so the armour's helmet perches on
        # it and reads as crooked from every side. Measured on this armour, the
        # port added 876 triangles above the collar and 2,058 head points that
        # the item already had.
        log("port: the item carries its own head and face, so the avatar's head "
            "is not added - one head inside another is a helmet that sits askew")
    # The exporter's slot index off every name the port writes. A 360sona
    # material is the mesh it paints plus the index it holds in the file - the
    # body's first one is ``body_0`` - and that name is what the sheet, its
    # ``.tif``, the Blender material and the ``.jms`` material line carry, so
    # the index went into the shader a user has to make: ``UNSC Marine Armor
    # body_0`` for a sheet nothing in it is index 0 of. Dropped once, here, and
    # everything downstream follows; the face stays ``face``, which is the name
    # the exporter gives it and never numbers.
    for mesh in kept:
        mesh["material"] = glb_model.plain_material(mesh["material"])
    if costume:
        gone = sorted({glb_model.flatten(mesh["name"]) for mesh in skipped
                       if glb_model.flatten(mesh["name"]) in glb_model.REPLACED_BY_COSTUME})
        covered = sorted({glb_model.flatten(mesh["name"]) for mesh in skipped
                          if glb_model.flatten(mesh["name"]) in glb_model.COVERED_BY_COSTUME})
        log("port: left out of the avatar what the costume replaces (%s)"
            % (", ".join(gone) or "nothing"))
        if covered:
            log("port: the export draws %s on its own body, not on the suit - a "
                "ring and a watch hang beside the armour's glove, and a pair of "
                "glasses is the pair that avatar wore, not the one being worn "
                "now - so they are left out" % ", ".join(covered))
    copies = [glb_model.flatten(mesh["name"]) for mesh in skipped
              if mesh.get("duplicate")]
    if copies:
        log("port: the export writes %s more than once at the same place, so "
            "one copy of each is kept - two heads in one spot is a head with a "
            "pale band down it, and two pairs of glasses is neither pair"
            % ", ".join(sorted(set(copies))))
    made = {}
    used_names = set()
    textures = []
    # A costume's export carries the head and the face, and that face is painted
    # by the AVATAR's own face sheet when the game draws it - which is why the
    # costume's own face UVs land on painted skin in that sheet and on blank
    # padding in the item's base map. The head is skipped (the item brings its
    # own, the one the helmet was modelled round), so the sheet is prepared here
    # for the item's face materials instead of for a second head.
    face_sheet = None
    if item_head:
        sheet = next((mesh for mesh in model["meshes"]
                      if "face" in mesh["material"].lower()
                      and mesh.get("image") is not None), None)
        if sheet is not None:
            spare, written = port_material(sheet, stem, out, model,
                                           eyes_forward=eyes_forward)
            # The sheet is what is wanted here, not a material for a mesh that
            # is not being added; left behind it took the name the item's own
            # face material needs, and Blender answered with `<item> face.001`
            # - a shader name with a suffix nothing would look for.
            if spare is not None and not spare.users:
                bpy.data.materials.remove(spare)
            if written:
                face_sheet = written
                textures.append(written)
    # One tone for the whole face. The export paints the two halves of a head on
    # two sheets, and the two are graded differently - a warm bright side and a
    # dull grey one on the same head - so the target is the average of what each
    # sheet is painted in, and every sheet is brought to it.
    tone = None
    measured = []
    sheet_tone = {}
    tone = None
    tone_masks = {}
    decoded = {}
    sheets = [mesh for mesh in kept
              if "face" in mesh["material"].lower() and mesh.get("image") is not None]
    if len(sheets) > 1:
        counted = set()
        for mesh in sheets:
            # Two halves painted on ONE sheet are one painting, not two. An
            # export that gives both halves the same image (a 512x512 face, on
            # one avatar) has nothing to match, and averaging a tone with itself
            # would only let the log claim a difference that is not there.
            if mesh["image"] in counted:
                continue
            counted.add(mesh["image"])
            pixels, width, height = glb_model.decode_png(
                model["images"][mesh["image"]]["data"])
            decoded[mesh["image"]] = (pixels, width, height)
            # Measured over the texels THIS half's triangles read. A sheet is
            # much bigger than the part of it a half shows, and the two sheets'
            # whole-sheet medians can agree while the skin each half draws with
            # does not: that is a face that still reads as two colours after
            # the tone was "matched".
            mask = glb_model.uv_coverage(width, height, uv_tris(mesh))
            painted = glb_model.skin_tones(pixels, width, height, mask)
            if painted:
                measured.append(painted)
                tone_masks[mesh["image"]] = mask
                sheet_tone[mesh["image"]] = painted
        if len(measured) > 1 and len(set(measured)) > 1:
            tone = tuple(sum(each[channel] for each in measured) // len(measured)
                         for channel in range(3))
            log("port: the face is painted on %d sheets at different brightness "
                "(%s), so each is brought to %s - one face, one colour"
                % (len(measured), ", ".join(str(each) for each in measured), tone))
    # The two halves of the head are painted on two sheets that were graded
    # differently, and the whole-sheet gain in port_material brings both to one
    # tone: it measures each sheet's paint and scales it to the mean of the two,
    # so both halves end at the same measured tone by construction. Copying one
    # half's paint across, or baking a per-point gain field, both resample two
    # different texel grids at the resolution of the head's vertices - an eye is
    # 30x15 texels with 1-3 texel lashes, and it came back as a dash. A gain that
    # is one number per sheet cannot do that: it moves every texel by the same
    # factor. What is measured here is the join itself, so a build that ships a
    # two-tone face says so in the log and in report.txt instead of being found
    # in game.
    # The gain port_material is about to apply to each sheet, so the join can be
    # measured as it will ship rather than as the files arrived.
    sheet_gain = {}
    for image, tone_here in sheet_tone.items():
        if tone:
            sheet_gain[image] = tuple(
                tone[channel] / float(tone_here[channel])
                if tone_here[channel] else 1.0 for channel in range(3))
    halves = [mesh for mesh in sheets if mesh["image"] in decoded]
    joins = []
    # False for the avatars whose two halves share ONE sheet: there is no second
    # sheet to bring across, so the whole-sheet gain still does the work. This was
    # read before it was set on exactly those avatars, and the build died before
    # it wrote anything - the avatar had no rig because there was no file.
    toned = False
    if len(halves) > 1:
        ref = halves[0]
        ref_pixels, ref_w, ref_h = decoded[ref["image"]]
        for other in halves[1:]:
            # An avatar that paints BOTH halves on one sheet has no second sheet
            # to bring across - but its two islands can still be painted at
            # different brightness, and that is the same two-tone face. There is
            # nothing to compare sheet to sheet, so the second half is compared
            # with the first INSIDE the one image: same pixels, the other half's
            # triangles, and its island is scaled to match.
            if other["image"] == ref["image"]:
                pixels, width, height = decoded[other["image"]]
                toned_pixels, text = shared_tone(pixels, width, height, other,
                                                 ref)
                if text:
                    joins.append(text)
                    log("port: %s" % text)
                if toned_pixels:
                    model["images"][other["image"]]["data"] = \
                        face_eyes.png_bytes(toned_pixels, width, height)
                    decoded[other["image"]] = (toned_pixels, width, height)
                    toned = True
                continue
            pixels, width, height = decoded[other["image"]]
            result = glb_model.tone_bands(
                pixels, width, height, other, ref_pixels, ref_w, ref_h, ref)
            if result:
                out_pixels, was, now, bands = result
                model["images"][other["image"]]["data"] = face_eyes.png_bytes(
                    out_pixels, width, height)
                decoded[other["image"]] = (out_pixels, width, height)
                toned = True
                join = ("%d band(s) of 32 texels: the two halves differ by %.1f "
                        "level(s) where the eye reads a join, from %.1f before "
                        "the correction" % (bands, now, was))
                joins.append(join)
                if now > 6.0:
                    log("port: %s - the correction could not close it, so the "
                        "join will show" % join)
                else:
                    log("port: %s - one tone" % join)
                continue
            gap = glb_model.join_difference(
                pixels, width, height, other, ref_pixels, ref_w, ref_h, ref,
                gain=sheet_gain.get(other["image"]),
                ref_gain=sheet_gain.get(ref["image"]))
            if not gap:
                continue
            middle, ninety, samples = gap
            join = ("after the gain the two halves differ by %.1f level(s) at "
                    "the median across %d point(s) (%0.f at the 90th) where the "
                    "eye reads a join" % (middle, samples, ninety))
            joins.append(join)
            if middle > 12.0:
                log("port: %s - that is two paint jobs, not one graded twice, so "
                    "the join will show; a gain cannot fix it without erasing one "
                    "half's art" % join)
            else:
                log("port: %s - one tone" % join)
    # What every mesh on a sheet reads, added up: a head painted on one sheet
    # for both halves has two islands, and laying skin over "everything this
    # half does not read" would paint the other half's face out - one eye, the
    # rest flat skin, which is exactly what one avatar came back with.
    outside = {}
    for mesh in kept:
        source = mesh.get("image")
        if source is None or source >= len(model["images"]):
            continue
        size = decoded.get(source)
        if size is None:
            size = glb_model.decode_png(model["images"][source]["data"])
            decoded[source] = size
        width, height = size[1], size[2]
        mask = outside.get(source)
        if mask is None:
            mask = bytearray(width * height)
            outside[source] = mask
        glb_model.uv_coverage(width, height, uv_tris(mesh), into=mask)
    # The hair's colour, read off the face before anything is written: see the
    # note in port_material, where the grey hair sheet is painted with it.
    # A bare head: with the hair gone there is nothing for the hair colour to
    # paint, so the scalp takes the skin the face is drawn in.
    scalp_tone = tone or (measured[0] if measured else None)
    hair_tone = None
    inks = []
    seen_sheets = set()
    for mesh in kept:
        if ("hair" not in mesh["name"].lower()
                or mesh["image"] is None or mesh["image"] in seen_sheets):
            continue
        seen_sheets.add(mesh["image"])
        pixels, width, height = glb_model.decode_png(
            model["images"][mesh["image"]]["data"])
        found = glb_model.ink_tones(pixels, width, height)
        if found:
            inks.append(found)
    if inks:
        hair_tone = tuple(sum(each[channel] for each in inks) // len(inks)
                          for channel in range(3))
        log("port: the hair is drawn in the site's colour, not painted in the "
            "file; the face's brows and beard are, at %s, so that is the colour "
            "the hair is given" % (hair_tone,))
    objects = []
    for number_kept, mesh in enumerate(kept):
        label = "%s - %s" % (stem, mesh["material"])
        data = bpy.data.meshes.new(label)
        data.from_pydata([tuple(point) for point in mesh["positions"]], [],
                         [tuple(face) for face in mesh["triangles"]])
        data.update()
        layer = data.uv_layers.new(name="uv0")
        # glTF stores v running down the picture and every other texture in this
        # pipeline is bottom-up, so it is flipped once, here - the same flip the
        # .obj writer makes when it reads the pack's own textures.
        for loop in data.loops:
            if loop.vertex_index < len(mesh["uvs"]):
                u, v = mesh["uvs"][loop.vertex_index]
                layer.data[loop.index].uv = (u, 1.0 - v)
        for polygon in data.polygons:
            polygon.use_smooth = True
        # Two primitives can carry one material name and two different pictures.
        # This export splits the face either side of the nose and each half has
        # its own sheet. Keyed by the name alone they became a single material,
        # so both halves were painted with whichever sheet came last: the half
        # left on the other sheet landed on blank pixels and drew as a pale,
        # featureless panel - half a face with nothing on it.
        key = (mesh["material"], mesh.get("image"))
        material = made.get(key)
        if material is None:
            shot = mesh
            if key[0] in used_names:
                # A space, not the exporter's underscore: a second sheet for one
                # slot (the two halves of a face painted on two files) still
                # needs a material of its own, and this is the only number left
                # in a ported name - kept in the form an item in several batches
                # uses, `<bitmap> 2`, so no ported shader ends in `_<digit>` and
                # none can be read as the exporter's index.
                unique = "%s %d" % (key[0], key[1] if key[1] is not None
                                    else len(used_names))
                while unique in used_names:
                    unique += "x"
                shot = dict(mesh, material=unique)
            used_names.add(shot["material"])
            scalp = None
            if scalp_tone and "face" in mesh["material"].lower():
                half = decoded.get(mesh["image"])
                if half is None:
                    half = glb_model.decode_png(
                        model["images"][mesh["image"]]["data"])
                scalp = skull_uvs(mesh, half[0], half[1], half[2])
            face = "face" in mesh["material"].lower()
            material, written = port_material(
                shot, stem, out, model, eyes_forward=eyes_forward,
                tone=(None if toned and face else tone),
                hair_tone=hair_tone, scalp_uvs=scalp, scalp_tone=scalp_tone,
                tone_mask=tone_masks.get(mesh.get("image")),
                outside_mask=outside.get(mesh.get("image")))
            made[key] = material
            if written:
                textures.append(written)
        data.materials.append(material)
        # Which point of the export this vertex is, carried with the vertex.
        # The port is fitted and stood with the item, so its coordinates are no
        # longer the file's; the number is what lets the last pass put the head
        # and the neck exactly where the export draws them, which a lookup by
        # position could not do once the fit has moved them.
        if pose:
            place, offset = None, 0
            if number_kept < len(pose["meshes"]):
                used = sorted({index for triangle in mesh["triangles"]
                               for index in triangle})
                base = used[0] if used else 0
                span = (used[-1] - base + 1) if used else 0
                rest = pose["meshes"][number_kept]["rest"]
                # The export is read twice: once as glb_model sees it (a whole
                # vertex buffer per slot) and once as the pose reader sees it
                # (only the points the slot's triangles use). The body is one
                # buffer in both; each half of the head is a 324-point slice of
                # a 648-point one, so its index is the slice's own.
                if len(rest) == len(mesh["positions"]):
                    place = number_kept
                elif used and len(rest) == span:
                    place, offset = number_kept, base
            if place is not None:
                for attribute, value in (("port_mesh", place),
                                         ("port_point", None)):
                    drawn = data.attributes.new(attribute, "INT", "POINT")
                    for spot in range(len(data.vertices)):
                        drawn.data[spot].value = (value if value is not None
                                                  else spot - offset)
        object_data = bpy.data.objects.new(label, data)
        bpy.context.scene.collection.objects.link(object_data)
        objects.append(object_data)
        log("ported %s: %d verts, %d triangles"
            % (mesh["name"], len(mesh["positions"]), len(mesh["triangles"])))
    lines = glb_model.report(model, kept, skipped)
    for line in lines:
        log(line.strip())
    # The head's own box, so it can be given back its proportions once the fit
    # has been over it. It is taken from the vertices the triangles actually
    # use: an export can carry one vertex buffer for the whole avatar and index
    # a few faces out of it, so the head's mesh holds the arms and feet as well,
    # unreferenced and enormous.
    # The head can arrive as several primitives sharing one material - the
    # avatar's splits either side of the face - so the box is the union of every
    # mesh that material covers, not of the largest one, which is half a head.
    heads = [mesh for mesh in kept
             if glb_model.flatten(mesh["name"]) == "head"]
    if not heads:
        counts = {}
        for mesh in kept:
            counts[mesh["material"]] = (counts.get(mesh["material"], 0)
                                        + len(mesh["triangles"]))
        biggest = max(counts, key=counts.get) if counts else None
        heads = [mesh for mesh in kept if mesh["material"] == biggest]
    box = None
    points = []
    for mesh in heads:
        used = {index for triangle in mesh["triangles"] for index in triangle}
        points.extend(mesh["positions"][index] for index in used)
    if points:
        box = ([min(point[axis] for point in points) for axis in range(3)],
               [max(point[axis] for point in points) for axis in range(3)])
    head_materials = [made[(mesh["material"], mesh.get("image"))]
                      for mesh in heads
                      if (mesh["material"], mesh.get("image")) in made]
    body_mesh = next((mesh for mesh in kept
                      if glb_model.flatten(mesh["name"]) == glb_model.BODY_SLOT), None)
    return {"objects": objects, "textures": textures, "lines": lines,
            "join": joins,
            "material_objects": list(made.values()), "box": box,
            "costume": costume,
            "body_material": (made.get((body_mesh["material"], body_mesh.get("image")))
                              if body_mesh else None),
            "head_material": head_materials or None,
            "face_sheet": face_sheet}


def name_materials_after_their_maps(object_data, stem=None):
    """The name in the .jms is a shader tag, so it has to be the bitmap's name.

    Measured on v340/v341: the ported head's 846 faces carried
    ``<item> face.png`` under a material called ``<item> body``, and the body's
    30 faces carried ``<item> body.png`` under ``<item> face``. tool.exe finds a
    shader by the name spelled in the .jms, so the head drew the body sheet (or
    nothing at all), and the guard refused to write the model because the
    material named ``face`` had no face sheet under it.

    The image a material carries is the fact; the name is the label on it. Two
    materials can hold each other's labels, and renaming on to an occupied name
    makes Blender answer ``<name>.001`` - a shader nobody would make - so every
    name is parked before any is written.
    """
    materials = [material for material in object_data.data.materials
                 if material is not None]
    targets = []
    for material in materials:
        image = None
        tree = getattr(material, "node_tree", None)
        if tree is not None:
            for node in tree.nodes:
                if node.type == "TEX_IMAGE" and node.image is not None:
                    image = node.image
                    break
        target = None
        if image is not None:
            base = os.path.splitext(
                os.path.basename(image.filepath or image.name or ""))[0].lower()
            for tail in (" face", " body"):
                if base.endswith(tail):
                    target = base
                    break
        targets.append(target)
    parked = [material.name for material in materials]
    for index, material in enumerate(materials):
        material.name = "__map %d" % index
    renamed = []
    for index, material in enumerate(materials):
        target = targets[index]
        if target is None:
            material.name = parked[index]
            continue
        if parked[index] != target:
            renamed.append("%s -> %s" % (parked[index], target))
        material.name = target
    if renamed:
        log("%s: material name(s) put back on the map they carry - %s - "
            "tool.exe draws whichever shader answers to the name in the .jms"
            % (object_data.name, ", ".join(renamed)))
    return len(renamed)


def name_remaining_materials(object_data, bitmap, stem):
    """Name the materials an export labelled itself, after the maps they wrap.

    ``name_item_materials`` renames the exporter's ``batch_N`` batches, and an
    export can just as well label them itself - this armour arrives as
    ``hair_6``, ``body_0`` and ``face``. A .jms material name is the shader
    tool.exe looks for, so a suit left as ``hair_6`` asks for a shader nobody
    would think to make, and tool.exe offers to create one called that, which is
    a white suit. The material covering the most triangles is the item's own
    surface and takes its bitmap's name; the face and the neck have already been
    named for their own sheet by then, so they are left alone.
    """
    mesh = object_data.data
    counts = {}
    for polygon in mesh.polygons:
        counts[polygon.material_index] = counts.get(polygon.material_index, 0) + 1
    if not counts:
        return []
    bitmap = bitmap.lower()
    taken = {bitmap, tag_name(stem, "face"), tag_name(stem, "body")}
    biggest = max(counts, key=counts.get)
    named = []
    spare = 2
    for index in sorted(counts, key=lambda slot: -counts[slot]):
        material = mesh.materials[index] if index < len(mesh.materials) else None
        if material is None or material.name in taken:
            continue
        was = material.name
        material.name = bitmap if index == biggest else "%s %d" % (bitmap, spare)
        if index != biggest:
            spare += 1
        named.append("%s (was %s)" % (material.name, was))
    if named:
        log("item material %s" % ", ".join(named))
    return named


# Where the avatar's own face sits on its face sheet, measured from the image:
# chin at the bottom of the painted face, forehead at the top.
FACE_BAND = (0.08, 0.95)


def project_face_uvs(mesh):
    """Lay the painted face onto the sheet from where the head actually is.

    The item's own face coordinates were laid out for the item's own sheet: on
    this armour they sit inside one texel of it, which is why the game showed a
    blank mask. Pointing them at the avatar's sheet without moving them put skin
    under every triangle but the features in the wrong places - eyes out on a
    cheek, nose across the middle.

    So the face is projected: u across the head, v up it from the chin, into the band of the sheet the
    avatar's own face occupies. It runs again at export because the join with
    the ported head merges UV layers, and the coordinates written before that
    are not the ones the .jms gets.
    """
    slots = [slot for slot, material in enumerate(mesh.materials)
             if material is not None and (material.name or "").lower().endswith(" face")]
    if not slots:
        return 0
    wanted = set(slots)
    layers = list(mesh.uv_layers)
    # Only a placeholder is laid out. The ported avatar's head arrives with the
    # sheet's own coordinates - the ones its face was painted for - and
    # measured on v345, projecting those again put the whole head into the
    # sheet's skin band: 846 faces of brow, eyes and mouth fell above the
    # head, and the helmet framed a blank oval. A face still on the corner is
    # the item's own placeholder, and it is the only one this pass may move.
    # A face whose material already carries a picture is the avatar's own head:
    # its coordinates are the ones that sheet was painted for. Measured on v346,
    # half of that head still carried a collapsed set - 436 of 846 faces - so
    # the picture, not the span alone, is what decides.
    def painted(polygon):
        material = (mesh.materials[polygon.material_index]
                    if polygon.material_index < len(mesh.materials) else None)
        tree = getattr(material, "node_tree", None)
        if tree is None:
            return False
        return any(node.type == "TEX_IMAGE" and node.image is not None
                   for node in tree.nodes)

    def placeholder(polygon):
        if painted(polygon):
            return False
        if not layers:
            return True
        first = (mesh.uv_layers.get("uv0") or layers[0]).data
        points = [first[index].uv for index in polygon.loop_indices]
        span = max(max(point.x for point in points) - min(point.x for point in points),
                   max(point.y for point in points) - min(point.y for point in points))
        return span < 0.02
    face = [polygon for polygon in mesh.polygons
            if polygon.material_index in wanted and placeholder(polygon)]
    if not face:
        return 0
    corners = [mesh.vertices[mesh.loops[index].vertex_index].co
               for polygon in face for index in polygon.loop_indices]
    # The head looks along +x, so the face runs across y and up z. Using x for
    # the across direction left every triangle on one texel column.
    left = min(point.y for point in corners); right = max(point.y for point in corners)
    chin = min(point.z for point in corners); crown = max(point.z for point in corners)
    if mesh.uv_layers.active is None:
        mesh.uv_layers.new(name="UVMap")
    layers = list(mesh.uv_layers)
    across = max(right - left, 1e-6)
    tall = max(crown - chin, 1e-6)
    for polygon in face:
        for index in polygon.loop_indices:
            point = mesh.vertices[mesh.loops[index].vertex_index].co
            u = 0.5 + (point.y - (left + right) / 2.0) / (across * 1.10)
            v = FACE_BAND[0] + (point.z - chin) / tall * (FACE_BAND[1] - FACE_BAND[0])
            placed = (min(max(u, 0.02), 0.98), min(max(v, 0.02), 0.98))
            for layer in layers:
                layer.data[index].uv = placed
    return len(face)


def fill_flat_uvs(mesh):
    """Give every face still on the atlas corner the surface it sits on.

    Measured on this armour's shipped .jms: 2,058 triangles have no area in
    any UV layer - every corner is on (0, 0), the value a missing coordinate
    arrives as - and they draw the atlas corner as a flat patch. Copying a
    neighbour's corner coordinates fixed the patch but stretched the texture:
    measured on v337, the armour's total UV area went from 22.4 to 93.8
    atlas-widths and the worst chest face from 0.02 to 0.85 - a face 42 times
    bigger on the sheet than the surface under it, which is what "the chest is
    broken" looks like.

    So a face with no coordinates is laid out from the nearest face that has
    them, through the plane they share: each corner is projected onto that
    face's plane, read as barycentric weights, and given the interpolated
    coordinate. The map is affine and local, so the patch draws the same
    camouflage at the same texel density as the surface beside it instead of
    a smear. Faces pinned to one pixel away from the corner are left alone:
    the item maps trim and under-suit there on purpose.

    One fault measured on v354 is fixed here. A corner extrapolated past the
    source triangle ran off the edge of the sheet (86 corners on 28 faces, up
    to u 1.018 and v 1.072, which wrap round the atlas in game). Every
    coordinate written here now stays on the sheet (0..1). The 8 zero-area
    faces the v354 build carried were not caps: they were the band that closes
    the right thigh's opening, laid out in close_the_thigh_opening.
    """
    layers = list(mesh.uv_layers)
    if not layers:
        return 0
    first = (mesh.uv_layers.get("uv0") or layers[0]).data

    def area(polygon):
        points = [first[index].uv for index in polygon.loop_indices]
        total = 0.0
        for k in range(1, len(points) - 1):
            a = points[k] - points[0]
            b = points[k + 1] - points[0]
            total += abs(a.x * b.y - a.y * b.x) / 2.0
        return total

    def on_corner(polygon):
        return all(abs(first[index].uv.x) <= 1e-6
                   and abs(first[index].uv.y) <= 1e-6
                   for index in polygon.loop_indices)

    good = [polygon for polygon in mesh.polygons if area(polygon) > 1e-12]
    if not good:
        return 0
    filled = 0
    for polygon in mesh.polygons:
        if not on_corner(polygon):
            continue
        centre = polygon.center
        source = min(good, key=lambda other: (other.center - centre).length_squared)
        loops = list(source.loop_indices)
        points = [mesh.vertices[mesh.loops[index].vertex_index].co
                  for index in loops]
        coords = [first[index].uv.copy() for index in loops]
        best = None
        for k in range(1, len(points) - 1):
            a, b, c = points[0], points[k], points[k + 1]
            normal = (b - a).cross(c - a)
            if normal.length_squared <= 1e-16:
                continue
            if best is None or normal.length_squared > best[0]:
                best = (normal.length_squared, a, b, c,
                        coords[0], coords[k], coords[k + 1])
        if best is None:
            continue
        _, a, b, c, ua, ub, uc = best
        normal = (b - a).cross(c - a)
        normal.normalize()
        v0 = b - a
        v1 = c - a
        d00 = v0.dot(v0)
        d01 = v0.dot(v1)
        d11 = v1.dot(v1)
        den = d00 * d11 - d01 * d01
        if abs(den) <= 1e-18:
            continue
        for index in polygon.loop_indices:
            corner = mesh.vertices[mesh.loops[index].vertex_index].co
            offset = corner - a
            flat = offset - normal * offset.dot(normal)
            d20 = flat.dot(v0)
            d21 = flat.dot(v1)
            wb = (d11 * d20 - d01 * d21) / den
            wc = (d00 * d21 - d01 * d20) / den
            wa = 1.0 - wb - wc
            uv = ua * wa + ub * wb + uc * wc
            # On the sheet, at the six decimals the .jms writes.
            placed = (round(min(max(uv.x, 0.0), 1.0), 6),
                      round(min(max(uv.y, 0.0), 1.0), 6))
            for layer in layers:
                layer.data[index].uv = placed
        filled += 1
    return filled


def open_collapsed_uvs(mesh):
    """Lay the item's zero-area base-map UV triangles out beside their line.

    Measured on the v355 build, the base map still carries 422 triangles of
    the item's own export with no area in UV - 844 in the .jms once both
    windings are written: 369 stand on a column of the atlas, 28 on a row,
    and 25 on a short slant or a single point. A face with no area in UV
    draws one stretched row or column of paint. Each one now keeps the
    corners that stand on its line and steps its third corner sideways (at
    most two texels of the 1024 sheet) to the side the plate beside it lies
    on, at the line's own density, so it reads the paint next to its line.
    Every other face keeps its own coordinates, so no texel that already
    reads right is touched. The 253 collapsed triangles of the avatar's face
    sheet are not the item's and are left alone. Returns the faces laid out.
    """
    layers = list(mesh.uv_layers)
    if not layers:
        return 0
    data = (mesh.uv_layers.get("uv0") or layers[0]).data
    names = [(material.name or "").lower() if material else ""
             for material in mesh.materials]

    def area_uv(points):
        total = 0.0
        for k in range(1, len(points) - 1):
            ax = points[k][0] - points[0][0]
            ay = points[k][1] - points[0][1]
            bx = points[k + 1][0] - points[0][0]
            by = points[k + 1][1] - points[0][1]
            total += abs(ax * by - ay * bx) / 2.0
        return total

    def on_base_map(polygon):
        index = polygon.material_index
        return 0 <= index < len(names) and names[index].endswith("base map")

    # The proper base-map faces, by the vertices they share: the side hint for
    # a collapsed face comes from where the plate beside it lies on the sheet.
    hints = {}
    collapsed = []
    for polygon in mesh.polygons:
        if not on_base_map(polygon):
            continue
        loops = list(polygon.loop_indices)
        if len(loops) != 3:
            continue
        uvs = [(round(data[index].uv.x, 6), round(data[index].uv.y, 6))
               for index in loops]
        if area_uv(uvs) <= 1e-12:
            vertices = [mesh.loops[index].vertex_index for index in loops]
            corners = [mesh.vertices[v].co.copy() for v in vertices]
            normal = (corners[1] - corners[0]).cross(corners[2] - corners[0])
            if normal.length_squared > 1e-20:
                collapsed.append((loops, vertices, uvs, corners))
        else:
            centre = (sum(uv[0] for uv in uvs) / 3.0,
                      sum(uv[1] for uv in uvs) / 3.0)
            for index in loops:
                hints.setdefault(mesh.loops[index].vertex_index,
                                 []).append(centre)

    def point_patch(corners, uvs):
        """A small triangle about one point, at the face's own shape."""
        edges = sorted((((corners[i] - corners[j]).length, i, j)
                        for i, j in ((0, 1), (1, 2), (0, 2))), reverse=True)
        length, i, j = edges[0]
        k = 3 - i - j
        if length <= 1e-12:
            return None
        along = (corners[j] - corners[i]) / length
        normal = (corners[j] - corners[i]).cross(corners[k] - corners[i])
        if normal.length_squared <= 1e-20:
            return None
        across = normal.normalized().cross(along)
        scale = 0.0008 / length
        out = []
        for corner in corners:
            offset = corner - corners[i]
            u = uvs[i][0] + offset.dot(along) * scale
            v = uvs[i][1] + offset.dot(across) * scale
            out.append((round(min(max(u, 0.0), 1.0), 6),
                        round(min(max(v, 0.0), 1.0), 6)))
        return out

    changes = []
    for loops, vertices, uvs, corners in collapsed:
        best = max(((math.hypot(uvs[i][0] - uvs[j][0], uvs[i][1] - uvs[j][1]),
                     i, j) for i in range(3) for j in range(i + 1, 3)))
        span, ia, ib = best
        ic = 3 - ia - ib
        placed = None
        if span > 1e-12:
            step = Vector((uvs[ib][0] - uvs[ia][0],
                           uvs[ib][1] - uvs[ia][1])) / span
            side = Vector((-step.y, step.x))
            edge = corners[ib] - corners[ia]
            length = edge.length
            normal = edge.cross(corners[ic] - corners[ia])
            if length > 1e-9 and normal.length_squared > 1e-20:
                along = edge / length
                offset = corners[ic] - corners[ia]
                height = (offset - along * offset.dot(along)).length
                width = min(height * span / length, 2.0 / 1024.0)
                hint = 0.0
                for vertex in vertices:
                    for centre in hints.get(vertex, []):
                        rx = centre[0] - uvs[ia][0]
                        ry = centre[1] - uvs[ia][1]
                        sideways = rx * side.x + ry * side.y
                        if abs(sideways) < 0.15 and rx * rx + ry * ry < 0.04:
                            hint += sideways
                sign = 1.0 if hint >= 0.0 else -1.0
                for turn in (sign, -sign):
                    moved = (round(min(max(uvs[ic][0]
                                           + side.x * width * turn, 0.0), 1.0), 6),
                             round(min(max(uvs[ic][1]
                                           + side.y * width * turn, 0.0), 1.0), 6))
                    trial = list(uvs)
                    trial[ic] = moved
                    if area_uv(trial) > 1e-12:
                        placed = trial
                        break
        if placed is None:
            placed = point_patch(corners, uvs)
        if placed is None or area_uv(placed) <= 1e-12:
            continue
        changes.append((loops, placed))
    for loops, placed in changes:
        for index, uv in zip(loops, placed):
            data[index].uv = uv
    return len(changes)


def bind_item_map(object_data, folder):
    """Give every material that arrived with no image the item's own map.

    The .obj's .mtl names a map beside it, but the importer does not always
    resolve that name, and a material with no image node draws one flat colour
    in Blender whatever its UVs say. Measured on this armour, the surface that
    covers 5,700 triangles was the one left without a map, so the suit opened
    grey in Blender while its atlas sat unread beside it. The planes of that
    atlas are what every other material here samples, so the largest image in
    the item's own folder is the one to bind.
    """
    best = None
    try:
        names = os.listdir(folder)
    except OSError:
        return 0
    for name in names:
        if not name.lower().endswith((".png", ".tif", ".tiff", ".tga", ".jpg")):
            continue
        path = os.path.join(folder, name)
        size = os.path.getsize(path)
        if best is None or size > best[1]:
            best = (path, size)
    if best is None or best[1] < 4096:
        return 0
    image = bpy.data.images.load(best[0], check_existing=True)
    bound = 0
    for material in object_data.data.materials:
        if material is None or "face" in (material.name or "").lower():
            continue
        material.use_nodes = True
        nodes = material.node_tree.nodes
        links = material.node_tree.links
        if any(node.type == "TEX_IMAGE" and node.image for node in nodes):
            continue
        nodes.clear()
        texture = nodes.new("ShaderNodeTexImage")
        texture.image = image
        surface = nodes.new("ShaderNodeBsdfPrincipled")
        for socket_name, value in (("Metallic", 0.0), ("Roughness", 0.8),
                                   ("Specular IOR Level", 0.2)):
            socket = surface.inputs.get(socket_name)
            if socket is not None:
                socket.default_value = value
        out = nodes.new("ShaderNodeOutputMaterial")
        links.new(texture.outputs["Color"], surface.inputs["Base Color"])
        links.new(surface.outputs[0], out.inputs[0])
        bound += 1
    if bound:
        try:
            image.pack()
        except RuntimeError:
            pass
        log("%s: bound %s into %d material(s) that had no image - the suit "
            "shows its map in Blender instead of one flat colour"
            % (object_data.name, os.path.basename(best[0]), bound))
    return bound


def bind_face_sheet(object_data, sheet, path, stem):
    """Paint a costume's own face with the avatar's own face sheet.

    The export's head is left out when a costume brings its own, but the face
    still comes from the player's avatar: the costume's face materials are laid
    out for that sheet, not for the item's base map. Measured on this armour,
    100% of the face's triangles land on painted skin in the avatar's sheet, and
    the item's own map has nothing but blank padding where they read - which is
    the white, eyeless mask under the helmet the game showed.

    So the sheet is bound over the item's face materials, and they become ONE
    material, `<item> face`: one sheet is one shader, and the .jms material name
    is the shader tool.exe looks for. Nothing is re-modelled - the head keeps
    the shape the helmet was built round, only its paint changes.
    """
    name, _rgba, width, height = sheet
    if not os.path.exists(path):
        log("port: %s was not written, so the face keeps the item's own map"
            % os.path.basename(path))
        return 0
    mesh = object_data.data
    wanted = set()
    for index, slot in enumerate(mesh.materials):
        if slot is None:
            continue
        flat = glb_model.flatten(slot.name or "")
        if flat.startswith("face") or flat.startswith("body"):
            wanted.add(index)
    if not wanted:
        return 0
    image = bpy.data.images.load(path, check_existing=False)
    image.reload()
    image.pack()
    material = bpy.data.materials.new(tag_name(stem, "face"))
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = image
    surface = next((node for node in nodes if node.type == "BSDF_PRINCIPLED"), None)
    if surface is not None:
        links.new(texture.outputs["Color"], surface.inputs["Base Color"])
        for socket_name, value in (("Metallic", 0.0), ("Roughness", 1.0),
                                   ("Specular IOR Level", 0.0),
                                   ("Specular", 0.0)):
            socket = surface.inputs.get(socket_name)
            if socket is not None:
                socket.default_value = value
    mesh.materials.append(material)
    target = len(mesh.materials) - 1
    moved = 0
    was_face = set()
    for polygon in mesh.polygons:
        if polygon.material_index in wanted:
            polygon.material_index = target
            was_face.add(polygon.index)
            moved += 1
    # The item's own face coordinates are kept exactly as its container wrote
    # them. They were laid out on the avatar's face sheet, which is the sheet
    # bound over them here, so eyes, brows, nose and mouth land where the
    # artist drew them. Re-projecting the face into a hand-tuned band of the
    # sheet (which this pass used to do) threw that away: measured on the sheet
    # the avatar is painted on, a band from v 0.08 to 0.95 lifts the mouth into
    # the beard at the chin and drops the brows on to the eyes.
    for index in range(len(mesh.materials) - 1, -1, -1):
        if any(polygon.material_index == index for polygon in mesh.polygons):
            continue
        mesh.materials.pop(index=index)
    log("port: the item's own face is painted with %s (%dx%d) - the sheet its "
        "UVs were laid out for, which is the avatar's, not the item's base map; "
        "%d face/neck face(s) became the one material %r"
        % (os.path.basename(path), width, height, moved, material.name))
    # A material of its own means a shader of its own, and the engine does not
    # invent one: with no tag of that name it draws the head in its stock white
    # shader, which reads exactly like a blank face texture.
    log("port: the head needs a shader_model whose tag name is exactly %r, with "
        "that sheet as its base map (%s in bitmaps\\, HEK copy) - without it the "
        "engine draws the head white"
        % (material.name, os.path.splitext(os.path.basename(path))[0]))
    return moved


def refit_ported(object_data, materials, head_materials, box):
    """Give the ported head back the proportions the export authored.

    A whole body is fitted joint by joint, and the head straddles two of those
    joints - the neck and the head - whose bones the fit scales and turns by
    different amounts. A face blended between the two comes out stretched: on
    the first real export it arrived 6.7% wider and 3.5% shorter than the file's
    own head, which reads as a squashed face and a brow that covers the eyes.
    Halo's animations move the bones, not the mesh, so the shape has to be right
    before the bones carry it.

    The export's own proportions are restored, at the height the fit gave the
    head, about the head's own centre - and only the ported vertices move, so
    the item's geometry is exactly what it was.
    """
    if head_materials is None:
        return None
    if not isinstance(head_materials, (list, tuple, set)):
        head_materials = [head_materials]
    if not box or not materials or not head_materials:
        return None
    mesh = object_data.data
    head_slots = {index for index, slot in enumerate(object_data.material_slots)
                  if slot.material in head_materials}
    every_slot = {index for index, slot in enumerate(object_data.material_slots)
                  if slot.material in materials}
    moved = set()
    head_used = set()
    for polygon in mesh.polygons:
        if polygon.material_index in every_slot:
            moved.update(polygon.vertices)
            if polygon.material_index in head_slots:
                head_used.update(polygon.vertices)
    if not head_used or not moved:
        return None
    points = [mesh.vertices[index].co for index in head_used]
    low = [min(point[axis] for point in points) for axis in range(3)]
    high = [max(point[axis] for point in points) for axis in range(3)]
    now = [high[axis] - low[axis] for axis in range(3)]
    # Halo space is (depth, width, height); the export is (width, height, depth).
    # The same three extents, turned once by to_halo_space.
    want = [box[1][2] - box[0][2], box[1][0] - box[0][0], box[1][1] - box[0][1]]
    if min(now) <= 0 or min(want) <= 0:
        return None
    # The height the fit gave the head is kept; width and depth are brought back
    # into the export's own ratio to it.
    scale = now[2] / want[2]
    factors = [(want[axis] * scale) / now[axis] for axis in range(3)]
    if not all(0.5 <= factor <= 2.0 for factor in factors):
        log("port: the head's proportions are off by %s of the export's own - "
            "too far to correct, left as the fit put it"
            % ", ".join("x%.2f" % factor for factor in factors))
        return None
    centre = [(low[axis] + high[axis]) / 2.0 for axis in range(3)]
    for index in moved:
        point = mesh.vertices[index].co
        mesh.vertices[index].co = tuple(
            centre[axis] + (point[axis] - centre[axis]) * factors[axis]
            for axis in range(3))
    mesh.update()
    return factors


# How much neck to keep under the chin, as a share of the head's own height.
# A collar sits below the jaw and the suit's own neck hole is narrower than the
# head, so the band between the two is the avatar's neck and it is meant to be
# skin. Cutting the whole body away took it with the torso and left the chin
# resting on the collar - no neck at all - on every avatar whose body is whole.
NECK_KEPT = 0.22
# How much of the ported head is kept when it is brought into the item's helmet.
# Measured against the avatar's own arms-down export - the item as the site
# draws it, which is the look authority - the ported head is that export's head
# exactly: a similarity fit over all 428 skin points lands its 648 points at
# 0.006 units of residual (0.1 mm) at scale 1.1621, which is 1/0.86 to four
# figures, with a 0.02 degree turn. So the head belongs at full size. At 0.86 it
# stood 14% small and 0.8 of a unit back from where the export holds it, and the
# forehead fell under the helmet's brow, so the opening showed the shell's dark
# lining as a band above the eyes (measured on v365: the dark band over the
# brows reads 1.6 units taller than the reference's). The fit's leftover is the
# placement, and it is carried by SKIN_FORWARD and SKIN_UP below.
SKIN_FIT = 1.0
# Where the export holds the head, in build units, over where the head joint
# alone puts it: the same similarity fit leaves 0.54 units forward and 0.03 up.
# Built, the head measures nose x 7.98 and crown 76.78, against the export's
# 8.45 and 77.57: it stands 0.8 of a unit below the export because this
# helmet's top is 0.84 lower - straightening took the export's 8.48 degree tilt
# out of the shell - and the crown-lift rule then keeps the crown 0.66 under the
# top this helmet has. Lifting the head another 0.3 draws the scalp through the
# crown (measured on v330), so this is as high as a straightened shell allows.
# The face's own place is the export's, and nothing else is added: on v330 the
# head was carried 0.54 of a unit forward on top of the fit, and built, its
# throat stood at x 7.98 where the export's own throat stands at 6.48 (measured
# at build z 63) - the skin lay over the collar's rim and hid the grey chest
# plate behind it. The forward term is gone; the neck is tucked below the jaw
# instead (NECK_TUCK), so the face keeps its place and the collar reads.
SKIN_FORWARD = 0.0
SKIN_UP = 0.03
# How far the skin below the jaw is drawn back, in build units, so the neck
# passes inside the collar the item ships. The avatar's neck is a cone: 12.4
# wide at the jaw, and the collar's hole is 6.7, so the band can never fit in
# the hole; what makes the reference read is that the collar's rim stands in
# front of it. Measured on v330, the rim at build z 67.6 stands at x 5.68 while
# the skin above it stands at 6.5, so the skin covers the rim; the export's rim
# (z 68.99, x 6.24) stands in front of its own skin. The band is drawn back by
# this much, tapering to nothing at the jaw, and the face does not move.
NECK_TUCK = 0.0
# The jaw's height in the pre-lift build units this loop works in, and the
# distance below it over which the tuck fades out.
NECK_JAW = 66.1
NECK_FADE = 5.0
# The neck is a different case: the collar the item ships was drawn around
# Halo's own neck, and the ported band is 6.66 build units across at its widest
# against a collar hole 6.2 wide. 0.90 puts it at 5.99, inside the hole with
# 3.4% to spare, and the head's jaw closes over the joint.
NECK_FIT = 0.90

# How wide the neck is, as a share of the narrower half-width of the head. The
# cut keeps the band under the chin and nothing else, and the head's own box is
# what says where the chin is, so the band is a cylinder up the head's axis. A
# body is wider than this at the shoulders: on the avatar this was measured on
# the head is 0.161 m either side of the nose and the T-pose arms reach 0.711 m,
# so half the head's half-width keeps the neck and takes the rest.
NECK_RADIUS = 0.5


def cut_body(object_data, material, head_materials=None, neck=NECK_KEPT):
    """Take the avatar's own body out from under a costume, once it is scaled.

    A costume is the whole figure: the site draws the suit instead of a body,
    and the export still carries the body underneath it. Left in, that body is
    not hidden - it is a centimetre proud of the armour's sleeve in places - so
    bare arms show through the suit and the skin fights the shell in the game.

    It cannot simply be left out of the port, because it is what the fit
    measures the avatar against: a head alone measures 0.55 m, the fit reads
    that as a broken export, and the model came out 2.5 m tall. So the body
    comes through the fit and is cut away here, after every scale is settled.

    The neck stays. The body mesh is where the neck is, and the band under the
    chin - from the jaw down about a fifth of the head's height - is what shows
    between the head and the suit's collar. Cutting the material wholesale took
    the neck with it and left the chin sitting on the armour; keeping this band
    puts skin back where the suit's neck hole is, with the rest of the band
    hidden inside the collar. Everything else - torso, arms, legs - goes, and
    the arms are what need saying twice: they are held out at shoulder height,
    so a cut drawn by height alone lets them through (see the axis measured
    below), and a body left under a sleeve shows bare skin between the strips
    of it. A face goes if it is below the floor OR away from the head's axis.
    """
    mesh = object_data.data
    slots = {index for index, slot in enumerate(object_data.material_slots)
             if slot.material is material}
    if not slots:
        return 0
    # Where the jaw is, so the band can be measured from the head itself rather
    # than from a number guessed per avatar. The mesh is still y-up here: the
    # turn into Halo's axes happens after every scale is settled.
    floor = None
    axis = None
    radius = None
    head_slots = {index for index, slot in enumerate(object_data.material_slots)
                  if head_materials and slot.material in head_materials}
    if head_slots:
        points = [mesh.vertices[index].co for polygon in mesh.polygons
                  if polygon.material_index in head_slots
                  for index in polygon.vertices]
        if points:
            low = min(point.y for point in points)
            high = max(point.y for point in points)
            floor = low - neck * (high - low)
            # The head's axis, so the neck can be told from the shoulders. A
            # height alone cannot do it: this avatar is 1.167 m tall at the top
            # of the body and its T-pose arms sit at 1.05..1.17 m, which is
            # ABOVE the head's bottom (1.129 m) - so a floor drawn below the
            # head, which is what a share of the head's height below its lowest
            # point is, leaves every one of those arm faces above the cut and
            # they show through the sleeve. Distance from the head's axis does
            # not care where the arms are held.
            axis = ((min(point.x for point in points) + max(point.x for point in points)) / 2.0,
                    (min(point.z for point in points) + max(point.z for point in points)) / 2.0)
            radius = NECK_RADIUS * min(
                (max(point.x for point in points) - min(point.x for point in points)) / 2.0,
                (max(point.z for point in points) - min(point.z for point in points)) / 2.0)
    working = bmesh.new()
    working.from_mesh(mesh)
    faces = []
    for face in working.faces:
        if face.material_index not in slots:
            continue
        verts = list(face.verts)
        if floor is not None and max(vert.co.y for vert in verts) < floor:
            faces.append(face)
            continue
        if axis is not None:
            centre_x = sum(vert.co.x for vert in verts) / len(verts)
            centre_z = sum(vert.co.z for vert in verts) / len(verts)
            if ((centre_x - axis[0]) ** 2 + (centre_z - axis[1]) ** 2) ** 0.5 > radius:
                faces.append(face)
    bmesh.ops.delete(working, geom=faces, context="FACES")
    working.to_mesh(mesh)
    working.free()
    mesh.update()
    return len(faces)


def join_meshes(meshes, name):
    if not meshes:
        return None
    if len(meshes) > 1:
        # The OBJ importer leaves its axis matrix on the object and the item's
        # points in the item's own space; join converts each object's points
        # into the active object's space, so a mesh this tool built (matrix
        # identity) would be turned by that axis matrix while the item was not,
        # and to_halo_space would then turn the turned one again. Every object
        # is given the item's matrix first, so the join is a straight copy and
        # the whole model reaches to_halo_space in one space.
        matrix = meshes[0].matrix_world.copy()
        # The same goes for texture coordinates. Join merges a layer by name,
        # and the .obj importer calls its own UVMap while a mesh built here
        # calls its uv0 - so the head's coordinates would land in a second layer
        # while its faces read the item's, which is empty for them, and the
        # painted face would sample one texel. One name, one layer.
        wanted = (meshes[0].data.uv_layers[0].name
                  if meshes[0].data.uv_layers else None)
        for object_data in meshes[1:]:
            object_data.matrix_world = matrix
            layers = object_data.data.uv_layers
            if wanted and len(layers):
                layers[0].name = wanted
        bpy.context.view_layer.update()
        bpy.ops.object.select_all(action="DESELECT")
        for object_data in meshes:
            object_data.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        bpy.ops.object.join()
        meshes = [bpy.context.view_layer.objects.active]
    merged = meshes[0]
    merged.name = name
    merged.data.name = name
    return merged


# How close two ported vertices have to be to be the same point on the surface.
# A 360sona export cuts the face into a left half and a right half that meet
# down the nose, and the two halves do not share a vertex: the halves' centreline
# vertices were measured 5.1 micrometres apart, max, on this avatar. That is the
# same point split across two objects, not a gap, so 20 micrometres welds it and
# is far too small to touch anything the artist modelled.
SEAM_WELD = 2e-5

AUTHORED_BODY_HEIGHT = 1.4

def weld_seam(object_data, materials, distance=SEAM_WELD):
    """Weld the vertices an export splits where one surface meets itself.

    The face arrives as two meshes, one holding the triangles right of the nose
    and one the triangles left of it, and no vertex is shared between them. Blender
    smooth-shades a vertex from the faces that use it, so at the join each half
    averages only its own side: measured either side of this head's centreline,
    the two normals differed by a median 24 degrees and up to 55. A surface with
    a 24 degree kink down the middle of it draws exactly that - a crease along
    the nose and forehead - whatever colour the two halves are painted.

    Welding the coincident vertices makes the join one vertex with both halves'
    faces around it, so one normal is computed for it and the surface shades as
    the one continuous surface it is. Only the ported avatar's own vertices are
    welded, so the item is left exactly as its container authored it. Returns
    how many vertices were merged away.
    """
    if not materials:
        return 0
    mesh = object_data.data
    slots = {index for index, slot in enumerate(object_data.material_slots)
             if slot.material in materials}
    if not slots:
        return 0
    wanted = set()
    for polygon in mesh.polygons:
        if polygon.material_index in slots:
            wanted.update(polygon.vertices)
    if not wanted:
        return 0
    working = bmesh.new()
    working.from_mesh(mesh)
    working.verts.ensure_lookup_table()
    before = len(working.verts)
    bmesh.ops.remove_doubles(working, verts=[working.verts[index]
                                           for index in sorted(wanted)],
                             dist=distance)
    merged = before - len(working.verts)
    working.to_mesh(mesh)
    working.free()
    mesh.update()
    return merged


# Two vertices closer than this are the same point. The exported item carries
# exact copies - 5,023 vertices standing on 1,987 positions, 3,036 spare copies -
# so a seam is two surfaces that happen to touch rather than one surface. The
# copies are at the same coordinates, so merging them moves nothing.
SURFACE_WELD = 1e-4


def weld_surface(object_data, distance=SURFACE_WELD):
    """Make the copies of a point one vertex, so the surface is joined up.

    Skin weights are per vertex. Wherever two copies of a point sit on each other
    they are weighted apart, and the game draws the seam as a split - the plates
    read as detached, the shading breaks into facets at every join, and a tear
    search cannot see the edge it should repair because the edge does not exist.
    Measured on the item as it arrives: 5,023 vertices on 1,987 positions, all of
    them exact copies. Merging them changes no coordinate; it makes one surface
    out of two that were touching. Returns how many copies went away.
    """
    mesh = object_data.data
    # A surface is a set of faces that share EDGES. Measured on this asset by
    # shared index edge it has 552 surfaces, and its two sleeves are 355 faces
    # each - the sleeve is not part of the chest. Copies of a point are welded
    # within one surface only. Welding across surfaces is what turns two pieces
    # that merely touch into one piece with an arm bone at one end of an edge and
    # a chest bone at the other, which cannot be skinned without a tear.
    parent = {}

    def find(index):
        while parent.get(index, index) != index:
            parent[index] = parent.get(parent[index], parent[index])
            index = parent[index]
        return index

    def union(first, second):
        first, second = find(first), find(second)
        if first != second:
            parent[second] = first

    owner = {}
    for number, polygon in enumerate(mesh.polygons):
        corners = list(polygon.vertices)
        for step in range(len(corners)):
            first, second = corners[step], corners[step - 1]
            key = (first, second) if first <= second else (second, first)
            if key in owner:
                union(number, owner[key])
            else:
                owner[key] = number
    place = {}
    for vertex in mesh.vertices:
        key = (round(vertex.co.x, 4), round(vertex.co.y, 4), round(vertex.co.z, 4))
        place.setdefault(key, []).append(vertex.index)
    working = bmesh.new()
    working.from_mesh(mesh)
    working.verts.ensure_lookup_table()
    before = len(working.verts)
    groups = []
    for copies in place.values():
        if len(copies) < 2:
            continue
        apart = {}
        for index in copies:
            apart.setdefault(find(index), []).append(index)
        for members in apart.values():
            if len(members) > 1:
                groups.append([working.verts[index] for index in members])
    for members in groups:
        bmesh.ops.pointmerge(working, verts=members, merge_co=members[0].co.copy())
    merged = before - len(working.verts)
    if merged:
        working.to_mesh(mesh)
        mesh.update()
    working.free()
    return merged


def rings_the_face(corners, mesh):
    """Whether a face across this border would close the helmet's face opening.

    The item is a costume of thin shells, and the helmet's front is a rim: the
    bare helmet is a bowl open at the face, and the head is what fills it. A cap
    across that rim is a lid between the wearer and the world - measured on
    v360 it stood at x 9.69, 3.8 units in front of the face, and drew as one
    black rectangle over the whole opening, because a cap has no UVs of its own
    and its laid-out patch lands on the dark side of the atlas.

    The test is the material on the other side of the loop: the helmet's opening
    is the only border in the helmet whose outline has the *face* inside it. A
    cap across a plate's own rim has the same plate behind it and is kept, which
    is why this asks about a different material and not about any surface: the
    any-surface answer was measured on v358 and withheld 176 caps, opening the
    helmet's own shell.
    """
    if len(corners) < 3:
        return False
    mine = set()
    for vertex in corners:
        for face in vertex.link_faces:
            mine.add(face.material_index)
    middle = Vector()
    for vertex in corners:
        middle += vertex.co
    middle /= len(corners)
    normal = Vector()
    for index, vertex in enumerate(corners):
        here = vertex.co - middle
        there = corners[(index + 1) % len(corners)].co - middle
        normal += here.cross(there)
    if normal.length < 1e-9:
        return False
    normal.normalize()
    across = Vector((0.0, 0.0, 1.0))
    if abs(normal.z) > 0.9:
        across = Vector((1.0, 0.0, 0.0))
    one = normal.cross(across).normalized()
    two = normal.cross(one)
    outline = [((vertex.co - middle).dot(one), (vertex.co - middle).dot(two))
               for vertex in corners]
    low = (min(spot[0] for spot in outline), min(spot[1] for spot in outline))
    high = (max(spot[0] for spot in outline), max(spot[1] for spot in outline))
    ring = set(corners)
    for vertex in mesh.verts:
        if vertex in ring:
            continue
        theirs = {face.material_index for face in vertex.link_faces}
        if not theirs or theirs <= mine:
            continue
        spot = ((vertex.co - middle).dot(one), (vertex.co - middle).dot(two))
        if not low[0] <= spot[0] <= high[0] or not low[1] <= spot[1] <= high[1]:
            continue
        if inside_outline(spot[0], spot[1], outline):
            return True
    return False


def inside_outline(a, b, outline):
    """Whether the point (a, b) lies inside a flat outline, by ray crossing."""
    inside = False
    for index, one in enumerate(outline):
        two = outline[(index + 1) % len(outline)]
        if (one[1] > b) != (two[1] > b):
            cross = ((two[0] - one[0]) * (b - one[1]) / (two[1] - one[1])
                     + one[0])
            if a < cross:
                inside = not inside
    return inside


# v365: how far behind an open rim the item's own paint can lie for the opening
# to count as already closed. A built unit is 0.0192 m, so CAP_REACH is 3.1
# units (5.8 cm) and CAP_LAY_ON is 0.70 mm (0.036 units). Measured on the v364
# build, the caps that lid a painted recess hit the paint behind them at 1.0
# to 12.5 mm, and the caps that lie on their own rim's sheet (the flat back of
# a plate) at 0.10 to 0.60 mm: the two bands do not overlap.
CAP_COVER = 0.80
CAP_OWN = 0.30
CAP_REACH = 0.06
CAP_LAY_ON = 0.0007


def outline_normal(points):
    """The unit normal of a flat outline, by Newell's method."""
    normal = Vector((0.0, 0.0, 0.0))
    for index, one in enumerate(points):
        two = points[(index + 1) % len(points)]
        normal.x += (one.y - two.y) * (one.z + two.z)
        normal.y += (one.z - two.z) * (one.x + two.x)
        normal.z += (one.x - two.x) * (one.y + two.y)
    if normal.length > 1e-18:
        normal.normalize()
    return normal


def behind_the_opening(points, normal, tree, reach, rim):
    """How much of an open rim has other geometry behind it, on either side.

    Samples the flat outline the rim describes - the centre, and points part
    way from the centre to every edge's middle and every corner - and shoots a
    ray from each, either way along the outline's normal, starting 0.04 mm off
    the rim's own plane so the rim's faces are not counted as lying behind it.
    Returns, for +normal and for -normal, (share, own share, own median): share
    is the fraction of samples that hit any face within ``reach``, own share
    the fraction that hit a face of ``rim`` itself, and own median the median
    distance of those hits (-1 where there are none).
    """
    middle = Vector((0.0, 0.0, 0.0))
    for point in points:
        middle += point
    middle /= len(points)
    samples = [middle]
    for index, one in enumerate(points):
        two = points[(index + 1) % len(points)]
        edge_middle = (one + two) * 0.5
        for part in (0.45, 0.75):
            samples.append(middle + (edge_middle - middle) * part)
        for part in (0.5, 0.8):
            samples.append(middle + (one - middle) * part)
    rim_faces = {face.index for face in rim}
    sides = []
    for side in (normal, -normal):
        hits = 0
        own = []
        for sample in samples:
            where, _axis, index, distance = tree.ray_cast(
                sample + side * 0.00004, side, reach)
            if where is not None:
                hits += 1
                if index in rim_faces:
                    own.append(distance + 0.00004)
        own.sort()
        own_median = own[len(own) // 2] if own else -1.0
        sides.append((hits / float(len(samples)),
                      len(own) / float(len(samples)), own_median))
    return sides


def uncollapse_cap_uvs(face, layer, middle):
    """Keep every triangle of a cap's own fan off a single line of the sheet.

    A plate's back takes its corners' coordinates from the plate it backs, and
    where that plate's own mapping folds - the chest fan maps its two halves
    onto one cell - two corners of the cap stand on one coordinate. The .jms
    splits a face into a fan from its first corner, and a fan triangle whose
    corners lie on one line of the sheet draws one stretched row of paint.
    Such a corner steps one texel (1/1024) off the line, to the side of the
    rim's own coordinates, exactly as open_collapsed_uvs steps a collapsed
    triangle; returns the number of corners moved.
    """
    loops = list(face.loops)
    if len(loops) < 4:
        return 0
    step = 1.0 / 1024.0
    moved = 0
    for _pass in range(2):
        for k in range(1, len(loops) - 1):
            one, two, three = (loops[0][layer].uv.copy(), loops[k][layer].uv.copy(),
                               loops[k + 1][layer].uv.copy())
            if abs((two.x - one.x) * (three.y - one.y)
                   - (two.y - one.y) * (three.x - one.x)) > 1e-9:
                continue
            if (two - one).length > (three - one).length:
                corner, other = loops[k + 1], two
            else:
                corner, other = loops[k], three
            here = corner[layer].uv.copy()
            along = other - one
            if along.length <= 1e-12:
                # Both corners stand on the first corner: step up the sheet.
                across = Vector((0.0, 1.0))
            else:
                across = Vector((-along.y, along.x)).normalized()
            side = (middle - here).dot(across)
            if side < 0.0:
                across = -across
            spot = here + across * step
            corner[layer].uv = (round(min(max(spot.x, 0.0), 1.0), 6),
                                round(min(max(spot.y, 0.0), 1.0), 6))
            moved += 1
    return moved


def close_borders(object_data):
    """Put a face across every open border the item's own paint does not cover.

    The item is a costume of thin shells: sleeves and trouser legs are open
    tubes, and every armour plate is a wafer whose rim has no face on it. Halo
    draws one side of a triangle, so an open rim is something to see through -
    the background shows at the edges of the armour, and looking down an arm
    shows the inside of the sleeve. The mirrored copy of every triangle in the
    .jms answers the single-sided triangles, but it cannot answer a hole: there
    is nothing there to draw.

    So a border loop is closed with one face of its own - unless the opening is
    already painted (v365). The export is a set of plates laid over each other:
    an opening in one plate usually has the plates behind it, mapped to their
    own paint. A flat cap across such an opening has no UVs of its own, so it
    was laid out from its nearest neighbour and drew a stretched patch over
    the paint the item already carries. Measured on the v365 build, 182 border
    rings come back to their start and 93 of them lid a painted opening (both
    shoulder pads' fronts among them): the share of interior rays that find
    other geometry within CAP_REACH on one side is CAP_COVER (0.80) or more,
    and the faces they find are not the rim's own sheet. Those caps are not
    made.

    A rim whose own sheet lies in the cap's own plane - the flat back of a
    plate, or the open edge of a recess whose own faces are mapped to its
    paint - is kept: the faces of its own rim lie within CAP_LAY_ON (0.70 mm)
    of the cap and cover at least CAP_OWN (0.30) of its outline's rays, or
    CAP_COVER of them where other paint covers the opening too. The cap then
    takes each corner's texture coordinate from those faces, so it draws the
    sheet's own paint. Measured on the v365 build, 54 rings pass this test
    (the back of the chest's fan and of its belly plate among them). Nothing
    moves and no cap is added outside the outline the model already has.
    Returns (loops closed, faces added, borders left open, rims left without
    a cap because the item already paints them).
    """
    mesh = object_data.data
    working = bmesh.new()
    working.from_mesh(mesh)
    working.verts.ensure_lookup_table()
    working.faces.ensure_lookup_table()
    border = [edge for edge in working.edges if len(edge.link_faces) == 1]
    if not border:
        working.free()
        return 0, 0, 0, 0
    around = {}
    face_at = {}
    for edge in border:
        one, two = edge.verts
        around.setdefault(one, []).append(two)
        around.setdefault(two, []).append(one)
        face_at[(one, two)] = edge.link_faces[0]
        face_at[(two, one)] = edge.link_faces[0]
    under = list(working.faces)
    for index, face in enumerate(under):
        face.index = index
    tree = BVHTree.FromBMesh(working)
    uv_layers = list(working.loops.layers.uv.values())
    walked = set()
    closed = 0
    added = 0
    left = 0
    painted = 0
    for edge in border:
        one, two = edge.verts
        if (one, two) in walked or (two, one) in walked:
            continue
        ring = [one, two]
        rim = [face_at[(one, two)]]
        walked.add((one, two))
        walked.add((two, one))
        while True:
            last = ring[-1]
            step = None
            for other in around.get(last, ()):
                if (last, other) in walked:
                    continue
                step = other
                break
            if step is None:
                break
            walked.add((last, step))
            walked.add((step, last))
            ring.append(step)
            rim.append(face_at[(last, step)])
            if step is ring[0]:
                break
        if len(ring) < 4 or ring[-1] is not ring[0]:
            # A border that does not come back to where it started is not a
            # hole with an outline; there is no face to put across it.
            left += 1
            continue
        corners = [vertex for vertex in ring[:-1]]
        if len(corners) > 3 and len({vertex.index for vertex in corners}) != len(corners):
            left += 1
            continue
        if rings_the_face(corners, working):
            left += 1
            continue
        points = [vertex.co.copy() for vertex in corners]
        normal = outline_normal(points)
        its_own_back = False
        if normal.length > 0.0:
            sides = behind_the_opening(points, normal, tree, CAP_REACH, rim)
            _share, own_share, own_median = max(
                sides, key=lambda side: (side[1], side[0]))
            covered = max(side[0] for side in sides) >= CAP_COVER
            on_own_sheet = 0.0 <= own_median <= CAP_LAY_ON
            if on_own_sheet and (own_share >= CAP_COVER
                                 or (own_share >= CAP_OWN and not covered)):
                its_own_back = True
            elif covered:
                painted += 1
                continue
        try:
            face = working.faces.new(corners)
        except ValueError:
            left += 1
            continue
        if its_own_back:
            # The plate's own back: every corner reads the coordinate its
            # rim's faces give that point, so the cap draws the plate's paint.
            for layer in uv_layers:
                for loop in face.loops:
                    seen = []
                    for other in rim:
                        for rim_loop in other.loops:
                            if rim_loop.vert.index == loop.vert.index:
                                seen.append(rim_loop[layer].uv.copy())
                    if seen:
                        u = sum(uv.x for uv in seen) / len(seen)
                        v = sum(uv.y for uv in seen) / len(seen)
                        loop[layer].uv = (round(u, 6), round(v, 6))
            for layer in uv_layers:
                middle = Vector((0.0, 0.0))
                count = 0
                for other in rim:
                    for rim_loop in other.loops:
                        middle += rim_loop[layer].uv
                        count += 1
                if count:
                    middle /= count
                    uncollapse_cap_uvs(face, layer, middle)
        closed += 1
        added += 1
    if added:
        working.to_mesh(mesh)
        mesh.update()
    working.free()
    return closed, added, left, painted


def body_fit(armature, authored=AUTHORED_BODY_HEIGHT):
    """How much bigger the Halo biped is than the body the items are authored for.

    Items are modelled on a small avatar body - a beret at 1.40 m, a tee at 0.91 m
    - while the Halo biped is a 2.1 m Spartan. Left alone, the beret hangs at chest
    height and the tee wraps the thighs. One uniform factor per item, measured from
    the biped itself rather than typed in, lifts the whole item so its heights land
    on the same parts of the taller body. It is a fit, not a normalisation to a
    fixed height: the item keeps its own proportions.
    """
    if not armature or not armature.data.bones:
        return 1.0
    matrix = armature.matrix_world
    heights = []
    for bone in armature.data.bones:
        heights.extend([(matrix @ bone.head_local).z, (matrix @ bone.tail_local).z])
    # Floor to the top of the head. Measuring the bare span counts a foot bone
    # whose tail sits below the floor and reports a body 0.27 m taller than the
    # one the garments have to land on.
    metres = max(heights) / HALO_UNITS_PER_METRE
    if metres <= 0.0:
        return 1.0
    return metres / authored


def stand_axis(mesh, avatar, low=0.60, high=3.00):
    """Which axis the model stands up along.

    Neither the item's file nor the avatar's is reliably y-up: an .obj arrives
    z-up, a .glb y-up, and the port rotates one into the other's space. Reading
    height off a fixed axis therefore measures whatever happens to lie along it
    - on the 360sona avatar that was 0.417 m of depth, and the avatar was then
    scaled x4.578 into a 6.9 m giant. The tallest span of the avatar itself is
    its height, which is true of any standing figure, so that is the axis used.
    """
    points = mesh.data.vertices
    spans = []
    for axis in range(3):
        values = [points[index].co[axis] for index in avatar]
        if values:
            spans.append(max(values) - min(values))
        else:
            spans.append(0.0)
    order = sorted(range(3), key=lambda axis: -spans[axis])
    for axis in order:
        if low <= spans[axis] <= high:
            return axis
    return order[0]


def keep_shape_scale(mesh, avatar, fit, authored=AUTHORED_BODY_HEIGHT, axis=None):
    """Bring a kept-shape model onto Halo's scale, one factor a part.

    Halo cannot rescale a biped: the model's nodes are the skeleton its animation
    graph drives by name, and the weapon in the hand, the pickup and the collision
    capsule are all placed from them. So the model comes onto Halo's scale, and it
    comes there by ONE uniform factor per part - never by stretching an axis,
    which is what changes a mesh's shape:

      * the avatar is scaled to the biped's height, fit x the 1.40 m body items
        are authored for, so it ends exactly as tall as Halo's biped;
      * the item, authored for that same 1.40 m body, is scaled by fit, so it
        still covers the body it was made for.

    `avatar` is the set of vertex indices belonging to the ported avatar; the
    rest is the item. Returns the measurements that were applied, or None when
    there is no avatar under the item to measure (nothing is moved then).
    """
    points = mesh.data.vertices
    if axis is None:
        axis = stand_axis(mesh, avatar)
    item = [vertex.co[axis] for index, vertex in enumerate(points)
            if index not in avatar]
    head = [points[index].co[axis] for index in avatar]
    item_height = (max(item) - min(item)) if item else 0.0
    avatar_height = (max(head) - min(head)) if head else 0.0
    biped_height = fit * authored
    if avatar_height <= 0.0 or item_height <= 0.0 or biped_height <= 0.0:
        return None
    if avatar_height < 0.60:
        # No avatar is 0.6 m tall. A height this small means the mesh it was
        # measured from is not the body - a broken export, or a sliver of one -
        # and scaling it to the biped would multiply the whole model into a
        # giant: measured on a 360sona export carrying a 34-triangle body, the
        # avatar went x4.578 and the model came out 6.9 m tall.
        return None
    to_biped = biped_height / avatar_height
    for index, vertex in enumerate(points):
        grow = to_biped if index in avatar else fit
        vertex.co = (vertex.co.x * grow, vertex.co.y * grow, vertex.co.z * grow)
    mesh.data.update()
    return {"avatar_height": avatar_height,
            "avatar_scale": to_biped,
            "avatar_after": avatar_height * to_biped,
            "item_height": item_height,
            "item_scale": fit,
            "item_after": item_height * fit,
            "biped_height": biped_height,
            "axis": axis}


def biped_landmarks(armature):
    """Head, shoulder and waist heights of the biped, in metres."""
    if not armature:
        return {}
    matrix = armature.matrix_world

    def height(*names):
        for name in names:
            bone = armature.data.bones.get(name)
            if bone:
                return (matrix @ bone.head_local).z / HALO_UNITS_PER_METRE
        return None

    return {
        "head": height("bip01 head"),
        "shoulder": height("bip01 l clavicle", "bip01 spine1"),
        "waist": height("bip01 pelvis", "bip01 spine"),
    }


def garment_anchor(object_data, armature, authored=AUTHORED_BODY_HEIGHT):
    """Which edge of a garment goes where, so it hangs off the body it is on.

    Body height alone puts a tee's top at the sternum and leaves its hem around
    the thighs, because the avatar's torso is proportionally longer than the
    Spartan's. What fixes a garment's fit is the edge it is supported by: a top
    hangs from its shoulder seam, so its top edge goes on the shoulders; anything
    worn lower hangs from its waistband, so that edge goes at the waist. A hat is
    left alone - it already lands on the head - and so is a full suit, which is
    the whole body and grows from the floor.

    Returns (edge, height in metres) or None to leave the item to the body fit.
    """
    ys = [vertex.co.y for vertex in object_data.data.vertices]
    if not ys:
        return None
    low, high = min(ys), max(ys)
    if high - low >= 0.8 * authored:
        return None  # the whole body: no single edge to hang it from
    marks = biped_landmarks(armature)
    shoulder, waist = marks.get("shoulder"), marks.get("waist")
    if shoulder is None or waist is None:
        return None
    # Which part of the body this is has to be judged in the avatar's own frame -
    # the metres the item was modelled in - because the biped is a different,
    # taller body and its waist sits above a tee's middle.
    avatar_head = max(joint[2] for joint in NXE_JOINTS)
    avatar_waist = NXE_JOINTS[0][2]
    middle = (low + high) / 2.0
    if middle >= avatar_head:
        return None  # a hat: the body fit already puts it on the head
    if middle >= avatar_waist:
        return ("high", shoulder, "top edge on the shoulders")
    return ("high", waist, "waistband at the waist")


def whole_body(object_data, authored=AUTHORED_BODY_HEIGHT):
    """Is this item a body of its own, rather than a garment or a prop?

    A body spans the avatar from its feet to its helmet, so there is no edge to
    hang it from and no single scale that lands its joints on the bones. A hat,
    a tee or a pair of boots is not that: it is worn on a body, and the fit above
    is what puts it on the right part of one.
    """
    ys = [vertex.co.y for vertex in object_data.data.vertices]
    if not ys:
        return False
    return max(ys) - min(ys) >= 0.8 * authored


def to_halo_space(object_data, fit=1.0, keep_position=False, anchor=None):
    """Avatar items are y-up metres; the biped is z-up Halo units.

    Items face -z with y up; the biped faces -x with z up. So the point map is
    (x, y, z) -> (z, x, y), and a metre is HALO_UNITS_PER_METRE units.

    The item is left exactly where the file puts it: an item is authored at the
    place it is worn, so a tee sits at torso height and a ring out where a hand
    is. Sliding an item onto the centre line used to erase that.

    ``fit`` grows the item for a taller body. Cloth grows from the floor, so its
    heights land on the same parts of the biped. A solid prop grows where it
    stands instead: its position belongs to the hand wearing it, and scaling its
    height about the ground would push it sideways, off the hand and onto an arm.
    """
    object_data.matrix_world = object_data.matrix_world.Identity(4)
    mesh = object_data.data
    points = [(vertex.co.z, vertex.co.x, vertex.co.y) for vertex in mesh.vertices]
    if not points:
        return
    scale = HALO_UNITS_PER_METRE * fit
    for vertex, point in zip(mesh.vertices, points):
        vertex.co = (point[0] * scale, point[1] * scale, point[2] * scale)
    if keep_position:
        shift = []
        for axis in range(3):
            middle = (max(point[axis] for point in points)
                      + min(point[axis] for point in points)) / 2.0
            shift.append(middle * HALO_UNITS_PER_METRE - middle * scale)
        for vertex in mesh.vertices:
            vertex.co = (vertex.co[0] + shift[0], vertex.co[1] + shift[1],
                         vertex.co[2] + shift[2])
    if anchor:
        # Put the edge the garment hangs from onto the body part that carries it.
        edge, height = anchor[0], anchor[1]
        heights = [vertex.co[2] for vertex in mesh.vertices]
        current = min(heights) if edge == "low" else max(heights)
        move = height * HALO_UNITS_PER_METRE - current
        for vertex in mesh.vertices:
            vertex.co = (vertex.co[0], vertex.co[1], vertex.co[2] + move)
        log("%s anchored: its %s edge onto %.2f m, moved %.1f units"
            % (object_data.name, "lower" if edge == "low" else "upper",
               height, move))
    mesh.update()
    placed = [vertex.co for vertex in mesh.vertices]
    lowest = min(point[2] for point in placed)
    tallest = max(point[2] for point in placed)
    log("%s in Halo units: %.1f tall, from %.1f to %.1f (scale %.3f, fit %.2f)"
        % (object_data.name, tallest - lowest, lowest, tallest, scale, fit))

# ------------------------------------------------------------ fitting a body

# Which of the avatar's joints each part of Halo's biped is, and the joint that
# lies beyond it on the same bone. Avatar items are authored on the NXE skeleton
# in metres, so its joints are where the item's own joints are; Halo's biped is
# where the game's animations put them.
#
# Which way the fit goes is decided by the game, not by taste. Halo's animations
# carry a node transform for every frame, so a skeleton scaled down to a short
# item would be put back the moment the biped animates: the bones cannot be
# fitted to the mesh. The mesh is fitted to the bones instead - every joint is
# carried onto its bone, the bone between two joints turns the mesh with it, and
# the item keeps its own size everywhere else.
BODY_JOINTS = (
    (0, "bip01 pelvis", 1),
    (1, "bip01 spine", 5),
    (5, "bip01 spine1", 14),
    (14, "bip01 neck", 19),
    (19, "bip01 head", None),
    (12, "bip01 l clavicle", 20),
    (20, "bip01 l upperarm", 25),
    (25, "bip01 l forearm", 33),
    (33, "bip01 l hand", None),
    (16, "bip01 r clavicle", 22),
    (22, "bip01 r upperarm", 28),
    (28, "bip01 r forearm", 36),
    (36, "bip01 r hand", None),
    (2, "bip01 l thigh", 6),
    (6, "bip01 l calf", 11),
    (11, "bip01 l foot", None),
    (3, "bip01 r thigh", 8),
    (8, "bip01 r calf", 15),
    (15, "bip01 r foot", None),
)

# The item's own weights, mapped onto Halo's biped. The armour is authored on
# the NXE skeleton and every one of its points carries four joints and four
# weights from the artist who drew it - the belt on the pelvis, the gloves on
# the hands, the sleeves on the arm. Several NXE joints collapse onto one Halo
# bone (a thigh's upper and lower joints are one thigh; the fingers are the
# hand), so their weights are summed on the bone they hang from.
#
# This is the only ownership that ever matched the drawing: every bind computed
# here from nearest joints handed the belt and the pouches to Halo's hand bone,
# because its hand hangs beside the hip, and raising the arm drew them up as
# blades. The suit is bound the way the artist bound it instead.
NXE_BONE = {
    0: "bip01 pelvis", 1: "bip01 pelvis", 4: "bip01 spine",
    5: "bip01 spine1", 10: "bip01 spine1", 18: "bip01 spine1",
    14: "bip01 neck", 24: "bip01 neck", 19: "bip01 head",
    12: "bip01 l clavicle", 20: "bip01 l upperarm", 26: "bip01 l upperarm",
    27: "bip01 l upperarm", 25: "bip01 l forearm", 31: "bip01 l forearm",
    32: "bip01 l forearm", 33: "bip01 l hand", 37: "bip01 l hand",
    38: "bip01 l hand", 39: "bip01 l hand", 40: "bip01 l hand",
    41: "bip01 l hand", 42: "bip01 l hand", 43: "bip01 l hand",
    16: "bip01 r clavicle", 22: "bip01 r upperarm", 29: "bip01 r upperarm",
    30: "bip01 r upperarm", 28: "bip01 r forearm", 34: "bip01 r forearm",
    35: "bip01 r forearm", 36: "bip01 r hand", 44: "bip01 r hand",
    45: "bip01 r hand", 46: "bip01 r hand", 47: "bip01 r hand",
    48: "bip01 r hand", 49: "bip01 r hand", 50: "bip01 r hand",
    51: "bip01 l hand", 52: "bip01 l hand", 53: "bip01 l hand",
    54: "bip01 l hand", 55: "bip01 l hand", 56: "bip01 r hand",
    57: "bip01 r hand", 58: "bip01 r hand", 59: "bip01 r hand",
    60: "bip01 r hand", 61: "bip01 l hand", 62: "bip01 l hand",
    63: "bip01 l hand", 64: "bip01 l hand", 65: "bip01 l hand",
    66: "bip01 r hand", 67: "bip01 r hand", 68: "bip01 r hand",
    69: "bip01 r hand", 70: "bip01 r hand",
    2: "bip01 l thigh", 7: "bip01 l thigh",
    6: "bip01 l calf", 13: "bip01 l calf", 11: "bip01 l foot",
    21: "bip01 l foot", 3: "bip01 r thigh", 9: "bip01 r thigh",
    8: "bip01 r calf", 17: "bip01 r calf", 15: "bip01 r foot",
    23: "bip01 r foot",
}

# A leaf joint - the head, a hand, a foot - has no joint beyond it, so its own
# geometry would fall to the bone above it and the helmet would ride the neck.
# Each leaf carries a cap along its own bone, as long as the geometry nearest
# that joint actually reaches: measured from the mesh, not guessed.
BODY_FIT_INFLUENCES = 4

# A shell bigger than this is skin, not a plate: the avatar's own body mesh is
# one shell and has to fold at its joints. Everything smaller - a pauldron, a
# bracer, a boot - is one piece of armour, and one piece of armour rides one
# bone whole, so it cannot bend, tear or shear.
SHELL_SINGLE_BONE_MAX = 600

# Plates closer together than this touch: they are one piece of armour in two
# shells, a pad and the strap under it. Touching plates move together, so the
# one that picked the wrong bone is the one that changes, not the many.
PLATE_TOUCH = 3.0

# Rounds of neighbour averaging the FABRIC's own blend gets before the bind pose
# is applied. A cliff between two vertices of one sleeve - one at 0.85 collar and
# its neighbour at 0.85 arm - tears the edge between them when the arms come
# down. Two rounds inside each shell remove the cliff. Plates are not averaged:
# a plate rides one bone, so its vertices have nothing to average.
FABRIC_SMOOTHING = 4
# How much of one bone a vertex needs before it follows that bone whole. A
# vertex split 0.85 arm and 0.15 collar was being turned by the average of two
# turns 64 degrees apart, and the average is a pose neither bone holds: the
# sleeve shrinks toward the average pivot and the leftover shows as a fin at the
# shoulder. A vertex that is overwhelmingly one bone's rides that bone.
#
# Zero - every vertex follows its strongest bone whole - was tried as the shape
# guarantee and measured worse: standing the mesh in Halo's pose with it pulled
# the shoulder seam to x8.15, where the blend below holds it at x6.49. A costume
# authored in a T-pose has to travel seventy-nine degrees into Halo's arms-down
# bind, and across that angle a hard boundary between the chest and the arm can
# only open. The blend is the lesser evil at the one joint the source poses
# farthest from its own, and the re-stand at the end of the build keeps the pose
# consistent with the bones that ship.
# A pauldron is strapped to the arm, not to the girdle: it travels with the arm
# and never changes shape. The reference is explicit about it, and an earlier
# build that hung the pads on the collar bone left them behind on the shoulder
# while the arm came down - a different model from the one the user points at.
# What must not happen on the arm is a pad half on the clavicle and half on the
# arm, or blended between them: a blend bends a metal shell. So the whole shell
# goes to one arm bone at weight 1.0.
PADS_ON_THE_ARM = True

# How near a shoulder joint a small closed plate has to stand to be a pauldron.
# The pads' own middles sit about 3 units from the joint; a bracer is 15 out, so
# this reaches the pad and nothing further down the sleeve.
SHOULDER_PAD_REACH = 8.0

# The collar that fills the shoulder joint. A lifted arm turns about a point
# that stands above its own sleeve, so the sleeve swings out and leaves the
# joint bare: measured on the shipped build, the closest arm point stands 0.73
# from the torso at rest and 2.53 at eighty of shoulder. A sphere does not care
# which way the arm turns, so a collar of the suit centred on the joint covers
# the same gap at every angle. It rides the collar bone - the one bone the arm's
# turn does not move - and it is faceted like the rest of the armour, with the
# colour of the plates around it, so it reads as the shoulder of the suit.

# How far down the sleeve the shoulder's own turn is shared out. The reference
# draws the seam between the chest plate and the sleeve and says that is where
# the arm bends. The chest plate and the collar are rigid and the sleeve rides
# one arm bone whole, so the whole seventy-nine degrees of Halo's arms-down bind
# lands on the one ring of edges that crosses that seam - measured x6.13 the
# length it was authored at, which is a sheet, not a fold. Shared down this band
# instead, the bend is spread over several rings of the sleeve.
SHOULDER_SEAM = 3.5

FABRIC_SNAP = 0.0

# The joints whose geometry is a limb: an upper arm, a forearm, a hand, a
# thigh, a calf, a foot. These are scaled by their own stretch so the limb keeps
# its girth when the bone has to reach further than the item's does.
LIMB_UNIFORM = {2, 3, 6, 8, 11, 15, 20, 22, 25, 28, 33, 36}

# The range a joint's geometry may be stretched about its anchor. The anchors
# are exact, so this only softens the shear between a short Halo bone and the
# longer item bone beside it.
FIT_STRETCH_MIN = 0.8
FIT_STRETCH_MAX = 1.6


def halo_point(joint, fit=1.0):
    """One of the avatar's joints, in Halo's axes and units.

    ``to_halo_space`` maps (x, y, z) to (z, x, y) and scales by the fit, and the
    source joints have to be carried the same way or the fit would compare two
    different spaces - the same mistake that once bound every NXE item to the
    joints nearest the floor.
    """
    _parent, x, y, z = joint[:4]
    scale = HALO_UNITS_PER_METRE * fit
    return (z * scale, x * scale, y * scale)


def fit_unit(vector):
    size = math.sqrt(sum(value * value for value in vector))
    if size <= 1e-9:
        return None
    return tuple(value / size for value in vector)


def fit_length(vector):
    return math.sqrt(sum(value * value for value in vector))


def fit_between(first, second):
    return tuple(second[i] - first[i] for i in range(3))


def fit_shift(point, offset):
    return tuple(point[i] + offset[i] for i in range(3))


def fit_turn(first, second):
    """The 3x3 turn that carries one direction onto another."""
    a, b = fit_unit(first), fit_unit(second)
    if a is None or b is None:
        return ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    dot = max(-1.0, min(1.0, sum(a[i] * b[i] for i in range(3))))
    if dot > 1.0 - 1e-9:
        return ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    if dot < -1.0 + 1e-9:
        # Opposite directions: any axis square to `a` gives the same half turn.
        helper = (1.0, 0.0, 0.0) if abs(a[0]) < 0.9 else (0.0, 1.0, 0.0)
        axis = fit_unit((a[1] * helper[2] - a[2] * helper[1],
                         a[2] * helper[0] - a[0] * helper[2],
                         a[0] * helper[1] - a[1] * helper[0]))
        angle = math.pi
    else:
        axis = fit_unit((a[1] * b[2] - a[2] * b[1],
                         a[2] * b[0] - a[0] * b[2],
                         a[0] * b[1] - a[1] * b[0]))
        angle = math.acos(dot)
    x, y, z = axis
    cosine, sine = math.cos(angle), math.sin(angle)
    other = 1.0 - cosine
    return ((other * x * x + cosine, other * x * y - sine * z,
             other * x * z + sine * y),
            (other * x * y + sine * z, other * y * y + cosine,
             other * y * z - sine * x),
            (other * x * z - sine * y, other * y * z + sine * x,
             other * z * z + cosine))


def fit_turned(turn, point):
    return tuple(sum(turn[row][column] * point[column] for column in range(3))
                 for row in range(3))


def fit_gap(point, first, second):
    """Distance from a point to a segment, in plain numbers."""
    along = fit_between(first, second)
    length_sq = sum(value * value for value in along)
    if length_sq < 1e-9:
        return fit_length(fit_between(first, point))
    offset = fit_between(first, point)
    factor = max(0.0, min(1.0, sum(offset[i] * along[i] for i in range(3)) / length_sq))
    return fit_length(fit_between(
        point, fit_shift(first, tuple(value * factor for value in along))))


def fit_average_turn(pairs):
    """The one rotation a weighted set of rotations averages to.

    Averaging the turned *points* of two bones is what drags a shoulder inside
    out: two positions 79 degrees apart average to a point off the surface, and
    the band between them tears. Rotations average properly through their
    quaternions, so the result is a real rotation - an orthonormal turn - and the
    vertex that rides it keeps its own distance from the joint.
    """
    total = sum(weight for _turn, weight in pairs) or 1.0
    mixed = [0.0, 0.0, 0.0, 0.0]
    for turn, weight in pairs:
        quat = Matrix(turn).to_quaternion()
        value = [quat.w, quat.x, quat.y, quat.z]
        # q and -q are the same rotation, so each one has to be put in the same
        # hemisphere before they are added. Aligning to the first of the pair
        # instead made the answer depend on the order the bones happened to be
        # in: two vertices of one shoulder, weighted the same, could average to
        # opposite turns and tear the edge between them nine times its length.
        if value[0] < 0.0:
            value = [-part for part in value]
        for step in range(4):
            mixed[step] += (weight / total) * value[step]
    length = math.sqrt(sum(part * part for part in mixed))
    if length < 1e-9:
        return ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    quat = Quaternion([part / length for part in mixed])
    matrix = quat.to_matrix()
    return tuple(tuple(matrix[row][column] for column in range(3))
                 for row in range(3))


def body_fit_plan(armature, fit=1.0, points=None):
    """Where each joint is now, where its bone is, and the turn between them.

    ``points`` are the mesh's own vertices, in the same space; they are only
    used to measure how far a leaf joint's geometry reaches, so a head can own
    its helmet instead of handing it to the neck.
    """
    if not armature or not armature.data.bones:
        return []
    matrix = armature.matrix_world
    plan = []
    for nxe, bone_name, beyond in BODY_JOINTS:
        bone = armature.data.bones.get(bone_name)
        if bone is None:
            return []
        plan.append({"joint": nxe, "bone": bone_name, "beyond": beyond,
                     "source": halo_point(NXE_JOINTS[nxe], fit),
                     "target": tuple(matrix @ bone.head_local), "turn": None,
                     "axis": None, "axial": None, "cap": 0.0})
    by_joint = {entry["joint"]: entry for entry in plan}
    for entry in plan:
        beyond = entry["beyond"]
        if beyond is None or beyond not in by_joint:
            continue
        first = fit_between(entry["source"], by_joint[beyond]["source"])
        second = fit_between(entry["target"], by_joint[beyond]["target"])
        entry["turn"] = fit_turn(first, second)
        entry["axis"] = fit_unit(first)
        if entry["axis"] is not None and fit_length(first) > 1e-9:
            # How much longer Halo's bone is than the item's. This is what
            # carries a joint onto the *next* joint's bone rather than only onto
            # its own, and it is why a short avatar's elbows and knees land on
            # Halo's: without it every joint stops at its own bone and the one
            # past it misses by the difference in length.
            entry["axial"] = fit_length(second) / fit_length(first)
    # A leaf follows the bone it ends, so a glove or a boot keeps the angle it
    # was modelled at instead of being stood on end by its own bone's direction.
    for leaf, above in ((33, 25), (36, 28), (11, 6), (15, 8)):
        if leaf in by_joint and above in by_joint:
            by_joint[leaf]["turn"] = by_joint[above]["turn"]
    # The forearm follows the upper arm, and only the upper arm's turn is used
    # for the pair. Halo's arms hang straight in its bind pose, so the mesh's do
    # too: each bone turned by its own direction would bend the elbow by however
    # much the avatar's forearm and Halo's forearm disagree, and that kink is
    # baked in for good. The elbow then bends only when an animation bends it,
    # which is the only place an elbow may bend.
    for forearm, upper in ((25, 20), (28, 22)):
        if forearm in by_joint and upper in by_joint:
            by_joint[forearm]["turn"] = by_joint[upper]["turn"]
    # The same for the leg: a leg bends at the knee, and only there. A calf
    # turned by its own direction against Halo's bends the knee in the bind pose
    # by however much the two disagree, and the bend is baked in. The foot
    # already follows the calf, so the whole leg then comes down in one piece
    # from the hip and the knee stays as straight as the item drew it.
    for calf, thigh in ((6, 2), (8, 3)):
        if calf in by_joint and thigh in by_joint:
            by_joint[calf]["turn"] = by_joint[thigh]["turn"]
    # A turn that is inherited has to be taken about the joint it belongs to.
    # The same rotation about a different pivot is not the same movement: it is
    # that rotation plus a slide of (R - I) times the distance between the two
    # pivots, which for this arm is 1.25 times an 10.9-unit upper arm - 13 units
    # of jump at the elbow, and that jump is what a kinked elbow looks like in
    # the mesh. So a joint that rides its parent's turn also rides its parent's
    # pivot, and the whole limb comes down as one rigid piece about the shoulder
    # or the hip, exactly as it was modelled.
    for entry in plan:
        entry["pivot"] = entry["source"]
    for below, above in ((25, 20), (28, 22), (6, 2), (8, 3),
                         (33, 25), (36, 28), (11, 6), (15, 8)):
        if below in by_joint and above in by_joint:
            by_joint[below]["pivot"] = by_joint[above]["source"]
    # Following the turn chain all the way up (hand -> forearm -> upper arm)
    # was tried and measured worse: tearing over a centimetre went from x4.13 to
    # x9.65, because the hand then turns about the shoulder while the mesh beside
    # it does not. Measured, rejected, and left here so it is not tried blind
    # again.
    if 19 in by_joint:
        by_joint[19]["turn"] = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    for entry in plan:
        if entry["turn"] is None:
            entry["turn"] = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    leaves = [entry for entry in plan if entry["beyond"] is None]
    for entry in leaves:
        entry["cap"] = 0.0
    for point in points or []:
        nearest = min(plan, key=lambda entry: fit_length(
            fit_between(entry["source"], point)))
        if nearest["beyond"] is None:
            nearest["cap"] = max(nearest["cap"], fit_length(
                fit_between(nearest["source"], point)))
    return plan


def fit_body_points(points, edges, plan):
    """Carry every point onto the plan's bones. Returns (points, scale, worst).

    Each point is shared between the four nearest joints rather than split at
    the nearest one, so the mesh between two joints bends instead of stepping
    from one bone's frame to another's - which is what a shoulder does when the
    arm comes down from the item's pose into Halo's.
    """
    by_joint = {entry["joint"]: entry for entry in plan}
    head = by_joint.get(19)
    scale = 1.0
    if head and abs(head["source"][2]) > 1e-9:
        # The item's own head joint goes on Halo's head node. That is the one
        # size the two skeletons share - one body's head on another's - so the
        # armour keeps the scale it was drawn at while its joints are moved.
        scale = head["target"][2] / head["source"][2]
    segments = {}
    for entry in plan:
        if entry["beyond"] is not None and entry["beyond"] in by_joint:
            segments[entry["joint"]] = (entry["source"],
                                        by_joint[entry["beyond"]]["source"])
            continue
        parent = NXE_JOINTS[entry["joint"]][0]
        direction = None
        if 0 <= parent < len(NXE_JOINTS):
            direction = fit_unit(fit_between(halo_point(NXE_JOINTS[parent]),
                                             entry["source"]))
        if direction is None:
            direction = (0.0, 0.0, 1.0)
        length = max(entry["cap"], 1e-3)
        segments[entry["joint"]] = (
            entry["source"],
            fit_shift(entry["source"], tuple(value * length
                                             for value in direction)))

    def weights_of(point):
        scored = sorted(((fit_gap(point, first, second), joint)
                         for joint, (first, second) in segments.items()),
                        key=lambda pair: pair[0])[:BODY_FIT_INFLUENCES]
        shares = [(joint, 1.0 / max(gap, 1e-4) ** 2) for gap, joint in scored]
        total = sum(share for _joint, share in shares) or 1.0
        return [(joint, share / total) for joint, share in shares]

    placed = []
    for point in points:
        moved = [0.0, 0.0, 0.0]
        for joint, share in weights_of(point):
            entry = by_joint[joint]
            offset = fit_between(entry["source"], point)
            bone_axis = entry["axis"] or (0.0, 0.0, 1.0)
            axial = entry["axial"] if entry["axial"] is not None else scale
            along = sum(offset[i] * bone_axis[i] for i in range(3))
            stretched = tuple(bone_axis[i] * along * axial
                              + (offset[i] - bone_axis[i] * along) * scale
                              for i in range(3))
            turned = fit_turned(entry["turn"], stretched)
            for axis in range(3):
                moved[axis] += share * (entry["target"][axis] + turned[axis])
        placed.append(tuple(moved))
    # The soles belong on the floor. A joint is placed on its bone and the boot
    # hangs below the ankle, so the lowest vertex can land a centimetre under.
    low = min(point[2] for point in placed)
    if low < 0.0:
        placed = [(x, y, z - low) for x, y, z in placed]
    worst = 1.0
    for first, second in edges:
        was = fit_length(fit_between(points[first], points[second]))
        if was <= 1e-6:
            continue
        now = fit_length(fit_between(placed[first], placed[second]))
        worst = max(worst, now / was, was / max(now, 1e-6))
    return placed, scale, worst


def shell_direction(points):
    """The direction a plate is longest in, by variance, or None if it is round.

    A sleeve is long one way and thin the other two, so the axis of the plate's
    own geometry is the arm's axis in whatever pose the item was drawn in. That
    is the only way to know an arm is out to the side without trusting a plan
    computed from the skeleton the arm has to end up on - the plan's turn, on a
    rig that is already Halo's, is the identity, which is how a "standing" build
    kept its arms in the air.
    """
    if len(points) < 8:
        return None
    middle = [sum(point[axis] for point in points) / len(points)
              for axis in range(3)]
    spread = [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]
    for point in points:
        offset = [point[axis] - middle[axis] for axis in range(3)]
        for row in range(3):
            for column in range(3):
                spread[row][column] += offset[row] * offset[column]
    direction = [1.0, 0.0, 0.0]
    for _ in range(12):
        moved = [sum(spread[row][column] * direction[column]
                     for column in range(3)) for row in range(3)]
        length = sum(value * value for value in moved) ** 0.5
        if length < 1e-9:
            return None
        direction = [value / length for value in moved]
    longest = sum(direction[row] * spread[row][column] * direction[column]
                  for row in range(3) for column in range(3))
    other = max(sum(spread[row][column] for column in range(3)) - longest, 1e-9)
    # A plate as wide as it is long has no axis worth turning by.
    if longest < other * 1.4:
        return None
    return tuple(direction)


def segment_distance(point, start_point, end_point):
    """How far a point is from a bone's own segment, not from its infinite line."""
    span = fit_between(start_point, end_point)
    length = fit_length(span)
    if length < 1e-9:
        return fit_length(fit_between(start_point, point))
    step = fit_unit(span)
    offset = fit_between(start_point, point)
    along = sum(offset[axis] * step[axis] for axis in range(3))
    along = max(0.0, min(length, along))
    nearest = tuple(start_point[axis] + step[axis] * along for axis in range(3))
    return fit_length(fit_between(nearest, point))


def shift_of(matrix, anchor, centre):
    """The shift that goes with a 3x3 map: p -> matrix * (p - centre) + anchor."""
    return tuple(anchor[row] - sum(matrix[row][column] * centre[column]
                                   for column in range(3)) for row in range(3))


def pads_are_carried_by_the_arm(object_data, points, spans, when):
    """The upper arm carries a pauldron while the body is stood in Halo's pose.

    Measured on the built mesh: the shoulder pads are two small closed plates
    standing at the top of the arm, and they ship in pieces - the plate itself,
    and small shells that stand inside it. While the body is stood from the
    T-pose it was drawn in to Halo's arms-down pose the arm must carry the pad:
    a pad left on the chest stays where the horizontal arm left it, a plate
    standing on edge beside the shoulder. So every point of a pad, and of every
    shell enclosed by it, is put on the one upper arm bone nearest the pad's
    own middle, at weight 1.0, and turns with that arm, whole: one node on
    every point of a closed plate leaves the engine nothing to blend, so no
    pose can bend, shear or twist a pad.

    That is also the bone the pad ships on. The weights that ship are made at
    the end, after the body is stood, by the arm's own skinning pass
    (the_arm_is_skinned_along_its_chain): every pad point stays on that same
    upper arm bone whole at full weight, at the place the item drew it, so the
    plate turns with the arm about Halo's shoulder joint. v384 and v385 put
    the pads on the chest bone 2.4 units higher instead; the user saw squished
    shoulders and the arms not connected to the body, and v386 undoes both.

    What this rules out at the stand is the half-and-half case: a pad whose
    points straddle the clavicle and the upper arm, or a pad blended between
    them, is a pad that comes apart and is smeared, because those two bones
    turn eighty degrees apart. It is also the pass that stops a plate being
    handed to the girdle by the nearest-bone rule above: the collar bone barely
    turns, so a pad left on it stays where the T-pose put it.
    """
    mesh = object_data.data
    parent = list(range(len(mesh.vertices)))

    def root(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for edge in mesh.edges:
        first, second = root(edge.vertices[0]), root(edge.vertices[1])
        if first != second:
            parent[second] = first
    shells = {}
    for index in range(len(mesh.vertices)):
        shells.setdefault(root(index), []).append(index)
    weights = vertex_weights(object_data)
    arms = [(name, spans[name][0]) for name in spans if name.endswith("upperarm")]
    if not arms:
        return 0
    shoulder = {name for name in spans
                if name.endswith("upperarm") or name.endswith("clavicle")}
    moved = 0
    pads = set()
    plates = {}

    def hang(shell, arm):
        for index in shell:
            for group in object_data.vertex_groups:
                if group.name != arm:
                    group.remove([index])
            group = object_data.vertex_groups.get(arm)
            if group is None:
                group = object_data.vertex_groups.new(name=arm)
            group.add([index], 1.0, "REPLACE")

    # A pad is found by where it stands, not by the bone it already rides. The
    # weight-led search below cannot see a pad that has already been handed to
    # the chest: its bones are no longer an upper arm or a collar, so the shell
    # is skipped and stays behind when the arm lifts. The blasted plate is a
    # free piece of 29 points (324 duplicated corners in the .jms), and the
    # gate counts corners; this counts the points the mesh actually has.
    welded = list(range(len(points)))

    def weld_root(index):
        while welded[index] != index:
            welded[index] = welded[welded[index]]
            index = welded[index]
        return index

    def weld(first, second):
        first, second = weld_root(first), weld_root(second)
        if first != second:
            welded[second] = first

    for polygon in mesh.polygons:
        corners = list(polygon.vertices)
        for index in range(1, len(corners) - 1):
            triangle = (corners[0], corners[index], corners[index + 1])
            one, two, three = (Vector(points[at]) for at in triangle)
            if (two - one).cross(three - one).length == 0.0:
                continue
            weld(triangle[0], triangle[1])
            weld(triangle[1], triangle[2])
    spots = {}
    for index, point in enumerate(points):
        key = (round(point[0], 4), round(point[1], 4), round(point[2], 4))
        if key in spots:
            weld(spots[key], index)
        else:
            spots[key] = index
    pieces = {}
    for index in range(len(points)):
        pieces.setdefault(weld_root(index), []).append(index)
    for piece in pieces.values():
        if not 25 <= len(piece) <= 1200:
            continue
        low = [min(points[index][step] for index in piece) for step in range(3)]
        high = [max(points[index][step] for index in piece) for step in range(3)]
        if math.dist(low, high) > 18.0:
            continue
        middle = [(low[step] + high[step]) / 2.0 for step in range(3)]
        arm, gap = min(((name, fit_gap(middle, head, head)) for name, head in arms),
                       key=lambda pair: pair[1])
        if gap > 9.0:
            continue
        log("%s: pad by position - %d point(s), size %.2f, %.2f from the %s "
            "shoulder joint" % (object_data.name, len(piece), math.dist(low, high),
                                gap, arm))
        for shell in shells.values():
            if any(index in pads for index in shell):
                continue
            if not all(all(low[step] - 0.5 <= points[index][step]
                           <= high[step] + 0.5 for step in range(3))
                       for index in shell):
                continue
            hang(shell, arm)
            moved += len(shell)
            pads.update(shell)
        box = plates.get(arm, (list(low), list(high)))
        for step in range(3):
            box[0][step] = min(box[0][step], low[step])
            box[1][step] = max(box[1][step], high[step])
        plates[arm] = box

    for shell in shells.values():
        # A body, a sleeve or a trouser is hundreds of points; a pauldron is a
        # closed plate of a few dozen. Only those are re-hung. The upper reach is
        # 200, not 80, because this model's own pads are 86 points on one side
        # and 101 on the other: at 80 the plate was not recognised as a pad at
        # all, so it rode the arm on whatever the file said, and the pieces that
        # stand inside it had no box to be judged against.
        if not 8 <= len(shell) <= 200:
            continue
        bones = set()
        for index in shell:
            held = weights.get(index) or {}
            if held:
                bones.add(max(held.items(), key=lambda pair: pair[1])[0])
        if not bones or not bones <= shoulder:
            continue
        middle = tuple(sum(points[index][step] for index in shell) / len(shell)
                       for step in range(3))
        arm, gap = min(((name, fit_gap(middle, head, head)) for name, head in arms),
                       key=lambda pair: pair[1])
        # A plate right at the shoulder joint; anything further out is a bracer
        # or a glove, and those are on the arm already.
        if gap > SHOULDER_PAD_REACH:
            continue
        for index in shell:
            for group in object_data.vertex_groups:
                if group.name != arm:
                    group.remove([index])
            group = object_data.vertex_groups.get(arm)
            if group is None:
                group = object_data.vertex_groups.new(name=arm)
            group.add([index], 1.0, "REPLACE")
        moved += len(shell)
        pads.update(shell)
        # One box per pad, not one per piece: this mesh is split into 1,956 shells
        # by material, so the pad alone arrives as a dozen of them, and the box of
        # any one of those fragments holds neither the pad's top plate nor its
        # outer rim. The sweep below asks whether a piece stands inside the PAD,
        # which is the union of every shell that was just re-hung on this arm.
        low, high = plates.get(arm, (list(points[shell[0]]), list(points[shell[0]])))
        for index in shell:
            point = points[index]
            for step in range(3):
                low[step] = min(low[step], point[step])
                high[step] = max(high[step], point[step])
        plates[arm] = (low, high)
    # A pad ships in pieces, and only some of them arrive on the arm. Measured on
    # the built file at 80 of shoulder: the left pad's own plate rides l upperarm
    # and three further pieces of the same pad - 132 points - ride spine1, so the
    # pose draws them 8.22 units from the plate and the pad comes apart into four
    # shards, three of which stay behind on the chest. No edge count and no
    # piece-gap count can see this: each shard is rigid on its own, and each keeps
    # a neighbour well inside the gap bar while it travels. What says they are the
    # pad is where they stand - every point of them inside the pad's own box - so
    # a small shell enclosed by a pad is the pad's, and it takes the pad's bone at
    # full weight and travels with it. A shell that only crosses the box (a strap
    # over the shoulder, the armpit) stays with the body where it belongs.
    mended = 0
    for shell in shells.values():
        if len(shell) > 200 or any(index in pads for index in shell):
            continue
        for arm, (low, high) in plates.items():
            # Wholly inside, not mostly: a strap that crosses the shoulder runs
            # out of the pad's box and is body, and that is the difference this
            # has to keep. A pad's own plate does not leave its own box.
            inside = sum(1 for index in shell
                         if all(low[step] - 0.5 <= points[index][step]
                                <= high[step] + 0.5 for step in range(3)))
            if inside < len(shell):
                continue
            for index in shell:
                for group in object_data.vertex_groups:
                    if group.name != arm:
                        group.remove([index])
                group = object_data.vertex_groups.get(arm)
                if group is None:
                    group = object_data.vertex_groups.new(name=arm)
                group.add([index], 1.0, "REPLACE")
            mended += len(shell)
            pads.update(shell)
            break
    object_data["pad_points"] = sorted(pads)
    if moved:
        log("%s: %d point(s) of the shoulder pads are carried by one upper arm "
            "whole, at full weight, while the body is stood (%s)"
            % (object_data.name, moved, when))
    if mended:
        log("%s: %d point(s) stand inside a shoulder pad and ride its arm too, "
            "so the pad is carried whole and comes apart into no piece that "
            "stays behind (%s)" % (object_data.name, mended, when))
    return moved


def the_chest_is_not_the_collar(object_data, points, spans, when):
    """A point of the chest or the collar rides the chest, never a collar bone.

    Halo's clavicle is a horizontal bone that runs from the sternum out to the
    shoulder, and the item's chest plate hangs over the top of it, so the
    skinning hands a band of the chest and collar to that bone. An arms-down
    bind turns the clavicle away from the chest, and a chest point riding it is
    carried round: measured on the built mesh, edges inside ``spine1`` came out
    x8.11 their own length and the collar arrived at bare fabric while the plate
    beside it stayed put. The chest is a rigid plate - it cannot change shape -
    so the point that sits on the chest's own segment is carried by the chest,
    and only the points out over the shoulder, nearer the clavicle's own
    segment, keep the collar bone.
    """
    chest = [name for name in spans if name.endswith("spine1")]
    if not chest:
        chest = [name for name in spans if name.endswith("spine")]
    if not chest:
        return 0
    chest_name = chest[0]
    weights = vertex_weights(object_data)
    moved = 0
    for index, ride in weights.items():
        collars = [name for name in ride if name.endswith("clavicle")]
        if not collars:
            continue
        spot = points[index]
        if fit_gap(spot, *spans[chest_name]) > min(
                fit_gap(spot, *spans[name]) for name in collars):
            continue
        for group in object_data.vertex_groups:
            if group.name != chest_name:
                group.remove([index])
        group = object_data.vertex_groups.get(chest_name)
        if group is None:
            group = object_data.vertex_groups.new(name=chest_name)
        group.add([index], 1.0, "REPLACE")
        moved += 1
    if moved:
        log("%s: %d point(s) of the chest and collar were riding a collar bone "
            "and now ride the chest itself (%s) - a collar bone turning is the "
            "chest being smeared" % (object_data.name, moved, when))
    return moved


def the_pads_face_outward(object_data, armature, limit=75.0):
    """Lay each pad on top of the arm it rides: turned face-out, resting on it.

    The stand turns each bone by the shortest turn from its direction in the item
    to its direction in Halo's bind, and a shortest turn leaves the roll about
    that direction undecided. A sleeve is a tube and never shows it; a pad is not
    one. Measured on the built mesh, each pad's points sat 1.1 to 6.1 units from
    the arm's own axis while the sleeve round it ran out to 4.3: the pad was
    edge-on to the arm and half buried in it, reading as a wing standing off the
    shoulder.

    Two things put it right, and both are measured rather than guessed:

    * Turned. The pad's face is the plane its own points lie in, "out of the arm"
      is the radial direction from the arm's axis to the pad's middle, and the
      angle between them about that axis is the roll the shortest turn left out.
      The pad is turned by it ABOUT ITS OWN MIDDLE, not about the arm: turning
      about the arm swings the pad round its circumference, which is what dropped
      it to the armpit the last time this pass ran.
    It is still one rigid shell on one upper arm node at weight 1.0, so no edge
    of it changes length and it still travels with the arm. Nothing is moved
    along the arm: the height it sits at is the height the item drew it at.
    """
    import numpy
    mesh = object_data.data
    if not armature or not armature.data.bones:
        return 0
    names = {group.index: group.name for group in object_data.vertex_groups}
    parent = list(range(len(mesh.vertices)))

    def root(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for edge in mesh.edges:
        first, second = root(edge.vertices[0]), root(edge.vertices[1])
        if first != second:
            parent[second] = first
    shells = {}
    for index in range(len(mesh.vertices)):
        shells.setdefault(root(index), []).append(index)
    matrix = armature.matrix_world
    moved = []
    for shell in shells.values():
        if len(shell) != 36:
            continue
        rides = set()
        for index in shell:
            for group in mesh.vertices[index].groups:
                if group.weight > 0.001:
                    rides.add(names.get(group.group, ""))
        if len(rides) != 1:
            continue
        bone_name = rides.pop()
        bone = armature.data.bones.get(bone_name)
        if bone is None or "upperarm" not in bone_name:
            continue
        head = numpy.array(matrix @ bone.head_local)
        tail = numpy.array(matrix @ bone.tail_local)
        axis = tail - head
        length = numpy.linalg.norm(axis)
        if length < 1e-9:
            continue
        axis = axis / length
        points = numpy.array([tuple(mesh.vertices[index].co) for index in shell])
        middle = points.mean(axis=0)
        _left, _values, right = numpy.linalg.svd(points - middle, full_matrices=False)
        radial = middle - head
        radial = radial - axis * radial.dot(axis)
        if numpy.linalg.norm(radial) < 1e-9:
            continue
        radial = radial / numpy.linalg.norm(radial)
        face = right[2] - axis * right[2].dot(axis)
        if numpy.linalg.norm(face) < 1e-9:
            continue
        face = face / numpy.linalg.norm(face)
        turn = numpy.arctan2(axis.dot(numpy.cross(face, radial)), face.dot(radial))
        degrees = max(-limit, min(limit, float(numpy.degrees(turn))))
        spin = Matrix.Rotation(math.radians(degrees), 3, Vector(tuple(axis)))
        for index in shell:
            here = Vector(tuple(mesh.vertices[index].co)) - Vector(tuple(middle))
            here.rotate(spin)
            mesh.vertices[index].co = tuple(Vector(tuple(middle)) + here)
        mesh.update()
        moved.append((bone_name, degrees))
    return moved


def the_chest_plate_is_one_piece(object_data, spans, below=50.0, near=11.0,
                                 front=-9.0, back=6.0, bone="spine1",
                                 off_the_arm=5.0):
    """Hand the chest, its flank and the straps to the chest bone, whole.

    The file weights the plate's flank to the arms: measured in the box the
    plate occupies, 99 of its points ride an upper arm and 28 a collar bone, and
    the arm travels seventy-nine degrees to Halo's bind. Carried that way the
    flank swings out and up, the plate spreads across the chest and over the
    shoulder, and the pads that sit outboard of it are lost behind it - the
    chest blowing up, and the pads reading wrong.

    A plate is one piece of armour: what the box holds of the plate, the straps
    and the armpit rides the chest bone and nothing else, so all of it turns by
    one bone and none of it can spread. The pads are handled immediately after
    this and are handed back to the arm they sit on, and the head, the neck and
    the waist are not in the box's bones, so they are left alone.

    Weights only; no point moves here.
    """
    names = {group.index: group.name for group in object_data.vertex_groups}
    chest = next((group for group in object_data.vertex_groups
                  if bone in group.name), None)
    if chest is None:
        return 0
    armour = ("upperarm", "clavicle", "spine1", "spine2")
    pads = set(object_data.get("pad_points") or ())
    arms = {name for name in spans if name.endswith("upperarm")}
    held = []
    for vertex in object_data.data.vertices:
        if vertex.index in pads:
            continue
        x, y, z = vertex.co
        if z < below or abs(y) > near or x < front or x > back:
            continue
        best, weight = None, -1.0
        for group in vertex.groups:
            if group.weight > weight:
                best, weight = group.group, group.weight
        if best is None or not any(word in names.get(best, "") for word in armour):
            continue
        # The sleeve is the tube round the arm; the plate is the armour outside
        # it. Taking the tube with the plate freezes the shoulder end of the
        # sleeve and leaves the pad hanging off it - measured x11.8 of tear and a
        # wing standing off each shoulder. So a point the arm carries is only
        # taken when it stands clear of the arm's own bone, which is the plate.
        carried = names.get(best, "")
        if carried in arms and carried in spans:
            head, tail = spans[carried]
            spine = Vector(tail) - Vector(head)
            if spine.length > 1e-9:
                corner = Vector((x, y, z)) - Vector(head)
                along = max(0.0, min(1.0, corner.dot(spine) / spine.length_squared))
                gap = (corner - spine * along).length
                if gap <= off_the_arm:
                    continue
        held.append(vertex.index)
    for index in held:
        for group in object_data.vertex_groups:
            if group.index == chest.index:
                continue
            group.remove([index])
        chest.add([index], 1.0, "REPLACE")
    return len(held)


def the_seam_folds_at_the_shoulder(object_data, points, spans, when):
    """Share the shoulder's turn down the sleeve, so the seam folds.

    The chest plate and the collar ride one bone each and cannot change shape,
    and the sleeve rides an arm bone whole - so the seventy-nine degrees between
    the authored arms-out pose and Halo's arms-down bind land on the single ring
    of edges that crosses the seam. Measured on the built mesh, that ring was
    drawn out to x6.13 its authored length: a flat sheet across the armpit.

    The seam the reference marks is exactly where an arm bends, so the ring of
    sleeve points nearest the shoulder joint takes the collar bone's share - the
    collar bone barely turns, so those points stay with the chest - and the
    share falls to nothing SHOULDER_SEAM units down the arm. The bend becomes a
    fold over several rings of sleeve instead of one edge drawn apart.

    Weights only: no point moves, and no plate gains a second bone. The pauldron
    is re-hung whole immediately after this, so a pad can never pick the share
    up, and the chest plate is not touched at all.
    """
    arms = [name for name in spans if name.endswith("upperarm")]
    collars = [(name, spans[name][0]) for name in spans if name.endswith("clavicle")]
    if not arms or not collars:
        return 0
    weights = vertex_weights(object_data)
    folded = 0
    for index, ride in weights.items():
        if len(ride) != 1:
            continue
        arm = next(iter(ride))
        if arm not in arms:
            continue
        head = spans[arm][0]
        gap = fit_length(fit_between(head, points[index]))
        if gap >= SHOULDER_SEAM:
            continue
        collar = min(collars, key=lambda pair: fit_length(
            fit_between(pair[1], head)))[0]
        share = min(0.95, 1.0 - gap / SHOULDER_SEAM)
        for group in object_data.vertex_groups:
            if group.name not in (arm, collar):
                group.remove([index])
        for name, weight in ((arm, 1.0 - share), (collar, share)):
            group = object_data.vertex_groups.get(name)
            if group is None:
                group = object_data.vertex_groups.new(name=name)
            group.add([index], weight, "REPLACE")
        folded += 1
    if folded:
        log("%s: %d sleeve point(s) near the shoulder joint share the collar "
            "bone's turn, so the arm bends along the seam as a fold instead of "
            "tearing one ring of edges (%s)" % (object_data.name, folded, when))
    return folded


# How far the arm's shoulder end slides up Halo's upper-arm bone toward the
# joint the game turns the arm about. Measured on the built mesh in the
# arms-down reference pose: the sleeve's mouth ring lies 3.8 to 4.9 units down
# the bone from the joint at the bone's head (-0.82, +-9.02, 56.92) and the
# pad's middle 4.8, because the reference's skeleton has its own shoulder 5.5
# units lower and narrower than Halo's. The lift is whole for the first
# ARM_HANG_FULL units down the bone (the sleeve's mouth) and fades to nothing
# at the elbow, so the forearm, the glove, the pad and the body keep the
# reference's places.
#
# v382 to v386 slid the ring 5.2 units up (2.4 lift + 1.6 collar + 1.2 yoke) and
# 0.55 outboard, which landed it on the joint and held it there at 80/60 - but
# at rest the ring's top stood at z 57.6 beside the collar as a black horn, and
# at 80/60 the held ring and the sleeve under it drew a flat black wing from
# the collar to the pad (the user saw flat squished shoulders and arms that
# looked detached). v387 slides the ring 5.1 up and 1.2 outboard: the outboard
# shift moves the ring off the collar onto the outer shoulder corner, which
# covers the top rows at 80/60 from a lower place, so the ring's top stands at
# z 57.5 at rest (v386 57.6; the item's own sleeve top, unslid, is 52.6) and at
# 80/60 the held rim sits over the shoulder like a cap: measured on the v387
# build, the socket at 80/60 reads 1.00 unit (bar 1.5; v386 0.30), the arm
# seam at 90/90 -0.48 (bar -0.20; the seam refuses anything above -0.20, so
# the slide is 5.1 and not 4.6, which read -0.09), the arm bend worst edge
# x1.81 and 0 torn.
ARM_HANG_LIFT = 5.1
ARM_HANG_FULL = 4.0
# The mouth ring also shifts ARM_HANG_YOKE_OUT outboard, fading out by
# ARM_HANG_COLLAR_FADE, toward the pad's inboard edge - the same span the
# collar lift of v382-v386 used. It stands at the shoulder corner, not beside
# the collar.
ARM_HANG_COLLAR_FULL = 5.0
ARM_HANG_COLLAR_FADE = 8.5
ARM_HANG_YOKE_OUT = 1.2
# The shoulder pads are not slid: they stay whole on the upper arm where the
# item's own arms-down export draws them (pad middle y 9.5, z 51.6 on the build,
# five units down Halo's upper-arm bone from the joint). v388 slid each pad
# rigidly 1.43 inboard and 5.14 up to the place from which an 80-degree turn
# about Halo's joint lands its middle on the item's arms-out (T-pose) pad middle
# (y 9.0, z 55.98) - but that stood the pads beside the collar at rest, a full
# pad height above the arms-down original the user compares every build against
# (pad middle y 8.87 / -10.19, z 51.64 / 51.59 on artifacts/input/
# MyAvatar_arms_down.glb, scaled x52.034, floor-aligned), and with the game's
# own arm poses they hung off the shoulders. v390 puts them back on the arm at
# the arms-down place; tools/test_pad_place.py measures that place again.


def the_arm_hangs_on_halo_joints(object_data, armature, authored=None):
    """Hang each arm's shoulder end on Halo's own shoulder joint.

    Halo CE takes every node's rotation and translation from the animation that
    plays (its stock 19-node skeleton) and turns the upper arm about the joint
    at the bone's head. The arms-down reference pose this model stands in was
    drawn on the avatar's own skeleton, whose shoulder is lower and narrower,
    so the sleeve's mouth ring stands 2.4 units down the bone from Halo's joint
    and the pad's middle 4.8. A ring 2.4 units below the pivot swings clear of
    the chest when the arm lifts: at 90 degrees of shoulder the sleeve stood
    4.9 units from the torso and the plate shell's shoulder opening showed as
    a dark hole in the front view.

    So the sleeve's mouth ring slides up its own bone toward Halo's joint and
    shifts outboard toward the pad: the held rim then covers the chest's
    shoulder edge at 80/60 from a lower place than v386's, so it sits over the
    shoulder like a cap instead of standing beside the collar. The lift is
    whole for the first ARM_HANG_FULL units down the bone (the mouth ring
    itself: 3.8 to 4.9 units down) and fades to nothing at the elbow and the
    outboard shift fades out by ARM_HANG_COLLAR_FADE, so the forearm, the
    glove and the body keep the reference's places. v382 to v386 slid the ring
    5.2 units and 0.55 outboard; at rest its top stood at z 57.6 beside the
    collar as a black horn and at 80/60 it drew a flat black wing from the
    collar to the pad, so v387 slides 5.1 and 1.2 outboard (see the constants
    above).

    The shoulder pads are not moved here: they stay whole on the upper arm
    where the item's own arms-down export draws them (five units down Halo's
    upper-arm bone from the joint), so at rest the shoulder reads as the
    original does. v388 slid each pad rigidly 1.43 inboard and 5.14 up, to the
    place from which an 80-degree turn about the joint lands on the item's
    arms-out (T-pose) pad middle - that put the pads beside the collar at rest,
    a full pad height above the arms-down original, and the user saw the model
    no longer match the original (v389 kept v388's slide). v390 removes the
    slide: the plate keeps the item's own place and still turns with the arm
    about the joint. v372 to v385 held the pad on the chest 2.4 units up
    instead, where the user saw squished shoulders.

    ``authored`` is the shape audit's list of where each point is meant to
    stand; the moved points are written there too, so the audit measures the
    shape that ships.

    Returns the number of points moved.
    """
    mesh = getattr(object_data, "data", None)
    if mesh is None or not mesh.vertices or armature is None:
        return 0
    bones = armature.data.bones
    world = object_data.matrix_world
    back = world.inverted().to_3x3()
    names = {group.index: group.name for group in object_data.vertex_groups}
    pads = set(int(index) for index in (object_data.get("pad_points") or ())
               if 0 <= int(index) < len(mesh.vertices))

    def smooth(where, low, high):
        if high - low < 1e-9:
            return 1.0 if where >= high else 0.0
        share = max(0.0, min(1.0, (where - low) / (high - low)))
        return share * share * (3.0 - 2.0 * share)

    moved = 0
    for side, sign in (("l", 1.0), ("r", -1.0)):
        upper = bones.get("bip01 %s upperarm" % side)
        fore = bones.get("bip01 %s forearm" % side)
        if upper is None or fore is None:
            continue
        joint = world @ upper.head_local
        elbow = world @ fore.head_local
        span = elbow - joint
        length = span.length
        if length < 1e-6:
            continue
        axis = span / length          # down Halo's upper-arm bone, to the elbow
        arm = ["bip01 %s %s" % (side, part)
               for part in ("upperarm", "forearm", "hand")]
        # The sleeve's mouth ring: slid along the bone toward the joint. The
        # shoulder pads (pad_points) are left where the item's arms-down export
        # draws them, on the arm at the shoulder corner.
        for vertex in mesh.vertices:
            index = vertex.index
            if index in pads or not vertex.groups:
                continue
            held = {names.get(entry.group, ""): entry.weight for entry in vertex.groups}
            if not held:
                continue
            if max(held, key=held.get) not in arm:
                continue
            along = ((world @ vertex.co) - joint).dot(axis)
            if along >= length:
                continue
            weight = 1.0 - smooth(along, ARM_HANG_FULL, length)
            if weight <= 0.0:
                continue
            collar = 1.0 - smooth(along, ARM_HANG_COLLAR_FULL,
                                 ARM_HANG_COLLAR_FADE)
            local = back @ (-axis * ARM_HANG_LIFT * weight
                            + Vector((0.0, sign * ARM_HANG_YOKE_OUT * collar, 0.0)))
            vertex.co = vertex.co + local
            if authored is not None and index < len(authored):
                authored[index] = tuple(a + b for a, b in
                                        zip(authored[index], local))
            moved += 1
    if moved:
        mesh.update()
    return moved


def the_arm_is_skinned_along_its_chain(object_data, armature, reach=9.0,
                                       blend=2.5, when=""):
    """Skin each arm's own pieces along the arm's own chain, from position.

    The weights this asset shipped with are wrong in two ways that no amount of
    patching survives: 267 of the sleeve's 407 points ride the HAND bone, so the
    sleeve turns about the wrist, and some points on one arm carry the other
    arm's bone - measured, one edge read `l hand` against `r forearm`. Both are
    in the base weights, so nothing that trusts those weights can repair them.

    So the weights are not repaired, they are MADE, and made from position:

    * A piece is found by its own edges - this asset is 552 surfaces, its two
      sleeves 355 faces each, its shoulder pads 60-odd - and a piece belongs to
      an arm when its median distance to that arm's chain is under `reach`. The
      side comes from WHERE THE PIECE IS, never from the group it carried, so a
      mirrored weight cannot survive.

    * A point's share is a smooth function of how far along the chain it lies:
      full upper arm at the shoulder, a blend over `blend` either side of the
      elbow, full forearm, a blend at the wrist, full hand. Because the share is
      a function of position, two points one 0.4-unit edge apart can only differ
      by a little - which is exactly what the sliver edges in this sleeve need.
      Cloth that stretches smoothly is cloth; a cliff of weight on one edge is a
      tear, whatever the numbers say. The share of spine1 at the shoulder is a
      function of position too - graded across the sleeve's inboard wall, full
      at the armpit and nothing outboard - so the sleeve turns with the arm
      while its inboard wall under the shoulder stays on the chest and
      covers the chest's armhole ring when the arm is out. A point whose
      arm bones are split (the elbow blend) keeps its arm bones even if
      that leaves the hold out: no body point may outweigh the arm.

    * A shoulder pad is not skinned along the chain: every point of it is put
      on its own arm's upper arm bone whole at full weight, so the plate turns
      with the arm about Halo's shoulder joint and caps the shoulder when the
      arm is out, as the item's own arms-down export draws it. Held on the
      chest bone while the arm lifts (v384, v385), or split between the arm
      and the chest, it is a pauldron left standing behind the raised arm.

    Nothing outside an arm's own pieces is touched, so the chest plate cannot
    deform and the legs, head and straps keep what they had.
    """
    mesh = object_data.data
    truth = {}
    for bone in armature.pose.bones:
        truth[bone.name] = (armature.matrix_world @ bone.head,
                            armature.matrix_world @ bone.tail)
    chains = {}
    for side in ("l", "r"):
        # The arms only. The legs were measured with the same pass and came out
        # worse - x4.29 and 52 torn at the knee against x3.74 and 16 before it -
        # and that was with the piece rule that now protects the arms. The legs
        # bend correctly as they are, so nothing here touches them: a leg point
        # keeps exactly the weights the item gave it.
        for family, wanted in (("arm", ("upperarm", "forearm", "hand")),):
            names = ["bip01 %s %s" % (side, part) for part in wanted]
            chain = [(name, truth[name][0], truth[name][1])
                     for name in names if name in truth]
            if len(chain) >= 2:
                chains[(family, side)] = chain
    body = [(name, truth[name][0], truth[name][1]) for name in
            ("bip01 spine1", "bip01 spine", "bip01 pelvis", "bip01 clavicle l",
             "bip01 clavicle r") if name in truth]
    if not chains:
        return None

    def smooth(where, low, high):
        if high - low < 1e-9:
            return 1.0 if where >= high else 0.0
        share = max(0.0, min(1.0, (where - low) / (high - low)))
        return share * share * (3.0 - 2.0 * share)

    def nearest(point, head, tail):
        spine = tail - head
        span = spine.length_squared
        where = 0.0 if span < 1e-9 else max(0.0, min(1.0, (point - head).dot(spine) / span))
        return (point - (head + spine * where)).length, where, spine.length

    def closest(point, chain):
        best = None
        for number, (name, head, tail) in enumerate(chain):
            distance, where, length = nearest(point, head, tail)
            if best is None or distance < best[0]:
                best = (distance, number, where)
        return best

    parent = list(range(len(mesh.vertices)))

    def find(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for edge in mesh.edges:
        first, second = find(edge.vertices[0]), find(edge.vertices[1])
        if first != second:
            parent[second] = first
    pieces = {}
    for index in range(len(mesh.vertices)):
        pieces.setdefault(find(index), []).append(index)

    skinned = 0
    taken = []
    side_of = {}

    # The shoulder end of the sleeve folds softly on the chest: a share of the
    # point stays where it stands while the rest of it turns about Halo's
    # shoulder joint. Since v372 the arm is hung on that joint (the sleeve's
    # mouth ring is slid up the bone toward it, the_arm_hangs_on_halo_joints),
    # so the ring already reaches the chest's shoulder edge and this hold only
    # softens the mouth's inboard edge: measured on v372, the shoulder-gap
    # picture reads 7,958 clear pixels with the hold at the mouth and 8,017
    # with no hold at all.
    #
    # Since v388 the hold is graded AROUND the shoulder, not down the bone. The
    # sleeve is a tube round the arm: its inboard wall is the side that meets
    # the chest, its outboard wall turns with the arm. A hold that depends only
    # on distance down the bone holds both walls by the same share, so the
    # whole top of the sleeve stays behind while the sleeve under it swings
    # out, and the cloth between them is drawn as a flat wing from the chest
    # to the arm (v387). Held by position instead - full where the sleeve meets
    # the chest (inboard, |y| at or under SOCKET_IN, above z SOCKET_HIGH),
    # fading to nothing outboard (|y| SOCKET_OUT) and below the shoulder
    # (z SOCKET_LOW) - the inboard wall stays on the chest while the outboard
    # wall turns with the arm and the tube closes round the shoulder.
    # Measured at 80/60: the cap 0.60 read spine1 0.58 on the mouth ring and
    # tools/test_halo_skin.py counted 44 arm point(s) on the body, so the cap
    # is under one half; at 0.48 the ring reads spine1 0.48 and the arm bone
    # 0.52. On the v388 build the socket reads 0.80 unit at z 54.0 (bar 1.5),
    # the arm bend worst edge x1.927 with 0 edges over x2.00, 0 torn and 0 seam
    # split (bar 2.5), the sleeve seam at 90/90 -2.078 left and -2.082 right
    # (bar -0.20), the shoulder clearance 0.09 at rest and 0.74 / 0.69 at
    # 80/60 (bar 6.40), and the ring's top corner still 6.96 outboard at rest
    # on 120 left / 106 right arm points that share spine1 (bar 6.75). A hold
    # that faded over z 44..50.5 instead tore 2 edges (x3.55) on the probe
    # blend: the fade lives up at the shoulder, where the cloth stands close to
    # the joint and a weight step moves it least.
    #
    # The pauldron is not folded and not blended: it is one closed plate on
    # the arm, and every point of it is put on the arm's own upper arm bone
    # whole at full weight, so it turns with the arm about the shoulder joint;
    # the_arm_hangs_on_halo_joints slides it rigidly to the shoulder corner.
    # Held on the chest bone at the lifted place (v384, v385) it stood 2.4
    # units above the arms-down place with the arm turning under it, which the
    # user saw as squished shoulders and arms not connected to the body.
    # Sharing the fold with it bent the plate (measured on v371: the pad read
    # as a crumpled lump at 80 degrees).
    # v389: the hold grades by |y| alone across the whole inboard wall, from
    # the armpit (|y| 5.8, full) out to |y| 12.5, with no cut-off below
    # z 52.5: the wall below the shoulder was the uncovered half of the
    # armhole and left a see-through hole 12.25 square units at 80/60.
    # v390: the armpit's front-lower corner. The sleeve's front-inboard corner
    # in the elbow blend (final rest x 0.76, |y| 8.70, z 46.21; four points, two
    # on each arm; the arm's largest chain share 0.62) earned only hold 0.288
    # (spine1 share 0.393) from the fade by |y|, where its cap allows 0.369.
    # It is the only held point in its band (|y| 8.0..9.5, z 45.5..47.0, chain
    # share under 0.8), so the band finds it without x: this pass runs before
    # the model is set 1.709 forward, so its x reads 0.95 less than the rest
    # place in the built file. The fade is scaled by SOCKET_CORNER_FADE there
    # (0.85: hold 0.317, share 0.427): at 80/60 the cloth edge from that corner
    # opens the front of the armpit, and the pads at rest on the arms-down place
    # now cover the notch in front of the chest (5 cells the armpit-close check
    # counts, the posed hole itself is v389's). The corner closes 17 cells: the
    # check reads 2.78 left / 2.84 right (2.95 / 3.01 before, bar 3.00), the
    # armpit cloth worst edge stays x5.626 and the body battery x5.98 / 76 torn
    # (squash x3.55 -> x4.16, 4 -> 8 collapsed edges). More on the corner closes
    # more and costs more: hold 0.346 reads 2.60 / 2.66 but folds one elbow-blend
    # edge to x21.9 squash; the cap 0.369 reads 2.46 / 2.52 with the battery at
    # 80 torn on its bar and squash x8.83. Moving the fade's outboard end
    # instead (SOCKET_OUT 13.0) closes the same 17 cells at armpit cloth x5.887,
    # and 13.5 reads x6.107 and fails the bar.
    # v391: the armpits close at 80/60. The hole left in v390 (2.78 left /
    # 2.84 right) is the strip between the chest's lower armhole rim, which
    # stands still, and the lower edge of the sleeve's inboard wall, which
    # lifts with the arm: the hold can never be more than half (the arm bone
    # must stay the larger share, test_halo_skin bar 0 on arm points riding the
    # body), so the wall's lower edge rises 1.3 to 4.9 units when the shoulder
    # turns 80. At rest the wall hangs in the armpit behind the pad and the
    # sleeve's own outer wall, hidden from every side. It is let down into the
    # armpit at rest by ARMPIT_DROP over the band z ARMPIT_DROP_Z (nothing
    # below 45.2, full from 46.0), fading out by z ARMPIT_DROP_FADE (54.0) and
    # nothing outboard of |y| 9.5: the wall gains up to 3.0 units, laid 0.57
    # units down in the 80/60 pose for each unit (the hold's share stays; 0.48
    # of the point does not move), and its lower edge lands on the chest rim.
    # The rise is steep on purpose (0.8 units of z): a gradual rise over the
    # rows z 43.9..46.2 let each row down a different share and shortened the
    # short edges between them by up to half, and the 13-pose battery then
    # counted 16 more torn edges at 80/60 (92 against its 80 bar). A row left
    # standing next to a row let down full only lengthens the edge between
    # them, and the elbow-blend rows (z 45.1 and under) are not let down at
    # all: the armpit cloth's worst edge, the 1.17-unit blend edge, stays
    # x5.626; letting every row down grew it to x6.40. Measured at 80/60: the
    # side-view hole 0.00 left / 0.00 right (v390 2.78 / 2.84; the bar is 0.00
    # since v391), the armpit cloth worst edge stays x5.626 (23 edges over
    # x3.00, 0 over x6.0), every other edge x1.109. Nothing was added, squished or
    # painted: the wall is the item's own cloth, moved at rest inside the
    # armpit where no side, front, back or quarter view sees it.
    SOCKET_HOLD = 0.48
    SOCKET_IN = 5.8
    SOCKET_OUT = 12.5
    SOCKET_CORNER_FADE = 0.85
    SOCKET_CORNER_LEADER = 0.8
    SOCKET_CORNER_Y = (8.0, 9.5)
    SOCKET_CORNER_Z = (45.5, 47.0)
    ARMPIT_DROP = 3.0
    ARMPIT_DROP_Z = (45.2, 46.0)
    ARMPIT_DROP_FADE = (51.5, 54.0)
    ARMPIT_DROP_Y = 9.5
    corner_held = set()
    dropped = 0
    pads = set(object_data.get("pad_points") or ())
    chest_bone = "bip01 spine1" if "bip01 spine1" in truth else None
    pad_count = 0

    def shares(index, chain):
        """The blend one point earns from where it lies along the chain."""
        if index in pads:
            return [(chain[0][0], 1.0)]
        spans = []
        total = 0.0
        for name, head, tail in chain:
            spans.append((name, total, total + (tail - head).length))
            total += (tail - head).length
        point = mesh.vertices[index].co
        distance, number, where = closest(point, chain)
        at = spans[number][1] + (spans[number][2] - spans[number][1]) * where
        held = {}
        for place, (bone, low, high) in enumerate(spans):
            start = 1.0 if place == 0 else smooth(at, low - blend, low + blend)
            finish = 1.0 if place == len(spans) - 1 else \
                1.0 - smooth(at, high - blend, high + blend)
            weight = start * finish
            if weight > 1e-4:
                held[bone] = weight
        kept = sorted(held.items(), key=lambda pair: -pair[1])[:2]
        # v389: the hold is the armpit wall's alone: only where the point still
        # carries the upper arm bone (at most 2.5 past the elbow, the elbow
        # blend and a little beyond). The forearm below and the glove carry
        # none of it. The hold keeps the point's DOMINANT arm bone and takes
        # the second slot itself (spine1), dropping the other arm bone: Halo
        # gives a vertex two bones, and letting the hold compete with the
        # forearm share for the second slot flipped the top two from
        # (upperarm, spine1) to (upperarm, forearm) across one 0.38-unit edge
        # and tore it x9.985 (first v389 build).
        if "bip01 spine1" in truth and chain[0][0] in held:
            fade = smooth(abs(point.y), SOCKET_IN, SOCKET_OUT)
            if (max(held.values()) < SOCKET_CORNER_LEADER
                    and SOCKET_CORNER_Y[0] < abs(point.y) < SOCKET_CORNER_Y[1]
                    and SOCKET_CORNER_Z[0] < point.z < SOCKET_CORNER_Z[1]):
                fade *= SOCKET_CORNER_FADE
                corner_held.add(index)
            hold = SOCKET_HOLD * (1.0 - fade)
            if hold > 1e-3:
                top = sorted(held.items(), key=lambda pair: -pair[1])[0]
                # The hold may never be the larger share: in the elbow blend
                # the arm's own share is split, and a hold bigger than the
                # larger half put 24 arm points on the body (test_halo_skin
                # bar 0) on the first build with this rule.
                hold = min(hold, 0.96 * top[1] / (1.0 + top[1]))
                kept = [(top[0], top[1] * (1.0 - hold)), ("bip01 spine1", hold)]
        return kept

    def apply_shares(index, kept):
        size = sum(weight for _, weight in kept)
        if size <= 0.0:
            return False
        for group in object_data.vertex_groups:
            group.remove([index])
        for bone, weight in kept:
            group = object_data.vertex_groups.get(bone)
            if group is None:
                group = object_data.vertex_groups.new(name=bone)
            group.add([index], weight / size, "REPLACE")
        return True

    for members in pieces.values():
        small = len(members) < 4
        # A piece is re-skinned only if it is an ARM'S piece already: more of its
        # points ride an arm bone than anything else. Deciding by distance alone
        # took 95 pieces - chest plates, straps, pouches - and threw them off the
        # body the moment the arm lifted, which is a hole where a plate was. The
        # plates keep exactly what they had; only the sleeve, its pad and the
        # glove are made again, and they are made properly.
        names = {group.index: group.name for group in object_data.vertex_groups}
        tally = {}
        for index in members:
            best, weight = None, -1.0
            for entry in mesh.vertices[index].groups:
                if entry.weight > weight:
                    best, weight = entry.group, entry.weight
            carried = names.get(best, "")
            if carried:
                tally[carried] = tally.get(carried, 0) + 1
        if not tally:
            continue
        leading = max(tally, key=tally.get)
        score = {}
        for limb, chain in chains.items():
            gaps = sorted(closest(mesh.vertices[index].co, chain)[0]
                          for index in members)
            score[limb] = gaps[len(gaps) // 2]
        limb = min(score, key=score.get)
        if score[limb] > reach * 2.5:
            continue
        # A piece is the arm's only if a good part of it ALREADY rides an arm bone
        # of the side its own position puts it on: half was the first bar, and
        # with Halo's own arm joints standing 5.5 units above the avatar's the
        # left cuff - 71 points bridging the glove and the sleeve - split 30 on
        # forearm and hand against 41 on the thigh, and the glove then ended at
        # the wrist and the cuff at the thigh. A quarter is the bar; every plate
        # with a rim point or four on the arm is still far under it (measured:
        # the chest plates and the hip pouches carry none). Distance cannot
        # decide this:
        # the hand hangs beside the hip in the bind pose, and a hip pouch measured
        # nearer the hand than the pelvis - it floated up beside the fist on the
        # first build that trusted distance. What the piece rides says what the
        # piece is; the position says which side it is on, which is the one thing
        # the arriving weights got wrong.
        side = limb[1]
        bones_here = {name for name, _, _ in chains[limb]}
        owned = 0
        for index in members:
            best, weight = None, -1.0
            for entry in mesh.vertices[index].groups:
                if entry.weight > weight:
                    best, weight = entry.group, entry.weight
            if names.get(best, "") in bones_here:
                owned += 1
        if small:
            # A sliver of a point or three standing beside the sleeve - the
            # back of the elbow is three points of its own, cut off the sleeve
            # by the mesh's seams - is the arm's only when every point of it
            # lies within `reach` of that arm's chain and most of it already
            # rides the arm. Anything else so small keeps its weights.
            if owned * 2 < len(members) or score[limb] > reach:
                continue
            chain = chains[limb]
            for index in members:
                side_of[index] = limb
                if apply_shares(index, shares(index, chain)):
                    skinned += 1
            taken.append((limb[1], len(members)))
            continue
        if owned * 4 < len(members):
            # Not an arm's piece: it is armour, and armour is one piece that turns
            # by one bone. Any point of it that the arriving weights left on an arm
            # bone is handed back to the bone the piece itself rides - measured, a
            # plate's rim carried four points on the upper arm, and eighty degrees
            # drew the edge between them and the plate to x3.23. A plate cannot
            # half follow an arm and stay a plate.
            every = set()
            for limb_bones in chains.values():
                every.update(name for name, _, _ in limb_bones)
            spine_bone = leading if leading not in every else None
            if spine_bone:
                group = object_data.vertex_groups.get(spine_bone)
                if group is not None:
                    for index in members:
                        best, weight = None, -1.0
                        for entry in mesh.vertices[index].groups:
                            if entry.weight > weight:
                                best, weight = entry.group, entry.weight
                        if names.get(best, "") in every:
                            for other in object_data.vertex_groups:
                                other.remove([index])
                            group.add([index], 1.0, "REPLACE")
            continue
        chain = chains[limb]
        for index in members:
            if index not in pads:
                side_of[index] = limb
            if apply_shares(index, shares(index, chain)):
                skinned += 1
                if index in pads:
                    pad_count += 1
        taken.append((side, len(members)))

    if not skinned:
        return None

    # The tag compiler welds coincident positions into one vertex, and it cannot
    # weld two points that ride different bones without dragging one of them.
    # Measured on the built file at 60 of elbow: 84 coincident pairs on the left
    # elbow, one end riding l upperarm at full weight and its twin l forearm, and
    # the pair drew 4.006 units apart - a shard beside the raised forearm. So the
    # coincident points of one limb are given the same share, the one their
    # position earns, and the weld has nothing to choose between.
    names_now = {group.index: group.name for group in object_data.vertex_groups}
    coincident = {}
    for index in range(len(mesh.vertices)):
        point = mesh.vertices[index].co
        coincident.setdefault((round(point.x, 2), round(point.y, 2),
                               round(point.z, 2)), []).append(index)
    agreed = 0
    changed = 0
    for group in coincident.values():
        if len(group) < 2:
            continue
        for limb, chain in chains.items():
            here = {name for name, _, _ in chain}
            held = []
            for index in group:
                best, weight = None, -1.0
                for entry in mesh.vertices[index].groups:
                    if entry.weight > weight:
                        best, weight = entry.group, entry.weight
                if names_now.get(best, "") in here:
                    held.append(index)
            if len(held) < 2:
                continue
            for index in held:
                was = tuple(sorted((names_now.get(entry.group, ""),
                                    round(entry.weight, 4))
                                   for entry in mesh.vertices[index].groups))
                if not apply_shares(index, shares(index, chain)):
                    continue
                agreed += 1
                now = tuple(sorted((names_now.get(entry.group, ""),
                                    round(entry.weight, 4))
                                   for entry in mesh.vertices[index].groups))
                if now != was:
                    changed += 1

    # The tag compiler welds identical positions. The sleeve's mouth sits on the
    # chest's own surface, so every arm point standing on a chest point is moved
    # 0.09 toward its own arm's axis: a fourteenth of a percent of this model's
    # height, invisible, and enough that the two pieces are still two pieces when
    # the model is built. Without it the compiler sews them back into one surface
    # and the shoulder has an edge with an arm bone at one end and a chest bone at
    # the other - which no weighting can make peace with.
    buckets = {}
    for index in range(len(mesh.vertices)):
        if index in side_of:
            continue
        point = mesh.vertices[index].co
        key = (round(point.x * 20.0), round(point.y * 20.0), round(point.z * 20.0))
        buckets.setdefault(key, []).append(index)
    nudged = 0
    names_now = {group.index: group.name for group in object_data.vertex_groups}
    clearing = dict(side_of)
    for index in range(len(mesh.vertices)):
        if index in clearing:
            continue
        best, weight = None, -1.0
        for entry in mesh.vertices[index].groups:
            if entry.weight > weight:
                best, weight = entry.group, entry.weight
        carried = names_now.get(best, "")
        words = carried.split()
        if (carried.endswith(("upperarm", "forearm", "hand")) and len(words) > 1
                and ("arm", words[1]) in chains):
            clearing[index] = ("arm", words[1])
    for index, limb in clearing.items():
        point = mesh.vertices[index].co
        key = (round(point.x * 20.0), round(point.y * 20.0), round(point.z * 20.0))
        if not any((mesh.vertices[other].co - point).length < 0.18
                   for other in buckets.get(key, ())):
            continue
        chain = chains[limb]
        distance, number, where = closest(point, chain)
        name, head, tail = chain[number]
        spine = tail - head
        span = spine.length_squared
        centre = head + spine * (0.0 if span < 1e-9 else
                                 max(0.0, min(1.0, (point - head).dot(spine) / span)))
        inward = point - centre
        if inward.length < 1e-6:
            continue
        mesh.vertices[index].co = point - inward.normalized() * 0.09
        nudged += 1

    # v391: the sleeve's lower inboard wall is let down into the armpit at
    # rest (see the note above the constants). It runs after every weight is
    # laid, so the weights are the ones the v389-v390 rules gave; only where
    # the cloth stands changes, and only behind the pad and the sleeve's own
    # outer wall, where no view from outside reaches it.
    for index in side_of:
        if index in pads:
            continue
        point = mesh.vertices[index].co
        if (abs(point.y) > ARMPIT_DROP_Y or point.z <= ARMPIT_DROP_Z[0]
                or point.z >= ARMPIT_DROP_FADE[1]):
            continue
        share = smooth(point.z, ARMPIT_DROP_Z[0], ARMPIT_DROP_Z[1]) * \
            (1.0 - smooth(point.z, ARMPIT_DROP_FADE[0], ARMPIT_DROP_FADE[1]))
        if share <= 1e-6:
            continue
        mesh.vertices[index].co = Vector((point.x, point.y,
                                          point.z - ARMPIT_DROP * share))
        dropped += 1

    log("%s: %d point(s) in %d piece(s) skinned along their own arm's chain, by "
        "position along the arm and never by the group they arrived with; %d "
        "coincident point(s) checked against the points they stand on, %d given a "
        "different share so the compiler's weld cannot join two bones; %d held "
        "0.09 clear of the chest (%s)"
        % (object_data.name, skinned, len(taken), agreed, changed, nudged, when))
    if pad_count:
        log("%s: %d point(s) of the shoulder pads ride their arm's own upper "
            "arm bone whole, at full weight, and turn with the arm about the "
            "shoulder joint (%s)" % (object_data.name, pad_count, when))
    if corner_held:
        log("%s: %d point(s) at the armpit's front-lower corner keep the "
            "chest hold %.0f%% stronger than the fade gives them (fade x%.2f, "
            "hold %.3f instead of %.3f) so the corner's cloth covers the front "
            "of the armhole at 80/60 (%s)"
            % (object_data.name, len(corner_held),
               (1.0 - SOCKET_CORNER_FADE) * 100.0, SOCKET_CORNER_FADE,
               SOCKET_HOLD * (1.0 - SOCKET_CORNER_FADE * smooth(8.70, SOCKET_IN, SOCKET_OUT)),
               SOCKET_HOLD * (1.0 - smooth(8.70, SOCKET_IN, SOCKET_OUT)), when))
    if dropped:
        log("%s: %d point(s) of the sleeve's lower inboard wall hang %.1f "
            "units lower at rest, in the armpit behind the pad and beside the "
            "chest (full from z %.1f to z %.1f, fading out by z %.1f; nothing "
            "below z %.1f or outboard of |y| %.1f), so the cloth held on the "
            "chest still covers the chest's armhole ring at 80/60 (%s)"
            % (object_data.name, dropped, ARMPIT_DROP, ARMPIT_DROP_Z[1],
               ARMPIT_DROP_FADE[0], ARMPIT_DROP_FADE[1], ARMPIT_DROP_Z[0],
               ARMPIT_DROP_Y, when))
    return skinned


GLB_COMPONENT = {5120: ("b", 1), 5121: ("B", 1), 5122: ("h", 2),
                 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
GLB_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def glb_chunks(path):
    """The JSON document and the binary chunk a .glb stores."""
    try:
        with open(path, "rb") as stream:
            data = stream.read()
    except OSError:
        return None, None
    if data[:4] != b"glTF":
        return None, None
    at, document, body = 12, None, None
    while at + 8 <= len(data):
        length, kind = struct.unpack("<II", data[at:at + 8])
        at += 8
        chunk = data[at:at + length]
        at += length
        if kind == 0x4E4F534A:
            document = json.loads(chunk)
        elif kind == 0x004E4942:
            body = chunk
    return document, body


def glb_accessor(document, body, index):
    """One accessor's values, read the way the .glb stores them."""
    accessor = document["accessors"][index]
    view = document["bufferViews"][accessor["bufferView"]]
    code, size = GLB_COMPONENT[accessor["componentType"]]
    width = GLB_WIDTH[accessor["type"]]
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    stride = view.get("byteStride") or size * width
    out = []
    for step in range(accessor["count"]):
        values = struct.unpack_from("<" + code * width, body, start + step * stride)
        out.append(values[0] if width == 1 else values)
    return out


def glb_node_matrix(node):
    """A node's own transform, from the matrix it stores or the TRS it stores.

    glTF writes a matrix column by column, so the sixteen numbers are read into
    rows here - the transpose of how a reader that assumed rows would take them.
    """
    if "matrix" in node:
        values = node["matrix"]
        return Matrix([[values[0], values[4], values[8], values[12]],
                       [values[1], values[5], values[9], values[13]],
                       [values[2], values[6], values[10], values[14]],
                       [values[3], values[7], values[11], values[15]]])
    # glTF stores a turn x, y, z, w; Blender's quaternion is w, x, y, z.
    stored = node.get("rotation") or (0.0, 0.0, 0.0, 1.0)
    turn = Quaternion((stored[3], stored[0], stored[1], stored[2]))
    scale = node.get("scale") or (1.0, 1.0, 1.0)
    return (Matrix.Translation(Vector(node.get("translation") or (0.0, 0.0, 0.0)))
            @ turn.to_matrix().to_4x4()
            @ Matrix.Diagonal(Vector((scale[0], scale[1], scale[2], 1.0))))


def glb_node_worlds(document):
    """Every node's world matrix, composed down the tree the .glb stores."""
    nodes = document["nodes"]
    parent = {}
    for index, node in enumerate(nodes):
        for child in node.get("children") or ():
            parent[child] = index
    cache = {}

    def world(index):
        if index not in cache:
            local = glb_node_matrix(nodes[index])
            cache[index] = (local if index not in parent
                            else world(parent[index]) @ local)
        return cache[index]

    for index in range(len(nodes)):
        world(index)
    return cache


def the_export_holds_a_pose(path):
    """Every vertex of an avatar export, where its own skeleton draws it.

    A .glb carries a bind pose and a pose per node: the points, the four joints
    and weights each point rides, each joint's inverse bind matrix, and each
    node's transform. Skinning a point by those is what the viewer that drew the
    reference did, so the answer is the picture itself - y-up metres, in the
    avatar's own room, arms down and shoulder pads on the shoulders.

    Returns {"meshes": [{"name", "rest", "posed"}], "joints": {name: head}},
    or None when the file carries no skin to read.
    """
    document, body = glb_chunks(path)
    if not document or not document.get("skins") or body is None:
        return None
    skin = document["skins"][0]
    worlds = glb_node_worlds(document)
    bind = glb_accessor(document, body, skin["inverseBindMatrices"])
    places = []
    for number, _node in enumerate(skin["joints"]):
        raw = bind[number]
        inverse = Matrix([[raw[0], raw[4], raw[8], raw[12]],
                          [raw[1], raw[5], raw[9], raw[13]],
                          [raw[2], raw[6], raw[10], raw[14]],
                          [raw[3], raw[7], raw[11], raw[15]]])
        places.append(worlds[skin["joints"][number]] @ inverse)
    joints = {}
    for number, node in enumerate(skin["joints"]):
        name = document["nodes"][node].get("name") or ""
        joints[name] = tuple(worlds[node].translation)
    meshes = []
    for mesh in document["meshes"]:
        rest, posed, uvs, tris = [], [], [], []
        for primitive in mesh["primitives"]:
            attributes = primitive["attributes"]
            base = len(rest)
            points = glb_accessor(document, body, attributes["POSITION"])
            rides = glb_accessor(document, body, attributes["JOINTS_0"])
            weights = glb_accessor(document, body, attributes["WEIGHTS_0"])
            for index, point in enumerate(points):
                rest.append(tuple(point))
                moved = Vector((0.0, 0.0, 0.0))
                total = 0.0
                for slot in range(4):
                    weight = weights[index][slot]
                    if weight <= 0.0:
                        continue
                    total += weight
                    moved += (places[rides[index][slot]] @ Vector(point)) * weight
                posed.append(tuple(moved / total) if total > 0.0 else tuple(point))
            # The atlas this mesh's shader draws, kept with the points: the
            # build's UVs and the export's are not the same layout, so the
            # sheet and the coordinates that read it have to travel together.
            texture = attributes.get("TEXCOORD_0")
            if texture is not None:
                for pair in glb_accessor(document, body, texture):
                    uvs.append((pair[0], 1.0 - pair[1]))
            if "indices" in primitive and texture is not None:
                flat = []
                for value in glb_accessor(document, body, primitive["indices"]):
                    flat.append(value[0] if isinstance(value, tuple) else value)
                for step in range(0, len(flat) - 2, 3):
                    tris.append((base + flat[step], base + flat[step + 1],
                                 base + flat[step + 2]))
        meshes.append({"name": mesh.get("name") or "", "rest": rest,
                       "posed": posed, "uvs": uvs, "triangles": tris})
    if not meshes:
        return None
    joint_place = {}
    for number, node in enumerate(skin["joints"]):
        joint_place[document["nodes"][node].get("name") or ""] = places[number]
    # The head joint's own drop, with the turn taken out: measured, the export's
    # head joint turns 8.48 degrees about (0.47 -0.39 0.79) - four degrees of
    # that about the middle-to-side axis, which stands a head 83 mm off its own
    # mirror image. A head is one rigid piece, so it cannot be both turned and
    # symmetric; the suit ships symmetric, so the head keeps the drop and stands
    # straight.
    head_drop = None
    if "Head" in joint_place:
        stood = Vector(joints["Head"])
        sat = joint_place["Head"].inverted() @ stood
        head_drop = (0.0, stood.y - sat.y, stood.z - sat.z)
        # The export's own head placement, turn and all: rotating about the
        # joint's rest place and moving it to where the export stands it. The
        # head and the helmet are one rigid unit, so they must keep this rather
        # than a straightened drop - the 8.48 degree turn is what nests the
        # skull inside the shell.
        head_matrix = (Matrix.Translation(stood)
                       @ joint_place["Head"].inverted().to_3x3().to_4x4()
                       @ Matrix.Translation(-sat))
    # Where the head begins, in the export's own metres: the head is the mesh
    # that starts highest - not the body under it (which starts at the floor)
    # and not the suit, whose crown is above the head's but whose lowest point
    # is the sole. Measured on the arms-down export: head 1.1031 m, body
    # 0.0047 m, suit 0.0014 m.
    starts = [min(point[1] for point in entry["rest"]) for entry in meshes]
    head_low = min((start for start in starts
                    if start >= max(starts) - 0.1), default=None)
    return {"meshes": meshes, "joints": joints, "joint_place": joint_place,
            "head_low": head_low, "head_drop": head_drop,
            "head_matrix": head_matrix, "path": path}


def the_avatar_holds_the_plates(object_data, pose, item_box, item_points,
                                scale=1.0, when=""):
    """Say which point of the avatar's export each point of the item is.

    The item and the export are one mesh: measured, the .obj's 5,294 points and
    the export's T-pose points agree to 4 microns, in the same order and the
    same metres. The build welds 639 duplicate points away, so the indices stop
    lining up - the places do not, and the export is one file away.

    The mesh is recognised by the item's own box and point count, not by its
    name: the export renames the suit by the slot it fills (this armour came
    back as plain "hair"), so a name is the one thing that cannot be trusted.
    Only the suit is mapped - the avatar's own head and body under it are placed
    by the build's own pass, and a point of the armour has no business onto a
    point of the skin.

    Returns (mapped, missed); every point that is not on the export within
    0.1 mm is left to the build's own placement.
    """
    mesh = object_data.data
    wanted = None
    for entry in pose["meshes"]:
        if len(entry["rest"]) != item_points:
            continue
        if item_box is not None:
            low = [min(point[axis] for point in entry["rest"]) for axis in range(3)]
            high = [max(point[axis] for point in entry["rest"]) for axis in range(3)]
            if not all(abs(low[axis] - item_box[0][axis]) < 1e-3
                       and abs(high[axis] - item_box[1][axis]) < 1e-3
                       for axis in range(3)):
                continue
        wanted = entry
        break
    if wanted is None:
        log("%s: the reference export holds no %d-point mesh with the item's own "
            "box, so no point of the suit is taken from it (%s)"
            % (object_data.name, item_points, when))
        return 0, 0
    tree = kdtree.KDTree(len(wanted["rest"]))
    for index, point in enumerate(wanted["rest"]):
        tree.insert(Vector(point), index)
    tree.balance()
    ported = set()
    group = object_data.vertex_groups.get(PORT_GROUP)
    if group is not None:
        for vertex in mesh.vertices:
            for entry in vertex.groups:
                if entry.group == group.index:
                    ported.add(vertex.index)
                    break
    places = []
    missed = 0
    for vertex in mesh.vertices:
        if vertex.index in ported:
            places.append(-1)
            continue
        # The mesh may already have been grown onto the biped's height; the
        # export's rest points are in the metres the file authored, so the
        # lookup is made in those and the growth divided back out.
        where = (vertex.co.x / scale, vertex.co.y / scale, vertex.co.z / scale)
        # kdtree.find answers (point, index, distance) - the distance is third.
        found, at, near = tree.find(Vector(where))
        if found is None or at < 0 or near > 1e-4:
            places.append(-1)
            missed += 1
        else:
            places.append(at)
    object_data["avatar_pose"] = places
    object_data["avatar_pose_mesh"] = pose["meshes"].index(wanted)
    return sum(1 for index in places if index >= 0), missed


def the_avatar_pose_map(object_data):
    """The export point each vertex stands on, or None when there is no map."""
    places = object_data.get("avatar_pose")
    if not places or len(places) != len(object_data.data.vertices):
        return None
    places = list(places)
    if not any(index >= 0 for index in places):
        return None
    return places


# Half-width, in the export's metres, of the strip across the middle whose
# points keep the place the export draws them in instead of borrowing a
# neighbour's pose offset. The item's centred details - the chest latch, the
# belt buckle and the strap below it - straddle this line, and their welded
# points have no mirror partner there: measured on v330, those points stood up
# to 0.8 of a unit off the export's own place, which leaned the latch and folded
# the buckle into a black star. 0.035 m is 1.8 build units, wide enough for the
# 3-unit latch and the 4-unit buckle, and narrow enough to leave every plate.
CENTRE_KEPT = 0.035
# ...and only on the surfaces that read. The crotch's hidden inner faces sit at
# zero depth: the one the joint battery caught stood at build z 31, depth 0.15,
# and with the export's own place it tore to x5.44 at a 45 degree thigh (bar
# x3.90, v331). They keep the neighbour's offset as before; the front surfaces
# of the buckle, the strap and the latch are 0.09 to 0.14 out and take the rule.
CENTRE_DEPTH = 0.04


def the_plates_stand_where_the_avatar_holds_them(object_data, pose, scale,
                                                 built_scale, when="",
                                                 rest=None, rest_scale=1.0,
                                                 armature=None):
    """Move every mapped point onto the place the avatar's own export draws it.

    ``scale`` is Halo units per metre, and it is the avatar's own head joint on
    Halo's head node - the one landmark two different skeletons share, so the
    helmet still turns about the neck instead of about a point over it. The
    pose is the export's own skinning and nothing else: measured, every edge
    that lies inside a plate keeps its length (2,653 edges, worst x1.000000), so
    no plate bends; the edges that move are the ones between the pad and the
    chest, and they close by 31 mm - the fold the reference has, and the gap the
    built shoulder did not.

    ``built_scale`` is the factor the mesh was built at. A point the export does
    not hold - the avatar's own head, which the build ports from a mesh with
    twice the points - rides the export's Head joint instead: ``rest`` is where
    the build had each point before it was stood, in ``rest_scale`` times the
    export's metres, and every point above the head's cut is carried by that
    joint's own place. Measured, the export's pose drops the head joint 20.5 mm
    and the head mesh 24 mm; left where the T-pose drew it the skull stood out
    of the helmet's crown. Whatever is left below the head keeps the same ratio
    about the floor it had, so it shrinks with the suit instead of floating.

    Returns (placed, lift): the count moved, and how far the suit was lifted so
    its soles stand on the floor the built model already stands on.
    """
    mesh = object_data.data
    places = the_avatar_pose_map(object_data)
    if places is None:
        return 0, 0.0, None
    entry = pose["meshes"][object_data.get("avatar_pose_mesh") or 0]
    floor = min(vertex.co.z for vertex in mesh.vertices)
    ratio = scale / built_scale if built_scale > 0.0 else 1.0
    # The reference's pose is not symmetric: measured on the export itself, a
    # point stands 27.5 mm from its own mirror image at the median and 120 mm at
    # worst, because the artist posed each arm and leg by hand. The suit ships
    # the same on both sides, so every point with an exact mirror partner takes
    # the average of its own and its partner's reference places, mirrored - the
    # pair moves by the same amount, so a plate keeps its shape while the
    # reference's left-right difference is removed.
    # The pairing is made between the points the mesh actually ships, not
    # between the export's: the build welds 639 duplicate points away, so a
    # point's mirror partner in the export can be an index no vertex stands on,
    # and the join misses - measured, that left the right hand and the right
    # calf 119 and 136 mm off while the other 2,500 points paired.
    tree = kdtree.KDTree(len(mesh.vertices))
    for vertex in mesh.vertices:
        point = rest[vertex.index] if rest is not None else (0.0, 0.0, 0.0)
        tree.insert(Vector((point[0] / rest_scale, point[1] / rest_scale,
                            point[2] / rest_scale)), vertex.index)
    tree.balance()
    targets = list(entry["posed"])
    # A point the head joint carries rigidly is already in its one place. The
    # export's helmet is rigid to 0.000 mm over 365 points (measured on
    # MyAvatar_arms_down.glb: rest to posed is one 8.48 degree turn at scale
    # 1.0000), so its own posed point is that turn and nothing else. Mirroring
    # it onto a partner, or moving it by a neighbour's borrowed offset, is what
    # tore the crown into loose plates - measured on v347, 2,205 points took a
    # partner's place and 1,258 rode an offset, and the helmet came out as slabs
    # over a hole instead of the closed dome the item ships.
    carrier = pose.get("joint_place", {}).get("Head")
    drop = pose.get("head_drop")  # kept for the log below
    held = set()
    if carrier is not None:
        for index, place in enumerate(places):
            if place < 0:
                continue
            want = carrier @ Vector(entry["rest"][place])
            if (Vector(entry["posed"][place]) - want).length < 1e-6:
                held.add(place)
        if held and drop is not None:
            # The held set has to be the same on both sides: a point the export
            # happens to carry rigidly on one side only would keep the drop
            # while its twin took the export's 8.48 degree turn, and the pair
            # would stand 66 mm apart (measured: the mirror gate read 75.58 mm
            # against a 75 mm bar). Every twin of a held point is held too.
            twins = {}
            for index, point in enumerate(entry["rest"]):
                twins[(round(-point[0], 5), round(point[1], 5),
                       round(point[2], 5))] = index
            for place in list(held):
                point = entry["rest"][place]
                twin = twins.get((round(point[0], 5), round(point[1], 5),
                                  round(point[2], 5)))
                if twin is not None:
                    held.add(twin)
            # The suit ships symmetric and the export's head does not: its one
            # 8.48 degree turn is about a tilted axis, so the crown stands 83 mm
            # off its own mirror image and a centre-crossing shell reads 75.58
            # mm (the mirror gate's bar is 75). The mirror pass cannot fix that
            # - it moves each point to a partner's mirrored place, and on a
            # rigid shell one wrong pair tears the crown into loose plates
            # (measured on v347). So the helmet is straightened as one piece:
            # each point and its twin take the average of the export's place and
            # the twin's mirrored place. The turn is one rigid motion, so the
            # average is the same for every point and the shell stays closed,
            # while what is left of the tilt cancels between the two sides.
            seen = set()
            for place in sorted(held):
                if place in seen:
                    continue
                point = entry["rest"][place]
                twin = twins.get((round(point[0], 5), round(point[1], 5),
                                  round(point[2], 5)))
                aims = Vector(entry["posed"][place])
                if twin is None:
                    targets[place] = (aims.x, aims.y, aims.z)
                    seen.add(place)
                    continue
                theirs = Vector(entry["posed"][twin])
                mid = (0.5 * (aims.x - theirs.x),
                       0.5 * (aims.y + theirs.y),
                       0.5 * (aims.z + theirs.z))
                targets[place] = mid
                targets[twin] = (-mid[0], mid[1], mid[2])
                seen.add(place)
                seen.add(twin)
            log("%s: %d point(s) the head joint carries rigidly are straightened "
                "as one piece, so the helmet keeps the item's own symmetry (%s)"
                % (object_data.name, len(held), when))
    # The reference's own left and right sides are not mirror images: on this
    # export the right foot stands 8 cm further out than the left. Mirroring
    # only the +x side pulled one leg inward by four units and gave the suit a
    # narrow stance neither the item nor its rest pose has. The item is
    # symmetric, so each pair takes the average of both reference places and
    # that one place is mirrored to each - the reference's own left-right
    # difference is removed, and a paired plate keeps its shape because both
    # points move by the same amount.
    levelled = 0
    joined = set()
    for vertex in mesh.vertices:
        here = places[vertex.index]
        if here < 0 or rest is None:
            continue
        point = rest[vertex.index]
        if point[0] < 0.0:
            continue
        found, at, near = tree.find(Vector((-point[0] / rest_scale,
                                            point[1] / rest_scale,
                                            point[2] / rest_scale)))
        if found is None or at < 0 or at == vertex.index or near > 1e-3:
            continue
        partner = places[at]
        if partner < 0:
            continue
        aims = targets[here]
        theirs = targets[partner]
        middle = (0.5 * (aims[0] - theirs[0]),
                  0.5 * (aims[1] + theirs[1]),
                  0.5 * (aims[2] + theirs[2]))
        targets[here] = middle
        targets[partner] = (-middle[0], middle[1], middle[2])
        levelled += 1
        joined.add(vertex.index)
        joined.add(at)
    # A seam the weld closed can leave a point with no mirror partner of its
    # own; measured, twelve of them stood 92 to 136 mm off. They ride the plate
    # they are welded into: each takes the offset its nearest paired point
    # took, so it travels with its neighbours instead of keeping the one place
    # in the reference that had no partner.
    carried_by = 0
    if joined and rest is not None:
        near = kdtree.KDTree(len(joined))
        for index in joined:
            point = rest[index]
            near.insert(Vector((point[0] / rest_scale, point[1] / rest_scale,
                                point[2] / rest_scale)), index)
        near.balance()
        for vertex in mesh.vertices:
            here = places[vertex.index]
            if here < 0 or vertex.index in joined or here in held:
                continue
            point = rest[vertex.index]
            if abs(point[0]) < CENTRE_KEPT and point[2] > CENTRE_DEPTH:
                continue
            found, at, away = near.find(Vector((point[0] / rest_scale,
                                                point[1] / rest_scale,
                                                point[2] / rest_scale)))
            if found is None or at < 0:
                continue
            theirs = places[at]
            if theirs < 0:
                continue
            was = entry["rest"][theirs]
            now = targets[theirs]
            targets[here] = (point[0] / rest_scale + (now[0] - was[0]),
                             point[1] / rest_scale + (now[1] - was[1]),
                             point[2] / rest_scale + (now[2] - was[2]))
            carried_by += 1
    if carried_by:
        log("%s: %d point(s) with no mirror partner ride the offset of the "
            "nearest paired point (%s)" % (object_data.name, carried_by, when))
    # The tag compiler welds identical positions into one vertex, and it cannot
    # weld two points that ride different bones without dragging one of them.
    # The build already holds the sleeve off the chest while it is authored; the
    # pose is what lays new pairs on each other - measured on the reference pose,
    # whole plates fused into one 17,688-point piece and the arm could not be
    # found in the file at all. Each limb point that the pose has put on a point
    # of another bone is moved 0.09 units along its own bone, the same nudge the
    # authored pass uses, and the pair is two pieces again.
    nudged = 0
    if armature is not None and rest is not None and scale > 0.0:
        axes = {}
        for bone in armature.data.bones:
            span = bone.tail_local - bone.head_local
            if span.length > 1e-6:
                axes[bone.name] = span.normalized()
        names_now = {group.index: group.name for group in object_data.vertex_groups}

        def rode(vertex):
            best, weight = None, -1.0
            for entry in vertex.groups:
                if entry.weight > weight:
                    best, weight = entry.group, entry.weight
            return names_now.get(best, "") if best is not None else ""

        shared = {}
        for vertex in mesh.vertices:
            here = places[vertex.index]
            if here < 0:
                continue
            point = targets[here]
            shared.setdefault((round(point[0], 4), round(point[1], 4),
                               round(point[2], 4)), []).append(vertex.index)
        limbs = ("upperarm", "forearm", "hand", "thigh", "calf", "foot")
        for group in shared.values():
            if len(group) < 2:
                continue
            if len({rode(mesh.vertices[index]) for index in group}) < 2:
                continue
            for index in group:
                bone = rode(mesh.vertices[index])
                if not bone.endswith(limbs):
                    continue
                along = axes.get(bone)
                here = places[index]
                if along is None or here < 0:
                    continue
                point = targets[here]
                step = 0.09 / scale
                targets[here] = (point[0] + along.x * step,
                                 point[1] + along.y * step,
                                 point[2] + along.z * step)
                nudged += 1
    if nudged:
        log("%s: %d limb point(s) the pose laid on another bone are held 0.09 "
            "units off it, so the compiler's weld keeps them two pieces (%s)"
            % (object_data.name, nudged, when))
    if levelled:
        log("%s: %d point pair(s) take the average of both reference places, "
            "mirrored, so the suit keeps the item's own stance and stands the "
            "same on both sides of the middle (%s)"
            % (object_data.name, levelled, when))
    head_place = pose.get("head_drop")
    head_low = pose.get("head_low")
    if rest is None or len(rest) != len(mesh.vertices):
        head_place, head_low = None, None
    lowest = None
    carried = set()
    # Which points are the ported skin: only these are brought to the size the
    # helmet has room for. The armour's own shell keeps Halo's size exactly.
    slots_now = [slot.material.name if slot.material else ""
                 for slot in object_data.material_slots]
    skin = set()
    neck = set()
    if head_place is not None and head_low is not None:
        skin_slots = {index for index, name in enumerate(slots_now)
                      if name.lower().endswith(" face")}
        neck_slots = {index for index, name in enumerate(slots_now)
                      if name.lower().endswith(" body")}
        for polygon in mesh.polygons:
            if polygon.material_index in skin_slots:
                skin.update(polygon.vertices)
            elif polygon.material_index in neck_slots:
                neck.update(polygon.vertices)
    skin_stand = None
    if skin:
        tall = [rest[index][1] / rest_scale for index in skin]
        deep = sum(rest[index][2] / rest_scale for index in skin) / len(skin)
        # The shrink is levelled on the middle of the face. Measured on v343,
        # scaling about the head joint's zeroed height dropped the whole head
        # into the chest - crown 76.75 -> 62.92 - because that component is the
        # floor, not the neck. Sideways 0 is the mirror plane; the middle of the
        # head keeps eyes, nose and mouth inside the visor opening.
        skin_stand = (0.0, 0.5 * (min(tall) + max(tall)), deep)
    for vertex, index in zip(mesh.vertices, places):
        if index >= 0:
            here = targets[index]
            point = Vector((here[2] * scale, here[0] * scale, here[1] * scale))
        elif (head_place is not None and head_low is not None
                and rest[vertex.index][1] / rest_scale >= head_low):
            place = Vector((rest[vertex.index][0] / rest_scale,
                            rest[vertex.index][1] / rest_scale,
                            rest[vertex.index][2] / rest_scale))
            place = place + Vector((0.0, head_place[1], head_place[2]))
            if vertex.index in skin:
                # Only the ported skin is brought to size. The helmet is Halo's
                # own and already the size a helmet is; scaling it with the
                # head is what crushed the shell - measured on v337, the whole
                # shell came out 18% small.
                #
                # The head is put where the export holds it: full size (the
                # similarity fit above is the export's own head at 1.1621 =
                # 1/0.86), then SKIN_FORWARD and SKIN_UP. The export draws
                # this same head inside this same helmet, so this placement is
                # the reference's arrangement, not a fit of ours; the skin's
                # clearance to the shell is measured on the built model below.
                stand = Vector(skin_stand)
                place = stand + (place - stand) * SKIN_FIT
                place = place + Vector((0.0, SKIN_UP / scale,
                                       SKIN_FORWARD / scale))
                below = (NECK_JAW - place.y * scale) / NECK_FADE
                if below > 0.0:
                    place.z -= NECK_TUCK * min(1.0, below) / scale
            elif vertex.index in neck:
                # The collar the item ships was drawn around Halo's own neck and
                # the port's neck is the avatar's: measured on v353 the ported
                # band is 6.66 build units across at its widest against a collar
                # hole 6.2 wide, so it spills over the rim as a bib. The head is
                # already brought down to 0.82 to fit the helmet, so the neck
                # takes the same 0.82 across (not up - its height is what the
                # jaw and the collar measure) and the two keep the size they
                # meet at.
                place = Vector((place.x * NECK_FIT, place.y,
                                place.z * NECK_FIT))
            here = (place.x, place.y, place.z)
            point = Vector((here[2] * scale, here[0] * scale, here[1] * scale))
            carried.add(vertex.index)
        else:
            continue
        vertex.co = point
        if lowest is None or point.z < lowest:
            lowest = point.z
    # The export this port is measured against puts the face's crown 0.022 m
    # below the helmet's top - MyAvatar_arms_down.glb: helmet 1.495 m, face
    # 1.473 m - and the two helmets stand at the same height here (the item's
    # top is 77.44 units, the export's 1.495 m x 52.034 = 77.46), so that gap is
    # 1.14 build units. Measured on v360, the build's crown stood 2.20 units
    # under a 77.44-unit helmet: the face sat 1.06 units low in an opening the
    # export fills with the forehead, and the band that showed above the brows
    # was the helmet's own dark inside. The head is lifted by the difference,
    # and only the head - the helmet is the item's and does not move.
    if skin and slots_now:
        crown = None
        brim = None
        for polygon in mesh.polygons:
            name = slots_now[polygon.material_index].lower()
            for index in polygon.vertices:
                point = mesh.vertices[index].co
                if index in skin:
                    crown = point.z if crown is None else max(crown, point.z)
                elif name.endswith(" base map"):
                    brim = point.z if brim is None else max(brim, point.z)
        if crown is not None and brim is not None and crown < brim - 1.14:
            step = brim - 1.14 - crown
            for index in skin:
                mesh.vertices[index].co.z += step
            log("%s: the face's crown stood %.2f under a helmet top of %.2f, "
                "where the export sets it %.2f under; the head is lifted %.2f "
                "into the opening it is drawn for"
                % (object_data.name, brim - crown, brim, 1.14, step))
    # The port's neck is a short band, and its bottom edge used to end in
    # mid-air above the item's collar: measured on v353 the edge stood at build
    # z 56.77 while the collar's front wall tops out at 56.2, so the suit's dark
    # inside showed as a hole under the chin. The band is carried down until the
    # edge is past that wall, measured off the suit itself - the front wall's
    # highest point on a circle 4 units around the neck's axis - so the edge is
    # hidden inside the collar. Only the band below the visible neck moves.
    if neck:
        points = [mesh.vertices[index].co for index in neck]
        top = max(point.z for point in points)
        bottom = min(point.z for point in points)
        mid_x = sum(point.x for point in points) / len(points)
        mid_y = sum(point.y for point in points) / len(points)
        wall = None
        for polygon in mesh.polygons:
            if not slots_now[polygon.material_index].lower().endswith(" base map"):
                continue
            for index in polygon.vertices:
                point = mesh.vertices[index].co
                if not 50.0 < point.z < 59.5 or point.x <= mid_x + 0.8:
                    continue
                # 2.5 units, not 4: at 4 the chest's shoulder plate at the same
                # radius reaches z 58.5 and reads as a taller wall than the
                # collar's lip, which put the neck's edge back above the lip
                # (measured on v355: wall 58.52 against an edge at 57.95).
                if ((point.x - mid_x) ** 2
                        + (point.y - mid_y) ** 2) ** 0.5 > 2.5:
                    continue
                wall = point.z if wall is None else max(wall, point.z)
        if wall is not None and top > bottom and bottom > wall - 0.5:
            want = wall - 0.5
            rate = (top - want) / (top - bottom)
            for index in neck:
                point = mesh.vertices[index].co
                point.z = top - rate * (top - point.z)
            log("%s: the neck's bottom edge stood at %.2f, above the collar's "
                "front wall at %.2f, so the suit's inside showed through; the "
                "band is carried down to %.2f, inside the collar"
                % (object_data.name, bottom, wall, want))
    if lowest is None:
        return 0, 0.0, None
    lift = floor - lowest
    # The export is the pose reference, not the model: every point it holds is
    # moved to where the artist's skinning puts it, so the arms hang and the
    # pads fold against the chest the way the reference does. The suit itself
    # is symmetric and remains so: a point and its exact mirror partner take
    # the average of both reference places, mirrored. The reference's two
    # sides were posed by hand and are not mirror images; copying that
    # asymmetry onto a symmetric item is what used to pull a plate off its
    # shell, while taking one side alone pulled a leg four units inward.
    targets = list(entry["posed"])
    # What the pose does to the suit's own shape, edge by edge: an edge whose
    # two ends both stand on the export is measured there, in the pose, against
    # the length it has in the file. A plate cannot change length; what does is
    # the seam between the pad and the chest, and that fold is the space the
    # built shoulder left open. The number goes in the log, not the render.
    changed = []
    for edge in mesh.edges:
        one, two = places[edge.vertices[0]], places[edge.vertices[1]]
        if one < 0 or two < 0:
            continue
        was = fit_length(fit_between(entry["rest"][one], entry["rest"][two]))
        if was <= 2e-3:
            continue
        now = fit_length(fit_between(targets[one], targets[two]))
        changed.append(abs(now - was))
    if changed:
        changed.sort()
        log("%s: the export's own pose changes an edge by %.2f mm at the median, "
            "%.2f mm at the 95th, %.2f mm at worst - a plate keeps its length, so "
            "the worst is the fold at the pad and the chest (%s)"
            % (object_data.name,
               1000.0 * changed[len(changed) // 2],
               1000.0 * changed[int(len(changed) * 0.95)],
               1000.0 * changed[-1], when))
    placed = 0
    for vertex, index in zip(mesh.vertices, places):
        if index >= 0:
            vertex.co.z += lift
            placed += 1
            continue
        if vertex.index in carried:
            vertex.co.z += lift
            continue
        x, y, z = vertex.co
        vertex.co = (x * ratio, y * ratio, floor + (z - floor) * ratio)
    mesh.update()
    return placed, lift, targets


def wear_the_export_paint(object_data, pose, places, entry, scale, lift):
    """Give every face the atlas coordinates the export's own copy holds.

    The suit's container carries one atlas and the site's export carries
    another: measured, the same 5,294 points read UVs that differ by up to 4.6
    atlas-widths, because the export's sheet is a repack (1004x912 against the
    item's 256x128). Shipping the container's coordinates while the user
    compares against the export is two different pictures of one model - the
    chest's grey insert comes out a narrow strip where the export paints a wide
    plate. So the coordinates are taken from the export, corner for corner, and
    the export's sheet is bound under them (wear_the_export_map).

    Matching is by position: after the exact placement pass every mapped point
    stands on its export point, so a triangle is found by the three points it
    is made of, whatever order the build's topology welded them into. A cap the
    build added across an open rim has no triangle in the export and keeps the
    coordinates the fill pass gave it.
    """
    mesh = object_data.data
    if mesh.uv_layers.active is None or not pose:
        return 0
    triangles = {}
    for number, drawn in enumerate(pose["meshes"]):
        posed = drawn.get("posed") or []
        uvs = drawn.get("uvs") or []
        for tri in drawn.get("triangles") or ():
            if max(tri) >= len(posed) or max(tri) >= len(uvs):
                continue
            key = tuple(sorted(tuple(round(value, 5) for value in posed[index])
                               for index in tri))
            triangles.setdefault(number, {})[key] = tri
    item_mesh = object_data.get("avatar_pose_mesh") or 0
    port_mesh = mesh.attributes.get("port_mesh")
    port_point = mesh.attributes.get("port_point")

    def born(vertex_index):
        if places[vertex_index] >= 0:
            return item_mesh, entry["posed"][places[vertex_index]]
        number = port_mesh.data[vertex_index].value if port_mesh else -1
        spot = port_point.data[vertex_index].value if port_point else -1
        if (number is None or spot is None or number < 0
                or number >= len(pose["meshes"]) or spot < 0
                or spot >= len(pose["meshes"][number]["posed"])):
            return None
        return number, pose["meshes"][number]["posed"][spot]

    painted = 0
    for polygon in mesh.polygons:
        corners = []
        number = None
        for loop in polygon.loop_indices:
            found = born(mesh.loops[loop].vertex_index)
            if found is None:
                corners = None
                break
            if number is None:
                number = found[0]
            elif found[0] != number:
                corners = None
                break
            corners.append((loop, tuple(round(value, 5) for value in found[1])))
        if not corners:
            continue
        tri = (triangles.get(number) or {}).get(
            tuple(sorted(spot for _loop, spot in corners)))
        if tri is None:
            continue
        posed = pose["meshes"][number]["posed"]
        uvs = pose["meshes"][number]["uvs"]
        matched = 0
        for loop, spot in corners:
            for index in tri:
                if tuple(round(value, 5) for value in posed[index]) == spot:
                    corner = uvs[index]
                    for every in mesh.uv_layers:
                        every.data[loop].uv = corner
                    matched += 1
                    break
        if matched == len(corners):
            painted += 1
    return painted


def wear_the_export_map(object_data, pose, stem, out, textures):
    """Bind the atlas the export's own coordinates read, and ship it.

    The armour material was drawing the item's 256x128 sheet - and the HEK copy
    beside the model was the ported body's skin, because both answered to
    ``body``. The export carries the sheet its own UVs were laid out on (the
    site's repacked armour atlas), so that is the picture the model has to
    sample: the item's sheet at the export's coordinates would be a smear, and
    the body's sheet at any coordinates is not armour at all. The sheet is
    written beside the build and handed to the HEK writer under the name the
    shader asks for.
    """
    path = pose.get("path")
    if not path or not os.path.exists(path):
        return 0
    model = glb_model.read(path)
    biggest = max(model["meshes"], key=lambda mesh: len(mesh["positions"]),
                  default=None)
    if biggest is None or biggest.get("image") is None:
        return 0
    image = model["images"][biggest["image"]]
    rgba, width, height = glb_model.decode_png(image["data"])
    wide = glb_model.bitmap_side(width)
    tall = glb_model.bitmap_side(height)
    pixels, wide, tall = glb_model.stretch_bitmap(rgba, width, height, wide, tall)
    picture = os.path.join(out, "%s base map.png" % stem)
    with open(picture, "wb") as handle:
        handle.write(face_eyes.png_bytes(pixels, wide, tall))
    loaded = bpy.data.images.load(picture, check_existing=False)
    loaded.reload()
    try:
        loaded.pack()
    except RuntimeError:
        pass
    bound = 0
    for material in object_data.data.materials:
        if material is None or not material.use_nodes:
            continue
        flat = (material.name or "").lower()
        if flat.endswith("face") or flat.endswith("body"):
            continue
        for node in material.node_tree.nodes:
            if node.type == "TEX_IMAGE":
                node.image = loaded
                bound += 1
                break
    if bound:
        textures.setdefault(stem, []).append(("base map", pixels, wide, tall))
        log("%s: the armour is painted with the export's own sheet - %dx%d "
            "resampled to %dx%d for tool.exe, the atlas the export's corners "
            "read" % (object_data.name, width, height, wide, tall))
    return bound


def wear_the_export_face(object_data, pose, stem, out, textures):
    """Paint the face with the sheet the site's own export paints.

    The costume brings a face of its own, and the port binds the AVATAR's sheet
    over it - but the avatar file the port reads is not the picture the user
    compares against. Measured against the arms-down export's face sheet, the
    two are the same skin, brows, nose and mouth to within 1.4% of their texels,
    and the difference is the eyes: the export paints black almond eyes, the
    ported sheet brown irises with white. The head under the helmet is the
    export's, so its paint has to be the export's too - the eyes are the one
    thing a helmet does not cover.

    Called after bind_face_sheet, which is what writes the ported sheet and the
    one material the face wears; this replaces that picture and the entry the
    .tif writer takes, so the .blend and the HEK copy carry one face.
    """
    path = pose.get("path")
    if not path or not os.path.exists(path):
        return 0
    model = glb_model.read(path)
    source = next((mesh for mesh in model["meshes"]
                   if "face" in (mesh.get("material") or "").lower()
                   and mesh.get("image") is not None), None)
    if source is None:
        return 0
    image = model["images"][source["image"]]
    rgba, width, height = glb_model.decode_png(image["data"])
    wide = glb_model.bitmap_side(width)
    tall = glb_model.bitmap_side(height)
    pixels, wide, tall = glb_model.stretch_bitmap(rgba, width, height, wide, tall)
    picture = os.path.join(out, "%s face.png" % stem)
    with open(picture, "wb") as handle:
        handle.write(face_eyes.png_bytes(pixels, wide, tall))
    loaded = bpy.data.images.load(picture, check_existing=False)
    loaded.reload()
    try:
        loaded.pack()
    except RuntimeError:
        pass
    bound = 0
    for material in object_data.data.materials:
        if material is None or not material.use_nodes:
            continue
        if not (material.name or "").lower().endswith("face"):
            continue
        for node in material.node_tree.nodes:
            if node.type == "TEX_IMAGE":
                node.image = loaded
                bound += 1
                break
    if bound:
        entries = [each for each in textures.get(stem, []) if each[0] != "face"]
        entries.append(("face", pixels, wide, tall))
        textures[stem] = entries
        log("%s: %d face material(s) are painted with the export's own sheet "
            "(%dx%d) - the black eyes the site draws, not the ported avatar's "
            "brown irises" % (object_data.name, bound, width, height))
    return bound


def the_arms_turn_about_the_avatar_joints(armature, pose, scale, lift=0.0):
    """Put each arm bone's pivot on the joint the avatar's export holds.

    The plates stand where the avatar draws them, but the bones under them were
    Master Chief's, and two skeletons do not put a shoulder in the same place.
    Measured on the arms-down build against the export's own posed joints: hip
    0.00 and head 0.05 units apart, but spine 2.5, chest 3.9, neck 3.6 and the
    shoulder 4.4 - so every pauldron hung 4.4 units outboard of its own pivot
    and 5.5 units below it. Lifting that arm swings the pad out on a lever the
    reference does not have.

    What that cost, measured with tools/test_shoulder_gap.py's own camera and
    the same 80/60 pose: the build opened 17,226 clear pixels across the upper
    body and 12,818 in the two shoulder boxes, and the export itself opens 2,653
    and 0. Moving only these three joints onto the avatar's own arm (shoulder,
    elbow, hand) and re-rendering the same build gives 5,982 and 0 - the boxes
    the reference has, which is what a pad strapped to an arm must do.

    Only the pivot moves. Each bone keeps its own direction and roll, so Halo's
    animations still turn a limb about the axis they were authored about; what
    changes is the point they turn it around, which is the point the mesh was
    fitted to. Bones are held unconnected while their heads move, so moving a
    child does not drag its parent's tail with it.

    Returns [(bone, distance moved)] - a build with nothing to fit returns [].
    """
    joints = pose.get("joints") or {}
    if not joints or not scale:
        return []
    parts = (("upperarm", "UpperArm"), ("forearm", "LowerArm"),
             ("hand", "Hand"))
    moved = []
    previous = bpy.context.view_layer.objects.active
    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for side, sign in (("l", 1.0), ("r", -1.0)):
            for part, joint in parts:
                # One side's joints, mirrored, not each side's own: the export's
                # artist posed the two arms by hand, so its own joints stand
                # apart - measured, fitting each side to its own moved the left
                # elbow 4.64 units and the right 6.79. A suit made symmetric by
                # mirroring the plates cannot ride a skeleton that is not, so
                # the left side's joint is the one both arms turn about.
                spot = joints.get("Left" + joint)
                bone = armature.data.edit_bones.get("bip01 %s %s" % (side, part))
                if not spot or bone is None:
                    continue
                # The same map the plates take: (z, x, y) in metres to Halo
                # units, then the lift that stands the suit's soles on the
                # floor, so a joint and the plate that hangs on it move
                # together instead of a tenth of a unit apart.
                target = Vector((spot[2] * scale, sign * spot[0] * scale,
                                 spot[1] * scale + lift))
                span = bone.tail - bone.head
                away = (target - bone.head).length
                bone.use_connect = False
                bone.head = target
                bone.tail = target + span
                moved.append((bone.name, away))
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        bpy.context.view_layer.objects.active = previous
    bpy.context.view_layer.update()
    return moved


def sleeve_gap(object_data, when):
    """Log each sleeve's closest approach to the chest, in file units.

    The same distance tools/test_shoulder_clearance.py prints, measured here on
    the mesh in its own space so the number can be printed between two passes.
    A shoulder that opens is a distance that grows between one pass and the
    next, and printing it at each named pass is what names the pass instead of
    guessing at it.
    """
    names = {group.index: group.name for group in object_data.vertex_groups}

    def points(test):
        out = []
        for vertex in object_data.data.vertices:
            for entry in vertex.groups:
                if entry.weight > 0.5 and test(names.get(entry.group, "")):
                    out.append(vertex.co.copy())
                    break
        return out

    chest = points(lambda name: name.startswith("bip01 ")
                   and any(part in name
                           for part in ("spine", "spine1", "pelvis")))
    if not chest:
        log("SLEEVE %s: no chest vertices carry a chest bone" % when)
        return
    out = []
    for side in ("l", "r"):
        arm = points(lambda name, side=side: name.startswith("bip01 %s " % side)
                     and any(part in name
                             for part in ("upperarm", "forearm", "hand")))
        near = (min((one - two).length for one in arm for two in chest)
                if arm else None)
        out.append("%s %s" % (side, "none" if near is None else "%.3f" % near))
    log("SLEEVE %s: %s" % (when, ", ".join(out)))


def stand_in_halo_pose(object_data, armature, fit=1.0, limbs=False,
                       avatar=None, avatar_fit=None, reskin=True):
    """Stand a whole body in the pose Halo's own skeleton holds - HEK's bind.

    A Halo CE gbxmodel has no bind pose in it. ``tool.exe`` bakes every vertex
    into the frame of the node it rides, using the .jms's own node block, and
    the engine then draws it with whatever pose its animation graph gives that
    node. So the mesh and the node block have to be the same pose, and only one
    of the two is free: Halo's 19-node block is the one the retail graph drives
    and the one this rig ships, with its arms hanging 79 degrees down from the
    avatar's T-pose. The mesh is what has to move, and this is the pass that
    moves it. Left as authored the suit is a T-pose bound to arms-down bones:
    in game the arms stay out at the sides and the boots sit under the origin,
    which is the biped standing in the ground with its arms out.

    Every vertex is carried by the weights it rides - the same blend the game
    will use on it - so a plate that the weighting splits between the collar and
    the arm bends with both instead of being flung by one. Those weights are
    averaged over each shell's own edges first: a cliff between two vertices of
    one plate, one at 0.85 collar and its neighbour at 0.85 arm, is what smears
    a pad across two bones, and smoothing inside a shell removes the cliff
    without mixing one plate's weights into another's.

    Each bone's transform is a turn about the item's own joint, from the item's
    segment to the bone's: limb lengths, girth and proportions stay the
    avatar's, and nothing is stretched along a bone unless ``limbs`` asks for
    it. The head's own turn is the identity, so the helmet, the face and the
    neck keep exactly the place the file drew them in.

    ``avatar`` and ``avatar_fit`` are the ported avatar's own vertices and the
    factor that part was scaled by: the item is scaled by ``fit`` and the avatar
    by the factor that makes it exactly Halo's height, so each part has its own
    joint table in its own space and gets its own plan. Without that the avatar
    would be turned about joints at the item's scale and land off its own body.

    Returns a report dict, or None when the rig is not the biped this table is
    written for.
    """
    mesh = object_data.data
    points = [tuple(vertex.co) for vertex in mesh.vertices]
    if not points:
        return None
    avatar = set(avatar or ())
    item_points = [point for index, point in enumerate(points) if index not in avatar]
    plan = body_fit_plan(armature, fit, item_points)
    if not plan:
        return None
    plans = {fit: {entry["bone"]: entry for entry in plan}}
    if avatar and avatar_fit and abs(avatar_fit - fit) > 1e-9:
        theirs = body_fit_plan(armature, avatar_fit,
                               [points[index] for index in sorted(avatar)])
        if theirs:
            plans[avatar_fit] = {entry["bone"]: entry for entry in theirs}
    by_bone = plans[fit]
    # Which points the item's OWN skeleton stands on a leg, measured here while
    # it is still in the T-pose its rig authored - hand out at the side, thigh
    # under the trouser, no ambiguity to resolve. Once the mesh is stood in
    # Halo's pose the hand hangs beside the hip, and no distance in that pose can
    # tell a glove from the outer trouser again: this set is what tells them
    # apart later, when the re-skin hands the whole leg to the hand.
    leg_joints = set(NXE_LEG_JOINTS)
    own_legs = set()
    nearest_joint = []
    for index, point in enumerate(points):
        where = (plans.get(avatar_fit)
                 if index in avatar and avatar_fit in plans else None)
        entries = (where or by_bone).values()
        nearest = min(entries, key=lambda entry: fit_length(
            fit_between(entry["source"], point)))
        nearest_joint.append(int(nearest["joint"]))
        if nearest["joint"] in leg_joints:
            own_legs.add(index)
    object_data["nearest_joint"] = nearest_joint
    # One bone per vertex - the same rides the shipped weights will carry, so the
    # pose this pass bakes is exactly the pose the game will stand the model in.
    # Turning a plate whole means no edge inside it changes length: the mesh does
    # not change shape when the arms come down. Blending two bones here instead
    # (the old pass did, twice-smoothed) is what folded the elbows.
    # Fabric folds, but only where the skeleton has a joint to fold at: a blend
    # along the middle of a forearm would bend the mesh where no animation ever
    # expects it, and no weapon pose could look right.
    # Bind while the mesh still sits on its own joints: after the pose the
    # hand's joint stands 7.7 units from the forearm's tail, and measuring there
    # put 778 vertices on an upper arm they were not on.
    _rest_parent, _rest_kids = bone_tree(armature, list(by_bone))
    rest_spans = {}
    for name, entry in by_bone.items():
        head = tuple(entry["source"])
        kids = [child for child in (_rest_kids.get(name) or ()) if child in by_bone]
        if kids:
            near = min(kids, key=lambda child: fit_length(
                fit_between(tuple(by_bone[child]["source"]), head)))
            tail = tuple(by_bone[near]["source"])
        else:
            tail = (head[0], head[1], head[2] + 1.0)
        rest_spans[name] = (head, tail)
    if rest_spans and reskin:
        rebind(object_data, armature, joints=rest_spans)
    # Ownership, and the plates' bones, are read from the weights the item's own
    # joints just gave it. Read before that re-bind they were still the body
    # transfer's, which hands a hip point to Halo's hand: measured, the thigh
    # pouches then rode the hand and were turned seventy-nine degrees about the
    # shoulder - the plates standing out sideways at the hips in the render, and
    # the wrist pinched where the glove's plate took the forearm's turn.
    if reskin:
        arms_leave_the_body_alone(object_data, armature, "before the pose",
                                  legs_only=own_legs)
        the_chest_is_not_the_collar(object_data, points, rest_spans,
                                    "before the pose")
    # The arm carries the pads while the body is stood; the skinning pass at
    # the end puts them on the chest bone, where they ship, so both passes
    # have to agree or the pads end up half on the arm and half on the chest.
    the_seam_folds_at_the_shoulder(object_data, points, rest_spans,
                                  "before the pose")
    # The plate's flank is arm-weighted in the file, and the arm swings
    # seventy-nine degrees: measured in the box the plate occupies, 99 of its
    # points ride an upper arm and 28 a collar bone. Carried by the arm they
    # flare the plate outward and bring it up over the shoulder, which is the
    # chest blowing up and the pads disappearing behind it. The chest is one
    # piece of armour, so the box the plate occupies is taken onto the chest
    # bone whole. The pads are re-hung on the arm first and are skipped here, so
    # they keep travelling with it.
    pads_are_carried_by_the_arm(object_data, points, rest_spans, "before the pose")
    held = the_chest_plate_is_one_piece(object_data, rest_spans)
    if held:
        log("    %d point(s) of the chest plate, the straps and the "
            "armpit ride the chest bone" % held)
    rides = single_bone_rides(object_data, armature)
    weights = band_weights(object_data, armature)

    def turned_point(entry, point):
        """One bone's turn of one point, about the item's own joint."""
        if limbs:
            # The joint itself also goes onto the bone, and the limb is
            # lengthened along it: the hand at Halo's fingertips, paid for in
            # limb length. Not shipped; --fit-limbs asks for it.
            anchor = tuple(entry["target"])
            offset = fit_between(entry["source"], point)
            axis = entry.get("axis")
            if axis is not None:
                axial = entry.get("axial") or 1.0
                axial = max(FIT_STRETCH_MIN, min(FIT_STRETCH_MAX, axial))
                along = sum(offset[step] * axis[step] for step in range(3))
                offset = tuple(offset[step] + axis[step] * along * (axial - 1.0)
                               for step in range(3))
        else:
            # Turned about the item's own joint, which stays where the avatar
            # put it: that is what leaves every limb its own length. A joint
            # that inherited its parent's turn turns about the parent's joint
            # instead, so the limb is one rigid piece and no seam jumps.
            anchor = tuple(entry.get("pivot") or entry["source"])
            offset = fit_between(anchor, point)
        turned = fit_turned(entry["turn"], offset)
        return tuple(anchor[step] + turned[step] for step in range(3))

    # Fabric keeps a blend, and a blend needs no cliff in it: two neighbouring
    # vertices of one sleeve at 0.85 collar and 0.85 arm turn completely
    # differently, and the edge between them tears. Averaging the blend over
    # each vertex's neighbours first removes the cliff before the turn is taken.
    # Plates are not in this map at all - they are rigid, so there is nothing to
    # smooth and no way to smear one plate's weights into another's.
    fabric = {}
    for index, share in weights.items():
        if rides.get(index) != "":
            continue
        kept = {name: weight for name, weight in share.items()
                if name in by_bone and weight > 0.0}
        total = sum(kept.values())
        if total > 0.0:
            fabric[index] = {name: weight / total
                             for name, weight in kept.items()}
    neighbours = [[] for _ in points]
    for edge in mesh.edges:
        first, second = edge.vertices
        neighbours[first].append(second)
        neighbours[second].append(first)
    for _ in range(FABRIC_SMOOTHING):
        smoothed = {}
        for index, share in fabric.items():
            mixed = dict(share)
            for other in neighbours[index]:
                if other in fabric:
                    for name, weight in fabric[other].items():
                        mixed[name] = mixed.get(name, 0.0) + weight
            total = sum(mixed.values()) or 1.0
            smoothed[index] = {name: weight / total
                               for name, weight in mixed.items()}
        fabric = smoothed

    # ---- forward kinematics ------------------------------------------------
    # Each bone's turn is absolute: it takes this item's rest direction to
    # Halo's. Applying that about each bone's own pivot, one bone at a time,
    # separates the chain - measured on this armour, the hand's head landed 7.7
    # units from the forearm's tail, so a wrist vertex turned about a point out
    # in the air and the sleeve was drawn as a blade. Each bone now takes only
    # the part of its turn its parent has not already done, about the joint that
    # joins them, so the hand is carried by the forearm and the chain holds.
    kin = {}
    _kin_parent, _kin_kids = bone_tree(armature, list(by_bone))

    def _solve(name):
        if name in kin:
            return kin[name]
        entry = by_bone[name]
        turn = entry["turn"]
        up = _kin_parent.get(name)
        if up in by_bone:
            parent_turn, parent_shift = _solve(up)
            joint = [sum(parent_turn[i][k] * entry["source"][k] for k in range(3))
                     + parent_shift[i] for i in range(3)]
            rel = [[sum(turn[i][k] * parent_turn[j][k] for k in range(3))
                    for j in range(3)] for i in range(3)]
            here = [sum(rel[i][k] * parent_shift[k] for k in range(3)) + joint[i]
                    - sum(rel[i][k] * joint[k] for k in range(3)) for i in range(3)]
            kin[name] = (turn, here)
            return kin[name]
        pivot = entry.get("pivot") or entry["source"]
        shift = [pivot[i] - sum(turn[i][k] * pivot[k] for k in range(3))
                 for i in range(3)]
        kin[name] = (turn, shift)
        return kin[name]

    for _name in by_bone:
        _solve(_name)

    def _span_gap(point, span):
        head, tail = Vector(span[0]), Vector(span[1])
        axis = tail - head
        length = axis.length_squared
        if length < 1e-12:
            return (Vector(point) - head).length
        along = (Vector(point) - head).dot(axis) / length
        along = max(0.0, min(1.0, along))
        return (Vector(point) - (head + axis * along)).length

    # The sleeves are thin ribbons lying against the torso, so by distance a
    # good part of each one is nearer the chest or the clavicle than the arm and
    # stayed behind when the arm came down - that is the x0.43 on the arm
    # control, and the blend across a 77 degree gap that stretched 2750 edges.
    # A sleeve is arm geometry: if the arm's own joint is nearer a point than
    # any torso joint, the point rides that arm bone whole.
    _arm_bones = [name for name in rest_spans
                  if any(word in name for word in ("upperarm", "forearm", "hand"))]
    # The legs are support too: a trouser point is nearer this arm's joint than
    # any torso joint in the hung pose, so without them the suit's legs were
    # handed to the arm here and the shoulder flung them out.
    _torso_bones = [name for name in rest_spans
                    if any(word in name for word in ("spine", "pelvis",
                                                     "clavicle", "neck", "head",
                                                     "thigh", "calf", "foot"))]
    _onto_arm = 0

    def placed_by(name, point):
        turn, shift = kin[name]
        return tuple(sum(turn[step][k] * point[k] for k in range(3)) + shift[step]
                     for step in range(3))


    placed = []
    plate_verts = 0
    for index, point in enumerate(points):
        where = (plans.get(avatar_fit) or by_bone) if index in avatar else by_bone
        bone = rides.get(index)
        if not bone:
            carry = {name: weight
                     for name, weight in (fabric.get(index) or {}).items()
                     if name in kin}
            if carry and _arm_bones and _torso_bones:
                arm = min(_arm_bones, key=lambda name: _span_gap(point, rest_spans[name]))
                torso = min(_torso_bones, key=lambda name: _span_gap(point, rest_spans[name]))
                if (_span_gap(point, rest_spans[arm])
                        < _span_gap(point, rest_spans[torso]) and arm in kin):
                    placed.append(placed_by(arm, point))
                    _onto_arm += 1
                    continue
            if carry:
                # Halo writes two nodes per vertex, and the two strongest are
                # the two the game will use: the pose is baked from those two.
                #
                # The two *positions* are not averaged. That is what crushed
                # the collar and flung the chest's vent plates off the chest:
                # a point weighted three parts spine1 and two parts clavicle had
                # its two turned positions averaged, which is a spot no bone
                # holds, and its neighbour weighted differently averaged to a
                # different one - an edge inside spine1 measured x8.11 its own
                # length, with the whole upper chest sheared behind it. Each
                # point rides its own strongest bone whole instead, so it turns
                # rigidly about one real joint and no surface changes shape.
                # That fixed the chest and collar and then tore the shoulder:
                # snapping each point outright left the two sides of the
                # seventy-nine degree seam on different bones, and the edges
                # across it stretched to x15 as flat sheets.
                # So the seam takes one real *rotation* - the two bones' turns
                # averaged through their quaternions - about one real anchor,
                # the two joints averaged. Rotating a point rigidly keeps every
                # distance in it, and two points weighted almost the same get
                # almost the same rotation, so the band folds rather than tears
                # and nothing is sheared into a sheet.
                source_anchor = [0.0, 0.0, 0.0]
                posed_anchor = [0.0, 0.0, 0.0]
                for name, weight in carry.items():
                    part = weight / total
                    joint = by_bone[name]["source"]
                    spot = placed_by(name, joint)
                    for step in range(3):
                        source_anchor[step] += part * joint[step]
                        posed_anchor[step] += part * spot[step]
                turn = fit_average_turn([(kin[name][0], weight / total)
                                         for name, weight in carry.items()])
                turned = fit_turned(turn,
                                    fit_between(tuple(source_anchor), point))
                placed.append(tuple(posed_anchor[step] + turned[step]
                                    for step in range(3)))
                continue
        if bone:
            # A plate: one bone, one rigid turn. Every edge inside it keeps its
            # length exactly - the plate cannot bend, tear or shear.
            entry = where.get(bone)
            if bone in kin:
                placed.append(placed_by(bone, point))
            else:
                placed.append(turned_point(entry, point) if entry else point)
            plate_verts += 1
            continue
        # Fabric: it folds, so it keeps its blend - the one place two bones
        # meet on a vertex, and the only place a joint can bend. Only bones
        # whose own joint is near the vertex are blended, though: a chest point
        # carrying a tenth of the hand would be swung about the wrist's joint
        # and tear the chest in half. The nearest bone is always kept, so a
        # vertex on the surface of a limb still follows that limb.
        # Which bones carry it is the skinning's answer, not a distance guess:
        # keeping only the bones whose joint happens to be nearest threw away
        # the upper arm on a shoulder vertex whose forearm joint was nearer, and
        # the edge to its neighbour tore nine times its length. Only weights too
        # small to matter are dropped.
        share = {name: weight for name, weight in (fabric.get(index) or {}).items()
                 if name in where and weight >= 0.02}
        total = sum(share.values())
        if total <= 0.0:
            # Every bone this vertex was skinned to is outside the pose's plan.
            # Leaving it where it is would leave it in the T-pose while the
            # surface beside it comes down - a tear many times its own length -
            # so the nearest joint in the plan carries it, rigidly.
            near = min(where.values(),
                       key=lambda entry: fit_length(
                           fit_between(entry["source"], point))) if where else None
            placed.append(turned_point(near, point) if near else point)
            continue
        strong, weight = max(share.items(), key=lambda pair: pair[1])
        if weight / total >= FABRIC_SNAP:
            # Nearly all of this vertex is one bone's: it turns with that bone
            # about that bone's pivot, which is a movement the surface beside
            # the plates actually has.
            share = {strong: 1.0}
            total = 1.0
        # Blending the blended *positions* is what crushed the shoulder: two
        # turns 79 degrees apart average into a point pulled off the surface, and
        # a band of them tears x13. The turns are averaged instead - one real
        # rotation, taken about one anchor - so the vertex still moves rigidly
        # and its neighbours move almost the same way. The band then folds
        # instead of tearing, and every plate around it keeps its exact shape.
        # A blended vertex has to turn about the pivot of the turn it is given.
        # A forearm that inherited the upper arm's turn turns about the
        # shoulder, so a sleeve vertex weighted half to the forearm and half to
        # the upper arm must turn about the shoulder too - otherwise it is the
        # same angle about a point half way down the upper arm, which is a
        # different movement, and the sleeve steps away from the plates that
        # ride the arm at the seam between them.
        anchor = [0.0, 0.0, 0.0]
        for name, weight in share.items():
            source = where[name].get("pivot") or where[name]["source"]
            for step in range(3):
                anchor[step] += (weight / total) * source[step]
        turn = fit_average_turn([(where[name]["turn"], weight / total)
                                 for name, weight in share.items()])
        turned = fit_turned(turn, fit_between(tuple(anchor), point))
        placed.append(tuple(anchor[step] + turned[step] for step in range(3)))
    worst = 1.0
    worst_plate = 1.0
    worst_long = 1.0
    worst_same = 1.0
    plate_edges = 0
    for edge in mesh.edges:
        first, second = edge.vertices
        was = fit_length(fit_between(points[first], points[second]))
        if was <= 1e-6:
            continue
        now = fit_length(fit_between(placed[first], placed[second]))
        if now <= 1e-6:
            continue
        ratio = max(now / was, was / now)
        worst = max(worst, ratio)
        # A sliver of a triangle can read x26 on a change no eye could see, so
        # the number that matters is the one over a centimetre of edge.
        if was >= 0.01:
            worst_long = max(worst_long, ratio)
            # Two parts of this model were scaled by different factors - the
            # avatar to the biped's height, the item by the factor it was
            # authored for - so an edge crossing between them carries that
            # difference however well it is posed. Measuring inside one part
            # separates the pose's own tearing from that seam.
            if (first in avatar) == (second in avatar):
                worst_same = max(worst_same, ratio)

        # An edge with both ends on the same plate rides one bone at both ends,
        # so its length cannot change. Measuring it separately is the proof: this
        # number must be 1.00 to two decimals, and it is the shape guarantee.
        if rides.get(first) and rides.get(first) == rides.get(second):
            plate_edges += 1
            worst_plate = max(worst_plate, ratio)
    # Does the arm come down as one piece? The arm is one rigid turn about the
    # shoulder, so every vertex on it - plate or fabric - must land where that
    # turn puts it. This measures each one against that single answer and names
    # the worst, so a kink becomes a number about a named bone instead of a look.
    for side in ("l", "r"):
        root = by_bone.get("bip01 %s upperarm" % side)
        if root is None:
            continue
        chain = set(["bip01 %s %s" % (side, part)
                     for part in ("upperarm", "forearm", "hand")])
        pivot = Vector(root.get("pivot") or root["source"])
        turn = root["turn"]
        far = {}
        count = {}
        far_plate = {}
        loose = [0.0, None, None, None, None]
        mesh_v = object_data.data.vertices
        group_names = {group.index: group.name
                       for group in object_data.vertex_groups}
        for index, point in enumerate(points):
            mine = rides.get(index)
            if mine:
                if mine not in chain:
                    continue
            else:
                share = weights.get(index) or {}
                if not share or set(share) - chain:
                    continue
                mine, weight = max(share.items(), key=lambda pair: pair[1])
                if weight < 0.9:
                    continue
            offset = fit_between(tuple(pivot), point)
            want = Vector(tuple(pivot)) + Vector(fit_turned(turn, offset))
            away = (Vector(placed[index]) - want).length
            far[mine] = max(far.get(mine, 0.0), away)
            count[mine] = count.get(mine, 0) + 1
            if rides.get(index):
                far_plate[mine] = max(far_plate.get(mine, 0.0), away)
                if away > loose[0]:
                    loose[:] = [away, index, mine,
                                dict((group_names[entry.group], entry.weight)
                                     for entry in mesh_v[index].groups
                                     if entry.group in group_names),
                                tuple(point)]
        if loose[1] is not None and loose[0] > 0.05:
            log("%s: arm %s, the loosest plate point sits %.2f from the arm's "
                "turn, on %s at %s, weights %s"
                % (object_data.name, side, loose[0], loose[2],
                   ", ".join("%.2f" % value for value in loose[4]),
                   ", ".join("%s %.2f" % pair for pair in sorted(loose[3].items()))))
        if far_plate and max(far_plate.values()) > 0.05:
            log("%s: arm %s plates off the arm's rigid turn - %s"
                % (object_data.name, side,
                   ", ".join("%s %.1f" % (name.replace("bip01 %s " % side, ""),
                                         far_plate[name])
                             for name in sorted(far_plate))))
        if far:
            log("%s: arm %s, how far the armour sits from the arm's own rigid "
                "turn about the shoulder - %s"
                % (object_data.name, side,
                   ", ".join("%s %.1f over %d"
                             % (name.replace("bip01 %s " % side, "").replace(
                                 "bip01 ", ""), far[name], count[name])
                             for name in sorted(far))))

    # Is every joint inside the mesh? Bone *lengths* are Blender's business - a
    # Halo model stores where a node is, never how long its bone is, so a long
    # foot bone drawn below a boot moves nothing in game. What does matter is
    # where the joints are: a weapon hangs off the hand node, the boot stands on
    # the foot node, and a joint outside its own armour is a part that will be
    # placed from the wrong place. So each joint is measured to the nearest
    # surface of the mesh that rides it.
    matrix = armature.matrix_world
    world = object_data.matrix_world
    skin = [world @ Vector(point) for point in placed]
    joints = []
    for side in ("l", "r"):
        for part in ("upperarm", "forearm", "hand",
                     "thigh", "calf", "foot"):
            name = "bip01 %s %s" % (side, part)
            bone = armature.data.bones.get(name)
            if bone is None:
                continue
            joint = matrix @ bone.head_local
            nearest = min((point - joint).length for point in skin) if skin else 0.0
            joints.append((name, nearest))
    for name, nearest in joints:
        if nearest > 6.0:
            log("%s: %s has no surface within %.1f units - that joint is outside "
                "the mesh" % (object_data.name, name, nearest))
    if joints:
        log("%s: every joint has mesh around it - %s"
            % (object_data.name,
               ", ".join("%s %.1f" % (name.replace("bip01 ", ""), nearest)
                         for name, nearest in joints)))

    # A plate the pose left behind shows up as a gap that was not there: two
    # plates that touched now do not. That is measured from the model's own
    # geometry, not supposed, and it is the one number that says whether a pad
    # came down with the arm it belongs to.
    shells = []
    for piece in shell_faces(mesh):
        indexes = set()
        for polygon in piece:
            indexes.update(polygon.vertices)
        if not indexes:
            continue
        before = Vector((0.0, 0.0, 0.0))
        after = Vector((0.0, 0.0, 0.0))
        for index in indexes:
            before += Vector(points[index])
            after += Vector(placed[index])
        shells.append((before / len(indexes), after / len(indexes)))
    worst_was = worst_now = None
    if len(shells) > 1:
        tree = kdtree.KDTree(len(shells))
        for number, (before, _after) in enumerate(shells):
            tree.insert(before, number)
        tree.balance()
        touching = set()
        for number, (before, _after) in enumerate(shells):
            _co, near, _gap = tree.find(before)
            if near != number:
                touching.add((min(number, near), max(number, near)))
        for one, two in touching:
            was = (shells[one][0] - shells[two][0]).length
            now = (shells[one][1] - shells[two][1]).length
            if was > PLATE_TOUCH:
                continue
            if worst_now is None or now - was > worst_now - worst_was:
                worst_was, worst_now = was, now
    if worst_now is not None and worst_now - worst_was > 0.5:
        log("%s: a gap opened between two plates that touched - %.2f units "
            "became %.2f. One of them did not move with the other."
            % (object_data.name, worst_was, worst_now))
    if worst_now is not None:
        log("%s: worst gap between two touching plates: %.2f units before, "
            "%.2f after" % (object_data.name, worst_was, worst_now))

    span_before = max(abs(point[1]) for point in points)
    span_after = max(abs(point[1]) for point in placed)
    for vertex, point in zip(mesh.vertices, placed):
        vertex.co = point
    mesh.update()
    # The soles belong on the floor before this returns: the pose turns the feet
    # with their segment, and a boot that stood on z = 0 in the avatar's pose can
    # end under it once it is stood in Halo's. The model is placed by its origin,
    # so a mesh below that origin is drawn in the ground.
    lowest = min(point[2] for point in placed)
    shift = 0.0
    if abs(lowest) > 0.01:
        for vertex in object_data.data.vertices:
            vertex.co.z -= lowest
        object_data.data.update()
        placed = [(x, y, z - lowest) for x, y, z in placed]
        log("soles lifted %.2f units onto the floor after the pose" % -lowest)
        shift = -lowest
        lowest = 0.0
    tallest = max(point[2] for point in placed)
    # Where this item's own joints run after the turn, bone by bone, in world
    # space - the answer to "which bone does this plate hang from?". It has to
    # come from this body's joints: Halo's hand bone hangs beside the hip and
    # its elbow sits another distance down the arm, so a plate compared to those
    # segments is compared to a body it is not on. The joints move with the mesh
    # (each carried by its own bone's turn, then by the lift onto the floor), so
    # a pauldron measures against the shoulder it is strapped to and a gauntlet
    # against the forearm it covers.
    posture = {}
    world_matrix = object_data.matrix_world
    _up, kids_of = bone_tree(armature, list(by_bone))
    for name, entry in by_bone.items():
        head = Vector(turned_point(entry, tuple(entry["source"])))
        head.z += shift
        halo = armature.data.bones.get(name)
        tail = None
        kids = [child for child in (kids_of.get(name) or ()) if child in by_bone]
        if kids and halo is not None:
            want = Vector(halo.tail_local)

            def ends_in(child, want=want):
                other = armature.data.bones.get(child)
                return (Vector(other.head_local) - want).length if other else 1e9

            best = min(kids, key=ends_in)
            tail = Vector(turned_point(entry, tuple(by_bone[best]["source"])))
            tail.z += shift
        if tail is None or (tail - head).length < 1e-6:
            span = (Vector((0.0, 0.0, 1.0)) if halo is None else
                    (armature.matrix_world @ halo.tail_local)
                    - (armature.matrix_world @ halo.head_local))
            tail = head + span
        posture[name] = (tuple(world_matrix @ head), tuple(world_matrix @ tail))
    line = ("%d joints, %d plate vertex(es) on one bone each, worst plate edge "
            "x%.2f over %d edge(s), worst edge within one part over 1 cm x%.2f "
            "(anywhere x%.2f), arms in from %.1f to %.1f on y, %.2f m tall, "
            "soles at %.2f"
            % (len(plan), plate_verts, worst_plate, plate_edges, worst_same,
               worst_long, span_before, span_after,
               tallest / HALO_UNITS_PER_METRE, lowest))
    log("stood %s in Halo's rest pose: %s" % (object_data.name, line))
    sleeve_gap(object_data, "end of the stand")
    return {"worst": worst, "worst_plate": worst_plate,
            "height": tallest / HALO_UNITS_PER_METRE,
            "arms_before": span_before, "arms_after": span_after,
            "joints": posture, "legs": own_legs,
            "lines": ["biped pose : " + line]}


def retarget_body(object_data, armature, fit=1.0):
    """Fit a whole body's mesh onto the biped, joint by joint.

    A garment is placed by its own edge and grown by one uniform factor, which
    is right for a hat or a tee: it is worn on a body and only has to reach the
    same part of it. A body is different. The armour has the avatar's skeleton
    inside it, and every joint of that skeleton has to end up on the matching
    bone, or the bones animate something the armour is not.

    Returns a report dict, or None when the rig is not the biped this table is
    written for.
    """
    mesh = object_data.data
    points = [tuple(vertex.co) for vertex in mesh.vertices]
    if not points:
        return None
    plan = body_fit_plan(armature, fit, points)
    if not plan:
        return None
    edges = [tuple(edge.vertices) for edge in mesh.edges]
    placed, scale, worst = fit_body_points(points, edges, plan)
    for vertex, point in zip(mesh.vertices, placed):
        vertex.co = point
    mesh.update()
    tallest = max(point[2] for point in placed)
    line = ("%d joints carried onto their bones, x%.3f, %.2f m tall, "
            "worst edge x%.2f" % (len(plan), scale,
                                  tallest / HALO_UNITS_PER_METRE, worst))
    log("fitted %s to the biped's bones: %s" % (object_data.name, line))
    return {"scale": scale, "height": tallest / HALO_UNITS_PER_METRE,
            "worst": worst, "joints": len(plan), "lines": ["biped fit : " + line]}



def rig_audit(object_data, armature):
    """Check that every vertex rides a bone, and say so in the report.

    A model that ships with a vertex no bone claims is unrigged in Halo however
    good it looks in Blender: tool.exe writes the weights it is given, and a
    vertex with none collapses to the model's origin the moment the biped moves.
    The check is cheap, so every item gets it, and it is written where the user
    can read it rather than left to be discovered in game.
    """
    bones = {bone.name for bone in armature.data.bones} if armature else set()
    groups = {group.index: group.name for group in object_data.vertex_groups}
    total = len(object_data.data.vertices)
    loose = 0
    weakest = 1.0
    heaviest = 0.0
    over = 0
    on_bone = set()
    for vertex in object_data.data.vertices:
        ride = 0.0
        for entry in vertex.groups:
            name = groups.get(entry.group)
            if name in bones and entry.weight > 0.0:
                ride += entry.weight
                on_bone.add(name)
        if ride <= 0.0001:
            loose += 1
        weakest = min(weakest, ride)
        heaviest = max(heaviest, ride)
        if ride > 1.002:
            over += 1
    line = ("%d vertices on %d bone(s), %d unweighted, lightest weight sum "
            "%.3f, heaviest %.3f" % (total, len(on_bone), loose,
                                     weakest if total else 0.0,
                                     heaviest if total else 0.0))
    if loose:
        log("rig: %s - %d of %d vertices ride no bone, so the model would be "
            "unrigged in Halo" % (object_data.name, loose, total))
    else:
        log("rig: %s - %s" % (object_data.name, line))
    if over:
        log("rig: %s - %d of %d vertices carry weights that sum to more than "
            "one, heaviest %.3f: a point weighted past its bone is drawn past "
            "its bone's own turn in Blender and is a fin off the shoulder"
            % (object_data.name, over, total, heaviest))
    return line


def audit_reach(object_data, armature, joints):
    """Count vertices riding a bone they have not reached *when another fits*.

    Sitting behind a bone's head is not a fault by itself - a pauldron wraps
    above the shoulder joint and rides the upper arm, which is exactly right.
    The fault is riding a bone whose head the vertex is behind *while another
    bone's segment fits it better*: that is the shoulder padding on the forearm
    (turned about the elbow eleven units away, landing beside the shoulder as a
    flat fin) and the lower-arm shell on the hand (turned about the wrist, the
    mangled forearm) - the vertex is flung by a bone it is not on. The binding
    must leave none of those, so the count is written into the report.
    """
    if not joints:
        return None
    world = object_data.matrix_world
    groups = {group.index: group.name for group in object_data.vertex_groups}
    spans = {}
    for name, span in joints.items():
        spans[name] = (Vector(span[0]), Vector(span[1]))
    counts = {}
    for vertex in object_data.data.vertices:
        point = world @ vertex.co
        for entry in vertex.groups:
            if entry.weight <= 0.001:
                continue
            name = groups.get(entry.group)
            span = spans.get(name)
            if span is None:
                continue
            head, tail = span
            axis = tail - head
            if axis.length_squared < 1e-12:
                continue
            mine = point_segment_distance(point, head, tail)
            if (point - head).dot(axis) >= -0.05 * axis.length_squared:
                continue
            better = [other for other, (a, b) in spans.items()
                      if other != name
                      and point_segment_distance(point, a, b) < mine - 0.5]
            if not better:
                continue
            short = name.replace("bip01 ", "")
            counts[short] = counts.get(short, 0) + 1
    if counts:
        line = ("%d vertex/vertices ride a bone whose head they are behind: %s "
                "- each of those is flung by that bone instead of carried by it"
                % (sum(counts.values()),
                   ", ".join("%s %d" % pair for pair in sorted(counts.items()))))
        log("%s: %s" % (object_data.name, line))
    else:
        line = ("every vertex rides a bone it has reached - none is behind its "
                "own bone's head")
        log("%s: %s" % (object_data.name, line))
    return line


def hold_the_reach(object_data, armature, joints):
    """Give every vertex to the bone whose *segment* it sits on, not a far one.

    ``audit_reach`` counts the vertices that ride a bone whose head they are
    behind while another bone fits them better - the shoulder padding turned
    about the elbow, the bracer turned about the wrist, a glove turned about a
    joint it does not reach. Each of those is a piece of armour flung by a bone
    it is not on, and it is what a fin off the shoulder and a sleeve drawn as
    stretched bands are made of. This pass moves them, and it moves them a
    whole **shell** at a time: a plate that keeps its one bone keeps its shape,
    so splitting it across two bones to fix half of it would trade a fin for a
    torn plate. Only a shell that cannot agree on a bone is moved point by
    point.

    Returns how many vertices moved. Call it until it returns 0.
    """
    if not joints:
        return 0
    world = object_data.matrix_world
    mesh = object_data.data
    groups = {group.index: group.name for group in object_data.vertex_groups}
    by_name = {group.name: group for group in object_data.vertex_groups}
    spans = {}
    for name, span in joints.items():
        spans[name] = (Vector(span[0]), Vector(span[1]))

    def target(point, name):
        """The bone that fits this point better than ``name``, or None."""
        span = spans.get(name)
        if span is None:
            return None
        head, tail = span
        axis = tail - head
        if axis.length_squared < 1e-12:
            return None
        if (point - head).dot(axis) >= -0.05 * axis.length_squared:
            return None        # it has reached this bone; nothing to fix
        mine = point_segment_distance(point, head, tail)
        best = mine - 0.5
        better = None
        for other, (first, second) in spans.items():
            if other == name:
                continue
            gap = point_segment_distance(point, first, second)
            if gap < best:
                best = gap
                better = other
        return better

    # What each vertex rides, and where it says it should ride instead.
    riding = {}
    wants = {}
    for vertex in mesh.vertices:
        point = world @ vertex.co
        held = sorted(((entry.weight, groups.get(entry.group))
                       for entry in vertex.groups if entry.weight > 0.001),
                      reverse=True)
        if not held:
            continue
        riding[vertex.index] = held[0][1]
        better = target(point, held[0][1])
        if better is not None and better in by_name:
            wants[vertex.index] = better

    # Shells, so a plate moves as one piece.
    neighbours = [[] for _ in mesh.vertices]
    for edge in mesh.edges:
        first, second = edge.vertices
        neighbours[first].append(second)
        neighbours[second].append(first)
    seen = set()
    moves = {}
    for start in range(len(mesh.vertices)):
        if start in seen:
            continue
        shell = []
        queue = [start]
        seen.add(start)
        while queue:
            index = queue.pop()
            shell.append(index)
            for other in neighbours[index]:
                if other not in seen:
                    seen.add(other)
                    queue.append(other)
        asked = [wants[index] for index in shell if index in wants]
        if not asked:
            continue
        # Only a shell that mostly agrees moves whole: a pauldron belongs on
        # one bone, and the plate that rides it must keep that shape.
        if len(asked) * 2 >= len(shell):
            tally = {}
            for name in asked:
                tally[name] = tally.get(name, 0) + 1
            winner = max(tally.items(), key=lambda pair: pair[1])[0]
            if tally[winner] * 2 >= len(asked):
                for index in shell:
                    moves[index] = winner
                continue
        for index in shell:
            if index in wants:
                moves[index] = wants[index]

    moved = 0
    for index, name in moves.items():
        old = riding.get(index)
        if old is None or old == name:
            continue
        group = by_name.get(old)
        if group is not None:
            group.remove([index])
        if name not in by_name:
            by_name[name] = object_data.vertex_groups.new(name=name)
        by_name[name].add([index], 1.0, "REPLACE")
        moved += 1
    return moved


def rebind(object_data, armature, rigid=False, joints=None):
    """Skin again from scratch, so a re-fitted mesh does not keep old weights."""
    for group in list(object_data.vertex_groups):
        object_data.vertex_groups.remove(group)
    for modifier in list(object_data.modifiers):
        if modifier.type == "ARMATURE":
            object_data.modifiers.remove(modifier)
    return skin(object_data, armature, rigid=rigid, joints=joints)


# ------------------------------------------------------------------- skinning

def bone_segments(armature):
    """Deform bone name -> (head, tail) in world space.

    head_local is armature space, and an armature can sit under a transform - the
    NXE skeleton is built y-up while the imported item is displayed z-up, so the
    two only line up once the armature's own matrix is applied. Comparing world
    points to armature-space bones silently bound every NXE item to the joints
    nearest the floor.
    """
    matrix = armature.matrix_world
    segments = {}
    for bone in armature.data.bones:
        if bone.name in DEFORM_BONES:
            segments[bone.name] = (matrix @ bone.head_local,
                                   matrix @ bone.tail_local)
    if not segments:  # a differently named skeleton: use every bone
        for bone in armature.data.bones:
            segments[bone.name] = (matrix @ bone.head_local,
                                   matrix @ bone.tail_local)
    return segments


FP_BONES = {
    "bip01 l hand": "frame l wriste",
    "bip01 r hand": "frame r wriste",
    "bip01 l forearm": "frame l forearm",
    "bip01 r forearm": "frame r forearm",
    "bip01 l upperarm": "frame l upperarm",
    "bip01 r upperarm": "frame r upperarm",
}


def hand_bone(binding):
    """The biped bone an item rides, if the first-person arms carry it too.

    Halo's body and hands are separate models: the biped ends at a hand bone with
    no fingers, and the fingers exist only on the first-person arms. A ring on a
    finger therefore has to be bound to the arms, or it has nothing to ride.
    """
    for name in FP_BONES:
        if binding == name or binding.startswith(name + " "):
            return name
    return None


def hand_item(prop, binding):
    """The biped bone a hand item rides, or None when it is not a hand item.

    Only a prop rides one bone. Deciding this from the binding line alone takes
    any garment whose top-weighted bone happens to be an arm - a tee's shoulders
    are on the upper arms - and puts the whole shirt on the first-person hand,
    rigid, as if it were a ring.
    """
    if not prop:
        return None
    return hand_bone(binding or "")


def place_on_arms(item, biped, arms, bone_name):
    """Move the item into the arms' space, onto the same joint.

    The arms are their own model with their own rest pose - a straight chain
    along x at the shoulder's height - while the biped's arm hangs down its side.
    The item crosses over on the one transform that maps the biped bone's frame
    onto the arms' matching bone, so it keeps its place on the hand and its
    orientation relative to it.
    """
    target = FP_BONES[bone_name]
    source = biped.matrix_world @ biped.data.bones[bone_name].matrix_local
    destination = arms.matrix_world @ arms.data.bones[target].matrix_local
    transform = destination @ source.inverted()
    for vertex in item.data.vertices:
        vertex.co = transform @ vertex.co
    item.data.update()
    log("moved %s to %s of the first-person arms (from %s)"
        % (item.name, target, bone_name))


def weights_summary(object_data, limit=4):
    """The bones a mesh actually rides, as a report line."""
    totals = {}
    for vertex in object_data.data.vertices:
        for entry in vertex.groups:
            name = object_data.vertex_groups[entry.group].name
            totals[name] = totals.get(name, 0.0) + entry.weight
    total = sum(totals.values())
    if not total:
        return "no bone weights"
    top = sorted(totals.items(), key=lambda pair: -pair[1])[:limit]
    return ", ".join("%s %.0f%%" % (name, weight * 100.0 / total)
                     for name, weight in top)


def arm_share(weights):
    """How much of one vertex belongs to the arms proper, 0 to 1.

    Shoulder armour is judged apart from this, in arm_pieces: a pauldron's
    weight is on a clavicle, and counting that here would count a chest plate's
    corners too, which is how a torso shell got taken for an arm.
    """
    arm = sum(weight for name, weight in weights.items() if name in ARM_BONES)
    total = sum(weights.values())
    return arm / total if total > 0.0 else 0.0


def principal_axes(points):
    """A cloud's own three directions, widest first, and its middle.

    Each direction is found by power iteration on the covariance and then taken
    out of it before the next, which is what keeps them apart: an arm modelled
    exactly along an axis is an eigenvector of its own covariance, so starting
    each search from the widest direction left - not from +X - is the only way
    to find the second and third at all.

    Returns (axes, middle), where axes is a list of (spread, unit direction)
    pairs in descending order, or (None, middle) for a cloud too small or too
    round to have a direction.
    """
    count = len(points)
    if count < 3:
        return None, None
    centre = [0.0, 0.0, 0.0]
    for point in points:
        for axis in range(3):
            centre[axis] += point[axis]
    centre = [value / count for value in centre]
    left = [[0.0] * 3 for _ in range(3)]
    for point in points:
        delta = [point[axis] - centre[axis] for axis in range(3)]
        for row in range(3):
            for col in range(3):
                left[row][col] += delta[row] * delta[col]
    axes = []
    for _ in range(3):
        best = max(range(3), key=lambda i: left[i][i])
        axis = [0.0, 0.0, 0.0]
        axis[best] = 1.0
        for _step in range(64):
            out = [sum(left[row][col] * axis[col] for col in range(3))
                   for row in range(3)]
            length = math.sqrt(sum(value * value for value in out))
            if length < 1e-9:
                return (axes or None), centre
            axis = [value / length for value in out]
        spread = sum(axis[row] * sum(left[row][col] * axis[col]
                                     for col in range(3))
                     for row in range(3))
        axes.append((spread, axis))
        for row in range(3):
            for col in range(3):
                left[row][col] -= spread * axis[row] * axis[col]
    return axes, centre


def arm_axis(points):
    """Which way one of the item's arms runs, judged from the mesh itself.

    The bones cannot answer this. An avatar item is modelled in the avatar's own
    pose, while the skeleton it is bound to can hold its arms somewhere else -
    the biped's arms hang, and Halo's first-person arms are held straight out.
    Asking the bones turned the sleeves to suit the bones rather than the body,
    which is what left the arms at the wrong angle. The mesh is what has to land
    on Halo's arm, so its own longest axis is the one to use: the sleeve's length
    dominates every other direction it has.
    """
    axes, centre = principal_axes(points)
    if not axes:
        return None, centre
    return axes[0][1], centre


def arm_direction(points):
    """Which way a sleeve points, from the middles of its two ends.

    The cloud's widest direction (arm_axis) is a sleeve's lean, but it is pulled
    by wherever the geometry is thickest: a flared cuff, a rolled sleeve or a
    shoulder pad swings it a degree or two off the line the arm runs, and a fit
    onto it stops that far short of Halo's arm - measured, 2.5 degrees, while
    reporting nothing left to do. The line from the middle of one end to the
    middle of the other is the arm's direction as a player sees it, and it does
    not care how the sleeve is shaped along the way, so that is what is fitted.
    """
    if len(points) < 12:
        return None
    # Bands taken along the sleeve's own length. Ordering them by distance from
    # the joint instead was tried and is not stable: an item's arm does not sit
    # where Halo's does, so "furthest from Halo's shoulder" is not the cuff, and
    # the direction it gave turned one side a quarter turn and left the sleeve
    # inside out.
    axis, _centre = arm_axis(points)
    if axis is None:
        return None
    along = [sum(point[i] * axis[i] for i in range(3)) for point in points]
    order = sorted(range(len(points)), key=lambda index: along[index])
    band = max(3, len(points) // 5)

    def middle(group):
        return [sum(points[index][axis_] for index in group) / len(group)
                for axis_ in range(3)]

    near = middle(order[:band])
    far = middle(order[-band:])
    direction = [far[i] - near[i] for i in range(3)]
    size = math.sqrt(sum(value * value for value in direction))
    if size < 1e-9:
        return None
    return [value / size for value in direction]


def hand_plane(points, axis):
    """Which way round a hand's flat lies: its palm's normal, across its arm.

    A hand is a flat thing, so its thinnest way is the palm's normal - and that
    is what a turn about the arm moves, so it is the whole answer to how far
    round the glove is worn. It has to be measured across the arm and not from
    the cloud as a whole: a thumb sticks out sideways from the fingers, and on
    a glove that thumb alone can tilt the cloud's own longest direction half a
    right angle away from the arm it hangs from. Everything along the arm is
    taken out first, leaving a flat cross-section whose narrow way is the palm's.

    Answers None for anything too round to have a flat - a mitten on a fist, or
    the end of a bare sleeve - because turning noise onto Halo's hand is worse
    than leaving the item's own roll alone.
    """
    if axis is None or len(points) < 8:
        return None
    across = []
    for point in points:
        along = sum(point[i] * axis[i] for i in range(3))
        across.append([point[i] - axis[i] * along for i in range(3)])
    axes, _centre = principal_axes(across)
    if not axes or len(axes) < 2:
        return None
    thin, wide = axes[1], axes[0]
    if thin[0] > 0.6 * wide[0]:
        return None
    return thin[1]


def alignment(axis, target):
    """The shortest turn taking one direction onto another, as a 3x3, row-major.

    A turn and nothing else: no twist is invented, so the arm keeps the way
    round it was modelled and only its direction changes. Bone rolls cannot be
    trusted for this - the biped's left hand is rolled a half turn against its
    forearm, so a frame built from the bone's rest matrix turned the glove inside
    out against the sleeve and tore the two apart.
    """
    def unit(values):
        length = math.sqrt(sum(value * value for value in values))
        if length < 1e-9:
            return None
        return [value / length for value in values]

    here, there = unit(axis), unit(target)
    if here is None or there is None:
        return None
    across = [here[1] * there[2] - here[2] * there[1],
              here[2] * there[0] - here[0] * there[2],
              here[0] * there[1] - here[1] * there[0]]
    facing = sum(left * right for left, right in zip(here, there))
    sine = math.sqrt(sum(value * value for value in across))
    if sine < 1e-9:
        if facing > 0.0:
            return (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)
        # Opposed: half a turn about any axis across them.
        aside = unit([1.0, 0.0, 0.0] if abs(here[0]) < 0.9 else [0.0, 1.0, 0.0])
        across = unit([here[1] * aside[2] - here[2] * aside[1],
                       here[2] * aside[0] - here[0] * aside[2],
                       here[0] * aside[1] - here[1] * aside[0]])
        x, y, z = across
        return (2 * x * x - 1, 2 * x * y, 2 * x * z,
                2 * y * x, 2 * y * y - 1, 2 * y * z,
                2 * z * x, 2 * z * y, 2 * z * z - 1)
    across = [value / sine for value in across]
    cross_product = [[0.0, -across[2], across[1]],
                     [across[2], 0.0, -across[0]],
                     [-across[1], across[0], 0.0]]
    turn = []
    for row in range(3):
        for col in range(3):
            square = sum(cross_product[row][mid] * cross_product[mid][col]
                         for mid in range(3))
            # `across` is a unit axis and `sine` its length, so the turn is
            # sin*K + (1-cos)*K*K. Dividing by sine twice as well as scaling by
            # it squared the error instead of cancelling it, and blew the arms up
            # to 1e15 units on an item whose arms were already straight out.
            turn.append((1.0 if row == col else 0.0)
                        + cross_product[row][col] * sine
                        + square * (1.0 - facing))
    return tuple(turn)


def turn_about(axis, angle):
    """A turn of `angle` radians about a unit axis, as a 3x3, row-major."""
    x, y, z = axis
    cosine, sine = math.cos(angle), math.sin(angle)
    rest = 1.0 - cosine
    return (cosine + x * x * rest, x * y * rest - z * sine,
            x * z * rest + y * sine,
            y * x * rest + z * sine, cosine + y * y * rest,
            y * z * rest - x * sine,
            z * x * rest - y * sine, z * y * rest + x * sine,
            cosine + z * z * rest)


def turn_product(left, right):
    """`left` applied after `right`, as a 3x3, row-major."""
    return tuple(sum(left[row * 3 + mid] * right[mid * 3 + col]
                     for mid in range(3))
                 for row in range(3) for col in range(3))


def turn_point(turn, point):
    """One turn applied to a direction."""
    return tuple(sum(turn[row * 3 + col] * point[col] for col in range(3))
                 for row in range(3))


def hand_twist(turn, axis, here, there):
    """How far a glove has to turn about its arm to lie in Halo's own hand.

    Both directions are taken across the arm, because that is all a turn about
    the arm can move: `here` is the glove's palm normal as the carry has already
    turned it, `there` is Halo's own hand's. The signed angle between them is
    the whole answer, and it moves nothing off the arm's line.
    """
    def across(vector):
        along = sum(vector[i] * axis[i] for i in range(3))
        value = [vector[i] - axis[i] * along for i in range(3)]
        length = math.sqrt(sum(entry * entry for entry in value))
        if length < 1e-9:
            return None
        return [entry / length for entry in value]

    held, want = across(turn_point(turn, here)), across(there)
    if held is None or want is None:
        return None
    cosine = sum(held[i] * want[i] for i in range(3))
    sine = sum(axis[i] * (held[(i + 1) % 3] * want[(i + 2) % 3]
                          - held[(i + 2) % 3] * want[(i + 1) % 3])
               for i in range(3))
    return math.atan2(sine, cosine)


def place_point(turn, start, finish, point):
    """Turn one point about `start`, then shift it so `start` lands on
    `finish`."""
    delta = [point[axis] - start[axis] for axis in range(3)]
    return tuple(turn[row * 3] * delta[0] + turn[row * 3 + 1] * delta[1]
                 + turn[row * 3 + 2] * delta[2] + finish[row]
                 for row in range(3))


def arm_joint(points, along, weights, first, second, fallback):
    """Where one arm bone hands over to the next, measured along the arm.

    A vertex the two bones share is skin at the joint, so the middle of those
    vertices is the joint. With hard weights - each vertex on one bone, as
    avatar items often are - there is no shared skin, and the middle of the gap
    between the two bones' vertices stands in.
    """
    shared = []
    nearer_first, nearer_second = [], []
    for t, per in zip(along, weights):
        one = per.get(first, 0.0)
        two = per.get(second, 0.0)
        if one > 0.0 and two > 0.0 and abs(one - two) <= 0.25 * (one + two):
            shared.append(t)
        elif one > 0.0 and two <= 0.0:
            nearer_first.append(t)
        elif two > 0.0 and one <= 0.0:
            nearer_second.append(t)
    if shared:
        return sum(shared) / len(shared)
    if nearer_first and nearer_second:
        return (max(nearer_first) + min(nearer_second)) / 2.0
    return fallback


def arm_centre(points, weights, side):
    """The middle of the side's own skin, leaving shoulder armour out.

    A pauldron rides the arm but stands well off it, so counting its vertices
    here would pull the whole arm inward by half a pad. This is the fallback for
    a caller that cannot say which shell is the arm itself; arm_region names the
    arm's own shell instead, which also leaves out a pad weighted to the upper
    arm - the weighting most avatar items give their shoulder plates.
    """
    proper = ("bip01 %s upperarm" % side, "bip01 %s forearm" % side,
              "bip01 %s hand" % side)
    held = []
    for point, per in zip(points, weights):
        total = sum(per.values())
        if total <= 0.0:
            continue
        if sum(per.get(name, 0.0) for name in proper) / total >= 0.5:
            held.append(point)
    return held or list(points)


def side_carry(armature, armature_fp, side, points, weights, middle=None,
               hand_flat=None, hand_cloud=None):
    """How one side's arm, as the mesh holds it, gets onto Halo's arm.

    One similarity for the whole side: the arm's own axis is turned onto Halo's
    arm, its length is laid along Halo's arm bones, and its own middle is shifted
    onto Halo's bone. Rotating, scaling by one number and shifting is the only
    carry that cannot tear anything: a similarity multiplies every edge of the
    side by the same factor, so no vertex can be pulled away from the ones
    beside it.

    Turning parts of an arm by different amounts was tried twice - once per
    bone frame, once per elbow and wrist - and tore the mesh both times. A
    sleeve crossing a joint is one piece of skin, and no blend of two different
    turns can hold it together where they meet; the wider the blend, the more
    of the sleeve is smeared instead of torn. The price of no distortion is
    that an arm modelled bent keeps its bend, so its glove stands off Halo's
    straight arm by as much as the elbow was bent.

    One thing is still free inside that one turn: how far round the arm the
    side is. The shortest turn from the item's arm to Halo's leaves the roll
    wherever the model happened to have it, and a glove authored palm-down
    therefore lands flat across Halo's hand instead of lying in it - aligned
    with the bone and visibly a twist. The glove's own flat is measured from
    the glove, laid in Halo's hand's flat by one more turn about the same arm,
    and that is still one turn: the roll moves nothing off the arm's line.

    Returns None when the bones or the geometry cannot answer.
    """
    if armature is None or armature_fp is None or len(points) < 4:
        return None
    was = armature.data.bones.get("bip01 %s upperarm" % side)
    head_bone = armature_fp.data.bones.get("frame %s upperarm" % side)
    hand_bone = armature_fp.data.bones.get("frame %s wriste" % side)
    if was is None or head_bone is None or hand_bone is None:
        return None
    # Where Halo's arm actually ends. Its bones go one step past the wrist - the
    # wriste bone finishes at the knuckles - while the hand the game draws goes
    # on to the fingertips, and the item's arm does too. Laying the item's arm
    # end on the knuckles alone left every glove sitting over the palm with its
    # fingers stopping dead at Halo's wrist, which is most of why an arm could
    # be lined up with the bones and still not look like it was wearing the
    # hand.
    tip_bone = (armature_fp.data.bones.get("frame %s middle tip" % side)
                or armature_fp.data.bones.get("frame %s index tip" % side))
    if tip_bone is None:
        tip_bone = hand_bone
    # The arm's own shell answers which way the arm runs. Shoulder armour is
    # bolted across the shoulder, not along the arm, and a big pad would tilt the
    # axis the whole side is turned by.
    held = middle if middle else arm_centre(points, weights, side)
    axis, _centre = arm_axis(held if held else points)
    if axis is None:
        return None
    shoulder = armature.matrix_world @ was.head_local
    # Point the axis away from the body: an arm leaves the shoulder. The vertex
    # farthest from the shoulder joint decides which end is the hand.
    far = max(points, key=lambda point: sum(
        (point[i] - shoulder[i]) ** 2 for i in range(3)))
    if sum((far[i] - shoulder[i]) * axis[i] for i in range(3)) < 0.0:
        axis = [-value for value in axis]
    along = [sum((point[i] - shoulder[i]) * axis[i] for i in range(3))
             for point in points]
    low, high = min(along), max(along)
    span = high - low
    if span <= 1e-6:
        return None
    head = armature_fp.matrix_world @ head_bone.head_local
    tip = armature_fp.matrix_world @ tip_bone.tail_local
    reach = (tip - head).length
    if reach <= 1e-6:
        return None
    turn = alignment(axis, [tip[i] - head[i] for i in range(3)])
    if turn is None:
        return None
    # The arm's own reach from its shoulder is laid along Halo's arm bones to
    # just past the end of Halo's fingers, so a glove encloses them.
    # Measured from the shoulder, not from the arm's far end: every vertex is
    # scaled by its distance from the shoulder, so dividing by the span instead
    # of the reach put the glove on past Halo's fingertips. The margin is what
    # keeps a finger bone from ending flush with the glove's own tip, where it
    # would stand out of the finger; the clamp only stops a part-sleeve being
    # stretched out to fill bones it was never made to reach.
    scale = max(0.5, min(1.6, (reach + FINGER_MARGIN) / max(high, 1e-6)))
    bones = ("bip01 %s upperarm" % side, "bip01 %s forearm" % side,
             "bip01 %s hand" % side)
    wrist = arm_joint(points, along, weights, bones[0], bones[1], low + 0.72 * span)
    reach_axis = [tip[i] - head[i] for i in range(3)]
    length = math.sqrt(sum(value * value for value in reach_axis))
    if length <= 1e-6:
        return None
    reach_axis = [value / length for value in reach_axis]
    # The glove is what is past the wrist, not past the elbow: the hand's own
    # bone hands over there when the item has one, and an item that weights its
    # glove to the forearm still stops being a sleeve down at the wrist.
    cuff = arm_joint(points, along, weights, bones[1], bones[2],
                     low + 0.82 * span)
    glove = [point for point, t in zip(points, along) if t > cuff]
    glove_thin = hand_plane(glove, axis) if len(glove) >= 8 else None
    # What the side is shifted by. An arm with a glove is lined up by that glove
    # on Halo's own hand - the hand is what a player watches hold a weapon, and
    # the fingers are only on the finger bones when they are over them - while a
    # bare sleeve is lined up by its own middle on the bone, which is all there
    # is to measure. Either way the shift only moves the side across Halo's arm,
    # never along it, so the reach stays where the scale put it.
    anchor, target = held if held else points, head
    if glove and hand_cloud:
        anchor = glove
        target = [sum(point[i] for point in hand_cloud) / len(hand_cloud)
                  for i in range(3)]

    def placed(turn, amount=None):
        """The side's carry for one turn, shifted onto Halo's bone.

        The arm's own middle belongs on Halo's bone. Pinning only the shoulder
        joint left an arm modelled off its own bone - bulky armour sits outboard
        of a slim skeleton - hanging that far out on Halo's, which is why the
        arms stood 6.3 units from Halo's own on a sleeve 3 units out. Shifting
        the whole side by the same amount changes no length, so it cannot tear
        what it moves; this is the one placement error a similarity is still
        free to fix. `middle` is the arm's own shell when the caller knows it,
        so a pauldron weighted to the upper arm cannot drag the whole side off
        the bone. The shift is worked out after the turn, so a rolled side still
        lands its middle on the bone rather than beside it.
        """
        step = scale if amount is None else amount
        centre = [sum(point[i] for point in anchor) / len(anchor)
                  for i in range(3)]
        delta = [centre[i] - shoulder[i] for i in range(3)]
        moved = [step * sum(turn[row * 3 + col] * delta[col]
                            for col in range(3)) for row in range(3)]
        across = sum(moved[i] * reach_axis[i] for i in range(3))
        shift = [moved[i] - reach_axis[i] * across for i in range(3)]
        # Where the target itself sits off the bone, across the arm only: the
        # along-arm distance is already carried by the scale, and adding it
        # again here put the glove on past Halo's fingers by its own length.
        want = [target[i] - head[i] for i in range(3)]
        along_target = sum(want[i] * reach_axis[i] for i in range(3))
        want = [want[i] - reach_axis[i] * along_target for i in range(3)]
        return {"axis": axis, "shoulder": tuple(shoulder), "turn": turn,
                "scale": step, "from": tuple(shoulder),
                "to": tuple(head[i] + want[i] - shift[i] for i in range(3)),
                "low": low, "high": high, "span": span, "twist": 0.0,
                "glove": "none", "wrist": min(max(wrist, low), high),
                "cuff": min(max(cuff, low), high),
                "anchor": "hand" if glove and hand_cloud else "bone"}

    place = placed(turn)
    # How far round the arm the item's own hand goes. The carry so far lines the
    # arm up and leaves the roll as the model had it; a glove authored with its
    # palm facing the floor is then a quarter turn out of Halo's hand, which is
    # exactly what a twist looks like. The glove answers which way its flat
    # lies, Halo's own hand answers where that flat belongs, and one turn about
    # the same arm takes one to the other.
    if glove_thin is not None and hand_flat is not None:
        angle = hand_twist(turn, reach_axis, glove_thin, hand_flat)
        if angle is not None:
            # Half a turn from a glove's flat is the same flat, so two answers
            # lie it in Halo's hand and the glove's own shape cannot say which.
            # Halo's own hand can: it is the model the game draws, so the one
            # whose glove stands closer to it is the one the game wears. With
            # no hand to measure against, the smaller turn keeps more of the
            # item's own authoring.
            near = angle + math.pi if angle <= -0.5 * math.pi else \
                angle - math.pi if angle > 0.5 * math.pi else angle
            options = []
            for value in (near, near + math.pi):
                # Half a turn either way is the same turn, so the one that comes
                # back inside a half turn reads as the angle a person would say.
                value = value - 2.0 * math.pi if value > math.pi else value
                candidate = placed(turn_product(turn_about(reach_axis, value),
                                                turn))
                candidate["twist"] = math.degrees(value)
                options.append(candidate)
            place = options[0]
            if hand_cloud:
                fits = [hand_fit(option, glove, hand_cloud) for option in options]
                if None not in fits and fits[1] < fits[0]:
                    place = options[1]
            place["glove"] = "flat"
    elif len(glove) >= 8 and hand_flat is not None:
        # A fist, or a mitten on one: every way across it is as wide as the
        # next, so there is no flat to line up and no answer to give. Saying so
        # is better than rolling it onto a guess.
        place["glove"] = "round"
    # The bones say where an arm is; the mesh the game draws says what it looks
    # like, and the two do not quite agree - a gauntlet leans a degree or two
    # off its own bone, and an item's sleeve can lean the other way by more. So
    # the side, already placed, is fitted onto Halo's own arm mesh: its nearest
    # point on that arm for each of its own, the one turn and one size that
    # bring them together, repeated until it stops moving. Still one
    # similarity, so nothing tears, and the shift is worked out again after
    # each pass, so the glove stays on Halo's hand while the sleeve finds the
    # arm the game wears.
    want = halo_arm_axis(armature_fp, side)
    # Measured by the same rule as Halo's own arm: the skin the arm's bones
    # hold at full weight. `arm_centre` was used here first and stopped a
    # degree short, because it counts a vertex the arm bones share with the
    # chest as the arm's and Halo's side does not - one measurement on both
    # sides is what makes the angle between them the angle a player sees.
    own_bones = ("bip01 %s upperarm" % side, "bip01 %s forearm" % side)
    sleeve = [point for point, per in zip(points, weights)
              if max(per.get(name, 0.0) for name in own_bones) > 0.5]
    if len(sleeve) < 12:
        sleeve = [point for point, t in zip(points, along) if t <= cuff]
    if want is not None and len(sleeve) >= 12:
        kept = {"twist": place.get("twist", 0.0),
                "glove": place.get("glove", "none")}
        fitted = carry_onto(place, sleeve, want, placed)
        if fitted is not None:
            place = fitted
            place["twist"], place["glove"] = kept["twist"], kept["glove"]
            own = arm_axis(sleeve)[0]
            if own is not None:
                held = turn_point(place["turn"], own)
                if sum(held[i] * want[i] for i in range(3)) < 0.0:
                    held = [-value for value in held]
                place["fit_left"] = math.degrees(math.acos(
                    max(-1.0, min(1.0, sum(held[i] * want[i] for i in range(3))))))
    return place


def limit_turn(turn, most=10.0):
    """A turn cut back to `most` degrees, keeping the axis it turns about."""
    cosine = max(-1.0, min(1.0, (turn[0] + turn[4] + turn[8] - 1.0) / 2.0))
    angle = math.acos(cosine)
    if angle <= math.radians(most) or angle <= 1e-9:
        return turn
    axis = [turn[7] - turn[5], turn[2] - turn[6], turn[3] - turn[1]]
    length = math.sqrt(sum(value * value for value in axis))
    if length < 1e-9:
        return turn
    return turn_about([value / length for value in axis], math.radians(most))


def carry_onto(place, points, want, rebuild, rounds=8, most=20.0):
    """Turn a placed side until its sleeve runs the way Halo's own does.

    The bones say where an arm is jointed; the arm mesh the game draws says
    which way its sleeve actually runs, and the two do not agree - Halo's own
    sleeve leans a degree or two off its bone line, and an item's can lean the
    other way by ten, which is what a player sees as an arm at the wrong angle.
    The item's sleeve axis is measured the way Halo's is, carried into the world
    by the turn already chosen, and turned onto Halo's about the shoulder; the
    shift is worked out again afterwards, so the glove stays on Halo's hand
    while the sleeve finds the arm.

    Only the turn moves, never the size - the size is what puts the glove past
    Halo's fingertips - and each pass is capped, so a side settles onto the
    angle instead of swinging past it. The cap is a step size, not a limit on
    what can be corrected: every pass is measured and thrown away unless it
    really is closer, so a side 50 degrees out is walked in over several passes
    instead of being left there. Three passes of twelve were too few - a real
    item 49 degrees out stopped at 13 and nothing in the report said so. Fitting the whole arm cloud by nearest
    point was tried first and was worse at this: it closes the distance by
    rolling a fat sleeve without ever pointing it the right way.
    """
    if place is None or want is None or len(points) < 12:
        return None

    def angle_of(candidate):
        own = arm_axis(points)[0]
        if own is None:
            return None
        held = turn_point(candidate["turn"], own)
        if sum(held[i] * want[i] for i in range(3)) < 0.0:
            held = [-value for value in held]
        cosine = max(-1.0, min(1.0, sum(held[i] * want[i] for i in range(3))))
        return math.degrees(math.acos(cosine))

    best = place
    best_angle = angle_of(best)
    if best_angle is None:
        return None
    for _round in range(rounds):
        if best_angle < 0.05:
            break
        own, _centre = arm_axis(points)
        if own is None:
            break
        held = turn_point(best["turn"], own)
        if sum(held[i] * want[i] for i in range(3)) < 0.0:
            held = [-value for value in held]
        spin = alignment(held, want)
        if spin is None:
            break
        candidate = rebuild(turn_product(limit_turn(spin, most), best["turn"]),
                            best["scale"])
        candidate_angle = angle_of(candidate)
        if candidate_angle is None or candidate_angle >= best_angle:
            break
        best, best_angle = candidate, candidate_angle
    return best


def sleeve_points(object_data, side):
    """The skin one side's upper arm and forearm hold at full weight."""
    names = {"frame %s upperarm" % side, "frame %s forearm" % side}
    groups = {group.name: group.index
              for group in getattr(object_data, "vertex_groups", []) or []}
    keep = {groups[name] for name in names if name in groups}
    if not keep:
        return []
    points = []
    for vertex in getattr(object_data.data, "vertices", []) or []:
        for weight in vertex.groups:
            if weight.group in keep and weight.weight > 0.5:
                points.append(object_data.matrix_world @ vertex.co)
                break
    return points


def sleeve_angle(arms, armature_fp, rule="wide"):
    """How far the carried sleeves sit from Halo's, judged a different way.

    The fit turns each side until the line between the middles of its two ends
    points where Halo's does. A fit graded by the measurement it optimises
    always reports success - it was asked for an angle and then asked how close
    it got - so this asks the same question with an estimator the fit never
    uses: the widest direction of the carried sleeve's skin against the widest
    direction of Halo's own. Two estimators agreeing is evidence; one agreeing
    with itself is not. Both sides are reported, because a side can be left
    alone and the other fitted.
    """
    if arms is None or armature_fp is None:
        return None
    halo = {}
    for item in halo_arms(armature_fp):
        for side in ("l", "r"):
            halo.setdefault(side, []).extend(sleeve_points(item, side))
    angles = {}
    for side in ("l", "r"):
        mine = sleeve_points(arms, side)
        theirs = halo.get(side) or []
        if len(mine) < 12 or len(theirs) < 12:
            continue
        if rule == "ends":
            here, there = arm_direction(mine), arm_direction(theirs)
        else:
            here, _centre = arm_axis(mine)
            there, _centre = arm_axis(theirs)
        if here is None or there is None:
            continue
        cosine = abs(sum(here[i] * there[i] for i in range(3)))
        angles[side] = math.degrees(math.acos(max(-1.0, min(1.0, cosine))))
    return angles or None


def halo_arm_axis(armature_fp, side):
    """Which way Halo's own sleeve runs, measured the way the item's is.

    From the arm mesh the rig file ships: the vertices weighted to that side's
    upper arm and forearm, and the line through them. That is the arm the game
    draws, so it is the angle an item's arm has to match to look worn rather
    than pinned on - and it is not quite the bone line, which is why lining up
    with the bones alone left the arms visibly tilted.
    """
    # Upper arm and forearm, never the hand: the glove is weighted onto the
    # finger bones once it is carried, so a hand counted here would be in
    # Halo's measure and out of the item's, and the two axes would never be the
    # same measurement. The sleeve is what leans, and it is what a player sees.
    points = []
    for item in halo_arms(armature_fp):
        points.extend(sleeve_points(item, side))
    if len(points) < 12:
        return None
    # The same rule the item's sleeve is measured by: the line between the
    # middles of its two ends. One rule on both sides is what makes the angle
    # between them the angle a player sees, instead of two numbers that nearly
    # agree.
    return arm_direction(points)


def place_arm(place, point):
    """Where one arm vertex goes: the side's one turn, scale and shift."""
    if place is None:
        return tuple(point)
    turn, scale = place["turn"], place["scale"]
    delta = [point[axis] - place["from"][axis] for axis in range(3)]
    return tuple(place["to"][row] + scale * (
        turn[row * 3] * delta[0] + turn[row * 3 + 1] * delta[1]
        + turn[row * 3 + 2] * delta[2]) for row in range(3))


def hand_fit(place, points, cloud, sample=80):
    """How far a glove stands from Halo's own hand, as a mean in units.

    The one question a glove's flat cannot answer is which of two half-turn
    twins Halo wears, so the answer is measured: carry the glove both ways and
    keep the one that stands closer to the hand the game actually draws.
    """
    if place is None or not points or not cloud:
        return None
    step = max(1, len(points) // sample)
    total, seen = 0.0, 0
    for point in points[::step]:
        moved = place_arm(place, point)
        total += min(math.sqrt(sum((moved[i] - other[i]) ** 2
                                  for i in range(3)))
                     for other in cloud)
        seen += 1
    return total / seen if seen else None


def hand_share(place, point):
    """How much of the glove a vertex is, for a side with no hand weights.

    An avatar's glove is often weighted to the forearm - the avatar skeleton has
    no fingers to drive - so on Halo's arm it would swing from the elbow and its
    fingers would leave Halo's hand. This turns position along the arm into
    hand weight: nothing at the cuff, all of it at the fingertips. Weights
    alone cannot tear a shell apart; the geometry has already been carried.
    """
    if place is None:
        return 0.0
    t = sum((point[i] - place["shoulder"][i]) * place["axis"][i]
            for i in range(3))
    start, end = place["wrist"], place["high"]
    if t <= start or end - start <= 1e-6:
        return 0.0
    share = min(1.0, (t - start) / (end - start))
    return share * share * (3.0 - 2.0 * share)


# The fingers Halo's own first-person hands close with. Its palm is not one.
HAND_FINGERS = ("index", "middle", "ring", "pinky", "thumb")


def hand_span(armature_fp, side):
    """Halo's own hand: where it starts, which way it runs, how long it is and
    where its knuckles are."""
    bones = getattr(getattr(armature_fp, "data", None), "bones", None)
    if bones is None:
        return None
    wrist = bones.get("frame %s wriste" % side)
    tip = bones.get("frame %s middle tip" % side)
    if tip is None:
        tip = bones.get("frame %s index tip" % side)
    if wrist is None or tip is None:
        return None
    head = armature_fp.matrix_world @ wrist.head_local
    knuckles = armature_fp.matrix_world @ wrist.tail_local
    end = armature_fp.matrix_world @ tip.tail_local
    reach = [end[i] - head[i] for i in range(3)]
    length = math.sqrt(sum(value * value for value in reach))
    if length <= 1e-6:
        return None
    knuckle = math.sqrt(sum((knuckles[i] - head[i]) ** 2 for i in range(3)))
    return head, [value / length for value in reach], length, knuckle


def finger_bones(armature_fp, side):
    """Halo's own finger bones on one side, as (name, head, tail) in world space."""
    bones = getattr(getattr(armature_fp, "data", None), "bones", None)
    if bones is None:
        return []
    prefix = "frame %s " % side
    found = []
    for entry in bones:
        name = entry if isinstance(entry, str) else getattr(entry, "name", "")
        if not name.startswith(prefix):
            continue
        if not name[len(prefix):].startswith(HAND_FINGERS):
            continue
        bone = bones.get(name)
        if bone is None:
            continue
        found.append((name, armature_fp.matrix_world @ bone.head_local,
                      armature_fp.matrix_world @ bone.tail_local))
    return found


def finger_chains(armature_fp, side):
    """Halo's finger bones split by finger, each chain from knuckle to tip.

    A glove's vertex belongs to one modelled finger, so the weights it takes
    should come from that finger's own bones; the two nearest bones of the whole
    hand can be one on each side of the finger next door, which is a weight that
    drags skin across the gap between fingers. Keyed by `HAND_FINGERS`, ordered
    low, mid, tip - `middlelow` is the one bone whose name has no space.
    """
    chains = {}
    for name, head, tail in finger_bones(armature_fp, side):
        flat = name[len("frame %s " % side):].replace(" ", "")
        for key in HAND_FINGERS:
            if flat.startswith(key):
                chains.setdefault(key, []).append((name, head, tail, flat))
                break
    for entries in chains.values():
        entries.sort(key=lambda entry: 0 if entry[3].endswith("low")
                     else 1 if entry[3].endswith("mid") else 2)
    return chains


def finger_of(name):
    """Which of Halo's fingers a bone belongs to, or None for any other bone."""
    if not name.startswith("frame ") or name.count(" ") < 2:
        return None
    flat = name.split(" ", 2)[2].replace(" ", "")
    for key in HAND_FINGERS:
        if flat.startswith(key):
            return key
    return None


def chain_along(point, entries):
    """Where a vertex sits *along* a finger's chain, as (weight, bone) pairs.

    Distance to a bone's segment is the right measure for a finger and the wrong
    one for a thumb. Halo's fingers run almost straight and a glove's finger is
    slim, so the nearest bone is the one the vertex is on. A glove's thumb is a
    plate standing well off its chain: every vertex of it is roughly as far from
    all three thumb bones, so "the two nearest" fell to whichever end the plate
    leans towards. Measured on the Marine glove that gave 7% of the thumb to
    `thumb low`, 39% to `thumb mid` and 54% to `thumb tip`, against Halo's own
    hand's 38/30/32 - and the .jms writes two weights a vertex, so the base bone
    ended up driving no vertex at all. A thumb then bends from its tip instead
    of folding from its base, which is the kink that reads as a wrong thumb.

    A vertex's place along the chain does not care how far the plate stands off
    it, so each bone owns its own length along the chain and hands over across a
    short band at each joint. The band is a fraction of the shorter bone either
    side, not the whole bone: a band as wide as the bones themselves let the
    long bone's share reach a third of the way down the next one, which is how
    the middle bone ended up with 0.71 of a point sitting over its own centre.
    Two bones on a vertex is all that is left, which is exactly what the .jms
    can carry.
    """
    joints = [entries[0][1]] + [entry[2] for entry in entries]
    spans = [math.dist(joints[index], joints[index + 1])
             for index in range(len(entries))]
    total = sum(spans)
    if total <= 1e-6:
        return []
    best, walked = None, 0.0
    for index in range(len(entries)):
        first, second = joints[index], joints[index + 1]
        length = spans[index]
        if length > 1e-9:
            step = [second[k] - first[k] for k in range(3)]
            along = sum((point[k] - first[k]) * step[k] for k in range(3))
            along = min(1.0, max(0.0, along / (length * length)))
            nearest = [first[k] + step[k] * along for k in range(3)]
            gap = math.dist(point, nearest)
            if best is None or gap < best[0]:
                best = (gap, walked + along * length)
        walked += length
    if best is None:
        return []
    here = best[1]
    bounds, walked = [], 0.0
    for span in spans:
        bounds.append((walked, walked + span))
        walked += span
    weights = []
    for index, (name, _head, _tail, _flat) in enumerate(entries):
        first, second = bounds[index]
        band = 0.3 * min(spans[index],
                         spans[index - 1] if index > 0 else spans[index],
                         spans[index + 1] if index + 1 < len(spans)
                         else spans[index])
        band = max(band, 1e-6)
        if here < first - band or here > second + band:
            continue
        weight = 1.0
        if index > 0 and here < first + band:
            weight = 0.5 + (here - first) / (2.0 * band)
        elif index + 1 < len(entries) and here > second - band:
            weight = 0.5 + (second - here) / (2.0 * band)
        weight = min(1.0, max(0.0, weight))
        if weight > 1e-6:
            weights.append((weight, name))
    total = sum(weight for weight, _name in weights)
    if total <= 0.0:
        return []
    shares = [(weight / total, name) for weight, name in weights]
    # Two weights a vertex is what a .jms carries, and a share under a fiftieth
    # moves the skin by less than the mesh's own tolerance - the same rule the
    # finger shares are kept by. Without it a plate just past a joint rode
    # three bones, and the third was thrown away by the export anyway.
    kept = [(weight, name) for weight, name in shares if weight >= 0.02]
    total = sum(weight for weight, _name in kept)
    if total <= 0.0:
        return shares
    return [(weight / total, name) for weight, name in kept]


def ride_chain(per, point, armature_fp, side, key, influences=2, power=4.0):
    """Move every finger share of a piece's weight onto one finger's bones.

    A glove's finger is often one piece with the finger beside it, so a piece
    that ends up split between two fingers pulls itself in two the moment they
    curl apart. This takes all of the finger weight a piece holds and gives it
    to the one finger that piece mostly is, divided along that finger as usual;
    the cuff, forearm and hand weights it already had are left alone.
    """
    chains = finger_chains(armature_fp, side)
    entries = chains.get(key)
    if not entries:
        return per
    names = {name for chain in chains.values()
             for name, _head, _tail, _flat in chain}
    total = 0.0
    for name in list(per):
        if name in names:
            total += per.pop(name)
    if total <= 0.0:
        return per
    weights = chain_along(point, entries) if key == "thumb" else None
    if not weights:
        near = sorted((point_segment_distance(point, head, tail), name)
                      for name, head, tail, _flat in entries)[:influences]
        weights = [(1.0 / ((gap + 0.3) ** power), name) for gap, name in near]
    scale = sum(weight for weight, _name in weights)
    if scale <= 0.0:
        return per
    for weight, name in weights:
        per[name] = per.get(name, 0.0) + total * weight / scale
    return per


def seat_thumb(weights, position, chain, hand_bone, side=None, side_of=None,
               reach=SEAT_REACH, only=None):
    """Seat a glove's thumb guard in the palm by carrying its chain into the hand.

    The guard is a plate standing proud of the glove, and Halo's thumb bone runs
    outside it, so a guard weighted wholly to the thumb swings off the palm the
    moment the thumb bends and opens the gap underneath; one weighted wholly to
    the hand never moves and the thumb is dead.

    The fix is not a share bolted onto the thumb's weights. A .jms carries two
    weights a vertex, and a third share means the export drops one of the pair
    the guard was using - measured posed at 30/25/20, that tore the plate to
    x5.84. So the chain itself is carried back past the thumb's base by `reach`
    and named for the hand bone: the guard's root lands in the palm's own
    segment and its tip still lands on the thumb's. Every vertex then takes the
    two bones that straddle it, as it always did, so neighbours keep sharing a
    bone and the plate cannot tear.

    `weights` maps a vertex index to {bone: weight} and is changed in place;
    `position` gives each vertex's carried position; `chain` is the thumb's
    (name, head, tail, flat) entries; `only` limits it to whole shells - a palm
    vertex that merely brushes the thumb must not be re-seated away from the
    vertices beside it in its own shell, or the palm tears. Returns the indices
    it seated.
    """
    if not chain:
        return []
    base = list(chain[0][1])
    tip = list(chain[-1][2])
    span = [base[k] - tip[k] for k in range(3)]
    size = math.sqrt(sum(value * value for value in span)) or 1.0
    span = [value / size for value in span]
    behind = [base[k] + span[k] * reach for k in range(3)]
    extended = [(hand_bone, tuple(behind), tuple(base), "hand")] + list(chain)
    seated = []
    for index in sorted(weights):
        if side is not None and side_of is not None:
            try:
                owner = side_of[index]
            except (KeyError, IndexError):
                continue
            if owner != side:
                continue
        if only is not None and index not in only:
            continue
        per = weights[index]
        held = sum(weight for name, weight in per.items()
                   if finger_of(name) == "thumb")
        if held <= 0.05:
            continue
        shares = chain_along(position[index], extended)
        total = sum(weight for weight, _name in shares)
        if total <= 0.0:
            continue
        per.clear()
        for weight, name in shares:
            per[name] = weight / total
        seated.append(index)
    return seated


ELBOW_BAND = 0.8      # units either side of the elbow joint that share its turn
WRIST_BAND = 0.8      # units either side of the wrist joint that share its turn
HAND_SHARE = 4.0      # how sharply a glove point picks the finger it lies nearest
HAND_EASE = 0.4       # units added to every gap so no share divides by zero
PALM_EASE = 1.0       # the palm is that much thicker than the wrist bone
FINGER_EASE = 0.3     # a glove finger is that much thicker than its bone
KNUCKLE_PULL = 1.6    # how fast a finger's claim falls off behind its knuckle
HAND_SMOOTH = 2       # neighbour-averaging passes over the hand's weights
HAND_SMOOTH_SHARE = 0.5


def the_arm_bends_only_at_its_joints(finals, points, side_of, order, pieces,
                                     armature_fp):
    """The first-person arm is rigid between its joints and bends only at them.

    Measured on the shipped first-person arms: the sleeve carried the avatar's
    own weights - 0.6 upper arm to 0.4 forearm from the elbow to the wrist - so
    a 45 degree elbow swung the forearm 18 degrees and curved the whole sleeve
    like a hose instead of bending it at the elbow; the glove's cuff still held
    0.4-0.6 of the upper arm, so a 25 degree wrist turn tore it x22.8; and all
    four fused fingers rode the middle finger's chain with the thumb on its tip
    alone, so the game's other finger bones moved nothing and the hand curled
    as one block.

    So the arm is weighted from its joints out: the upper arm on the upper arm
    bone, the forearm on the forearm bone, each joint's turn shared over a
    short band either side of it (Halo's own first-person arm blends the elbow
    over about a unit), the palm on the wrist bone, and each glove finger on
    its own chain - along the chain by where the point sits on it, and across
    the hand by how near it lies to that finger's axis, so the skin welded
    between two fingers passes smoothly from one to the other instead of
    tearing. Two passes of neighbour averaging over the hand take the last
    steps out of that field. Every point carries at most two bones, as Halo
    reads. Returns the number of points weighted per side.
    """
    if armature_fp is None or not order:
        return {}
    bones = getattr(getattr(armature_fp, "data", None), "bones", None)
    if bones is None:
        return {}
    world = armature_fp.matrix_world
    arms = {}
    for side in ("l", "r"):
        upper = bones.get("frame %s upperarm" % side)
        fore = bones.get("frame %s forearm" % side)
        wrist = bones.get("frame %s wriste" % side)
        chains = finger_chains(armature_fp, side)
        if upper is None or fore is None or wrist is None or not chains:
            continue
        arms[side] = {
            "upper": upper.name, "fore": fore.name, "wrist": wrist.name,
            "elbow": (world @ upper.tail_local).x,
            "wrist_x": (world @ fore.tail_local).x,
            "wrist_head": world @ wrist.head_local,
            "wrist_tail": world @ wrist.tail_local,
            "chains": chains,
        }
    if not arms:
        return {}

    def ease(t):
        t = min(1.0, max(0.0, t))
        return t * t * (3.0 - 2.0 * t)

    def lateral(point, entries):
        """How far a point lies to the side of a finger's axis, behind its knuckle."""
        joints = [entries[0][1]] + [entry[2] for entry in entries]
        first, last = joints[0].x, joints[-1].x
        x = min(max(point.x, first), last)
        behind = (first - point.x if point.x < first
                  else (point.x - last if point.x > last else 0.0))
        z = joints[0].z
        for index in range(len(joints) - 1):
            a, b = joints[index], joints[index + 1]
            if a.x <= x <= b.x and b.x > a.x + 1e-9:
                z = a.z + (b.z - a.z) * (x - a.x) / (b.x - a.x)
                break
        return math.hypot(behind * KNUCKLE_PULL, point.z - z)

    def hand(point, info):
        """The glove's own weights: palm on the wrist, each finger on its chain."""
        gap = max(0.0, point_segment_distance(
            point, info["wrist_head"], info["wrist_tail"]) - PALM_EASE)
        cands = [(gap, [(1.0, info["wrist"])])]
        for key, entries in info["chains"].items():
            if key == "thumb":
                gap = min(point_segment_distance(point, head, tail)
                          for _name, head, tail, _flat in entries)
            else:
                gap = max(0.0, lateral(point, entries) - FINGER_EASE)
            along = chain_along(point, entries)
            if along:
                cands.append((gap, along))
        raw = [(1.0 / ((gap + HAND_EASE) ** HAND_SHARE), along)
               for gap, along in cands]
        total = sum(share for share, _along in raw) or 1.0
        out = {}
        for share, along in raw:
            for weight, name in along:
                out[name] = out.get(name, 0.0) + share / total * weight
        top = sorted(out.items(), key=lambda item: -item[1])[:2]
        total = sum(weight for _name, weight in top) or 1.0
        return {name: weight / total for name, weight in top
                if weight / total > 0.02}

    neighbours = {}
    for piece in pieces:
        for polygon in piece["faces"]:
            loop = list(polygon.vertices)
            for first, second in zip(loop, loop[1:] + loop[:1]):
                neighbours.setdefault(first, set()).add(second)
                neighbours.setdefault(second, set()).add(first)

    # The wrist band and everything past it: the hand's own field, smoothed
    # over the glove's skin so no two neighbours are handed bones that turn
    # apart without a share between them.
    zone = {}
    for index in order:
        info = arms.get(side_of.get(index))
        if info is None:
            continue
        point = Vector(points[index])
        if point.x > info["wrist_x"] - WRIST_BAND:
            zone[index] = hand(point, info)
    inside = set(zone)
    for _pass in range(HAND_SMOOTH):
        mixed = {}
        for index, per in zone.items():
            near = [other for other in neighbours.get(index, ())
                    if other in inside]
            if not near:
                continue
            acc = {}
            for other in near:
                for name, weight in zone[other].items():
                    acc[name] = acc.get(name, 0.0) + weight / len(near)
            blend = {}
            for name in set(acc) | set(per):
                blend[name] = ((1.0 - HAND_SMOOTH_SHARE) * per.get(name, 0.0)
                               + HAND_SMOOTH_SHARE * acc.get(name, 0.0))
            top = sorted(blend.items(), key=lambda item: -item[1])[:2]
            total = sum(weight for _name, weight in top) or 1.0
            mixed[index] = {name: weight / total for name, weight in top
                            if weight / total > 0.02}
        zone.update(mixed)

    done = {}
    for index in order:
        side = side_of.get(index)
        info = arms.get(side)
        if info is None:
            continue
        point = Vector(points[index])
        if point.x <= info["elbow"] - ELBOW_BAND:
            finals[index] = {info["upper"]: 1.0}
        elif point.x < info["elbow"] + ELBOW_BAND:
            part = ease((point.x - (info["elbow"] - ELBOW_BAND))
                        / (2.0 * ELBOW_BAND))
            finals[index] = {info["upper"]: 1.0 - part, info["fore"]: part}
        elif point.x <= info["wrist_x"] - WRIST_BAND:
            finals[index] = {info["fore"]: 1.0}
        elif point.x >= info["wrist_x"] + WRIST_BAND:
            finals[index] = dict(zone[index])
        else:
            part = ease((point.x - (info["wrist_x"] - WRIST_BAND))
                        / (2.0 * WRIST_BAND))
            per = {info["fore"]: 1.0 - part}
            for name, weight in zone[index].items():
                per[name] = per.get(name, 0.0) + weight * part
            top = sorted(per.items(), key=lambda item: -item[1])[:2]
            total = sum(weight for _name, weight in top) or 1.0
            finals[index] = {name: weight / total for name, weight in top
                             if weight / total > 0.02}
        done[side] = done.get(side, 0) + 1
    return done


def finger_split(point, armature_fp, side, influences=2, power=4.0):
    """How much of a glove vertex rides Halo's fingers, and on which of them.

    Halo's own first-person hands close with their finger bones, so a glove that
    rides the hand bone alone cannot hold anything the way the game does: its
    fingers go wherever a wrist goes and never close round a weapon. A glove
    vertex is given to the two nearest bones of *its own* finger, so the weight
    changes smoothly along that finger instead of reaching across to the one
    beside it.

    The measure is the vertex's own finger, not Halo's hand. A glove's fingers do
    not reach as far along Halo's arm as Halo's own do, so a measure taken from
    the wrist left the half of every glove finger nearest the knuckle on the hand
    bone while the rest curled: the bend collected in a single loop and the
    knuckles creased. Measured along the finger itself, the weight rises from the
    knuckle outwards over the first part of the finger, and the palm - which lies
    behind the knuckle - stays on the hand bone. That is also how the thumb is
    found, which is why it no longer needs a rule of its own: it sits beside the
    wrist and never crosses the knuckle line, so a hand-long measure put its whole
    guard behind that line and it did not move with the thumb at all.

    The weight fades out where the finger is no nearer than the hand bone, which
    keeps the palm and a knuckle plate where they belong, and a glove that is one
    surface across two fingers shares the weight between both there instead of
    picking one and tearing the joining skin.

    Returns (grip, shares): `grip` is how much of the vertex belongs to the
    fingers at all and `shares` divides that between its finger's bones. None
    when the rig has no hand to measure.
    """
    span = hand_span(armature_fp, side)
    chains = finger_chains(armature_fp, side)
    if span is None or not chains:
        return None
    near_chain = []
    for key, entries in chains.items():
        gap = min(point_segment_distance(point, first, second)
                  for _name, first, second, _flat in entries)
        near_chain.append((gap, key))
    near_chain.sort()
    gap, key = near_chain[0]
    entries = chains[key]
    # A glove is often one surface across two fingers rather than two separate
    # ones: the Marine's whole glove is a single 226-vertex skin, and the skin
    # between its index and middle fingertips belongs to both. Choosing one
    # finger there tore that joining web in two when the fingers curled apart,
    # so the weight is shared between the two nearest fingers in proportion to
    # how close it is to each. The fall-off with distance is steep enough that a
    # vertex in the middle of a finger is its own finger's, and a switch at a
    # distance would itself be a step in the weight, so there is no switch.
    reached = near_chain[:2]
    shares = {}
    for chain_gap, chain_key in reached:
        if chain_key == "thumb":
            # A thumb plate is weighted by where it lies along its chain, not by
            # which bone happens to be nearest - see chain_along.
            weights = chain_along(point, chains["thumb"])
        else:
            near = sorted((point_segment_distance(point, first, second), name)
                          for name, first, second, _flat in chains[chain_key])
            weights = [(1.0 / ((reach + 0.3) ** power), name)
                       for reach, name in near[:influences]]
        total = sum(weight for weight, _name in weights)
        if total <= 0.0:
            continue
        # No cutoff between fingers, only a fall-off: a switch at a distance
        # would itself be a step in the weight, and the skin joining two
        # fingers has to pass smoothly from one to the other.
        pull = 1.0 / ((chain_gap + 0.3) ** power)
        for weight, name in weights:
            shares[name] = shares.get(name, 0.0) + pull * weight / total
    total = sum(shares.values())
    if total <= 0.0:
        return None
    shares = {name: weight / total for name, weight in shares.items()}
    # A finger's own bones are all that is left worth writing once the next
    # finger's share is under a fiftieth: it moves the skin by less than the
    # mesh's own tolerance and only clutters the groups.
    kept = {name: weight for name, weight in shares.items() if weight >= 0.02}
    if kept:
        total = sum(kept.values())
        shares = {name: weight / total for name, weight in kept.items()}
    wrist = getattr(getattr(armature_fp, "data", None), "bones", None)
    wrist = wrist.get("frame %s wriste" % side) if wrist is not None else None
    if wrist is None:
        return None
    hand_gap = point_segment_distance(
        point, armature_fp.matrix_world @ wrist.head_local,
        armature_fp.matrix_world @ wrist.tail_local)
    if gap >= hand_gap:
        return 0.0, shares
    base = entries[0][1]
    tip = entries[-1][2]
    stretch = [tip[i] - base[i] for i in range(3)]
    reach = math.sqrt(sum(value * value for value in stretch))
    if reach <= 1e-6:
        return None
    along = sum((point[i] - base[i]) * stretch[i]
                for i in range(3)) / (reach * reach)
    ease = min(1.0, max(0.0, along / 0.45))
    won = (hand_gap - gap) / max(hand_gap, 1e-6)
    hold = min(1.0, max(0.0, won / 0.5))
    grip = (ease * ease * (3.0 - 2.0 * ease)
            * hold * hold * (3.0 - 2.0 * hold))
    return grip, shares


def shell_faces(mesh):
    """The model's own pieces: faces joined to each other through shared verts.

    An avatar mesh is a bag of separate shells - a sleeve, a bracer, a pauldron
    - so a shell is the smallest thing that can be taken or left whole.
    """
    parent = {}

    def find(index):
        root = index
        while parent.setdefault(root, root) != root:
            root = parent[root]
        while parent[index] != root:
            parent[index], index = root, parent[index]
        return root

    for polygon in mesh.polygons:
        first = find(polygon.vertices[0])
        for other in polygon.vertices[1:]:
            root = find(other)
            if root != first:
                parent[root] = first
    pieces = {}
    for polygon in mesh.polygons:
        pieces.setdefault(find(polygon.vertices[0]), []).append(polygon)
    return list(pieces.values())


def vertex_weights(object_data):
    """Every vertex's bone weights, by bone name."""
    names = {group.index: group.name for group in object_data.vertex_groups}
    weights = {}
    for vertex in object_data.data.vertices:
        per = {}
        for entry in vertex.groups:
            if entry.weight > 0.0:
                name = names[entry.group]
                per[name] = per.get(name, 0.0) + entry.weight
        weights[vertex.index] = per
    return weights


def band_weights(object_data, armature, band=None):
    """Which bones may bend a vertex: only the pair across a joint it stands at.

    An arm bends at the shoulder, the elbow and the wrist, and nowhere else. A
    vertex that blends two bones while standing well away from the joint those
    bones share is a vertex that bends the mesh mid-limb, and no animation and no
    weapon pose can look right when the mesh bends where the skeleton has no
    joint. So a vertex like that is given the one bone it rides most.

    A vertex standing at the joint keeps both bones, because that is where a bend
    belongs - and only bones that actually meet at a joint may share it, so a
    chest point can never carry a share of the hand.

    Weights only; no vertex moves.
    """
    if band is None:
        band = PLATE_BAND          # one band for the whole tool, see hold_the_plates
    segments = bone_segments(armature)
    names = list(segments)
    raw = vertex_weights(object_data)
    if not names:
        return raw
    family = bone_family(armature, names)
    world = object_data.matrix_world
    joints = {}

    def shared(one, two):
        """The joint two bones have in common, or None when they do not meet."""
        key = (one, two) if one < two else (two, one)
        if key not in joints:
            gap, joint = min(((a - b).length, (a + b) / 2.0)
                             for a in segments[one] for b in segments[two])
            joints[key] = (joint, gap)
        return joints[key]

    kept = {}
    for index, per in raw.items():
        ranked = sorted(per.items(), key=lambda pair: -pair[1])
        if len(ranked) < 2:
            kept[index] = per
            continue
        point = world @ object_data.data.vertices[index].co
        mine = {ranked[0][0]: ranked[0][1]}
        for name, weight in ranked[1:]:
            if name not in (family.get(ranked[0][0]) or ()):
                continue                  # not the far side of a joint
            joint, gap = shared(ranked[0][0], name)
            if gap > 1e-3:
                continue                  # the bones do not meet at all
            # The shoulder seam is a deliberate fold over SHOULDER_SEAM units
            # of sleeve, so the collar bone keeps its share there; every other
            # joint keeps the one band.
            reach = band
            pair = (ranked[0][0], name)
            if (any("clavicle" in one for one in pair)
                    and any(one.endswith("upperarm") for one in pair)):
                reach = max(band, SHOULDER_SEAM)
            if (point - joint).length <= reach:
                mine[name] = weight
        total = sum(mine.values()) or 1.0
        kept[index] = {name: weight / total for name, weight in mine.items()}
    return kept


def plate_bone(object_data, segments, children, indexes, tally):
    """Which bone carries one plate: the bone its own middle hangs on.

    A plate is one piece of armour and rides one bone, and which bone is a
    question about where the plate *is*, not about how its vertices happened to
    be counted. Counting them is what put a mirrored pair of pads on different
    bones - a left arm that came down beside a right arm that stayed out.

    The middle of the plate answers it - and it answers for the arm the plate is
    strapped to, not for the girdle bone beside it: a pauldron wraps around the
    shoulder, so it is about as near the clavicle as the upper arm, and the
    clavicle barely turns. A plate lying along the next bone up the chain is
    given that bone, so it comes down with the arm it is part of. Only bones the
    plate already rides, or the bones they carry, are candidates - so a chest
    plate can never be handed to a hand.
    """
    if not segments:
        return max(sorted(tally.items()), key=lambda pair: pair[1])[0]
    matrix = object_data.matrix_world
    points = object_data.data.vertices
    middle = Vector((0.0, 0.0, 0.0))
    for index in indexes:
        middle += matrix @ points[index].co
    middle /= max(len(indexes), 1)
    candidates = set(name for name in tally if name in segments)
    for name in list(candidates):
        candidates.update(child for child in children.get(name) or () if child in segments)
    if not candidates:
        return max(sorted(tally.items()), key=lambda pair: pair[1])[0]

    def gap(name):
        head, tail = segments[name]
        return point_segment_distance(middle, head, tail)

    ridden = min(sorted(candidates), key=gap)
    # A shoulder pad wraps *around* the joint, so its middle is about as near the
    # clavicle as it is the upper arm - and the clavicle barely turns, so the pad
    # is left standing out sideways while the arm comes down under it. A plate
    # that lies along the bone past this one belongs to that bone: it is the arm
    # it is strapped to. Only a plate that sits off the end of the next bone, or
    # much further from it, stays where the nearest bone put it.
    for _step in range(2):
        best = None
        for child in sorted(children.get(ridden) or ()):
            if child not in candidates or child not in segments:
                continue
            head, tail = segments[child]
            axis = tail - head
            if axis.length_squared < 1e-12:
                continue
            how_far = (middle - head).dot(axis) / axis.length_squared
            if how_far < -0.10 or how_far > 1.05:
                continue
            distance = gap(child)
            if distance > max(gap(ridden) * 1.6, gap(ridden) + 0.5):
                continue
            if best is None or distance < best[0]:
                best = (distance, child)
        if best is None:
            break
        ridden = best[1]
    return ridden


def single_bone_rides(object_data, armature):
    """Which bone each vertex rides on its own, and which must keep its blend.

    A gbxmodel vertex may ride two nodes and Halo blends them linearly. That is
    right for fabric and wrong for metal: the seventy-nine degrees between the
    avatar's arms-out pose and Halo's arms-down one is far too much for a linear
    blend, which at that angle does not bend the joint, it crushes it - the elbow
    that looked deformed. The same blend is what twists a sleeve the moment the
    game plays an animation.

    So every PLATE rides exactly one bone. A shell small enough to be one piece
    of armour takes the bone most of it already rides, and the whole plate then
    travels rigidly: not one edge inside it can change length, in this pose or in
    any animation Halo plays. A plate is metal; it does not bend.

    A skin shell is too big to be one plate, and it is the fabric under and
    between the plates, which is meant to fold where a joint is. Its vertices
    keep the blend the skinning gave them and are reported as "" here.

    Returns {vertex index: bone name}, "" for skin, and None for a vertex no
    bone claimed - the caller gives those the bone whose segment is nearest.
    """
    if not armature or not armature.data.bones:
        return {}
    known = {bone.name for bone in armature.data.bones}
    rides = {}
    for index, per in vertex_weights(object_data).items():
        best, best_weight = None, -1.0
        for name, weight in per.items():
            if name in known and weight > best_weight:
                best, best_weight = name, weight
        rides[index] = best
    matrix = armature.matrix_world
    segments = {bone.name: (matrix @ bone.head_local, matrix @ bone.tail_local)
                for bone in armature.data.bones if bone.name in known}
    _parent, children = bone_tree(armature, list(segments))
    plates = {}
    pieces = []
    shells = 0
    for piece in shell_faces(object_data.data):
        if not piece:
            continue
        indexes = set()
        for polygon in piece:
            indexes.update(polygon.vertices)
        if len(indexes) > SHELL_SINGLE_BONE_MAX:
            continue          # fabric, not a plate: it folds at its joints
        tally = {}
        for index in indexes:
            name = rides.get(index)
            if name:
                tally[name] = tally.get(name, 0) + 1
        if not tally:
            continue
        bone = plate_bone(object_data, segments, children, indexes, tally)
        middle = matrix @ (sum((object_data.data.vertices[index].co
                                for index in indexes), Vector((0.0, 0.0, 0.0)))
                           / max(len(indexes), 1))
        pieces.append((indexes, bone, middle))
        shells += 1
    # Plates that touch each other move together. A pad whose neighbours all ride
    # the arm is a pad the arm carries, whatever its own middle happens to be
    # nearest - and a pad left on the girdle while the arm goes down is exactly
    # the plate that hangs out sideways. Only a child bone may be adopted this
    # way, so the pull is outward along a limb and never up one.
    for _round in range(2):
        adopt = {}
        for indexes, bone, middle in pieces:
            votes = {}
            for _other, their_bone, their_middle in pieces:
                if their_bone == bone:
                    continue
                if (their_middle - middle).length > PLATE_TOUCH:
                    continue
                votes[their_bone] = votes.get(their_bone, 0) + 1
            onward = [(count, name) for name, count in votes.items()
                      if name in (children.get(bone) or ())
                      and count >= max(votes.get(bone, 0) + 2, 2)]
            if onward:
                adopt[id(indexes)] = max(onward)[1]
        if not adopt:
            break
        pieces = [(indexes, adopt.get(id(indexes), bone), middle)
                  for indexes, bone, middle in pieces]
    for indexes, bone, _middle in pieces:
        for index in indexes:
            plates[index] = bone
    missing = [index for index, name in rides.items() if name is None]
    if missing:
        matrix = armature.matrix_world
        segments = {bone.name: (tuple(matrix @ bone.head_local),
                                tuple(matrix @ bone.tail_local))
                    for bone in armature.data.bones}
        points = object_data.data.vertices
        for index in missing:
            point = tuple(points[index].co)
            rides[index] = min(segments, key=lambda name: segment_distance(
                point, segments[name][0], segments[name][1]))
        log("%s: %d vertex(es) rode no bone - the nearest bone carries each of "
            "them" % (object_data.name, len(missing)))
    for index in rides:
        if index in plates:
            rides[index] = plates[index]
        elif rides[index]:
            rides[index] = ""          # skin: keep the blend
    # How many plates were given one bone, for the report line.
    object_data["whole_pieces"] = shells
    return rides


def single_bone_weights(object_data, armature):
    """Make every plate ride one node at weight 1.0, and leave the skin alone.

    This is the shape guarantee, and it is a guarantee rather than a hope: a
    plate with one node on every vertex has nothing for the engine to blend, so
    no animation it can play has a way to bend, shear or twist that plate. The
    skin keeps its blend, because fabric is meant to fold where a joint is.
    """
    rides = single_bone_rides(object_data, armature)
    if not rides:
        return None
    # The shipped skin too: two bones only across a joint the vertex stands at.
    weights = band_weights(object_data, armature)
    for group in list(object_data.vertex_groups):
        object_data.vertex_groups.remove(group)
    made = {}

    def give(index, name, weight):
        group = made.get(name)
        if group is None:
            group = object_data.vertex_groups.new(name=name)
            made[name] = group
        group.add([index], weight, "REPLACE")

    plates = 0
    skin = 0
    for index, bone in sorted(rides.items()):
        if bone:
            give(index, bone, 1.0)
            plates += 1
        else:
            skin += 1
            per = weights.get(index) or {}
            total = sum(per.values()) or 1.0
            for name, weight in sorted(per.items()):
                give(index, name, weight / total)
    # What rides what, bone by bone, because a plate on the wrong bone looks
    # exactly like a broken arm - and a mirrored pair that disagrees is the one
    # thing a number can show that a picture cannot.
    counts = {}
    for bone in rides.values():
        if bone:
            counts[bone] = counts.get(bone, 0) + 1
    chain = sorted((name, count) for name, count in counts.items()
                   if "arm" in name.lower() or "hand" in name.lower()
                   or "clavicle" in name.lower())
    if chain:
        log("%s: plates on the arm chain - %s"
            % (object_data.name, ", ".join("%s %d" % pair for pair in chain)))
    return ("%d plate vertex(es) on one node each (%d plate(s) over %d bone(s)); "
            "%d fabric vertex(es) blend only across a joint they stand at - a "
            "plate cannot bend or twist in any pose, and the mesh cannot fold "
            "where the skeleton has no joint"
            % (plates, object_data.get("whole_pieces") or 0, len(made),
               skin))


def inside_out(faces, coords, slot):
    """Whether a shell's faces turn their backs on the shell's own middle.

    A sleeve or a glove that is inside out shows its own backfaces to the world,
    which read as blank, and lighting falls on it from the inside. Its faces
    point at the middle of the piece instead of away from it, and that is what
    this measures: a shell the item had the right way round is left exactly as
    it was. A flat plate has no middle to point at or away from - every face
    sits square to the middle, neither in nor out - so it is never flipped on a
    guess, which would hide the side a person is meant to see.
    """
    total = [0.0, 0.0, 0.0]
    seen = 0
    for polygon in faces:
        for index in polygon.vertices:
            point = coords[slot[index]]
            for axis in range(3):
                total[axis] += point[axis]
            seen += 1
    if not seen:
        return False
    middle = [value / seen for value in total]
    inward = counted = 0
    for polygon in faces:
        loop = [coords[slot[index]] for index in polygon.vertices]
        if len(loop) < 3:
            continue
        first = [loop[0][axis] - loop[1][axis] for axis in range(3)]
        second = [loop[0][axis] - loop[2][axis] for axis in range(3)]
        normal = [first[1] * second[2] - first[2] * second[1],
                  first[2] * second[0] - first[0] * second[2],
                  first[0] * second[1] - first[1] * second[0]]
        centre = [sum(point[axis] for point in loop) / len(loop)
                  for axis in range(3)]
        out = [centre[axis] - middle[axis] for axis in range(3)]
        scale = (math.sqrt(sum(value * value for value in normal))
                 * math.sqrt(sum(value * value for value in out)))
        if scale < 1e-9:
            continue
        counted += 1
        if sum(normal[axis] * out[axis] for axis in range(3)) < -0.3 * scale:
            inward += 1
    return counted >= 4 and inward >= 0.8 * counted


def glove_of(place, point):
    """Whether a vertex of one side is part of its glove: past the wrist.

    `side_carry` already finds the line where the sleeve stops and the hand
    starts, because it measures and places the glove from there. The finger
    check draws its line in the same place rather than guessing a second one.
    """
    if place is None or place.get("cuff") is None:
        return False
    return sum((point[axis] - place["shoulder"][axis]) * place["axis"][axis]
               for axis in range(3)) > place["cuff"]


def finger_room(coords, slot, gloves, armature_fp):
    """How far Halo's finger bones end inside the carried gloves, in units.

    A glove's fingers ride Halo's own finger bones, so those bones have to be
    inside the glove: a glove whose end stops short of a bone tip leaves the
    bone standing out of the end of a finger, which reads as a hand that does
    not line up with the rig however well the arm was carried.

    `gloves` holds the glove's own vertices per side - what `glove_of` says is
    past the wrist - and never the whole arm. A sleeve, a cuff or a bracer runs
    further along the arm than the hand does, so measured over the whole side a
    long bracer would report room the glove does not have, and a glove that
    stopped short of Halo's fingers would look covered by the sleeve behind it.
    Answers (worst gap, how many tips stand past the glove, how many tips were
    seen, how many glove verts were measured), where a negative gap is a tip
    outside the glove, or None when there is no glove to measure.
    """
    worst, outside, seen, held = None, 0, 0, 0
    for side in ("l", "r"):
        span = hand_span(armature_fp, side)
        indices = gloves.get(side) or []
        if span is None or not indices:
            continue
        points = [Vector(coords[slot[index]]) for index in indices]
        head, axis, _length, _knuckle = span
        far = max(sum((point[i] - head[i]) * axis[i] for i in range(3))
                  for point in points)
        for _name, _first, tail in finger_bones(armature_fp, side):
            tip = sum((tail[i] - head[i]) * axis[i] for i in range(3))
            gap = far - tip
            seen += 1
            if gap < 0.0:
                outside += 1
            worst = gap if worst is None else min(worst, gap)
        held += len(points)
    if not seen:
        return None
    return worst, outside, seen, held


def _cross_dot(first, second, third):
    """(first x second) . third, without needing vector objects."""
    return ((first[1] * second[2] - first[2] * second[1]) * third[0]
            + (first[2] * second[0] - first[0] * second[2]) * third[1]
            + (first[0] * second[1] - first[1] * second[0]) * third[2])


def glove_surface(coords, slot, glove, faces):
    """The glove's own skin as triangles, each shell facing outward.

    A face belongs to the glove when all its corners are glove vertices, so a
    face reaching back up into the sleeve is left out.

    Which way a shell faces is decided for the shell as a whole, by whether most
    of its skin looks away from the shell's own middle - the reading `inside_out`
    uses. That matters here because the sign of a distance is what says inside
    or outside: a glove the item wound backwards would otherwise read every bone
    in it as outside. Deciding per triangle would be worse - the skin between
    two fingers faces across the glove rather than away from its middle, and
    flipping those faces would invent gaps in the crotches. A flat plate has no
    middle to look away from, so it keeps the winding the item gave it.
    """
    members = set(glove)
    parent = {}

    def find(index):
        root = index
        while parent.setdefault(root, root) != root:
            root = parent[root]
        while parent[index] != root:
            parent[index], index = root, parent[index]
        return root

    kept = []
    for polygon in faces:
        loop = list(polygon.vertices)
        if len(loop) < 3 or any(index not in members for index in loop):
            continue
        home = find(loop[0])
        for index in loop[1:]:
            other = find(index)
            if other != home:
                parent[other] = home
                home = find(home)
        points = [tuple(float(value) for value in coords[slot[index]])
                  for index in loop]
        triangles = [(points[0], points[first], points[first + 1])
                     for first in range(1, len(points) - 1)]
        kept.append((triangles, points, loop))
    # Grouped only once every face has been joined: a face stored under the
    # root it had at the time leaves a shell in pieces, and each piece then
    # votes on its own middle and can flip the wrong way.
    shells = {}
    for triangles, points, loop in kept:
        shells.setdefault(find(loop[0]), []).append((triangles, points))

    surface = []
    for root in sorted(shells, key=lambda key: min(
            point[0] for entry in shells[key] for point in entry[1])):
        entries = shells[root]
        triangles = [triangle for entry in entries for triangle in entry[0]]
        points = [point for entry in entries for point in entry[1]]
        middle = [sum(point[axis] for point in points) / len(points)
                  for axis in range(3)]
        facing = []
        vote = 0.0
        for a, b, c in triangles:
            side = [b[axis] - a[axis] for axis in range(3)]
            other = [c[axis] - a[axis] for axis in range(3)]
            normal = [side[1] * other[2] - side[2] * other[1],
                      side[2] * other[0] - side[0] * other[2],
                      side[0] * other[1] - side[1] * other[0]]
            centre = [(a[axis] + b[axis] + c[axis]) / 3.0 for axis in range(3)]
            reach = sum(normal[axis] * (centre[axis] - middle[axis])
                        for axis in range(3))
            vote += reach
            facing.append((a, b, c, normal, centre))
        flip = vote < 0.0
        for a, b, c, normal, centre in facing:
            length = math.sqrt(sum(value * value for value in normal))
            if length <= 1e-9:
                continue
            normal = [value / length for value in normal]
            if flip:
                normal = [-value for value in normal]
            radius = max(math.sqrt(sum((corner[axis] - centre[axis]) ** 2
                                       for axis in range(3)))
                         for corner in (a, b, c))
            surface.append((a, b, c, normal, centre, radius))
    return surface


def _segment_nearest(point, head, tail):
    """The point of one segment nearest `point`."""
    along = [tail[axis] - head[axis] for axis in range(3)]
    length_sq = sum(value * value for value in along)
    if length_sq <= 1e-12:
        return list(head)
    factor = sum((point[axis] - head[axis]) * along[axis]
                 for axis in range(3)) / length_sq
    factor = max(0.0, min(1.0, factor))
    return [head[axis] + along[axis] * factor for axis in range(3)]


def skin_gap(point, surface):
    """How far a point is from the glove's skin: outside positive, in units.

    The nearest triangle is found, not just the nearest vertex, so a coarse
    glove does not report gaps its surface does not have. The sign comes from
    that triangle's normal, which `glove_surface` turned away from the glove, so
    a bone behind the skin reads as inside however the item wound its faces.
    """
    best = None
    for a, b, c, normal, centre, radius in surface:
        reach = math.sqrt(sum((point[axis] - centre[axis]) ** 2
                              for axis in range(3))) - radius
        if best is not None and reach > best[2]:
            continue
        offset = sum((point[axis] - a[axis]) * normal[axis]
                     for axis in range(3))
        flat = [point[axis] - normal[axis] * offset for axis in range(3)]
        # Whether the projected point lands over this triangle has to be read
        # without caring which way round its corners go: a glove whose shell
        # had to be turned to face outward keeps its corners in the order it
        # was authored, and a one-sided test then calls every face a miss and
        # measures to its edges instead.
        sides = [_cross_dot([second[axis] - first[axis] for axis in range(3)],
                            [flat[axis] - first[axis] for axis in range(3)],
                            normal)
                 for first, second in ((a, b), (b, c), (c, a))]
        over = all(value >= -1e-9 for value in sides) \
            or all(value <= 1e-9 for value in sides)
        if over:
            nearest = flat
            distance = abs(offset)
        else:
            distance, nearest = None, None
            for first, second in ((a, b), (b, c), (c, a)):
                candidate = _segment_nearest(point, first, second)
                gap = math.sqrt(sum((point[axis] - candidate[axis]) ** 2
                                    for axis in range(3)))
                if distance is None or gap < distance:
                    distance, nearest = gap, candidate
        toward = [point[axis] - nearest[axis] for axis in range(3)]
        signed = distance if sum(toward[axis] * normal[axis]
                                 for axis in range(3)) >= 0.0 else -distance
        if best is None or abs(signed) < best[2]:
            best = (signed, nearest, abs(signed))
    if best is None:
        return None, None
    return best[0], best[1]


def finger_gaps(coords, slot, gloves, faces, armature_fp):
    """How far each of Halo's finger bones sits from the glove's own skin.

    One number per finger bone, in units: positive means the bone stands outside
    the glove by that much, negative means it sits inside, that far from the
    skin. Each bone is measured at its head, middle and tail and reported at the
    point that stands furthest out - the point a pose cannot hide.

    A hand-wide number cannot answer this. "The glove reaches past the farthest
    fingertip" stays true when the thumb's own bones lie outside the glove's
    thumb, because another finger reached furthest, and the thumb is the finger
    a rest pose hides. Measuring every bone against the glove's own surface
    names the thumb instead of averaging it away.

    Returns a list of {side, bone, gap} or None when there is no glove.
    """
    gaps = []
    for side in ("l", "r"):
        indices = gloves.get(side) or []
        if not indices:
            continue
        surface = glove_surface(coords, slot, indices, faces)
        if not surface:
            continue
        for name, head, tail in finger_bones(armature_fp, side):
            worst = None
            for factor in (0.0, 0.5, 1.0):
                point = [head[axis] + (tail[axis] - head[axis]) * factor
                         for axis in range(3)]
                gap, _nearest = skin_gap(point, surface)
                if gap is None:
                    continue
                worst = gap if worst is None else max(worst, gap)
            if worst is None:
                continue
            gaps.append({"side": side,
                         "bone": name[len("frame %s " % side):],
                         "gap": worst})
    return gaps or None


def arm_pieces(object_data, names=ARM_WEIGHTS, share=ARM_SHARE):
    """The item's shells that are arms, with the side and bone each rides.

    A piece joins the first-person set when most of its weight is on an upper
    arm, forearm or hand bone. Shoulder plates do not: a pauldron is worn over
    the shoulder rather than on the arm, so carried with an arm that turns about
    the joint it leaves its place on the body and stands across the arm as a
    plate that belongs to nothing. It stays on the item's body, where it is worn.
    The rule is decided per shell rather than per vertex because a vertex on
    either side of a seam would tear its piece in half; keeping shells whole also
    keeps torso plates out, since by their own weighting those are mostly on the
    spine.
    """
    weights = vertex_weights(object_data)
    pieces = []
    for faces in shell_faces(object_data.data):
        indices = {index for polygon in faces for index in polygon.vertices}
        total = sum(sum(weights[index].values()) for index in indices)
        if total <= 0.0:
            continue
        arm = sum(arm_share(weights[index]) * sum(weights[index].values())
                  for index in indices)
        if arm / total < share:
            continue
        tally = {"l": 0.0, "r": 0.0}
        bones = {}
        for index in indices:
            for name, weight in weights[index].items():
                if name in names:
                    tally["l" if " l " in name else "r"] += weight
                    ridden = SHOULDER_BONES.get(name, name)
                    bones[ridden] = bones.get(ridden, 0.0) + weight
        pieces.append({"faces": faces, "indices": indices,
                       "side": "l" if tally["l"] >= tally["r"] else "r",
                       "bone": max(bones, key=bones.get) if bones else None})
    return pieces


# The body cloth's weight gradients sit at Halo's own joints, not the avatar's:
# how far either side of each joint the hand-over runs, in mesh units. Halo's
# thigh pivots at the hip node (z 39.44 in the 19-node block), its knee at the
# calf node (22.27), its waist at spine (43.18) and its chest at spine1 (50.58).
# The avatar's own blend sat at its hip crease, 5 to 8 units below Halo's pivot,
# on a long lever - which is the sheet drawn across the thighs in a wide stance.
CLOTH_ANKLE = 1.4
CLOTH_KNEE = 2.4
CLOTH_HIP = 2.2
CLOTH_WAIST = 1.6
CLOTH_CHEST = 1.6
CLOTH_SEAM = 0.8      # |y| inside which the crotch seam rides both thighs
CLOTH_CROTCH = 3.5    # |y| past which a thigh is wholly its own side's


def the_suit_folds_at_halo_joints(object_data, armature):
    """Weight the body cloth at Halo's own joints, with one bone pair a point.

    The item's own weights blend thigh into spine across z 30..36 - the
    avatar's hip crease - and the crotch seam's centre vertex rides spine 0.68
    while the inner thigh beside it rides thigh 0.53. Halo turns a thigh about
    the hip node at z 39.44, five to eight units above that blend, so in a wide
    stance or a raised knee the blend sits on a lever: measured with Halo's own
    deformation, a 90 degree thigh swing stretched the crotch edge x8.85 and a
    half-split x6.60, the flat sheet across the thighs in the game's screenshot.

    So the one continuous piece of cloth (the suit, found as the largest welded
    piece) is weighted from where it lies against Halo's joints instead:

    * the leg chain ankle -> calf -> thigh -> pelvis -> spine -> spine1, each
      hand-over a smooth band centred on the joint the game turns (foot 6.88,
      knee 22.27, hip 39.44, spine 43.18, spine1 50.58) and wide enough that no
      edge spans much of the swing;
    * the crotch seam (|y| 0.8 and under) rides both thighs equally, widening to
      one side's thigh over the inner thigh, so the two halves of the seam
      cannot be split by the two thighs turning apart;
    * two bones per point, as Halo reads, the strongest two of the field.

    Plates are separate welded pieces and are not touched: they already ride
    one bone each. Measured over the poses the release gate runs: worst edge
    x3.25 (bar 3.9), 1 torn edge (bar 24); and over the harder poses the game
    actually plays (90 degree thigh, 120 degree knee, 45 degree spine twist)
    worst x4.32 to x4.11 on the cloth against x7.40 to x11.68 before.

    Returns the log line, or None when the rig has no biped leg chain.
    """
    mesh = getattr(object_data, "data", None)
    if mesh is None or not mesh.vertices or armature is None:
        return None
    bones = armature.data.bones

    def rest_z(name):
        bone = bones.get(name)
        return None if bone is None else (armature.matrix_world @ bone.head_local).z

    heights = {}
    for key, name in (("ankle", "bip01 l foot"), ("knee", "bip01 l calf"),
                      ("hip", "bip01 l thigh"), ("waist", "bip01 spine"),
                      ("chest", "bip01 spine1")):
        spot = rest_z(name)
        if spot is None:
            return None
        heights[key] = spot
    names = {}
    for side in ("l", "r"):
        for part in ("foot", "calf", "thigh"):
            key = "%s %s" % (side, part)
            names[key] = "bip01 " + key
    for part in ("pelvis", "spine", "spine1"):
        names[part] = "bip01 " + part
    if any(bones.get(name) is None for name in names.values()):
        return None

    world = object_data.matrix_world
    welded = {}
    where = []
    places = []
    for vertex in mesh.vertices:
        co = world @ vertex.co
        key = (int(round(co.x * 50.0)), int(round(co.y * 50.0)),
               int(round(co.z * 50.0)))
        slot = welded.setdefault(key, len(welded))
        where.append(slot)
        if len(places) <= slot:
            places.append((co.x, co.y, co.z))
    # The sleeves touch the suit at the shoulder, and at the hip the hanging
    # hand lies on the trouser, so a weld that ignores the bones fuses them into
    # the cloth piece. This pass then handed a sleeve to the spine and a glove
    # to the thigh (measured on v371: the glove read l thigh 1.00 and the whole
    # forearm carried no arm bone at all, so the arm hung at the side through
    # every pose). An arm point is not cloth: it is skinned along its own arm's
    # chain after this pass, so the weld does not join through it and the cloth
    # fold leaves it alone.
    carried = vertex_weights(object_data)
    is_arm = []
    for index in range(len(mesh.vertices)):
        ride = carried.get(index) or {}
        leading = max(ride, key=ride.get) if ride else ""
        is_arm.append(leading.endswith(("upperarm", "forearm", "hand")))
    parent = list(range(len(welded)))

    def find(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for edge in mesh.edges:
        if is_arm[edge.vertices[0]] or is_arm[edge.vertices[1]]:
            continue
        first, second = find(where[edge.vertices[0]]), find(where[edge.vertices[1]])
        if first != second:
            parent[second] = first
    pieces = {}
    for slot in range(len(welded)):
        pieces.setdefault(find(slot), []).append(slot)
    if not pieces:
        return None
    cloth = max(pieces.values(), key=len)

    def smoothshare(t):
        if t <= 0.0:
            return 0.0
        if t >= 1.0:
            return 1.0
        return t * t * (3.0 - 2.0 * t)

    def ramp(z, centre, half):
        if half <= 0.0:
            return 1.0 if z >= centre else 0.0
        return smoothshare((z - (centre - half)) / (2.0 * half))

    def cloth_weights(x, y, z):
        t_ank = ramp(z, heights["ankle"], CLOTH_ANKLE)
        t_knee = ramp(z, heights["knee"], CLOTH_KNEE)
        t_hip = ramp(z, heights["hip"], CLOTH_HIP)
        foot = 1.0 - t_ank
        calf = t_ank * (1.0 - t_knee)
        thigh = t_knee * (1.0 - t_hip)
        pelvis = 1.0 - foot - calf - thigh
        side, other = ("l", "r") if y >= 0.0 else ("r", "l")
        if abs(y) <= CLOTH_SEAM:
            own_side = 0.5
        else:
            own_side = 0.5 + 0.5 * smoothshare(
                (abs(y) - CLOTH_SEAM) / (CLOTH_CROTCH - CLOTH_SEAM))
        held = {names["%s foot" % side]: foot,
                names["%s calf" % side]: calf,
                names["%s thigh" % side]: thigh * own_side,
                names["%s thigh" % other]: thigh * (1.0 - own_side),
                names["pelvis"]: pelvis}
        low = ramp(z, heights["waist"], CLOTH_WAIST)
        high = ramp(z, heights["chest"], CLOTH_CHEST)
        waist = pelvis * low
        chest = waist * high
        held[names["pelvis"]] = pelvis * (1.0 - low)
        held[names["spine"]] = waist * (1.0 - high)
        held[names["spine1"]] = chest
        ranked = sorted(((value, name) for name, value in held.items()
                         if value > 1e-6), reverse=True)[:2]
        total = sum(value for value, _name in ranked) or 1.0
        return {name: value / total for value, name in ranked}

    # A position weld can pull a stray sliver in beside the cloth - the sleeve's
    # back at the elbow is three points of its own and one of them once landed
    # in the cloth and took the waist's blend. A shell (the mesh's own edges)
    # belongs to the cloth only when most of its points do.
    cloth_set = set(cloth)
    shell = list(range(len(mesh.vertices)))

    def shell_of(index):
        while shell[index] != index:
            shell[index] = shell[shell[index]]
            index = shell[index]
        return index

    for edge in mesh.edges:
        first, second = shell_of(edge.vertices[0]), shell_of(edge.vertices[1])
        if first != second:
            shell[second] = first
    counted = {}
    for index in range(len(mesh.vertices)):
        root = shell_of(index)
        whole, inside = counted.get(root, (0, 0))
        counted[root] = (whole + 1, inside + (1 if where[index] in cloth_set else 0))
    kept = {root for root, (whole, inside) in counted.items() if inside * 2 >= whole}
    verts = [index for index in range(len(mesh.vertices))
             if shell_of(index) in kept and where[index] in cloth_set
             and not is_arm[index]]
    rides = {where[index]: cloth_weights(*places[where[index]]) for index in verts}
    groups = {group.name: group for group in object_data.vertex_groups}
    bone_names = set(names.values())
    touched = 0
    for index in verts:
        slot = where[index]
        ride = rides.get(slot)
        if not ride:
            continue
        touched += 1
        # Every bone the arriving weights put on the point goes: the cloth's
        # share replaces them, it does not add to them. Removing only the bones
        # the cloth itself names left the hand, forearm and collar weights in
        # place (measured on v371: 1,234 cloth points summed to 2.0, and the 21
        # the arm pass never revisited kept a chest bone on top of a collar and
        # an upper arm - the flat fins off the shoulders at 80 degrees).
        for group in object_data.vertex_groups:
            group.remove([index])
        for name, share in ride.items():
            group = groups.get(name)
            if group is None:
                group = object_data.vertex_groups.new(name=name)
                groups[name] = group
            group.add([index], share, "REPLACE")
    if not touched:
        return None
    return ("%d cloth point(s) fold at Halo's own joints - knee %.1f, hip %.1f, "
            "waist %.1f, chest %.1f units either side, crotch seam on both "
            "thighs for |y| under %.1f (two bones a point)"
            % (touched, CLOTH_KNEE, CLOTH_HIP, CLOTH_WAIST, CLOTH_CHEST,
               CLOTH_SEAM))


def arm_region(object_data, armature=None, armature_fp=None, names=ARM_WEIGHTS):
    """The item's own arms, as a separate object, for Halo's first-person set.

    Halo's first-person view is a different model from the body: the biped ends
    at a hand with no fingers, and the arms the player sees holding a weapon are
    their own mesh on their own skeleton. The item already carries arm geometry
    - sleeves, gauntlets, or the base body's bare arms - so the second set is
    cut from that mesh by the bones it is already bound to rather than modelled
    again. Positions, faces, UVs, materials and weights all travel across, so
    the arms keep the item's colours and shading and can be exported or merged
    as they stand.

    The arms are carried onto Halo's own first-person rig, which holds them
    straight out in its rest pose. The carry is one similarity per side,
    measured from the arm's own mesh: its long axis onto Halo's arm bones, its
    length laid along them, and its own glove shifted onto Halo's own hand. The
    whole side moves as one - sleeve, glove and every plate worn on them - so it
    keeps its shape exactly and cannot tear, and its groups are renamed to that
    rig's bones with its own weights travelling across. Nothing is re-modelled
    and nothing is re-skinned.
    A hand item never gets here - it rides its hand bone whole.

    Returns (arms object, armature it rides), or (None, None) when the item has
    no geometry on an arm bone - a hat is not an arm, and inventing one would
    only be a second wrong file.
    """
    mesh = object_data.data
    if not mesh.polygons:
        return None, None
    weights = vertex_weights(object_data)
    pieces = arm_pieces(object_data, names)
    if not pieces:
        log("%s: no shell is mostly on the arms, so there is no arm to cut"
            % object_data.name)
        return None, None

    world = object_data.matrix_world
    # Each side's own arm, as the mesh holds it, then the turn that lays it on
    # Halo's arm. Measured from the mesh rather than from the bones: the item is
    # modelled in the avatar's pose and the bones are Halo's, so the two can
    # disagree about which way an arm points.
    side_points = {"l": [], "r": []}
    side_weights = {"l": [], "r": []}
    # The arm itself is the side's biggest shell - a sleeve, or the body's own
    # arm. A pad is measured from that, not the other way round.
    sleeve = {}
    for piece in pieces:
        for index in piece["indices"]:
            side_points[piece["side"]].append(world @ mesh.vertices[index].co)
            side_weights[piece["side"]].append(weights[index])
        if (piece["side"] not in sleeve
                or len(piece["indices"]) > len(sleeve[piece["side"]]["indices"])):
            sleeve[piece["side"]] = piece
    # Which way Halo's own hand lies on each side, and its own hand's skin.
    # Measured once per side, from the arm mesh the rig file ships.
    flat, hands = {}, {}
    for side in ("l", "r"):
        flat[side], hands[side] = halo_hand(armature_fp, side)
    carry = {side: side_carry(armature, armature_fp, side, points,
                              side_weights[side],
                              middle=[world @ mesh.vertices[index].co
                                      for index in sleeve[side]["indices"]],
                              hand_flat=flat[side],
                              hand_cloud=hands[side])
             for side, points in side_points.items() if points}
    if not any(carry.values()):
        log("no arm axis could be measured: the arms keep the biped's placement")
    left = [value.get("fit_left") for value in carry.values()
            if value and value.get("fit_left") is not None]
    fit_left = max(left) if left else None

    mapping = {}
    if armature_fp is not None:
        for source in ARM_BONES:
            target = FP_BONES.get(source)
            if target and armature_fp.data.bones.get(target) is not None:
                mapping[source] = target

    home, side_of = {}, {}
    # Only the glove's own vertices are measured against Halo's fingers, so
    # they are collected here, from the same wrist line the carry placed the
    # glove by. The sleeve and a bracer are left out of that check.
    gloves = {"l": [], "r": []}
    for piece in pieces:
        for index in piece["indices"]:
            home[index] = piece["bone"]
            side_of[index] = piece["side"]
    order = sorted(home)
    slot = {index: position for position, index in enumerate(order)}
    coords = []
    carried = {}
    finals = {}
    moved_points = {}
    moved_verts = 0
    moved_worst = 0.0
    for index in order:
        point = world @ mesh.vertices[index].co
        moved = point
        place = carry.get(side_of[index])
        if place is None:
            coords.append((float(point[0]), float(point[1]), float(point[2])))
        else:
            moved = place_arm(place, point)
            coords.append(moved)
            if glove_of(place, point):
                gloves[side_of[index]].append(index)
            step = math.sqrt(sum((moved[axis] - point[axis]) ** 2
                                 for axis in range(3)))
            if step > 1e-6:
                moved_verts += 1
                moved_worst = max(moved_worst, step)
        moved_points[index] = moved

    # The arm bends only at its joints and the glove's fingers ride their own
    # chains. This replaces every weight the arm came in with - the avatar's
    # 0.6/0.4 upper-arm/forearm blend, its hand-less glove and the first-person
    # bone names those were carried on - so it runs last.
    reweighed = {}
    if armature_fp is not None and moved_points:
        reweighed = the_arm_bends_only_at_its_joints(
            finals, moved_points, side_of, order, pieces, armature_fp)

    for index in order:
        per = finals.get(index)
        if not per:
            continue
        total = sum(per.values())
        if total <= 0.0:
            continue
        for name, weight in per.items():
            carried.setdefault(name, []).append((slot[index], weight / total))

    if reweighed:
        log("first-person arm weights: %s point(s) - the upper arm on the upper "
            "arm bone, the forearm on the forearm, the wrist on the wriste and "
            "every glove finger on its own chain; each joint's turn is shared "
            "over %.1f units either side of it"
            % (", ".join("%s side %d" % (side, reweighed[side])
                         for side in ("l", "r") if side in reweighed),
               max(ELBOW_BAND, WRIST_BAND)))
    for side in sorted(carry):
        place = carry[side]
        if place is not None:
            log("%s arm: one turn, scaled x%.2f, %s"
                % (side, place["scale"],
                   "its glove centred on Halo's own hand"
                   if place.get("anchor") == "hand"
                   else "its sleeve centred on Halo's bone"))
            if place.get("glove") == "flat":
                log("%s arm: its glove turned %.0f degrees about the arm, so its "
                    "own flat lies in Halo's hand" % (side, place["twist"]))
            elif place.get("glove") == "round":
                log("%s arm: its glove is too round to say which way round it "
                    "goes, so it keeps the roll the item gave it" % side)

    faces, flips = [], []
    turned_out = 0
    for piece in pieces:
        flip = inside_out(piece["faces"], coords, slot)
        if flip:
            turned_out += 1
        faces.extend(piece["faces"])
        flips.extend([flip] * len(piece["faces"]))
    if turned_out:
        log("%d shell(s) of %s were inside out and are written the right way "
            "round, so their backs are not blank" % (turned_out, object_data.name))
    copy = bpy.data.meshes.new("%s arms" % mesh.name)
    copy.from_pydata(coords, [],
                     [tuple(slot[index] for index in
                            (reversed(polygon.vertices) if flip
                             else polygon.vertices))
                      for polygon, flip in zip(faces, flips)])
    copy.update()
    for material in mesh.materials:
        copy.materials.append(material)
    for position, polygon in enumerate(faces):
        copy.polygons[position].material_index = polygon.material_index
        copy.polygons[position].use_smooth = polygon.use_smooth
    # from_pydata builds its loops in face order and each face's vertex order,
    # which is the same order the source polygons' loop_indices are in.
    old_loops = [index for polygon, flip in zip(faces, flips)
                 for index in (reversed(polygon.loop_indices) if flip
                               else polygon.loop_indices)]
    for layer in mesh.uv_layers:
        target = copy.uv_layers.new(name=layer.name)
        for position, loop_index in enumerate(old_loops):
            target.data[position].uv = layer.data[loop_index].uv
    arms = bpy.data.objects.new("%s arms" % object_data.name, copy)
    if fit_left is not None:
        arms["fit_angle"] = fit_left
        log("the fit left %.2f deg on the sleeve, by its own measure" % fit_left)
    bpy.context.scene.collection.objects.link(arms)
    for name, pairs in carried.items():
        group = arms.vertex_groups.new(name=name)
        for position, weight in pairs:
            group.add([position], weight, "REPLACE")
    # Carried onto the first-person rig when the frames exist, so the object
    # rides Halo's own arms skeleton; otherwise it stays on the biped, which is
    # where its weights already put it.
    holder = armature_fp if mapping else armature
    if holder is not None:
        arms.parent = holder
        arms.matrix_parent_inverse = holder.matrix_world.inverted()
        modifier = arms.modifiers.new(name="Armature", type="ARMATURE")
        modifier.object = holder
    # Written onto the object as well as the log: the .blend then says what was
    # done to it, and a file that was made by an older build has nothing here.
    arms["carried_verts"] = moved_verts
    arms["carried_units"] = moved_worst
    arms["build"] = BUILD
    arms["version"] = VERSION
    arms["on_rig"] = bool(moved_verts)
    # A vertex carried by the wrong bone tears the shell it belongs to. Distance
    # from the bones is no use for that - a pauldron is legitimately far from
    # them - so this compares every edge with the length it had before, which
    # only a torn or flung shell changes.
    torn, torn_worst, seen = 0, 1.0, 0
    for piece in pieces:
        for polygon in piece["faces"]:
            loop = list(polygon.vertices)
            for first, second in zip(loop, loop[1:] + loop[:1]):
                if first not in slot or second not in slot:
                    continue
                was = (object_data.matrix_world @ mesh.vertices[first].co
                       - object_data.matrix_world @ mesh.vertices[second].co).length
                if was <= 1e-6:
                    continue
                now = (Vector(coords[slot[first]])
                       - Vector(coords[slot[second]])).length
                seen += 1
                ratio = max(now / was, was / max(now, 1e-6))
                torn_worst = max(torn_worst, ratio)
                if ratio > 3.0:
                    torn += 1
    arms["torn_edges"] = torn
    arms["torn_worst"] = torn_worst
    if torn:
        log("%d of %d edge(s) stretched more than 3x (worst x%.1f) - the shell "
            "was torn by the carry" % (torn, seen, torn_worst))
    fit = arm_fit([Vector(point) for point in coords], armature_fp, arms)
    if fit is not None:
        arms["fit_mean"] = fit[0]
        arms["fit_worst"] = fit[1]
        log("fit to Halo's own arms: mean %.2f, worst %.2f units" % fit)
    # The angle, measured by a rule the fit does not use, so a run says what
    # the arm actually looks like instead of what the fit aimed at.
    angles = sleeve_angle(arms, armature_fp)
    if angles:
        arms["sleeve_angles"] = ", ".join(
            "%s %.2f" % (side, value) for side, value in sorted(angles.items()))
        arms["sleeve_angle_worst"] = max(angles.values())
        log("sleeve angle vs Halo's own arm (widest direction, not the fit's "
            "rule): %s deg" % arms["sleeve_angles"])
    ends = sleeve_angle(arms, armature_fp, rule="ends")
    if ends:
        arms["sleeve_ends"] = ", ".join(
            "%s %.2f" % (side, value) for side, value in sorted(ends.items()))
        log("sleeve angle vs Halo's own arm (line between the ends): %s deg"
            % arms["sleeve_ends"])
    # The glove's fingers ride Halo's finger bones, so those bones have to be
    # inside the glove. This is the check a person makes in the viewport: bones
    # standing out of the fingertips mean the arm stopped short of the hand.
    room = finger_room(coords, slot, gloves, armature_fp) \
        if armature_fp is not None else None
    if room is not None:
        arms["finger_room"] = room[0]
        arms["finger_outside"] = room[1]
        arms["finger_glove"] = room[3]
        if room[1]:
            log("fingers: %d of Halo's %d finger bone tip(s) stand past the "
                "glove (%.2f units short) - the glove is shorter than the hand"
                % (room[1], room[2], -room[0]))
        else:
            log("fingers: the glove reaches %.2f units past Halo's farthest "
                "finger bone tip (%d glove vert(s), measured on the glove "
                "only)" % (room[0], room[3]))
    elif armature_fp is not None:
        # Nothing past the wrist means nothing to check: saying so is better
        # than reporting the sleeve's reach as if it were a hand.
        arms["finger_glove"] = 0
        log("fingers: no glove past the wrist to measure, so the finger bones "
            "were not checked")
    # Every finger bone against the glove's own skin. The line above answers
    # "does the glove reach past Halo's fingers"; this answers "is each finger
    # of Halo's skeleton inside its own finger of the glove", which is the one
    # a thumb sitting outside its glove can fail while the other passes.
    gaps = finger_gaps(coords, slot, gloves,
                       [polygon for piece in pieces
                        for polygon in piece["faces"]], armature_fp) \
        if armature_fp is not None else None
    if gaps:
        outside = [entry for entry in gaps if entry["gap"] > 0.0]
        worst = max(gaps, key=lambda entry: entry["gap"])
        arms["finger_bones_checked"] = len(gaps)
        arms["finger_bones_outside"] = len(outside)
        arms["finger_worst_name"] = "%s %s" % (worst["side"], worst["bone"])
        arms["finger_worst"] = worst["gap"]
        arms["finger_lines"] = "\n".join(
            "%s %-12s %+.2f %s"
            % (entry["side"], entry["bone"], entry["gap"],
               "OUTSIDE" if entry["gap"] > 0.0 else "inside")
            for entry in gaps)
        if outside:
            log("fingers: %d of Halo's %d finger bone(s) stand outside the "
                "glove - %s"
                % (len(outside), len(gaps),
                   ", ".join("%s %s %+.2f" % (entry["side"], entry["bone"],
                                               entry["gap"])
                             for entry in outside[:4])))
        else:
            log("fingers: all %d of Halo's finger bones sit inside the glove, "
                "the nearest to the skin %s at %.2f units"
                % (len(gaps), arms["finger_worst_name"],
                   abs(arms["finger_worst"])))
    if any(carry.values()) and not moved_verts:
        log("%s: every arm weight sits on a bone with no first-person frame, so "
            "nothing was carried - report.txt and the file's own note say so"
            % arms.name)
    log("cut %s: %d of %d vert(s), %d face(s) in %d shell(s), %s, on %s"
        % (arms.name, len(order), len(mesh.vertices), len(faces), len(pieces),
           ("%d side(s) turned onto Halo's fp rig, moved %d vert(s) up to "
            "%.2f units" % (sum(1 for place in carry.values() if place),
                            moved_verts, moved_worst))
           if any(carry.values()) else "kept in place",
           ", ".join(sorted(carried)) or "no bone (the rig has none of them)"))
    return arms, holder


def arms_for(merged, armature, armature_fp, bone_name, record):
    """Build the first-person set, never letting its failure reach the Halo set.

    The arm cut is the one step with no fallback worth failing the run over: it
    is a second set, and an item whose arms cannot be separated still has its
    body, its `.jms` and its textures. So this returns (None, None) instead of
    raising, and the pass carries on with the rest of the item.

    Otherwise it returns (the arms object, the armature the object rides).
    """
    arms = None
    try:
        if bone_name:
            # A hand item rides the one bone that carries it, whole.
            arms = merged.copy()
            arms.data = merged.data.copy()
            arms.name = "%s FP arms" % merged.name
            arms.data.name = arms.name
            bpy.context.scene.collection.objects.link(arms)
            place_on_arms(arms, armature, armature_fp, bone_name)
            # The copy came off the body, so it carries the body's biped
            # groups. Those bones are not on the first-person rig: left in
            # place every vertex keeps a second weight on a node the arms'
            # .jms does not have, and tool.exe is handed a model with every
            # one of its weights on no node. A rigid bind is one bone, so the
            # slate is cleared first.
            for group in list(arms.vertex_groups):
                arms.vertex_groups.remove(group)
            record["arms_binding"] = skin(arms, armature_fp, rigid=True)
            return arms, armature_fp
        arms, rig = arm_region(merged, armature, armature_fp)
        if arms is not None:
            worst = meta(arms, "carried_units")
            if meta(arms, "torn_edges"):
                record["arms_torn"] = (
                    "%d edge(s) stretched more than 3x (worst x%.1f) - the shell "
                    "was torn by the carry"
                    % (meta(arms, "torn_edges"), meta(arms, "torn_worst")))
            if meta(arms, "sleeve_angles"):
                record["arms_angle"] = (
                    "sleeve angle vs Halo's own arm: %s deg (widest direction, "
                    "not the rule the fit optimised)" % meta(arms, "sleeve_angles"))
            else:
                # Better a line that says nothing could be measured than a
                # report that is silent about the angle it was asked for.
                record["arms_angle"] = (
                    "sleeve angle vs Halo's own arm: not measured - the arms do "
                    "not carry the upper arm and forearm skin Halo's arm does")
            if meta(arms, "fit_angle") is not None:
                record["arms_fit_angle"] = (
                    "the fit left %.2f deg on the sleeve, by its own measure"
                    % meta(arms, "fit_angle"))
            if meta(arms, "fit_worst") is not None:
                record["arms_fit"] = ("stands in Halo's own arms to within "
                                      "%.2f units (mean %.2f)"
                                      % (meta(arms, "fit_worst"),
                                         meta(arms, "fit_mean")))
            glove = meta(arms, "finger_glove")
            if glove is not None:
                if not glove:
                    record["arms_fingers"] = (
                        "no glove past the wrist, so the finger bones were not "
                        "measured")
                elif meta(arms, "finger_outside"):
                    record["arms_fingers"] = (
                        "%d of Halo's finger bone tips stand past the glove "
                        "(%.2f units short of them, %d glove vert(s)) - the "
                        "glove is shorter than the hand"
                        % (meta(arms, "finger_outside"),
                           -meta(arms, "finger_room"), glove))
                else:
                    record["arms_fingers"] = (
                        "the glove reaches %.2f units past Halo's farthest "
                        "finger bone tip (%d glove vert(s))"
                        % (meta(arms, "finger_room"), glove))
            # One line per finger bone, plus a summary: whether each of Halo's
            # finger bones is inside the glove's own finger, or how far outside.
            lines = meta(arms, "finger_lines")
            if lines:
                record["arms_finger_bones"] = lines.split("\n")
                checked = meta(arms, "finger_bones_checked") or 0
                outside = meta(arms, "finger_bones_outside") or 0
                name = meta(arms, "finger_worst_name") or ""
                gap = meta(arms, "finger_worst") or 0.0
                if outside:
                    record["arms_fingers_bones"] = (
                        "%d of Halo's %d finger bone(s) stand outside the glove "
                        "- worst %s at %+.2f units"
                        % (outside, checked, name, gap))
                else:
                    record["arms_fingers_bones"] = (
                        "all %d of Halo's finger bones sit inside the glove - "
                        "nearest the skin %s at %.2f units"
                        % (checked, name, abs(gap)))
            if worst is None:
                record["arms_carried"] = "arms stayed where they were"
            elif not (meta(arms, "carried_verts") or 0):
                record["arms_carried"] = ("NOTHING CARRIED - these arms are not "
                                          "on Halo's rig, see the line above")
            else:
                record["arms_carried"] = (
                    "%d vert(s) carried onto Halo's fp bones, up to %.2f units"
                    % (meta(arms, "carried_verts") or 0, worst))
            # Already on its own bones and weighted by arm_region: a second,
            # distance-based bind here would re-guess weights that came across
            # exactly.
            record["arms_binding"] = weights_summary(arms)
        return arms, rig
    except Exception as problem:  # noqa: BLE001 - a bad cut must not end the pass
        log("could not build the first-person arms for %s (%s: %s)"
            % (merged.name, type(problem).__name__, problem))
        if arms is not None:
            try:
                bpy.data.objects.remove(arms, do_unlink=True)
            except Exception:
                pass
        record["arms_binding"] = ("failed - %s: %s"
                                  % (type(problem).__name__, problem))
        return None, None


def is_prop(object_data, limit=3.0):
    """A solid object rather than cloth, judged by its own size.

    A ring is about 1.3 Halo units across and a beret 7; nothing worn as cloth
    is anywhere near this small. Size is the only thing the file offers here, so
    it decides how the item is bound, not where it goes - that is still unknown.
    """
    mesh = object_data.data
    if not mesh.vertices:
        return False
    axes = ([vertex.co.x for vertex in mesh.vertices],
            [vertex.co.y for vertex in mesh.vertices],
            [vertex.co.z for vertex in mesh.vertices])
    longest = max(max(values) - min(values) for values in axes)
    return longest < limit


def point_segment_distance(point, head, tail):
    along = tail - head
    length_sq = along.length_squared
    if length_sq < 1e-9:
        return (point - head).length
    factor = max(0.0, min(1.0, (point - head).dot(along) / length_sq))
    return (point - (head + along * factor)).length


# How far a vertex's weights are pulled toward its neighbours', and for how
# many passes. Distance weighting alone gives every vertex the bones nearest
# to it and nothing else, so two vertices either side of a sleeve's ring can
# end up on different bones. Blender hides that when the armature is left at
# rest, and Halo does not: posing the arms tears the sleeve into bands and
# drags its edges into spikes. Measured on this item's own armour, a 45 degree
# shoulder and elbow bend stretched 128 of 12232 edges more than 3x, worst
# x11.33 - which is the banded sleeve in the game. Averaging each vertex with
# the vertices its edges reach makes a shell share its influences across the
# joint instead, so the same pose bends it rather than ripping it.
SMOOTH_PASSES = 4
SMOOTH_OWN = 0.5


def smooth_weights(weights, mesh, passes=SMOOTH_PASSES, keep=2):
    """Average each vertex's bone weights with its edge neighbours'.

    ``weights`` is one {bone_name: weight} per vertex, in mesh order. A pass
    keeps half of a vertex's own weights and takes half from the vertices an
    edge away, then Halo's two-influence limit is applied by keeping each
    vertex's two heaviest bones and renormalising them to 1. Edges only exist
    inside a shell, so no weight crosses the gap between an item's parts.
    """
    inside = [[] for _ in mesh.vertices]
    for edge in mesh.edges:
        first, second = edge.vertices
        inside[first].append(second)
        inside[second].append(first)
    for _ in range(passes):
        blended = []
        for index, own in enumerate(weights):
            shared = {name: value * SMOOTH_OWN for name, value in own.items()}
            near = inside[index]
            if near:
                share = (1.0 - SMOOTH_OWN) / len(near)
                for other in near:
                    for name, value in weights[other].items():
                        shared[name] = shared.get(name, 0.0) + value * share
            blended.append(shared)
        weights = blended
    trimmed = []
    for own in weights:
        top = sorted(own.items(), key=lambda pair: -pair[1])[:keep]
        total = sum(value for _, value in top) or 1.0
        trimmed.append({name: value / total for name, value in top})
    return trimmed


def smooth_by_position(weights, mesh, passes=SMOOTH_PASSES, keep=2, kin=None):
    """Average bone weights over positions, not over vertex indices.

    The export splits every face off its neighbours - 5,756 triangles carry
    17,268 vertices, three each - so there is no edge between one triangle and
    the next. An edge-based pass therefore sees every triangle as an island and
    lets neighbours drift apart: that is the crack in the armour you can see
    straight through. Coincident vertices are one point of the real surface and
    have to ride one blend, so the weights are averaged where the surface is,
    not where the exporter split it.
    """
    spots = {}
    where = []
    for vertex in mesh.vertices:
        co = vertex.co
        where.append(spots.setdefault((round(co.x, 5), round(co.y, 5),
                                       round(co.z, 5)), len(spots)))
    ring = [set() for _ in range(len(spots))]
    for edge in mesh.edges:
        a, b = where[edge.vertices[0]], where[edge.vertices[1]]
        if a != b:
            ring[a].add(b)
            ring[b].add(a)
    field = [{} for _ in range(len(spots))]
    count = [0] * len(spots)
    for slot, own in zip(where, weights):
        for name, value in own.items():
            field[slot][name] = field[slot].get(name, 0.0) + value
        count[slot] += 1
    for slot in range(len(spots)):
        total = count[slot] or 1
        field[slot] = {name: value / total for name, value in field[slot].items()}
    for _ in range(passes):
        blended = []
        for slot, own in enumerate(field):
            shared = {name: value * SMOOTH_OWN for name, value in own.items()}
            near = ring[slot]
            if near:
                share = (1.0 - SMOOTH_OWN) / len(near)
                for other in near:
                    for name, value in field[other].items():
                        shared[name] = shared.get(name, 0.0) + value * share
            blended.append(shared)
        field = blended
    # One entry per vertex, not one per position: several vertices share a
    # position, and every one of them must come back with that position's blend.
    out = []
    for slot in where:
        ranked = sorted(field[slot].items(), key=lambda pair: -pair[1])
        if kin and ranked:
            # Halo gives a vertex two bones, so wherever three meet one is
            # dropped - and two points a millimetre apart can drop different
            # ones, then travel with unrelated limbs. A real rig only ever
            # blends a bone with the one it hangs from or the ones hanging from
            # it, so the second influence is taken from that family first.
            family = kin.get(ranked[0][0]) or ()
            ranked = ([pair for pair in ranked if pair[0] in family]
                      + [pair for pair in ranked if pair[0] not in family])
        top = ranked[:keep]
        total = sum(value for _, value in top) or 1.0
        out.append({name: value / total for name, value in top})
    return out


def bone_tree(armature, names):
    """Which bone each bone hangs from, and which hang from it."""
    parent = {}
    children = {name: [] for name in names}
    for bone in armature.data.bones:
        if bone.name not in children:
            continue
        up = bone.parent
        while up is not None and up.name not in children:
            up = up.parent
        if up is not None:
            parent[bone.name] = up.name
            children[up.name].append(bone.name)
    return parent, children


def bone_family(armature, names):
    """Each deform bone with itself, the bone it hangs from, and its children."""
    family = {name: {name} for name in names}
    for bone in armature.data.bones:
        if bone.name not in family:
            continue
        if bone.parent and bone.parent.name in family:
            family[bone.name].add(bone.parent.name)
            family[bone.parent.name].add(bone.name)
    return family


def settle(weights, mesh, passes, chunk=None):
    """Smooth in short chunks, trimming to two bones after each one.

    Halo's vertices carry two influences, so wherever three bones meet - the
    shoulder is clavicle, neck and upperarm all within a millimetre of each
    other - the trim has to drop one, and two neighbouring points can drop
    different ones: one rides clavicle and neck, the next clavicle and
    upperarm, and at eighty degrees those two points go their separate ways.
    Trimming after every short chunk instead of once at the end lets each
    choice spread to its neighbour before the next trim, so the surface agrees
    on which pair it is riding and the join between them narrows to one band.
    """
    chunk = chunk or PLATE_SETTLE
    left = passes
    while left > 0:
        step = min(chunk, left)
        weights = smooth_by_position(weights, mesh, passes=step)
        left -= step
    return weights


# The group the ported body's own vertices are tagged with before the join.
# It is read once, at the first skinning, and removed again: it is not a bone
# and must never reach a .jms, where every vertex group above the node count
# would be a node the file does not declare.
PORT_GROUP = "ported_body"

# How many points of the avatar's body each armour vertex reads its weights
# from. One is a cliff: the blend jumps when the nearest body point changes,
# and that jump is a stretched plate. A few, weighted by distance, is the same
# rule with no cliff in it.
BODY_BLEND = 4

# How many points of the avatar's body are needed before it is a body at all.
# A costume exports its body cut away before the plates are bound - this item
# keeps 34 triangles of neck - and a patch that small is not a body to read
# weights off: every armour point takes its share from the same handful of neck
# points, and merged shares hand a thigh point a hand bone. Past this many points
# the avatar really is under the armour and the transfer is worth doing.
BODY_TRANSFER_MIN = 400

# How many smoothing passes run between each trim to two bones. Short chunks
# let the surface settle on one pair instead of flapping between three.
PLATE_SETTLE = 6

# How many times the transferred weights are averaged along each shell's own
# edges. A plate converges to one blend - a solid plate cannot tear itself -
# while the suit is long enough that its gradient survives.
PLATE_SMOOTH_PASSES = 300

# Poses the weighting is tested against, and what counts as being drawn apart.
# These are the angles tools/test_halo_skin.py measures the exported file at, so
# the build and the check are looking for the same thing from opposite ends.
TEAR_POSES = ((45.0, 45.0), (80.0, 60.0), (20.0, 20.0))
TEAR_LIMIT = 1.6
TEAR_ROUNDS = 30

# How a torn point's bones are chosen: one bone, or two in one of these shares.
# The share matters as much as the pair - a collar edge needs a little of the
# arm's swing, not half of it.
POLISH_FRACS = (0.85, 0.75, 0.6, 0.5, 0.4, 0.25, 0.15)

# What changing a point's riding costs, beyond what continuity needs. Without
# it the solver roams over pairs that fit equally well and the field loses the
# body it was transferred from; with it, a point that can stay put does.
POLISH_STIFF = 0.03

# Rings of points around a torn strip that may take part, so the change has
# somewhere to spread instead of stopping dead at the strip itself.
POLISH_RINGS = 1

# Folding an edge is as bad as stretching one - a folded triangle draws as a
# dark sliver - so the search must not buy a tear's fix with a fold.
POLISH_SQUASH = 3.0

# The surface's own zero-length duplicates, which the checker does not measure
# either. An edge this short says nothing about what a pose draws.
TEAR_FLOOR = 0.2


def posed_transforms(armature, shoulder, elbow, more=None):
    """posed x inverse(bind) for every node, which is what Halo applies.

    `objects/models.c` moves every vertex by that product, so shaping the
    weights against it is shaping them against the game rather than against
    Blender's own deform. The frames come from the node block the exporter
    writes, not from Blender's bones, because Halo turns a node about its
    parent's X while a bone's Euler turn is about its own axis: posed through
    Blender the build's own worst edge read x2.94 where the file it produced
    measured x3.56, and no single Euler channel matched.
    """
    order, _index_of, rows, _checksum = jms_node_rows(armature)
    labels = [row[0] for row in rows]
    frames = halo_pose.shifts([row[1] for row in rows], [row[2] for row in rows],
                              [row[3] for row in rows], [row[4] for row in rows],
                              labels, shoulder, elbow, more)
    out = {}
    for index, (rotation, shift) in frames.items():
        out[labels[index]] = Matrix((
            (rotation[0][0], rotation[0][1], rotation[0][2], shift[0]),
            (rotation[1][0], rotation[1][1], rotation[1][2], shift[1]),
            (rotation[2][0], rotation[2][1], rotation[2][2], shift[2]),
            (0.0, 0.0, 0.0, 1.0)))
    return out


def skin_point_graph(weights, mesh, armature, world, names):
    """The surface as points: coincident vertices share one blend and one graph.

    Returned as the slot of every vertex, each slot's rest position, its blend,
    the slots an edge joins it to, and the game's own pose matrices.

    The graph is the export's own triangles, not Blender's mesh edges, because
    the export fans every polygon from its first corner: a quad therefore
    carries a diagonal that ``mesh.edges`` does not have, and the export is what
    the game and the checker see. Searching a graph without those diagonals
    fixes what it can see and walks away from the tear it cannot - measured,
    thirty rounds took the worst edge from x4.81 back to x7.58 and folded
    fourteen edges doing it.
    """
    into = armature.matrix_world.inverted()
    spots = {}
    where = []
    for vertex in mesh.vertices:
        co = vertex.co
        where.append(spots.setdefault((round(co.x, 5), round(co.y, 5),
                                       round(co.z, 5)), len(spots)))
    rest = [None] * len(spots)
    field = [None] * len(spots)
    for vertex, slot, own in zip(mesh.vertices, where, weights):
        if rest[slot] is None:
            rest[slot] = into @ (world @ vertex.co)
            field[slot] = dict(own)
    ring = [[] for _ in range(len(spots))]
    for polygon in mesh.polygons:
        corners = list(polygon.vertices)
        for at in range(1, len(corners) - 1):
            for a, b in ((corners[0], corners[at]),
                         (corners[at], corners[at + 1]),
                         (corners[at + 1], corners[0])):
                first, second = where[a], where[b]
                if first != second and second not in ring[first]:
                    ring[first].append(second)
                    ring[second].append(first)
    # The whole body, not just the arms: the shapes the run, walk, crouch and
    # turn animations put a model through are hips, knees, ankles, spine and
    # neck, and none of those was ever measured before.
    _order, _index_of, rows, _checksum = jms_node_rows(armature)
    labels = [row[0] for row in rows]
    moves = [posed_transforms(armature, 0.0, 0.0,
                              more=halo_pose.pose_nodes(labels, pose))
             for pose in halo_pose.BODY_POSES]
    return where, rest, field, ring, moves


def splits_the_shoulder(first, second):
    """Is this pair the clavicle and its own upper arm?

    Those two are jointed, so every other rule in this file lets a point be
    shared between them - and that share is a pad that comes loose. Measured on
    the shipped model: a plate point at the shoulder weighed clavicle 0.45 and
    upper arm 0.55, and sat 2.61 units off the arm's own rigid turn, because
    half of it turned forty degrees with the shoulder and half stayed with the
    chest. Halo's clavicle never carries the shoulder, so nothing on this
    armour is allowed to straddle the two.
    """
    return (("clavicle" in first and "upperarm" in second)
            or ("clavicle" in second and "upperarm" in first))


def settle_tears(weights, mesh, armature, world, names, family):
    """Average the ends of every edge the game would draw stretched.

    A first pass only. It carries a torn strip towards a single blend, which is
    what lets the pair search below find a clean surface: started from the raw
    transfer instead, that search ended with 28 edges still past x3 at forty
    five degrees, and from this field with none.

    It cannot finish the job on its own. Halo gives a vertex two bones, so
    wherever four meet the trim has to drop two, and it drops them differently
    on each side: the averaged blend is snapped back to the same two blocks every
    round, which is why this used to plateau with the collar still torn.
    """
    where, rest, field, ring, moves = skin_point_graph(
        weights, mesh, armature, world, names)
    pairs = sorted({(a, b) if a < b else (b, a)
                    for a in range(len(rest)) for b in ring[a]})
    rounds = 0
    for _round in range(TEAR_ROUNDS):
        torn = set()
        for move in moves:
            placed = []
            for point, ride in zip(rest, field):
                total = Vector((0.0, 0.0, 0.0))
                for name, share in ride.items():
                    moved = move.get(name)
                    if moved is not None:
                        total += (moved @ point) * share
                placed.append(total)
            for a, b in pairs:
                was = (rest[a] - rest[b]).length
                if was < TEAR_FLOOR:
                    continue
                if (placed[a] - placed[b]).length / was > TEAR_LIMIT:
                    torn.add(a)
                    torn.add(b)
        if not torn:
            break
        rounds += 1
        settled = {}
        for slot in torn:
            blend = dict(field[slot])
            near = [other for other in ring[slot] if other in torn]
            for other in near:
                for name, value in field[other].items():
                    blend[name] = blend.get(name, 0.0) + value / (1 + len(near))
            ranked = sorted(blend.items(), key=lambda pair: -pair[1])
            kin = family.get(ranked[0][0]) or ()
            # Only bones this point is jointed to may carry it. Keeping the
            # others behind the jointed ones still let a second bone through
            # when only one was jointed, which is how a calf came to blend with
            # a hand: two bones no joint connects move far apart and the edge
            # between them is drawn as a blade.
            jointed = [pair for pair in ranked if pair[0] in kin]
            top = (jointed or ranked[:1])[:2]
            if len(top) == 2 and splits_the_shoulder(top[0][0], top[1][0]):
                top = [pair for pair in top if "upperarm" in pair[0]] or top[:1]
            total = sum(value for _, value in top) or 1.0
            settled[slot] = {name: value / total for name, value in top}
        for slot, own in settled.items():
            field[slot] = own
    return [field[slot] for slot in where], rounds


def relax_tears(weights, mesh, armature, world, names):
    """Choose each torn point's bones so the game's own pose draws it unbroken.

    Smoothing makes a field continuous; it does not make it continuous *as a
    pose moves it*. Two points a millimetre apart can hold nearly the same two
    weights and still be pulled apart, because the second weight leans to a bone
    the first does not ride. That is what the collar does: the yoke's rim rides
    neck and head, the pad hanging off the shoulder rides clavicle and upperarm,
    and they meet along a strip half a unit wide - so half the arm's swing lands
    across that one edge. Measured at eighty degrees it stretched x11.14.

    Averaging the two ends cannot fix it. Halo gives a vertex two bones, so
    wherever four meet the trim has to drop two, and it drops them differently
    on each side; the averaged blend is snapped back to the same two blocks
    every round, which is why this used to plateau. So instead of averaging,
    each point of the torn strip (and one ring around it) is given the bone pair
    - one bone, or two in the shares POLISH_FRACS - that leaves the edges around
    it closest to their rest length at the poses the checker uses, with a small
    charge for changing what the body transfer gave it. A point outside that
    strip is never touched, which is what keeps the shape and the arm's follow.

    It works on positions, not vertices: the export splits every triangle off
    its neighbours, so three copies of one point could take three different
    answers and the surface would come apart - 1,107 seams, measured, when this
    was done by vertex index.

    Measured on this item's armour, worst edge at 45/45 fell x6.74 to x2.06 and
    at 80/60 x11.14 to x2.72, with no edge past x3 at any pose and no seam.
    """
    where, rest, field, ring, moves = skin_point_graph(
        weights, mesh, armature, world, names)

    def placed(slot, ride, move):
        """Where one point lands, riding `ride`, at one pose."""
        total = Vector((0.0, 0.0, 0.0))
        point = rest[slot]
        for name, share in ride.items():
            moved = move.get(name)
            if moved is not None:
                total += (moved @ point) * share
        return total

    def charge(ratio):
        """What an edge costs the search: long is bad, and folded is too."""
        if ratio >= 1.0:
            return (ratio - 1.0) ** 2
        return POLISH_SQUASH * (1.0 / max(ratio, 1e-6) - 1.0) ** 2

    def torn_edges():
        """Every edge the game would draw pulled or folded, and the worst."""
        worst = 0.0
        found = set()
        for move in moves:
            land = [placed(slot, field[slot], move) for slot in range(len(rest))]
            for a in range(len(rest)):
                for b in ring[a]:
                    if b <= a:
                        continue
                    was = (rest[a] - rest[b]).length
                    if was < TEAR_FLOOR:
                        continue
                    ratio = (land[a] - land[b]).length / was
                    # A fold is as visible as a tear - a triangle turned inside
                    # out draws as a dark sliver - so both directions count.
                    if max(ratio, 1.0 / ratio) > worst:
                        worst = max(ratio, 1.0 / ratio)
                    if ratio > TEAR_LIMIT or ratio < 1.0 / TEAR_LIMIT:
                        found.add(a)
                        found.add(b)
        # Scored by the worst edge first, not by how many edges are over the
        # strip limit. Flattening one x11 tear into a band that peaks at x2.9 is
        # the fix, and the second score preferred leaving the x11 standing
        # because it touched fewer edges - measured, that rejected the very
        # field this search had just found and handed back the tear.
        return found, (round(worst, 3), len(found))

    torn, state = torn_edges()
    # The field the search starts from is the one to beat. Every round is scored
    # and the best-scoring field is what comes out, because one point's better
    # pair can be its neighbour's worse one, and without this the search returns
    # whatever the last round happened to leave behind rather than its best.
    best = (state, [dict(ride) for ride in field])
    band = set()
    rounds = 0
    while torn and rounds < TEAR_ROUNDS:
        rounds += 1
        band |= torn
        for _ in range(POLISH_RINGS):
            band |= {other for slot in list(band) for other in ring[slot]}
        changed = 0
        for slot in sorted(band):
            near = set(field[slot])
            for other in ring[slot]:
                near |= set(field[other])
            bones = sorted(near)
            choices = [{one: 1.0} for one in bones]
            for at, one in enumerate(bones):
                for two in bones[at + 1:]:
                    for share in POLISH_FRACS:
                        choices.append({one: share, two: 1.0 - share})
            own = field[slot]
            pick = None
            for ride in choices:
                cost = 0.0
                for move in moves:
                    here = placed(slot, ride, move)
                    for other in ring[slot]:
                        was = (rest[slot] - rest[other]).length
                        if was < TEAR_FLOOR:
                            continue
                        arrived = placed(other, field[other], move)
                        cost += charge((here - arrived).length / was)
                cost += POLISH_STIFF * sum(
                    abs(ride.get(name, 0.0) - own.get(name, 0.0))
                    for name in set(ride) | set(own))
                if pick is None or cost < pick[0]:
                    pick = (cost, ride)
            if pick[1] != own:
                field[slot] = pick[1]
                changed += 1
        if not changed:
            break
        torn, state = torn_edges()
        if state < best[0]:
            best = (state, [dict(ride) for ride in field])
    field = best[1]
    log("worst edge after the search: x%.2f (%d points past x%.1f)"
        % (best[0][0], best[0][1], TEAR_LIMIT))
    return [field[slot] for slot in where], rounds


def take_port_tag(object_data, mesh):
    """Which vertices came from the avatar's own body, then drop the tag.

    The tag survives the join (Blender merges vertex groups by name) and is kept
    on the object as a plain list, because rebind() deletes every vertex group
    before it skins again and the fit runs between the two skinning passes.
    """
    kept = object_data.get(PORT_GROUP)
    if kept is not None:
        return [int(index) for index in kept]
    group = object_data.vertex_groups.get(PORT_GROUP)
    if group is None:
        return []
    kept = [vertex.index for vertex in mesh.vertices
            if any(entry.group == group.index for entry in vertex.groups)]
    object_data[PORT_GROUP] = kept
    object_data.vertex_groups.remove(group)
    return kept


def transfer_from_body(weights, mesh, ported, world):
    """Give every vertex the weights of the nearest point on the avatar's body.

    The armour is sculpted to sit on that body, so the skin under it is the
    only thing that can say which bones a plate belongs to. Distance weighting
    cannot: a pauldron vertex 40 mm from the forearm's bone and 50 mm from the
    clavicle's gets both, and those two bones turn about axes a metre apart, so
    the plate is drawn as a spike. Whatever the flesh underneath does, the plate
    over it must do exactly - and where the armour has no body under it, the
    nearest point on the body is still the surface it was built to cover.
    """
    if not ported:
        return weights, 0
    tree = kdtree.KDTree(len(ported))
    for slot, index in enumerate(ported):
        tree.insert(world @ mesh.vertices[index].co, slot)
    tree.balance()
    covered = set(ported)
    copied = 0
    for vertex in mesh.vertices:
        if vertex.index in covered:
            continue
        point = world @ vertex.co
        # Snap to the single nearest body vertex and the blend changes the
        # moment the nearest one changes, which on a coarse proxy is a cliff -
        # two armour points a millimetre apart end up on different bones and
        # the plate between them stretches. Taking the few nearest and letting
        # distance decide between them is the same rule, continuous.
        near = tree.find_n(point, BODY_BLEND)
        total = 0.0
        blend = {}
        for _spot, slot, away in near:
            if slot is None:
                continue
            share = 1.0 / max(away, 1e-4) ** 2
            total += share
            for name, value in weights[ported[slot]].items():
                blend[name] = blend.get(name, 0.0) + value * share
        if not total:
            continue
        weights[vertex.index] = {name: value / total for name, value in blend.items()}
        copied += 1
    return weights, copied


ARM_CHAIN = ("upperarm", "forearm", "hand")
CLAVICLES = ("bip01 l clavicle", "bip01 r clavicle")


def hold_the_arms(object_data, armature):
    """A plate that hangs out along the arm rides the arm, not the shoulder.

    Distance alone hands the sleeve to the clavicle: Halo's clavicle runs from
    y 5.98 to 9.02 at the shoulder, and the plates covering the deltoid are
    nearer that short segment than the upper arm's, which starts where the
    clavicle ends. It is the wrong answer for a plate that sits past the joint -
    the clavicle barely turns, so in game the arm swings out of its own sleeve.

    So the shells are looked at one at a time, after the body is stood in Halo's
    pose: a shell out past the clavicle's tail whose weight is its clavicle's is
    handed, whole, to the arm bone nearest it. Whole shells, never vertices - a
    cut across a continuous sleeve is a tear, and a shell with its own edge
    cannot tear from anything.

    It runs only for a body that keeps the pose it authored. A body stood in
    Halo's pose has its sleeve on the arm bone already, so nothing swings out
    from under the pad in game; and a pad built for a horizontal arm, turned
    with the arm into Halo's pose, stands on edge as a spike with the shoulder
    bare behind it. So a stood body leaves its pads on the shoulder cap, where
    the item authored them.
    """
    segments = bone_segments(armature)
    if not all(name in segments for name in CLAVICLES):
        return 0
    chains = {}
    for side in ("l", "r"):
        names = ["bip01 %s %s" % (side, part) for part in ARM_CHAIN]
        if all(name in segments for name in names):
            chains[side] = names
    if not chains:
        return 0
    mesh = object_data.data
    world = object_data.matrix_world
    group_names = {group.index: group.name for group in object_data.vertex_groups}
    root = list(range(len(mesh.vertices)))

    def shell_of(index):
        while root[index] != index:
            root[index] = root[root[index]]
            index = root[index]
        return index

    for edge in mesh.edges:
        one, two = edge.vertices
        first, second = shell_of(one), shell_of(two)
        if first != second:
            root[first] = second
    shells = {}
    for vertex in mesh.vertices:
        shells.setdefault(shell_of(vertex.index), []).append(vertex.index)
    moved = 0
    for indices in shells.values():
        if len(indices) > 2000:
            continue
        owning = {}
        for index in indices:
            for entry in mesh.vertices[index].groups:
                name = group_names.get(entry.group)
                if name:
                    owning[name] = owning.get(name, 0.0) + entry.weight
        if not owning:
            continue
        shoulder = max(owning, key=owning.get)
        if shoulder not in CLAVICLES:
            continue
        centre = sum((world @ mesh.vertices[index].co for index in indices),
                     Vector()) / len(indices)
        if abs(centre.y) < abs(segments[shoulder][1].y) - 0.5:
            continue
        chain = chains.get("l" if centre.y > 0 else "r")
        if not chain:
            continue
        arm = min(chain, key=lambda name: point_segment_distance(
            centre, *segments[name]))
        group = (object_data.vertex_groups.get(arm)
                 or object_data.vertex_groups.new(name=arm))
        for other in object_data.vertex_groups:
            if other.name != arm:
                other.remove(indices)
        group.add(indices, 1.0, "REPLACE")
        moved += 1
    return moved


# How far from a shoulder joint, in Halo units, a plate can sit and still be
# shoulder armour: the pad and the cap of the sleeve, not the collar or the
# chest, whose plates reach the joint too but belong to the spine.
SHOULDER_HOOD = 6.0


def hold_the_shoulders(object_data, armature):
    """Every plate sitting on a shoulder joint is given, whole, to its arm.

    A pad wraps the outside of the joint, and the nearest bone to a point out
    there is no guide: measured on this armour, the plates over BOTH shoulders
    came out of the skin with ``bip01 l thigh`` and ``bip01 r thigh`` as the
    bone most of their vertices rode, with the pelvis under that. Nothing near
    a shoulder is a leg, so that is not a distance that can be tuned - the
    weighting had no part map and the body it was copying from has none either,
    because a costume's body is cut away before the pads are bound.

    So the shells are looked at one at a time, after the pose and after
    ``hold_the_arms``: a shell whose middle sits within SHOULDER_HOOD of a
    shoulder joint, out past the clavicle's tail, and whose bone is neither the
    clavicle nor an arm bone, is shoulder armour that was handed to the torso
    or the leg by accident. It is given, whole, to the upper arm of that side -
    the bone the shoulder turns with - and nothing else about it changes. Whole
    shells only: a plate whose weights are split is a plate that tears.
    """
    segments = bone_segments(armature)
    if not all(name in segments for name in CLAVICLES):
        return 0
    chains = {}
    for side in ("l", "r"):
        names = ["bip01 %s %s" % (side, part) for part in ARM_CHAIN]
        if all(name in segments for name in names):
            chains[side] = names
    if not chains:
        return 0
    mesh = object_data.data
    world = object_data.matrix_world
    group_names = {group.index: group.name for group in object_data.vertex_groups}
    root = list(range(len(mesh.vertices)))

    def shell_of(index):
        while root[index] != index:
            root[index] = root[root[index]]
            index = root[index]
        return index

    for edge in mesh.edges:
        one, two = edge.vertices
        first, second = shell_of(one), shell_of(two)
        if first != second:
            root[first] = second
    shells = {}
    for vertex in mesh.vertices:
        shells.setdefault(shell_of(vertex.index), []).append(vertex.index)
    settled = 0
    for indices in shells.values():
        if len(indices) > 2000:
            continue
        centre = sum((world @ mesh.vertices[index].co for index in indices),
                     Vector()) / len(indices)
        side = "l" if centre.y > 0 else "r"
        chain = chains.get(side)
        if not chain:
            continue
        joint = segments[chain[0]][0]
        if (centre - joint).length > SHOULDER_HOOD:
            continue
        # Outboard of the clavicle's tail: the joint's own cap. Anything inboard
        # of that is the chest and neck, which the spine already holds.
        if abs(centre.y) < abs(segments[CLAVICLES[0 if side == "l" else 1]][1].y) - 1.5:
            continue
        owning = {}
        for index in indices:
            for entry in mesh.vertices[index].groups:
                name = group_names.get(entry.group)
                if name:
                    owning[name] = owning.get(name, 0.0) + entry.weight
        if not owning:
            continue
        shoulder = max(owning, key=owning.get)
        if shoulder in chain:
            # A pad already mostly on the arm that still carries the clavicle in
            # its weights is split across the shoulder seam. Measured: a plate
            # point there weighed clavicle 0.45 against upperarm 0.55 and sat
            # 2.61 units off the arm's own rigid turn - the pad sliding off the
            # shoulder as the arm swings. The clavicle turns a few degrees where
            # the shoulder turns forty, so the two halves part company. A plate
            # cannot bend across that seam, so the shell goes to its arm whole.
            if any(name in CLAVICLES for name in owning):
                group = (object_data.vertex_groups.get(shoulder)
                         or object_data.vertex_groups.new(name=shoulder))
                for other in object_data.vertex_groups:
                    if other.name != shoulder:
                        other.remove(indices)
                group.add(indices, 1.0, "REPLACE")
                log("%s: a shoulder pad split with %s rides %s whole - a plate "
                    "does not bend across the shoulder"
                    % (object_data.name,
                       ", ".join(sorted(name for name in owning
                                        if name in CLAVICLES)), shoulder))
                settled += 1
            continue
        # A pad the skin left on the clavicle is the pad that stays behind when
        # the arm swings: the clavicle turns a few degrees and the shoulder
        # forty. Measured on the shipped model, its plates sat 2.6 units off the
        # arm's own rigid turn - the gap the eye reads as a pad come loose. Out
        # here, past the clavicle's tail and inside the hood, a shell is the
        # joint's own cap, so the clavicle does not save it from the arm.
        if shoulder in CLAVICLES:
            log("%s: a shoulder cap on %s rides the arm instead - the clavicle "
                "leaves it behind when the shoulder turns"
                % (object_data.name, shoulder))
        arm = min(chain, key=lambda name: point_segment_distance(
            centre, *segments[name]))
        group = (object_data.vertex_groups.get(arm)
                 or object_data.vertex_groups.new(name=arm))
        for other in object_data.vertex_groups:
            if other.name != arm:
                other.remove(indices)
        group.add(indices, 1.0, "REPLACE")
        settled += 1
    return settled


# A gap the eye can see, in Halo units. The tear search scores edges by how far
# they stretch as a RATIO, and a ratio hides a long edge's whole gap: an edge
# 1.35 units long drawn to 2.8 times its length opens 3.8 units of hole, and
# x2.8 reads as a pass. 1.0 unit is about 11 mm on a 1.83 m biped.
GAP_LIMIT = 1.0
GAP_ROUNDS = 10


def settle_gaps(weights, mesh, armature, world, names, family):
    """Average the weights across every edge whose pose opens a visible gap.

    The same point graph, the same game poses, the same rule as settle_tears,
    with the thing the eye measures in place of the ratio: the distance the two
    ends of an edge come apart by. Measured on the shipped file, the waist edge
    between a pelvis plate and the spine above it drew 3.8 units apart at a
    twenty degree spine bend while its ratio was only x2.8 - a number the tear
    search was content with. Blending that boundary turns a hole into a crease.
    """
    where, rest, field, ring, moves = skin_point_graph(
        weights, mesh, armature, world, names)
    rounds = 0
    for _round in range(GAP_ROUNDS):
        torn = set()
        for move in moves:
            placed = []
            for point, ride in zip(rest, field):
                total = Vector((0.0, 0.0, 0.0))
                for name, share in ride.items():
                    moved = move.get(name)
                    if moved is not None:
                        total += (moved @ point) * share
                placed.append(total)
            for slot in range(len(rest)):
                for other in ring[slot]:
                    if other <= slot:
                        continue
                    was = (rest[slot] - rest[other]).length
                    if was < 1e-5:
                        continue
                    if abs((placed[slot] - placed[other]).length - was) > GAP_LIMIT:
                        torn.add(slot)
                        torn.add(other)
        if not torn:
            break
        rounds += 1
        settled = {}
        for slot in torn:
            blend = dict(field[slot])
            near = [other for other in ring[slot] if other in torn] or ring[slot]
            for other in near:
                for name, value in field[other].items():
                    blend[name] = blend.get(name, 0.0) + value / (1 + len(near))
            ranked = sorted(blend.items(), key=lambda pair: -pair[1])
            kin = family.get(ranked[0][0]) or ()
            # Only bones this point is jointed to may carry it. Keeping the
            # others behind the jointed ones still let a second bone through
            # when only one was jointed, which is how a calf came to blend with
            # a hand: two bones no joint connects move far apart and the edge
            # between them is drawn as a blade.
            jointed = [pair for pair in ranked if pair[0] in kin]
            top = (jointed or ranked[:1])[:2]
            if len(top) == 2 and splits_the_shoulder(top[0][0], top[1][0]):
                top = [pair for pair in top if "upperarm" in pair[0]] or top[:1]
            total = sum(value for _name, value in top) or 1.0
            settled[slot] = {name: value / total for name, value in top}
        for slot, own in settled.items():
            field[slot] = own
    return [field[slot] for slot in where], rounds


# How near a joint a point has to be before it is allowed to blend two bones.
# Everything further out is a plate riding one bone and nothing else: a pauldron
# that is half upperarm and half clavicle is a pauldron that bends, and armour
# does not bend. In Halo units, so 1.5 is about 3 cm on the biped.
PLATE_BAND = 1.5


def hold_the_plates(object_data, armature):
    """Rigid away from the joints, blended only in the band across them.

    The item is armour over a suit. The plates are metal and must not deform; the
    fabric under and between them is what folds, and it only folds where a joint
    is. So a point that blends two jointed bones and stands further than
    PLATE_BAND from the joint they share is given its dominant bone outright,
    and a point inside the band keeps its blend.

    Measured, this is what stops the chest and shoulder plates being drawn bent:
    a plate whose points spread 60/40 and 90/10 across the spine and the clavicle
    is a plate that shears when the spine turns, and it is the fabric's job to
    shear, not the plate's.

    Weights only - no vertex moves, so the shape is untouched.
    """
    segments = bone_segments(armature)
    names = list(segments)
    if not names:
        return 0
    family = bone_family(armature, names)
    mesh = object_data.data
    world = object_data.matrix_world
    group_names = {group.index: group.name for group in object_data.vertex_groups}
    groups = {name: object_data.vertex_groups[name]
              for name in names if object_data.vertex_groups.get(name)}
    snapped = 0
    for vertex in mesh.vertices:
        rides = sorted(((entry.weight, group_names[entry.group])
                        for entry in vertex.groups
                        if entry.group in group_names and entry.weight > 1e-4),
                       reverse=True)
        if len(rides) < 2:
            continue
        one, two = rides[0][1], rides[1][1]
        if two not in (family.get(one) or ()) or one not in groups:
            continue
        # The shoulder seam is the one joint where the band cannot keep a blend:
        # a pad point there weighed the clavicle 0.45 against the upper arm 0.55
        # and sat 2.61 units off the arm's own rigid turn - half of it turns with
        # the shoulder and half stays with the chest, which is the pad coming
        # loose. The clavicle never carries the shoulder in Halo, so the seam
        # hands its points to the arm and the pad stays on it.
        if one in CLAVICLES or two in CLAVICLES:
            arm = two if one in CLAVICLES else one
            if arm.endswith("upperarm") and arm in groups:
                for other in object_data.vertex_groups:
                    if other.name != arm:
                        other.remove([vertex.index])
                groups[arm].add([vertex.index], 1.0, "REPLACE")
                snapped += 1
                continue
        # The joint the two bones share: the closest pair of their ends.
        gap, joint = min(((first - second).length, (first + second) / 2.0)
                         for first in segments[one]
                         for second in segments[two])
        if gap > 1e-3:
            continue
        if ((world @ vertex.co) - joint).length <= PLATE_BAND:
            continue
        for other in object_data.vertex_groups:
            if other.name != one:
                other.remove([vertex.index])
        groups[one].add([vertex.index], 1.0, "REPLACE")
        snapped += 1
    return snapped


def settle_outliers(object_data, armature, rounds=4):
    """A point whose neighbours all ride one bone rides that bone too.

    Measured on this armour, ten edges joined a point the weights had put on
    ``bip01 pelvis`` to a point on the clavicle - two bones no joint connects, on
    the side of the chest. The edge between them is drawn 3.8 units apart at a
    twenty degree spine bend: a hole in the chest, from ten stray points.

    Where two thirds of a point's neighbours ride one bone and it rides another,
    it is the odd one out and it takes its neighbours' bone. A point on a real
    boundary has neighbours on both sides and is left alone, and so is every
    point that already agrees with its surface. Weights only.
    """
    mesh = object_data.data
    names = {group.index: group.name for group in object_data.vertex_groups}
    around = [[] for _ in mesh.vertices]
    for edge in mesh.edges:
        one, two = edge.vertices
        around[one].append(two)
        around[two].append(one)
    groups = {group.name: group for group in object_data.vertex_groups}
    moved = 0
    for _round in range(rounds):
        rides = []
        for vertex in mesh.vertices:
            ranked = sorted(((entry.weight, names.get(entry.group))
                             for entry in vertex.groups if entry.group in names),
                            reverse=True)
            rides.append(ranked)
        changed = 0
        for index, ranked in enumerate(rides):
            if not ranked:
                continue
            mine = ranked[0][1]
            votes = {}
            for other in around[index]:
                theirs = rides[other][0][1] if rides[other] else None
                if theirs and theirs != mine:
                    votes[theirs] = votes.get(theirs, 0) + 1
            if not votes:
                continue
            best = max(votes, key=votes.get)
            if votes[best] < max(2, (2 * len(around[index])) // 3):
                continue
            group = groups.get(best)
            if group is None:
                continue
            for other in object_data.vertex_groups:
                if other.name != best:
                    other.remove([index])
            group.add([index], 1.0, "REPLACE")
            rides[index] = [(1.0, best)]
            changed += 1
        moved += changed
        if not changed:
            break
    return moved


def nearest_along(spot, pieces):
    """The nearest piece of a bone path, and how far away it is.

    ``pieces`` are (name, head, tail) in the same space as ``spot``. A point is
    judged by where it falls along the limb, not by which head is closest: a
    shoulder point is nearest the shoulder joint but it is not on the arm.
    """
    best = None
    gap = None
    for name, head, tail in pieces:
        if (tail - head).length < 1e-6:
            near = head
        else:
            step = tail - head
            along = max(0.0, min(1.0, (spot - head).dot(step) / step.dot(step)))
            near = head + step * along
        away = (spot - near).length
        if gap is None or away < gap:
            best, gap = name, away
    return best, gap


def arm_bone_for(spot, segments):
    """Which arm bone a point out on the arm belongs to, by its stretch.

    The arm is measured along shoulder joint -> elbow -> wrist -> fingertips,
    so a point is placed by how far out it stands, not by proximity: a shoulder
    pad sits beside the upper arm but close to nothing else, and a glove is past
    the wrist. Returns None when this model has no arm chain to measure.
    """
    sides = []
    for side in ("l", "r"):
        names = ["bip01 %s %s" % (side, part)
                 for part in ("upperarm", "forearm", "hand")]
        if all(name in segments for name in names):
            sides.append(names)
    best = None
    gap = None
    for names in sides:
        pieces = [(name, segments[name][0], segments[name][1]) for name in names]
        _name, away = nearest_along(spot, pieces)
        if gap is None or away < gap:
            best, gap = names, away
    if best is None:
        return None
    head = segments[best[0]][0]
    tip = segments[best[2]][1]
    axis = tip - head
    if axis.length < 1e-6:
        return best[0]
    along = (spot - head).dot(axis) / axis.dot(axis)

    def where(name):
        return (segments[name][0] - head).dot(axis) / axis.dot(axis)

    elbow = where(best[1])
    wrist = where(best[2])
    if along <= elbow:
        return best[0]
    if along <= wrist:
        return best[1]
    return best[2]


def give_arm_and_torso_their_own(weights, mesh, armature, world, segments,
                                group_names):
    """Decide which bone each point rides, before the seams are smoothed.

    Measured on a bone-coloured render of this model at a ninety degree
    shoulder: the upper arm's colour ran across the top of the chest and a
    patch of the hand's colour sat on a shoulder pad, so the chest plate was
    turned by the arm and the pad by the wrist. A point belongs to the arm it
    stands on or to the torso it sits on, and the nearer of the two wins.

    Out along the arm the bone is the stretch of arm the point falls on -
    shoulder to elbow is the upper arm, elbow to wrist the forearm, past the
    wrist the hand - never the bone that happens to be closest: a pad hangs
    beside the arm, so some part of it is always nearest whatever is beside it.

    This runs first so the tear and gap searches can smooth the boundary it
    draws; run last, it re-cuts that boundary and the cut is a spike.
    """
    moved = 0
    taken = 0
    for vertex, ride in zip(mesh.vertices, weights):
        spot = world @ vertex.co
        arms = [(name, segments[name][0], segments[name][1])
                for name in segments
                if name.endswith(("upperarm", "forearm", "hand"))]
        # The support is the body the point sits on: the torso, and the leg.
        # Halo's hand bone hangs beside the hip, so a leg point measured only
        # against the torso was nearer the arm than anything in this list and
        # was handed to the hand - measured on the shipped build, 1,060 points
        # on each hand down to the ankle, which is the trousers turned by the
        # shoulder and the sheet drawn across the hips the moment an arm moved.
        torsos = [(name, segments[name][0], segments[name][1])
                  for name in segments
                  if any(word in name for word in ("clavicle", "spine", "chest",
                                                   "pelvis", "neck", "thigh",
                                                   "calf", "foot"))]
        _arm_name, arm_gap = nearest_along(spot, arms)
        best_torso, torso_gap = nearest_along(spot, torsos)
        if best_torso is not None and torso_gap + 0.5 < arm_gap:
            if any(name.endswith(("upperarm", "forearm", "hand"))
                   for name in ride):
                weights[vertex.index] = {best_torso: 1.0}
                taken += 1
            continue
        piece = arm_bone_for(spot, segments)
        if piece and (piece not in ride or len(ride) > 1):
            weights[vertex.index] = {piece: 1.0}
            moved += 1
    return weights, moved, taken


def legs_ride_the_legs(object_data, armature, when):
    """How many points below the hip ride an arm bone. Measured, not assumed.

    Halo's hand bone hangs beside the hip, so every distance pass is one round
    away from handing a thigh to a hand. On the shipped v216 build 1,060 points
    per side rode ``bip01 l/r hand`` down to the ankle, and the arm's turn about
    the shoulder drew the trousers into one sheet across the hips: the legs
    splaying and tearing that the renders show. A point below the hip carries
    its own leg or the pelvis, never an arm.
    """
    pelvis = armature.data.bones.get("bip01 pelvis")
    if pelvis is None:
        return 0
    floor = (object_data.matrix_world @
             (armature.matrix_world @ pelvis.head_local)).z
    names = {group.index: group.name for group in object_data.vertex_groups}
    counted = 0
    per_bone = {}
    stray = []
    nearest = object_data.get("nearest_joint")
    for vertex in object_data.data.vertices:
        if not vertex.groups:
            continue
        spot = object_data.matrix_world @ vertex.co
        if spot.z >= floor:
            continue
        best = max(vertex.groups, key=lambda entry: entry.weight)
        name = names.get(best.group, "")
        if name.endswith(("upperarm", "forearm", "hand")):
            counted += 1
            per_bone[name] = per_bone.get(name, 0) + 1
            stray.append(vertex.index)
    # Points below the hip on an arm bone are not all wrong: Halo's arms hang
    # there, so the sleeves and gloves are below the hip and belong on the arm.
    # The defect is a point the item's OWN rig stands on a leg that is riding an
    # arm - that is a leg the shoulder turns. The build prints both numbers, and
    # the second must be zero.
    on_a_leg = 0
    if nearest and len(nearest) == len(object_data.data.vertices):
        leg_joints = set(NXE_LEG_JOINTS)
        on_a_leg = sum(1 for index in stray if nearest[index] in leg_joints)
    log("%s: %s - %d point(s) below the hip ride an arm bone%s, and %d of them "
        "the item's own rig stands on a leg"
        % (object_data.name, when, counted,
           ": " + ", ".join("%s %d" % pair for pair in sorted(per_bone.items()))
           if per_bone else "", on_a_leg))
    return counted


LEG_CHAIN = ("thigh", "calf", "foot")


def leg_bone_for(spot, segments):
    """Which leg bone a point stands on, by its stretch down the leg.

    Halo's hand bone hangs beside the hip, so the nearest bone to a thigh point
    is very often a finger - the reason a whole leg can end up riding a hand.
    The leg is measured hip -> knee -> ankle and the point takes the stretch it
    stands on, which is the same rule the arm uses.

    Returns (bone, how far off the leg the point sits), or (None, None).
    """
    best = None
    gap = None
    for side in ("l", "r"):
        names = ["bip01 %s %s" % (side, part) for part in LEG_CHAIN]
        if not all(name in segments for name in names):
            continue
        pieces = [(name, segments[name][0], segments[name][1])
                  for name in names]
        _name, away = nearest_along(spot, pieces)
        if gap is None or away < gap:
            best, gap = names, away
    if best is None:
        return None, None
    head = segments[best[0]][0]
    tip = segments[best[2]][1]
    axis = tip - head
    if axis.length < 1e-6:
        return best[0], gap
    along = (spot - head).dot(axis) / axis.dot(axis)

    def where(name):
        return (segments[name][0] - head).dot(axis) / axis.dot(axis)

    knee = where(best[1])
    ankle = where(best[2])
    if along <= knee:
        return best[0], gap
    if along <= ankle:
        return best[1], gap
    return best[2], gap


NXE_LEG_JOINTS = (2, 3, 6, 8, 11, 13, 15, 17)


def arms_leave_the_body_alone(object_data, armature, when, legs_only=None):
    """A point below the hip may not ride an arm bone, wherever it was skinned.

    Halo's hand bone hangs beside the hip, so every distance-based pass in this
    file is one rounding away from handing a thigh to a hand. Measured on the
    shipped v216 build: 1,060 points per side rode ``bip01 l/r hand`` from the
    hip down to the ankle, so an arm's swing turned the trousers about the
    shoulder and drew the sheet across the hips - the splayed, torn legs in the
    renders. Adding the legs to each pass's candidate list was not enough:
    the tear search that runs afterwards optimises every edge against the game's
    poses, so it kept re-hanging the legs on the hand its neighbours rode.

    This is the invariant no pass may undo, applied wherever weights are written.
    Which points are legs is not decided here: ``legs_only`` is the item's own
    skeleton's answer, taken before the pose. Height alone cannot decide it (a
    glove hangs below the hip too) and neither can distance (Halo's hand hangs
    beside the outer thigh, nearer than the thigh itself): with a height gate and
    no set, the gloves were taken off the hands and given to the thighs.
    """
    segments = bone_segments(armature)
    if not segments:
        return 0
    arm_names = {name for name in segments if name.endswith(ARM_CHAIN)}
    pelvis = armature.data.bones.get("bip01 pelvis")
    head = armature.data.bones.get("bip01 head")
    if pelvis is None or head is None or not arm_names:
        return 0
    matrix = armature.matrix_world
    hip = matrix @ pelvis.head_local
    up = (matrix @ head.head_local) - hip
    if up.length < 1e-6:
        return 0
    up.normalize()
    world = object_data.matrix_world
    arm_pieces = [(name, segments[name][0], segments[name][1])
                  for name in arm_names]
    torso_pieces = [(name, segments[name][0], segments[name][1])
                    for name in segments
                    if any(word in name for word in ("pelvis", "spine", "chest",
                                                     "clavicle", "neck"))]
    weights = vertex_weights(object_data)
    moved = 0
    for index, ride in weights.items():
        if not any(name in arm_names for name in ride):
            continue
        spot = world @ object_data.data.vertices[index].co
        # Below the hip, in the body's own up direction, so this reads the same
        # whichever way the skeleton happens to be turned.
        if (spot - hip).dot(up) > 0.0:
            continue
        if legs_only is not None and index not in legs_only:
            continue                    # the item's own rig says this is an arm
        _arm, arm_gap = nearest_along(spot, arm_pieces)
        leg, leg_gap = leg_bone_for(spot, segments)
        torso, torso_gap = nearest_along(spot, torso_pieces)
        if leg and (torso is None or leg_gap <= torso_gap):
            bone, support_gap = leg, leg_gap
        else:
            bone, support_gap = torso, torso_gap
        if bone is None or support_gap >= arm_gap:
            # An arm bone can still be the nearest thing to a leg point, so the
            # set has the last word: a point the item's own rig stood on a leg
            # rides that leg even when Halo's hanging hand is nearer it.
            if legs_only is None or leg is None:
                continue
            bone = leg
        for group in object_data.vertex_groups:
            if group.name != bone:
                group.remove([index])
        group = object_data.vertex_groups.get(bone)
        if group is None:
            group = object_data.vertex_groups.new(name=bone)
        group.add([index], 1.0, "REPLACE")
        moved += 1
    if moved:
        log("%s: %d point(s) below the hip were riding an arm bone and now ride "
            "their own leg (%s) - Halo's hand hangs beside the hip, so an arm"
            " was turning the trousers" % (object_data.name, moved, when))
    return moved


def repair_tears(object_data, armature):
    """Run the game-pose tear search again, after the plates were re-hung.

    ``skin()`` shapes the weights against Halo's own poses, and then
    ``hold_the_arms()`` and ``hold_the_shoulders()`` hand whole plates to the arm
    bone. That is the right answer for the plate and a cliff for the surface
    beside it: the plate now turns eighty degrees with the arm while the sleeve
    it used to lie against stays on the clavicle, and the edge between them is
    drawn apart. Nothing measured it, so it shipped.

    Measured on this armour, the shipped .jms drew one edge x7.65 at the game's
    own eighty degree arm pose - a 2.5 unit gap at the shoulder, which is what
    the spikes in game are. So the same search that shaped the weights runs once
    more on the weights as they now stand, and blends the cliff into a gradient
    over the plates' own edges instead of leaving it at one edge.

    Weights only: no vertex moves, so the shape and the rig are untouched. This
    is the last thing done to the binding before the shape check.
    """
    segments = bone_segments(armature)
    names = list(segments)
    if not names:
        return 0
    family = bone_family(armature, names)
    mesh = object_data.data
    world = object_data.matrix_world
    group_names = {group.index: group.name for group in object_data.vertex_groups}
    weights = []
    for vertex in mesh.vertices:
        ride = {group_names[entry.group]: entry.weight for entry in vertex.groups
                if entry.group in group_names and entry.weight > 1e-4}
        weights.append(ride)
    if not any(weights):
        return 0
    weights, given, taken = give_arm_and_torso_their_own(
        weights, mesh, armature, world, segments, group_names)
    if given or taken:
        log("%s: %d point(s) settled on the arm they stand on and %d back on "
            "the torso - a chest plate was being turned by the upper arm and a "
            "shoulder pad by the hand. The tear search smooths the boundary "
            "after this, so the seam is a crease and not a spike"
            % (object_data.name, given, taken))
    weights, settled = settle_tears(weights, mesh, armature, world, names, family)
    weights, chosen = relax_tears(weights, mesh, armature, world, names)
    # The waist jumps from the pelvis to spine1 across three units of surface,
    # because no geometry there rides the spine in between. A blend of one joint
    # cannot close that - it may only lean on a directly jointed bone, and
    # spine1 is two joints from the pelvis - so the gap pass is allowed two.
    wide = {}
    parent, children = bone_tree(armature, names)
    for name in names:
        near = {name}
        for _step in range(2):
            near |= {parent.get(other) for other in near if parent.get(other)}
            near |= {kid for other in list(near) for kid in children.get(other, ())}
        wide[name] = near
    weights, gapped = settle_gaps(weights, mesh, armature, world, names, wide)
    groups = {}
    for name in names:
        groups[name] = (object_data.vertex_groups.get(name)
                        or object_data.vertex_groups.new(name=name))
    seam = 0
    for vertex, ride in zip(mesh.vertices, weights):
        # Last word on the shoulder. Three passes above average weights across
        # edges, and each of them can hand a point back to the clavicle: measured
        # after all of them, the pad's seam still came out clavicle 0.45 against
        # upper arm 0.55, 2.61 units off the arm's own turn. Nothing on this
        # armour may straddle that pair, so it is settled here, once.
        if any("clavicle" in name for name in ride) and any(
                name.endswith("upperarm") for name in ride):
            arm = max((name for name in ride if name.endswith("upperarm")),
                      key=lambda name: ride[name])
            ride = {arm: 1.0}
            seam += 1
        # Which bone carries this point: the arm it stands on, or the torso it
        # sits on. Measured from a bone-coloured render of this model at a
        # ninety degree shoulder: the upper arm's colour ran across the top of
        # the chest and a patch of the hand's colour sat on a shoulder pad, so
        # the chest plate was being turned by the arm and stretched.
        #
        # The arm is judged by the piece it stands nearest along the arm's own
        # path - shoulder joint, elbow, wrist, fingertips - so a point past the
        # elbow can never be the upper arm's and one at the shoulder can never
        # be the hand's. The torso is judged the same way, and the nearer of the
        # two wins: an arm bone may not carry a point inboard of the shoulder,
        # and a torso bone may not carry one out along the sleeve.
        top = sorted(ride.items(), key=lambda pair: -pair[1])[:2]
        total = sum(value for _name, value in top) or 1.0
        keep = {name for name, _value in top}
        if not keep:
            continue
        for group in object_data.vertex_groups:
            if group.name not in keep:
                group.remove([vertex.index])
        for name, value in top:
            groups[name].add([vertex.index], value / total, "REPLACE")
    if gapped:
        log("%s: %d round(s) of the game's poses over the edges whose gap is "
            "over %.1f unit(s) - the waist seam was the last one"
            % (object_data.name, gapped, GAP_LIMIT))
    return settled + chosen


# A fragment is a plate of a single triangle. The item has dozens of them - a
# chipped edge, a rivet - and they are all of it that sits on the body. One that
# has been thrown clear is debris, and it is left out of the export.
FLOATER_GAP = 4.0


def name_materials_by_bitmap(object_data, stem):
    """Name every material after the bitmap it draws with.

    A .jms material name is not a label - it is the exact shader tag name
    tool.exe looks for, and a name no tag answers draws white in game. The item
    arrives with its own names (this one calls the armour "... colour"), and no
    texture or shader in the world is called that, so the model would be asking
    for a tag that cannot exist.

    So each material is named by the part of the body it covers, and the names
    are held in one place by `tag_name`: the suit takes `<item> base map`, the
    head `<item> face`, the neck `<item> body` - or `face`, `body` and the same
    two under `--plain-tags`. An item can bring more parts than those three, and
    two materials cannot share a name: Blender answers a taken name with `.001`,
    and that suffix would go into the .jms and become a tag nobody could make.
    The extras after the neck are therefore numbered - `body 2`, `body 3` - and
    each keeps a name only it holds.
    """
    mesh = object_data.data
    slots = object_data.material_slots
    counts = {}
    tall = {}
    for polygon in mesh.polygons:
        counts[polygon.material_index] = counts.get(polygon.material_index, 0) + 1
        for loop in polygon.loop_indices:
            point = mesh.vertices[mesh.loops[loop].vertex_index].co
            tall[polygon.material_index] = tall.get(polygon.material_index, 0.0) + point.z
    used = sorted(counts)
    if not used:
        return 0
    # Which material is which, from the mesh rather than from the names it
    # arrived with: the surface with the most faces is the suit, and of what is
    # left the one sitting highest is the head - the head is under the helmet and
    # the neck is below it. Reading this off the geometry matters because the
    # names are exactly what cannot be trusted here (an export calls the armour
    # "hair_6", and the ported head's own material is literally called "face").
    largest = max(used, key=lambda index: counts[index])
    rest = [index for index in used if index != largest]
    face_slot = None
    if rest:
        face_slot = max(rest, key=lambda index: tall[index] / counts[index])
    # Lower case: this name is the shader tag's name, and a tag path has none.
    wanted = {largest: ("%s base map" % stem).lower()}
    if face_slot is not None:
        wanted[face_slot] = tag_name(stem, "face")
    # Every other material is a part of the body the item also brought - a strap,
    # a second pair of gloves, a patch of cloth. They cannot all be the neck, and
    # a repeated name would come back as `.001`, so they are numbered in the
    # order they sit up the model: the neck first, then body 2, body 3.
    neck = tag_name(stem, "body")
    extra = 0
    others = [index for index in rest if index != face_slot]
    others.sort(key=lambda index: -(tall[index] / counts[index]))
    for index in others:
        extra += 1
        wanted[index] = neck if extra == 1 else "%s %d" % (neck, extra)
    # Blender's material names are one namespace for the whole file, and a name
    # already in use comes back with ".001" on it - which would become a shader
    # tag that does not exist, so the model would draw white. Anything that is
    # not one of ours is moved off the name first, and moved to a name that the
    # .jms never sees.
    mine = set()
    for index in used:
        material = slots[index].material if index < len(slots) else None
        if material is not None:
            mine.add(material.name)
    for want in set(wanted.values()):
        holder = bpy.data.materials.get(want)
        if holder is not None and holder.name not in mine:
            holder.name = "ported %s" % want
    changed = 0
    for index, want in wanted.items():
        material = slots[index].material if index < len(slots) else None
        if material is None or material.name == want:
            continue
        material.name = want
        changed += 1
    return changed


def merge_thin_materials(object_data, least=4):
    """Fold a material that carries almost no faces into the armour's own.

    Halo asks the game for one shader per material named in the model, and a
    shader that is missing is not an error - it draws white. The item comes with
    a second armour material on a couple of stray faces, which would mean a third
    shader tag to make by hand for no visible difference; those faces are given
    the armour material they belong on. The face keeps its own material.
    """
    mesh = object_data.data
    slots = [slot.material for slot in object_data.material_slots]
    if len(slots) < 3:
        return 0
    counts = [0] * len(slots)
    for polygon in mesh.polygons:
        counts[polygon.material_index] += 1
    face_slots = {index for index, material in enumerate(slots)
                  if material and "face" in material.name.lower()}
    keep = max((index for index in range(len(slots)) if index not in face_slots),
               key=lambda index: counts[index], default=None)
    if keep is None:
        return 0
    folded = 0
    for index in range(len(slots)):
        if index == keep or index in face_slots or counts[index] >= least:
            continue
        for polygon in mesh.polygons:
            if polygon.material_index == index:
                polygon.material_index = keep
        folded += 1
    return folded


def authored_binding(record, items_dir):
    """The item's own skin, read from the container it was extracted from.

    Every point of the armour carries four joints and four weights drawn by the
    artist who made it: the belt on the pelvis, the pouches on the thigh, the
    gloves on the hands. A bind computed here cannot reproduce that - Halo's hand
    hangs beside the hip, so the nearest-bone rule hands the belt and the front
    of the trousers to the hand, and raising the arm draws them up as blades.
    Read the container's own numbers instead, and the suit is bound exactly the
    way it was drawn.

    There are three places the container may be: the catalogue names the folder
    and file it came from, the folder the items were extracted to holds it, and
    the item itself may be its own file. Returns [(position, {bone: weight})],
    or None when it cannot be read.
    """
    name = record.get("file") or record.get("id")
    folders = [record.get("source"), items_dir, record.get("path")]
    path = None
    for folder in folders:
        if not folder or not name:
            continue
        candidate = os.path.join(folder, name)
        if os.path.exists(candidate):
            path = candidate
            break
    if path is None:
        return None
    try:
        import avatar_mesh
        import extract_items
        with open(path, "rb") as handle:
            data = handle.read()
        found = extract_items.choose_asset(avatar_mesh, data,
                                           extract_items.stfs_files(data))
    except Exception as exc:                # a missing pack is not a failure
        log("%s: the item's own weights could not be read (%s)"
            % (record.get("id"), exc))
        return None
    if not found:
        return None
    _facts, batches, _label = found
    pairs = []
    unknown = set()
    for batch in batches:
        for spot, joints, weights in zip(batch["vertices"], batch["joints"],
                                         batch["weights"]):
            held = {}
            for joint, weight in zip(joints, weights):
                if weight <= 0.0:
                    continue
                bone = NXE_BONE.get(int(joint))
                if bone is None:
                    unknown.add(int(joint))
                    continue
                held[bone] = held.get(bone, 0.0) + float(weight)
            if held:
                pairs.append((tuple(spot), held))
    if unknown:
        log("%s: %d authored joint(s) have no Halo bone: %s"
            % (record.get("id"), len(unknown),
               ", ".join(str(joint) for joint in sorted(unknown))))
    if not pairs:
        return None
    log("%s: read the item's own weights - %d point(s) over %d bone(s)"
        % (record.get("id"), len(pairs),
           len({bone for _spot, held in pairs for bone in held})))
    return pairs


def fit_places(authored, points):
    """How the authored vertices map onto the built ones: axis order, scale, shift.

    The item is grown and placed on the biped between import and the bind, and
    the avatar's head is joined under it, so its points are no longer at the
    coordinates the container holds them at. Rather than assume one factor, the
    two point sets are compared: which axis of the authored file is which of the
    mesh's, the scale that makes their extents agree, and the shift that puts
    their low corners together. The best of the six axis orders is the one whose
    mapped points actually land on the mesh's own, measured on a sample.

    Returns (order, scale, shift) or None.
    """
    if not authored or not points:
        return None

    def corners(spots):
        """The span of the shape, ignoring the few points that stick out.

        The ported head is joined under the armour, so a plain bounding box of
        the built points is the head's and the suit's at once. The 2nd and 98th
        percentiles are the armour's own span either way.
        """
        out = []
        for axis in range(3):
            values = sorted(spot[axis] for spot in spots)
            last = len(values) - 1
            out.append((values[int(0.02 * last)], values[int(0.98 * last)]))
        return out

    near_a = corners(authored)
    near_p = corners(points)
    sample = points[::max(1, len(points) // 96)][:96]
    look = authored[::max(1, len(authored) // 600)]
    best = None
    for order in ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1),
                  (2, 1, 0)):
        ratios = []
        for out in range(3):
            span_a = near_a[order[out]][1] - near_a[order[out]][0]
            span_p = near_p[out][1] - near_p[out][0]
            if span_a > 1e-6:
                ratios.append(span_p / span_a)
        if len(ratios) < 2:
            continue
        scale = sorted(ratios)[len(ratios) // 2]
        shift = [near_p[out][0] - near_a[order[out]][0] * scale
                 for out in range(3)]

        def where(spot):
            return tuple(spot[order[out]] * scale + shift[out]
                         for out in range(3))

        reach = 0.01 * max(scale, 1.0)
        hits = 0
        for point in sample:
            if any(max(abs(where(spot)[axis] - point[axis])
                       for axis in range(3)) <= reach for spot in look):
                hits += 1
        score = hits / max(len(sample), 1)
        if best is None or score > best[0]:
            best = (score, order, scale, shift)
    if best is None:
        return None
    log("    the item's own points map onto the built ones by order %s at "
        "x%.3f, hitting %.0f%% of the built points"
        % (best[1], best[2], 100.0 * best[0]))
    if best[0] < 0.5:
        return None
    return best[1], best[2], best[3]


def the_suit_rides_the_bones_it_was_drawn_on(object_data, points, pairs, when,
                                              scale=1.0):
    """Bind the suit to the bones and weights it was drawn on.

    ``points`` are the mesh's authored places - the coordinates it held before
    the turn into Halo's axes and units, which is the space the container's own
    vertices are in, and the same order as the mesh's own vertices, so the two
    are compared point for point. Every point that stands where the item was
    drawn takes that point's own bones and weights, whole: the four joints the
    artist set become the Halo bones they hang from, and nothing else is left on
    the vertex. A point that is not the item's (the ported head, the avatar's
    neck) is left exactly as it was.

    This is the last word on the weights, so no pass after it can hand the belt
    back to the hand. Returns how many points took their authored weights.
    """
    if not pairs or not points:
        return 0
    def bound(places):
        order, reach, shift = places
        cells = {}
        for spot, held in pairs:
            moved = tuple(spot[order[out]] * reach + shift[out]
                          for out in range(3))
            key = tuple(int(math.floor(value * 250.0)) for value in moved)
            cells.setdefault(key, []).append((moved, held))
        limit = 0.01 * max(reach, 1.0)
        found = []
        for index, point in enumerate(points):
            key = tuple(int(math.floor(value * 250.0)) for value in point)
            best, gap = None, 1e9
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        for spot, held in cells.get((key[0] + dx, key[1] + dy,
                                                     key[2] + dz), ()):
                            here = max(abs(spot[axis] - point[axis])
                                       for axis in range(3))
                            if here < gap:
                                best, gap = held, here
            if best is not None and gap <= limit:
                found.append((index, best))
        return found

    # The suit is grown by one factor on its way onto the biped, and this
    # snapshot was taken after that growth and before the turn into Halo's axes
    # - so the room it was drawn in is this room divided by that factor about
    # the origin. That exact map is tried first; only if it does not land on the
    # built points is the fit measured off the two shapes instead.
    matched = bound(((0, 1, 2), scale, (0.0, 0.0, 0.0))) if scale else []
    if len(matched) < 0.5 * len(points):
        places = fit_places([spot for spot, _held in pairs], points)
        if places is None:
            log("%s: the built points do not sit where the item was drawn, so "
                "its own weights are not used (%s)" % (object_data.name, when))
            return 0
        matched = bound(places)
    if not matched:
        log("%s: no point stands where the item was drawn, so its own weights "
            "are not used (%s)" % (object_data.name, when))
        return 0
    for group in object_data.vertex_groups:
        group.remove([index for index, _held in matched])
    groups = {}
    for index, held in matched:
        total = sum(held.values()) or 1.0
        for name, weight in sorted(held.items()):
            group = groups.get(name)
            if group is None:
                group = (object_data.vertex_groups.get(name)
                         or object_data.vertex_groups.new(name=name))
                groups[name] = group
            group.add([index], weight / total, "REPLACE")
    log("%s: %d point(s) ride the bones the item was drawn on, at the weights "
        "it was drawn with (%s)" % (object_data.name, len(matched), when))
    return len(matched)


def shape_audit(object_data, authored, scale=1.0, authored_edges=None):
    """How far the exported mesh's edges are from the ones it was imported with.

    The conversion is allowed to resize the item - one uniform factor - and it is
    not allowed to do anything else to it. This measures every edge of the file
    that ships against the same edge as it was imported, so "the model looks
    exactly like it did" is a number in the report and not a promise: after a
    uniform resize every edge is that one factor longer, and an edge that is not
    was stretched, turned by a pose, or squeezed by a fit.
    """
    mesh = object_data.data
    if not authored or len(authored) != len(mesh.vertices):
        return None
    ratios = []
    pairs = []
    for edge in mesh.edges:
        first, second = edge.vertices
        # An edge the welder or the border-closer added after the snapshot has
        # no authored edge to compare with: its two points were separate corners
        # of the file, and measuring between them reports a stretch that no pose
        # made. Only the edges the item was drawn with are the item's shape.
        if authored_edges is not None and (min(first, second), max(first, second)) not in authored_edges:
            continue
        was = fit_length(fit_between(authored[first], authored[second]))
        if was <= 1e-9:
            continue
        now = fit_length(fit_between(tuple(mesh.vertices[first].co),
                                     tuple(mesh.vertices[second].co)))
        if now <= 1e-9:
            continue
        ratios.append(now / was)
        pairs.append((first, second))
    if not ratios:
        return None
    # One uniform resize is the only change allowed, so the common factor is the
    # resize, and every edge has to share it exactly. The middle ratio is that
    # factor: a handful of stretched edges cannot move the middle of 11223.
    ordered = sorted(ratios)
    resize = ordered[len(ordered) // 2]
    moved, worst = 0, 1.0
    stretched = []
    for ratio, pair in zip(ratios, pairs):
        off = max(ratio / resize, resize / ratio) if ratio > 0.0 else 1e9
        if off > 1.001:
            moved += 1
        worst = max(worst, off)
        stretched.append((off,) + pair)
    # Which edges they are, so the number is a place on the body: the parts the
    # pose draws apart are named, with the bones their ends ride.
    stretched.sort(reverse=True)
    names = {group.index: group.name for group in object_data.vertex_groups}

    def rides(index):
        held = [names.get(entry.group, "?") for entry in
                mesh.vertices[index].groups if entry.weight > 1e-4]
        if not held:
            return "?"
        best = max(((names.get(entry.group, "?"), entry.weight)
                    for entry in mesh.vertices[index].groups),
                   key=lambda pair: pair[1])[0]
        return best.replace("bip01 ", "") + ("+" if len(held) > 1 else "")

    worst_edges = []
    for off, first, second in stretched[:4]:
        spot = mesh.vertices[first].co
        worst_edges.append(
            "x%.2f  #%d[%s] at (%.1f, %.1f, %.1f) -- #%d[%s]"
            % (off, first, rides(first), spot.x, spot.y, spot.z,
               second, rides(second)))
    line = ("shape check: %d edge(s), resize x%.4f, worst edge x%.5f of that, "
            "%d edge(s) stretched by more than 0.1%%"
            % (len(ratios), resize, worst, moved))
    return {"worst": worst, "moved": moved, "counted": len(ratios),
            "resize": resize, "line": line, "edges": worst_edges}


def face_the_world(object_data):
    """Turn any shell that shows the world its back out the right way round.

    Halo draws one side of a triangle. A face wound the wrong way is not dark
    and not clipped - it is simply not there, and the model reads as a hole
    exactly where the surface is complete. The item comes from a renderer that
    draws both sides, so a shell can arrive inside out and look right until it
    is in the game.

    Each shell is judged as a whole, from its own middle: a shell whose faces
    mostly point at that middle is inside out and is turned over. A flat plate
    has no middle worth speaking of - its faces sit square to it, neither in nor
    out - and is left exactly as the item wound it, so the side a person is
    meant to see is never hidden on a guess.
    """
    mesh = object_data.data
    if not mesh.polygons:
        return 0
    parent = list(range(len(mesh.vertices)))

    def find(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for polygon in mesh.polygons:
        corners = list(polygon.vertices)
        for other in corners[1:]:
            first, second = find(corners[0]), find(other)
            if first != second:
                parent[second] = first
    shells = {}
    for polygon in mesh.polygons:
        shells.setdefault(find(polygon.vertices[0]), []).append(polygon.index)
    turn_over = []
    for indices in shells.values():
        if len(indices) < 6:
            continue
        middle = [0.0, 0.0, 0.0]
        seen = 0
        for index in indices:
            for corner in mesh.polygons[index].vertices:
                point = mesh.vertices[corner].co
                for axis in range(3):
                    middle[axis] += point[axis]
                seen += 1
        if not seen:
            continue
        middle = [value / seen for value in middle]
        inward = counted = 0
        for index in indices:
            polygon = mesh.polygons[index]
            normal, centre = polygon.normal, polygon.center
            out = [centre[axis] - middle[axis] for axis in range(3)]
            reach = math.sqrt(sum(value * value for value in out))
            if reach < 1e-6:
                continue
            counted += 1
            if sum(normal[axis] * out[axis] for axis in range(3)) < -0.3 * reach:
                inward += 1
        if counted >= 6 and inward >= 0.8 * counted:
            turn_over.extend(indices)
    if not turn_over:
        return 0
    room = bmesh.new()
    room.from_mesh(mesh)
    room.faces.ensure_lookup_table()
    room.faces.index_update()
    bmesh.ops.reverse_faces(room, faces=[room.faces[index] for index in turn_over
                                        if index < len(room.faces)])
    room.to_mesh(mesh)
    room.free()
    mesh.update()
    return len(turn_over)


def drop_floaters(object_data):
    """Leave out a one-triangle fragment that ended up floating off the body.

    A swing is measured for a whole shell, and a shell that is one triangle has
    no shape for that measurement to read: on this armour one of them was
    carried 0.63 m out from the shoulder and hung in the air beside the chest.
    Measured against the rest of the mesh, the stray is the only fragment more
    than FLOATER_GAP from everything else, so that is the test - a fragment
    near the surface is a rivet and stays exactly where the item put it.
    """
    mesh = object_data.data
    world = object_data.matrix_world
    parent = list(range(len(mesh.vertices)))

    def find(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for polygon in mesh.polygons:
        corners = list(polygon.vertices)
        for other in corners[1:]:
            first, second = find(corners[0]), find(other)
            if first != second:
                parent[second] = first
    shells = {}
    for polygon in mesh.polygons:
        shells.setdefault(find(polygon.vertices[0]), []).append(polygon.index)
    points = [world @ vertex.co for vertex in mesh.vertices]
    drop = set()
    for root, faces in shells.items():
        if len(faces) > 1:
            continue
        corners = set(mesh.polygons[faces[0]].vertices)
        if len(corners) > 3:
            continue
        centre = sum((points[index] for index in corners), Vector()) / len(corners)
        near = min((points[index] - centre).length
                   for index in range(len(points)) if index not in corners)
        if near > FLOATER_GAP:
            drop.add(faces[0])
    if not drop:
        return 0
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.faces[index] for index in sorted(drop)],
                     context="FACES")
    bm.to_mesh(mesh)
    bm.free()
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    mesh.update()
    log("%s: left out %d one-triangle fragment(s) that a swing had thrown clear "
        "of the body - a plate that small has no shape of its own, so it is "
        "bound like its neighbours but not carried by a swing"
        % (object_data.name, len(drop)))
    return len(drop)

# The rim this carries across the opening, in build units: y low, y high, z low,
# z high. The opening itself was measured with a half-unit ray sweep at the leg
# (tools/test_legs.py --fine): the right thigh is open over y -6.5..-5.0 and
# z 28.5..29.0, and the same window is in the .jms, so it is the geometry Halo
# reads and not the pose. The authored .obj is closed over the same lines, and
# the plate points around the opening sit within 0.4 units of the art, so two
# plates that overlap in the art end about one unit short on this build. The rim
# picked here is the lower plate's top edge, which sits at z 27.1..28.2.
THIGH_OPENING = (-7.0, -4.2, 26.9, 28.4)
# How far the rim is carried into the gap: up 1.40, which puts its leading edge
# at z 28.69..30.01 and crosses the opening, and 0.35 in toward the leg's axis,
# which puts the new band behind the upper plate where it cannot change the
# silhouette.
THIGH_TUCK = (-0.35, 0.0, 1.40)


def close_the_thigh_opening(object_data):
    """Carry the thigh's own rim across the gap it can be seen through.

    The opening, measured rather than guessed: a horizontal ray swept every half
    unit over the right thigh finds no surface at any depth over y -6.5..-5.0,
    z 28.5..29.0 - the leg is see-through there, front to back. The authored
    `.obj` is closed over exactly those lines, and the shipped .jms carries the
    same window, so this is the model and not the pose that opens it.

    Nothing is invented and nothing is moved. The plate already has a rim along
    the opening; that rim is extruded into the gap and the new band is carried
    up 1.40 and in 0.35, behind the upper plate - so the window closes at the
    surface the plate already describes and the silhouette is unchanged. The
    new points take the weights and material of the rim they were grown from,
    and the band's texture coordinates are laid out beside the rim's own
    column of the sheet (the rim edges lie along one column, so copying them
    drew a single stretched line of paint), so Halo draws them as the plate
    and moves them with the same bone.

    The band is pinned to the measured opening: on a build where it holds no rim
    edge this does nothing and says so, rather than carrying some other plate
    somewhere it was never meant to go. Whether the leg is then closed is not
    decided here - tools/test_legs.py owns that, and the release gate runs its
    half-unit sweep - because a probe written into this function measured at the
    wrong point and would have called a front opening closed. That opening is
    joined separately, by join_the_right_thigh_seam below.
    Returns (edges extruded, points added).
    """
    mesh = object_data.data
    matrix = object_data.matrix_world
    inside = matrix.inverted()
    low_y, high_y, low_z, high_z = THIGH_OPENING
    working = bmesh.new()
    working.from_mesh(mesh)
    working.verts.ensure_lookup_table()
    rim = []
    for edge in working.edges:
        if len(edge.link_faces) != 1:
            continue
        middle = matrix @ ((edge.verts[0].co + edge.verts[1].co) / 2.0)
        if (middle.x > 0.0 and low_y < middle.y < high_y
                and low_z < middle.z < high_z):
            rim.append(edge)
    if not rim:
        working.free()
        log("%s: the measured thigh opening holds no rim edge on this build - "
            "nothing carried across it" % object_data.name)
        return 0, 0
    # The rim's own texture coordinates, read before the band is built. The
    # rim edges lie along one column of the atlas, so a band that copies them
    # reads a single line of the sheet: the v354 build had 8 zero-area UV
    # triangles there. The band is laid out beside that line instead (below).
    entry = working.loops.layers.uv.active
    rim_uv = {}
    if entry is not None:
        for edge in rim:
            if len(edge.link_loops) != 1:
                continue
            loop = edge.link_loops[0]
            rim_uv[loop.vert] = loop[entry].uv.copy()
            rim_uv[loop.link_loop_next.vert] = loop.link_loop_next[entry].uv.copy()
    grown = bmesh.ops.extrude_edge_only(working, edges=rim)
    fresh = [item for item in grown["geom"] if isinstance(item, bmesh.types.BMVert)]
    faces = [item for item in grown["geom"] if isinstance(item, bmesh.types.BMFace)]
    offset = inside.to_3x3() @ Vector(THIGH_TUCK)
    for point in fresh:
        point.co += offset
    # Every new point rides the rim point it grew from: same vertex groups, so
    # the .jms writes the same bones, and the same deform values the game uses.
    deform = working.verts.layers.deform.active
    if deform is not None and fresh:
        settled = [point for point in working.verts if point not in fresh]
        for point in fresh:
            nearest = min(settled, key=lambda other: (other.co - point.co).length)
            point[deform].clear()
            for group, weight in nearest[deform].items():
                point[deform][group] = weight
    for face in faces:
        beside = None
        for edge in face.edges:
            for other in edge.link_faces:
                if other is not face:
                    beside = other
                    break
            if beside is not None:
                break
        if beside is not None:
            face.material_index = beside.material_index
            face.smooth = True
            if face.normal.dot(beside.normal) < 0.0:
                face.normal_flip()
        # Lay the band out beside the rim's own column: a new corner takes its
        # rim corner's coordinate and steps sideways, perpendicular to the rim
        # edge in UV, by 0.45 of the rim edge's own span. The rim corners keep
        # the coordinates they already carry. Same texel density as the plate
        # it continues, and a real area on the sheet. Which rim corner a new
        # corner stands on is read from position: step back by the offset the
        # band was moved and take the nearer rim corner.
        if rim_uv:
            along = [loop for loop in face.loops if loop.vert in rim_uv]
            raised = [loop for loop in face.loops if loop.vert not in rim_uv]
            if len(along) == 2 and len(raised) == 2:
                base_a = raised[0].vert.co - offset
                base_b = raised[1].vert.co - offset
                if ((base_a - along[1].vert.co).length_squared
                        + (base_b - along[0].vert.co).length_squared
                        < (base_a - along[0].vert.co).length_squared
                        + (base_b - along[1].vert.co).length_squared):
                    along.reverse()
                    raised.reverse()
                uv_a = along[0][entry].uv.copy()
                uv_b = along[1][entry].uv.copy()
                across = uv_b - uv_a
                if across.length_squared > 1e-12:
                    step = Vector((-across.y, across.x)) * 0.45
                    if not all(0.0 <= corner.x + step.x <= 1.0
                               and 0.0 <= corner.y + step.y <= 1.0
                               for corner in (uv_a, uv_b)):
                        step = -step
                    raised[0][entry].uv = uv_a + step
                    raised[1][entry].uv = uv_b + step
    working.to_mesh(mesh)
    working.free()
    mesh.update()
    # The plug is the one place the build adds points the export does not hold:
    # mark them so the identity gate can name them instead of either hiding
    # them or failing on a deliberate repair.
    first = len(mesh.vertices) - len(fresh)
    layer = mesh.attributes.get("thigh_plug")
    if layer is None:
        layer = mesh.attributes.new("thigh_plug", "INT", "POINT")
    for index in range(first, len(mesh.vertices)):
        layer.data[index].value = 1
    return len(rim), len(fresh)


# The slot between the thigh's own two sheets, in build units: x low, x high,
# z low, z high. Measured on v288 with a half-unit ray sweep: from z 29.6 up
# past z 31.8 the ray from the front at y -5.0, -4.9 and -4.8 found the back
# plate 4 units behind the leg's axis and nothing in front of it. The front
# sheet's rim runs (4.37,-4.52,28.61) to (3.91,-5.37,33.47); the inner sheet's
# runs (4.42,-5.23,29.25) to (3.94,-5.48,34.17); they are 0.55 to 0.75 units
# apart, and the authored .obj is closed across them.
INNER_SEAM = (3.60, 4.60, 28.40, 35.20)


def join_the_right_thigh_seam(object_data):
    """Join the thigh's front sheet to the inner sheet across the measured slot.

    Measured, not guessed. A half-unit ray sweep from the front found no surface
    at y -5.0, -4.9 and -4.8 from z 29.6 up past z 31.8 - the first thing the
    ray hit was the back plate, about four units behind the leg's axis. The
    authored .obj is closed over exactly those lines. More than that: the LEFT
    leg of this same build is closed there, with three faces spanning the 0.9
    units between its two sheets. So this is not the art and not the pose - the
    right thigh's front sheet and inner sheet are the same two sheets the left
    leg joins, and the right leg is missing the join between them.

    Nothing is invented and nothing is moved. Both rims are already on the
    build; the faces added here are those two rims joined. Every vertex keeps
    its weights because every vertex already had them, so the strip deforms
    with the plate it belongs to and cannot be dragged anywhere the rims do not
    already go. The texture is one colour taken from the plate's edge: the two
    rims are in different UV islands, and interpolating between them smeared
    the whole atlas across a strip less than a unit wide. On a build where the
    rims are not where they were measured this does nothing and says so, rather
    than webbing two unrelated plates together. Returns how many faces were
    added.
    """
    mesh = object_data.data
    matrix = object_data.matrix_world
    low_x, high_x, low_z, high_z = INNER_SEAM
    working = bmesh.new()
    working.from_mesh(mesh)
    working.verts.ensure_lookup_table()
    working.faces.ensure_lookup_table()
    uv_layer = working.loops.layers.uv.active
    front = {}
    inner = {}
    material = None
    for face in working.faces:
        normal = face.normal
        middle = matrix @ face.calc_center_median()
        if not (3.0 <= middle.z <= 36.0 and middle.x > 0.0 and middle.y < 0.0):
            continue
        is_front = normal.x > 0.9 and abs(normal.y) < 0.25
        is_inner = normal.y > 0.85 and 0.2 < normal.x < 0.6
        if not (is_front or is_inner):
            continue
        if is_front and material is None:
            material = face.material_index
        for loop in face.loops:
            point = matrix @ loop.vert.co
            if not (low_x <= point.x <= high_x and low_z <= point.z <= high_z):
                continue
            spot = loop[uv_layer].uv.copy() if uv_layer is not None else None
            if is_front and -5.45 <= point.y <= -4.35:
                front.setdefault(loop.vert, spot)
            elif is_inner and -5.60 <= point.y <= -4.95:
                inner.setdefault(loop.vert, spot)
    outer_rim = sorted(front, key=lambda vert: (matrix @ vert.co).z)
    inner_rim = sorted(inner, key=lambda vert: (matrix @ vert.co).z)
    if len(outer_rim) < 2 or len(inner_rim) < 2:
        working.free()
        log("%s: the measured thigh seam holds no two rims on this build - "
            "nothing joined across it" % object_data.name)
        return 0
    where = {vert: matrix @ vert.co for vert in outer_rim + inner_rim}
    gaps = []
    added = 0
    thin = 0
    seen = set()
    for first, second in zip(outer_rim, outer_rim[1:]):
        near_first = min(inner_rim, key=lambda vert: (where[vert] - where[first]).length)
        near_second = min(inner_rim, key=lambda vert: (where[vert] - where[second]).length)
        if near_first is near_second:
            continue
        if ((where[near_first] - where[first]).length > 1.20
                or (where[near_second] - where[second]).length > 1.20):
            continue
        corners = (first, second, near_second, near_first)
        key = tuple(sorted(vert.index for vert in corners))
        if len(set(key)) < 3 or key in seen:
            continue
        try:
            face = working.faces.new(corners)
        except ValueError:
            continue
        seen.add(key)
        # A pair where the inner rim's corner has come almost onto the line the
        # outer rim runs on makes a sliver, not a panel: the top pair measured
        # under a tenth of a square unit and its normal turned outboard
        # (0.24, -0.93, -0.28) because the quad is nearly edge-on. It closes
        # nothing the pair below it does not already close, so it is dropped
        # rather than shipped as a face that shades oddly.
        if face.calc_area() < 0.12:
            working.faces.remove(face)
            thin += 1
            continue
        if material is not None:
            face.material_index = material
        face.smooth = True
        face.normal_update()
        # Winding follows the sheet this face continues. The sign of the
        # normal's x alone was not enough: one of the three came out at
        # (0.24, -0.93, -0.28), a sliver leaning outboard, while the sheets it
        # joins face (1.00, 0.07, 0.00). The adjacent face across a shared edge
        # is the reference that cannot be talked past.
        for edge in face.edges:
            beside = next((other for other in edge.link_faces
                           if other is not face), None)
            if beside is not None:
                if face.normal.dot(beside.normal) < 0.0:
                    face.normal_flip()
                break
        if uv_layer is not None:
            # One colour, taken from the plate's edge. The two rims sit in
            # different UV islands - the front sheet's corners measure
            # (1.11, 0.56) and (1.49, 0.00), the inner sheet's (-1.62, -3.46)
            # and (-3.50) - so giving each corner its own sheet's coordinate
            # dragged every island between them across the strip: uv-area 1.55
            # and 1.79 on its two wide faces, which is a smear of everything the
            # atlas holds, not paint. The strip is under one unit wide, so the
            # plate's edge colour is what it has to draw.
            spot = None
            if front.get(first) is not None and front.get(second) is not None:
                spot = (front[first] + front[second]) / 2.0
            if spot is not None:
                for loop in face.loops:
                    loop[uv_layer].uv = spot
        gaps.append((where[first], where[near_first]))
        added += 1
    working.to_mesh(mesh)
    working.free()
    mesh.update()
    widths = [((second - start).length) for start, second in gaps]
    log("%s: joined the thigh's front sheet to the inner sheet across the "
        "measured slot - %d face(s) added between two rims that were already "
        "there, %.2f to %.2f units apart%s; no point added, no point moved, and "
        "the left leg already carries the same strip"
        % (object_data.name, added, min(widths or [0.0]), max(widths or [0.0]),
           "" if not thin else ", %d sliver(s) dropped" % thin))
    return added


def skin(object_data, armature, influences=2, rigid=False, given=None,
         joints=None):
    """Distance weighting against the biped, so shells and open meshes work.

    Bone heat weighting fails on the single-sided shells most avatar items are,
    so this uses distance to each deform bone's segment instead: predictable,
    never throws, and gives the same weights every run.

    ``rigid`` binds the whole object to one bone - the one nearest most of its
    vertices. A ring or a badge is a solid piece: spreading it over two bones only
    stretches it when they move apart, and giving each vertex its own nearest bone
    tears it in half down the middle.
    """
    segments = bone_segments(armature)
    names = list(segments)
    mesh = object_data.data
    world = object_data.matrix_world
    # Where each bone actually runs on THIS body. Halo's segments are a
    # different body's: its hand bone hangs beside the hip and its elbow sits
    # another distance down the arm, so binding by them put a shoulder pauldron
    # on the forearm - eleven units above the elbow the forearm bone starts at,
    # so the turn flung it out as a flat fin beside the shoulder - and put the
    # whole lower-arm shell on the hand, which turns it about the wrist and is
    # the mangled forearm. ``joints`` is the item's own joints carried into
    # Halo's pose by the same turns the mesh gets (stand_in_halo_pose), so a
    # plate is measured against the joint it actually hangs from.
    measure = {}
    for name, span in (joints or segments).items():
        measure[name] = (Vector(span[0]), Vector(span[1]))
    measured = [name for name in names if name in measure]

    if rigid:
        votes = {}
        for vertex in mesh.vertices:
            point = world @ vertex.co
            nearest = min(measured if measured else names,
                          key=lambda name: point_segment_distance(point, *measure[name]))
            votes[nearest] = votes.get(nearest, 0) + 1
        chosen = max(votes, key=votes.get)
        object_data.vertex_groups.new(name=chosen).add(
            [vertex.index for vertex in mesh.vertices], 1.0, "REPLACE")
        tally = {chosen: float(len(mesh.vertices))}
    else:
        # Inverse-square falloff first: nearest bone dominant, weights summing
        # to 1. Then the smoothing pass, which is what keeps a sleeve whole
        # when the joint under it turns.
        #
        # Only the nearest bone and the bones it is jointed to are candidates.
        # Taking the two nearest segments outright looked reasonable and was
        # not: the upperarm's segment passes within millimetres of the neck's
        # and the clavicle's at a shoulder, so a point there could be handed
        # 'neck and upperarm', which is a pair no joint connects and which tears
        # itself in half at eighty degrees. A vertex may blend with the bone it
        # rides and the ones that bone hangs from or carries - nothing else.
        family = bone_family(armature, names)
        parent, children = bone_tree(armature, names)
        nearest = []
        if given is not None:
            # Measured on the avatar's own skeleton before the mesh was posed
            # into Halo's rest pose (see stand_in_halo_pose). Which part a point
            # belongs to is its own joint's answer, not the nearest Halo bone's:
            # Halo's hand hangs beside this body's hip, so a hip point is nearer
            # a finger bone than its own thigh, and binding it there tore the
            # hip x17 apart the moment the game bent an elbow.
            nearest = [dict(ride) for ride in given]
        for vertex in (mesh.vertices if given is None else ()):
            point = world @ vertex.co
            ridden = min(measured if measured else names,
                         key=lambda name: point_segment_distance(
                             point, *measure[name]))
            # A point past the far end of a bone is not on that bone any more:
            # it is past the joint the bone ends in, which is where the next
            # bone takes over. Shaped armour makes this visible - a pauldron
            # sits outside the shoulder, so the clavicle's segment is the
            # nearest thing to it while the plate actually hangs off the arm -
            # and weighting it to the clavicle leaves the pad on the chest
            # while the arm swings out from under it. Same at the near end.
            # A vertex never rides a bone it has not reached. A point behind a
            # bone's head belongs to the bone that carries it, and the walk
            # keeps going up until that bone's head too is behind the point; a
            # point past a bone's far end belongs to the bone that joint leads
            # to. Two steps were not enough - a pauldron can be two bones above
            # the one that happened to be nearest - and it is this rule that
            # stops a shoulder plate taking the elbow's bone and a lower-arm
            # shell taking the wrist's.
            for _step in range(len(measured) or len(names)):
                head, tail = measure[ridden]
                axis = tail - head
                long_enough = axis.length_squared
                if long_enough < 1e-12:
                    break
                how_far = (point - head).dot(axis) / long_enough
                # The move is only taken when the bone it moves to fits the
                # vertex better than the one it is on. A hip point sits below
                # the pelvis' own head and belongs to the pelvis all the same;
                # a shoulder pauldron above the elbow fits the upper arm far
                # better than the forearm, and that is the difference this rule
                # is for.
                if how_far > 1.0:
                    onward = [name for name in (children.get(ridden) or ())
                              if name in measure]
                    if not onward:
                        break
                    best = min(onward, key=lambda name: point_segment_distance(
                        point, *measure[name]))
                    if (point_segment_distance(point, *measure[best])
                            >= point_segment_distance(point, *measure[ridden])):
                        break
                    ridden = best
                elif how_far < 0.0:
                    up = parent.get(ridden)
                    if not up or up not in measure:
                        break
                    if (point_segment_distance(point, *measure[up])
                            >= point_segment_distance(point, *measure[ridden])):
                        break
                    ridden = up
                else:
                    break
            allowed = family[ridden]
            scored = sorted(
                ((point_segment_distance(point, head, tail), name)
                 for name, (head, tail) in measure.items()
                 if name in allowed),
                key=lambda pair: pair[0])[:influences]
            if not scored:
                scored = [(point_segment_distance(point, *measure[ridden]),
                           ridden)]
            nearest.append({name: 1.0 / max(distance, 1e-4) ** 2
                            for distance, name in scored})
        weights = smooth_by_position(nearest, mesh, kin=family)
        ported = take_port_tag(object_data, mesh)
        if len(ported) >= BODY_TRANSFER_MIN:
            weights, copied = transfer_from_body(weights, mesh, ported, world)
        else:
            copied = 0
            if ported:
                log("%s: the avatar under this item is %d point(s) - the rest of "
                    "its body was cut away for the costume - so there is no body "
                    "to copy weights from and the item keeps the bones its own "
                    "distance to the skeleton gave it"
                    % (object_data.name, len(ported)))
        if copied:
            # A plate is one solid piece, so every vertex of it has to ride the
            # same blend: the average of what the body under the whole plate
            # rides. Smoothing along the shell's own edges is what makes that
            # happen - a pauldron reaches its own average in a few passes, while
            # the suit, spanning the waist and both hips, keeps its gradient.
            # Nothing is thresholded: the shell's size decides by itself.
            weights = smooth_by_position(weights, mesh,
                                         passes=PLATE_SMOOTH_PASSES, kin=family)
            log("%s: bound %d vertex/vertices to the weights of the avatar body "
                "under them, then smoothed each shell along its own edges (%d passes)"
                % (object_data.name, copied, PLATE_SMOOTH_PASSES))
        # The tear search exists to repair what distance weighting does to a
        # surface it has no part map for. A body that came with its own joints
        # does have one, and the search was then free to walk a chest point at
        # the centre line - two units from Halo's spine1 - on to an upper arm
        # because the arms had to swing past it. The weights are not torn up,
        # so nothing is asked to repair them.
        weights, settled = settle_tears(weights, mesh, armature, world, names,
                                        family)
        if settled:
            log("%s: settled the torn strip against the game's own deformation "
                "- %d round(s) at %s"
                % (object_data.name, settled,
                   "%d poses over the whole body" % len(halo_pose.BODY_POSES)))
        weights, chosen = relax_tears(weights, mesh, armature, world, names)
        if chosen:
            log("%s: chose each torn point's bones against the game's own "
                "deformation - %d round(s) over %d body poses, until no edge "
                "stretched past x%.1f"
                % (object_data.name, chosen, len(halo_pose.BODY_POSES), TEAR_LIMIT))
        groups = {name: object_data.vertex_groups.new(name=name) for name in names}
        tally = {}
        for index, own in enumerate(weights):
            total = sum(own.values()) or 1.0
            for name, weight in own.items():
                groups[name].add([index], weight / total, "REPLACE")
                tally[name] = tally.get(name, 0.0) + weight / total
    object_data.parent = armature
    object_data.matrix_parent_inverse = armature.matrix_world.inverted()
    modifier = object_data.modifiers.new(name="Armature", type="ARMATURE")
    modifier.object = armature
    total = sum(tally.values()) or 1.0
    top = sorted(tally.items(), key=lambda pair: -pair[1])[:3]
    bound = ", ".join("%s %.0f%%" % (name, weight * 100.0 / total)
                      for name, weight in top)
    if rigid:
        log("bound %s rigidly to %s" % (object_data.name, bound))
    else:
        log("skinned %s to %d bones (%s)" % (object_data.name, len(names), bound))
    return bound

# --------------------------------------------------------------------- output

def jms_name(stem, suffix=""):
    """The .jms name tool.exe reads: <permutation> <lod>.JMS.

    The LOD word is not decoration: Tool builds a model's markers from the
    superhigh LOD only, so a model whose file name omits the word depends on
    Tool's default for it - and the docs promise nothing there. Writing it makes
    the marker import unconditional; Tool strips it off the permutation name.
    """
    return "%s%s %s.jms" % (stem, suffix, MODEL_LOD)


# Halo's node frames against Blender's bone frames.
#
# A node's turn is not free-form. Halo's animation graph writes each node's
# rotation into that node's own frame, so a block whose frames carry a fixed
# roll still composes to the right bone POSITIONS - the bind looks perfect in
# Blender, which deforms through the armature and never reads the block - while
# every animated joint turns about a wrongly rolled axis. Arms swing furthest
# from their bind, so they are where it shows first and worst: they fly out and
# the sleeve is drawn as stretched bands.
#
# Measured against Halo, not guessed. Exporting this rig and composing each
# node's frame the way ``jms_check`` composes them gives a frame that differs
# from Halo's own ``spartan.jms`` by the SAME 90 degree roll on all 19 nodes
# (worst deviation 0.000005 across the block), and stored translations that are
# that same roll of Halo's. The pelvis is the node whose frame is the model's,
# and Halo stores it as (0.5, 0.5, 0.5, 0.5); this rig gave (0, 0.7071, 0.7071,
# 0), the same rotation rolled 90 degrees about -z. Rolling here reproduces
# Halo's stored turn for every one of the 19 nodes, so what the engine reads is
# the cyborg's own skeleton rather than one that merely lands on its joints.
#
# The cause is Blender's bone space (a bone's length runs along its local Y)
# against the axes Halo's .jms files use, which is the same for every Blender
# rig, so this applies to the first-person arms model too.
NODE_FRAME_ROLL = (0.0, 0.0, -0.7071067811865476, 0.7071067811865476)


def _quaternion_product(first, second):
    ax, ay, az, aw = first
    bx, by, bz, bw = second
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def jms_node_rows(armature):
    """The node block a .jms writes, as numbers, for the exporter and the skin.

    One place decides a node's turn, its spot and its links, so the weights are
    shaped against the same frames tool.exe will bake.

    Halo's own biped is written in the one order its animation graph stores. The
    order here is the node index Tool bakes into the gbxmodel, and an animation
    addresses a bone by that index: the same 19 names in Blender's order make a
    different node list, which the engine answers with "the model '...' and the
    animation graph '...' don't match" - and, were the checksum forced to agree,
    would animate the wrong bones. The table's own child and sibling links go in
    with it, so the node block is exactly the retail cyborg's.

    A node is written in its PARENT's space, not the model's. Halo's own biped
    says so: the marine's calf sits 15.87 along its thigh's X axis, not at its
    model-space position, and tool builds every bone from its parent's frame plus
    this line. Written in model space instead, the skeleton piles up - every bone
    placed as if it hung off the origin.

    A .jms stores each node's turn INVERTED - the inverse of the node's rotation
    against its parent. Written the natural way round, every bind frame tool.exe
    bakes comes out inverted and the engine draws the mesh as a heap of stretched
    triangles, while the .blend, which deforms through the armature and never
    reads this block, still looks perfect. Halo's own spartan.jms is the proof:
    its node block only rebuilds the cyborg's bone positions (-0.82/0/39.44, head
    60.91, hands 35.23) when each stored turn is applied transposed, i.e.
    stored = the inverse of the node's own turn - the same inversion BlueStreak
    writes as "quat -rot.x -rot.y -rot.z rot.w".

    The header's second field is not a version or a constant: it is the model's
    node list checksum, and tool.exe copies it into the gbxmodel. The engine
    refuses a biped whose model and animation graph carry different nonzero
    values with "the model '...' and the animation graph '...' don't match" and
    then will not animate it - which is why BlueStreak's constant 3251 fails even
    with a correct skeleton. Halo's own cyborg .jms and graph both carry
    1828349080, and the biped's block is that same list in that same order. A
    model no graph drives (the arms) carries 0, which the engine reads as "do
    not compare checksums"; the arms must stay a globals model.

    Returns (order, index_of, rows, checksum), each row being
    (name, first_child, next_sibling, turn, spot).
    """
    bones = list(armature.data.bones)
    by_name = {bone.name: bone for bone in bones}
    names = [bone.name for bone in bones]
    biped = len(names) == len(BIPED_NODES) and set(names) == set(BIPED_NODE_ORDER)
    order = list(BIPED_NODE_ORDER) if biped else names
    index_of = {name: index for index, name in enumerate(order)}
    if biped:
        parent_of = {row[0]: (order[row[3]] if row[3] >= 0 else None)
                     for row in BIPED_NODES}
        first_child = {row[0]: row[1] for row in BIPED_NODES}
        next_sibling = {row[0]: row[2] for row in BIPED_NODES}
    else:
        parent_of = {bone.name: (bone.parent.name if bone.parent else None)
                     for bone in bones}
        children = {name: [] for name in order}
        for bone in bones:
            if bone.parent:
                children[bone.parent.name].append(bone.name)
        first_child = {name: -1 for name in order}
        next_sibling = {name: -1 for name in order}
        for bone in bones:
            own = bone.name
            kids = list(children[own])
            if kids:
                first_child[own] = index_of[kids[0]]
            for left, right in zip(kids, kids[1:]):
                next_sibling[left] = index_of[right]
    checksum = BIPED_NODE_CHECKSUM if biped else 0
    rows = []
    for own in order:
        bone = by_name[own]
        if parent_of[own]:
            frame = (by_name[parent_of[own]].matrix_local.inverted()
                     @ bone.matrix_local)
        else:
            frame = bone.matrix_local
        turn = frame.to_quaternion()
        # Conjugate it: negating the vector part of a unit quaternion is its
        # inverse, and mathutils exposes the components writable.
        turn.x, turn.y, turn.z = -turn.x, -turn.y, -turn.z
        spot = frame.translation
        head = [spot.x, spot.y, spot.z]
        if parent_of[own]:
            # Blender's axes into Halo's: a 90 degree roll about -z carries
            # (x, y, z) to (y, -x, z), and a node's turn is that axis change, so
            # the quaternion's vector part rolls with it while w stays put. The
            # translation is in the same parent frame, so it rolls too.
            turn.x, turn.y, turn.z, turn.w = (turn.y, -turn.x, turn.z, turn.w)
            head = [head[1], -head[0], head[2]]
        else:
            # A root has no parent frame to be relative to, so the roll is the
            # frame itself: q * roll rather than q rolled by it.
            turn.x, turn.y, turn.z, turn.w = _quaternion_product(
                NODE_FRAME_ROLL, (turn.x, turn.y, turn.z, turn.w))
        rows.append((own, first_child[own], next_sibling[own],
                     (turn.x, turn.y, turn.z, turn.w),
                     (head[0], head[1], head[2])))
    return order, index_of, rows, checksum


def shader_gaps(object_data, most=48):
    """Every material this model names that its shader cannot be drawn with.

    Read from the material's own node tree, and from its bitmap where the
    material's own faces point: a face sheet that was never written leaves the
    item's own atlas padding blank under the face, and that samples as one
    colour (see shader_guard). A body sheet of one flat colour is the item's own
    paint and is not a fault.

    Returns [(material name, why)] - empty when every shader the model names has
    a base map behind it.
    """
    mesh = object_data.data
    if not mesh.materials:
        return [("(no material)", "the model names no material at all")]
    layers = list(mesh.uv_layers)
    gaps = []
    for index in sorted({polygon.material_index for polygon in mesh.polygons}):
        slot = mesh.materials[index] if index < len(mesh.materials) else None
        name = (slot.name if slot is not None else "(no material)")
        image = None
        if slot is not None and slot.use_nodes and slot.node_tree:
            for node in slot.node_tree.nodes:
                if node.type == "TEX_IMAGE" and node.image is not None:
                    image = node.image
                    break
        if image is None:
            gaps.append((name, shader_guard.gap(name, False, 0)))
            continue
        width = image.size[0] if image.size else 0
        height = image.size[1] if image.size else 0
        if width <= 0 or height <= 0:
            gaps.append((name, shader_guard.gap(name, True, 0)))
            continue
        colours = set()
        if layers:
            try:
                pixels = list(image.pixels)
            except (RuntimeError, ValueError):  # an image Blender never loaded
                pixels = []
            faces = [polygon for polygon in mesh.polygons
                     if polygon.material_index == index]
            step = max(1, len(faces) // max(most, 1))
            for polygon in faces[::step]:
                if not polygon.loop_indices:
                    continue
                uv = (mesh.uv_layers.get("uv0") or layers[0]).data[
                    polygon.loop_indices[0]].uv
                x = int((uv[0] % 1.0) * (width - 1))
                y = int((uv[1] % 1.0) * (height - 1))
                at = (y * width + x) * 4
                if at + 2 < len(pixels):
                    colours.add(tuple(round(value, 2)
                                      for value in pixels[at:at + 3]))
        why = shader_guard.gap(name, True, len(colours))
        if why:
            gaps.append((name, why))
    return gaps


def pads_stay_on_the_shoulder_in_jms(path, armature, object_data=None):
    """Keep every shoulder pad on its own upper arm whole in the exported .jms.

    The pad is found the way the skin gate finds one - by where it stands, not
    by the bone it already rides - because the Blender mesh and the exported
    triangle list do not always agree about which faces join a pad to the
    chest. The skin pass has already put every pad on bip01 l/r upperarm at
    full weight, one bone whole, so the plate turns with the arm about Halo's
    shoulder joint and caps it when the arm is out; this is the same rule said
    once more on the file the game reads, the only place that matters.
    """
    try:
        with open(path, "r", encoding="latin-1") as handle:
            lines = [line.rstrip("\r\n") for line in handle]
    except OSError:
        return 0
    if not lines:
        return 0
    head = lines[0].split("\t")
    if len(head) < 3:
        head = lines[0].split()
    count = int(head[2])
    nodes = []
    for index in range(count):
        field = lines[1 + index].split("\t")
        nodes.append(field[0] if len(field) >= 10 else lines[1 + index].split()[0])
    at = 1 + count
    at += 1 + int(lines[at])
    at += 1 + int(lines[at])
    at += 1 + int(lines[at])
    verts = int(lines[at])
    at += 1
    points, spots = [], []
    for index in range(verts):
        field = lines[at + index].split("\t")
        if len(field) < 9:
            field = lines[at + index].split()
        points.append((float(field[1]), float(field[2]), float(field[3])))
        spots.append(at + index)
    at += verts
    faces = int(lines[at])
    at += 1
    triangles = []
    for index in range(faces):
        field = lines[at + index].split("\t")
        if len(field) < 5:
            field = lines[at + index].split()
        triangles.append((int(field[2]), int(field[3]), int(field[4])))
    joints = {}
    arm_nodes = {}
    chest_node = None
    for index, name in enumerate(nodes):
        if name.endswith("spine1"):
            chest_node = index
        if not name.endswith("upperarm"):
            continue
        side = name.split()[1]
        bone = armature.data.bones.get(name)
        if bone is None:
            continue
        joints[side] = armature.matrix_world @ bone.head_local
        arm_nodes[side] = index
    if not joints or chest_node is None:
        return 0

    # Points at one 4-decimal position are one point, and points joined by a
    # triangle are one piece: the gate's own welding, so a pad is a pad here.
    canon = []
    weld = {}
    for index, point in enumerate(points):
        key = (round(point[0], 4), round(point[1], 4), round(point[2], 4))
        canon.append(weld.setdefault(key, index))
    parent = list(range(len(points)))

    def root(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(one, two):
        one, two = root(canon[one]), root(canon[two])
        if one != two:
            parent[two] = one

    for triangle in triangles:
        union(triangle[0], triangle[1])
        union(triangle[1], triangle[2])
        union(triangle[2], triangle[0])
    pieces = {}
    for index in range(len(points)):
        pieces.setdefault(root(canon[index]), []).append(index)

    moved = 0
    for members in pieces.values():
        if not 100 <= len(members) <= 1200:
            continue
        low = [min(points[index][axis] for index in members) for axis in range(3)]
        high = [max(points[index][axis] for index in members) for axis in range(3)]
        if math.dist(low, high) > 18.0:
            continue
        middle = [(low[axis] + high[axis]) / 2.0 for axis in range(3)]
        side = "l" if middle[1] > 0 else "r"
        # Halo's own arm joints stand 5.5 units above the avatar's, which puts
        # the helmet's cheek plate 7.5 from the shoulder joint, 3.5 above it;
        # a pauldron caps its joint or hangs below it and never stands above.
        if (side not in joints or math.dist(middle, joints[side]) > 9.0
                or middle[2] > joints[side][2]):
            continue
        node = arm_nodes[side] if side in arm_nodes else chest_node
        # A pad already on its own arm bone for most of its corners - the skin
        # pass's own rule - is left alone; what is left here is a pad the
        # exported triangles hand to another bone.
        riding = 0
        for index in members:
            field = lines[spots[index]].split("\t")
            if len(field) < 9:
                field = lines[spots[index]].split()
            if field[0].strip() == str(node):
                riding += 1
        if riding * 2 > len(members):
            continue
        if object_data is not None:
            from mathutils import kdtree
            tree = kdtree.KDTree(len(object_data.data.vertices))
            for index, vertex in enumerate(object_data.data.vertices):
                tree.insert(object_data.matrix_world @ vertex.co, index)
            tree.balance()
            group = object_data.vertex_groups.get("bip01 %s upperarm" % side)
            if group is None:
                group = object_data.vertex_groups.new(name="bip01 %s upperarm" % side)
            for index in members:
                _co, at, distance = tree.find(Vector(points[index]))
                if distance > 0.002:
                    continue
                for other in object_data.vertex_groups:
                    if other.name != group.name:
                        other.remove([at])
                group.add([at], 1.0, "REPLACE")
        for index in members:
            field = lines[spots[index]].split("\t")
            if len(field) < 9:
                field = lines[spots[index]].split()
            field[0] = str(node)
            if len(field) > 8:
                field[7] = "-1"
                field[8] = "0.000000"
            lines[spots[index]] = "\t".join(field)
        moved += len(members)
    if moved:
        with open(path, "w", encoding="ascii", errors="replace", newline="") as handle:
            handle.write("\n".join(lines) + "\n")
    return moved



# The sternum panel's own UVW, as the export carries it: the outer edge of each
# mirrored half and the centre line the halves mirror about, then its top and
# bottom points.
PANEL_U_EDGE, PANEL_U_AXIS = 0.749004, 0.772972
PANEL_V_TOP, PANEL_V_BOTTOM = 0.379816, 0.455044
# The one clean plain-grey strip on the atlas that is big enough for the panel:
# 22 by 78 texels at x 1000..1021, rows 374..452, every texel 128 grey.
PANEL_GREY_LEFT, PANEL_GREY_RIGHT = 1000.0, 1021.0
PANEL_GREY_TOP, PANEL_GREY_BOTTOM = 374.0, 452.0
# The shield the reference draws on the chest, measured against the four
# rivets the chest plate carries: a flat top 2.32 units wide at z 53.88, its
# sides straight down to z 51.59, then a taper to a flat bottom 1.34 wide at
# z 50.45. The top edge sits 0.26 below the top rivets and the bottom edge
# 0.40 above the bottom ones, as the reference's does.
SHIELD_TOP_Z = 53.88
SHIELD_SIDE_Z = 51.59
SHIELD_BOTTOM_Z = 50.45
SHIELD_TOP_HALF = 1.16
SHIELD_BOTTOM_HALF = 0.67
SHIELD_MIDDLE_Z = 52.11
# The chest's own front surface, measured on the built model: x 4.10 at the
# shield's top edge, 4.84 at its middle and 5.30 at its bottom. The panel's
# face follows that curve and stands 0.06 in front of it, so the plate fills
# the opening instead of sitting behind the rim.
SHIELD_SURFACE = (4.10, 0.4909, -0.0411, 0.0221)
SHIELD_PROUD = 0.10
SHIELD_TOP_PROUD = 0.05


def the_chest_panel_reads_as_the_reference(object_data):
    """Rebuild the sternum panel as the reference's flat-topped shield.

    The export's own UVW for the panel - u 0.749004 / 0.772972, v 0.379816 ..
    0.455044 - puts its 25 by 77 texel box across the atlas's plain grey and
    across the islands packed beside it. Measured there, the box is 58.7% grey,
    13.4% olive and 27.9% dark: that olive is the streak across the panel's top
    left and those dark texels are the wedges under it, so the grey never reads
    as one panel. The UVW is moved onto the atlas's own clean grey with one
    affine step that keeps the island's layout, its mirror about the centre
    line and its scale to within 12%, and no texel is painted.

    The panel's own silhouette is the export's kite: a point at the top, a
    point at the bottom and four corners between them. The reference draws a
    flat-topped shield instead, and the chest plate's opening is measured
    against the four rivets it carries: a flat top 2.32 units wide at z 53.88,
    straight sides down to z 51.59, a taper to a flat bottom 1.34 wide at
    z 50.45, and the top edge 0.26 below the top rivets. The panel's seven
    points are stood on that outline - the top point becomes the top right
    corner, the left point the top left, the two side points the shield's
    sides, the two lower corners its bottom corners and the bottom point the
    bottom left - and its face follows the chest's own curve 0.10 in front of
    it, so the plate fills the opening and its edge is the shield's edge.
    The chest plate's own rim is narrowed onto the same outline, so no gap
    of inside face is left beside the shield.

    The opening's top is the chest plate's V, which stands above the shield's
    flat top; that V is filled with one triangle of the chest plate's own
    material, so the olive surface runs from the shield's top edge up to the
    collar and no inside face shows through.
    """
    mesh = object_data.data
    layer = mesh.uv_layers.active or (mesh.uv_layers[0] if mesh.uv_layers else None)
    if layer is None:
        return 0
    corners = []
    for polygon in mesh.polygons:
        for loop_index in polygon.loop_indices:
            u, v = layer.data[loop_index].uv
            if (PANEL_U_EDGE - 0.0005 <= u <= PANEL_U_AXIS + 0.0005
                    and PANEL_V_TOP - 0.0005 <= v <= PANEL_V_BOTTOM + 0.0005):
                corners.append(loop_index)
    if not corners:
        return 0
    # The panel's seven points, by the UVW they carry: the three on the mirror
    # line are its top, middle and bottom points; the four on the outer edge
    # are its two sides and its two lower corners.
    points = {}
    for loop_index in corners:
        index = mesh.loops[loop_index].vertex_index
        if index in points:
            continue
        point = mesh.vertices[index]
        if point.co.z < 47.0 or point.co.z > 55.5 or point.co.x < 3.0:
            continue
        points[index] = (layer.data[loop_index].uv[0], point.co.copy())
    if len(points) < 7:
        return 0
    axis = [index for index in points
            if abs(points[index][0] - PANEL_U_AXIS) < 0.0005]
    edge = [index for index in points
            if abs(points[index][0] - PANEL_U_EDGE) < 0.0005]
    if len(axis) < 3 or len(edge) < 4:
        return 0
    top = max(axis, key=lambda index: points[index][1].z)
    bottom = min(axis, key=lambda index: points[index][1].z)
    middle = [index for index in axis if index not in (top, bottom)][0]
    sides = sorted(edge, key=lambda index: -points[index][1].z)[:2]
    lower = sorted(edge, key=lambda index: points[index][1].z)[:2]
    right = max(sides, key=lambda index: points[index][1].y)
    left = min(sides, key=lambda index: points[index][1].y)
    lower_right = max(lower, key=lambda index: points[index][1].y)
    lower_left = min(lower, key=lambda index: points[index][1].y)

    def surface_x(y, z):
        """The chest's own front surface at this point, measured on the build."""
        drop = SHIELD_TOP_Z - z
        return (SHIELD_SURFACE[0] + SHIELD_SURFACE[1] * drop
                + SHIELD_SURFACE[2] * drop * drop
                + SHIELD_SURFACE[3] * y * y)

    def rim_x(y, z):
        """The chest plate's own plane, where the shield's top edge meets it."""
        return 3.771 - 0.0024 * y + 0.4496 * (54.618 - z)

    # The shield's outline, in the panel's own order: top right, right side,
    # bottom right, bottom left, left side, top left, then the middle.
    outline = {
        top: (SHIELD_TOP_HALF, SHIELD_TOP_Z),
        right: (SHIELD_TOP_HALF, SHIELD_SIDE_Z),
        lower_right: (SHIELD_BOTTOM_HALF, SHIELD_BOTTOM_Z),
        bottom: (-SHIELD_BOTTOM_HALF, SHIELD_BOTTOM_Z),
        lower_left: (-SHIELD_TOP_HALF, SHIELD_SIDE_Z),
        left: (-SHIELD_TOP_HALF, SHIELD_TOP_Z),
        middle: (0.0, SHIELD_MIDDLE_Z),
    }
    for index, (y, z) in outline.items():
        if z >= SHIELD_TOP_Z - 1e-6:
            x = rim_x(y, z) + SHIELD_TOP_PROUD
        else:
            x = surface_x(y, z) + SHIELD_PROUD
        mesh.vertices[index].co = (x, y, z)

    # The chest plate's own rim is the opening the panel sits in, and it stood
    # wider than the shield: its side points at +-1.904 and its lower corners
    # at +-1.333 left a gap of bare inside face beside the panel's sides. The
    # rim is brought onto the shield's own outline - side points to +-1.16,
    # lower corners to +-0.67 at z 50.45 - so the olive surface meets the
    # panel's edge and the opening is the shield.
    # The rim points are also set back behind the panel's own face, so the
    # olive surface behind it never cuts across the shield: the side points
    # to x 4.86 (the shield's side edge stands at 4.94 there) and the lower
    # plate's centre point, which stood 0.05 proud of the shield's bottom
    # edge, down onto the rim at z 50.45.
    for vertex in mesh.vertices:
        if abs(vertex.co.z - 52.056) < 0.02 and abs(abs(vertex.co.y) - 1.904) < 0.02:
            vertex.co.y = math.copysign(SHIELD_TOP_HALF, vertex.co.y)
            vertex.co.x = 4.86
        if abs(vertex.co.z - 51.074) < 0.02 and abs(abs(vertex.co.y) - 1.333) < 0.02:
            vertex.co.y = math.copysign(SHIELD_BOTTOM_HALF, vertex.co.y)
            vertex.co.z = SHIELD_BOTTOM_Z
            vertex.co.x = 5.31
        if (abs(vertex.co.x - 5.407) < 0.01 and abs(vertex.co.y) < 0.02
                and abs(vertex.co.z - 50.673) < 0.02):
            vertex.co = (5.36, 0.0, SHIELD_BOTTOM_Z)
        # The upper plates' apex stood 0.773 off the centre line, left over
        # from the pose port, so the two upper plates were different widths
        # and the atlas rivet fell on the left plate's edge and on the right
        # plate's middle. It is put back on the centre line.
        if (abs(vertex.co.x - 3.773) < 0.02 and abs(vertex.co.y + 0.773) < 0.02
                and abs(vertex.co.z - 54.618) < 0.02):
            vertex.co.y = 0.0

    wide = 1024.0
    pad_u_axis = PANEL_GREY_LEFT / wide
    pad_u_edge = PANEL_GREY_RIGHT / wide
    pad_v_top = 1.0 - PANEL_GREY_TOP / wide
    pad_v_bottom = 1.0 - PANEL_GREY_BOTTOM / wide
    along_u = (pad_u_edge - pad_u_axis) / (PANEL_U_EDGE - PANEL_U_AXIS)
    along_v = (pad_v_top - pad_v_bottom) / (PANEL_V_TOP - PANEL_V_BOTTOM)
    for loop_index in corners:
        u, v = layer.data[loop_index].uv
        layer.data[loop_index].uv = (
            pad_u_axis + (u - PANEL_U_AXIS) * along_u,
            pad_v_bottom + (v - PANEL_V_BOTTOM) * along_v)
    mesh.update()

    # The left side plates were hung on the panel's own top-left corner and
    # left side point while the right side plates hang on the rim's right
    # side point and the panel's bottom-right corner. That left the left
    # plates lying across the upper plate as a crease and pulled the rim's
    # left side out of the shield's outline. The left plates are re-hung on
    # the rim's left side point and the panel's bottom-left corner, the
    # mirror of the right side's own, and the lower plate's centre point is
    # put back on the centre line so its two bottom rivets mirror each other.
    working = bmesh.new()
    working.from_mesh(mesh)
    uv_layer = working.loops.layers.uv.active

    def vertex_at(x, y, z, tol=0.02):
        for vertex in working.verts:
            co = vertex.co
            if (abs(co.x - x) < tol and abs(co.y - y) < tol
                    and abs(co.z - z) < tol):
                return vertex
        return None

    panel_top_left = vertex_at(4.156, -1.160, SHIELD_TOP_Z)
    panel_left_side = vertex_at(5.138, -1.160, SHIELD_SIDE_Z)
    rim_left_side = vertex_at(4.860, -1.160, 52.056)
    panel_bottom_left = vertex_at(5.410, -SHIELD_BOTTOM_HALF, SHIELD_BOTTOM_Z)
    if (panel_top_left is not None and panel_left_side is not None
            and rim_left_side is not None and panel_bottom_left is not None):
        swaps = {panel_top_left: rim_left_side,
                 panel_left_side: panel_bottom_left}
        targets = [
            ((4.156, -1.160, SHIELD_TOP_Z), (3.775, -2.154, 54.598),
             (4.508, -2.524, 51.776)),
            ((4.508, -2.524, 51.776), (5.243, -1.946, 50.977),
             (4.156, -1.160, SHIELD_TOP_Z)),
            ((4.156, -1.160, SHIELD_TOP_Z), (5.243, -1.946, 50.977),
             (5.138, -1.160, SHIELD_SIDE_Z)),
            ((5.138, -1.160, SHIELD_SIDE_Z), (5.243, -1.946, 50.977),
             (5.216, -0.950, 49.746)),
        ]
        rehung = []
        for face in working.faces:
            if len(face.verts) != 3:
                continue
            for target in targets:
                if all(abs(vertex.co.x - x) < 0.02
                       and abs(vertex.co.y - y) < 0.02
                       and abs(vertex.co.z - z) < 0.02
                       for vertex, (x, y, z) in zip(face.verts, target)):
                    rehung.append(face)
                    break
        for face in rehung:
            uvs = [loop[uv_layer].uv.copy() for loop in face.loops]
            material = face.material_index
            smooth = face.smooth
            verts = [swaps.get(vertex, vertex) for vertex in face.verts]
            working.faces.remove(face)
            new_face = working.faces.new(verts)
            new_face.material_index = material
            new_face.smooth = smooth
            for loop, uv in zip(new_face.loops, uvs):
                loop[uv_layer].uv = uv
        log("%s: %d left side plate(s) re-hung on the rim's left side point "
            "and the panel's bottom-left corner" % (object_data.name, len(rehung)))
    lower_centre = None
    for vertex in working.verts:
        co = vertex.co
        if (abs(co.x - 5.211) < 0.02 and abs(co.y + 0.903) < 0.02
                and abs(co.z - 49.760) < 0.02):
            for face in vertex.link_faces:
                if any(abs(other.co.x - 5.36) < 0.02
                       and abs(other.co.y) < 0.02
                       and abs(other.co.z - SHIELD_BOTTOM_Z) < 0.02
                       for other in face.verts):
                    lower_centre = vertex
                    break
            if lower_centre is not None:
                break
    if lower_centre is not None:
        lower_centre.co = (5.216, 0.0, 49.746)
    working.to_mesh(mesh)
    working.free()
    mesh.update()

    # The chest plate above the shield's flat top: a tee of the plate's own
    # material, a rectangle over the plate's inner corners (y +-1.16, z 53.88
    # to 54.40) and a triangle from there to the V's own apex. It fills the V
    # opening above the shield, so no inside face shows through, and it covers
    # the dark band the upper plates drew there: the plates' UVs carry the
    # atlas's rivet at (703, 706) so the two top rivets land at +-1.57, z
    # 54.21, and the same island's dark bottom border (rows 698..710, x
    # 708..722) falls on the plates' inner corners just above the shield's top
    # edge - measured on v351, that strip drew dark from y 0.25 to 1.15 at z
    # 53.9..54.4 on both sides. The tee stands 0.05 in front of the plates'
    # plane, its lower edge is the shield's own top edge, and all of it reads
    # one clean olive block of the atlas (x 792..816, rows 454..496); the
    # rivets at +-1.57 stand outside it and are not touched.
    apex = None
    for vertex in mesh.vertices:
        if (abs(vertex.co.x - 3.773) < 0.02
                and abs(vertex.co.y) < 0.02
                and abs(vertex.co.z - 54.618) < 0.02):
            apex = vertex.co.copy()
            break
    if apex is not None:
        groups = [(element.group, element.weight)
                  for element in mesh.vertices[middle].groups]

        def plate_x(y, z):
            """The upper plate's own plane at this point."""
            return 3.773 - (0.0166 * y + 2.339 * (z - 54.618)) / 5.4956

        tee_top_z = 54.40
        tee_proud = 0.05
        top_left = (rim_x(-SHIELD_TOP_HALF, SHIELD_TOP_Z) + SHIELD_TOP_PROUD,
                    -SHIELD_TOP_HALF, SHIELD_TOP_Z)
        top_right = (rim_x(SHIELD_TOP_HALF, SHIELD_TOP_Z) + SHIELD_TOP_PROUD,
                     SHIELD_TOP_HALF, SHIELD_TOP_Z)
        mid_left = (plate_x(SHIELD_TOP_HALF, tee_top_z) + tee_proud,
                    -SHIELD_TOP_HALF, tee_top_z)
        mid_right = (plate_x(SHIELD_TOP_HALF, tee_top_z) + tee_proud,
                     SHIELD_TOP_HALF, tee_top_z)
        tip = (apex.x + 0.02, 0.0, apex.z - 0.006)
        builder = bmesh.new()
        builder.from_mesh(mesh)
        uv_layer = builder.loops.layers.uv.active
        deform = builder.verts.layers.deform.active
        made = []
        for co in (top_left, top_right, mid_right, mid_left, tip):
            vertex = builder.verts.new(co)
            for group, weight in groups:
                vertex[deform][group] = weight
            made.append(vertex)
        olive_low_left = (792.0 / 1024.0, 1.0 - 496.0 / 1024.0)
        olive_low_right = (816.0 / 1024.0, 1.0 - 496.0 / 1024.0)
        olive_high_right = (816.0 / 1024.0, 1.0 - 462.0 / 1024.0)
        olive_high_left = (792.0 / 1024.0, 1.0 - 462.0 / 1024.0)
        olive_tip = (804.0 / 1024.0, 1.0 - 454.0 / 1024.0)
        top_left_v, top_right_v, mid_right_v, mid_left_v, tip_v = made
        for corners, uvs in (
                ((top_left_v, top_right_v, mid_right_v),
                 (olive_low_left, olive_low_right, olive_high_right)),
                ((top_left_v, mid_right_v, mid_left_v),
                 (olive_low_left, olive_high_right, olive_high_left)),
                ((mid_left_v, mid_right_v, tip_v),
                 (olive_high_left, olive_high_right, olive_tip))):
            face = builder.faces.new(corners)
            face.material_index = 0
            face.smooth = True
            for loop, uv in zip(face.loops, uvs):
                loop[uv_layer].uv = uv
        builder.to_mesh(mesh)
        builder.free()
        mesh.update()

    # The lower plate under the shield's bottom edge (the fan from the rim's
    # centre point down to the lower plate's bottom corners) read the lower
    # island's grey patch (x 994..1007, rows 879..894) at its top centre
    # corner (1007, 882), which drew a pale grey strip under the shield's
    # bottom edge. That one corner is moved onto the island's olive at (1004,
    # 873): the two bottom rivets, which the same rect draws from (990, 866),
    # stay where they were, and the grey patch is no longer sampled.
    fans = 0
    for polygon in mesh.polygons:
        if polygon.material_index != 0:
            continue
        points = [mesh.vertices[index].co for index in polygon.vertices]
        if not all(5.15 < point.x < 5.45 and -1.05 < point.y < 1.05
                   and 49.65 < point.z < 50.55 for point in points):
            continue
        moved_loops = []
        for loop_index in polygon.loop_indices:
            u, v = layer.data[loop_index].uv
            if abs(u - 0.9841) < 0.0006 and abs(v - 0.1381) < 0.0006:
                moved_loops.append(loop_index)
        for loop_index in moved_loops:
            layer.data[loop_index].uv = (1004.0 / 1024.0, 1.0 - 873.0 / 1024.0)
        if moved_loops:
            fans += 1
    mesh.update()

    log("%s: the chest panel reads as the reference - %d corner(s) moved from "
        "the islands beside it to the atlas's plain grey (u %.4f..%.4f, v "
        "%.4f..%.4f); its silhouette rebuilt as the reference's flat-topped "
        "shield, %.2f wide at the top and %.2f at the bottom, z %.2f..%.2f, "
        "standing %.2f in front of the chest's surface; the V above it is a "
        "clean-olive tee covering the plates' inner corners above the shield's "
        "top edge; %d lower-plate fan face(s) moved off the lower island's "
        "grey patch onto its olive, keeping the two bottom rivets"
        % (object_data.name, len(corners), pad_u_axis, pad_u_edge,
           pad_v_bottom, pad_v_top, 2.0 * SHIELD_TOP_HALF,
           2.0 * SHIELD_BOTTOM_HALF, SHIELD_BOTTOM_Z, SHIELD_TOP_Z,
           SHIELD_PROUD, fans))
    return len(corners)


# The sternum panel on the container's own sheet (256x128; the biped reads that
# sheet since v371). On the sheet the shield is one complete panel: a grey
# window px 231..250, rows 64..90 (rounded, centred on px 240.5), a dark frame
# and top tab px 229..251, rows 56..63, and an olive bezel px 218..229 with
# olive rows 53..55 and 97..100. The item's own UVW for the panel (px
# 220..243.5, rows 54..98.75) lays that patch upside down and off-centre: its
# top reads the dark rows 91..99, the grey window is cut at px 243.5 and the
# sides take the dark column px 220..230, so the shield is skewed and torn.
# The two centre points of the panel (3.773, y -0.773, z 54.618 and 4.841,
# y -0.839, z 52.159) and the fan cap point (5.211, y -0.903, z 49.760) also
# stood 0.77..0.90 off the centre line, left by the pose port; the reference
# draws them on it. v375 puts the panel upright and centred: the centre points
# stand on y 0 and the 13 panel faces (the 8 grey-shield faces and the 5 fan
# faces under them) are laid by one straight front projection on the patch,
# mirrored about the grey window's centre column: |y| 0..2.154 -> px
# 240.5..224, z 54.618..49.746 -> rows 54.5..96.5. That puts the grey window
# at rows 64..90 (2.48 wide, 3.13 tall: 58% of the panel's width and 64% of
# its height; the reference's 57% and 65%) with its dark tab above and the
# olive bezel and the decal's rivets - mirrored to all four corners - round
# it. No texel is painted and no other face moves.
#
# What that projection did under the grey was wrong, and so was v376's repair.
# In v375 the 5 fan faces (the lower quarter of the panel, z 49.746..51.074)
# fell on the window column's rows 88.5..96.5 - the dithered grey edge, the
# near-black bottom line (row 91) and the shadowed band px 230..240, rows
# 92..96 - so the chest showed a torn, dark, speckled wedge under the grey. v376
# moved the fan faces to the sheet's bottom-left rivet column (px 218.6..229.3,
# rows 85.3..98.5) and put the two bottom rivets at |y| 0.69, z 50.14, but that
# column starts at the dark frame line px 229 and its rows 85..91 are not the
# grey window: the grey shield ended on the V-shaped crease E-F-E, the fan's
# top read dark olive and its centre column read the dark frame, and the top
# rivets - the decal's 12 by 8 texel blob at px 221..232, rows 55..62 - were
# cut by the panel's outer edge and stretched across the top corners.
#
# The sheet's patch is a complete half panel: px 218 dark outline, 219
# highlight, 220..227 olive bezel, 228 inner shade, 229 dark frame, 230 grey
# highlight, 231..240.5 the grey window's left half (rows 64..88 grey, 89..90
# dither, row 91 the near-black bottom line, 92..96 shadow, 97..99 olive, 100
# dark line), with the olive top bezel rows 53..55 and 56..61, the dark top
# frame line row 62 and the decal's two rivets: the top one at px 221..232,
# rows 55..62 (oval, 12 by 8 texels) and the bottom one at px 221..227, rows
# 92..97 (round, 6.5 by 6 texels). v377 lays the 8 shield faces by one
# straight front projection mirrored about the window's centre column px 240.5
# at 9.2 px per unit (|y| 0..2.154 -> px 240.5..220.7), so the panel's outer
# edge reads the outline and highlight px 218..219, the bezel px 220..228,
# the frame px 229..230 and the window px 231..240.5 (0.91 units each side,
# 2.09 wide: 48% of the panel), and rows 55..91 span z 54.5..51.0 at 10.3
# rows per unit: the top rivets rows 55..62 sit on the top bezel at z
# 54.5..53.8 (|y| 0.92..2.12, inside the panel's edge), the window's rows
# 64..90 span z 53.6..51.1, and its dark bottom line row 91 is a flat edge at
# z 51.0 - above the crease everywhere the window spans (the crease E-F-E
# runs z 51.074 at |y| 1.333 down to 50.673 at the centre). Below that flat
# line the shield faces still run down to the crease and read the shadow rows
# 91..94, a thin shadow that is widest at the centre. The 5 fan faces are laid
# on the bezel's own rivet column, px 219.5..228.5 (mirrored about px 228.5,
# 6.75 px per unit), rows 86.8..97.4 (94.2 at z 50.15, 8.0 rows per unit): the
# bezel olive and the round bottom rivet, which lands at |y| 0.70, z 50.15 -
# under the window's bottom corners - with the highlight rim px 219.5..220 at
# the fan's outer edge, the olive rows 97..97.4 at its bottom tip and no dark
# frame column in its middle. The three centre points still stand on y 0; no
# vertex moves from v376, no texel is painted.
SHIELD_PATCH_AXIS = 240.5
SHIELD_PATCH_SCALE = 9.2
SHIELD_PATCH_HALF_Y = 2.154
SHIELD_PATCH_ROW_AT_TOP = 55.0
SHIELD_PATCH_Z_AT_TOP = 54.5
SHIELD_PATCH_ROWS = 10.3
SHIELD_FAN_AXIS = 228.5
SHIELD_FAN_SCALE = 6.75
SHIELD_FAN_HALF_Y = 1.333
SHIELD_FAN_ROW_AT_RIVET = 94.2
SHIELD_FAN_Z_AT_RIVET = 50.15
SHIELD_FAN_ROWS = 8.0


def the_sternum_panel_reads_as_the_reference(object_data):
    """Stand the sternum panel upright and centred on the container's patch.

    The 13 faces whose every corner sits in the item's own panel box (px
    220..243.5, rows 54..98.75) are the sternum panel: 8 grey-shield faces and
    the 5 fan faces under them. Their three off-centre points are stood on the
    centre line. The 8 shield faces are laid on the sheet's own grey window,
    upright and mirrored about its centre column, with its dark frame and its
    flat dark bottom line at z 51.0; the 5 fan faces under them are laid on
    the bezel's own round bottom rivet column, so the grey window ends flat
    and the two round bottom rivets stand under its bottom corners. Returns
    the number of faces laid (0 when no face sits on the panel box).
    """
    mesh = object_data.data
    layer = mesh.uv_layers.active or (mesh.uv_layers[0] if mesh.uv_layers else None)
    if layer is None:
        return 0
    panel = []
    for polygon in mesh.polygons:
        if polygon.material_index != 0:
            continue
        centre = polygon.center
        if not (centre.x > 3.2 and abs(centre.y) < 3.2
                and 48.0 < centre.z < 55.0):
            continue
        in_box = True
        for li in polygon.loop_indices:
            u, v = layer.data[li].uv
            if not (0.855 <= u <= 0.955 and 0.220 <= v <= 0.585):
                in_box = False
                break
        if in_box:
            panel.append(polygon)
    if not panel:
        return 0
    stood = 0
    for vertex in mesh.vertices:
        co = vertex.co
        if (abs(co.x - 3.773) < 0.02 and abs(co.y + 0.773) < 0.02
                and abs(co.z - 54.618) < 0.02):
            vertex.co.y = 0.0
            stood += 1
        elif (abs(co.x - 4.841) < 0.02 and abs(co.y + 0.839) < 0.02
                and abs(co.z - 52.159) < 0.02):
            vertex.co.y = 0.0
            stood += 1
        elif (abs(co.x - 5.211) < 0.02 and abs(co.y + 0.903) < 0.02
                and abs(co.z - 49.760) < 0.02):
            vertex.co.y = 0.0
            stood += 1
    fan_ids = set()
    for polygon in panel:
        top = max(mesh.vertices[mesh.loops[li].vertex_index].co.z
                  for li in polygon.loop_indices)
        if top < 51.1:
            fan_ids.add(polygon.index)
    for polygon in panel:
        for li in polygon.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            if polygon.index in fan_ids:
                u_px = (SHIELD_FAN_AXIS
                        - min(abs(co.y), SHIELD_FAN_HALF_Y) * SHIELD_FAN_SCALE)
                row = (SHIELD_FAN_ROW_AT_RIVET
                       + (SHIELD_FAN_Z_AT_RIVET - co.z) * SHIELD_FAN_ROWS)
            else:
                u_px = (SHIELD_PATCH_AXIS
                        - min(abs(co.y), SHIELD_PATCH_HALF_Y) * SHIELD_PATCH_SCALE)
                row = (SHIELD_PATCH_ROW_AT_TOP
                       + (SHIELD_PATCH_Z_AT_TOP - co.z) * SHIELD_PATCH_ROWS)
            layer.data[li].uv = (u_px / 256.0, 1.0 - row / 128.0)
    mesh.update()
    log("%s: the sternum panel stands upright and centred on the container's "
        "own shield patch - %d face(s) laid, %d centre point(s) stood on the "
        "centre line as v375 left them (no vertex moved since v376): the 8 "
        "shield faces read the grey window "
        "px 231..240.5 (0.91 units each side, rows 64..90) with the outline and "
        "highlight px 218..219 at the panel's edge, the olive bezel, the dark "
        "frame px 229..230 and a flat dark bottom line (row 91) at z 51.0; the "
        "%d fan face(s) under them read the bezel's round bottom rivet column "
        "(px 219.5..228.5, rows 86.8..97.4), so the bottom rivets stand at "
        "|y| 0.70, z 50.15 under the window's corners and the top rivets sit "
        "whole on the top bezel; no texel painted"
        % (object_data.name, len(panel), stood, len(fan_ids)))
    return len(panel)


# The four little round buttons the reference draws round the grey shield: two
# above its top corners on the upper chest plates, two just under its bottom
# corners on the lower plate. The export lays each whole plate on one small
# atlas panel that carries a rivet in a corner - the upper plates (faces 2725
# and 2877) on x 698..723, rows 652..717, a 25 by 64 texel rect that holds the
# 6 by 11 texel rivet at (703, 706) in its outer top corner, and the lower fan
# (faces 2726, 2727, 2882, 2883 and the cap behind them) on x 983..1008, rows
# 857..892, a 25 by 35 texel rect that holds the 12 by 17 texel rivet at
# (990, 867) in its top left corner. Each rivet is therefore drawn sheared and
# stretched across half a unit or more - the top pair as two wide fuzzy ovals
# (0.64 by 0.44 units), the bottom pair as two slanted leaves - while the
# reference draws all four round, about 0.5 units across: the top pair at
# y +-1.58, z 54.08 on the upper plates, the bottom pair just under the
# shield's bottom corners at y +-0.60, z 50.06 on the lower plate. No texel is
# painted; the plates keep their paint and the buttons are made where they are
# read:
#
# * the upper plates are laid on the atlas's clean olive field (x 786..845,
#   rows 456..516: every texel 133..168, mean (154, 150, 129), the same olive
#   the V tee reads), in the rect's own layout, so the old stretched rivet is
#   no longer drawn beside the new button;
# * the lower fan is laid on the clean olive right beside its pinned corner -
#   x 999..1009, rows 860..873, every texel 136..156 - by one straight map
#   anchored on the pinned corner (1004, 873), so the 10 faces that pin counts
#   keep that corner and draw clean olive. The map also follows the depth
#   (5.360 - x) by 3 texels per unit: the cap across the fan's open rim has
#   three corners on z 50.45, and without that term a triangle of it would
#   lie flat on one atlas row (zero UV area, which the liners bar); the term
#   moves those rows by at most 0.43 texel, still on the clean olive;
# * each button is a 16-sided round patch standing on its plate, mapped onto
#   the atlas's own lower rivet at (990.7, 867.0): the ellipse's half-width
#   7.1 and half-height 9.5 texels put the ring (6.0 by 8.0 texels) at 0.844
#   of the patch radius both ways, so the ring draws round and 0.46..0.48
#   units across around the rivet's own rose centre. The top pair stands 0.035
#   in front of the upper plate's plane; the bottom pair stands 0.09 in front
#   of the fan's, clear of the flank plates that lap 0.10 in front of the fan
#   along its outer edge, and no new point stands further forward than 5.399,
#   inside the chest's own 5.410, so the pinned collision boxes stay the same.
BUTTON_TOP_Y = 1.58
BUTTON_TOP_Z = 54.08
BUTTON_TOP_RADIUS = 0.285
BUTTON_TOP_FRONT = 0.035
BUTTON_LOW_Y = 0.60
BUTTON_LOW_Z = 50.06
BUTTON_LOW_RADIUS = 0.27
BUTTON_LOW_FRONT = 0.09
BUTTON_SIDES = 16
BUTTON_RIVET_X = 990.7
BUTTON_RIVET_ROW = 867.0
BUTTON_RIVET_HALF_U = 7.1
BUTTON_RIVET_HALF_V = 9.5
PLATE_OLIVE_LEFT = 797.0
PLATE_OLIVE_RIGHT = 821.54
PLATE_OLIVE_ROW_TOP = 458.0
PLATE_OLIVE_ROW_BOTTOM = 515.0
FAN_OLIVE_X = 1004.0
FAN_OLIVE_ROW = 873.0
FAN_OLIVE_TOP_Z = 50.45
FAN_OLIVE_FRONT_X = 5.360
FAN_OLIVE_STEP_Y = 4.9
FAN_OLIVE_STEP_ROW = 19.0
FAN_OLIVE_STEP_X = 3.0


def the_chest_buttons_read_as_buttons(object_data):
    """Lay the chest plates off their stretched atlas rivets and add the four
    round buttons the reference draws round the grey shield (see the notes at
    the constants above). Returns the number of faces laid or added."""
    mesh = object_data.data
    layer = mesh.uv_layers.active or (mesh.uv_layers[0] if mesh.uv_layers else None)
    if layer is None:
        return 0
    wide = 1024.0

    def set_uv(loop_index, x_px, row_px):
        layer.data[loop_index].uv = (x_px / wide, 1.0 - row_px / wide)

    # The upper plates, by their three points: outer top corner, apex and rim.
    plates = 0
    for polygon in mesh.polygons:
        if len(polygon.vertices) != 3:
            continue
        found = {}
        for loop_index in polygon.loop_indices:
            co = mesh.vertices[mesh.loops[loop_index].vertex_index].co
            if (abs(co.x - 3.775) < 0.02 and abs(abs(co.y) - 2.154) < 0.02
                    and abs(co.z - 54.598) < 0.02):
                found["outer"] = loop_index
            elif (abs(co.x - 3.773) < 0.02 and abs(co.y) < 0.02
                    and abs(co.z - 54.618) < 0.02):
                found["apex"] = loop_index
            elif (abs(co.x - 4.860) < 0.02 and abs(abs(co.y) - 1.160) < 0.02
                    and abs(co.z - 52.056) < 0.02):
                found["rim"] = loop_index
        if len(found) != 3:
            continue
        set_uv(found["outer"], PLATE_OLIVE_LEFT, PLATE_OLIVE_ROW_BOTTOM)
        set_uv(found["apex"], PLATE_OLIVE_RIGHT, PLATE_OLIVE_ROW_BOTTOM)
        set_uv(found["rim"], PLATE_OLIVE_LEFT, PLATE_OLIVE_ROW_TOP)
        plates += 1

    # The lower fan and the cap behind it: one straight map on the olive beside
    # the pinned corner (1004, 873), which the corner on the centre line keeps.
    fan = 0
    for polygon in mesh.polygons:
        inside = True
        for vertex_index in polygon.vertices:
            co = mesh.vertices[vertex_index].co
            if not (5.20 <= co.x <= 5.40 and abs(co.y) <= 1.0
                    and 49.70 <= co.z <= 50.50):
                inside = False
                break
        if not inside:
            continue
        for loop_index in polygon.loop_indices:
            co = mesh.vertices[mesh.loops[loop_index].vertex_index].co
            set_uv(loop_index,
                   FAN_OLIVE_X + co.y * FAN_OLIVE_STEP_Y,
                   FAN_OLIVE_ROW
                   - (FAN_OLIVE_TOP_Z - co.z) * FAN_OLIVE_STEP_ROW
                   + (FAN_OLIVE_FRONT_X - co.x) * FAN_OLIVE_STEP_X)
        fan += 1
    mesh.update()

    # The planes the buttons stand on: the upper plate's, through its apex,
    # outer corner and rim (normal (5.495, +-0.0166, 2.339)), and the lower
    # fan's, through (5.360, 0, 50.450), (5.310, 0.670, 50.450) and
    # (5.216, 0.950, 49.746) on the right half.
    top_normal = Vector((5.495, 0.0166, 2.339)).normalized()
    top_base = Vector((3.773, 0.0, 54.618))
    fan_e1 = Vector((5.310 - 5.360, 0.670, 0.0))
    fan_e2 = Vector((5.216 - 5.360, 0.950, 49.746 - 50.450))
    low_normal = fan_e2.cross(fan_e1).normalized()
    low_base = Vector((5.360, 0.0, 50.450))

    def plane_x(normal, base, y, z):
        return base.x - (normal.y * (y - base.y)
                         + normal.z * (z - base.z)) / normal.x

    def spans(normal, radius):
        """In-plane right and up vectors whose front view is a circle of radius."""
        right = (Vector((0.0, 1.0, 0.0)) - normal * normal.y).normalized()
        up = (Vector((0.0, 0.0, 1.0)) - normal * normal.z).normalized()
        return right * radius, up * (radius / up.z)

    def nearest_groups(y, z):
        """The skin weights of the chest vertex nearest this button."""
        best, chosen = None, None
        for vertex in mesh.vertices:
            if vertex.co.x < 3.0:
                continue
            away = (vertex.co.y - y) ** 2 + (vertex.co.z - z) ** 2
            if best is None or away < best:
                best, chosen = away, vertex
        if chosen is None:
            return []
        return [(element.group, element.weight) for element in chosen.groups]

    working = bmesh.new()
    working.from_mesh(mesh)
    uv_layer = working.loops.layers.uv.active
    deform = working.verts.layers.deform.active
    middle_uv = (BUTTON_RIVET_X / wide, 1.0 - BUTTON_RIVET_ROW / wide)

    def add_button(center, span_right, span_up, groups, mirror):
        def landed(point):
            return Vector((point.x, -point.y, point.z)) if mirror else point

        middle = working.verts.new(landed(center))
        for group, weight in groups:
            middle[deform][group] = weight
        ring = []
        for step in range(BUTTON_SIDES):
            angle = 2.0 * math.pi * step / BUTTON_SIDES
            cos_a, sin_a = math.cos(angle), math.sin(angle)
            vertex = working.verts.new(landed(center + span_right * cos_a
                                              + span_up * sin_a))
            for group, weight in groups:
                vertex[deform][group] = weight
            ring.append((vertex, cos_a, sin_a))
        for step in range(BUTTON_SIDES):
            one, cos_a, sin_a = ring[step]
            two, cos_b, sin_b = ring[(step + 1) % BUTTON_SIDES]
            uv_one = ((BUTTON_RIVET_X + cos_a * BUTTON_RIVET_HALF_U) / wide,
                      1.0 - (BUTTON_RIVET_ROW - sin_a * BUTTON_RIVET_HALF_V) / wide)
            uv_two = ((BUTTON_RIVET_X + cos_b * BUTTON_RIVET_HALF_U) / wide,
                      1.0 - (BUTTON_RIVET_ROW - sin_b * BUTTON_RIVET_HALF_V) / wide)
            if mirror:
                face = working.faces.new((middle, two, one))
                uvs = (middle_uv, uv_two, uv_one)
            else:
                face = working.faces.new((middle, one, two))
                uvs = (middle_uv, uv_one, uv_two)
            face.material_index = 0
            face.smooth = True
            for loop, uv in zip(face.loops, uvs):
                loop[uv_layer].uv = uv

    made = 0
    if uv_layer is not None and deform is not None:
        for normal, base, y, z, radius, front in (
                (top_normal, top_base, BUTTON_TOP_Y, BUTTON_TOP_Z,
                 BUTTON_TOP_RADIUS, BUTTON_TOP_FRONT),
                (low_normal, low_base, BUTTON_LOW_Y, BUTTON_LOW_Z,
                 BUTTON_LOW_RADIUS, BUTTON_LOW_FRONT)):
            span_right, span_up = spans(normal, radius)
            center = Vector((plane_x(normal, base, y, z) + front, y, z))
            add_button(center, span_right, span_up, nearest_groups(y, z), False)
            add_button(center, span_right, span_up, nearest_groups(-y, z), True)
            made += 2 * BUTTON_SIDES
        working.to_mesh(mesh)
        mesh.update()
    working.free()

    log("%s: the chest buttons read round - %d upper plate(s) laid on the clean "
        "olive field (x %.0f..%.0f, rows %.0f..%.0f), %d lower fan face(s) laid "
        "on the olive beside the pinned corner (%.0f, %.0f), %d button face(s) "
        "added as round patches on the atlas rivet at (%.1f, %.0f)"
        % (object_data.name, plates, PLATE_OLIVE_LEFT, PLATE_OLIVE_RIGHT,
           PLATE_OLIVE_ROW_TOP, PLATE_OLIVE_ROW_BOTTOM, fan,
           FAN_OLIVE_X, FAN_OLIVE_ROW, made, BUTTON_RIVET_X,
           BUTTON_RIVET_ROW))
    return plates + fan + made


# The atlas's clean block of dark under-suit cloth: x 90..156, rows 652..724
# (u 0.0879..0.1523, v 0.2930..0.3633), 66 by 72 texels of dark folds with
# nothing else in them. The dark cloth faces of the hips already read beside
# it (x 90..120 / 180..211, rows 981..1002).
WAIST_CLOTH_LEFT, WAIST_CLOTH_RIGHT = 90.0, 156.0
WAIST_CLOTH_TOP, WAIST_CLOTH_BOTTOM = 652.0, 724.0
WAIST_CLOTH_Y = 4.6
WAIST_CLOTH_Z0, WAIST_CLOTH_Z1 = 41.9, 47.8
# The block's fold highlights sit in columns x 115..123 and 141..147 (up to
# 0.27 linear, twice the dark cloth). The inside faces stretch the block over
# a whole wall, so they take only the even dark columns x 124..140, rows
# 656..720 (0.13..0.14 linear, the same as the cloth around them).
WAIST_DARK_LEFT, WAIST_DARK_RIGHT = 124.0, 140.0
WAIST_DARK_TOP, WAIST_DARK_BOTTOM = 656.0, 720.0


def the_back_waist_reads_as_the_suit(object_data):
    """Lay the back's strip-mapped faces out on the cloth they should read.

    Measured on the v358 build, the export maps whole sheets of the back onto
    slivers of the atlas, and drawn across the back they read as the errors
    the close-up screenshots show:

    * the back of the hips is one 12-point face (area 27.5) and twenty
      triangles on a 13-texel-wide column of the atlas (x 321..335, rows
      600..713) cut by a vent column, the cloth folds and a grey edge -
      drawn across the hips, that column reads as a blurred face;
    * sixteen triangles above it and the belt's lower slope read three- and
      four-texel columns (x 333..335, 462..473) and the flat grey at x
      741..771, rows 461..550, so the top of the belt and the slope under it
      draw grey wedges and stripes;
    * the recessed band under the back plate (z 50.75..51.5) reads a
      six-texel column (x 948..955) and draws vertical stripes with two
      pale wedges where it crosses other islands;
    * the 23-point inside face of the right wall (area 27.0) reads across
      u 0.777..0.987 - a dozen islands and the padding between them - so
      the armpit opening shows stripes, grey wedges and a smear.

    Each group is laid out by one straight projection at the density the
    plates beside it already carry, and no texel is painted:

    * the hips (z 42.0..47.75), the belt's lower slope (z 47.7..49.1) and the
      recessed band (z 50.6..51.6) read the atlas's dark cloth block (x
      90..156, rows 652..724), 66 by 72 texels of dark folds;
    * the inside of the right wall and the inside face of the belt band read
      the even dark columns of the same block (x 124..140, rows 656..720),
      so no fold highlight stretches across the opening; the inside of the
      left wall keeps its own flat patch.

    Faces that already read their island - the olive rims at x 0.769..0.799
    and v 0.564..0.655, the olive panels at u 0.358..0.387 / 0.938..0.968,
    the side faces at u 0.165..0.195 / 0.264..0.294 and the dark cloth at
    u 0.088..0.117 / 0.176..0.206 - sit outside these boxes and are not
    touched.
    """
    mesh = object_data.data
    layer = mesh.uv_layers.active or (mesh.uv_layers[0] if mesh.uv_layers else None)
    if layer is None:
        return 0
    names = [(m.name or "").lower() if m else "" for m in mesh.materials]
    wide = 1024.0
    cloth_u0 = WAIST_CLOTH_LEFT / wide
    cloth_u1 = WAIST_CLOTH_RIGHT / wide
    cloth_v0 = 1.0 - WAIST_CLOTH_BOTTOM / wide
    cloth_v1 = 1.0 - WAIST_CLOTH_TOP / wide
    cloth_axis = (cloth_u0 + cloth_u1) / 2.0
    step_y = (cloth_u1 - cloth_u0) / (2.0 * WAIST_CLOTH_Y)
    step_z = (cloth_v1 - cloth_v0) / (WAIST_CLOTH_Z1 - WAIST_CLOTH_Z0)

    dark_u0 = WAIST_DARK_LEFT / wide
    dark_u1 = WAIST_DARK_RIGHT / wide
    dark_v0 = 1.0 - WAIST_DARK_BOTTOM / wide
    dark_v1 = 1.0 - WAIST_DARK_TOP / wide

    def cloth_yz(y, z):
        u = cloth_axis + y * step_y
        v = cloth_v0 + (z - WAIST_CLOTH_Z0) * step_z
        return (min(max(u, cloth_u0), cloth_u1),
                min(max(v, cloth_v0), cloth_v1))

    def place(loop_index, uv):
        layer.data[loop_index].uv = (round(uv[0], 6), round(uv[1], 6))

    hips = band = slope = inside = 0
    for polygon in mesh.polygons:
        index = polygon.material_index
        if index < 0 or index >= len(names) or not names[index].endswith("base map"):
            continue
        centre = polygon.center
        uvs = [layer.data[loop].uv for loop in polygon.loop_indices]
        us = [uv.x for uv in uvs]
        vs = [uv.y for uv in uvs]
        if (-5.4 <= centre.x <= -2.0 and abs(centre.y) <= 5.0
                and 42.0 <= centre.z <= 47.75
                and min(us) >= 0.305 and max(us) <= 0.478
                and min(vs) >= 0.29 and max(vs) <= 0.42):
            for loop in polygon.loop_indices:
                corner = mesh.vertices[mesh.loops[loop].vertex_index].co
                place(loop, cloth_yz(corner.y, corner.z))
            hips += 1
        elif (centre.x < -5.5 and abs(centre.y) <= 3.5
                and 50.6 <= centre.z <= 51.6
                and min(us) >= 0.92 and max(us) <= 0.94
                and min(vs) >= 0.37 and max(vs) <= 0.56):
            for loop in polygon.loop_indices:
                corner = mesh.vertices[mesh.loops[loop].vertex_index].co
                u = cloth_axis + corner.y * step_y
                v = cloth_v1 - (51.6 - corner.z) * step_z
                place(loop, (min(max(u, cloth_u0), cloth_u1),
                             min(max(v, cloth_v0), cloth_v1)))
            band += 1
        elif (-6.6 <= centre.x <= -4.8 and abs(centre.y) <= 2.6
                and 47.5 <= centre.z <= 49.2
                and min(us) >= 0.72 and max(us) <= 0.755
                and min(vs) >= 0.46 and max(vs) <= 0.555):
            for loop in polygon.loop_indices:
                corner = mesh.vertices[mesh.loops[loop].vertex_index].co
                u = cloth_axis + corner.y * step_y
                v = cloth_v1 - (49.1 - corner.z) * step_z
                place(loop, (min(max(u, cloth_u0), cloth_u1),
                             min(max(v, cloth_v0), cloth_v1)))
            slope += 1
        elif (polygon.area > 10.0 and -3.0 <= centre.x <= 0.0
                and -8.0 <= centre.y <= -4.0 and 49.0 <= centre.z <= 54.0):
            # The 23-point inside face of the right wall. It spans the whole
            # cloth block, fold highlights included, so it takes the block's
            # even dark columns over its own bounds instead.
            corners = [mesh.vertices[mesh.loops[loop].vertex_index].co
                       for loop in polygon.loop_indices]
            x0 = min(c.x for c in corners)
            x1 = max(c.x for c in corners)
            z0 = min(c.z for c in corners)
            z1 = max(c.z for c in corners)
            for loop, corner in zip(polygon.loop_indices, corners):
                u = dark_u0 + (corner.x - x0) / max(x1 - x0, 1e-6) * (dark_u1 - dark_u0)
                v = dark_v0 + (corner.z - z0) / max(z1 - z0, 1e-6) * (dark_v1 - dark_v0)
                place(loop, (u, v))
            inside += 1
        elif (polygon.area > 8.0 and -5.2 <= centre.x <= -3.8
                and 47.0 <= centre.z <= 49.5):
            # The inside face of the belt band, seen as a pale sliver at the
            # band's right edge; it read the band's olive island. It takes the
            # even dark columns over its own bounds, so it neither clamps onto
            # one corner nor stretches a fold highlight.
            corners = [mesh.vertices[mesh.loops[loop].vertex_index].co
                       for loop in polygon.loop_indices]
            y0 = min(c.y for c in corners)
            y1 = max(c.y for c in corners)
            z0 = min(c.z for c in corners)
            z1 = max(c.z for c in corners)
            for loop, corner in zip(polygon.loop_indices, corners):
                u = dark_u0 + (corner.y - y0) / max(y1 - y0, 1e-6) * (dark_u1 - dark_u0)
                v = dark_v0 + (corner.z - z0) / max(z1 - z0, 1e-6) * (dark_v1 - dark_v0)
                place(loop, (u, v))
            inside += 1
    mesh.update()
    if hips or band or slope or inside:
        log("%s: the back waist reads as the suit - %d hip face(s) and %d "
            "recessed-band face(s) moved off three atlas slivers onto the dark "
            "cloth block (x 90..156, rows 652..724); %d belt-slope face(s) "
            "moved off the flat grey (x 741..771, rows 461..550) onto the "
            "same cloth; %d inside wall face(s) moved from across the whole "
            "atlas onto the same cloth block"
            % (object_data.name, hips, band, slope, inside))
    return hips + band + slope + inside


def the_neck_reads_as_the_reference(object_data, pose):
    """Put the ported neck patch on the export's own points under the jaw.

    The patch - the band of the avatar's body that shows between the jaw and
    the suit's collar - is carried with the head, but its points do not land
    where the export draws them: measured on v366, its bottom ring stands 1.6
    units in front of the reference and its top edge 1.1 units low, so the
    front wall leans back as a bright sloped bib, its side wings stand in
    front of the jaw's dark underside, and the underside shows through the
    middle as a faceted funnel. Relative to the head the export draws a
    vertical wall at x 0.38 filling the collar's opening, z 55.5 to 58.5, its
    top edge behind the jaw, and the collar's front lip in front of it.

    The built head rides exactly on the export's own points (an axis swap at
    52.0345 units per metre, x -1.014, z -1.116 - the worst residual over the
    420 points that are the head alone is 0.000 units), so the patch is put
    back on the export's own points through the same transform, fitted on
    those head points. Each patch point's port reference says which export
    point it is; the points the head and the patch share are the export's own
    shared points, so both sides land where the reference draws them. Skin,
    weights (bip01 head, 1.0) and UVs (the body sheet's flat skin) are not
    touched. The patch's lowest point is the head's lowest point, which sets
    the head collision box's floor (and the spine1 box's top): it holds the
    height it already had, 0.7 mm above the export's own point, so the pinned
    collision file stays byte for byte the same.
    """
    mesh = object_data.data
    if not pose or not mesh.vertices:
        return 0
    port_mesh = mesh.attributes.get("port_mesh")
    port_point = mesh.attributes.get("port_point")
    if port_mesh is None or port_point is None:
        return 0
    slots = [slot.material.name if slot.material else ""
             for slot in object_data.material_slots]
    body = {index for index, name in enumerate(slots)
            if name.lower().endswith(" body")}
    face = {index for index, name in enumerate(slots)
            if name.lower().endswith(" face")}
    if not body or not face:
        return 0
    on_body, on_face = set(), set()
    for polygon in mesh.polygons:
        if polygon.material_index in body:
            on_body.update(polygon.vertices)
        elif polygon.material_index in face:
            on_face.update(polygon.vertices)
    if not on_body:
        return 0

    def reference(index):
        number = port_mesh.data[index].value
        spot = port_point.data[index].value
        if (number is None or spot is None or number < 0 or spot < 0
                or number >= len(pose["meshes"])
                or spot >= len(pose["meshes"][number]["rest"])):
            return None
        return pose["meshes"][number]["rest"][spot]

    world = object_data.matrix_world
    pairs = []
    for index in on_face - on_body:
        point = reference(index)
        if point is not None:
            pairs.append((point, world @ mesh.vertices[index].co))
    if len(pairs) < 12:
        return 0
    total = float(len(pairs))
    mid_ref = [sum(pair[0][axis] for pair in pairs) / total for axis in range(3)]
    mid_now = [sum(pair[1][axis] for pair in pairs) / total for axis in range(3)]

    def slope(ref, now):
        top = sum((pair[0][ref] - mid_ref[ref]) * (pair[1][now] - mid_now[now])
                  for pair in pairs)
        under = sum((pair[0][ref] - mid_ref[ref]) ** 2 for pair in pairs)
        return top / under if under > 1e-12 else 0.0

    per_metre = (slope(2, 0) + slope(0, 1) + slope(1, 2)) / 3.0
    if per_metre <= 0.0:
        return 0
    shift = (mid_now[0] - per_metre * mid_ref[2],
             mid_now[1] - per_metre * mid_ref[0],
             mid_now[2] - per_metre * mid_ref[1])

    def target(point):
        return Vector((point[2] * per_metre + shift[0],
                       point[0] * per_metre + shift[1],
                       point[1] * per_metre + shift[2]))

    worst = 0.0
    for point, now in pairs:
        worst = max(worst, (target(point) - now).length)
    if worst > 0.05:
        log("%s: the head stands %.2f units off the export's own points, so the "
            "neck patch is left as the port put it" % (object_data.name, worst))
        return 0
    inverse = world.inverted()
    floor = min((world @ mesh.vertices[index].co).z for index in on_body)
    moved = 0
    largest = 0.0
    for index in sorted(on_body):
        point = reference(index)
        if point is None:
            continue
        now = world @ mesh.vertices[index].co
        want = target(point)
        if want.z < floor:
            want.z = floor
        largest = max(largest, (want - now).length)
        mesh.vertices[index].co = inverse @ want
        moved += 1
    if moved:
        mesh.update()
        log("%s: the neck patch stands on the export's own points under the jaw "
            "- %d point(s) moved by up to %.2f units, carried by the head's own "
            "fit to the export (%.5f units per metre, worst head residual %.3f); "
            "its front wall is vertical in the collar's opening with its top "
            "edge behind the jaw, the dark faceted underside no longer shows as "
            "a funnel, and its lowest point holds z %.4f - the head collision "
            "box's floor - so the pinned collision file stays the same"
            % (object_data.name, moved, largest, per_metre, worst, floor))
    return moved


# A backpack-weapons mod (the Chimera / Reus Lua) does not stow the second
# weapon with a marker: it finds the biped's own spine1 node in the model,
# copies that node's matrix and adds a fixed offset per weapon tuned on Master
# Chief, whose back plate is flat and close to the spine. No marker takes part,
# so moving a marker cannot move the weapon, and the offset cannot be changed
# from this item. This item's back plate, though, humps out to 6.30 units
# behind the spine1 axis (x -7.14 at z 51 against the node at x -0.834) - the
# armour is thicker than Master Chief - so at his offset the weapon stands
# inside the back.
#
# v378 answered that by squishing the back plate along x (every spine / spine1
# point behind x -4.4 kept 0.35 of its depth) and v381 squished the helmet's
# rear by the same rule (0.135). Both changed the model's shape, and the model
# may not change shape. So the shape is the model's own and the whole model is
# set forward instead: one rigid shift along x, the same distance for every
# point, so no edge changes its length and nothing is squished. The shift is
# the least that brings the torso's back to BACK_CLEAR_DEPTH (4.60 units)
# behind the spine1 axis - inside the 4.70 bar a stowed weapon clears. The
# skeleton, the weights, the UVWs and the files around the model are not
# touched.
BACK_CLEAR_DEPTH = 4.60


def the_model_sits_forward_for_a_stowed_weapon(object_data, armature):
    """Set the whole model forward, rigidly, so the back clears a stowed weapon.

    The back's depth is measured the way tools/test_locked.py measures it -
    points carried mainly by ``bip01 spine`` or ``bip01 spine1``, |y| <= 3,
    from the spine node's height to 8.4 units above the spine1 node, against
    the world x of the spine1 node. On the shape the model was built with
    (v377's) the deepest of them stands 6.30 units behind the axis. The whole
    mesh is then moved +x by the difference between that depth and
    BACK_CLEAR_DEPTH: every vertex of the body by exactly the same amount, so
    every distance between two points - the model's shape - stays the same.
    The collision boxes are built from the points afterwards and move with
    them. Returns the shift in units (0.0 when the back already stands at or
    inside BACK_CLEAR_DEPTH).
    """
    mesh = object_data.data
    if not mesh.vertices or armature is None:
        return 0.0
    spine = armature.data.bones.get("bip01 spine")
    spine1 = armature.data.bones.get("bip01 spine1")
    if spine is None or spine1 is None:
        log("%s: no bip01 spine / spine1 bone to measure the back against, "
            "so the model is left where it stands" % object_data.name)
        return 0.0
    world = object_data.matrix_world
    inverse = world.inverted()
    axis = (armature.matrix_world @ spine1.head_local).x
    floor = (armature.matrix_world @ spine.head_local).z
    ceiling = (armature.matrix_world @ spine1.head_local).z + 8.4
    names = {group.index: group.name for group in object_data.vertex_groups}
    deepest = 0.0
    for vertex in mesh.vertices:
        if not vertex.groups:
            continue
        lead = max(vertex.groups, key=lambda share: share.weight)
        if names.get(lead.group) not in ("bip01 spine", "bip01 spine1"):
            continue
        point = world @ vertex.co
        if (point.x > axis - 0.5 or abs(point.y) > 3.0
                or not (floor <= point.z <= ceiling)):
            continue
        deepest = max(deepest, axis - point.x)
    if deepest <= BACK_CLEAR_DEPTH:
        return 0.0
    shift = deepest - BACK_CLEAR_DEPTH
    for vertex in mesh.vertices:
        point = world @ vertex.co
        vertex.co = inverse @ Vector((point.x + shift, point.y, point.z))
    mesh.update()
    log("%s: the model is set forward to clear a weapon stowed on the back - "
        "every point of the model moves %.3f units along x, a rigid shift: no "
        "point moves in y or z, no edge changes its length, nothing is "
        "squished; the torso's back now stands %.3f units behind the spine1 "
        "axis and stood %.3f. The shape is the model's own; the weights, UVWs "
        "and the skeleton are not touched"
        % (object_data.name, shift, deepest - shift, deepest))
    return shift


def export_jms(object_data, armature, path, arms=False, two_weights=True):
    """Halo CE's text model format, laid out the way tool.exe reads it.

    Positional, with no section markers, matching HaloCE's own exporter
    (BlueStreak 1.0.4, "Adapted for HaloCE"):

        8200 <node_list_checksum> <node_count>
        <name> <first_child> <next_sibling> <rx> <ry> <rz> <rw> <tx> <ty> <tz>
        <material_count>  then  <name> <none>  per material
        <marker_count>   then  <name> -1 <node> <rx> <ry> <rz> <rw>
                               <tx> <ty> <tz> <radius>  per marker
        <region_count>   then  <name>  per region
        <vertex_count>
        <node0> <x> <y> <z> <nx> <ny> <nz> <node1> <weight> <u> <v> <w>
        <face_count>
        <region> <shader> <v0> <v1> <v2>

    Vertices are per triangle corner - three per face - because JMS does not
    share them: each corner carries its own normal and its own texture
    coordinate. That is also why the UV has a slot at all: it is the u, v pair
    plus a w of zero, which is everything a Halo CE gbxmodel vertex stores.

    Node names keep their spaces (``bip01 pelvis``): Halo's own biped names its
    bones that way, and an animation graph binds by name, so an underscored
    ``bip01_pelvis`` is a skeleton Halo's animations cannot drive. The marker
    line is BlueStreak's too: a constant -1, the node the marker rides, its
    rotation, its translation in that node's space, and a radius a gbxmodel
    marker does not store.

    ``arms=True`` exports the first-person hands model, whose node block is
    not free-form: H1 matches its node names against every weapon's
    first-person graph, so a renamed or extra bone makes that match fail and
    the weapon stops drawing. The export raises instead of writing such a
    file.
    """
    # The model asks the game for one shader per material, and a shader whose
    # base map is blank compiles, bakes and draws white for good - the white
    # face. A model asking for something this run cannot satisfy is not written
    # at all, and the reason goes into report.txt instead of into a map.
    # A .jms material name is a shader tag, so the last word on it belongs to
    # the bitmap each material carries - see the measured swap in
    # name_materials_after_their_maps. This runs before the guard reads the
    # names and before the material list is written, so the shader the engine
    # looks up is the one the map is under.
    name_materials_after_their_maps(object_data)
    gaps = shader_gaps(object_data)
    if gaps:
        line = shader_guard.refusal(gaps, object_data.name)
        log("%s: %s" % (object_data.name, line))
        return [line]
    mesh_data = object_data.data
    bones = list(armature.data.bones)
    by_name = {bone.name: bone for bone in bones}
    names = [bone.name for bone in bones]
    if arms:
        # Before anything is written: a bad rig must not leave behind a .jms
        # that looks fine in the folder and fails silently in Sapien.
        problem = fp_arm_node_problem(names)
        if problem:
            raise ValueError("%s: %s" % (os.path.basename(path), problem))
    # The node block, in the order Halo's animation graph stores it.
    # jms_node_rows() holds the why - the inverted turn, the roll from Blender's
    # axes into Halo's, the parent-space spot, the checksum the engine compares -
    # and the skinning reads the same rows, so what is written here is exactly
    # the block the weights were shaped against.
    biped = len(names) == len(BIPED_NODES) and set(names) == set(BIPED_NODE_ORDER)
    order, index_of, rows, checksum = jms_node_rows(armature)
    out = ["8200\t%d\t%d" % (checksum, len(order))]
    for own, first, sibling, turn, head in rows:
        out.append("%s\t%d\t%d\t%.6f\t%.6f\t%.6f\t%.6f\t%.6f\t%.6f\t%.6f"
                   % (own, first, sibling, turn[0], turn[1], turn[2], turn[3],
                      head[0], head[1], head[2]))

    # Only a material that carries faces is named: Halo makes one shader per name
    # here, and a name with nothing on it is a shader tag to create by hand for a
    # surface that is not in the model. The face keeps its own name, because it
    # is a different picture.
    used = {polygon.material_index for polygon in object_data.data.polygons}
    order = [index for index in range(len(object_data.material_slots))
             if index in used]
    if not order:
        order = [0]
    renumber = {was: now for now, was in enumerate(order)}
    materials = [object_data.material_slots[index].material.name
                 if object_data.material_slots[index].material
                 else "material%d" % index for index in order]
    out.append("%d" % len(materials))
    for name in materials:
        # Spaces stay: the material name is how tool.exe finds the shader, and
        # the name it looks for is the name of the bitmap (`<item> base map`).
        # A tab would end the field early, so that is the one thing collapsed.
        clean = " ".join(str(name).split())
        stem_part, _, tail = clean.rpartition(".")
        if tail.isdigit() and len(tail) == 3 and stem_part:
            clean = stem_part
        out.append("%s\t<none>" % clean)

    # Halo's biped markers, on the bones the engine looks for them on. A model
    # without them is refused outright. Any skeleton that has those bones gets
    # them; the first-person arms ride the 37-bone frame, have neither, and get
    # none.
    markers = [(name, index_of[bone]) for name, bone in BIPED_MARKERS
               if bone in index_of]
    out.append("%d" % len(markers))
    for name, node in markers:
        # The marker takes its bone's own orientation, so the rotation is
        # identity and the translation (in that node's space) is zero. The
        # radius only matters to a collision model, and a gbxmodel drops it.
        out.append("%s\t-1\t%d\t%.6f\t%.6f\t%.6f\t%.6f\t%.6f\t%.6f\t%.6f\t%.6f"
                   % (name, node, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0))
    out.append("1")          # one region
    out.append("unnamed")

    world = object_data.matrix_world
    inverse = armature.matrix_world.inverted()
    rotate = inverse.to_3x3()
    # No face re-projection here either: the .jms carries the item's own face
    # coordinates, the ones the avatar's face sheet was painted for. They were
    # already correct when the mesh came in, and the join with the ported head
    # keeps them - every layer merged by name carries the same numbers.
    # The base map is painted in uv0 - the set the item binds its colour
    # texture to - and Halo's .jms carries exactly one texture coordinate per
    # corner. The active layer is not a safe way to name it: apply_uv_sets()
    # adds uv1 and uv2, and a join can leave either of them active, which would
    # write a mask layout into the base map's slot and make every surface read
    # the wrong part of its sheet. Measured on this build's .blend, uv0 is the
    # base map's own layout and matches the .obj's own coordinates.
    uv_layer = mesh_data.uv_layers.get("uv0") or mesh_data.uv_layers.active
    group_names = {group.index: group.name for group in object_data.vertex_groups}

    corners = []
    dropped = 0
    repeated = 0
    stood = set()
    for polygon in mesh_data.polygons:
        loops = list(polygon.loop_indices)
        for corner in range(1, len(loops) - 1):
            corner_one, corner_two, corner_three = (loops[0], loops[corner],
                                                    loops[corner + 1])
            # Tool counts a triangle whose corners stand on the same line as
            # degenerate and warns about it, and this welded surface has a few:
            # 26 source faces (52 after the double winding) with two corners at
            # one point, inherited from the item's own triangulation. They draw
            # no area, so dropping them here changes no pixel - it only stops
            # the warning. Measured on v404: the written .jms held 52 such
            # faces, every one of them a pair of identical corner positions.
            pa, pb, pc = (world @ mesh_data.vertices[mesh_data.loops[loop].vertex_index].co
                          for loop in (corner_one, corner_two, corner_three))
            if (pb - pa).cross(pc - pa).length == 0.0:
                dropped += 1
                continue
            # Where this triangle stands, in the words the file writes: its
            # three corners to six decimals. A triangle on the same three
            # corners as one already written is a second copy of that
            # triangle - the border caps of flat plates land there - and
            # tool.exe counts triangles that lie on each other as coincident
            # triangles, draws them in its error geometry and stops. Measured
            # on v356: 239 triangles of the 12,918 faces stood on three corners
            # an earlier triangle already had (228 places); they drew the same
            # surface twice, so the second copy is not written.
            place = []
            for loop in (corner_one, corner_two, corner_three):
                point = inverse @ (world @ mesh_data.vertices[mesh_data.loops[loop].vertex_index].co)
                place.append("%.6f %.6f %.6f" % (point.x, point.y, point.z))
            place = tuple(sorted(place))
            if place in stood:
                repeated += 1
                continue
            stood.add(place)
            corners.append((corner_one, corner_two, corner_three,
                            renumber.get(polygon.material_index, 0)))
            # Every plate twice, wound the other way - a plate with two sides.
            # Halo culls a back face, and this armour is 2,165 separate plates
            # over nothing: at a plate's silhouette edge, and in every seam
            # between two plates, the game has nothing to draw and the
            # background comes through, which is what "I can see through the
            # edges of his armour" is. The reversed copy is the same triangle
            # in the same place with the opposite winding, so the plate reads
            # as solid from behind instead of vanishing. Halo has no
            # double-sided shader in CE; two windings is how a model gets one.
            corners.append((corner_one, corner_three, corner_two,
                            renumber.get(polygon.material_index, 0)))

    out.append("%d" % (len(corners) * 3))
    first = len(out)
    faces = []
    for triangle in corners:
        face = []
        for loop_index in triangle[:3]:
            vertex = mesh_data.vertices[mesh_data.loops[loop_index].vertex_index]
            # The node's own space: Halo wants the model in the skeleton's frame.
            point = inverse @ (world @ vertex.co)
            normal = rotate @ (world.to_3x3() @ vertex.normal)
            normal.normalize()
            # A body rides one node per vertex (see single_bone_weights), so it
            # is written that way: a second weight here would hand the engine
            # two nodes to blend and the crush would come back.
            weighted = sorted(((group.weight, group_names[group.group])
                               for group in vertex.groups
                               if group.group in group_names),
                              reverse=True)[:2 if two_weights else 1]
            if not weighted:
                weighted = [(1.0, names[0])]
            node0 = index_of.get(weighted[0][1], 0)
            node1 = -1
            weight1 = 0.0
            if len(weighted) > 1:
                node1 = index_of.get(weighted[1][1], -1)
                total = weighted[0][0] + weighted[1][0] or 1.0
                weight1 = weighted[1][0] / total
            if uv_layer:
                uv = uv_layer.data[loop_index].uv
                u, v = uv.x, uv.y
            else:
                u, v = 0.0, 0.0
            out.append("%d\t%.6f\t%.6f\t%.6f\t%.6f\t%.6f\t%.6f\t%d\t%.6f\t%.6f\t%.6f\t0.000000"
                       % (node0, point.x, point.y, point.z,
                          normal.x, normal.y, normal.z, node1, weight1, u, v))
            face.append(len(out) - 1 - first)
        faces.append((triangle[3], face))

    out.append("%d" % len(faces))
    for material, face in faces:
        # region 0 (the only region), then the shader this face uses
        out.append("0\t%d\t%d\t%d\t%d"
                   % (material, face[0], face[1], face[2]))

    with open(path, "w", encoding="ascii", errors="replace", newline="") as handle:
        handle.write("\n".join(out) + "\n")
    if biped:
        log("node list : Halo's biped order, and its node list checksum %d in "
            "the .jms header - tool.exe copies that field into the gbxmodel, so "
            "it matches characters\\cyborg\\cyborg.model_animations"
            % BIPED_NODE_CHECKSUM)
    if dropped:
        log("%s: left out %d zero-area triangle(s) - Tool counts those as "
            "degenerate and warns, and they draw nothing"
            % (os.path.basename(path), dropped * 2))
    if repeated:
        log("%s: left out %d coincident triangle(s) - each stood on the three "
            "corners of a triangle the file already had; tool.exe counts those "
            "as coincident triangles and saves the job as an error"
            % (os.path.basename(path), repeated * 2))
    log("wrote %s (%d verts, %d tris, %d markers)"
        % (os.path.basename(path), len(corners) * 3, len(faces), len(markers)))
    if biped:
        hung = pads_stay_on_the_shoulder_in_jms(path, armature, object_data)
        if hung:
            log("%s: %d point(s) of shoulder pads stood on their own upper arm "
                "whole in the .jms and the .blend - a pad the skin pass put on "
                "the arm but the exported triangles handed to another bone"
                % (os.path.basename(path), hung))
    errors, notes, stats = check_jms(path)
    if errors:
        log("jms check: %d problem(s) in %s"
            % (len(errors), os.path.basename(path)))
        for problem in errors[:5]:
            log("   %s" % problem)
    else:
        log("jms check: ok - %d nodes, %d faces, %d verts, %d with two weights"
            % (stats.get("nodes", 0), stats.get("faces", 0),
               stats.get("vertices", 0), stats.get("two_weight_vertices", 0)))
    for note in notes[:3]:
        log("   note: %s" % note)
    return errors


def _jms_header(armature):
    """The node block and index, written the way tool.exe reads a .jms.

    Shared by the collision export so it carries the session's own node list -
    the same order, the same header checksum - and a biped whose gbxmodel and
    collision model agree is one tool.exe will not
    refuse with "node list checksum ... don't match".
    """
    order, index_of, rows, checksum = jms_node_rows(armature)
    out = ["8200\t%d\t%d" % (checksum, len(order))]
    for own, first, sibling, turn, head in rows:
        out.append("%s\t%d\t%d\t%.6f\t%.6f\t%.6f\t%.6f\t%.6f\t%.6f\t%.6f"
                   % (own, first, sibling, turn[0], turn[1], turn[2], turn[3],
                      head[0], head[1], head[2]))
    return out, index_of, rows


def _jms_write(path, lines):
    with open(path, "w", encoding="ascii", errors="replace", newline="") as handle:
        handle.write("\n".join(lines) + "\n")


# A plate is not a collision shape. A biped's collision model is a handful of
# closed convex pieces, one per body part, and the rules tool.exe enforces are
# strict: every face needs a material, every piece must be closed, and no two
# pieces may overlap or even touch. So the boxes below are built from the
# vertices that mostly ride each bone, then pulled apart until none of them
# intersects anything - which is why the split is done here and not hoped for.
COLLISION_SKIN = 0.05          # a hand's width of clearance, in Halo units
COLLISION_MIN_SIDE = 0.5       # a piece thinner than this is not worth a box
# The pelvis carries no geometry of its own in this armour: the belt is weighted
# to the spine, and the hip volume is inside the spine's box. Boxes built for it
# anyway were tried and measured on 2026-12-01 and both are worse than none -
# weighting the belt to the pelvis tore 42 edges at forty-five degrees of thigh,
# and a box from the drawn points nearest the bone made the fit move the spine
# box 6.67 units and the thigh boxes 1.20, so the share of the model standing
# outside every box rose from 0.8% to 3.6%. The collision model stays what each
# bone carries.


def drop_loose_points(object_data, when):
    """Delete points that no face uses.

    A vertex with no face is not geometry: nothing draws it, and the .jms writer
    already skips it - but it still gets a weight, and the collision model takes
    its position into the box of whatever bone it rides. The shipped builds had
    1,759 of them out of 6,944 points - the armour .obj has none, so they were
    made here - and two of the collision model's 17 boxes were held up by them
    alone. Deleting them is exact: no face changes, so nothing that is drawn
    changes; what changes is the collision model, which becomes the body's own.
    """
    import bmesh
    mesh = object_data.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    loose = [vert for vert in bm.verts if not vert.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    log("%s: %d loose point(s) deleted %s - a point no face uses is not "
        "geometry; the .jms writer skips it, but the collision model took its "
        "position as if it were drawn" % (object_data.name, len(loose), when))
    return len(loose)


def collision_boxes(object_data, armature, index_of):
    """One closed box per bone, in Halo's space, none of them touching.

    Returns ``[(node, low, high), ...]``. The box a bone gets is the extent of
    the vertices that ride it at weight 0.5 or more, so an arm box is the arm
    and not part of the chest, and a joint's box stops where the plates it does
    not own begin.
    """
    inverse = armature.matrix_world.inverted()
    world = object_data.matrix_world
    names = {group.index: group.name for group in object_data.vertex_groups}
    spans = {}
    members = {}
    for vertex in object_data.data.vertices:
        riding = sorted(((group.weight, names.get(group.group))
                         for group in vertex.groups if group.group in names),
                        reverse=True)
        if not riding or riding[0][1] not in index_of:
            continue
        if riding[0][0] < 0.5:
            continue
        point = inverse @ (world @ vertex.co)
        node = index_of[riding[0][1]]
        members.setdefault(node, []).append(point)
        low, high = spans.setdefault(
            node, ([point[axis] for axis in range(3)],
                   [point[axis] for axis in range(3)]))
        for axis in range(3):
            low[axis] = min(low[axis], point[axis])
            high[axis] = max(high[axis], point[axis])
    boxes = []
    for node in sorted(spans):
        low, high = spans[node]
        if min(high[axis] - low[axis] for axis in range(3)) < COLLISION_MIN_SIDE:
            continue
        boxes.append([node,
                      [low[axis] - COLLISION_SKIN for axis in range(3)],
                      [high[axis] + COLLISION_SKIN for axis in range(3)]])
    # Two parts of a body share space at every joint - the chest box and the
    # upper-arm box overlap at the shoulder, and with the arms down the glove
    # overlaps the thigh - and overlapping collision pieces are the thing
    # tool.exe warns produces "weird errors in game". So each overlap is taken
    # out of ONE of the two boxes, cut back to the other box's own face: the
    # volume one box gives up is volume the other box already covers, so every
    # point of the model stays inside a box.
    #
    # Cutting both boxes back to the middle of the overlap is the obvious way
    # and it is wrong: the slab between the two new faces belongs to neither.
    # Measured on this build after the arms were fitted to the avatar's joints,
    # that left 1,346 points (3.3%) outside every box, all of them 0.4 units
    # from the nearest face - the depth of the slab, not a missing box. The
    # gate allows 1%.
    #
    # Which box gives way: the one with fewer of its own points in the overlap,
    # so the part that is dense there keeps its full extent.
    #
    # Pairs are settled smallest overlap first (v372). The loop used to walk the
    # boxes in their own order - pelvis, thighs, spine, calves, spine1, feet,
    # head, arms - and v372 measured where that order leads once the lifted
    # shoulder stood inside the head box: the right arm box was cut against the
    # spine first, the head box was then cut against that arm box, and the head
    # box's floor rose to 56.9, baring the chest's shoulders: 2.42% of the model
    # stood outside every box against the 1% bar. Smallest overlap first reads
    # 0.93% on the same geometry, and no two boxes touch.
    for _ in range(6):
        apart = True
        pairs = []
        for first in range(len(boxes)):
            for second in range(first + 1, len(boxes)):
                one, two = boxes[first], boxes[second]
                # Not ``spans``: that name is the dict of each node's own
                # extent, and the put-back loop below reads it (v374).
                room = [min(one[2][axis], two[2][axis])
                        - max(one[1][axis], two[1][axis]) for axis in range(3)]
                if min(room) <= 0.0:
                    continue
                volume = 1.0
                for side in room:
                    volume *= side
                pairs.append((volume, first, second))
        pairs.sort()
        for _volume, first, second in pairs:
            one, two = boxes[first], boxes[second]
            overlap = [min(one[2][axis], two[2][axis])
                       - max(one[1][axis], two[1][axis])
                       for axis in range(3)]
            if min(overlap) <= 0.0:
                continue
            apart = False

            # Choose the axis AND the place that leave the fewest points
            # of either body outside both boxes. This is the gate's own
            # quantity - "points outside every box" - so the split is made
            # to minimise it directly. An axis picked for the shallowest
            # overlap, or for the fewest points in the slab, still put 1.4%
            # outside (bar 1%): the cost of a cut is what it leaves beyond
            # it that the other box does not cover, and that is what this
            # counts.
            def covered(box, point):
                return all(box[1][a] <= point[a] <= box[2][a] for a in range(3))

            best = None
            for axis in range(3):
                if overlap[axis] <= 0.0:
                    continue
                low = max(one[1][axis], two[1][axis])
                high = min(one[2][axis], two[2][axis])
                below, above = ((one, two) if one[1][axis] <= two[1][axis]
                                else (two, one))
                values = sorted(
                    {point[axis] for point in members.get(below[0], ())
                     if low <= point[axis] <= high}
                    | {point[axis] for point in members.get(above[0], ())
                       if low <= point[axis] <= high})
                for cut in [low] + values + [high]:
                    lost = 0
                    for point in members.get(below[0], ()):
                        if point[axis] > cut and not covered(above, point):
                            lost += 1
                    for point in members.get(above[0], ()):
                        if point[axis] < cut and not covered(below, point):
                            lost += 1
                    if best is None or lost < best[0]:
                        best = (lost, axis, cut, below, above)
            if best is None:
                continue
            _lost, axis, cut, below, above = best
            below[2][axis] = cut - COLLISION_SKIN / 2.0
            above[1][axis] = cut + COLLISION_SKIN / 2.0
        if apart:
            break
    # Put back what the cuts took, without touching a neighbour. A face may
    # grow back toward the extent of the points that ride its bone, but only as
    # far as the nearest face standing in front of it, less half the gap: the
    # space it reclaims is space no other box claims, so coverage comes back and
    # no two boxes touch. Cutting each overlap out of the box that had fewer
    # points in it was not enough on its own - measured, 1.8% of the model still
    # stood outside every box (bar 1%), every point of it in a sliver a cut had
    # taken off a box that was thin there.
    #
    # A face stands in front of a box only when it is on the far side of it
    # (v374). The list used to take every box overlapping the other two axes,
    # including one standing wholly behind: the right arm's boxes (y -12..-7)
    # would then cap the waist box's left face (5.53 instead of 6.00) and the
    # waist lose its flanks. Only boxes ahead of the high face, and behind the
    # low face, count now.
    #
    # This loop never ran before v374. The split loop above reused the name
    # ``spans`` for a list of three overlap lengths, so ``spans`` here was that
    # list and ``node not in spans`` was always true: every box kept the size
    # its cuts gave it. Renaming the split's list (``room``) brings the pass to
    # life: the waist box regains its flanks (y -6.95..6.00 against -6.35..5.53
    # cut), the upper-arm boxes their tops, and the share of the model standing
    # outside every box drops from 1.08% to 0.63% (bar 1%).
    for _ in range(40):
        for box in boxes:
            node, low, high = box
            if node not in spans:
                continue
            own_low, own_high = spans[node]
            for axis in range(3):
                others = [other for other in boxes if other is not box
                          and all(min(high[a], other[2][a])
                                  > max(low[a], other[1][a])
                                  for a in range(3) if a != axis)]
                ahead = [other[1][axis] for other in others
                         if other[1][axis] > high[axis]]
                behind = [other[2][axis] for other in others
                          if other[2][axis] < low[axis]]
                want = own_high[axis] + COLLISION_SKIN
                if ahead:
                    want = min(want, min(ahead) - COLLISION_SKIN / 2.0)
                high[axis] = max(high[axis], want)
                want = own_low[axis] - COLLISION_SKIN
                if behind:
                    want = max(want, max(behind) + COLLISION_SKIN / 2.0)
                low[axis] = min(low[axis], want)
    # A box that a split squeezed into nothing cannot be collision.
    return [(node, low, high) for node, low, high in boxes
            if min(high[axis] - low[axis] for axis in range(3)) >= COLLISION_MIN_SIDE]


def _box_triangles(low, high):
    """The twelve triangles of a closed box, wound outward."""
    corners = [(x, y, z) for x in (low[0], high[0])
               for y in (low[1], high[1]) for z in (low[2], high[2])]
    index = {corner: number for number, corner in enumerate(corners)}
    faces = []
    for axis in range(3):
        for side in (0, 1):
            plane = high[axis] if side else low[axis]
            ring = [corner for corner in corners if corner[axis] == plane]
            ring.sort(key=lambda corner: (corner[(axis + 1) % 3],
                                          corner[(axis + 2) % 3]))
            quad = [ring[0], ring[1], ring[3], ring[2]]
            if side:
                quad.reverse()
            faces.append((index[quad[0]], index[quad[1]], index[quad[2]]))
            faces.append((index[quad[0]], index[quad[2]], index[quad[3]]))
    # Wound outward, checked by arithmetic rather than by a convention this
    # build would have to be right about: a triangle whose normal points back
    # at the box's middle is inside out, so it is reversed. tool.exe reads a
    # collision piece as closed only when every face agrees which way is out.
    middle = [(low[axis] + high[axis]) / 2.0 for axis in range(3)]
    fixed = []
    for triangle in faces:
        one, two, three = (corners[number] for number in triangle)
        normal = ((two[1] - one[1]) * (three[2] - one[2])
                  - (two[2] - one[2]) * (three[1] - one[1]),
                  (two[2] - one[2]) * (three[0] - one[0])
                  - (two[0] - one[0]) * (three[2] - one[2]),
                  (two[0] - one[0]) * (three[1] - one[1])
                  - (two[1] - one[1]) * (three[0] - one[0]))
        outward = sum(normal[axis] * ((one[axis] + two[axis] + three[axis]) / 3.0
                                      - middle[axis]) for axis in range(3))
        fixed.append(triangle if outward >= 0.0 else (triangle[0], triangle[2], triangle[1]))
    return corners, fixed


def export_collision_jms(object_data, armature, path, material_name):
    """A collision model as tool.exe reads one: closed boxes, no overlap.

    ``tool collision-geometry <dir>`` looks for ``data\\<dir>\\physics\\<dir>.JMS``
    and writes a model_collision_geometry tag, and it refuses a model whose
    regions differ from the gbxmodel's - so this writes one region, named the
    same as the render model writes it, with the same node block and checksum.
    """
    out, index_of, _rows = _jms_header(armature)
    out.append("1")
    out.append("%s\t<none>" % " ".join(str(material_name).split()))
    out.append("0")                    # no markers: the engine's own is fine
    out.append("1")
    out.append("unnamed")              # the render model's own region
    boxes = collision_boxes(object_data, armature, index_of)
    corners = []
    faces = []
    for node, low, high in boxes:
        piece, triangles = _box_triangles(low, high)
        base = len(corners)
        corners.extend((node, point) for point in piece)
        faces.extend((node, tuple(vertex + base for vertex in triangle))
                     for triangle in triangles)
    out.append("%d" % (len(faces) * 3))
    for _, triangle in faces:
        for vertex in triangle:
            node, point = corners[vertex]
            out.append("%d\t%.6f\t%.6f\t%.6f\t0.000000\t1.000000\t0.000000"
                       "\t-1\t0.000000\t0.000000\t0.000000\t0.000000"
                       % (node, point[0], point[1], point[2]))
    out.append("%d" % len(faces))
    # Faces index the vertex block from its first entry, not from the line they
    # sit on: tool.exe reads these as indices, and a line number walks past the
    # end of the block. Every corner is its own vertex here, so the third face
    # starts at 9.
    for number in range(len(faces)):
        out.append("0\t0\t%d\t%d\t%d"
                   % (number * 3, number * 3 + 1, number * 3 + 2))
    _jms_write(path, out)
    log("collision: %d closed box(es), no two touching, one region named the "
        "same as the model's - tool.exe's region check is why"
        % len(boxes))
    log("wrote %s (%d tris)" % (os.path.basename(path), len(faces) * 2))
    return boxes


def ground_audit(object_data, armature, boxes, index_of=None):
    """The two heights a biped's feet can be placed by, measured together.

    What stands a Halo CE biped on the floor is one of these, and they have to
    agree or the character is drawn at the wrong height:

    * the mesh's own lowest point, which is what the .jms writes as a vertex;
    * the collision model's lowest point, which is where the engine's own
      collision puts his feet.

    There is no third number here. This build writes no physics model - the
    biped it is worn on links no physics tag - so there is no sphere to measure
    and none is printed; a made-up figure would read as a measurement.

    Both in armature space, which is the space the .jms node block is written
    in. Master Chief's own model has his soles on zero, so anything that is not
    zero here is the difference between him and the marine.
    """
    inverse = armature.matrix_world.inverted()
    world = object_data.matrix_world
    soles = min((inverse @ (world @ vertex.co))[2]
                for vertex in object_data.data.vertices)
    collided = min(low[2] for _node, low, _high in boxes) if boxes else soles
    line = ("mesh soles %.2f, collision bottom %.2f, pelvis node %.3f"
            % (soles, collided,
               armature.data.bones["bip01 pelvis"].head_local[2]
               if armature.data.bones.get("bip01 pelvis") else 0.0))
    log("ground: %s - these are what place his feet; the mesh's own lowest "
        "point is the .jms vertex and the collision bottom is the engine's "
        "contact" % line)
    if abs(soles) > 0.05:
        log("ground: the mesh does not stand on zero - its lowest point is "
            "%.2f units off the floor, so the model is lifted or sunk by that "
            "much before any tag is read" % soles)
    return line


def face_camera(centre, tall):
    """A camera on the same front view, as scene data rather than workspace data.

    The saved viewport only survives if Blender loads the workspace saved with
    the file. A Blender set not to load one - or one a little older than the
    Blender that wrote the file - keeps its own default angle instead, and from
    there a standing biped looks tilted, seen from above, with one arm long and
    one short. Nothing on screen then says the model is straight, so the model
    gets blamed for the view. A camera is part of the scene: it cannot be left
    behind, and numpad 0 or F12 puts the model on its feet, upright and facing
    you, in any Blender.
    """
    from mathutils import Euler
    item = bpy.data.objects.get("front view")
    if item is None or item.type != "CAMERA":
        item = bpy.data.objects.new("front view", bpy.data.cameras.new("front view"))
        bpy.context.scene.collection.objects.link(item)
    data = item.data
    data.type = "ORTHO"
    # Portrait, so a standing character fills the frame without its arms being
    # cut off at the sides: ortho_scale is the frame's longer side.
    data.ortho_scale = tall * 1.35
    data.clip_start = max(tall * 0.01, 0.001)
    data.clip_end = tall * 10.0
    item.location = (centre[0] + tall * 2.5, centre[1], centre[2])
    item.rotation_mode = "QUATERNION"
    item.rotation_quaternion = Euler(
        (math.radians(90.0), 0.0, math.radians(90.0)), "XYZ").to_quaternion()
    scene = bpy.context.scene
    scene.camera = item
    scene.render.resolution_x = 1000
    scene.render.resolution_y = 1250
    scene.render.resolution_percentage = 100
    return item


def open_ready(objects):
    """Save the scene the way it should be seen: shaded, and facing you.

    A .blend opens in whatever the viewport was left in, and a fresh viewport is
    Solid - one grey material, no maps at all. The point of this file is to look
    at the model, so every 3D view is put in Material Preview and turned to the
    side the character faces, which is +x in Halo's space. That is a view of the
    model, not a change to it: no coordinate and no object transform moves, so
    the file still holds the game's own axes.

    A viewport is also only half the job, because it is workspace and not every
    Blender loads the workspace in the file, so the same front view is left in
    the scene as a camera too - see face_camera. Returns that camera, so the
    caller can keep it in the file.
    """
    from mathutils import Euler
    meshes = [item for item in objects if item.type == "MESH"]
    if not meshes:
        return None
    low = [1e9] * 3
    high = [-1e9] * 3
    for item in meshes:
        for vertex in item.data.vertices:
            point = item.matrix_world @ vertex.co
            for axis in range(3):
                low[axis] = min(low[axis], point[axis])
                high[axis] = max(high[axis], point[axis])
    centre = [(low[axis] + high[axis]) / 2.0 for axis in range(3)]
    tall = max(high[2] - low[2], high[0] - low[0], high[1] - low[1], 1.0)
    empty = low[0] > 1e8
    # Looking from +x towards the model, level with its middle: the character
    # faces +x, so this is his face, upright and framed.
    look = Euler((math.radians(90.0), 0.0, math.radians(90.0)), "XYZ").to_quaternion()
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type != "VIEW_3D":
                    continue
                try:
                    space.shading.type = "MATERIAL"
                except TypeError:
                    pass
                view = space.region_3d
                view.view_location = centre
                view.view_rotation = look
                view.view_distance = tall * 1.45
                view.view_perspective = "ORTHO"
    if empty:
        return None
    return face_camera(centre, tall)


def save_blend(path, objects, note=None):
    """A .blend you can open: the scene, holding only these objects.

    bpy.data.libraries.write() writes a datablock library rather than a scene,
    so the file opens empty and looks broken. Save the scene itself instead,
    with everything else unlinked for the moment and put back afterwards.
    copy=True leaves the running session's own file alone.
    """
    scene = bpy.context.scene
    # The rigs name textures that are not shipped with them, so those images are
    # broken links: they load as 0x0 and would sit in the saved file as red
    # "missing texture" slots on the item. Nothing is lost by dropping them -
    # they could never have rendered - and the item's own images are packed, so
    # they are kept.
    for image in list(bpy.data.images):
        if image.packed_file or image.size[0] or image.size[1]:
            continue
        try:
            bpy.data.images.remove(image)
        except RuntimeError:
            pass
    for material in list(bpy.data.materials):
        if material.users:
            continue
        try:
            bpy.data.materials.remove(material)
        except RuntimeError:
            pass
    # A note datablock, so the file says what it is and what it is for when it
    # is opened on its own, long after the folder around it is gone.
    text = None
    if note:
        text = bpy.data.texts.new(note[0])
        text.write(note[1])
        # Nothing references a text block, and Blender drops datablocks with no
        # users when the file is saved and reopened. The fake user is what keeps
        # the note inside the file.
        text.use_fake_user = True
    camera = open_ready(objects)
    keep = set(objects)
    if camera is not None:
        keep.add(camera)
    aside = [item for item in list(scene.collection.objects) if item not in keep]
    for item in aside:
        scene.collection.objects.unlink(item)
    try:
        bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    finally:
        for item in aside:
            scene.collection.objects.link(item)
        if text is not None:
            bpy.data.texts.remove(text)
    log("wrote %s" % os.path.basename(path))


def export_objects(path, objects, kind):
    """Write just these objects, with no armature."""
    bpy.ops.object.select_all(action="DESELECT")
    for item in objects:
        item.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    if kind == "fbx":
        bpy.ops.export_scene.fbx(filepath=path, use_selection=True,
                                 apply_scale_options="FBX_SCALE_ALL",
                                 object_types={"MESH"})
    elif kind == "glb":
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB",
                                  use_selection=True)
    else:
        save_blend(path, objects)
        return
    log("wrote %s" % os.path.basename(path))


def export_rig(path, armature, kind):
    """Write the rig on its own, for someone re-binding an item by hand."""
    bpy.ops.object.select_all(action="DESELECT")
    armature.select_set(True)
    bpy.context.view_layer.objects.active = armature
    if kind == "fbx":
        bpy.ops.export_scene.fbx(filepath=path, use_selection=True,
                                 apply_scale_options="FBX_SCALE_ALL",
                                 object_types={"ARMATURE"})
    log("wrote %s" % os.path.basename(path))


def export_rigged(path, mesh, armature, kind, note=None):
    """Write a mesh together with the armature it is skinned to."""
    bpy.ops.object.select_all(action="DESELECT")
    mesh.select_set(True)
    armature.select_set(True)
    bpy.context.view_layer.objects.active = armature
    if kind == "fbx":
        bpy.ops.export_scene.fbx(filepath=path, use_selection=True,
                                 apply_scale_options="FBX_SCALE_ALL",
                                 object_types={"ARMATURE", "MESH"})
    elif kind == "glb":
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB",
                                  use_selection=True)
    else:
        save_blend(path, [mesh, armature], note)
        return
    log("wrote %s" % os.path.basename(path))


def reference_arms(armature_fp, skip):
    """Halo's own first-person arm mesh, when the rig file brought one along."""
    found = []
    for item in getattr(bpy.data, "objects", []) or []:
        if item is skip or getattr(item, "type", None) != "MESH":
            continue
        if item.parent is armature_fp or "cyborg" in item.name.lower():
            found.append(item)
    return found


def halo_arms(armature_fp):
    """The arm mesh the rig file ships, which is Halo's own.

    One pass rigs several items and every one of their first-person sets stays
    parented to the same rig, so by the second item anything merely standing on
    that rig includes the first item's arms. Those are not the model to aim a
    glove at, nor to measure a fit against, so the file's own cyborg body is
    picked when it is there and our own `... arms` objects are left out.
    """
    meshes = reference_arms(armature_fp, None)
    own = [item for item in meshes if "cyborg" in item.name.lower()]
    if own:
        return own
    return [item for item in meshes
            if not item.name.lower().endswith("arms")]


def halo_hand(armature_fp, side, reach=3.6, limit=400):
    """Halo's own hand on one side: which way its flat lies, and its own skin.

    The rig file ships the arms the game draws, so its hand is what the item's
    glove has to lie in - a glove turned a quarter about the arm reads as a
    twist however well it is placed. A hand is a flat thing, so its thinnest
    direction is the palm's normal. The skin comes back with it because a glove
    laid flat can still be a half turn out, and only the model the game draws
    can say which way round it wears it. Both answers are None when the rig
    file brought no arm mesh to measure.
    """
    bones = getattr(getattr(armature_fp, "data", None), "bones", None)
    wrist = bones.get("frame %s wriste" % side) if bones is not None else None
    if wrist is None:
        return None, None
    head = armature_fp.matrix_world @ wrist.head_local
    tail = armature_fp.matrix_world @ wrist.tail_local
    seen = []
    for item in halo_arms(armature_fp):
        matrix = item.matrix_world
        vertices = list(getattr(item.data, "vertices", []) or [])
        step = max(1, len(vertices) // limit)
        for vertex in vertices[::step]:
            point = matrix @ vertex.co
            if point_segment_distance(point, head, tail) <= reach:
                seen.append(point)
    if len(seen) < 12:
        return None, seen or None
    heading = [tail[i] - head[i] for i in range(3)]
    length = math.sqrt(sum(value * value for value in heading))
    if length <= 1e-6:
        return None, seen
    thin = hand_plane(seen, [value / length for value in heading])
    if thin is None:
        return None, seen
    return thin, seen


def arm_fit(points, armature_fp, skip, sample=400):
    """How close the carried arms are to Halo's own, as (mean, worst) units.

    The rig file ships the arms the game actually uses, so they are the target
    the item's arms have to stand in - not just the bones, which the item's
    thicker or longer limbs can sit around and still be in the wrong place.
    """
    reference = [item for item in halo_arms(armature_fp) if item is not skip]
    if not reference or not points:
        return None
    cloud = []
    for item in reference:
        verts = list(item.data.vertices)
        step = max(1, len(verts) // 600)
        cloud.extend(item.matrix_world @ vert.co for vert in verts[::step])
    if not cloud:
        return None
    step = max(1, len(points) // sample)
    gaps = [min((point - other).length for other in cloud) for point in points[::step]]
    return sum(gaps) / len(gaps), max(gaps)


def meta(object_data, key, default=None):
    """A custom property off an object, tolerating anything that has none."""
    try:
        return object_data.get(key, default)
    except AttributeError:
        return default


def halo_note(stem, mesh, armature, arms=False):
    """The text block saved inside a Halo .blend, so the file says what it is.

    Copied out of the folder - mailed, dropped into another project - a .blend
    carries nothing that names the game its rig belongs to, or what to do with
    it next. The note travels with the file instead of living in a README beside
    it, and it is a datablock, not a file on disk.
    """
    if arms:
        title = "Halo CE first-person arms - %s" % stem
        what = ("the item's arms on Halo's first-person arms skeleton. Halo's "
                "in-game hands are a separate model from the body, so this is "
                "the set a player sees holding a weapon.")
    else:
        title = "Halo CE - %s" % stem
        what = ("the item on Halo CE's 19-bone biped, ready to export or to "
                "merge with other items.")
    lines = [
        title,
        "",
        "this file : " + what,
        "rig       : %s, %d bones, Halo units (100 units = 1 metre)"
        % ((armature.name, len(armature.data.bones)) if armature else ("none", 0)),
        "mesh      : %s, %d vert(s), %d material(s)"
        % (mesh.name, len(mesh.data.vertices), len(mesh.data.materials)),
        "textures  : packed into this file, so it opens with its colours",
        "view      : straight on, from the side the character faces; the",
        "            'front view' camera looks along it - numpad 0 shows it",
        "            upright even if this Blender did not load the saved viewport",
        "export    : BlueStreak 1.0.4 .jms exporter on the mesh",
        "merge     : append another item's - halo.blend and join the meshes;",
        "            every item is skinned to the same biped",
        "version   : %s" % VERSION,
        "build     : %s" % BUILD,
    ]
    if not arms:
        fitted = meta(mesh, "biped_fit")
        if fitted:
            lines.insert(4, "fit       : %s" % fitted)
    if arms:
        worst = meta(mesh, "carried_units")
        moved = meta(mesh, "carried_verts") or 0
        if worst is not None and moved:
            lines.insert(4, "carried   : %d vert(s) moved onto Halo's frame "
                            "bones, up to %.2f units" % (moved, worst))
        elif worst is not None:
            lines.insert(4, "carried   : NOTHING MOVED - this mesh is not on "
                            "Halo's rig, so the arms are still in the pose the "
                            "item was modelled in")
    return ("READ ME - %s.txt" % ("fp arms" if arms else "halo"),
            "\n".join(lines) + "\n")


def roots_of(rig):
    return [bone.name for bone in rig.data.bones if bone.parent is None]


def rig_scene_lines(armature, nxe=None):
    """The Blender scene and the rigs, as a short section of report.txt.

    These used to be scene.json and skeleton.json, two JSON dumps in every item
    folder that nothing read back. What is worth keeping when a rig comes out
    wrong is short: which Blender, at what scale, which meshes arrived with how
    many vertices and materials, and where each rig's bones start. All of that
    fits in a few lines beside the item it describes.
    """
    lines = ["", "scene", ""]
    version = getattr(bpy.app, "version_string", "unknown")
    units = getattr(getattr(bpy.context.scene, "unit_settings", None),
                    "scale_length", 1.0)
    lines.append("  blender      : %s, unit scale %g" % (version, units))
    meshes = 0
    for item in getattr(bpy.data, "objects", []):
        if getattr(item, "type", None) != "MESH":
            continue
        meshes += 1
        where = list(getattr(item, "location", []) or [])
        moved = ""
        if len(where) == 3 and any(abs(value) > 1e-6 for value in where):
            moved = ", at (%.3f, %.3f, %.3f)" % (where[0], where[1], where[2])
        lines.append("  mesh         : %s, %d vert(s), %d material(s)%s"
                     % (item.name, len(item.data.vertices),
                        len(item.data.materials), moved))
    lines.append("  meshes       : %d" % meshes)
    # The counts are already in the header; what the JSON dumps added on top of
    # them is where each rig starts, which is what a misplaced item looks like.
    for label, rig in (("armature", armature), ("NXE skeleton", nxe)):
        if not rig:
            continue
        roots = roots_of(rig)
        lines.append("  %-13s: root(s) %s" % (label, ", ".join(roots) or "none"))
        if roots:
            root = next((bone for bone in rig.data.bones
                         if bone.name == roots[0]), None)
            head = getattr(root, "head_local", None) if root else None
            if head is not None:
                lines.append("  %-13s  root at (%.3f, %.3f, %.3f)"
                             % ("", head[0], head[1], head[2]))
    return lines


def report_text(options, records, stems, armature, nxe=None):
    lines = ["Avatar item rig report", ""]
    lines.append("rig file      : %s" % os.path.basename(options["rig"] or ""))
    lines.append("version       : %s" % VERSION)
    lines.append("build         : %s" % BUILD)
    lines.append("arms file     : %s" % os.path.basename(options["fp"] or "(none)"))
    if armature:
        lines.append("armature      : %s (%d bones) from %s"
                     % (armature.name, len(armature.data.bones),
                        os.path.basename(options["rig"] or "")))
    elif options["rig"]:
        # The file was there but had no armature in it, which is the difference
        # between a missing rig and a rig that would not load - saying which is
        # the whole reason this line exists.
        lines.append("armature      : NOT loaded - %s holds no armature"
                     % os.path.basename(options["rig"]))
    else:
        lines.append("armature      : none - no rig file was given, NXE rig only")
    if nxe:
        lines.append("NXE skeleton  : %s (%d joints)"
                     % (nxe.name, len(nxe.data.bones)))
    lines.append("items         : %d" % len(stems))
    lines.append("")
    for record, stem in zip(records, stems):
        lines.append(stem)
        lines.append("  id        : %s" % record.get("id", ""))
        # Where the name came from, so it is never invisible: a title the
        # container states, or the fallback when it states none.
        if record.get("title"):
            lines.append("  title     : %s (from %s)"
                         % (record["title"], record.get("title_source") or "the container"))
        else:
            lines.append("  title     : none in this container - named %s" % stem)
        table = record.get("colour_table") or {}
        lines.append("  colours   : table %s, %d swatch(es)"
                     % ("yes" if table.get("present") else "no",
                        table.get("swatches") or 0))
        # Which bone it rides, because an item file never says where it is worn.
        if record.get("jms_errors") is not None:
            count = len(record["jms_errors"]) + len(record.get("jms_arms_errors") or [])
            lines.append("  jms check : %s" % ("ok" if not count else
                                               "%d problem(s)" % count))
        lines.append("  placement : %s" % (record.get("placement") or "as authored"))
        if record.get("biped_fit"):
            for line in record["biped_fit"]["lines"]:
                lines.append("  %s" % line)
        lines.append("  nxe rig   : %s" % (record.get("nxe_binding") or "not skinned"))
        lines.append("  bound to  : %s" % (record.get("binding") or "not skinned"))
        if record.get("rig"):
            lines.append("  rig check : %s" % record["rig"])
        if record.get("join"):
            lines.append("  join      : %s" % record["join"])
        if record.get("halo_file"):
            lines.append("  halo file : %s" % record["halo_file"])
        lines.append("  hek build : data\\%s\\ - one build, team colour" % stem)
        # The head is a material of its own, so it needs a shader of its own.
        # Left unsaid, the engine has nothing to draw it with and falls back to
        # its stock white shader: that white face is the missing tag, not the
        # model's texture, and it looks identical to a blank map.
        lines.append("  shaders   : the model names %d material(s). tool.exe finds a"
                     " shader tag by NAME, anywhere under tags\\ - its own folder,"
                     " yours, a mod folder, it makes no difference - and a name with"
                     " no tag draws WHITE in game rather than an error, so make one"
                     " for each name below, wherever you keep your tags."
                     % len(record.get("materials") or []))
        for material in record.get("materials") or []:
            sheet = record.get("material_maps", {}).get(
                material, "%s base map.tif" % stem)
            lines.append("              - \"%s\"  ->  a shader_model called that"
                         " (e.g. tags\\%s.shader_model), base map = a bitmap"
                         " called %s"
                         % (material, material,
                            os.path.splitext(os.path.basename(sheet))[0]))
        lines.append("              If two tags share a name, tool.exe takes the"
                     " first folder in alphabetical order: keep the real tag"
                     " in tags\\%s\\shaders\\ and no tag in"
                     " tags\\%s\\fp\\shaders\\ - H1A Tool writes an empty copy"
                     " there when a shader tag is missing. The fp folder has"
                     " no shaders folder of its own: the compile script moves"
                     " every tag out of tags\\%s\\fp\\shaders\\ into"
                     " tags\\%s\\shaders\\ (a stale copy as .notused) and"
                     " removes that folder before anything is compiled, and"
                     " again straight after the fp arms compile, so the fp"
                     " arms read tags\\%s\\shaders\\ like the body."
                     % (stem, stem, stem, stem, stem))
        if os.path.exists(os.path.join(options["out"], "%s face.png" % stem)):
            lines.append("  face      : the head is material \"%s\", bound to "
                         "%s face.tif" % (tag_name(stem, "face"), stem))
            lines.append("              Guerilla: a shader_model called \"%s\" (e.g."
                         " tags\\%s.shader_model, or beside your own tags),"
                         " base map = a bitmap called \"%s face\", assigned to"
                         " that material."
                         % (tag_name(stem, "face"), tag_name(stem, "face"), stem))
            lines.append("              With no tag of that name the engine draws the"
                         " head with its stock white shader.")
            lines.append("              So a white face means a missing or empty shader"
                         " tag, not a missing texture - and if")
            lines.append("              tool.exe has already made an empty one, delete it"
                         " before making the real one.")
        if record.get("arms_file"):
            lines.append("  fp arms   : %s" % record["arms_file"])
            lines.append("              %s" % (record.get("arms_binding")
                                               or "not skinned"))
            if record.get("arms_carried"):
                lines.append("              %s" % record["arms_carried"])
            if record.get("arms_angle"):
                lines.append("              %s" % record["arms_angle"])
            if record.get("arms_fit_angle"):
                lines.append("              %s" % record["arms_fit_angle"])
            if record.get("arms_fit"):
                lines.append("              %s" % record["arms_fit"])
            if record.get("arms_fingers"):
                lines.append("              %s" % record["arms_fingers"])
            if record.get("arms_fingers_bones"):
                lines.append("              %s" % record["arms_fingers_bones"])
            if record.get("arms_finger_bones"):
                lines.append("              per bone, from the glove's skin "
                             "(+ outside, - inside):")
                for entry in record["arms_finger_bones"]:
                    lines.append("                %s" % entry)
            if record.get("arms_torn"):
                lines.append("              %s" % record["arms_torn"])
        lines.append("  vertices  : %d" % (record.get("model", {}).get("vertices") or 0))
        # What an avatar's own export added under the item, and what it did not.
        lines.extend(record.get("port") or [])
        lines.append("")
    lines.extend(rig_scene_lines(armature, nxe))
    return "\n".join(lines)


MAX_DIR = "extracted for max users"
BLENDER_DIR = "extracted for blender users"
HEK_DIR = "extracted for hek users"
# The item's own folder. One build, the one that takes the team colour: only the
# multiplayer version uses it, so there is no sp/mp pair to choose between.
# Must match extract_items.PLAIN_SUFFIX.
PLAIN_SUFFIX = ""


def hek_folders(out, stem):
    r"""Make data\<item>\ for both channel orders and say where each part goes.

    tool.exe takes data\<item>\ as its source directory and looks inside it by
    name: models\ for the .jms it compiles, animations\ for animation data, and
    bitmaps\ for the textures. The first-person arms are a model of their own,
    so they get fp\models\ and fp\source\ rather than being left in with the
    body's - but no fp\bitmaps\: their .jms names the same materials as the
    body's, so Tool resolves both models to the one shader tag per material and
    the one bitmap tag per map in the item's own bitmaps\, and a second copy
    would be a folder of files no tag points at. The .jms sits in the model
    folder itself, because that is the one folder tool.exe compiles; source\
    holds only the file the model was exported from - the .blend and the .fbx -
    so nothing in it is ever compiled twice. The collision source is not a
    model and does not belong in models\ either: it goes in collision\, which
    no tool scans, and the compile script copies it into physics\ for the one
    verb that reads it there. There is no physics\ folder in the build: the
    biped this suit is worn on links no physics tag.

    Both orders are made here, by the same code, so pc\ and xbox\ cannot come
    out with different folders - and each order's bitmaps hold that order's own
    maps, because the pc and xbox masks are not the same bytes.
    """
    made = {}
    for order in ("pc", "xbox"):
        item_dir = os.path.join(out, HEK_DIR, order, "data",
                                stem + PLAIN_SUFFIX)
        tree = {"item": item_dir,
                "bitmaps": os.path.join(item_dir, "bitmaps"),
                "models": os.path.join(item_dir, "models"),
                "animations": os.path.join(item_dir, "animations"),
                "collision": os.path.join(item_dir, "collision"),
                "source": os.path.join(item_dir, "source"),
                "fp": os.path.join(item_dir, "fp"),
                "fp_models": os.path.join(item_dir, "fp", "models"),
                "fp_source": os.path.join(item_dir, "fp", "source")}
        for path in tree.values():
            os.makedirs(path, exist_ok=True)
        made[order] = tree
    return made


def mirror_fbx(out, blend_dir, stems):
    r"""Copy every rigged .fbx into max\, where a Max user will look for it.

    3ds Max opens .fbx as well as .obj, and cannot open a .blend at all, so a
    Max user should not have to reach into blender\ for the rigged model. The
    .blend and .glb stay Blender's own: they are formats Blender writes for
    itself, not formats Max reads.
    """
    models_dir = os.path.join(out, MAX_DIR)
    os.makedirs(models_dir, exist_ok=True)
    copied = 0
    for stem in sorted(set(stems)):
        for suffix in (" - halo", " - halo fp arms", " - NXE", " - unrigged"):
            name = "%s%s.fbx" % (stem, suffix)
            source = os.path.join(blend_dir, name)
            if os.path.exists(source):
                shutil.copyfile(source, os.path.join(models_dir, name))
                copied += 1
    return copied


def copy_file(source, target):
    """Copy a file, unless the two paths are the same file.

    The build that is the item's own folder is also the source of the copies,
    so its files are already where they belong.
    """
    if os.path.abspath(source) == os.path.abspath(target):
        return False
    shutil.copyfile(source, target)
    return True


def ship_item_pictures(record, items_dir, out, stem):
    """Copy the item's own maps beside the build, before organise() sorts them.

    The rigging pass starts from an already-extracted item, and its output
    folder is a new one: the item's base map, its decal blend and its masks
    live beside the .obj, not beside the .blend. Without this, the only base
    map in the output is the ported body's skin - measured on v338/v417, the
    armour's shader was handed `body.tif` under the base map's name and the
    whole suit drew as flat tan. The item's own pictures are copied under
    their own names; organise() then puts the .png/.tga beside the rigs and
    the .tif where tool.exe compiles it.
    """
    obj = record.get("obj")
    if not obj:
        return 0
    folder = os.path.dirname(os.path.join(items_dir, obj.replace("/", os.sep)))
    if not os.path.isdir(folder):
        return 0
    wanted = {"base map", "base map + decal", "decal map", "multipurpose",
              "change colour", "tint mask", "detail", "shine", "glow"}
    copied = []
    for name in sorted(os.listdir(folder)):
        low = name.lower()
        if not low.startswith(stem.lower() + " "):
            continue
        if not low.endswith((".png", ".tga", ".tif")):
            continue
        key = os.path.splitext(name[len(stem) + 1:])[0].lower()
        if key not in wanted:
            continue
        target = os.path.join(out, name)
        if os.path.abspath(os.path.join(folder, name)) == os.path.abspath(target):
            continue
        shutil.copyfile(os.path.join(folder, name), target)
        copied.append(name)
    # The .tif copies are the ones tool.exe compiles, and extraction keeps them
    # in the HEK tree rather than beside the .obj. Without these the only
    # base map.tif in the build is the ported body's skin again.
    hek = os.path.join(items_dir, HEK_DIR, "pc", "data", stem, "bitmaps")
    if os.path.isdir(hek):
        for name in sorted(os.listdir(hek)):
            low = name.lower()
            if not low.startswith(stem.lower() + " ") or not low.endswith(".tif"):
                continue
            key = os.path.splitext(name[len(stem) + 1:])[0].lower()
            if key not in wanted:
                continue
            target = os.path.join(out, name)
            if os.path.abspath(os.path.join(hek, name)) == os.path.abspath(target):
                continue
            shutil.copyfile(os.path.join(hek, name), target)
            copied.append(name)
    if copied:
        log("%s: carried the item's own %d picture(s) into the build - %s"
            % (stem, len(copied), ", ".join(copied)))
    return len(copied)


def share_files(source, target, endings=None):
    r"""Copy the files of one folder into another, making the target.

    Halo's own data\<item>\ is a folder of folders, and the same file is wanted
    in more than one of them - the textures a model compiles against, the file
    it was exported from. `endings` keeps the copy to the kinds asked for.
    """
    if not os.path.isdir(source):
        return 0
    os.makedirs(target, exist_ok=True)
    copied = 0
    for name in sorted(os.listdir(source)):
        path = os.path.join(source, name)
        if not os.path.isfile(path):
            continue
        if endings is not None and not name.lower().endswith(
                tuple(ending.lower() for ending in endings)):
            continue
        if os.path.abspath(path) == os.path.abspath(os.path.join(target, name)):
            # The build that is the source folder itself shares its own files.
            continue
        shutil.copyfile(path, os.path.join(target, name))
        copied += 1
    return copied


def jms_material_names(text, suffix):
    r"""A .jms with `suffix` added to every material name.

    The material section is the one place a .jms names a shader: a count, then
    one '<name>\t<none>' a material, and the faces below refer to a material by
    index rather than by name. Renaming here renames what tool.exe looks for
    without touching the mesh, which is what lets one item become two builds
    whose shaders can sit beside each other.
    """
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(newline)
    header = lines[0].split("\t")
    if len(header) < 3 or header[0].strip() != "8200":
        raise ValueError("not a .jms: %r" % lines[0][:40])
    nodes = int(header[2])
    at = 1 + nodes
    if at >= len(lines):
        raise ValueError("the .jms ends before its materials")
    count = int(lines[at].strip())
    out = lines[:at + 1]
    for index in range(count):
        parts = lines[at + 1 + index].split("\t")
        parts[0] = parts[0] + suffix
        out.append("\t".join(parts))
    out.extend(lines[at + 1 + count:])
    return newline.join(out)


def hek_builds(out, stems):
    r"""Finish each item's one build: decal in the base map, arms beside it.

    Halo CE ships an item as a tag built from data\<item>\, and only the
    multiplayer version uses team colour - so there is one build, in the item's
    own folder, carrying the team-colour mask in its multipurpose map. The decal
    is baked into the base map because CE's shader_model samples one colour
    layer: the bitmap holds it or it is not there at all.

    There used to be four folders per item (sp, sp-decals, mp, mp-decals) with
    the .jms renamed for each, because tool.exe names tags after files. One
    build needs none of that: the model keeps its own name, so the tag is the
    item.
    """
    made = []
    for stem in sorted(set(stems)):
        for order, tree in hek_folders(out, stem).items():
            # Both base maps stay: the item's own and the copy with its decal
            # blended in, which is the one a shader binds when the suit should
            # show the decal. Copying the blend over the plain map is what used
            # to leave the HEK folder holding a different texture from the
            # Blender folder, with nothing left to compare against. The arms
            # read these same maps: their .jms materials are the body's names,
            # so one shader tag per material serves both models and nothing is
            # copied into fp\.
            # models\ is the model, and only the model: the one .jms tool.exe
            # compiles. Nothing else goes in it - not a .blend, not a .fbx, not
            # a second copy of the .jms. The file the model came from is in
            # source\, one folder across, where nothing is compiled and nothing
            # can be mistaken for the model.
            made.append(tree["item"])
    return made


def mirror_jms(out, stems):
    r"""Copy each Halo text model into the xbox folder as well.

    tool.exe compiles the same .jms for either target - which one it builds is a
    flag to the compiler, not a difference in the file - so an xbox user should
    not have to reach into pc\ for the model when that target's bitmaps are
    already sitting in its own data\<item>\bitmaps\.
    """
    hek = os.path.join(out, HEK_DIR)
    copied = 0
    for stem in sorted(set(stems)):
        # models\ holds the body's .jms, fp\models\ the first-person set's, and
        # each has a source\ beside it holding the file it was exported from.
        for folder, endings in ((("models",), (".jms",)),
                                (("fp", "models"), (".jms",)),
                                (("collision",), None),
                                (("source",), None),
                                (("fp", "source"), None)):
            plain = stem + PLAIN_SUFFIX
            source_dir = os.path.join(hek, "pc", "data", plain, *folder)
            target_dir = os.path.join(hek, "xbox", "data", plain, *folder)
            copied += share_files(source_dir, target_dir, endings)
    return copied


def ship_source_rigs(out, options, armature):
    """Halo's own rig files, kept beside the items for repair.

    They are the base every item is skinned to, so they are not the item's file
    and they do not sit beside it: they go in their own "source rigs" folder,
    named as they came. Someone re-binding an item by hand, or checking a shape
    that came out wrong, then has the exact skeleton the pass used - and Max
    gets the biped as .fbx, because it cannot open a .blend at all.
    """
    folder = os.path.join(out, BLENDER_DIR, "source rigs")
    os.makedirs(folder, exist_ok=True)
    shipped = []
    for source in (options.get("rig"), options.get("fp")):
        if not source or not os.path.exists(source):
            continue
        name = os.path.basename(source)
        shutil.copyfile(source, os.path.join(folder, name))
        shipped.append(name)
    if armature and options.get("rig"):
        fbx = os.path.splitext(os.path.basename(options["rig"]))[0] + ".fbx"
        os.makedirs(os.path.join(out, MAX_DIR), exist_ok=True)
        export_rig(os.path.join(out, MAX_DIR, fbx), armature, "fbx")
        shipped.append(fbx)
    return shipped


def main():
    options = args()
    TAG_PREFIX[0] = bool(options.get("tag_prefix"))
    log("%s - build %s" % (VERSION, BUILD))
    reset_scene()
    # Halo's two rig files are optional: without them the item still gets its
    # NXE rig, which needs nothing but the skeleton carried in this script.
    armature = None
    armature_fp = None
    if options["rig"]:
        armature = biped_armature(append_from(options["rig"]))
        if not armature:
            log("%s holds no armature" % options["rig"])
        else:
            # Both rig files call their armature "Armature"; opened together
            # one becomes "Armature.001" and the item's notes stop saying
            # which skeleton the file is on.
            armature.name = "halo biped"
    else:
        log("no --rig given: writing the NXE rigs only")
    fit = 1.0
    if armature:
        log("biped %r with %d bones" % (armature.name, len(armature.data.bones)))
        fit = body_fit(armature)
        log("Halo fit x%.3f: the biped is %.2f m against the %.2f m body the items "
            "are authored for" % (fit, fit * AUTHORED_BODY_HEIGHT, AUTHORED_BODY_HEIGHT))
        arms = append_from(options["fp"])
        if arms:
            log("first-person arms added: %s" % ", ".join(item.name for item in arms))
            # The arms model is the only one with fingers, so hand items are
            # bound to it as well as to the biped.
            for object_data in arms:
                if object_data.type == "ARMATURE":
                    armature_fp = object_data
            if armature_fp:
                armature_fp.name = "fp arms (Halo's own)"
                log("first-person arms rig: %r with %d bones"
                    % (armature_fp.name, len(armature_fp.data.bones)))

    # The item is the model. The site's arms-down export is read as a
    # reference: its skin says where the artist put the same points when the
    # arms hang, and its joints say where the arms turn. Its mesh is never
    # taken - the item's own geometry ships. Its coordinates and sheet are:
    # extraction has already written them onto the item's points when the
    # export's copy is the item's mesh point for point (v342), so the .obj, the
    # .blend and this pass's .jms all read the layout the export draws.
    reference_pose = None
    reference_path = options.get("port_pose")
    if not reference_path and options.get("port"):
        beside = os.path.splitext(options["port"])[0] + "_arms_down.glb"
        if os.path.exists(beside):
            reference_path = beside
    if reference_path:
        reference_pose = the_export_holds_a_pose(reference_path)
        if reference_pose:
            biggest = max(len(mesh["posed"]) for mesh in reference_pose["meshes"])
            log("reference pose: %s - the avatar's own arms-down export, holding "
                "%d point(s) in the pose its skeleton draws them; used as a "
                "reference for the item's own points, never as its mesh or paint"
                % (os.path.basename(reference_path), biggest))
        else:
            log("reference pose: %s carries no skin, so the pose is not taken "
                "from it" % os.path.basename(reference_path))

    items = catalogue_items(options["items"])
    if not items:
        log("nothing to rig")
        return 3

    os.makedirs(options["out"], exist_ok=True)

    # The rig the item actually ships against: the NXE avatar skeleton. It is
    # built once, in avatar space, and every item's NXE copy is bound to it.
    nxe_rig = nxe_armature()

    # The catalogue's own full-body item is the base every part hangs off:
    # a hat or a pair of boots is geometry floating where a body should be.
    body = None
    for record, path in items:
        label = (record.get("id", "") + " " + record.get("name", "")).lower()
        if "body" in label:
            body = (record, path)
            break
    if body:
        log("base body in the catalogue: %s" % (body[0].get("name") or body[0]["id"]))

    rigged = []
    # Textures the ported body needs in the HEK tree, per item: they belong to a
    # model that only exists once this pass has joined and skinned it, so they
    # are written with the model rather than by extraction.
    port_textures = {}
    total_items = max(len(items), 1)
    for number, (record, path) in enumerate(items, 1):
        stage = 0.04 + 0.92 * (number - 1) / total_items
        progress(stage, "item %d of %d: reading %s"
                 % (number, len(items), item_stem(record)))
        meshes = import_obj(path)
        # The weights the item was drawn with, read from the container itself.
        # Halo's own re-skin cannot reproduce them: its hand hangs beside the
        # hip, and a nearest-bone bind hands the belt to it. This is the only
        # ownership that puts every plate on the bone the artist put it on.
        own_weights = authored_binding(record, options["items"])
        # Before anything names them: the .blend, .fbx, .glb and .jms all name
        # a material, and a .jms material name is the shader tool.exe looks for.
        # The bitmap it is named after is the one the material wraps - the item's
        # base map, or its flat colour when it carries no texture.
        stem = item_stem(record)
        bitmap = ("%s base map" % stem if record.get("texture")
                  else "%s colour" % stem)
        named_materials = name_item_materials(meshes, bitmap)
        # The item's own box, in the space the avatar's export is authored in.
        # 360sona names the item's copy in an export after the slot it fills -
        # the armour came back as plain "hair" - so the port recognises the item
        # by its geometry as well as by its name, and leaves out the duplicate.
        item_box = mesh_box_of(meshes)
        item_points = sum(len(part.data.vertices) for part in meshes)
        label = record.get("name") or record["id"]
        ported_materials = None
        ported_head_material = None
        ported_box = None
        is_body = body is not None and record is body[0]
        # Avatar space is y-up in metres, so anything stopping below 1.45 m is
        # missing its head and shoulders and needs the base body underneath.
        tallest = max((vertex.co.y for item in meshes for vertex in item.data.vertices),
                      default=0.0)
        if body and not is_body and tallest < 1.45:
            log("%s stops at %.2f m, merging the base body in" % (label, tallest))
            meshes = meshes + import_obj(body[1])
        # An avatar can be given as well: its own head, face and the patch of
        # neck the item leaves bare. Only a whole body has parts like that - a
        # hat or a tee is worn on the catalogue's body, which already brings a
        # head, and two bodies under one item is not a smaller mistake than none.
        ported = None
        if options["port"] and not is_body:
            if tallest >= 1.45:
                # Does the item bring its own head and face? A costume's export
                # carries a face sheet, and this armour paints one. When it does,
                # the avatar's head must not be added on top of it.
                item_head = any("face" in (slot.material.name or "").lower()
                                for part in meshes for slot in part.material_slots
                                if slot.material)
                ported = import_port(options["port"], item_stem(record),
                                     options["out"],
                                     eyes_forward=options["eyes_forward"],
                                     item_box=item_box, item_head=item_head,
                                     pose=reference_pose)
                if ported["objects"]:
                    # Tag the avatar's own vertices before the join, so the
                    # armour beside them can copy the bones the flesh rides.
                    for part in ported["objects"]:
                        tag = part.vertex_groups.new(name=PORT_GROUP)
                        tag.add([vertex.index for vertex in part.data.vertices],
                                1.0, "REPLACE")
                    meshes = meshes + ported["objects"]
                    record["port"] = ported["lines"]
                    if ported.get("join"):
                        record["join"] = "; ".join(ported["join"])
                    port_textures[item_stem(record)] = ported["textures"]
                    ported_materials = ported["material_objects"]
                    ported_head_material = ported["head_material"]
                    ported_box = ported["box"]
            else:
                log("--port not used for %s: it stops at %.2f m, so it is worn on a "
                    "body - the catalogue's body fills what it leaves bare"
                    % (label, tallest))
        # Every object in the join carries the export-point columns, even the
        # item's (filled with -1): the join keeps an attribute only when the
        # active mesh has it, and the head and neck are the meshes that need
        # theirs on the other side of the join.
        for part in meshes:
            for attribute in ("port_mesh", "port_point"):
                if attribute in part.data.attributes:
                    continue
                drawn = part.data.attributes.new(attribute, "INT", "POINT")
                for spot in range(len(part.data.vertices)):
                    drawn.data[spot].value = -1
        merged = join_meshes(meshes, options["name"] or label)
        if not merged:
            continue
        # The export's head is two half-meshes that meet at the nose without
        # sharing a vertex. Welding the pairs that coincide turns the join into
        # one surface, which is what gives it one shading normal instead of a
        # 24 degree kink down the middle of the face.
        if ported_materials:
            welded = weld_seam(merged, ported_materials)
            if welded:
                log("port: the export cuts the face into two meshes that meet at "
                    "the nose; welded %d vertex pair(s) along their join, so the "
                    "head shades as one surface" % welded)
        prepare(merged)
        apply_uv_sets(merged, record)
        # The item's own face coordinates are a placeholder: on this armour they
        # sit inside one texel of the sheet, which is why the game showed a blank
        # mask and why the head read as skin smeared over the helmet. Lay the
        # painted face out from where the head actually is - across y, up z - so
        # every face of the skin material covers the sheet instead of one pixel.
        # After apply_uv_sets, so every layer carries it, and after the join with
        # the ported head, which merges UV layers and would drop what was written
        # before it.
        # Before the face is laid out or the model is exported: the shader
        # name has to be the map's name, or the head is painted with the
        # body's sheet. Measured on v340, the port had the two crossed.
        name_materials_after_their_maps(merged, stem)
        projected = project_face_uvs(merged.data)

        if projected:
            log("%s: %d face(s) of the skin laid out on the sheet from the head's "
                "own box, in every UV layer, so none of them samples one texel"
                % (merged.name, projected))
        # The maps the item shipped with, bound before anything is exported:
        # a material with no image draws one flat colour in Blender, and this
        # armour's largest surface arrived that way.
        bind_item_map(merged, os.path.dirname(path))
        # Before anything is weighted: the item ships exact copies of its own
        # points, so a seam is two surfaces touching rather than one surface,
        # and every open rim is a hole the engine draws the background through.
        welded = weld_surface(merged)
        if welded:
            log("%s: welded %d duplicate vertex/vertices - points the item ships "
                "twice, which read as detached faces and could not hold a seam"
                % (merged.name, welded))
        closed, added, left, painted = close_borders(merged)
        if closed or left or painted:
            log("%s: closed %d open border(s) with %d face(s) so no edge of the "
                "model is open%s%s"
                % (merged.name, closed, added,
                   " - %d border(s) did not close" % left if left else "",
                   "; %d open rim(s) left without a cap because the item's own "
                   "painted plates already cover them" % painted if painted else ""))

        # The costume's own face, painted by the avatar's sheet it was laid out
        # for. Before the copies are taken, so the .blend, the .fbx and the .jms
        # all carry one face.
        # Faces pinned to uv (0, 0) draw the atlas corner as a flat colour -
        # 27 of them on the chest plate. Give them the coordinates of the face
        # they share a vertex with, which is the same atlas laid out the same way.
        flattened = fill_flat_uvs(merged.data)
        if flattened:
            log("%s: %d face(s) pinned to uv (0,0) were laid out through the "
                "plane of the face beside them - the chest plate was drawing a "
                "flat patch, and the patch now carries the same camouflage at "
                "the same scale" % (merged.name, flattened))
        opened = open_collapsed_uvs(merged.data)
        if opened:
            log("%s: %d zero-area UV face(s) on the base map were laid out "
                "beside their own line - each keeps its line and steps at most "
                "two texels toward the plate beside it"
                % (merged.name, opened))

        if ported and ported.get("face_sheet"):
            sheet = ported["face_sheet"]
            painted = bind_face_sheet(
                merged, sheet,
                os.path.join(options["out"], "%s %s.png" % (stem, sheet[0])),
                stem)
            if painted:
                port_textures.setdefault(stem, []).append(sheet)
        if not named_materials:
            name_remaining_materials(merged, bitmap, stem)
        # Again, after every pass that can move a material between slots.
        name_materials_after_their_maps(merged, stem)
        progress(stage + 0.02 * 0.92, "item %d of %d: %s joined (%d verts)"
                 % (number, len(items), merged.name, len(merged.data.vertices)))
        # The NXE copy stays in the item's own space - y-up metres, as the
        # package stores it - and is skinned to the NXE skeleton in that space,
        # so the NXE files carry the game's own rig and not a floating mesh.
        nxe = merged.copy()
        nxe.data = merged.data.copy()
        nxe.name = "%s NXE" % merged.name
        nxe.data.name = nxe.name
        bpy.context.scene.collection.objects.link(nxe)
        # The NXE copy is still in the item's own metres, so the size limit
        # has to be a metre limit too - 3 Halo units, not 3 metres.
        # The avatar skeleton is authored y-up; the imported item is displayed
        # z-up, so the skeleton is set to the item's transform and both stand
        # the same way. Without this the binding compares two different spaces.
        nxe_rig.matrix_world = nxe.matrix_world
        record["nxe_binding"] = skin(
            nxe, nxe_rig, rigid=is_prop(nxe, 3.0 / HALO_UNITS_PER_METRE))
        # The item's own skeleton, read before Halo's pose can move its hand
        # beside the hip: the trouser points, by the NXE leg bones.
        own_legs = None
        arms_item = None
        arms_rig = None
        if armature:
            prop = is_prop(merged, 3.0 / HALO_UNITS_PER_METRE)
            anchor = None if prop else garment_anchor(merged, armature)
            body = bool(not prop and anchor is None and whole_body(merged))
            if prop:
                record["placement"] = "kept where the file puts it, grown in place"
            elif anchor:
                record["placement"] = anchor[2]
            elif body:
                record["placement"] = ("kept at the shape the file authored, "
                                       "brought onto the biped's height")
            else:
                record["placement"] = "body height, grown from the floor"
            # A whole body is scaled, never fitted. Carrying it joint by joint
            # lands its joints on Halo's bones and bends it to Halo's
            # proportions on the way - every axial in that fit is a stretch, so
            # the avatar's shape is what pays, and it showed: the sleeve came out
            # x1.4 longer and x1.2 thick, the glove a rake of spikes, the
            # shoulder plates fanned apart. Shape is not negotiable, so the only
            # transform a body gets now is ONE uniform factor, measured so the
            # model stands exactly as tall as the biped. The joints it does not
            # reach are the rig's business, not the mesh's.
            scale = fit
            body_grow = None
            # Which vertices are the ported avatar and the factor they were
            # scaled by, for a body whose parts were scaled separately.
            pose_avatar = None
            pose_avatar_fit = None
            if body:
                heights = [vertex.co.y for vertex in merged.data.vertices]
                authored = (max(heights) - min(heights)) if heights else 0.0
                if ported_materials is not None:
                    ported_slots = {index for index, slot in enumerate(merged.material_slots)
                                    if slot.material in ported_materials}
                    avatar = set()
                    for polygon in merged.data.polygons:
                        if polygon.material_index in ported_slots:
                            avatar.update(polygon.vertices)
                    placed = keep_shape_scale(merged, avatar, fit)
                    if placed is None:
                        # No body under the item. That is the normal shape of a
                        # 360sona export for a full suit: the avatar is WEARING
                        # the armour, so the armour is the body and the file
                        # carries only the head above it. The head was authored
                        # on the same body the item was, so the item is the body
                        # reference and the whole model takes the item's factor:
                        # one uniform scale, head and item together, exactly as
                        # the file drew them relative to each other.
                        # One factor for every part, so the shape cannot change.
                        # Which factor: the one that puts the avatar's own head
                        # joint on Halo's head bone. That is the most a uniform
                        # scale can do for the rig, and it does a lot - every
                        # other joint of this body lands within a few units of
                        # its bone, because the avatar's joints are consistent
                        # with Halo's measured from the floor. Scaling to the
                        # biped's height instead would leave the arms bound to
                        # the hips, and scaling joint by joint is what bent the
                        # avatar out of shape in the first place.
                        spans = []
                        for axis in range(3):
                            values = [vertex.co[axis]
                                      for vertex in merged.data.vertices]
                            spans.append((max(values) - min(values)) if values else 0.0)
                        tall = max(spans)
                        head_bone = armature.data.bones.get("bip01 head")
                        head_joint = NXE_JOINTS[19]
                        if head_bone is not None and abs(head_joint[2]) > 1e-6:
                            grow = ((armature.matrix_world @ head_bone.head_local).z
                                    / (head_joint[2] * HALO_UNITS_PER_METRE))
                        else:
                            grow = (fit * AUTHORED_BODY_HEIGHT / tall) if tall > 1e-6 else fit
                        body_grow = grow
                        # Where the item's own joints land once the model takes
                        # that factor, in Halo units, against the node each one
                        # rides - the answer to "are his feet on Chief's level"
                        # written into the file instead of argued about. The
                        # ankle is the item's own foot joint scaled up, and
                        # Halo's foot node is where the bone the boot follows
                        # actually is; a joint that lands below its node is a
                        # boot the animation bends about a point it does not
                        # reach. Measured on the marine: ankle 6.39 against
                        # 6.88, pelvis 40.38 against 39.44, head joint exact.
                        # Matching the model's HEIGHT to Chief's instead (v150)
                        # puts the same ankle at 4.96, the pelvis at 31.34 and
                        # the head joint 13.63 units under its node - a smaller
                        # suit on a full-size skeleton, which is why it is not
                        # the fix for a sink.
                        landed = []
                        for label, joint, node in (
                                ("pelvis", 0, "bip01 pelvis"),
                                ("hip", 2, "bip01 l thigh"),
                                ("knee", 6, "bip01 l calf"),
                                ("ankle", 11, "bip01 l foot"),
                                ("head", 19, "bip01 head")):
                            bone = armature.data.bones.get(node)
                            if bone is None:
                                continue
                            her = (NXE_JOINTS[joint][2] * grow
                                   * HALO_UNITS_PER_METRE)
                            his = (armature.matrix_world @ bone.head_local).z
                            landed.append("%s %.2f vs %.2f (%+.2f)"
                                          % (label, her, his, her - his))
                        log("%s: joints in Halo units, the item's own against "
                            "the node it rides: %s - each of these is a height "
                            "the game drives, so a joint apart from its node is "
                            "a limb bent about a point the mesh does not end at"
                            % (merged.name, ", ".join(landed)))
                        # The foot bone's own segment, because the pose passes
                        # judge a boot against it: Halo's node is the head, and
                        # a tail under the floor makes the segment a foot
                        # pointing down - the line that shows past his boot.
                        for side in ("l", "r"):
                            bone = armature.data.bones.get("bip01 %s foot" % side)
                            if bone is None:
                                continue
                            head = (armature.matrix_world @ bone.head_local).z
                            tail = (armature.matrix_world @ bone.tail_local).z
                            log("foot %s: the bone runs %.2f down to %.2f%s"
                                % (side, head, tail,
                                   ", and its tail is under the floor - a boot "
                                   "judged against this segment is judged "
                                   "against a foot pointing down, so only the "
                                   "head is Halo's node"
                                   if tail < 0.0 else ", both above the floor"))
                        for vertex in merged.data.vertices:
                            vertex.co = (vertex.co.x * grow, vertex.co.y * grow,
                                         vertex.co.z * grow)
                        merged.data.update()
                        log("%s: the .glb carries no body under this item - the "
                            "avatar is wearing the suit, so the armour IS the "
                            "body and only the head sits above it. The whole "
                            "model takes ONE uniform factor x%.3f, so its head "
                            "joint lands on Halo's head bone and it stands %.3f m "
                            "- the avatar's own proportions scaled, never bent"
                            % (merged.name, grow, tall * grow))
                    if placed is not None:
                        # Both parts were scaled here - the item by fit, the
                        # avatar by the factor that makes it exactly Halo's
                        # height - so the body is stood in Halo's pose from two
                        # joint tables, one per part. Leaving this path with
                        # body_grow unset is what skipped the pose for every
                        # item that carries its own avatar: the suit stayed in
                        # the avatar's T-pose while the bones hung arms-down, and
                        # in game that is arms out, elbows folded and the boots
                        # in the ground.
                        body_grow = fit
                        pose_avatar = avatar
                        pose_avatar_fit = placed["avatar_scale"]
                        # Each part's own height, not the model's: reporting the
                        # merged height as the item's is what made the log read
                        # "its 1.850 m" for a 1.509 m armour.
                        log("%s brought onto Halo's scale (up = %s): avatar "
                            "x%.3f, %.3f m to the biped's %.3f m; item x%.3f, "
                            "%.3f m to %.3f m (authored for a %.2f m body) - one "
                            "uniform factor each, so neither changes shape"
                            % (merged.name, "xyz"[placed["axis"]],
                               placed["avatar_scale"], placed["avatar_height"],
                               placed["biped_height"], placed["item_scale"],
                               placed["item_height"], placed["item_after"],
                               AUTHORED_BODY_HEIGHT))
                    else:
                        log("%s: no avatar under the item to measure, so it keeps "
                            "the size it was authored: %.3f m"
                            % (merged.name, authored))
                    scale = 1.0
                elif authored > 0:
                    # No avatar to be the reference, so the item is what has to
                    # reach the biped: it grows to the biped's height, keeping
                    # its own proportions on the way.
                    scale = fit * AUTHORED_BODY_HEIGHT / authored
                    log("%s kept as authored: %.3f m of its own on to %.3f m of "
                        "biped, x%.3f" % (merged.name, authored,
                                          fit * AUTHORED_BODY_HEIGHT,
                                          scale / fit))
            if ported and ported.get("costume") and ported.get("body_material"):
                cut = cut_body(merged, ported["body_material"],
                               ported_head_material)
                log("port: the costume replaces the body itself, so the avatar's "
                    "own body is cut away (%d faces) - the armour is the body "
                    "from here, and the head, face, the neck under the chin and "
                    "the accessories stay" % cut)
            # Which point of the avatar's own export each point of the suit is.
            # Read here, where the mesh is settled (the costume's own body is
            # cut away) and still in the metres its file authored - the same
            # ones the export's rest points are in. Welding has already merged
            # the 639 points the item ships twice, so the map is by place and
            # not by index; a point not on the export within 0.1 mm keeps the
            # build's own placement rather than being snapped to a guess.
            if reference_pose:
                mapped, missed = the_avatar_holds_the_plates(
                    merged, reference_pose, item_box, item_points,
                    scale=body_grow, when="before the pose")
                if mapped:
                    log("%s: %d of the item's %d point(s) stand on the avatar's "
                        "own export point%s"
                        % (merged.name, mapped, item_points,
                           "" if not missed else
                           "; the %d the export does not hold keep the build's "
                           "own place" % missed))
                else:
                    log("%s: no point of the suit could be laid on the reference "
                        "export, so the pose stays the build's" % merged.name)
            authored = [tuple(vertex.co) for vertex in merged.data.vertices]
            authored_edges = set((min(edge.vertices[0], edge.vertices[1]),
                                  max(edge.vertices[0], edge.vertices[1]))
                                 for edge in merged.data.edges)
            to_halo_space(merged, scale, keep_position=prop, anchor=anchor)
            # A whole body is authored in the avatar's T-pose, and Halo's
            # skeleton is not: its arms hang and its legs stand under the hips.
            # tool.exe bakes every vertex into the frame of the node it rides
            # from the .jms's own node block, so a mesh left in one pose while
            # its nodes hold another is compiled as that mismatch - in game the
            # arms stay out, the boots drop under the origin and the character
            # stands in the ground, which is what the screenshots showed. Halo's
            # block cannot move: it is the one
            # characters\cyborg\cyborg.model_animations drives. So the body is
            # stood in Halo's pose before it is skinned, by its own weights
            # (stand_in_halo_pose): neighbours travel together, no plate leaves
            # the plate it lies against, and the head's own turn is nothing. The
            # cost of a bind HEK accepts is the band across each joint, which
            # bends the way the game would bend it; --t-pose keeps the old
            # behaviour for anyone who wants the raw item.
            stood = None
            progress(stage + 0.09 * 0.92,
                     "item %d of %d: skinning %s to Halo's %d bones - the "
                     "slow part, thirteen poses"
                     % (number, len(items), merged.name, len(armature.data.bones)))
            record["binding"] = skin(merged, armature, rigid=prop)
            # The body is fitted to the bones joint by joint, as one surface,
            # the way v74 did it. Turning it plate by plate into Halo's rest pose
            # was the mistake that broke the arms: a plate is rigid, so the
            # moment it turns it leaves the plate it used to lie against, and the
            # arm reads as disconnected with holes over the shoulder and elbow.
            # Fitting moves the whole surface, so neighbouring plates travel
            # together and nothing is left standing on its own.
            progress(stage + 0.88 * 0.92,
                     "item %d of %d: %s skinned"
                     % (number, len(items), merged.name))
            record["rig"] = rig_audit(merged, armature)
            # Only a prop rides one bone. Reading the binding line instead
            # takes any garment whose top-weighted bone happens to be an arm -
            # a tee's shoulders are on the upper arms - and puts the whole
            # shirt on the first-person hand, rigid, as if it were a ring.
            bone_name = hand_item(prop, record.get("binding") or "")
            if armature_fp:
                arms_item, arms_rig = arms_for(merged, armature, armature_fp,
                                               bone_name, record)
            # A whole body is fitted to the bones after its arms are cut, so the
            # first-person set keeps the geometry it was measured on: it is the
            # set that was tuned to Halo's fingers, and a re-fitted sleeve would
            # move every glove away from them.
            if arms_item is None and armature_fp:
                # Nothing on an arm bone (a hat, a badge). The second set still
                # exists so every item has the pair tool.exe users expect, and
                # it says why it is empty rather than looking like a bad run.
                empty = bpy.data.meshes.new("%s arms" % merged.name)
                arms_item = bpy.data.objects.new("%s arms" % merged.name, empty)
                bpy.context.scene.collection.objects.link(arms_item)
                arms_item.parent = armature_fp
                arms_rig = armature_fp
                if not (record.get("arms_binding") or "").startswith("failed"):
                    record["arms_binding"] = "none - this item has no arm geometry"
                    log("%s has no arm geometry: the fp arms set holds the rig only"
                        % merged.name)
                else:
                    log("%s: the fp arms set holds the rig only, because the cut "
                        "failed" % merged.name)
            # The one thing the conversion may not do is change the shape. A
            # uniform resize puts the item on the biped's scale; anything else -
            # turning the arms down, stretching a limb onto a longer bone - moves
            # vertices against each other, and that is what a model looks wrong
            # from. So the mesh is only ever scaled and placed: the shape check
            # below measures every edge against the one it had when it was
            # imported, and reports it.
            # Weights first, geometry after. The plates over the shoulder joint
            # are on the clavicle, which barely turns, so the arm swings out of
            # its own sleeve and the pad is left standing where the T-pose put
            # it - the shoulder reads as missing. Handing those plates to the
            # upper arm moves no vertex; it only says which bone carries them
            # when the game poses it. It has to happen BEFORE the body is stood
            # in Halo's pose, because that pass moves the mesh by its weights: a
            # pad still on the clavicle stays out at the shoulder while the arm
            # comes down, and re-hanging it afterwards would leave it swinging
            # from the T-pose place in game instead of lying on the arm.
            standing = bool(body and body_grow and options.get("stand"))
            held = 0
            shoulders = 0
            if not standing:
                # Only for a body left in the pose it was authored: there the
                # arm swings out from under the pad in game, so the pad has to
                # follow the arm instead. A stood body has no swing to make up
                # for - the sleeve is already on the arm - and moving a pad
                # built for a horizontal arm onto it stands the pad on edge as
                # a spike with the shoulder bare behind it.
                held = hold_the_arms(merged, armature)
                if held:
                    log("%s: %d plate(s) out along the arm were riding the "
                        "clavicle and now ride the arm bone"
                        % (merged.name, held))
                shoulders = hold_the_shoulders(merged, armature)
                if shoulders:
                    log("%s: %d plate(s) on a shoulder joint were riding the "
                        "torso or a leg and now ride the upper arm of their side"
                        % (merged.name, shoulders))
            if standing:
                # The authored shape in the space it will be posed in, so the
                # pose can be run again at the end on the weights that ship.
                before_pose = [tuple(vertex.co) for vertex in merged.data.vertices]
                stood = stand_in_halo_pose(
                    merged, armature, body_grow, limbs=options.get("limbs", False),
                    avatar=pose_avatar, avatar_fit=pose_avatar_fit)
                if stood:
                    own_legs = stood.get("legs") or None
                    record["stand"] = stood["lines"][0]
                    log("%s stood in Halo's pose: worst edge x%.2f over the "
                        "whole body" % (merged.name, stood["worst"]))
                    # The weights were measured while the arms were still out,
                    # and from there the whole sleeve is nearest the upper arm:
                    # the forearm and the hand carried no vertex at all, so the
                    # glove was moved by the shoulder bone and the game's hand
                    # node - the one a weapon is placed from - moved nothing.
                    # The bones run through the limbs now, so the skin is
                    # measured again on the body as it stands.
                    rebound = rebind(merged, armature, rigid=prop,
                                     joints=stood.get("joints"))
                    arms_leave_the_body_alone(merged, armature,
                                              "on the stood body",
                                              legs_only=own_legs)
                    sleeve_gap(merged, "after the re-bind on the stood body")
                    if rebound:
                        record["binding"] = rebound
                        log("%s: re-skinned on the stood body - %s"
                            % (merged.name, rebound))
            sleeve_gap(merged, "before the plate holds")
            plates = hold_the_plates(merged, armature)
            if plates:
                log("%s: %d point(s) away from a joint where they blend two "
                    "bones were given the one bone they ride - a plate does not "
                    "bend, only the fabric in the band across a joint does"
                    % (merged.name, plates))
            sleeve_gap(merged, "after the plate holds")
            # The holds above leave a cliff where a re-hung plate meets the
            # surface that stayed behind, and the search that shaped these
            # weights ran before they existed. Re-run it on the weights as they
            # now stand, so the cliff is drawn apart as a gradient instead of at
            # one edge: weights only, no vertex moves.
            outliers = settle_outliers(merged, armature)
            if outliers:
                log("%s: %d stray point(s) rode a bone none of their neighbours "
                    "ride and were given theirs - ten of them were enough to "
                    "open the side of the chest" % (merged.name, outliers))
            sleeve_gap(merged, "after the strays")
            if held or shoulders or plates or outliers:
                legs_ride_the_legs(merged, armature, "before the seam repair")
                repaired = repair_tears(merged, armature)
                if repaired:
                    log("%s: repaired the seam the re-hung plates left - %d "
                        "round(s) of the game's own poses, weights only"
                        % (merged.name, repaired))
                legs_ride_the_legs(merged, armature, "after the seam repair")
                taken = arms_leave_the_body_alone(merged, armature,
                                                 "after the seam repair",
                                                 legs_only=own_legs)
                if taken:
                    legs_ride_the_legs(merged, armature,
                                       "after the leg ownership pass")
            sleeve_gap(merged, "after the seam repair")
            # The per-vertex own-joint map and the export's point map are
            # scaffolding for the passes above, not part of the model.
            if "nearest_joint" in merged:
                del merged["nearest_joint"]
            # Every plate, bracer and glove the weighting hung on a bone it does
            # not reach is turned about a joint somewhere else, and that is what
            # a fin off the shoulder and a sleeve drawn as stretched bands are
            # made of. Move them onto the bone they are actually on - a whole
            # shell at a time, so a plate keeps the one bone that holds its
            # shape - until none is left. The audit below reports what remains,
            # so this cannot pass by looking fixed.
            #
            # hold_the_reach is OFF. It moved whole plates onto the bone whose
            # segment fitted them, which looked right in the numbers - 216
            # points moved, the forearm's load up from 46 to 300 - and in game
            # the armour came apart: plates stood off the shoulder and the hip
            # as black shards. The segment it judges a plate by is the bone's
            # head to its TAIL, and this rig's foot bone's tail is 8.75 units
            # under the floor, so the segments the pass trusts are not Halo's
            # nodes. Nothing is moved until those segments are measured against
            # Halo's own before and after.
            # The last thing the weights get, and the reason the shape is safe:
            # one node per vertex, weight 1.0. A rig with two nodes on a vertex
            # is a rig the engine blends, and a blend of two rotations is a
            # crush at the elbow and a twist in every animation that moves the
            # limb. With one node each there is nothing to blend, so no pose
            # Halo plays can bend this mesh - it only moves it.
            if body:
                single = single_bone_weights(merged, armature)
                if single:
                    record["rig"] = (rig_audit(merged, armature) + " - " + single)
                    log("%s: plates ride one node - %s" % (merged.name, single))
                # The item's own weights have the last word, so nothing above or
                # below can hand the belt, the pouches or the trousers to a hand
                # and draw them up as blades when the arm swings.
                if own_weights and standing:
                    drawn = the_suit_rides_the_bones_it_was_drawn_on(
                        merged, authored, own_weights,
                        "before the final stand", scale=body_grow)
                    if drawn:
                        record["rig"] = ("%d point(s) ride the bones the item "
                                         "was drawn on, at the weights it was "
                                         "drawn with" % drawn)
                        # The pads are the one thing the item's own weights
                        # leave half on the collar and half on the arm: the arm
                        # carries them while the body is stood, and the skin
                        # pass at the end puts them on the chest bone, where
                        # they ship.
                        pads = pads_are_carried_by_the_arm(merged, before_pose,
                                                 stood.get("joints") or {},
                                                 "after the item's own weights")
            if standing and stood:
                # The pose was baked before any of the repairs above, so a point
                # a later pass moved to another bone had already been turned by
                # the old one. Measured on the shipped build: edges between
                # vertices riding the SAME bone stretched x6.49 (upper arm),
                # x2.79 (glove - the crushed wrist) and x4.40 (chest), which no
                # animation can explain; and the thigh pouches, moved after the
                # bake, stood out sideways from the trousers. So the authored
                # shape is stood in Halo's pose once more, on the weights as they
                # now ship, and every point is turned by the bone it rides.
                for vertex, point in zip(merged.data.vertices, before_pose):
                    vertex.co = point
                merged.data.update()
                again = stand_in_halo_pose(
                    merged, armature, body_grow,
                    limbs=options.get("limbs", False),
                    avatar=pose_avatar, avatar_fit=pose_avatar_fit,
                    reskin=False)
                sleeve_gap(merged, "after the final stand")
                if again:
                    record["stand"] = again["lines"][0]
                    log("%s stood again on the weights that ship: worst edge "
                        "x%.2f over the whole body" % (merged.name,
                                                       again["worst"]))
                # The avatar's own arms-down export is the pose the suit ships
                # in: every point it holds is put where the artist's own
                # skinning draws it, scaled so its head joint lands on Halo's
                # head node - the one landmark the two skeletons share. The
                # shape audit below is then measured against that reference
                # instead of against the T-pose the file was drawn in.
                if reference_pose and again:
                    held = reference_pose["joints"].get("Head")
                    head_bone = armature.data.bones.get("bip01 head")
                    scale = None
                    # Units per metre: Halo's head node height over the
                    # export's own head joint in metres, so the one landmark
                    # the two skeletons share lands exactly.
                    if held and head_bone is not None and abs(held[1]) > 1e-9:
                        scale = ((armature.matrix_world @ head_bone.head_local).z
                                 / held[1])
                    placed, lift, aims = (0, 0.0, None)
                    if scale:
                        placed, lift, aims = the_plates_stand_where_the_avatar_holds_them(
                            merged, reference_pose, scale,
                            body_grow * HALO_UNITS_PER_METRE,
                            "after the final stand", rest=authored,
                            rest_scale=body_grow, armature=armature)
                    if not placed:
                        log("%s: the export's point map holds %d point(s) against "
                            "the mesh's %d, so the pose the build stood is kept"
                            % (merged.name, len(merged.get("avatar_pose") or ()),
                               len(merged.data.vertices)))
                    if placed:
                        # The node block is left exactly as Halo's biped skeleton
                        # wrote it (the stock 19 nodes). Halo CE takes every
                        # node's translation from the animation that plays - it
                        # fills the nodes the clip does not key from the clip's
                        # own default data, which is the stock skeleton - and
                        # then multiplies by the inverse of the model's node
                        # block. A model whose arm nodes stand anywhere else is
                        # therefore pulled back onto the stock joints at every
                        # frame: since v290 this pass moved the shoulder, elbow
                        # and hand spots 5.57, 4.64 and 1.50 units to the
                        # avatar's own joints, which put the arms out of their
                        # sockets in game. The plates still stand where the
                        # avatar holds them; only the skeleton stays Halo's.
                        merged["avatar_pose_placed"] = True
                        record["pose"] = (
                            "%d point(s) stand where the avatar's own arms-down "
                            "export draws them, x%.3f"
                            % (placed, scale / HALO_UNITS_PER_METRE))
                        entry = reference_pose["meshes"][
                            merged.get("avatar_pose_mesh") or 0]
                        places = the_avatar_pose_map(merged) or []
                        aims = aims or entry["posed"]
                        target = []
                        for vertex, index in zip(merged.data.vertices, places):
                            if index < 0:
                                target.append(tuple(vertex.co))
                            else:
                                here = aims[index]
                                target.append((here[2] * scale, here[0] * scale,
                                               here[1] * scale + lift))
                        authored = target
                        authored_edges = None
                        log("%s: %d point(s) stand on the avatar's own arms-down "
                            "pose, scaled x%.3f, soles on the floor"
                            % (merged.name, placed,
                               scale / HALO_UNITS_PER_METRE))
            # The game turns each arm about Halo's stock shoulder joint, which
            # stands above and outboard of the shoulder the arms-down reference
            # was drawn on: the sleeve's mouth ring is slid up the bone toward
            # the joint here (5.1 units up and 1.2 outboard, nothing else), before
            # the shape audit and the arm's own skinning are measured on the pose
            # that ships. The shoulder pads stay at the item's arms-down place.
            hung = the_arm_hangs_on_halo_joints(
                merged, armature,
                authored=authored if len(authored) == len(merged.data.vertices) else None)
            if hung:
                record["hang"] = ("%d shoulder point(s) slid %.1f units up Halo's "
                                  "upper-arm bone" % (hung, ARM_HANG_LIFT))
                log("%s: %d point(s) of the sleeve's mouth slide %.1f units up "
                    "Halo's upper-arm bone and %.1f outboard onto the shoulder "
                    "corner; the shoulder pads stay at the item's arms-down place "
                    "on the arm"
                    % (merged.name, hung, ARM_HANG_LIFT, ARM_HANG_YOKE_OUT))
            if body:
                folded = the_suit_folds_at_halo_joints(merged, armature)
                if folded:
                    record["cloth"] = folded
                    log("%s: %s" % (merged.name, folded))
            if standing and stood and not merged.get("avatar_pose_placed"):
                rolled = the_pads_face_outward(merged, armature)
                for bone_name, degrees in rolled or ():
                    log("%s: the pad on %s is rolled %.0f degrees about its own "
                        "middle so its face looks out of the arm, and is left at "
                        "the height the item drew it" % (merged.name, bone_name,
                                                         degrees))
            # What the binding ended up as, in the one number that shows a flung
            # plate: a vertex behind its own bone's head is turned about a joint
            # it is nowhere near.
            reach_joints = (stood or {}).get("joints") if standing else None
            reach = audit_reach(merged, armature, reach_joints)
            if reach:
                record["reach"] = reach
            shape = shape_audit(merged, authored, authored_edges=authored_edges)
            if shape:
                record["shape"] = shape["line"]
                log("%s: %s" % (merged.name, shape["line"]))
                for stretched in shape.get("edges") or ():
                    log("%s:   worst edge %s" % (merged.name, stretched))
            merged_materials = 0
            if merged_materials:
                log("%s: %d material(s) with almost no faces folded into the "
                    "armour's own, so the model asks the game for two shaders "
                    "instead of three" % (merged.name, merged_materials))
            renamed = name_materials_by_bitmap(merged, item_stem(record))
            if renamed:
                log("%s: %d material(s) named after the bitmap they draw with, "
                    "because the .jms name is the shader tag name"
                    % (merged.name, renamed))
            if arms_item is not None and arms_item.data.polygons:
                name_materials_by_bitmap(arms_item, item_stem(record))
            used_slots = sorted({polygon.material_index
                                 for polygon in merged.data.polygons})
            record["materials"] = [merged.material_slots[index].material.name
                                   for index in used_slots
                                   if merged.material_slots[index].material]
            stem_now = item_stem(record)
            # The bitmap named beside a shader is the one its material really
            # draws with, read from the material's own image node. The old
            # table named the ported body's skin for EVERY material that was
            # not the face - measured on v339, `shaders to make.txt` told the
            # user to point the suit's shader at `UNSC Marine Armor body`,
            # which is the 360sona skin. The armour then drew tiled skin over
            # the item's own UVs, which reads as both a wrong shader and wrong
            # UVs. The item's base map, its decal blend, the ported body sheet
            # and the face sheet each keep their own name here.
            record["material_maps"] = {}
            for index in used_slots:
                material = (merged.material_slots[index].material
                            if index < len(merged.material_slots) else None)
                if material is None:
                    continue
                sheet = None
                tree = getattr(material, "node_tree", None)
                if tree is not None:
                    for node in tree.nodes:
                        if node.type == "TEX_IMAGE" and node.image is not None:
                            sheet = (node.image.filepath or node.image.name)
                            break
                if sheet:
                    bitmap = os.path.splitext(os.path.basename(sheet))[0]
                    record["material_maps"][material.name] = bitmap + ".tif"
                elif "face" in material.name.lower():
                    record["material_maps"][material.name] = (
                        "%s face.tif" % stem_now)
                else:
                    record["material_maps"][material.name] = (
                        "%s base map.tif" % stem_now)
            turned = face_the_world(merged)
            if turned:
                record["faces"] = ("%d face(s) in shells the item wound inside "
                                   "out were turned over - Halo draws one side "
                                   "only, so those were invisible faces" % turned)
                log("%s: %d face(s) turned the right way round - a shell the item "
                    "shipped inside out draws as nothing in game"
                    % (merged.name, turned))
            drop_floaters(merged)
            # The sleeve is a plate strapped to the arm and the chest is a plate
            # that does not move with it, so no edge is left spanning both: they
            # are separated along the ring where their weights meet, and each
            # side is then closed from inside the shoulder. Last, so every audit
            # above measured the mesh as the item drew it - a split duplicates
            # vertices where they stand and a plug only adds points.
            # The sleeve is its own piece, so nothing is cut and nothing is
            # plugged. It is skinned along its own arm's chain from position, and
            # held 0.06 clear of the chest so the tag compiler cannot weld the two
            # pieces back together.
            skinned = the_arm_is_skinned_along_its_chain(
                merged, armature, when="before the final stand")
            if skinned:
                record["arm"] = "%d arm point(s) skinned from position" % skinned
        # The export's point map is scaffolding for the pose pass, not part of
        # the model; it goes now that nothing below reads it again.
        for leftover in ("avatar_pose", "avatar_pose_mesh"):
            if leftover in merged:
                del merged[leftover]
        rigged.append((record, merged, nxe, arms_item, arms_rig))

    for _, merged, _nxe, _arms, _rig in rigged:
        merged.select_set(False)

    out = options["out"]
    # The rigs go where the program that opens them looks, not beside the
    # .obj: a Blender user opens blender\ and finds the .blend already on the
    # item. The .jms is Halo's own model source, so it goes with the bitmaps
    # tool.exe compiles.
    blend_dir = os.path.join(out, BLENDER_DIR)
    hek_data = os.path.join(out, HEK_DIR, "pc", "data")
    os.makedirs(blend_dir, exist_ok=True)
    os.makedirs(hek_data, exist_ok=True)
    stems = []
    for record, merged, nxe, arms_item, arms_rig in rigged:
        # The one name extraction gave the item - its title, or extractedN when
        # nothing titles it - so this pass writes into the same data\<item>\
        # that holds the bitmaps. The .obj's own name is the fallback for a
        # catalogue written by a build that did not record it.
        stem = item_stem(record)
        stems.append(stem)
        # The item's own paint, before organise() sorts the output: the base
        # map and its decal blend, the masks and any authored detail/shine.
        # These are the item's pictures, never the arms-down export's.
        ship_item_pictures(record, options["items"], out, stem)
                # data\<item>\ is what tool.exe takes as its source directory, and it
        # looks inside models\ for the .jms and animations\ for animation data.
        # hek_folders() makes that tree for both orders, arms folder and all,
        # so the two cannot drift apart.
        folders = hek_folders(out, stem)
        # The ported body's textures go beside each build's other maps, in both
        # channel orders. One copy per order is enough for both models: the
        # arms' .jms carries the same material names, so Tool finds the same
        # shader and bitmap tags for them, and fp\ holds no maps of its own.
        for texture, pixels, width, height in port_textures.get(stem, []):
            name = "%s %s.tif" % (stem, texture)
            # The item's own key for a picture ("body") is not the name of the
            # shader that draws it ("base map"), so each map is written under the
            # name of every material that uses it as well. The three names the
            # model asks for and the three files beside it then match exactly.
            extra = ["%s %s.tif" % (stem, suffix) for suffix in
                     ("base map", "body", "face")
                     if any(slot.material and slot.material.use_nodes
                            and any(node.type == "TEX_IMAGE" and node.image
                                    and node.image.name.startswith("%s %s." % (stem, texture))
                                    for node in slot.material.node_tree.nodes)
                            and slot.material.name.lower()
                            == ("%s %s" % (stem, suffix)).lower()
                            for slot in merged.material_slots)]
            # tool.exe takes a power of two a side and the export is not built
            # to that rule - a 360sona face is 765x930 - so the HEK copy is
            # resampled up to one. UVs are normalised, so the face stays on the
            # face. The .blend keeps the sheet at its own size.
            wide, tall = glb_model.bitmap_side(width), glb_model.bitmap_side(height)
            hek_pixels, hek_width, hek_height = glb_model.stretch_bitmap(
                pixels, width, height, wide, tall)
            if (hek_width, hek_height) != (width, height):
                log("port: %s is %dx%d, which tool.exe cannot compile, so the "
                    "HEK copy is written %dx%d" % (texture, width, height,
                                                   hek_width, hek_height))
            for tree in folders.values():
                for write_name in [name] + extra:
                    with open(os.path.join(tree["bitmaps"], write_name), "wb") as handle:
                        handle.write(tiff_bytes(hek_pixels, hek_width, hek_height))
            log("wrote %s for both channel orders" % name)
        models_dir = folders["pc"]["models"]
        item_dir = folders["pc"]["item"]
        source_dir = folders["pc"]["source"]
        collision_dir = folders["pc"]["collision"]
        fp_models = folders["pc"]["fp_models"]
        fp_source = folders["pc"]["fp_source"]
        # A source\ folder is the file the model came from - the .blend and the
        # .fbx - and nothing else. This build folder is reused between runs, so
        # a .jms an earlier version parked here would stay for ever and read as
        # though this build had written it.
        for legacy_dir in (source_dir, fp_source):
            for stale in sorted(os.listdir(legacy_dir)):
                if stale.lower().endswith(".jms"):
                    os.remove(os.path.join(legacy_dir, stale))
                    log("source: removed %s, left in source\\ by an earlier "
                        "build - source\\ holds the .blend and .fbx, and a .jms "
                        "there is a second copy that is never compiled"
                        % stale)
        # models\ holds the one .jms and nothing else. This build folder is
        # reused between runs, and an earlier version copied the .blend in here
        # beside it: that copy is removed, so the folder is this build's model
        # and not a mix of one model and an old scene.
        for models_dir_now in (models_dir, fp_models):
            for stale in sorted(os.listdir(models_dir_now)):
                if stale.lower().endswith(".blend"):
                    os.remove(os.path.join(models_dir_now, stale))
                    log("models: removed %s, left in models\\ by an earlier "
                        "build - models\\ holds the .jms and nothing else, and "
                        "the .blend lives in source\\" % stale)
        # Halo rig: the item on the biped, arms loaded, as a .blend that opens
        # straight onto it so it can simply be exported from there. The .jms is
        # Halo's own text model, and the .fbx is the same thing for anything
        # that cannot read a .blend.
        if armature:
            carried, grown = close_the_thigh_opening(merged)
            if carried:
                log("%s: carried the thigh's own rim across the opening seen "
                    "through the leg - %d rim edge(s) extruded into the gap, "
                    "%d point(s) added behind the upper plate; whether that "
                    "closes it is measured by tools/test_legs.py --fine, which "
                    "the release gate runs" % (merged.name, carried, grown))
            join_the_right_thigh_seam(merged)
            drop_loose_points(merged, "before the export")
            # The three atlas passes (chest panel, four buttons, back waist) work
            # in the export atlas's 1024x1024 layout, which the container's own
            # 256x128 sheet does not have. The container sheet instead gets its
            # sternum panel stood upright and centred on its own shield patch
            # (v375): the 8 shield faces read the grey window with a flat dark
            # bottom line at z 51.0, and the 5 fan faces read the bezel's round
            # bottom rivet column (v377).
            if record.get("atlas_from_export"):
                the_chest_panel_reads_as_the_reference(merged)
                the_chest_buttons_read_as_buttons(merged)
                the_back_waist_reads_as_the_suit(merged)
            else:
                log("%s: chest buttons and back waist keep the container's own "
                    "UVs - those passes are for the export atlas, and this item "
                    "ships the container sheet" % merged.name)
                the_sternum_panel_reads_as_the_reference(merged)
            the_neck_reads_as_the_reference(merged, reference_pose)
            # A backpack-weapons mod stows the second weapon from the biped's
            # own spine1 node at an offset tuned on Master Chief's flat back.
            # The model keeps its own shape - the back plate and the helmet
            # are not squished any more (v378, v381) - and the whole model is
            # set forward instead, one rigid shift, so the back clears the
            # weapon. Weights, UVs and the collision boxes below are built
            # from the points as they stand.
            the_model_sits_forward_for_a_stowed_weapon(merged, armature)
            if options["jms"]:
                # Straight into models\, which is the one folder tool.exe
                # compiles: that is the tag. A copy parked in source\ as well
                # was a second file with the same bytes that nothing read,
                # and it made source\ look like a build folder instead of the
                # folder of files the model came from.
                record["jms_errors"] = export_jms(
                    merged, armature, os.path.join(models_dir, jms_name(stem)))
                # A biped's collision model is not the costume's: tool.exe
                # `collision-geometry` reads one file, data\<item>\physics\
                # <item>.JMS, and the gbxmodel it compiles points at the tag.
                # Only that one is written. No physics model is written at all:
                # the biped this suit is worn on - Master Chief's own - links no
                # physics tag, so a physics.jms would be a file nothing reads,
                # and every build that stood him right in game had none.
                material = (merged.material_slots[0].material.name
                            if merged.material_slots
                            and merged.material_slots[0].material
                            else "material")
                try:
                    boxes = export_collision_jms(
                        merged, armature,
                        os.path.join(collision_dir,
                                     "%s collision.jms" % stem),
                        material)
                    record["collision"] = len(boxes)
                    record["ground"] = ground_audit(
                        merged, armature, boxes, _jms_header(armature)[1])
                except Exception as problem:  # noqa: BLE001 - a biped can still render
                    record["collision_errors"] = ("%s: %s"
                                                  % (type(problem).__name__, problem))
                    log("collision: could not be written - %s: %s"
                        % (type(problem).__name__, problem))
            # The file is named for the game it is for, not for the program that
            # wrote it: "- halo" is the answer to "which of these do I open?"
            # when the folder also holds the NXE and unrigged copies.
            record["halo_file"] = "%s - halo.blend" % stem
            export_rigged(os.path.join(blend_dir, record["halo_file"]),
                          merged, armature, "blend",
                          halo_note(stem, merged, armature, False))
            export_rigged(os.path.join(blend_dir, "%s - halo.fbx" % stem),
                          merged, armature, "fbx")
            share_files(blend_dir, source_dir,
                        ("%s - halo.blend" % stem, "%s - halo.fbx" % stem))
        # First-person arms: Halo's in-game hands are a separate model, so every
        # item gets its own second set on that rig - the fingers exist nowhere
        # else, and the player sees these arms and not the body's.
        if arms_item is not None:
            # The second set is written separately, so a problem in it - a mesh
            # Blender will not export, a failed cut - cannot cost the item its
            # Halo body, its .jms or the rest of the run.
            if arms_rig is None:
                arms_rig = armature_fp
            try:
                if options["jms"] and arms_item.data.vertices:
                    # fp\\models, not fp\\source: the compile script builds the
                    # first-person hands only when fp\\models holds a .jms, and
                    # tool.exe reads models\\ only. When the body's .jms moved
                    # into models\\ (v231), the arms' .jms stayed in fp\\source
                    # and the hands were never compiled again.
                    record["jms_arms_errors"] = export_jms(
                        arms_item, arms_rig,
                        os.path.join(fp_models, jms_name(stem, " - fp arms")),
                        arms=True)
                record["arms_file"] = "%s - halo fp arms.blend" % stem
                # The arms are carried onto Halo's own first-person rig, so
                # that rig is the one in the file - the game's animations drive
                # it as they are, with nothing to retarget first.
                export_rigged(os.path.join(blend_dir, record["arms_file"]),
                              arms_item, arms_rig, "blend",
                              halo_note(stem, arms_item, arms_rig, True))
                export_rigged(os.path.join(blend_dir, "%s - halo fp arms.fbx" % stem),
                              arms_item, arms_rig, "fbx")
                share_files(blend_dir, fp_source, (" - halo fp arms.blend",
                                                  " - halo fp arms.fbx"))
                log("wrote %s on the first-person arms" % stem)
            except Exception as problem:  # noqa: BLE001 - see above
                record.pop("arms_file", None)
                record["arms_binding"] = ("failed to write - %s: %s"
                                          % (type(problem).__name__, problem))
                log("the first-person arms files for %s failed (%s: %s); "
                    "the halo set is written anyway"
                    % (stem, type(problem).__name__, problem))
        # NXE rig: bound to the skeleton the package itself ships against.
        for kind in ("fbx", "glb", "blend"):
            export_rigged(os.path.join(blend_dir, "%s - NXE.%s" % (stem, kind)),
                          nxe, nxe_rig, kind)
        # Unrigged: the model as it stands, with no skeleton in the file.
        for kind in ("blend", "fbx"):
            export_objects(os.path.join(blend_dir, "%s - unrigged.%s" % (stem, kind)),
                           [merged], kind)

    # The extractor already wrote what the container held; add the rigging
    # section under it rather than replacing it.
    report_path = os.path.join(out, "report.txt")
    earlier = ""
    if os.path.exists(report_path):
        with open(report_path, encoding="utf-8") as handle:
            earlier = handle.read().rstrip("\n") + "\n\n"
    with open(report_path, "w", encoding="utf-8") as handle:
        handle.write(earlier + report_text(options,
                                           [row[0] for row in rigged],
                                           stems, armature, nxe_rig))
    log("wrote report.txt")

    copied = mirror_fbx(out, blend_dir, stems)
    if copied:
        log("copied %d .fbx into max" % copied)

    copied = mirror_jms(out, stems)
    if copied:
        log("copied %d .jms into the xbox folder" % copied)

    built = hek_builds(out, stems)
    # The step after the data is the kit: tool.exe has to compile the .jms and
    # the .tif files into tags. The script that does it is carried in this
    # payload and written beside the builds, so it is never something to go and
    # find. It is text in hek_scripts.py, not a second .bat in the payload: a
    # one-click program should hand a player one .bat, the one that extracts.
    data = hek_scripts.BUILD_HEK.encode("utf-8")
    if built:
        for stem in sorted(set(stems)):
            # Named after the item, because the item is what the player is
            # compiling: "Compile UNSC Marine Armor Avatar.bat" beside the
            # builds. The script is the same wherever it goes - it reads data\
            # - so the only thing that carries the item is its name.
            name = "Compile %s Avatar.bat" % stem
            target = os.path.join(out, name)
            if not os.path.exists(target) or open(target, "rb").read() != data:
                with open(target, "wb") as handle:
                    handle.write(data)
                log("wrote %s beside the builds: run it to compile the .jms "
                    "and .tif files into tags with tool.exe" % name)
        # The answer to "the shaders exist, why is the face still white?". It
        # reads this computer's own tags - what answers each material name, what
        # base map each one holds, and whether the model tag or the .map was
        # built before them - and nothing else can know that.
        scripts = [("Check the shaders.bat",
                    hek_scripts.CHECK_SHADERS.encode("utf-8"))]
        beside = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "check_shaders.py")
        if os.path.exists(beside):
            scripts.append(("check_shaders.py", open(beside, "rb").read()))
        for name, data in scripts:
            target = os.path.join(out, name)
            if not os.path.exists(target) or open(target, "rb").read() != data:
                with open(target, "wb") as handle:
                    handle.write(data)
                log("wrote %s beside the builds: it says which shader tag a "
                    "white surface is missing" % name)
    if built:
        log("wrote %d HEK build(s), one per channel order" % len(built))

    shipped = ship_source_rigs(out, options, armature)
    if shipped:
        log("kept the source rigs for repair: %s" % ", ".join(shipped))

    # card_art.png used to be a copy of the item's own picture under a second
    # name - the same bytes twice in the folder, and the icon already says which
    # item it is. Nothing read it back, so it is not written at all.

    # Sorted again, because the extractor sorted the folder before this pass ran.
    # Everything the rigging pass writes - the avatar's own face and body sheets
    # and their .tif twins, the .jms, the .blend and its .fbx - was written after
    # that one pass, so it stayed in the item's own folder: a Max user opened
    # their folder and found a model with no textures beside it, and a Blender
    # user the same, while the two sheets sat at the top looking like leftovers.
    organise(out, stems)
    log("sorted every file into the folder of the program that opens it")

    # What the compile script checks before it lets tool.exe build a model.
    # A material with no shader tag is not an error to tool.exe: it asks which
    # type to make, writes an EMPTY tag under that name and bakes the reference
    # into the .gbxmodel, and an empty shader has no base map - so that surface
    # draws white in game and compiling the model again cannot undo it. Written
    # after organise(), because the sorter does not know this file and would
    # carry it away from the script that reads it.
    wanted = []
    for row in rigged:
        record = row[0]
        stem_now = item_stem(record)
        for material in record.get("materials") or []:
            sheet = record.get("material_maps", {}).get(
                material, "%s base map.tif" % stem_now)
            bitmap = os.path.splitext(os.path.basename(sheet))[0]
            wanted.append("%s|%s|%s\\bitmaps\\%s"
                          % (stem_now, material, stem_now, bitmap))
    if wanted:
        with open(os.path.join(out, "shaders to make.txt"),
                  "w", encoding="utf-8", newline="\r\n") as handle:
            for line in wanted:
                handle.write(line + "\n")
        log("wrote \"shaders to make.txt\": %d shader tag(s), checked by the "
            "compile script before tool.exe builds a model" % len(wanted))
    return 0


if __name__ == "__main__":
    # Blender reports a failed script only when the script raises: with
    # --python-exit-code a raised exception becomes Blender's own exit code,
    # while sys.exit() is swallowed and the pass still looks successful.
    status = main()
    if status:
        raise RuntimeError("rigging stopped with code %d" % status)
