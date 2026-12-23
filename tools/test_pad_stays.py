#!/usr/bin/env python3
"""Do the shoulder pads stay on the shoulder when the arm is raised?

Usage:
    python3 tools/test_pad_stays.py "<path>/... superhigh.jms" [--bar 0.5]

Why this exists. At 80 degrees of shoulder the posed previews of v383 showed
the shoulder pads swung up beside the neck as loose plates, the chest's
shoulder edge bare under them, and the arms read as detached at the shoulder.
The pad was riding the upper arm (v371 to v383). A pauldron caps the shoulder
from the chest and the arm turns under it: every pad point must ride the chest
bone, bip01 spine1, whole at weight 1.0, and must not move when the arm is
posed.

A pad is found the way tools/test_halo_skin.py finds one - by where it stands
(100..1200 corners, at most 18 units across, middle within 9 units of an
upper-arm joint and at or below the joint's head), never by its weights.

Measured on the v383 build at 80 degrees of shoulder / 60 of elbow: every pad
corner rides l upperarm / r upperarm at weight 1.0 and the worst corner
travels 8.794 units from its rest place (bar 0.50). On the v384 build every
pad corner rides bip01 spine1 at 1.0, 0 corners take another bone, and the
worst corner travels 0.000 units.

The bar is the "bar" of the pad-stays entry in tools/locked-facts.json, so the
lock and this check cannot drift apart.

Exit 0 when every pad stays on the chest bone whole and within the bar, 1 when
one does not, 2 on a setup error (no file, no lock, no pad found).
"""

import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
sys.path.insert(0, HERE)

import test_halo_skin as skin

LOCKED = os.path.join(HERE, "locked-facts.json")
SHOULDER = 80.0
ELBOW = 60.0


def lock_bar():
    with open(LOCKED, encoding="utf-8") as handle:
        document = json.load(handle)
    for lock in document.get("locks") or []:
        if lock.get("kind") == "pad-stays":
            return lock["bar"], lock.get("since", "?")
    return None, None


def measure(path):
    names, first, sib, turns, spots, points, weights, triangles = skin.parse(path)
    worlds, parent = skin.bind_worlds(first, sib, turns, spots)
    pieces = skin.welded_pieces(points, triangles)

    def box(members):
        return [(min(points[i][a] for i in members),
                 max(points[i][a] for i in members)) for a in range(3)]

    def size_of(members):
        extent = box(members)
        return math.dist([extent[a][0] for a in range(3)],
                         [extent[a][1] for a in range(3)])

    joints = {name.split()[1]: worlds[index][1]
              for index, name in enumerate(names) if name.endswith("upperarm")}
    chest = next((index for index, name in enumerate(names)
                  if name.endswith("spine1")), None)
    pads = []
    for key, members in pieces.items():
        if (not skin.PAD_POINTS[0] <= len(members) <= skin.PAD_POINTS[1]
                or size_of(members) > skin.PAD_ACROSS):
            continue
        spot = [sum(points[i][a] for i in members) / len(members)
                for a in range(3)]
        side = "l" if spot[1] > 0 else "r"
        if (side not in joints or math.dist(spot, joints[side]) > skin.PAD_REACH
                or spot[2] > joints[side][2]):
            continue
        pads.append((key, members, side))
    if not joints or not pads:
        return None

    def whole_chest(index):
        ride = weights[index]
        other = [node for node, share in ride.items()
                 if node != chest and share > 0.0005]
        return chest is not None and ride.get(chest, 0.0) >= 0.9995 and not other

    landed = skin.moved_points(names, first, sib, turns, spots, points, weights,
                               SHOULDER, ELBOW)
    strays = 0
    travel = 0.0
    travel_at = None
    for key, members, side in pads:
        for index in members:
            if not whole_chest(index):
                strays += 1
            apart = math.dist(landed[index], points[index])
            if apart > travel:
                travel, travel_at = apart, (side, index)
    return (travel, travel_at, strays, len(pads), sum(len(m) for _k, m, _s in pads))


def main(argv):
    path = None
    bar = None
    argv = list(argv)
    while argv:
        word = argv.pop(0)
        if word == "--bar":
            bar = float(argv.pop(0))
        elif not word.startswith("-") and path is None:
            path = word
        else:
            sys.stderr.write("usage: test_pad_stays.py <model superhigh.jms> "
                             "[--bar 0.5]\n")
            return 2
    if path is None or not os.path.exists(path):
        sys.stderr.write("no .jms at %r\n" % path)
        return 2
    if bar is None:
        bar, since = lock_bar()
        if bar is None:
            sys.stderr.write("no pad-stays lock in %s\n" % LOCKED)
            return 2
    else:
        since = "command line"
    found = measure(path)
    if found is None:
        sys.stderr.write("no shoulder pad found in %s - the check tested "
                         "nothing\n" % path)
        return 2
    travel, travel_at, strays, pad_count, corners = found
    ok = strays == 0 and travel <= bar
    print("%s pad stays (locked since %s, bar %.2f): %d pad(s), %d corner(s); "
          "%d corner(s) do not ride bip01 spine1 whole at weight 1.0; "
          "worst travel at 80/60 %.3f unit(s)%s"
          % ("PASS" if ok else "FAIL", since, bar, pad_count, corners, strays,
             travel,
             " (%s side) on the upper arm" % travel_at[0] if travel_at else ""))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
