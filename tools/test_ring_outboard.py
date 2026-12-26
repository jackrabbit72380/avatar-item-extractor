#!/usr/bin/env python3
"""Where the sleeve's mouth ring stands at rest: at the shoulder corner, not beside the collar.

Usage:
    python3 tools/test_ring_outboard.py "<build folder>" [--bar 6.75]

Why this exists. v382 to v386 slid the sleeve's mouth ring 5.2 units up Halo's
upper-arm bone and 0.55 outboard, and held it on the chest bone so the socket
closed at 80/60. The ring's top corner then stood at y 6.30 at rest, right
beside the collar (the collar's outer edge is at y 6.8), and at 80/60 the held
rim and the sleeve under it drew a flat black wing from the collar to the pad -
the user saw flat squished shoulders and arms that looked detached from the
body. v387 moves the ring 1.2 outboard (and 5.1 up): its top corner stands at
y 6.96 on the left and -6.96 on the right, at the shoulder corner, and at 80/60
the held rim sits over the shoulder like a cap. Every bar in the lock passed on
v386 too, so this fact is what remembers the place: the top corner of the
sleeve's mouth - the highest point that rides an arm bone and shares its weight
with spine1 - must stand at least 6.75 units outboard of the midline on each
side at rest. v386 reads 6.30 and fails; v387 reads 6.96 and passes.

The bar is the "bar" of the ring-outboard entry in tools/locked-facts.json, so
the lock and this check cannot drift apart.

Exit 0 when both sides stand at or beyond the bar, 1 when one is inboard of it,
2 on a setup error (no build folder, no body .jms, no lock, no held arm point).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOCKED = os.path.join(HERE, "locked-facts.json")


def lock_bar():
    with open(LOCKED, encoding="utf-8") as handle:
        document = json.load(handle)
    for lock in document.get("locks") or []:
        if lock.get("kind") == "ring-outboard":
            return lock["bar"], lock.get("since", "?")
    return None, None


def find_body(build):
    """The biped's own .jms under the build: models/, never the fp arms."""
    fallback = None
    for root, _dirs, files in os.walk(build):
        for name in files:
            if not name.endswith("superhigh.jms") or "fp arms" in name:
                continue
            path = os.path.join(root, name)
            # The first-person arms stand beside the biped under the same
            # folder name, fp/models; the old test only skipped a name that
            # STARTED with "fp arms", so when the walk entered fp/ first it
            # read the fp arms file and found no arm point on spine1 at all
            # (exit 2, "the check tested nothing"). The fp folder is skipped
            # whole.
            if os.sep + "fp" + os.sep in path:
                continue
            if os.path.basename(root) == "models":
                return path
            if fallback is None:
                fallback = path
    return fallback


def read_jms(path):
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
    return names, lines[at:at + points]


def measure(path):
    """Per side: the highest arm vertex that shares its weight with spine1,
    and how many such points there are."""
    names, vertices = read_jms(path)
    found = {}
    counts = {"l": 0, "r": 0}
    for line in vertices:
        fields = line.split("\t")
        shader = int(fields[0])
        second = int(fields[7])
        share = float(fields[8])
        if share <= 0.02 or second < 0:
            continue
        shader_name = names[shader] if 0 <= shader < len(names) else ""
        second_name = names[second] if 0 <= second < len(names) else ""
        if not shader_name.endswith(("upperarm", "forearm", "hand")):
            continue
        if not (second_name.endswith("spine1") or "clavicle" in second_name):
            continue
        words = shader_name.split()
        if len(words) < 2 or words[1] not in ("l", "r"):
            continue
        side = words[1]
        counts[side] += 1
        here = (float(fields[3]), float(fields[2]), float(fields[1]), share)
        if side not in found or here[0] > found[side][0]:
            found[side] = here
    return found, counts


def main(argv):
    build = None
    bar = None
    argv = list(argv)
    while argv:
        word = argv.pop(0)
        if word == "--bar":
            bar = float(argv.pop(0))
        elif not word.startswith("-") and build is None:
            build = word
        else:
            sys.stderr.write("usage: test_ring_outboard.py <build folder> "
                             "[--bar 6.75]\n")
            return 2
    if build is None or not os.path.isdir(build):
        sys.stderr.write("no build folder at %r\n" % build)
        return 2
    if bar is None:
        bar, since = lock_bar()
        if bar is None:
            sys.stderr.write("no ring-outboard lock in %s\n" % LOCKED)
            return 2
    else:
        since = "command line"
    path = find_body(build)
    if path is None:
        sys.stderr.write("no body superhigh.jms under %r\n" % build)
        return 2
    found, counts = measure(path)
    if "l" not in found or "r" not in found:
        sys.stderr.write("no held sleeve-mouth point found in %s - the check "
                         "tested nothing\n" % path)
        return 2
    left, right = found["l"], found["r"]
    ok = abs(left[1]) >= bar and abs(right[1]) >= bar
    print("%s sleeve mouth outboard (locked since %s, bar %.2f): its top corner "
          "stands at y %.2f (left, z %.2f) and y %.2f (right, z %.2f); it is the "
          "highest of %d left / %d right arm points that share their weight "
          "with spine1 - outboard at the shoulder corner, not beside the collar"
          % ("PASS" if ok else "FAIL", since, bar, left[1], left[0],
             right[1], right[0], counts["l"], counts["r"]))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
