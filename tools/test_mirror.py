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

It prints:

  * the whole mesh's mirror distance - median, 95th percentile, worst, and how
    many vertices are more than the bar away;
  * the worst shells by name, because a number is a place on the body: each
    shell's vertex count, the bone most of it rides, and its own worst mirror
    distance. A shell that is one plate and rides one bone should read 0.00 mm
    against its own mirror: anything else is a shell that is not where its
    mirror is, and that is the part to look at.

Exit 0 when the worst vertex is at or under the bar, 1 above it, 2 on a setup
error. The bar defaults to 75 mm: the shipped geometry measures 71.8, which is
what a regression guard holds at. A real fix has to come in under it, and the
bar then comes down to the new number - which is how this file is meant to be
used, one measured improvement at a time.
"""
import os
import subprocess
import sys


def inside_blender(argv):
    import numpy

    import bpy

    args = dict(zip(argv[::2], argv[1::2]))
    bar = float(args.get("--bar", 75.0))
    bpy.ops.wm.open_mainfile(filepath=args["--blend"])
    objects = [item for item in bpy.data.objects
               if item.type == "MESH" and not item.name.startswith("front")]
    if not objects:
        print("no mesh to measure")
        return
    for object_data in objects:
        mesh = object_data.data
        world = object_data.matrix_world
        points = numpy.array([world @ vertex.co for vertex in mesh.vertices])
        if len(points) < 100:
            continue
        # The lateral axis is the one the model is symmetric about: the one
        # whose mirror puts each point nearest another point. Reading it rather
        # than assuming it keeps this working on the item's own y-up metres and
        # on the biped's z-up units alike.
        best = None
        for axis in (1, 0):
            mirror = points.copy()
            mirror[:, axis] *= -1.0
            away = numpy.full(len(points), 1e9)
            for start in range(0, len(points), 400):
                stop = min(len(points), start + 400)
                span = numpy.linalg.norm(mirror[start:stop, None, :]
                                         - points[None, :, :], axis=2)
                away[start:stop] = span.min(axis=1)
            if best is None or numpy.median(away) < numpy.median(best[1]):
                best = (axis, away)
        axis, away = best
        # 1 Halo unit is 3.048 cm; the item is in metres. The scale is the same
        # for every distance below, so it is read off the model's own height.
        tall = float(points[:, 2].max() - points[:, 2].min())
        millimetres = 1000.0 if tall < 10.0 else 1000.0 / (100.0 / 3.048)
        away = away * millimetres
        print("%s: %d vertices, mirror in %s" % (object_data.name[:24],
                                                 len(points), "yx"[axis == 0]))
        print("  median %.3f mm, p95 %.2f mm, p99 %.2f mm, worst %.2f mm; "
              "over %g mm: %d of %d"
              % (numpy.median(away), numpy.percentile(away, 95),
                 numpy.percentile(away, 99), away.max(), bar,
                 int((away > bar).sum()), len(away)))

        # Name the worst shells: a number is a place on the body.
        parent = list(range(len(points)))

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
        for index in range(len(points)):
            shells.setdefault(root(index), []).append(index)
        names = {group.index: group.name for group in object_data.vertex_groups}
        rows = []
        for members in shells.values():
            if len(members) < 8:
                continue
            votes = {}
            for index in members:
                for entry in mesh.vertices[index].groups:
                    if entry.weight > 0.0:
                        name = names.get(entry.group, "?")
                        votes[name] = votes.get(name, 0.0) + entry.weight
            bone = max(votes, key=votes.get) if votes else "?"
            worst = max(away[index] for index in members)
            rows.append((worst, len(members), bone))
        rows.sort(reverse=True)
        print("  worst shells (worst vertex, vertices, the bone most of it rides):")
        for worst, count, bone in rows[:8]:
            print("    %7.2f mm  %4d pts  %s"
                  % (worst, count, bone.replace("bip01 ", "")))
        if rows:
            print("  %d shell(s) over the bar of %g mm"
                  % (sum(1 for worst, _count, _bone in rows if worst > bar), bar))
        print("  %s: worst vertex %.2f mm against a bar of %g mm"
              % ("PASS" if away.max() <= bar else "FAIL", away.max(), bar))


def main():
    blend = None
    argv = sys.argv[1:]
    extra = []
    while argv:
        word = argv.pop(0)
        if word == "--bar":
            extra += [word, argv.pop(0)]
        elif not word.startswith("-") and blend is None:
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
        if line.startswith(("  ", "no mesh")) or "vertices, mirror in" in line:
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
