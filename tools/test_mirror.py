"""Measure how far the built model stands from its own mirror image.

Usage:
    python3 tools/test_mirror.py "<blend>" [--bar 75]

The armour is bilaterally symmetric. Measured on the item as it arrives, a
vertex and its mirror image stand 0.000 m apart at the median over 5,294
points. The built biped is not: on the shipped v290 file a vertex stands a
median 0.02 mm from its mirror image but 28.7 mm at the 95th percentile and
71.8 mm at the worst, with 617 of 5,104 vertices more than 15 mm off. That is
the fault the eye reads as one arm coming off the shoulder and one leg standing
in the wrong place, and it has been measured by hand in a scratch script that
then vanished more than once. This is the committed measure of it.

A single number cannot say what to fix, so each shell is measured two ways and
the difference between them is the diagnosis:

  * DISPLACED - how far the shell's middle stands from the mirror image of its
    partner's middle. A plate that is the same shape as its partner but stands
    somewhere else was placed wrong: the fault is in the bone that carries it.
  * BENT - how much the shell's own edge lengths differ from its partner's,
    which no placement can change. A plate whose edge lengths differ from its
    partner's was deformed: the fault is in a pass that moves vertices. Edge
    lengths are the weaker half of shape - a bent plate can keep them - so two
    spectra that match do not prove the plates are the same.
  * and for a shell that straddles the middle of the body, whose partner is
    itself, how far its worst vertex stands from the nearest vertex anywhere in
    the mirror image of the model - a lower bound on how far that piece is bent
    inside itself, since the nearest mirror vertex may belong to another plate.

It prints the whole mesh's mirror distance, then the worst shells with all
three figures, then the count of shells over the bar.

Exit 0 when the worst vertex is at or under the bar, 1 above it, 2 on a setup
error (no .blend, or an argument with no value). The bar defaults to 75 mm: the
shipped geometry measures 71.8, and this follows the same convention as
tools/test_shoulder_clearance.py - the bar holds the shipped number so a
regression cannot pass, and comes down to the new number when a fix lands.
"""
import os
import subprocess
import sys


def inside_blender(argv):
    import numpy

    import bpy

    arguments = {}
    index = 0
    while index < len(argv):
        word = argv[index]
        if word in ("--bar", "--limit", "--blend"):
            if index + 1 >= len(argv):
                print("ERROR %s needs a value" % word)
                return
            arguments[word] = argv[index + 1]
            index += 2
        else:
            arguments.setdefault("--blend", word)
            index += 1
    bar = float(arguments.get("--bar", 75.0))
    limit = int(arguments.get("--limit", 12))
    blend = arguments.get("--blend")
    if not blend:
        print("ERROR no .blend given")
        return
    bpy.ops.wm.open_mainfile(filepath=blend)
    objects = [item for item in bpy.data.objects
               if item.type == "MESH" and not item.name.startswith("front")]
    objects = [item for item in objects if len(item.data.vertices) >= 100]
    if not objects:
        print("ERROR no mesh to measure")
        return
    for object_data in objects:
        measure(object_data, numpy, bar, limit)


def measure(object_data, numpy, bar, limit):
    mesh = object_data.data
    world = object_data.matrix_world
    points = numpy.array([world @ vertex.co for vertex in mesh.vertices])
    count = len(points)

    # The lateral axis is the wider of the two axes the model does not stand
    # up: a standing body is wider across the shoulders than it is deep, in the
    # item's y-up metres and in the biped's z-up units alike. It used to be read
    # off which axis mirrored nearer, and that reads wrong the moment the pose
    # is not symmetric - on the arms-down export the depth axis mirrors nearer
    # (11 mm) than the lateral one (27 mm), so the tool measured front to back
    # and called an asymmetric arm symmetric.
    extent = points.max(axis=0) - points.min(axis=0)
    up = int(numpy.argmax(extent))
    sideways = [side for side in range(3) if side != up]
    axis = max(sideways, key=lambda side: extent[side])
    mirror = points.copy()
    mirror[:, axis] *= -1.0
    away = numpy.full(count, 1e9)
    for start in range(0, count, 400):
        stop = min(count, start + 400)
        span = numpy.linalg.norm(mirror[start:stop, None, :]
                                 - points[None, :, :], axis=2)
        away[start:stop] = span.min(axis=1)
    # 1 Halo unit is 3.048 cm; the item is in metres. The scale is read off the
    # model's own height rather than passed in.
    tall = float(points[:, 2].max() - points[:, 2].min())
    to_mm = 1000.0 if tall < 10.0 else 1000.0 / (100.0 / 3.048)
    away = away * to_mm
    print("%s: %d vertices, mirror in %s" % (object_data.name[:24], count, "yx"[axis == 0]))
    print("  median %.3f mm, p95 %.2f mm, p99 %.2f mm, worst %.2f mm; "
          "over %g mm: %d of %d"
          % (numpy.median(away), numpy.percentile(away, 95),
             numpy.percentile(away, 99), away.max(), bar,
             int((away > bar).sum()), count))

    parent = list(range(count))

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
    for index in range(count):
        shells.setdefault(root(index), []).append(index)
    names = {group.index: group.name for group in object_data.vertex_groups}

    # Edge lengths are placement-free: two shells of the same plate have the
    # same spectrum wherever each of them was put, so the difference between
    # the spectra is the shape difference and nothing else.
    lengths = {}
    for edge in mesh.edges:
        first = root(edge.vertices[0])
        if root(edge.vertices[1]) != first:
            continue
        lengths.setdefault(first, []).append(
            float((points[edge.vertices[0]] - points[edge.vertices[1]]).dot(
                points[edge.vertices[0]] - points[edge.vertices[1]])) ** 0.5 * to_mm)

    pieces = []
    for key, members in shells.items():
        votes = {}
        for index in members:
            for entry in mesh.vertices[index].groups:
                if entry.weight > 0.0:
                    name = names.get(entry.group, "?")
                    votes[name] = votes.get(name, 0.0) + entry.weight
        pieces.append({
            "members": members,
            "middle": numpy.mean(points[members], axis=0),
            "low": float(min(points[index][1] for index in members)),
            "high": float(max(points[index][1] for index in members)),
            "bone": (max(votes, key=votes.get) if votes else "?"),
            "worst": max(away[index] for index in members),
            "edge": sorted(lengths.get(key, [])),
        })

    # Pair each shell with the shell nearest its own mirror image. The pieces
    # are separate plates, so this is a few hundred comparisons, not a search
    # over the whole mesh.
    for piece in pieces:
        piece["partner"] = None
        piece["displaced"] = 0.0
        piece["bent"] = 0.0
        piece["self"] = None
    ordered = sorted(pieces, key=lambda piece: piece["middle"][1])
    for piece in pieces:
        target = numpy.array([piece["middle"][0],
                              -piece["middle"][1],
                              piece["middle"][2]])
        # A shell that spans the middle of the body is its own partner: there is
        # no other half for it, so the question is whether it is bent in itself.
        if piece["low"] < -1.0 and piece["high"] > 1.0:
            piece["self"] = piece["worst"]
            piece["partner"] = piece
            continue
        nearest, distance = None, 1e9
        for other in ordered:
            # The partner is on the other side of the middle, and is the same
            # size: a three-vertex triangle matched against an unrelated
            # seven-vertex pad compares two different shapes and reports a
            # fiction.
            if (other is piece
                    or other["middle"][1] * piece["middle"][1] >= 0.0):
                continue
            if (len(other["edge"]) != len(piece["edge"])
                    or len(piece["edge"]) < 8):
                continue
            span = float(numpy.linalg.norm(
                other["middle"] - numpy.array([piece["middle"][0],
                                               -piece["middle"][1],
                                               piece["middle"][2]])))
            if span < distance:
                nearest, distance = other, span
        if nearest is None or distance > 30.0:
            continue
        piece["partner"] = nearest
        piece["displaced"] = distance
        if len(piece["edge"]) >= 8 and len(piece["edge"]) == len(nearest["edge"]):
            steps = 9
            span = []
            for step in range(steps):
                where = step / (steps - 1.0)
                one = piece["edge"][int(round(where * (len(piece["edge"]) - 1)))]
                two = nearest["edge"][int(round(where * (len(nearest["edge"]) - 1)))]
                span.append(abs(one - two))
            piece["bent"] = max(span)

    # Every count says what it is a count of: the shells that could not be
    # paired are three different things and blaming distance for all of them
    # would be the kind of quiet fiction this file exists to stop.
    small = [piece for piece in pieces if piece["self"] is None
             and piece["partner"] is None and len(piece["edge"]) < 8]
    unpaired = [piece for piece in pieces if piece["self"] is None
                and piece["partner"] is None and len(piece["edge"]) >= 8]
    paired = [piece for piece in pieces if piece["partner"] is not None
              and piece["self"] is None]
    print("  %d shells measured: %d span the middle (measured against "
          "themselves), %d too small to pair (fewer than 8 edges), "
          "%d with no partner within 30 mm, %d paired"
          % (len(pieces), sum(1 for piece in pieces if piece["self"] is not None),
             len(small), len(unpaired), len(paired)))
    print("  worst shells: DISPLACED = the plate stands off its mirror, "
          "BENT = its own edge lengths differ")
    rows = sorted(pieces, key=lambda piece: max(piece["worst"], piece["displaced"]),
                  reverse=True)
    print("  %9s %8s %9s %9s  %s" % ("worst pt", "DISPLACED", "BENT", "points",
                                     "the bone most of it rides"))
    for piece in rows[:limit]:
        if piece["self"] is not None:
            bent = "self %.2f" % piece["self"]
        elif piece["partner"] is None:
            bent = "no pair"
        elif piece["bent"]:
            bent = "%.2f" % piece["bent"]
        else:
            bent = "-"
        print("  %9.2f %8.2f %9s %9d  %s"
              % (piece["worst"], piece["displaced"], bent, len(piece["members"]),
                 piece["bone"].replace("bip01 ", "")))
    displaced = [piece for piece in pieces if piece["displaced"] > bar]
    bent = [piece for piece in pieces
            if (piece["self"] is not None and piece["self"] > bar)
            or (piece["self"] is None and piece["bent"] > bar)]
    print("  over the bar of %g mm: %d of %d paired shells displaced, "
          "%d of %d shells bent"
          % (bar, len(displaced), len(paired), len(bent), len(pieces)))
    print("  %s: worst vertex %.2f mm against a bar of %g mm"
          % ("PASS" if away.max() <= bar else "FAIL", away.max(), bar))


def main():
    argv = sys.argv[1:]
    blend = None
    extra = []
    while argv:
        word = argv.pop(0)
        if word in ("--bar", "--limit"):
            if not argv:
                sys.stderr.write("%s needs a value\n" % word)
                return 2
            extra += [word, argv.pop(0)]
        elif word.startswith("-"):
            sys.stderr.write(__doc__)
            return 2
        elif blend is None:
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
    environment = dict(os.environ)
    environment["LD_LIBRARY_PATH"] = os.path.expanduser("~/libs/usr/lib/x86_64-linux-gnu")
    done = subprocess.run(
        [blender, "-b", "--factory-startup", "--python-exit-code", "1",
         "--python", os.path.abspath(__file__), "--",
         "--blend", os.path.abspath(blend)] + extra,
        capture_output=True, text=True, env=environment)
    verdict = [line for line in done.stdout.splitlines() if "against a bar" in line]
    for line in done.stdout.splitlines():
        if "against a bar" in line:
            continue
        if line.startswith(("  ", "ERROR ", "no mesh")) or "vertices, mirror in" in line:
            print(line)
    if not verdict:
        sys.stderr.write(done.stdout[-2000:] + done.stderr[-2000:])
        sys.stderr.write("the blender run did not report a verdict\n")
        return 2
    print(verdict[-1])
    return 0 if "PASS" in verdict[-1] else 1


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
        inside_blender(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
        sys.exit(0)
    except ImportError:
        sys.exit(main())
