"""The leg armour, piece by piece: where a plate stops and the next one starts.

Usage:
    python3 tools/test_leg_seams.py "<build folder>" [--bar 4.08] [--quiet]

Why this exists. The legs read as broken in three places: a band of bare suit
shows between two plates on each leg, and at the knee on both. It is measurable
from the model file alone - the .jms has every point, every face and every
weight - so it is measured here rather than described in a release note:

  * the pieces are the shells of the model (points joined by a face),
  * a piece belongs to the left or the right leg by the bone it rides,
  * the pieces of each leg are put in order up the leg, and the clear distance
    between the top of one piece and the bottom of the next is that seam.

The bars are the numbers the shipped build measures today, so this file is a
regression guard, not a target: a build that opens a seam further fails, and a
build that closes one has to have its bar lowered in the same change, which is
the point - closing these is work, and the numbers have to move.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_halo_skin  # noqa: E402 - the parser next door


def find(build):
    for root, _dirs, files in os.walk(build):
        for name in files:
            if name.endswith("superhigh.jms") or name.endswith("super_high.jms"):
                return os.path.join(root, name)
    for root, _dirs, files in os.walk(build):
        for name in files:
            if name.endswith(".jms") and "collision" not in name.lower():
                return os.path.join(root, name)
    return None


def shells(count, tris, points):
    """The pieces of the model: points joined by a face, as sets.

    The .jms writes one point per face corner, so the same place appears three
    times and a face joins nothing. Points at the same place are one point
    first, which is what the program that reads the file does.
    """
    where = {}
    same = list(range(count))
    for index, point in enumerate(points):
        key = (round(point[0], 4), round(point[1], 4), round(point[2], 4))
        if key in where:
            same[index] = where[key]
        else:
            where[key] = index
            same[index] = index
    parent = list(range(count))

    def root(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for triangle in tris:
        first = root(same[triangle[0]])
        for other in triangle[1:]:
            second = root(same[other])
            if first != second:
                parent[second] = first
    pieces = {}
    for index in range(count):
        pieces.setdefault(root(same[index]), []).append(index)
    return pieces.values()


def seams(path):
    names, _first, _sib, _turns, _spots, points, weights, tris = test_halo_skin.parse(path)
    rows = {"l": [], "r": []}
    for piece in shells(len(points), tris, points):
        if len(piece) < 8:
            continue
        held = {}
        for index in piece:
            for node, weight in weights[index].items():
                held[node] = held.get(node, 0.0) + weight
        if not held:
            continue
        node = max(held, key=held.get)
        bone = names[node].lower()
        if "thigh" not in bone and "calf" not in bone and "foot" not in bone:
            continue
        side = "l" if bone.split()[1] == "l" else "r"
        zs = [points[index][2] for index in piece]
        xs = [points[index][0] for index in piece]
        rows[side].append((min(zs), max(zs), names[node], sum(xs) / len(xs), len(piece)))
    found = []
    for side in ("l", "r"):
        mine = sorted(rows[side], key=lambda row: row[0])
        for lower, upper in zip(mine, mine[1:]):
            gap = upper[0] - lower[1]
            if gap > 0.05:
                found.append((side, gap, lower, upper))
    return found


def main(argv):
    if not argv:
        sys.stderr.write(__doc__)
        return 2
    build = os.path.abspath(argv[0])
    bar = 5.30
    quiet = "--quiet" in argv
    if "--bar" in argv:
        bar = float(argv[argv.index("--bar") + 1])
    path = find(build)
    if path is None:
        sys.stderr.write("no model .jms under %r - nothing was built\n" % build)
        return 2
    found = seams(path)
    worst = max([gap for _side, gap, _low, _up in found] or [0.0])
    if not quiet:
        print("model: %s" % path)
        for side, gap, lower, upper in found:
            print("  %s leg: %.2f clear between %s (top %.2f) and %s (bottom %.2f)"
                  % (side, gap, lower[2], lower[1], upper[2], upper[0]))
    if worst > bar:
        print("FAIL the leg armour is closed up - widest seam %.2f units (bar %.2f)"
              % (worst, bar))
        return 1
    print("PASS the leg armour is no wider apart than the shipped build - widest "
          "seam %.2f units (bar %.2f)" % (worst, bar))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
