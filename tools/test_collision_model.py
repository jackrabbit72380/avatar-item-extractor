"""The collision model covers the body, is body-sized, and is the pinned one.

Usage:
    python3 tools/test_collision_model.py "<build folder>" [--fixture PATH]

Why this exists. Halo reads two files for a biped: the model that is drawn and
the collision model it is hit in. The second is built from the points that ride
each bone. Nothing else in the repo looks at it, so it has shipped wrong three
times: from v264 to v278 the shoulder patch put two boxes over the shoulders and
moved seven others; in v281 deleting the points that no face uses took the pelvis
box with them; in v283 a box was built for the pelvis from the drawn points
nearest it, the splitter then pushed the spine box 6.67 units and the thigh boxes
1.20, and the share of the model standing outside every box went from 0.8% to
3.6%. Every other check passed during all three.

What is asserted, and only the last one depends on a stored file:

  * every box is the size of a body part: no side longer than 60% of the model's
    height, no volume over 25% of the model's own box, every corner inside the
    model's box plus one unit. A box around the whole character fails, and so
    does a box moved 400 units away.
  * the boxes hold the body: at most 1% of the model's points stand outside
    every box. That is the check a pelvis-shaped hole has to pass. v350..v369
    had no pelvis box - the belt rode the spine, and the hips were inside the
    spine's box;     v370 puts the cloth back on Halo's own joints, the belt rides the
    pelvis again, and the model has a pelvis box again (16 boxes, 0.7% of
    the points outside every box). v372 hangs the sleeves and the pads on
    Halo's own shoulder joint, so the upper-arm boxes grow with them: the
    overlap splitter settles the smallest overlaps first (the old box order
    raised the head box's floor to 56.9 and left 2.42% of the model outside
    every box) and the build reads 0.9% outside every box. v374 slides the
    sleeve's mouth further up the bone; that build left 1.08% outside and
    exposed that the put-back pass had never run - its ``spans`` name was
    reused by the split loop for a list of three overlap lengths, so every box
    kept the size its cuts gave it. With the name fixed and a face standing in
    front counted only when it is ahead of the box (the right arm's boxes had
    also capped the waist box's left face), the waist and the arm boxes regain
    what the cuts took: 0.63% of the points stand outside every box, and the
    file is pinned as v374.
    v378 brings the back plate's hump in to a straight back (4.52 units behind
    the spine1 axis, was 6.30), so the two boxes built from those points move
    their back faces forward with them: the spine box from x -6.82 to -5.28,
    the spine1 box from -7.19 to -5.41, and the left upper-arm box's inner
    face follows the spine1 box's right face from y 6.03 to 5.96. 0.6% of the
    points stand outside every box, and the file is pinned as v378.
    v381 brings the helmet's rear rim and dome in by the same rule (10.64 to
    4.52 units behind the spine1 axis), so the one box built from the head's
    points follows it: the head box's back face moves from x -11.52 to -5.40,
    the other 15 boxes and the 0.6% outside every box stay as they were, and
    the file is pinned as v381.
    v382 slides the sleeve's mouth up and outboard onto the shoulder, so the
    points of the mouth that ride spine1 and the left upper arm stand 0.87
    further out: the spine and spine1 boxes' side faces move from y 5.94 to
    6.81, the left upper-arm box's face follows from y 5.96 to 6.83, and the
    head box's floor and the arm boxes' tops (one face shared between them)
    move 0.003; the 0.6% outside every box stays, and the file is pinned as
    v382.
    v384 moves every shoulder pad point onto the chest bone (bip01 spine1), so
    the boxes built from the mesh points that ride each bone follow them: the
    spine1 box takes the pads' width (its side faces move from y -7.08 and
    6.81 to -10.96 and 10.96), the arm boxes' tops come down from the pads' top
    to the sleeve's top (z 56.93 to 50.58), the upper-arm boxes' inner faces
    move from y 6.83 to 5.93 and from y -7.11 to -6.72, the spine box's side
    faces move from y -6.95 and 6.81 to -6.69 and 5.90 and its top from 50.53
    to 50.58, the spine1 box's floor and top move from z 50.55 and 56.93 to
    50.60 and 56.91, and the head box's floor moves from 56.96 to 56.94; the
    file is pinned as v384.
    v385 sets the whole model 1.709 units forward, rigidly, and un-squishes
    the back plate and the helmet (v378, v381): the boxes are built from the
    points that ride each bone, so thirteen of the sixteen boxes move +1.709
    on both x faces and every box's front face moves +1.709, while the three
    back faces follow the model's own points again - the spine box's back
    face moves from x -5.281 to -5.115, the spine1 box's from -5.408 to
    -5.478 and the head box's from -5.404 to -9.810; 0.7% of the points stand
    outside every box, and the file is pinned as v385.
    v386 puts every shoulder pad point back on its own upper arm (it rode
    spine1 in v384 and v385) at the item's own arms-down place, 2.4 units
    below the lifted one: the spine1 box gives up the pads' width (its side
    faces move from y -10.962 and 10.962 to -7.080 and 6.807, the chest plate's
    own edge), the arm boxes take the pads and their top again (left upper-arm
    box y 5.925..12.129 and z 45.026..50.578 to y 6.832..12.129 and
    z 45.026..55.084; right y -12.129..-6.718 to -12.129..-7.105 and the same
    top), the spine box's side faces move from y -6.693 and 5.900 to -6.949 and
    6.807 and its top from 50.578 to 50.528, the spine1 box's floor and top
    move from 50.603 and 56.910 to 50.553 and 55.084, and the head box's floor
    from 56.935 to 55.109; 0.6% of the points stand outside every box, and the
    file is pinned as v386.
    v387 slides the sleeve's mouth ring 5.1 units up the upper-arm bone and 1.2
    outboard (v386: 5.2 and 0.55) and lets the chest plate's top lip follow it:
    the left upper-arm box's inner face (low y) moves from 6.832 to 6.949 and
    the right one's from -7.105 to -7.077, the spine box's side face (high y)
    from 6.807 to 6.924, and the spine1 box's side faces from -7.080 and 6.807
    to -7.052 and 6.924; 0.6% of the points stand outside every box, and the
    file is pinned as v387.
    v388 slides each shoulder pad rigidly to the shoulder corner beside the
    collar (1.4 units inboard, 5.1 up) and grades the sleeve's chest hold
    around the shoulder, so the pads' new place lifts the arm boxes' tops from
    z 55.084 to 57.737 and the head box's floor from 55.109 to 57.762; the
    left upper-arm box's inner face (low y) moves from 6.949 to 6.029 and the
    right one's from -7.077 to -6.407; the spine box's side faces move from
    -6.949 and 6.924 to -6.382 and 6.004 and the spine1 box's from -7.052 and
    6.924 to -6.382 and 6.004, its top from 55.084 to 57.737; 0.9% of the
    points stand outside every box (bar 1.0%), and the file is pinned as v388.
    v390 puts the shoulder pads back on their upper arms at the item's own
    arms-down place (1.4 outboard, 5.1 down of v388's place beside the collar)
    and keeps v387's mouth slide: the pads' boxes stand back on the arms where
    the pads are, and the file is byte for byte the v387 collision model again
    (md5 b98f3dfedcf8b68ddf24bf70b9f163c7: the left upper-arm box's inner face
    back at 6.949 and the right one's at -7.077, the spine box's side face at
    6.924 and the spine1 box's at -7.052 and 6.924, the arm boxes' tops back at
    z 55.084 and the head box's floor at 55.109; 15 of 15 parts have a box, 16
    boxes, 0.6% of the points stand outside every box), pinned as v390.
    v391 lets the sleeve's lower inboard wall hang 3.0 units lower at rest, in
    the armpit behind the pad: the cloth now reaches 0.414 units lower than the
    arm boxes' floors and tops stood, so the left and right upper-arm boxes'
    floors move from z 45.026 to 44.612 and the left and right forearm boxes'
    tops from 45.001 to 44.587; the other twelve boxes do not move, and the
    file is pinned as v391 (16 boxes, 576 points, 192 triangles, 60,937 bytes,
    md5 42b238959b2dcc2d0635ba5ea7003e0d, 0.6% of the points stand outside
    every box).
  * the named parts of a body that must be solid each have their own box, read
    from the file's own node block.
  * the file is byte for byte the one pinned in tools/fixtures. A difference is
    reported as the point counts of each file, so a change can be read before it
    is accepted.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(HERE, "fixtures", "UNSC Marine Armor collision v391.jms")

# The parts of a body a shot has to stop at, by the node that carries them. The
# collar bones are not here: the armour has no plate of its own there, and a box
# on a bone with nothing drawn on it is a box over a hole. The neck is not here
# either. The pelvis is not here: the requirement list is what a shot has to
# stop at, and the pelvis box the build makes since v370 is extra, not required
# (the belt that rides it is checked by the boxes-hold-the-body line).
REQUIRED = (
    ("bip01 spine", "the waist"),
    ("bip01 spine1", "the chest"),
    ("bip01 head", "the head"),
    ("bip01 l thigh", "the left thigh"),
    ("bip01 r thigh", "the right thigh"),
    ("bip01 l calf", "the left shin"),
    ("bip01 r calf", "the right shin"),
    ("bip01 l foot", "the left foot"),
    ("bip01 r foot", "the right foot"),
    ("bip01 l upperarm", "the left upper arm"),
    ("bip01 r upperarm", "the right upper arm"),
    ("bip01 l forearm", "the left forearm"),
    ("bip01 r forearm", "the right forearm"),
    ("bip01 l hand", "the left hand"),
    ("bip01 r hand", "the right hand"),
)

LONGEST = 0.60       # no box may be longer than this share of the model's height
VOLUME = 0.25        # no box may hold more than this share of the model's volume
SLACK = 1.0          # no corner may sit further out than this
ON_BODY = 0.01       # no more than this share of the model may stand outside
INSIDE = 0.10        # a point this close to a box counts as in it


def find(build, endings):
    """The file under the build that ends this way, models/ first.

    A build carries both the character's model and its first-person arms, and
    both are called *superhigh.jms. The walk's order is not stable, and the
    arms are not a body: the boxes cannot be measured against them. A file in
    the item's own models/ folder - not the arms' fp/models/ - is the character
    model, so it wins.
    """
    fallback = None
    for root, _dirs, files in os.walk(build):
        for name in files:
            for ending in endings:
                if not name.endswith(ending):
                    continue
                path = os.path.join(root, name)
                if (os.path.basename(root) == "models"
                        and os.path.basename(os.path.dirname(root)) != "fp"):
                    return path
                if fallback is None:
                    fallback = path
    return fallback


def read(path):
    """Node names, the points each node carries, and the points' own box."""
    lines = [line.rstrip("\r\n") for line in open(path, encoding="latin-1")]
    head = lines[0].split("\t")
    if len(head) < 3:
        head = lines[0].split()
    count = int(head[2])
    names = [lines[1 + index].split("\t")[0] for index in range(count)]
    at = 1 + count
    at += 1 + int(lines[at])           # materials
    at += 1 + int(lines[at])           # markers
    at += 1 + int(lines[at])           # regions
    points = int(lines[at])
    at += 1
    held = {}
    low = [float("inf")] * 3
    high = [float("-inf")] * 3
    for index in range(points):
        fields = lines[at + index].split("\t")
        node = int(fields[0])
        where = [float(fields[1]), float(fields[2]), float(fields[3])]
        for axis in range(3):
            if where[axis] < low[axis]:
                low[axis] = where[axis]
            if where[axis] > high[axis]:
                high[axis] = where[axis]
        held.setdefault(node, []).append(where)
    triangles = int(lines[at + points])
    return names, held, (low, high), triangles


def boxes_of(names, held):
    """The box of each node that has one, as (name, low, high, points)."""
    made = []
    for node, points in held.items():
        low = [min(point[axis] for point in points) for axis in range(3)]
        high = [max(point[axis] for point in points) for axis in range(3)]
        made.append((names[node] if node < len(names) else "?", low, high, len(points)))
    return made


def volume(low, high):
    size = 1.0
    for axis in range(3):
        size *= max(0.0, high[axis] - low[axis])
    return size


def main(argv):
    if not argv:
        sys.stderr.write(__doc__)
        return 2
    build = os.path.abspath(argv[0])
    fixture = FIXTURE
    if "--fixture" in argv:
        fixture = os.path.abspath(argv[argv.index("--fixture") + 1])
    if not os.path.isdir(build):
        sys.stderr.write("no build folder at %r\n" % build)
        return 2
    found = find(build, ("collision.jms",))
    model = find(build, ("superhigh.jms", "super_high.jms"))
    if found is None:
        sys.stderr.write("no collision.jms under %r - nothing was built\n" % build)
        return 2
    if model is None:
        sys.stderr.write("no model .jms under %r - nothing to compare against\n" % build)
        return 2
    if not os.path.isfile(fixture):
        sys.stderr.write("no fixture at %r\n" % fixture)
        return 2

    names, held, _box, triangles = read(found)
    made = boxes_of(names, held)
    index = {name: number for number, name in enumerate(names)}

    absent = [(name, part) for name, part in REQUIRED if name not in index]
    uncovered = [(name, part) for name, part in REQUIRED
                 if name in index and not held.get(index[name])]
    if absent or uncovered:
        print("FAIL every part that must be solid has a box - %d of %d do, %d "
              "boxes in the file" % (len(REQUIRED) - len(absent) - len(uncovered),
                                     len(REQUIRED), len(made)))
        for name, part in absent + uncovered:
            print("  FAIL %s (%s) has no box" % (part, name))
        return 1
    print("PASS every part that must be solid has a box - %d of %d, %d boxes in "
          "the file" % (len(REQUIRED), len(REQUIRED), len(made)))

    _names, points, (low, high), _triangles = read(model)
    height = max(high[axis] - low[axis] for axis in range(3))
    whole = volume(low, high)
    big = []
    for name, one, two, _points in made:
        span = max(two[axis] - one[axis] for axis in range(3))
        if span > LONGEST * height:
            big.append("%s is %.1f long, over %.0f%% of the model's %.1f"
                       % (name, span, LONGEST * 100, height))
        if volume(one, two) > VOLUME * whole:
            big.append("%s holds %.0f%% of the model's own box"
                       % (name, 100.0 * volume(one, two) / whole))
        for axis in range(3):
            if one[axis] < low[axis] - SLACK or two[axis] > high[axis] + SLACK:
                big.append("%s runs past the model on axis %d" % (name, axis))
                break
    if big:
        print("FAIL every box is the size of a body part - %d box(es) out of size"
              % len(big))
        for line in big:
            print("  FAIL " + line)
        return 1

    outside = 0
    worst = None
    for piece in points.values():
        for point in piece:
            if not inside(made, point):
                outside += 1
                if worst is None or point[2] < worst[2]:
                    worst = point
    share = float(outside) / max(1, sum(len(piece) for piece in points.values()))
    if share > ON_BODY:
        print("FAIL the boxes hold the body - %.1f%% of the model stands outside "
              "every box (%.1f%% allowed)%s"
              % (share * 100, ON_BODY * 100,
                 "" if worst is None else ", lowest at x %.1f y %.1f z %.1f"
                 % (worst[0], worst[1], worst[2])))
        return 1
    print("PASS the boxes hold the body - %.1f%% of the model stands outside every "
          "box (%.1f%% allowed)" % (share * 100, ON_BODY * 100))

    with open(found, "rb") as handle:
        built = handle.read()
    with open(fixture, "rb") as handle:
        wanted = handle.read()
    if built == wanted:
        print("PASS the collision model is the pinned one - %d boxes, %d points, "
              "%d triangles, %d bytes"
              % (len(made), sum(points for _n, _l, _h, points in made),
                 triangles, len(built)))
        return 0
    print("FAIL the collision model is not the pinned one - built %d bytes, the "
          "fixture %d bytes" % (len(built), len(wanted)))
    return 1


def inside(made, point):
    for _name, low, high, _points in made:
        if all(low[axis] - INSIDE <= point[axis] <= high[axis] + INSIDE
               for axis in range(3)):
            return True
    return False


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
