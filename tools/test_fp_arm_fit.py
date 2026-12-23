#!/usr/bin/env python3
"""Check the first-person arm bends only at its joints and each glove finger rides its own bone.

Reads the first-person arms' .jms as tool.exe does (node rows are
name, first child, next sibling, turn, spot; a node's spot is in its parent's
frame) and measures the weights against Halo's own 37-node fp rig:

  * every finger bone of the rig dominates some corner: each of the four
    fingers' low, mid and tip bones and the thumb's low, mid and tip;
  * the sleeve is rigid between its joints: every corner from 1 unit past the
    elbow to 1.5 units before the wrist rides the forearm bone alone, and the
    upper arm above the elbow elbow rides the upper arm bone alone;
  * posed with the fingers curled round a grip (low 55, mid 70, tip 45, index
    40/55/35, thumb 25/35/30), and again with the elbow at 45 degrees and the
    wrist at 25 degrees on top, no edge stretches past x3.1 and the worst
    stays under 3.1 (v380: x2.40 and x2.98 - the x2.98 edge is the web welded
    between the index tip, curled 35, and the middle tip, curled 45);
  * in that pose the forearm swings with the elbow: the line from the
    forearm's middle to the glove turns 38..52 degrees for a 45 degree elbow
    (v380: 45.8 and 46.5; v379's weights turned it 27.8 and 30.0 - a hose,
    not an elbow).

Measured: v379 fails every one of these (8 of 30 finger bones carry weight -
the middle chain and the thumb tip only, the 0.6/0.4 upper arm/forearm blend
runs to the wrist, the grip tears x5.50, elbow+wrist+grip tears x22.81);
v380 passes all of them.

    python3 tools/test_fp_arm_fit.py "<fp arms superhigh.jms>"

Exits 0 only when every check passes.
"""
import math
import sys

BONES = ("thumb low", "thumb mid", "thumb tip",
         "index low", "index mid", "index tip",
         "middle low", "middle mid", "middle tip",
         "ring low", "ring mid", "ring tip",
         "pinky low", "pinky mid", "pinky tip")
GRIP = {"low": 55.0, "mid": 70.0, "tip": 45.0,
        "thumb": (25.0, 35.0, 30.0), "index": (40.0, 55.0, 35.0)}


def read_jms(path):
    lines = [line.rstrip("\r\n") for line in
             open(path, encoding="latin-1", newline="")]
    count = int(lines[0].split("\t")[2])
    nodes = []
    for line in lines[1:1 + count]:
        fields = line.split("\t")
        pos = tuple(float(value) for value in fields[-3:])
        nodes.append((" ".join(fields[:-9]), int(fields[-9]),
                      int(fields[-8]), pos))
    at = 1 + count
    for _extra in range(3):                       # markers, then two named blocks
        at += 1 + int(lines[at])
    corners = []
    n = int(lines[at])
    at += 1
    for line in lines[at:at + n]:
        fields = line.split("\t")
        corners.append((tuple(float(value) for value in fields[1:4]),
                        int(fields[0]), int(fields[7]), float(fields[8])))
    at += n
    faces = []
    for line in lines[at + 1:at + 1 + int(lines[at])]:
        fields = line.split("\t")
        faces.append((int(fields[1]), int(fields[2]), int(fields[3])))
    return nodes, corners, faces


def hierarchy(nodes):
    parent = {}
    for index, (name, child, sibling, pos) in enumerate(nodes):
        while child >= 0:
            parent[child] = index
            child = nodes[child][2]
    world = {}
    order = []

    def place(index):
        if index in world:
            return world[index]
        x, y, z = nodes[index][3]
        if index in parent:
            px, py, pz = place(parent[index])
            x, y, z = px + x, py + y, pz + z
        world[index] = (x, y, z)
        order.append(index)
        return world[index]

    for index in range(len(nodes)):
        place(index)
    return parent, world, order


def turn(point, head, axis, degrees):
    angle = math.radians(degrees)
    if abs(angle) < 1e-12:
        return point
    c, s = math.cos(angle), math.sin(angle)
    x, y, z = (point[i] - head[i] for i in range(3))
    if axis == "x":
        return (head[0] + x, head[1] + c * y - s * z, head[2] + s * y + c * z)
    if axis == "y":
        return (head[0] + c * x + s * z, head[1] + y, head[2] - s * x + c * z)
    return (head[0] + c * x - s * y, head[1] + s * x + c * y, head[2] + z)


def posed_positions(nodes, corners, world, parent, order, pose):
    """Linear-blend skin the corners under `pose` (name -> (axis, degrees))."""
    names = [row[0] for row in nodes]

    def move(index, point):
        """Carry a point up the chain: each bone turns about its MOVED head."""
        if index is None:
            return point
        up = parent.get(index)
        point = move(up, point) if up is not None else point
        own = pose.get(names[index])
        if own:
            head = world[index]
            head = move(up, head) if up is not None else head
            point = turn(point, head, own[0], own[1])
        return point

    out = []
    for point, node0, node1, weight1 in corners:
        moved = [0.0, 0.0, 0.0]
        if node1 >= 0 and weight1 > 0.0:
            parts = ((node0, 1.0 - weight1), (node1, weight1))
        else:
            parts = ((node0, 1.0),)
        for node, weight in parts:
            q = move(node, point)
            for k in range(3):
                moved[k] += q[k] * weight
        out.append(tuple(moved))
    return out


def make_pose(names, curl, elbow=0.0, wrist=0.0):
    pose = {}
    for side, sign in (("l", -1.0), ("r", 1.0)):
        def name(bone, side=side):
            for candidate in ("frame %s %s" % (side, bone),
                              "frame %s %s" % (side, bone.replace("middle low", "middlelow"))):
                if candidate in names:
                    return candidate
            return None
        if elbow:
            pose[name("forearm")] = ("y", -elbow)
        if wrist:
            pose[name("wriste")] = ("y", -wrist)
        for bone in BONES:
            if bone.startswith("thumb"):
                degrees = curl["thumb"][BONES.index(bone) % 3]
            elif bone.startswith("index"):
                degrees = curl["index"][BONES.index(bone) % 3]
            else:
                degrees = curl[("low", "mid", "tip")[BONES.index(bone) % 3]]
            pose[name(bone)] = ("z", sign * degrees)
    return pose


def edge_list(faces):
    edges = set()
    for triangle in faces:
        for k in range(3):
            a, b = triangle[k], triangle[(k + 1) % 3]
            edges.add((min(a, b), max(a, b)))
    return sorted(edges)


def stretch(rest, posed, edges, keep=None):
    worst, over, count = 0.0, 0, 0
    for a, b in edges:
        if keep is not None and not keep(rest[a], rest[b]):
            continue
        was = math.dist(rest[a], rest[b])
        if was < 0.08:
            continue
        ratio = math.dist(posed[a], posed[b]) / was
        count += 1
        worst = max(worst, ratio)
        if ratio > 3.1:
            over += 1
    return worst, over, count


def main(argv):
    if len(argv) != 1:
        sys.stderr.write(__doc__)
        return 2
    nodes, corners, faces = read_jms(argv[0])
    names = [row[0] for row in nodes]
    parent, world, order = hierarchy(nodes)
    index_of = {name: index for index, name in enumerate(names)}
    edges = edge_list(faces)
    rest = [point for point, _n0, _n1, _w in corners]
    failed = []

    def check(ok, text):
        print("  %s  %s" % ("PASS" if ok else "FAIL", text))
        if not ok:
            failed.append(text)

    print("first-person arm: %d nodes, %d corners, %d edges (%s)"
          % (len(nodes), len(corners), len(edges), argv[0]))

    # 1. every finger bone carries its own finger
    dominant = {}
    for point, node0, node1, weight1 in corners:
        node = node1 if node1 >= 0 and weight1 > 0.5 else node0
        dominant[names[node]] = dominant.get(names[node], 0) + 1
    missing = ["%s %s" % (side, bone) for side in ("l", "r") for bone in BONES
               if dominant.get("frame %s %s" % (side, bone), 0) == 0
               and dominant.get("frame %s %s" % (side, bone.replace("middle low", "middlelow")), 0) == 0]
    check(not missing, "every finger bone dominates some corner (%d of %d%s)"
          % (len(BONES) * 2 - len(missing), len(BONES) * 2,
             "" if not missing else "; none on " + ", ".join(missing[:8])))

    # 2. rigid between the joints
    for side in ("l", "r"):
        up = world[index_of["frame %s upperarm" % side]]
        fore = world[index_of["frame %s forearm" % side]]
        wrist = world[index_of["frame %s wriste" % side]]
        elbow, wrist_x = fore[0], wrist[0]
        upper_name = names[index_of["frame %s upperarm" % side]]
        fore_name = names[index_of["frame %s forearm" % side]]
        loose_upper, loose_fore = 0, 0
        for point, node0, node1, weight1 in corners:
            if point[1] * (1 if side == "l" else -1) <= 0:
                continue
            if 1.0 < point[0] < elbow - 1.0:
                if names[node0] != upper_name or (node1 >= 0 and weight1 > 0.01):
                    loose_upper += 1
            if elbow + 1.0 < point[0] < wrist_x - 1.5:
                if names[node0] != fore_name or (node1 >= 0 and weight1 > 0.01):
                    loose_fore += 1
        check(loose_upper == 0 and loose_fore == 0,
              "%s sleeve is rigid between the joints: %d upper-arm corner(s) and "
              "%d forearm corner(s) carry a second bone" % (side, loose_upper, loose_fore))

    # 3. posed: grip, then elbow + wrist + grip
    nameset = set(names)
    grip = make_pose(nameset, GRIP)
    posed = posed_positions(nodes, corners, world, parent, order, grip)
    worst, over, count = stretch(rest, posed, edges)
    check(over == 0 and worst < 3.1,
          "grip (fingers curled 55/70/45): worst edge x%.2f, %d of %d past x3.1"
          % (worst, over, count))
    both = make_pose(nameset, GRIP, elbow=45.0, wrist=25.0)
    posed2 = posed_positions(nodes, corners, world, parent, order, both)
    worst2, over2, count2 = stretch(rest, posed2, edges)
    check(over2 == 0 and worst2 < 3.1,
          "elbow 45 and wrist 25 with the grip: worst edge x%.2f, %d of %d past x3.1"
          % (worst2, over2, count2))

    # 4. the forearm swings with the elbow
    def centre(points, low, high, side):
        pick = [points[i] for i in range(len(points)) if low <= rest[i][0] < high
                and rest[i][1] * (1 if side == "l" else -1) > 4.0]
        return tuple(sum(p[k] for p in pick) / len(pick) for k in range(3))
    for side in ("l", "r"):
        a = centre(posed2, 13.0, 16.0, side)
        b = centre(posed2, 19.5, 23.0, side)
        a0 = centre(rest, 13.0, 16.0, side)
        b0 = centre(rest, 19.5, 23.0, side)
        was = math.degrees(math.atan2(b0[2] - a0[2], b0[0] - a0[0]))
        now = math.degrees(math.atan2(b[2] - a[2], b[0] - a[0]))
        swing = now - was
        check(38.0 <= swing <= 52.0,
              "%s forearm swings %.1f deg for a 45 deg elbow (bar 38..52)" % (side, swing))

    if failed:
        print("FAILED %d check(s)" % len(failed))
        return 1
    print("PASS: the first-person arm bends only at its joints, every glove finger on its own bone")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
