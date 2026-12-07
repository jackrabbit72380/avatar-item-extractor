"""Measure how far the built model stands from the export it is meant to be.

Usage:
    python3 tools/test_export_identity.py "<blend>" [--bar 0.2] [--export "<glb>"]

The look authority for this armour is the site's own arms-down export,
``artifacts/input/MyAvatar_arms_down.glb``: the picture the user compares every
build against. v333 ships that export's own points - the suit's through the
item map, the ported head and neck through the export point each vertex was born
from - so the check is not a proxy like bilateral symmetry any more. The model
must stand on the export's points. It is a stricter gate than the mirror check
it replaces: the export itself is asymmetric (the artist posed each arm by hand,
and its helmet is turned 8.48 degrees), so a build that matched its own mirror
image would sit up to 191 mm away from the picture the user is looking at.

Every built vertex is compared with the nearest point of the export's own posed
mesh, in the build's units. The bar is 0.2 units (2 mm), and the one measured
reason it is not zero is the arm pass that re-skins 1,411 points along their own
arm chain after the stand (worst 0.09 units on this build, 0.9 mm - below what
any picture can show). The six points the thigh repair adds behind its plate are
the only points the export does not hold; they are marked `thigh_plug` in the
mesh and measured separately against a 2-unit bar, because the repair puts them
1.4 units in on purpose to close a window the export's own art leaves open. A
build that has drifted from the export by a visible amount fails and names its
worst point and where it stands.

Exit 0 at or under the bar, 1 above it, 2 on a setup error.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_EXPORT = os.path.join(ROOT, "artifacts", "input",
                              "MyAvatar_arms_down.glb")


def inside_blender(argv):
    import numpy

    import bpy
    from mathutils import Matrix

    arguments = {"--bar": "0.2", "--export": DEFAULT_EXPORT,
                 "--blend": None, "--scale": None}
    index = 0
    while index < len(argv):
        word = argv[index]
        if word in arguments and index + 1 < len(argv):
            arguments[word] = argv[index + 1]
            index += 2
        else:
            arguments.setdefault("--blend", word)
            index += 1
    blend = arguments.get("--blend")
    export = arguments.get("--export")
    if isinstance(blend, str) and not os.path.exists(blend):
        print("ERROR no .blend at %r" % blend)
        return 2
    if not blend or not os.path.exists(blend):
        print("ERROR no .blend given")
        return 2
    if not export or not os.path.exists(export):
        print("ERROR no export at %r" % export)
        return 2
    bar = float(arguments["--bar"])
    plug_bar = 2.0

    bpy.ops.wm.open_mainfile(filepath=blend)
    meshes = [item for item in bpy.data.objects
              if item.type == "MESH" and len(item.data.vertices) >= 100]
    if not meshes:
        print("ERROR no mesh to measure")
        return 2
    built = []
    plugs = []
    for item in meshes:
        world = item.matrix_world
        layer = item.data.attributes.get("thigh_plug")
        for index, vertex in enumerate(item.data.vertices):
            point = world @ vertex.co
            if layer is not None and layer.data[index].value:
                plugs.append(len(built))
            built.append(point)
    plug = len(plugs)
    if not built:
        print("ERROR the built model holds no points")
        return 2
    # The build writes the factor it stood the suit at on the object; the
    # number below is the one the site export and this item have measured at
    # since v330 (the export's head joint is 1.1706 m, Halo's head node 60.91
    # units). A build whose factor differs and does not say so fails loudly
    # rather than passing on the wrong scale.
    scale = 52.034
    for item in meshes:
        if item.get("avatar_pose_scale"):
            scale = float(item["avatar_pose_scale"])
            break
    if arguments.get("--scale"):
        scale = float(arguments["--scale"])

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=export)
    for item in list(bpy.data.objects):
        if item.type == "MESH" and "Icosphere" in item.name:
            bpy.data.objects.remove(item, do_unlink=True)
    for item in bpy.data.objects:
        if item.parent is None:
            item.matrix_world = (Matrix(((0.0, -scale, 0.0, 0.0),
                                         (scale, 0.0, 0.0, 0.0),
                                         (0.0, 0.0, scale, 0.0),
                                         (0.0, 0.0, 0.0, 1.0)))
                                 @ item.matrix_world)
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    exported = []
    for item in bpy.data.objects:
        if item.type != "MESH":
            continue
        evaluated = item.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        exported.extend(evaluated.matrix_world @ vertex.co
                        for vertex in mesh.vertices)
        evaluated.to_mesh_clear()
    if not exported:
        print("ERROR the export holds no mesh")
        return 2
    # The build puts the suit's soles on the floor it already stands on, so the
    # two are compared on one floor: the lift is the difference of the lowest
    # points, exactly the one the build applied.
    floor = min(point.z for point in built)
    lift = floor - min(point.z for point in exported)
    points = numpy.array([(point.x, point.y, point.z + lift)
                          for point in exported], dtype=float)
    mine = numpy.array([tuple(point) for point in built], dtype=float)
    away = numpy.empty(len(mine))
    for start in range(0, len(mine), 400):
        span = mine[start:start + 400]
        gap = numpy.linalg.norm(span[:, None, :] - points[None, :, :], axis=2)
        away[start:start + len(span)] = gap.min(axis=1)
    kept = numpy.ones(len(mine), dtype=bool)
    kept[plugs] = False
    plug_away = float(away[plugs].max()) if plugs else None
    away[~kept] = -1.0
    worst = int(numpy.argmax(away))
    over = int((away > bar).sum())
    print("%d built vertices against %d export points at x%.3f, bar %g units"
          % (len(mine) - plug, len(points), scale, bar))
    if plug:
        print("  %d point(s) the thigh repair added behind its plate are "
              "measured separately, bar %g units: worst %.3f"
              % (plug, plug_bar, plug_away))
    print("  median %.4f, p95 %.4f, worst %.4f units at (%.2f, %.2f, %.2f); "
          "over the bar: %d of %d"
          % (numpy.median(away[kept]), numpy.percentile(away[kept], 95),
             away[worst],
             mine[worst][0], mine[worst][1], mine[worst][2],
             over, len(mine) - plug))
    if plug_away is not None and plug_away > plug_bar:
        print("  FAIL: the thigh repair stands %.3f units off, past its bar of %g"
              % (plug_away, plug_bar))
        return 1
    print("  %s: worst vertex %.4f units against a bar of %g"
          % ("PASS" if away[worst] <= bar else "FAIL", away[worst], bar))
    return 0 if away[worst] <= bar else 1


def main():
    argv = sys.argv[1:]
    blend = None
    extra = []
    while argv:
        word = argv.pop(0)
        if word in ("--bar", "--export", "--scale"):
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
    blender = os.environ.get("BLENDER") or os.path.expanduser(
        "~/tools/blender/blender")
    if not os.path.exists(blender):
        blender = "blender"
    environment = dict(os.environ)
    environment["LD_LIBRARY_PATH"] = os.path.expanduser(
        "~/libs/usr/lib/x86_64-linux-gnu")
    done = subprocess.run(
        [blender, "-b", "--factory-startup", "--python-exit-code", "1",
         "--python", os.path.abspath(__file__), "--",
         "--blend", os.path.abspath(blend)] + extra,
        capture_output=True, text=True, env=environment)
    verdict = [line for line in done.stdout.splitlines()
               if "against a bar" in line]
    for line in done.stdout.splitlines():
        if "against a bar" in line:
            continue
        if line.startswith(("  ", "ERROR ", "no mesh")) or "built vertices" in line:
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
        sys.exit(inside_blender(sys.argv[sys.argv.index("--") + 1:]
                               if "--" in sys.argv else []))
    except ImportError:
        sys.exit(main())
