"""Measure how much background shows through the shoulder of a built model.

Usage:
    python3 tools/test_shoulder_gap.py "<blend>" [--bar 15774] [--beat] [--save out.png]

Why this exists. The thirteen checks in tools/test_halo_skin.py all pass with the
shoulder wide open, so a build could ship that closes nothing and every check
would still say PASS - v264 did exactly that. What the eye sees when an arm is
lifted is background standing between the pad, the chest and the sleeve, and
that is a picture, not an edge: it can be counted. This renders one fixed
camera at eighty of shoulder and sixty of elbow with the world made
transparent, then counts the clear pixels that stand INSIDE the character's own
outline in one fixed window. On v263 and on v264 that count is 15,065; a
shoulder ball made it 12,364. Nothing ships on the thirteen checks alone again.

The count is only comparable between builds if the camera, the pose, the
window and the resolution are exactly these, which is why they live here and
not in a scratch script.

Exit 0 when the count is at or below the bar, 1 when it is above, 2 on a
setup error. Two numbers are reported. The wide window over the upper body
mostly counts the open space between a raised arm and the head, so it moves
little when a shoulder is closed; the shoulder boxes are 55 px around each
projected joint and are the ones that answer the eye. The wide limit is v265's
15,065 (2,515 left and 713 right were the boxes then). A box's count depends
on WHERE the joint stands, and v370 put the arm joints back on Halo's own
skeleton: the stock upper-arm joint is in the air beside the neck, 2.4 units
above the sleeve's top and 5.2 above the pad, so at eighty of shoulder the
box around it holds the open space between the neck and the raised arm and no
weighting can fill it (at rest the same box reads 1 and 0). The last build
with the stock joints, before they were moved onto the avatar's shoulder
(commit 5d74369), read 12,818 across both boxes; the box limit is re-derived
from that measurement, not from the moved-joint 3,228, so a build that gives
the stock-joint baseline back fails.

The wide limit is re-derived the same way (v371). The 15,065 it carried was
measured on v265, when the arm joints still sat on the avatar's shoulder 5.5
units lower and inboard; with the stock joints the arm rises to the full
eighty degrees and the window holds the open space between the raised arm and
the head, which no weighting closes. The stock-joint baseline - the v370 code
with the socket fold off, same camera and pose - reads 15,774 wide. v370's own
9,877 wide and 5,495 + 1,184 across the boxes were bought by holding the whole
upper arm on the chest: the fold faded over 16 units, so at 80 degrees the
sleeve bent along its length into a twisted ribbon instead of turning about
the shoulder. v371's fold is the sleeve's top ring only (the rest of the upper
arm rigid, the pads riding the arm whole) and reads 15,373 wide - under the
baseline - and 5,325 + 6,418 across the boxes (11,743, under the 12,818 stock
joint baseline). --beat makes both bars strict, which is what a release that
claims to fix the shoulder must show. --bar-shoulder sets the shoulder limit
on its own.

Since v383 the pose's elbow turn bends the forearm forward about the hinge the
upper arm carries (tools/pose_arms.py) instead of twisting it about the
model's lateral axis; the bars above are kept as the ceilings they were. In
that pose the v382 mesh reads 6,656 wide and 1,306 + 3,596 across the two
shoulder boxes (4,902): the bent forearms stand in front of the open space the
wide window counts, so the count is lower than it was with the twist (8,938
wide, 2,012 + 3,835) without any weight changing.
"""
import os
import subprocess
import sys


# One fixed view of the left shoulder: orthographic, forty-five degrees round
# from the front, centred on the shoulder joint. The window is the part of the
# frame that holds the pad, the chest and the sleeve and nothing else worth
# counting.
RES = (760, 820)
ORTEO = 30.0
CAM_Z = 57.0
CAM_DIST = 120.0
CAM_ANGLE = 45.0
WINDOW = (120, 300, 680, 700)
ALPHA_SOLID = 8
SHOULDER_PIXELS = 55


def inside_blender(argv):
    """The half that runs in Blender: pose, render, count, print."""
    import math

    import bpy
    from mathutils import Euler, Matrix

    args = dict(zip(argv[::2], argv[1::2]))
    blend = args["--blend"]
    out = args["--out"]
    bpy.ops.wm.open_mainfile(filepath=blend)
    armature = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.render.resolution_x, scene.render.resolution_y = RES
    scene.render.film_transparent = True
    camera = bpy.data.objects.new("gap camera", bpy.data.cameras.new("gap camera"))
    scene.collection.objects.link(camera)
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = ORTEO
    lamp = bpy.data.objects.new("gap lamp", bpy.data.lights.new("gap lamp", "SUN"))
    scene.collection.objects.link(lamp)
    lamp.data.energy = 4.0
    # Eighty of shoulder and sixty of elbow, the pose the fault was found in,
    # the elbow bending about the hinge the upper arm carries
    # (tools/pose_arms.py).
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from pose_arms import turn_arms
    turn_arms(armature, 80.0, 60.0)
    angle = math.radians(CAM_ANGLE)
    camera.location = (CAM_DIST * math.sin(angle), -CAM_DIST * math.cos(angle), CAM_Z)
    camera.rotation_euler = Euler((math.radians(90), 0, angle))
    scene.camera = camera
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    # Count here rather than in the runner: Blender can read its own pixels,
    # so the gate needs no image library and no build of one.
    picture = bpy.data.images.load(out)
    width, height = picture.size
    pixels = list(picture.pixels)
    clear = [[pixels[(y * width + x) * 4 + 3] * 255.0 <= ALPHA_SOLID
              for x in range(width)] for y in range(height)]
    # Blender's rows run bottom up; the window is given top down.
    clear = clear[::-1]
    rows = {}
    for y in range(height):
        xs = [x for x in range(width) if not clear[y][x]]
        rows[y] = (xs[0], xs[-1]) if xs else None
    columns = {}
    for x in range(width):
        ys = [y for y in range(height) if not clear[y][x]]
        columns[x] = (ys[0], ys[-1]) if ys else None
    left, top, right, bottom = WINDOW
    def counted(region):
        left_edge, top_edge, right_edge, bottom_edge = region
        total = 0
        for y in range(max(top_edge, 0), min(bottom_edge, height)):
            span = rows[y]
            if not span:
                continue
            for x in range(max(left_edge, span[0]), min(right_edge, span[1])):
                column = columns[x]
                if clear[y][x] and column and column[0] < y < column[1]:
                    total += 1
        return total

    count = counted(WINDOW)
    print("GAP %d" % count)
    # The shoulder itself: a box around each joint, projected with the same
    # camera. The wide window above counts the open space between a raised arm
    # and the head as well, so it barely moves when a shoulder is closed.
    from bpy_extras.object_utils import world_to_camera_view
    for side in ("l", "r"):
        joint = armature.matrix_world @ armature.pose.bones[
            "bip01 %s upperarm" % side].head
        spot = world_to_camera_view(scene, camera, joint)
        px, py = int(spot.x * width), int((1.0 - spot.y) * height)
        box = (px - SHOULDER_PIXELS, py - SHOULDER_PIXELS,
               px + SHOULDER_PIXELS, py + SHOULDER_PIXELS)
        print("SHOULDER %s %d %d %d %d %d"
              % (side, counted(box), px, py, SHOULDER_PIXELS, SHOULDER_PIXELS))


def main():
    blend = None
    bar = 15774
    beat = False
    shoulder_bar = 12818
    save = None
    argv = sys.argv[1:]
    while argv:
        word = argv.pop(0)
        if word == "--bar":
            bar = int(argv.pop(0))
        elif word == "--beat":
            beat = True
        elif word == "--bar-shoulder":
            shoulder_bar = int(argv.pop(0))
        elif word == "--save":
            save = argv.pop(0)
        elif not word.startswith("-") and blend is None:
            blend = word
        else:
            sys.stderr.write(__doc__)
            return 2
    if not blend or not os.path.exists(blend):
        sys.stderr.write("no .blend at %r\n" % blend)
        return 2
    blender = os.environ.get("BLENDER") or os.path.expanduser("~/tools/blender/blender")
    if not os.path.exists(blender):
        blender = "blender"
    out = save or os.path.join(os.path.dirname(os.path.abspath(blend)), "shoulder-gap.png")
    environment = dict(os.environ)
    environment["LD_LIBRARY_PATH"] = os.path.expanduser("~/libs/usr/lib/x86_64-linux-gnu")
    done = subprocess.run(
        [blender, "-b", "--factory-startup", "--python-exit-code", "1",
         "--python", os.path.abspath(__file__), "--",
         "--blend", os.path.abspath(blend), "--out", os.path.abspath(out)],
        capture_output=True, text=True, env=environment)
    number = None
    shoulders = {}
    for line in done.stdout.splitlines():
        if line.startswith("GAP "):
            number = int(line.split()[1])
        elif line.startswith("SHOULDER "):
            _, side, value, _px, _py, _hw, _hh = line.split()
            shoulders[side] = int(value)
    if number is None or len(shoulders) != 2:
        sys.stderr.write(done.stdout[-2000:] + done.stderr[-2000:])
        sys.stderr.write("the render did not report its counts\n")
        return 2
    passed = number < bar if beat else number <= bar
    if shoulder_bar is not None and shoulders["l"] + shoulders["r"] > shoulder_bar:
        passed = False
    verdict = "PASS" if passed else "FAIL"
    note = ""
    if passed and number == bar:
        note = " - equal to the bar, so this does not improve on it; --beat refuses it"
    print("%s shoulder gap: %d clear pixel(s) inside the outline at 80/60 "
          "(bar %d, picture %s)%s" % (verdict, number, bar, out, note))
    shoulder_note = "" if shoulder_bar is None else " (bar %d)" % shoulder_bar
    print("shoulder itself: left %d, right %d clear pixel(s) within %d px of the "
          "joint%s" % (shoulders["l"], shoulders["r"], SHOULDER_PIXELS,
                        shoulder_note))
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
        inside_blender(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
        sys.exit(0)
    except ImportError:
        sys.exit(main())
