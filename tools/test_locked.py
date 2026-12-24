#!/usr/bin/env python3
"""Locked facts: a fault that was fixed stays fixed, or the build does not ship.

Usage:
    python3 tools/test_locked.py "<build folder>"
    python3 tools/test_locked.py "<build folder>" --write

Why this exists. Faults were fixed one at a time and then broken again by a
later change that was aimed somewhere else: the sternum shield was moved off the
window's clean grey block by the very pass that fixed the container sheet
(v371 broke what v373 restored, and v374's flat grey block was itself replaced
in v375 by the upright panel on the sheet's own shield patch), the first-person
arms were edited while the biped was being fixed, and the sleeve's mouth opened
again at 90 degrees. Every one of those builds passed the checks it had, because
no check remembered what a fixed fault looked like.

This reads tools/locked-facts.json - a list of facts measured on the build that
fixed each fault, with the version that fixed it - and measures every one of
them again on the build in front of it. A build that moves any locked fact
fails the gate and is not packed.

The facts, by kind:

  file-md5    every copy of a named file under the build must have this md5
              (the first-person arms, the base maps, the collision model);
  jms-chest   the chest front: 100 faces, 60 plate, 40 inset, the 16 shield
              triangles (8 faces) inside the shield box and the 16 fan
              triangles (4 fan faces + the 6-gon cap) inside the fan box on the
              sheet's own shield patch, their exact UV boxes, and 0 faces on
              the old atlas boxes;
  jms-counts  the model's face and corner counts, its materials and their face
              counts, and the zero-area UVW bars - no custom geometry appears;
  jms-digest  the body .jms itself, region by region (nodes, tables, faces and
              the vertices of each limb, chest, head, waist and pelvis), cut
              down to a short digest: nothing moves, re-weights or re-maps
              unless the lock is deliberately re-made;
  jms-back    the torso's back behind the spine1 node's own axis: the deepest
              distance of the spine / spine1 back on the midline band, the
              height it stands at and how many points were measured. The lock
              carries a bar the depth must not pass - the back a weapon
              stowed on the back clears. v385 sets the whole model forward,
              rigidly, so the back stands 4.60 behind the axis: v377 (the
              model's own place) reads 6.30 and fails the bar; v384 read 4.52
              but with the back squished, which jms-shape refuses;
  jms-shape   the model's own depth and width, not squished: the x and y
              extent of the torso (points carried mainly by spine or spine1,
              from the spine node's height to 8.4 above spine1) and of the
              helmet (points carried mainly by bip01 head), in Halo units.
              v378 squished the back plate along x and v381 squished the
              helmet's rear; v384 reads torso depth 10.77 and helmet depth
              15.91 and fails, v385 reads the model's own numbers again and
              passes;
  arm-seam    not measured here - tools/test_arm_seam.py runs in Blender and
              reads its bar from the same file;
  shoulder-socket  the same, measured by tools/test_shoulder_socket.py;
  arm-bend    the same, measured by tools/test_arm_bend.py;
  pad-stays   not measured here either - tools/test_pad_stays.py runs on the
              .jms and reads its bar from the same file;
  ring-outboard  the same, measured by tools/test_ring_outboard.py on the
              .jms at rest: the sleeve's mouth top corner stands at the
              shoulder corner, at least 6.75 units outboard of the midline
              (v386 read 6.30 beside the collar; the bar is 6.75, since v387).
  pad-place   the same, measured by tools/test_pad_place.py in Blender: at
              80/60 each pad's middle stands within 1.2 units of the item's own
              arms-out pad middle (y 8.34, z 56.36); v387 read 5.97 outboard
              and fails, v388 reads 0.77; the bar is 1.2, since v388.
  armpit-close  the same, measured by tools/test_armpit_close.py in Blender:
              the side-view hole in the torso under the arm at 80/60 - cells
              covered by the model at rest that show background at 80/60 - is
              at most 3.0 square units; v388 read 12.25 on the left and fails,
              v389 reads under 2; the bar is 3.0, since v389.
  armpit-bend  the same, measured by tools/test_arm_bend.py in Blender: the
              armpit cloth (edges with both ends on arm points and at least one
              end sharing weight with spine1) stretches at most x6.0 at 80/60
              and no such edge is over that bar; everything else keeps the
              arm-bend bar x2.5. The armpit cloth is the sleeve's inboard wall
              held on the chest to close the armhole (v389), so it takes the
              stretch the lift puts on it; the bar is 6.0, since v389.

The digest blanks the vertex lines that stand in one box, and nothing else: the
right-thigh plug pass does not repeat point for point between runs (v372 and
v372b, two builds of the same code, differ in 48 vertex lines there and are
byte-identical everywhere else), so a hash of every line could not be stable.
The skipped line count is locked too.

Re-locking is a deliberate act, not a way to pass a gate: --write sets each
changed fact to this build's measurement, moves its "since" to this build's
version and prints what moved. Read the report before you commit it, and say in
the README what changed. Never lower a bar, edit a value by hand, or re-lock a
build whose change you cannot name.

Exit 0: every lock holds. Exit 1: at least one moved. Exit 2: the build folder
or a locked file is missing, so nothing was measured (test_all.py counts that
as a skip - this gate needs a build beside it).
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_uvw as uvw  # noqa: E402  - the same pinned boxes the UVW gate reads

LOCKED = os.path.join(HERE, "locked-facts.json")

# The right-thigh plug pass is not repeatable between runs; two builds of the
# same code differ only in 48 vertex lines inside this box (x, y, z low/high).
# The digest replaces the vertex lines that stand here with nothing.
SKIP_BOX = (3.0, 6.5, -9.0, -2.5, 25.0, 31.0)

HANDLED = ("file-md5", "jms-chest", "jms-counts", "jms-digest", "jms-back",
           "jms-shape")


class Setup(Exception):
    """The build cannot be measured - missing folder, file or .jms."""


def md5(path):
    digest = hashlib.md5()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def find_all(build, suffix):
    found = []
    for root, _dirs, files in os.walk(build):
        for name in files:
            if name.endswith(suffix):
                found.append(os.path.join(root, name))
    return sorted(found)


def body_jms(build, cache):
    """Every copy of the biped's .jms; they must agree."""
    if "body" not in cache:
        found = [path for path in find_all(build, "superhigh.jms")
                 if "fp arms" not in os.path.basename(path)]
        if not found:
            raise Setup("no biped superhigh.jms under %r" % build)
        cache["body"] = found
    return cache["body"]


def read_jms(path):
    nodes, materials, uvs, points, w_bad, not_finite, faces = uvw.read_jms(path)
    return nodes, materials, uvs, points, faces


def tail_of(material):
    for tail in ("base map", "face", "body"):
        if material.endswith(" " + tail):
            return tail
    return material


def measure_chest(path):
    nodes, materials, uvs, points, faces = read_jms(path)
    front = plate = inset = shield = fan = atlas = 0
    su, sv = [], []
    fu, fv = [], []
    for shader, a, b, c in faces:
        corners = (a, b, c)
        middle = [sum(points[j][axis] for j in corners) / 3.0 for axis in range(3)]
        if (middle[0] > uvw.CHEST_BOX[0] and abs(middle[1]) < uvw.CHEST_BOX[1]
                and uvw.CHEST_BOX[2] < middle[2] < uvw.CHEST_BOX[3]):
            front += 1
            if all(uvw.inside(uvs[j], uvw.CHEST_PLATE) for j in corners):
                plate += 1
            elif all(uvw.inside(uvs[j], uvw.CHEST_INSET) for j in corners):
                inset += 1
            if all(uvw.inside(uvs[j], uvw.SHIELD_PANEL, slack=0.0005)
                   for j in corners):
                shield += 1
                for j in corners:
                    su.append(uvs[j][0])
                    sv.append(uvs[j][1])
            elif all(uvw.inside(uvs[j], uvw.SHIELD_FAN_PANEL, slack=0.0005)
                     for j in corners):
                fan += 1
                for j in corners:
                    fu.append(uvs[j][0])
                    fv.append(uvs[j][1])
        if (all(uvw.inside(uvs[j], uvw.GREY) for j in corners)
                or all(uvw.inside(uvs[j], uvw.OLIVE) for j in corners)
                or any(abs(uvs[j][0] - uvw.FAN_CORNER[0]) < 1e-5
                       and abs(uvs[j][1] - uvw.FAN_CORNER[1]) < 1e-5
                       for j in corners)):
            atlas += 1

    def box(us, vs):
        return ([round(min(us), 6), round(max(us), 6),
                 round(min(vs), 6), round(max(vs), 6)] if us else None)

    return {"faces": front, "plate": plate, "inset": inset, "shield": shield,
            "shield_uv": box(su, sv), "fan": fan, "fan_uv": box(fu, fv),
            "atlas_faces": atlas}


def measure_counts(path):
    nodes, materials, uvs, points, faces = read_jms(path)
    by_material = {}
    zero = {}
    for shader, a, b, c in faces:
        tail = tail_of(materials[shader])
        by_material[tail] = by_material.get(tail, 0) + 1
        if uvw.uv_area(uvs[a], uvs[b], uvs[c]) <= 1e-12:
            zero[tail] = zero.get(tail, 0) + 1
    for tail in ("base map", "face", "body"):
        zero.setdefault(tail, 0)
    return {"faces": len(faces), "corners": len(uvs),
            "materials": list(materials),
            "faces_by_material": dict(sorted(by_material.items())),
            "zero_area_uv": {key: zero[key] for key in sorted(zero)}}


def region_of(bone):
    if bone.endswith(" head") or bone.endswith(" neck"):
        return "head"
    if bone.endswith(" spine1") or "clavicle" in bone:
        return "chest"
    if bone.endswith(" spine"):
        return "waist"
    if bone.endswith(" pelvis"):
        return "pelvis"
    if " upperarm" in bone or " forearm" in bone or " hand" in bone:
        side = "left" if " l " in bone else "right"
        return "%s arm" % side
    if " thigh" in bone or " calf" in bone or " foot" in bone:
        side = "left" if " l " in bone else "right"
        return "%s leg" % side
    return "other:%s" % bone


def short(lines):
    digest = hashlib.sha256("\n".join(lines).encode("latin-1")).hexdigest()[:12]
    return "%s/%d" % (digest, len(lines))


def in_box(point, box):
    return (box[0] <= point[0] <= box[1] and box[2] <= point[1] <= box[3]
            and box[4] <= point[2] <= box[5])


def measure_digest(path, box):
    """A short digest of every line of the .jms, region by region.

    The node block, the material/marker/region tables and the face block are
    hashed whole; the vertex lines are hashed in the bucket of the bone that
    carries them, so a failure names the arm, the chest or the leg that moved.
    Vertex lines standing inside `box` are left out (see the module docstring)
    and only their count is kept.
    """
    with open(path, encoding="latin-1", newline="") as handle:
        lines = [line.rstrip("\r\n") for line in handle]
    head = lines[0].split("\t")
    if len(head) < 3 or head[0] != "8200":
        raise Setup("not a .jms: %r" % (lines[0][:40],))
    count = int(head[2])
    names = []
    for k in range(count):
        field = lines[1 + k].split("\t")
        if len(field) < 10:
            field = lines[1 + k].split()
        names.append(field[0])
    nodes_end = 1 + count
    at = nodes_end
    at += 1 + int(lines[at])              # materials
    tables_end = at
    at += 1 + int(lines[at])              # markers
    at += 1 + int(lines[at])              # regions
    vertex_count = int(lines[at])
    at += 1
    vertex_start = at
    face_start = vertex_start + vertex_count
    face_count = int(lines[face_start])
    buckets = {}
    skipped = 0
    for k in range(vertex_count):
        line = lines[vertex_start + k]
        field = line.split("\t")
        point = (float(field[1]), float(field[2]), float(field[3]))
        if in_box(point, box):
            skipped += 1
            continue
        shader = int(field[0])
        second = int(field[7])
        share = float(field[8])
        dominant = second if second >= 0 and share > 0.5 else shader
        bone = names[dominant] if 0 <= dominant < len(names) else ""
        buckets.setdefault(region_of(bone), []).append(line)
    out = {"nodes": short(lines[:nodes_end]),
           "tables": short(lines[nodes_end:tables_end]),
           "faces": short(lines[face_start:face_start + 1 + face_count]),
           "skipped": skipped}
    for region in sorted(buckets):
        out[region] = short(buckets[region])
    return dict(sorted(out.items()))


def quat_turn(q, v):
    """Rotate a 3-vector by a quaternion (x, y, z, w)."""
    x, y, z, w = q
    cx, cy, cz = y * v[2] - z * v[1], z * v[0] - x * v[2], x * v[1] - y * v[0]
    ccx = y * cz - z * cy
    ccy = z * cx - x * cz
    ccz = x * cy - y * cx
    return (v[0] + 2.0 * (w * cx + ccx), v[1] + 2.0 * (w * cy + ccy),
            v[2] + 2.0 * (w * cz + ccz))


def quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def node_positions(lines):
    """World position and rotation of every node, from the .jms node block.

    Each node's translation is in its parent's space and its quaternion turns
    world vectors into the node's own frame (the inverse of the turn the node
    stands in), so the parent's turn is conjugated to carry the translation
    into the world and the node's own turn is that, then its quaternion
    conjugated. The block names no parent: the children are followed from
    first_child through next_sibling instead, starting at the one node no
    other node lists.
    """
    count = int(lines[0].split("\t")[2])
    names, rows = [], []
    for k in range(count):
        parts = lines[1 + k].split("\t")
        if len(parts) < 10:
            parts = lines[1 + k].split()
        names.append(" ".join(parts[:-9]))
        rows.append(parts[-9:])
    children = {index: [] for index in range(count)}
    child_of = {}
    for index, row in enumerate(rows):
        child = int(row[0])
        while child >= 0:
            children[index].append(child)
            child_of[child] = index
            child = int(rows[child][1])
    out = {}
    todo = [(root, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))
            for root in range(count) if root not in child_of]
    while todo:
        index, place, turn = todo.pop()
        row = rows[index]
        q = tuple(float(value) for value in row[2:6])
        t = tuple(float(value) for value in row[6:9])
        local = quat_turn(turn, t)
        position = (place[0] + local[0], place[1] + local[1],
                    place[2] + local[2])
        facing = quat_mul((-q[0], -q[1], -q[2], q[3]), turn)
        out[names[index]] = (position, facing)
        for child in children[index]:
            todo.append((child, position, facing))
    return out


def measure_back(path):
    """How far the torso's back stands behind the spine1 node's own axis.

    Points carried mainly by bip01 spine or bip01 spine1 with |y| <= 3, from
    the spine node's height to 8.4 units above the spine1 node (the torso back,
    z 43..59 on this suit), are measured against the world x of the spine1
    node, rebuilt from the file's own node block. Returns the deepest distance
    in units, the z it stands at, and how many points were measured.
    """
    with open(path, encoding="latin-1", newline="") as handle:
        lines = [line.rstrip("\r\n") for line in handle]
    head = lines[0].split("\t")
    if len(head) < 3 or head[0] != "8200":
        raise Setup("not a .jms: %r" % (lines[0][:40],))
    count = int(head[2])
    spots = node_positions(lines)
    if "bip01 spine" not in spots or "bip01 spine1" not in spots:
        raise Setup("the .jms has no bip01 spine / spine1 node")
    axis = spots["bip01 spine1"][0][0]
    floor = spots["bip01 spine"][0][2]
    ceiling = spots["bip01 spine1"][0][2] + 8.4
    names = []
    for k in range(count):
        parts = lines[1 + k].split("\t")
        if len(parts) < 10:
            parts = lines[1 + k].split()
        names.append(" ".join(parts[:-9]))
    at = 1 + count
    at += 1 + int(lines[at])                  # materials
    at += 1 + int(lines[at])                  # markers
    at += 1 + int(lines[at])                  # regions
    vertex_count = int(lines[at])
    at += 1
    wanted = {index for index, name in enumerate(names)
              if name in ("bip01 spine", "bip01 spine1")}
    points = set()
    deepest = None
    for k in range(vertex_count):
        field = lines[at + k].split("\t")
        if len(field) < 12:
            field = lines[at + k].split()
        node0, second = int(field[0]), int(field[7])
        weight = float(field[8])
        dominant = second if second >= 0 and weight > 0.5 else node0
        if dominant not in wanted:
            continue
        x, y, z = float(field[1]), float(field[2]), float(field[3])
        if abs(y) > 3.0 or not (floor <= z <= ceiling) or x > axis - 0.5:
            continue
        # .jms stores a vertex per face corner; one position is one point.
        points.add((round(x, 4), round(y, 4), round(z, 4)))
        depth = axis - x
        if deepest is None or depth > deepest[0]:
            deepest = (depth, z)
    if deepest is None:
        raise Setup("no torso back points behind the spine1 axis")
    return {"deepest_behind_spine1": round(deepest[0], 3),
            "at_z": round(deepest[1], 1), "points": len(points)}


def measure_shape(path):
    """The model's own depth and width: the torso's and the helmet's.

    A squish shows here and a rigid move does not. The torso is the points
    carried mainly by bip01 spine or bip01 spine1 from the spine node's height
    to 8.4 units above the spine1 node (z 43..59 on this suit); the helmet is
    the points carried mainly by bip01 head. For each, the x extent (back to
    front) and the y extent (side to side) are measured over its distinct
    positions, in Halo units. Returns the four numbers.
    """
    with open(path, encoding="latin-1", newline="") as handle:
        lines = [line.rstrip("\r\n") for line in handle]
    head = lines[0].split("\t")
    if len(head) < 3 or head[0] != "8200":
        raise Setup("not a .jms: %r" % (lines[0][:40],))
    count = int(head[2])
    spots = node_positions(lines)
    if "bip01 spine" not in spots or "bip01 spine1" not in spots:
        raise Setup("the .jms has no bip01 spine / spine1 node")
    floor = spots["bip01 spine"][0][2]
    ceiling = spots["bip01 spine1"][0][2] + 8.4
    names = []
    for k in range(count):
        parts = lines[1 + k].split("\t")
        if len(parts) < 10:
            parts = lines[1 + k].split()
        names.append(" ".join(parts[:-9]))
    at = 1 + count
    at += 1 + int(lines[at])                  # materials
    at += 1 + int(lines[at])                  # markers
    at += 1 + int(lines[at])                  # regions
    vertex_count = int(lines[at])
    at += 1
    torso_bones = {index for index, name in enumerate(names)
                   if name in ("bip01 spine", "bip01 spine1")}
    head_bones = {index for index, name in enumerate(names)
                  if name == "bip01 head"}
    torso, helmet = set(), set()
    for k in range(vertex_count):
        field = lines[at + k].split("\t")
        if len(field) < 12:
            field = lines[at + k].split()
        node0, second = int(field[0]), int(field[7])
        weight = float(field[8])
        dominant = second if second >= 0 and weight > 0.5 else node0
        x, y, z = float(field[1]), float(field[2]), float(field[3])
        if dominant in torso_bones and floor <= z <= ceiling:
            torso.add((round(x, 4), round(y, 4), round(z, 4)))
        elif dominant in head_bones:
            helmet.add((round(x, 4), round(y, 4), round(z, 4)))
    if not torso or not helmet:
        raise Setup("no torso or no helmet points to measure")

    def extent(points, k):
        return max(q[k] for q in points) - min(q[k] for q in points)

    return {"torso_depth": round(extent(torso, 0), 3),
            "torso_width": round(extent(torso, 1), 3),
            "helmet_depth": round(extent(helmet, 0), 3),
            "helmet_width": round(extent(helmet, 1), 3)}


def measure(lock, build, cache):
    kind = lock["kind"]
    if kind == "file-md5":
        paths = find_all(build, lock["suffix"])
        if not paths:
            raise Setup("no file ending %r under %r" % (lock["suffix"], build))
        digests = sorted({md5(path) for path in paths})
        value = digests[0] if len(digests) == 1 else digests
        return value, ["%d copy/copies" % len(paths)]
    paths = body_jms(build, cache)
    body_md5s = sorted({md5(path) for path in paths})
    if len(body_md5s) != 1:
        raise Setup("the %d copies of the biped .jms disagree: %s"
                    % (len(paths), ", ".join(body_md5s)))
    if kind == "jms-chest":
        return measure_chest(paths[0]), []
    if kind == "jms-counts":
        return measure_counts(paths[0]), []
    if kind == "jms-digest":
        return measure_digest(paths[0], lock.get("skip", SKIP_BOX)), []
    if kind == "jms-back":
        value = measure_back(paths[0])
        bar = lock.get("bar")
        if bar is not None and value["deepest_behind_spine1"] > bar:
            raise Setup("the back stands %.3f units behind the spine1 axis, "
                        "past its bar of %.2f"
                        % (value["deepest_behind_spine1"], bar))
        return value, (["bar %.2f" % bar]) if bar is not None else []
    if kind == "jms-shape":
        return measure_shape(paths[0]), []
    raise Setup("unknown lock kind %r" % kind)


def difference(expected, measured):
    """What moved, key by key, as short strings for the report."""
    moves = []
    if isinstance(expected, dict) and isinstance(measured, dict):
        for key in sorted(set(expected) | set(measured)):
            was, now = expected.get(key), measured.get(key)
            if was != now:
                moves.append("%s locked %s, build %s" % (key, was, now))
        return moves
    if expected != measured:
        moves.append("locked %s, build %s" % (expected, measured))
    return moves


def build_version(build):
    path = os.path.join(build, "report.txt")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.strip().startswith("version"):
                tail = line.split(":", 1)[-1].strip()
                if tail:
                    return "v" + tail
    return None


def main(argv):
    write = "--write" in argv
    words = [word for word in argv if word != "--write"]
    if len(words) != 1:
        sys.stderr.write(__doc__)
        return 2
    build = os.path.abspath(words[0])
    if not os.path.isdir(build):
        sys.stderr.write("no build folder at %r\n" % build)
        return 2
    try:
        with open(LOCKED, encoding="utf-8") as handle:
            document = json.load(handle)
    except (OSError, ValueError) as error:
        sys.stderr.write("cannot read %s: %s\n" % (LOCKED, error))
        return 2
    locks = document.get("locks") or []
    cache = {}
    failed = 0
    changed = 0
    version = build_version(build)
    print("locked facts: %s" % os.path.basename(os.path.normpath(build)))
    for lock in locks:
        kind = lock["kind"]
        if kind not in HANDLED:
            tool = {"arm-seam": "tools/test_arm_seam.py",
                    "shoulder-socket": "tools/test_shoulder_socket.py",
                    "arm-bend": "tools/test_arm_bend.py",
                    "pad-stays": "tools/test_pad_stays.py",
                    "ring-outboard": "tools/test_ring_outboard.py",
                    "pad-place": "tools/test_pad_place.py"}.get(
                        kind, "a Blender check")
            print("  NOTE  since %-5s %s - measured by %s"
                  % (lock["since"], lock["name"], tool))
            continue
        try:
            value, notes = measure(lock, build, cache)
        except Setup as error:
            print("  FAIL  since %-5s %s - %s" % (lock["since"], lock["name"],
                                                   error))
            failed += 1
            continue
        if value == lock["value"]:
            print("  PASS  since %-5s %s%s"
                  % (lock["since"], lock["name"],
                     (" (%s)" % ", ".join(notes)) if notes else ""))
            continue
        moves = difference(lock["value"], value)
        if write:
            changed += 1
            print("  RELOCK since %-5s %s -> %s"
                  % (lock["since"], lock["name"], version or lock["since"]))
            for move in moves:
                print("      %s" % move)
            lock["value"] = value
            if version:
                lock["since"] = version
        else:
            print("  FAIL  since %-5s %s" % (lock["since"], lock["name"]))
            for move in moves:
                print("      %s" % move)
            failed += 1
    if write:
        if changed:
            with open(LOCKED, "w", encoding="utf-8", newline="\n") as handle:
                json.dump(document, handle, indent=2)
                handle.write("\n")
            print("  wrote %s: %d lock(s) re-made" % (os.path.basename(LOCKED),
                                                      changed))
            return 0
        print("  every lock already holds on this build - nothing rewritten")
        return 0
    if failed:
        print("  %d locked fact(s) moved on this build - do not pack it."
              % failed)
        return 1
    print("  every locked fact holds on this build")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
