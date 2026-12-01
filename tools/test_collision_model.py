"""The collision model a build ships covers the body and is the pinned one.

Usage:
    python3 tools/test_collision_model.py "<build folder>" [--fixture PATH]

Why this exists. Halo reads two files for a biped: the model that is drawn and
the collision model it is hit in. The second one is built here from the points
that ride each bone. Nothing else in the repo looks at it, so it has shipped
wrong twice: from v264 to v278 the shoulder patch added points on the collar
bones and the collision model grew two boxes over the shoulders and moved seven
others to make room, and in v281 deleting the points that no face uses took two
boxes with them - one of them the pelvis, because no drawn point of this model
rides the pelvis bone at all. Every other check passed both times.

So this file does two things, and the first one does not depend on any file:

  * every body part that a player can hit has a box. The list is by name, read
    from the file's own node block, so a build cannot pass by re-copying a
    fixture that has lost a part.
  * the file is byte for byte the one pinned in tools/fixtures. A difference is
    reported as the point and triangle counts of each file, so the change can
    be read before it is accepted.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(HERE, "fixtures", "UNSC Marine Armor collision v283.jms")

# The body parts a shot has to stop at, and the nodes that carry them. The
# collar bones are not here: the armour has no plate of its own there, and a
# box on a bone with nothing drawn on it is a box over a hole. The neck is not
# here either, for the same reason - the suit's collar is chest, and the head's
# box starts at the jaw.
REQUIRED = (
    ("bip01 pelvis", "the hips"),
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


def find(build):
    for root, _dirs, files in os.walk(build):
        for name in files:
            if name.endswith("collision.jms"):
                return os.path.join(root, name)
    return None


def shape(path):
    """Piece count and point count, as the file states them."""
    lines = [line.rstrip("\r\n") for line in open(path, encoding="latin-1")]
    head = lines[0].split("\t")
    if len(head) < 3:
        head = lines[0].split()
    at = 1 + int(head[2])
    at += 1 + int(lines[at])
    at += 1 + int(lines[at])
    at += 1 + int(lines[at])
    points = int(lines[at])
    at += 1 + points
    triangles = int(lines[at])
    return points, triangles


def boxes(path):
    """How many points of the file each node carries: a box is eight of them."""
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
    for index in range(points):
        node = int(lines[at + index].split("\t")[0])
        held[node] = held.get(node, 0) + 1
    return names, held


def main(argv):
    if not argv:
        sys.stderr.write(__doc__)
        return 2
    build = os.path.abspath(argv[0])
    fixture = FIXTURE
    if "--fixture" in argv:
        fixture = os.path.abspath(argv[argv.index("--fixture") + 1])
    found = find(build)
    if found is None:
        sys.stderr.write("no collision.jms under %r - nothing was built\n" % build)
        return 2
    if not os.path.isfile(fixture):
        sys.stderr.write("no fixture at %r\n" % fixture)
        return 2

    names, held = boxes(found)
    missing = [(name, part) for name, part in REQUIRED
               if name in names and not held.get(names.index(name))]
    absent = [name for name, _part in REQUIRED if name not in names]
    covered = len(REQUIRED) - len(missing) - len(absent)
    boxes_made = len([node for node in held if held[node]])
    if missing or absent:
        print("FAIL every body part has collision - %d of %d covered, %d boxes "
              "in the file" % (covered, len(REQUIRED), boxes_made))
        for name, part in missing:
            print("  FAIL %s (%s) has no box" % (part, name))
        for name in absent:
            print("  FAIL the file has no node named %r" % name)
        return 1
    print("PASS every body part has collision - %d of %d covered, %d boxes in "
          "the file" % (covered, len(REQUIRED), boxes_made))

    with open(found, "rb") as handle:
        built = handle.read()
    with open(fixture, "rb") as handle:
        wanted = handle.read()
    if built == wanted:
        points, triangles = shape(found)
        print("PASS the collision model is the pinned one - %d points, %d "
              "triangles, %d bytes" % (points, triangles, len(built)))
        return 0
    have, made = shape(found), shape(fixture)
    print("FAIL the collision model is not the pinned one - built %d points/%d triangles, "
          "the fixture %d/%d, %d bytes against %d"
          % (have[0], have[1], made[0], made[1], len(built), len(wanted)))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
