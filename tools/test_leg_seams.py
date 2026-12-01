"""The leg armour, piece by piece: where a plate stops and the next one starts.

Usage:
    python3 tools/test_leg_seams.py "<halo.blend>" [--bar 5.30] [--quiet]
    python3 tools/test_leg_seams.py "<halo.blend>" --authored "<armour.obj>"

Why this exists. The legs read as broken in three places, and that is a
measurement, not an opinion:

  * the pieces are the shells of the built mesh - points joined by an edge, in
    the .blend, which is the only file that still has the edges. (The .jms
    writes one point per face corner, and welding those back together joins
    plates that only touch, which is how a first version of this tool saw one
    seam where there are three.)
  * a piece belongs to a leg by the bone it rides,
  * the pieces of each leg are put in order up the leg, and the clear distance
    between the top of one piece and the bottom of the next is that seam.

The bars are the numbers the shipped build measures today - 4.08 and 2.78 on the
left, 5.30 on the right - so this file is a regression guard and not a target: a
build that opens any seam further fails, and a build that closes one has to lower
its bar in the same change. Closing them is the work; these numbers have to move
for it to count.

Runs Blender, because the measurement needs the mesh's own edges.

--authored measures the armour .obj the model is built from the same way and
prints its seams beside the built ones, so "the authored plates overlap and the
fit spread them" is a number anyone with the asset can reproduce. The .obj is
Y-up and its own scale, so its gaps are scaled by the ratio of the built model's
height to its own - the height the .blend reports, not a constant.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BARS = {"l": [2.78, 4.07], "r": [5.30]}
CLEAR = 0.05

SCRIPT = r'''
import bpy, sys
argv = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.open_mainfile(filepath=argv[0])
obj = next(o for o in bpy.data.objects if o.type == "MESH")
mesh = obj.data
names = {group.index: group.name for group in obj.vertex_groups}
linked = [set() for _ in mesh.vertices]
for edge in mesh.edges:
    first, second = edge.vertices
    linked[first].add(second)
    linked[second].add(first)
seen = [False] * len(mesh.vertices)
rows = {"l": [], "r": []}
for start in range(len(mesh.vertices)):
    if seen[start]:
        continue
    stack = [start]
    seen[start] = True
    piece = []
    while stack:
        index = stack.pop()
        piece.append(index)
        for other in linked[index]:
            if not seen[other]:
                seen[other] = True
                stack.append(other)
    if len(piece) < 8:
        continue
    held = {}
    for index in piece:
        for entry in mesh.vertices[index].groups:
            if entry.weight > 0.5:
                held[names[entry.group]] = held.get(names[entry.group], 0) + 1
    if not held:
        continue
    bone = max(held, key=held.get).lower()
    if not any(word in bone for word in ("thigh", "calf", "foot")):
        continue
    side = "l" if bone.split()[1] == "l" else "r"
    zs = [mesh.vertices[index].co.z for index in piece]
    rows[side].append((min(zs), max(zs), bone))
for side in ("l", "r"):
    mine = sorted(rows[side], key=lambda row: row[0])
    for lower, upper in zip(mine, mine[1:]):
        gap = upper[0] - lower[1]
        if gap > 0.05:
            print("SEAM|%s|%.4f|%s|%.2f|%s|%.2f"
                  % (side, gap, lower[2], lower[1], upper[2], upper[0]))
heights = [vertex.co.z for vertex in mesh.vertices]
print("HEIGHT|%.4f" % (max(heights) - min(heights)))
print("DONE")
'''


def measure(blend):
    handle, path = tempfile.mkstemp(suffix=".py")
    os.close(handle)
    with open(path, "w", encoding="utf-8") as out:
        out.write(SCRIPT)
    local = os.path.expanduser("~/tools/blender/blender")
    blend_path = os.environ.get("BLENDER", local if os.path.exists(local) else "blender")
    done = subprocess.run([blend_path, "-b", "--factory-startup",
                           "--python", path, "--", blend],
                          capture_output=True, text=True,
                          env=dict(os.environ,
                                   LD_LIBRARY_PATH=os.environ.get(
                                       "LD_LIBRARY_PATH") or (
                                       os.path.expanduser("~/libs/usr/lib/x86_64-linux-gnu")
                                       if os.path.isdir(os.path.expanduser(
                                           "~/libs/usr/lib/x86_64-linux-gnu")) else "")))
    os.remove(path)
    if done.returncode != 0 or "DONE" not in done.stdout:
        sys.stderr.write(done.stdout[-2000:] + done.stderr[-2000:])
        return None, None
    seams = []
    height = None
    for line in done.stdout.splitlines():
        if line.startswith("HEIGHT|"):
            height = float(line.split("|")[1])
        if not line.startswith("SEAM|"):
            continue
        _word, side, gap, below, top, above, bottom = line.split("|")
        seams.append((side, float(gap), below, float(top), above, float(bottom)))
    return seams, height


def authored(path, height):
    """The same seams in the armour .obj the model is built from.

    The .obj has no bones: a piece is a leg piece if its middle stands below
    half the model's height and away from the centre line, which is where a
    trouser is on any biped. The tallest axis is up, because the model stands.
    """
    verts = []
    faces = []
    for line in open(path, encoding="utf-8", errors="replace"):
        if line.startswith("v "):
            verts.append(tuple(float(word) for word in line.split()[1:4]))
        elif line.startswith("f "):
            faces.append([int(word.split("/")[0]) - 1 for word in line.split()[1:]])
    if not verts or not faces:
        return None, None
    spans = [max(v[axis] for v in verts) - min(v[axis] for v in verts) for axis in range(3)]
    up = spans.index(max(spans))
    sideways = [axis for axis in range(3) if axis != up][0]
    tallest = max(v[up] for v in verts) - min(v[up] for v in verts)
    scale = height / tallest
    parent = list(range(len(verts)))

    def root(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for face in faces:
        first = root(face[0])
        for other in face[1:]:
            second = root(other)
            if first != second:
                parent[second] = first
    pieces = {}
    for index in range(len(verts)):
        pieces.setdefault(root(index), []).append(index)
    middle = sum(v[sideways] for v in verts) / len(verts)
    rows = {"l": [], "r": []}
    for piece in pieces.values():
        if len(piece) < 6:
            continue
        height_of = [(verts[index][up] - min(v[up] for v in verts)) * scale for index in piece]
        place = [(verts[index][sideways] - middle) * scale for index in piece]
        if max(height_of) > 0.55 * height:
            continue
        if abs(sum(place) / len(place)) < 3.0:
            continue
        side = "l" if sum(place) / len(place) > 0 else "r"
        rows[side].append((min(height_of), max(height_of)))
    seams = []
    for side in ("l", "r"):
        mine = sorted(rows[side])
        for lower, upper in zip(mine, mine[1:]):
            gap = upper[0] - lower[1]
            if gap > CLEAR:
                seams.append((side, gap))
    return seams, scale


def main(argv):
    if not argv:
        sys.stderr.write(__doc__)
        return 2
    blend = os.path.abspath(argv[0])
    bar = None
    quiet = "--quiet" in argv
    if "--bar" in argv:
        bar = float(argv[argv.index("--bar") + 1])
    if not os.path.isfile(blend):
        sys.stderr.write("no .blend at %r - nothing was built\n" % blend)
        return 2
    seams, height = measure(blend)
    if "--authored" in argv:
        source = os.path.abspath(argv[argv.index("--authored") + 1])
        if not os.path.isfile(source):
            sys.stderr.write("no armour .obj at %r\n" % source)
            return 2
        theirs, _scale = authored(source, height or 81.4)
        if theirs is None:
            sys.stderr.write("%r has no faces to measure\n" % source)
            return 2
        print("authored .obj at the build's own height %.2f: %d seam(s) below "
              "the waist%s" % (height or 0.0, len(theirs), "".join(
                  "; %s leg %.2f" % (side, gap) for side, gap in theirs)))
    if seams is None:
        print("FAIL the legs could not be measured - Blender did not finish")
        return 1
    if not quiet:
        for side, gap, below, top, above, bottom in seams:
            print("  %s leg: %.2f clear between %s (top %.2f) and %s (bottom %.2f)"
                  % (side, gap, below, top, above, bottom))
    failed = []
    for side in ("l", "r"):
        gaps = sorted(gap for name, gap, *_rest in seams if name == side)
        bars = [bar] * len(BARS[side]) if bar is not None else BARS[side]
        for index, gap in enumerate(gaps):
            limit = bars[index] if index < len(bars) else 0.0
            if gap > limit + 0.005:
                failed.append((side, gap, limit))
        if len(gaps) > len(bars):
            failed.append((side, 0.0, 0.0))
    if failed:
        for side, gap, limit in failed:
            if limit == 0.0:
                print("FAIL the %s leg has a seam it did not have - %d seam(s), "
                      "bar %d" % (side, len([1 for name, *_ in seams if name == side]),
                                  len(BARS[side])))
            else:
                print("FAIL the %s leg is wider apart than the shipped build - "
                      "%.2f units (bar %.2f)" % (side, gap, limit))
        return 1
    print("PASS the leg armour is no wider apart than the shipped build - %d "
          "seam(s), widest %.2f units (bar %.2f)"
          % (len(seams), max([gap for _side, gap, *_rest in seams] or [0.0]),
             bar if bar is not None else max(BARS["l"] + BARS["r"])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
