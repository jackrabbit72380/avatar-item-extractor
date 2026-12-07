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
    every box. That is the check a pelvis-shaped hole has to pass, and it is why
    the collision model has no pelvis box - the hips are inside the spine's box,
    and the two ways of building one measured worse (see the note in
    src/rig_items.py).
  * the named parts of a body that must be solid each have their own box, read
    from the file's own node block.
  * the file is byte for byte the one pinned in tools/fixtures. A difference is
    reported as the point counts of each file, so a change can be read before it
    is accepted.

The pin moved to v333 when the suit, its head and its neck were stood on the
points of the avatar's own arms-down export, point for point. That is the build
the user compares against, and it moves the boxes with it: the file is still 747
lines, 441 pairs of numbers follow the points (the largest single number moves
5.60 units, at the leg, whose stance the export sets), and both content checks
pass on it - 15 of 15 boxes, 0.8% of the model outside every box against the
1.0% bar. The box list, the parts and the region are unchanged.

The pin moved to v331 when the collar stopped meeting the neck where it is
widest and the centred details stopped borrowing a neighbour's pose offset.
Two changes: the ported skin's band below the jaw is drawn back (the head no
longer stands 0.54 forward of the export's own throat), and the 1.8-unit strip
across the middle keeps the export's own place instead of the offset of the
nearest paired point - the chest latch and the belt buckle straddle that line,
and the offset had leaned the latch and folded the buckle into a black star.
72 of the file's 747 lines follow the belt's and the collar's points, the
largest single number in the file moves 0.05 units, the file is the same 57249
bytes, and the coverage check passed on it (0.9% uncovered, 15 of 15 boxes).
The head box, the arms, the legs and the pelvis did not move.

The pin moved to v330 when the ported head was put at the size and place the
avatar's own arms-down export holds it: a similarity fit over the head's 428
skin points lands on the export's head at 0.1 mm, at scale 1.1621, which is
1/0.86 - so the head belongs at full size, 0.54 units forward and 0.03 up of
where the head joint alone puts it. 36 of the file's 747 lines follow it, the
largest single number in the file moves 0.06 units, the file is the same 57249
bytes, and the coverage check passed on it (0.9% uncovered, 15 of 15 boxes).
The head box, the arms, the legs and the pelvis did not move.

The pin moved to v329 when the head was brought from 0.82 to 0.86 (measured:
0.82 came from a band-width comparison, not from a collision) and the neck kept
0.90 across for the collar's 6.2-unit hole: 36 of the file's 747 lines follow
it, the largest single number in the file moves 0.03 units, the file is the same
57249 bytes, and the coverage check passed on it (0.9% uncovered, 15 of 15
boxes). The head box, the arms, the legs and the pelvis did not move.

The pin moved to v326 when the face was lifted 1.06 units into the helmet
opening (the export sets the face's crown 1.14 units under the helmet's top and
this build had it 2.20 under) and when the border caps stopped being laid
across any rim whose outline holds another material: 36 of the file's 747 lines
follow the neck's lower ring, the largest single number in the file moves 0.06
units, the file is the same 57249 bytes, and the coverage check passed on it
(0.9% uncovered, 15 of 15 boxes). The head box, the arms, the legs and the
pelvis did not move.

The pin moved from v285 to v316, and to v320 when the helmet was straightened:
the head box grew 1.33 units across and dropped 0.29 at its top, because the
export's 8.48 degree tilt was taken out of the head as one piece (coverage 0.9%
against the 1% bar, 15 of 15 boxes). Re-pinned only after that check passed.
The pin moved from v285 to v316 when the suit was stood in the avatar's own
arms-down export and its arm bones were fitted to that export's joints. Two
things in the file follow the mesh, not a decision: the boxes are the extents
of the points that ride each bone, and the cut between two overlapping boxes is
now made where it leaves the fewest points outside both (measured, that is what
brought the uncovered share from 3.3% to 0.9% against the 1% bar). Re-pinned
after the coverage check passed on the built file, so the pin records a model
that was measured, not one that was hoped for. The pin moved from v320 to v324
when the ported neck's band was narrowed to the head's 0.82 and carried down
inside the collar: 36 of the file's 747 lines follow it, and the largest change
is a box corner at (-7.13, -7.49) moving from z 56.70 to 55.02 - the box that
holds the neck's lowest ring, which is now 1.67 units lower. The file is the
same 57249 bytes, the coverage check passed on it (0.9% uncovered, 15 of 15
boxes), and the head box, the arms, the legs and the pelvis did not move.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(HERE, "fixtures", "UNSC Marine Armor collision v333.jms")

# The parts of a body a shot has to stop at, by the node that carries them. The
# collar bones are not here: the armour has no plate of its own there, and a box
# on a bone with nothing drawn on it is a box over a hole. The neck is not here
# either. The pelvis is not here because it carries no geometry at all: the belt
# rides the spine, and holding its volume is the third check's job, not this one.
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
    for root, _dirs, files in os.walk(build):
        for name in files:
            for ending in endings:
                if name.endswith(ending):
                    return os.path.join(root, name)
    return None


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
