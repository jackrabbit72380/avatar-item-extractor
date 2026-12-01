"""The collision model a build ships is the one built from the armour's own
geometry, byte for byte.

Usage:
    python3 tools/test_collision_model.py "<build folder>" [--fixture PATH]

Why this exists. Halo reads two files for a biped: the model that is drawn and
the collision model it is hit in. The second one is built here from the points
that ride each bone, and from v264 to v278 it was quietly different from v263's:
the shoulder patch added points on the collar bones, so the collision model grew
two boxes over the shoulders and moved seven others to make room. Nothing
failed, because every check in the repo looks at the model. A player would feel
it instead - shots landing on a patch that should not have a body behind it.

The fixture is the collision model of v281, the first build with no points that
no face uses: 15 boxes, one per part of the body that has geometry of its own.
Before v281 two of the boxes were held up by stray points alone, which is why
v263's file had 17. A build must reproduce this file exactly; a difference is
reported as the point and triangle counts of each file, so the change can be
read.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(HERE, "fixtures", "UNSC Marine Armor collision v281.jms")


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
    with open(found, "rb") as handle:
        built = handle.read()
    with open(fixture, "rb") as handle:
        wanted = handle.read()
    if built == wanted:
        points, triangles = shape(found)
        print("PASS the collision model is the body's own - %d points, %d "
              "triangles, %d bytes" % (points, triangles, len(built)))
        return 0
    have, made = shape(found), shape(fixture)
    print("FAIL the collision model is not the pinned one - built %d points/%d triangles, "
          "the fixture %d/%d, %d bytes against %d"
          % (have[0], have[1], made[0], made[1], len(built), len(wanted)))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
