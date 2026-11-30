#!/usr/bin/env python3
"""List the welded pieces of a .jms with the bones they ride.

    python3 tools/inspect_pieces.py "<path to superhigh.jms>" [near_x_y_z]

Pieces are what the tag compiler draws: points at the same 4-decimal position
are one point, and points joined by a triangle are one piece. For each piece
this prints its size, its box, the bone most of its points ride, and every
other bone any of its points ride.

Given a position it also prints the piece that holds the nearest point, with
each vertex's own weight, so a question like "should this plate ride the arm"
can be answered from the numbers rather than from the picture.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import test_halo_skin as T


def pieces_of(points, tris):
    weld = {}
    canon = []
    for point in points:
        canon.append(weld.setdefault((round(point[0], 4), round(point[1], 4),
                                      round(point[2], 4)), len(canon)))
    parent = list(range(len(points)))

    def find(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for a, b, c in tris:
        for x, y in ((a, b), (b, c), (c, a)):
            one, two = find(canon[x]), find(canon[y])
            if one != two:
                parent[two] = one
    groups = {}
    for index in range(len(points)):
        groups.setdefault(find(canon[index]), []).append(index)
    return groups


def main():
    path = sys.argv[1]
    names, first, sib, turns, spots, points, weights, tris = T.parse(path)
    groups = pieces_of(points, tris)
    print("%d points, %d triangles, %d pieces" % (len(points), len(tris),
                                                  len(groups)))
    rows = []
    for key, members in groups.items():
        box = [(min(points[i][a] for i in members),
                max(points[i][a] for i in members)) for a in range(3)]
        tally = {}
        for index in members:
            bone = max(weights[index], key=weights[index].get)
            tally[names[bone]] = tally.get(names[bone], 0) + 1
        order = sorted(tally.items(), key=lambda pair: -pair[1])
        rows.append((box[2][1], key, members, box, order))
    rows.sort(reverse=True)
    for top, key, members, box, order in rows:
        print("\npiece %d: %d points  box x %.1f..%.1f  y %.1f..%.1f  z %.1f..%.1f"
              % (key, len(members), box[0][0], box[0][1], box[1][0], box[1][1],
                 box[2][0], box[2][1]))
        print("   rides: " + ", ".join("%s x%d" % pair for pair in order[:6]))
        if len(order) > 6:
            print("   and %d more: %s" % (len(order) - 6,
                                          ", ".join(p[0] for p in order[6:])))
    if len(sys.argv) > 2:
        want = [float(v) for v in sys.argv[2].split(",")]
        best = min(range(len(points)),
                   key=lambda i: math.dist(points[i], want))
        print("\nnearest point to %s is %s, %d vertices ride %s"
              % (want, tuple(round(v, 2) for v in points[best]),
                 len(weights), "?" ))
        holder = None
        for key, members in groups.items():
            if best in members:
                holder = (key, members)
        key, members = holder
        print("its piece: %d with %d points" % (key, len(members)))
        for index in sorted(members, key=lambda i: -points[i][2]):
            ride = sorted(weights[index].items(), key=lambda p: -p[1])
            print("   %-22s %s" % (names[max(weights[index],
                                             key=weights[index].get)],
                                   "  ".join("%s %.3f" % (names[b], w)
                                             for b, w in ride)))


if __name__ == "__main__":
    main()
