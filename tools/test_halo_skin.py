#!/usr/bin/env python3
"""Skin a .jms the way Halo does, and measure what the game would draw.

Halo does not deform the way Blender does. `objects/models.c`:

    matrix4x3_multiply(&node_matrices[i], &node->runtime_default_inverse_matrix,
                       &relative_node_matrices[i]);

so each vertex is moved by `node_matrix(posed) x inverse(node_matrix(bind))`,
where the bind matrix is the model's OWN node block. That is why a bind that
is wrong shows in the game and never in Blender, and it is why this reads the
exported file instead of the .blend: it is the same numbers tool.exe compiles.

    python3 tools/test_halo_skin.py "path/to/model superhigh.jms"

Every vertex rides two nodes (`node0`, or `node0`+`node1` weighted), exactly as
a Halo CE gbxmodel does. The pose is applied as a rotation about a bone's head,
in its parent's frame, which is what an animation's node rotation is.
"""

# Checked before use, by two controls that are arithmetic, not judgement:
#   1. no pose at all - node x inverse(bind) is then the identity for every
#      node, so every edge must measure exactly 1.000. It does.
#   2. bind every vertex to one node, then every edge whose two ends ride that
#      same node must keep its length exactly, however the pose turns. It does,
#      over 19,132 edges. A control that tests 0 edges is a FAILURE, not a
#      pass - that is written into controls().
# The bug this caught: the posed frames were composed from each node's WORLD
# rotation instead of its own local turn, so the parent's rotation was applied
# twice and the deformer invented motion from nothing (x44.96 at zero pose).
# Every torn count printed before this fix was an artefact and is void.

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "..", "src"))
from halo_pose import (turn_matrix, transposed, product, carried,
                       axis_rotation, levels, bind_worlds, posed_worlds,
                       inverse, BODY_POSES, pose_nodes, describe_pose)

POSES = ((45.0, 45.0), (80.0, 60.0), (10.0, 10.0), (20.0, 20.0))

# What the thirteen-pose battery measures on this model, build after build:
# x3.74 at l calf 60 / l thigh 45, with the torn count swinging between 16 and 20
# while only 14 weights changed (v250, v252, v255, v256, v257, v259). The guard
# sits outside that band on purpose, so it catches a regression and not the
# metric's own noise. It is a floor, not a target: v258 re-skinned 6,182 leg
# vertices and moved 652 leg points to get under the older x3.5/12 bar, went
# green at x3.31 with 8, and the legs came apart in the render - an edge-stretch
# count cannot see a plate leave a shin.
BODY_STRETCH_BAR = 3.9
BODY_TORN_BAR = 24

# How far any one piece may end up from the rest of the body. The shipped model
# measures 0.95 units at rest (a plate standing proud of the chest) and 1.06 with
# an arm at 80 of shoulder - about 3 cm on a model 2.617 m tall. v250, the build
# whose shoulder plates flew, measures 4.07 on the same battery. The bar sits
# between them, so the failure that was real is caught and a plate merely sitting
# proud is not. This is the check the edge-stretch numbers cannot do: a rigid
# plate leaves the body without a single edge changing length.
PIECE_GAP_BAR = 2.0

# How far apart the two points that stand at one position may be drawn. The tag
# compiler welds those positions, so a pose that draws them apart is a pose where
# the weld has to drag one of them. The shipped model reads 0.0000 at every pose;
# v259 read 4.006 at 80/60, all of it at the left elbow, where one duplicate rode
# l upperarm and its twin l forearm. Any number here is a failure, with room only
# for the file's own float32 rounding.
SEAM_OPEN_BAR = 0.05

# How far the pieces that stand inside a shoulder pad may travel away from it.
# A pauldron ships in pieces: on v261 the left pad's own plate rides the arm and
# three further pieces of the same pad - 132 points - ride spine1, so an 80
# degree shoulder draws them 8.22 units from the plate, 6.97 further than they
# stood: three shards left hanging over the chest while the pad goes with the
# arm. No edge count sees that (each shard is rigid) and no piece-gap count sees
# it either (each shard keeps a neighbour well inside that bar while it travels).
# This is measured as GROWTH, not distance, because the pieces stand 1.25 and
# 2.36 from their pads at rest - inside the plate, out of sight - and a pad that
# is whole keeps exactly the gap it shipped with. v261 grows 6.97; a pad whose
# pieces ride it grows only by the little its blend shears.
PAD_SPLIT_BAR = 1.0

# A shoulder pad, by position: a plate and not a limb. These same numbers judge a
# pad in the rig's own pass and in this harness, so the two cannot drift apart
# and leave the check testing a shape the rig never makes.
PAD_POINTS = (100, 1200)
PAD_ACROSS = 18.0
PAD_REACH = 9.0


def parse(path):
    lines = [line.rstrip("\r\n") for line in open(path, encoding="latin-1")]
    head = lines[0].split("\t")
    if len(head) < 3:
        head = lines[0].split()
    count = int(head[2])
    first, sib, turns, spots, names = [], [], [], [], []
    for k in range(count):
        field = lines[1 + k].split("\t")
        if len(field) < 10:
            field = lines[1 + k].split()
        names.append(field[0])
        first.append(int(field[1]))
        sib.append(int(field[2]))
        turns.append(tuple(float(x) for x in field[3:7]))
        spots.append(tuple(float(x) for x in field[7:10]))
    at = 1 + count
    at += 1 + int(lines[at])          # materials
    at += 1 + int(lines[at])          # markers
    at += 1 + int(lines[at])          # regions
    verts = int(lines[at])
    at += 1
    points, weights = [], []
    for k in range(verts):
        field = lines[at + k].split("\t")
        if len(field) < 9:
            field = lines[at + k].split()
        points.append((float(field[1]), float(field[2]), float(field[3])))
        second = int(field[7])
        share = float(field[8])
        if second >= 0 and share > 0.0:
            weights.append({int(field[0]): 1.0 - share, second: share})
        else:
            weights.append({int(field[0]): 1.0})
    at += verts
    faces = int(lines[at])
    at += 1
    triangles = []
    for k in range(faces):
        field = lines[at + k].split("\t")
        if len(field) < 5:
            field = lines[at + k].split()
        triangles.append((int(field[2]), int(field[3]), int(field[4])))
    return names, first, sib, turns, spots, points, weights, triangles


def moved_points(names, first, sib, turns, spots, points, weights,
                 shoulder=0.0, elbow=0.0, more=None):
    """Where each vertex lands under one pose, by Halo's own node matrices.

    node x inverse(bind) is the matrix the game moves a vertex by, and a vertex
    riding two nodes is the weighted sum of the two - the same blend the engine
    draws, so a check on this is a check on the game and not on Blender.
    """
    worlds, parent = bind_worlds(first, sib, turns, spots)
    global first_of, sibling_of
    first_of, sibling_of = first, sib
    posed = posed_worlds(worlds, parent, turns, spots, names, shoulder, elbow,
                         more)
    shift = []
    for index in range(len(names)):
        posed_r, posed_t = posed[index]
        back = inverse(worlds[index])
        shift.append((product(posed_r, back[0]),
                      tuple(posed_t[a] + carried(posed_r, back[1])[a]
                            for a in range(3))))
    moved = []
    for point, ride in zip(points, weights):
        total = [0.0, 0.0, 0.0]
        for node, share in ride.items():
            rotation, spot = shift[node]
            turned = carried(rotation, point)
            for a in range(3):
                total[a] += share * (turned[a] + spot[a])
        moved.append(tuple(total))
    return moved


def measure(path, shoulder, elbow, limit=0.2, more=None):
    names, first, sib, turns, spots, points, weights, triangles = parse(path)
    moved = moved_points(names, first, sib, turns, spots, points, weights,
                         shoulder, elbow, more)
    worst_stretch = 0.0
    worst_squash = 0.0
    torn = 0
    squashed = 0
    edges = set()
    for triangle in triangles:
        for a, b in ((triangle[0], triangle[1]), (triangle[1], triangle[2]),
                     (triangle[2], triangle[0])):
            edges.add((a, b) if a < b else (b, a))
    for a, b in edges:
        was = math.dist(points[a], points[b])
        if was < limit:
            continue
        now = math.dist(moved[a], moved[b])
        if now / was > worst_stretch:
            worst_stretch = now / was
        if now / was > 3.0:
            torn += 1
        if was / max(now, 1e-9) > worst_squash:
            worst_squash = was / max(now, 1e-9)
        if was / max(now, 1e-9) > 3.0:
            squashed += 1
    seam = {}
    for index, point in enumerate(points):
        seam.setdefault((round(point[0], 4), round(point[1], 4),
                         round(point[2], 4)), []).append(index)
    gaps = 0
    widest = 0.0
    for group in seam.values():
        if len(group) < 2:
            continue
        for x in range(len(group)):
            for y in range(x + 1, len(group)):
                apart = math.dist(moved[group[x]], moved[group[y]])
                widest = max(widest, apart)
                if apart > 1e-4:
                    gaps += 1
    return (worst_stretch, torn, worst_squash, squashed, len(edges),
            gaps, widest)


def rigid_control(path, shoulder=45.0, elbow=60.0, floor=0.2):
    """Bind each vertex to one node, then hold that node's edges to their length.

    A vertex riding one node at 100% is moved by a single rigid transform, so
    any edge whose two ends ride the same node keeps its length to the last bit.
    This checks the matrices, the order they are composed in, and the vertex
    transform together, on the model's own numbers. It reports how many edges
    it actually tested, because a control that tests nothing has proved nothing.
    """
    names, first, sib, turns, spots, points, weights, triangles = parse(path)
    worlds, parent = bind_worlds(first, sib, turns, spots)
    global first_of, sibling_of
    first_of, sibling_of = first, sib
    posed = posed_worlds(worlds, parent, turns, spots, names, shoulder, elbow)
    shift = []
    for index in range(len(names)):
        posed_r, posed_t = posed[index]
        back = inverse(worlds[index])
        shift.append((product(posed_r, back[0]),
                      tuple(posed_t[a] + carried(posed_r, back[1])[a] for a in range(3))))
    ride = [next(iter(entry)) for entry in weights]
    moved = []
    for point, node in zip(points, ride):
        rotation, spot = shift[node]
        turned = carried(rotation, point)
        moved.append(tuple(turned[a] + spot[a] for a in range(3)))
    worst = 0.0
    seen = 0
    for a, b, c in triangles:
        for x, y in ((a, b), (b, c), (c, a)):
            if ride[x] != ride[y]:
                continue
            was = math.dist(points[x], points[y])
            if was < floor:
                continue
            seen += 1
            worst = max(worst, math.dist(moved[x], moved[y]) / was)
    return worst, seen


def follow_control(path, shoulder=45.0, elbow=60.0):
    """Do the arm's vertices actually travel with the arm?

    A weight field smoothed until it is the same everywhere cannot tear - and
    cannot bend either. This checks the other half of the story: vertices whose
    dominant node is an arm bone must move a good part of the way that bone
    moves. A model whose every vertex moves alike fails here.
    """
    names, first, sib, turns, spots, points, weights, triangles = parse(path)
    worlds, parent = bind_worlds(first, sib, turns, spots)
    global first_of, sibling_of
    first_of, sibling_of = first, sib
    posed = posed_worlds(worlds, parent, turns, spots, names, shoulder, elbow)
    head = []
    for index in range(len(names)):
        rotation, spot = posed[index]
        moved = carried(rotation, spots[index])
        moved = tuple(moved[a] + spot[a] for a in range(3))
        head.append(math.dist(moved, worlds[index][1]))
    total = [0.0] * len(names)
    count = [0] * len(names)
    for vertex, ride in zip(points, weights):
        node = max(ride, key=ride.get)
        rotation, spot = posed[node]
        back = inverse(worlds[node])
        turned = carried(product(rotation, back[0]), vertex)
        moved = tuple(turned[a] + (spot[a] + carried(rotation, back[1])[a])
                      for a in range(3))
        total[node] += math.dist(moved, vertex)
        count[node] += 1
    worst = None
    tested = 0
    for index, name in enumerate(names):
        if not (name.endswith("upperarm") or name.endswith("forearm")):
            continue
        if count[index] < 20 or head[index] < 0.5:
            continue
        tested += 1
        ratio = (total[index] / count[index]) / head[index]
        worst = ratio if worst is None else min(worst, ratio)
    return worst, tested


def piece_gap(path):
    """How far any one piece of the model ends up from the rest of it.

    The game draws what the tag compiler welds, so the pieces counted here are
    the pieces the game has: points at the same 4-decimal position are one
    point, and points joined by a triangle are one piece. For the whole pose
    battery this reports the worst distance from a piece to the nearest point of
    a different piece, at rest and posed. A whole plate dragged off the body by
    a bone it should not ride grows a gap here, and no edge-stretch count can
    see that, because the plate itself stays rigid while it travels. It cannot
    see a piece joined at one end whose free end sticks out: that piece keeps a
    neighbour within the bar however far the free end travels.
    """
    names, first, sib, turns, spots, points, weights, triangles = parse(path)
    pieces = welded_pieces(points, triangles)
    keys = list(pieces)
    if len(keys) < 2:
        return None

    def worst_gap(spots, cell=1.0):
        grid = {}
        for key in keys:
            for index in pieces[key]:
                spot = spots[index]
                grid.setdefault((math.floor(spot[0] / cell),
                                 math.floor(spot[1] / cell),
                                 math.floor(spot[2] / cell)), []).append(
                                     (index, key))

        def nearest(key):
            # The search has to grow until it finds the neighbour: the whole
            # point of this check is a piece that has travelled far, and a fixed
            # one-cell window reports exactly those pieces as "no gap found" -
            # a first version did, and called a sabotaged piece x1.05 and fine.
            best = 1e9
            radius = 1
            while radius <= 64:
                for index in pieces[key]:
                    spot = spots[index]
                    centre = (math.floor(spot[0] / cell),
                              math.floor(spot[1] / cell),
                              math.floor(spot[2] / cell))
                    for dx in range(-radius, radius + 1):
                        for dy in range(-radius, radius + 1):
                            for dz in range(-radius, radius + 1):
                                if max(abs(dx), abs(dy), abs(dz)) != radius:
                                    continue
                                for other, owner in grid.get(
                                        (centre[0] + dx, centre[1] + dy,
                                         centre[2] + dz), ()):
                                    if owner == key:
                                        continue
                                    distance = math.dist(spot, spots[other])
                                    if distance < best:
                                        best = distance
                if best <= (radius - 1) * cell:
                    break
                radius *= 2
            return best

        worst = 0.0
        for key in keys:
            near = nearest(key)
            if near > worst:
                worst = near
        return worst

    rest = worst_gap(points)
    worst, worst_pose = rest, None
    for pose in BODY_POSES:
        landed = moved_points(names, first, sib, turns, spots, points, weights,
                              more=pose_nodes(names, pose))
        gap = worst_gap(landed)
        if gap > worst:
            worst, worst_pose = gap, pose
    return worst, worst_pose, len(keys), rest


def welded_pieces(points, triangles):
    """The pieces the game has: points at one 4-decimal position are one point,
    and points joined by a triangle are one piece."""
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

    for a, b, c in triangles:
        for x, y in ((a, b), (b, c), (c, a)):
            one, two = find(canon[x]), find(canon[y])
            if one != two:
                parent[two] = one
    groups = {}
    for index in range(len(points)):
        groups.setdefault(find(canon[index]), []).append(index)
    return groups


def nearest_of(landed, one, two, cell=2.0):
    """Closest approach between two groups of points at one pose."""
    grid = {}
    for index in two:
        spot = landed[index]
        grid.setdefault((math.floor(spot[0] / cell), math.floor(spot[1] / cell),
                         math.floor(spot[2] / cell)), []).append(index)
    best = 1e9
    for index in one:
        spot = landed[index]
        centre = (math.floor(spot[0] / cell), math.floor(spot[1] / cell),
                  math.floor(spot[2] / cell))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for owner in grid.get((centre[0] + dx, centre[1] + dy,
                                           centre[2] + dz), ()):
                        distance = math.dist(spot, landed[owner])
                        if distance < best:
                            best = distance
    if best > cell:
        # Farther than the cell, so the two have parted: the exact distance is
        # what a report is for, and the cost falls only on a failing model.
        best = min(math.dist(landed[index], landed[owner])
                   for index in one for owner in two)
    return best


def stray_of_pad(landed, members, shell, cell=2.0):
    """Worst distance from any point of one piece to the pad it stands in."""
    grid = {}
    for index in members:
        spot = landed[index]
        grid.setdefault((math.floor(spot[0] / cell), math.floor(spot[1] / cell),
                         math.floor(spot[2] / cell)), []).append(index)
    worst = 0.0
    for index in shell:
        spot = landed[index]
        centre = (math.floor(spot[0] / cell), math.floor(spot[1] / cell),
                  math.floor(spot[2] / cell))
        best = 1e9
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for owner in grid.get((centre[0] + dx, centre[1] + dy,
                                           centre[2] + dz), ()):
                        distance = math.dist(spot, landed[owner])
                        if distance < best:
                            best = distance
        if best > cell:
            best = min(math.dist(spot, landed[owner]) for owner in members)
        if best > worst:
            worst = best
    return worst


def arm_geometry(names, worlds, points, pieces, weights):
    """What belongs to an arm, decided without looking at a single weight.

    The one rule the whole rig exists for is that only the sleeve and the pad
    move with an arm. Deciding what the arm IS by reading its weights would be
    circular: the fault being looked for is body armour that has been given an
    arm, and a check that asks the weights where the arm ends can never see it.

    So the sleeve is seeded at the elbow joint - the piece holding the point
    nearest it, which is the arm's own tube and nothing else - and a pad is a
    plate standing wholly outboard of the chest with its middle at the shoulder
    joint, the same rule the rig uses. Returns side -> set of point indices, or
    None when there is no elbow to seed from.
    """
    index_of = {name: i for i, name in enumerate(names)}

    def dominant(index):
        return names[max(weights[index], key=weights[index].get)]

    def box(members):
        return [(min(points[i][a] for i in members),
                 max(points[i][a] for i in members)) for a in range(3)]

    torso = max((ms for ms in pieces.values()
                 if sum(1 for i in ms
                        if dominant(i).endswith(("spine1", "spine")))
                 * 10 >= len(ms) * 9), key=len, default=[])
    if not torso:
        return None
    half = max(abs(points[i][1]) for i in torso)
    arm = {}
    for side in ("l", "r"):
        elbow_name = "bip01 %s forearm" % side
        joint_name = "bip01 %s upperarm" % side
        if elbow_name not in index_of or joint_name not in index_of:
            continue
        elbow = worlds[index_of[elbow_name]][1]
        joint = worlds[index_of[joint_name]][1]
        seed = min(pieces.items(),
                   key=lambda kv: min(math.dist(points[i], elbow)
                                      for i in kv[1]))
        arm[side] = set(seed[1])
        for key, members in pieces.items():
            if key == seed[0] or not PAD_POINTS[0] <= len(members) <= PAD_POINTS[1]:
                continue
            extent = box(members)
            if math.dist([extent[a][0] for a in range(3)],
                         [extent[a][1] for a in range(3)]) > PAD_ACROSS:
                continue
            if min(abs(points[i][1]) for i in members) <= half - 0.5:
                continue
            spot = [sum(points[i][a] for i in members) / len(members)
                    for a in range(3)]
            if spot[1] * (1 if side == "l" else -1) <= 0:
                continue
            if math.dist(spot, joint) > PAD_REACH:
                continue
            arm[side].update(members)
    return arm or None


def body_on_arm(path):
    """Does any of the body armour ride an arm, or any of an arm ride the body?

    This is the rule the whole rig exists for, and it is the only one that
    compares the shipped weights against the body's own shape: a point outside
    the sleeve and the pads that rides an arm bone is the chest being dragged by
    the arm, and a point inside them that rides a body bone is the pad left
    behind on the chest. Neither direction can be seen by a check that decides
    where the arm is by reading the weights, because the weights are the thing
    that is wrong.
    """
    names, first, sib, turns, spots, points, weights, triangles = parse(path)
    worlds, parent = bind_worlds(first, sib, turns, spots)
    pieces = welded_pieces(points, triangles)
    arm = arm_geometry(names, worlds, points, pieces, weights)
    if arm is None:
        return None
    owner = {}
    for side, members in arm.items():
        for index in members:
            owner[index] = side

    def is_arm(bone):
        return bone.endswith(("upperarm", "forearm", "hand"))

    on_arm = off_arm = 0
    for index in range(len(points)):
        rides = is_arm(names[max(weights[index], key=weights[index].get)])
        inside = index in owner
        if rides and not inside:
            on_arm += 1
        if inside and not rides:
            off_arm += 1
    return on_arm, off_arm, {side: len(members) for side, members in arm.items()}


def pad_split(path):
    """Does each shoulder pad ride the arm it is strapped to?

    A pad is found by WHERE IT IS, never by the bone it rides. Finding it by its
    weights is circular: a pad that has lost its arm bone would then be invisible
    instead of broken, and that is the fault itself - a whole left pad moved onto
    spine1 has to fail this, not vanish from it. A pad is a plate, not a limb: no
    bigger than a plate, standing wholly outboard of the chest, with its middle
    within PAD_REACH of an upper-arm joint.

    For every pad found it reports three things:

    * the pad's points that take a bone other than that side's upper arm. A rim
      point may carry 1.7% of the forearm from the chain pass, which turns a plate
      by under a degree; more than a few percent is the pad not riding the arm.
    * how far the pieces standing inside the pad travel from it over the pose
      battery, as GROWTH: those pieces stand 1.25 and 2.36 from their plates at
      rest, inside them and out of sight, so only growth says the pad came apart.
    * how far the pad's closest approach to its own sleeve moves. A pad strapped
      to an arm keeps that distance however the arm is posed.

    A side with no pad, or with no sleeve, is a failure and not a skip: a check
    that tested nothing has proved nothing.
    """
    names, first, sib, turns, spots, points, weights, triangles = parse(path)
    worlds, parent = bind_worlds(first, sib, turns, spots)
    pieces = welded_pieces(points, triangles)

    def box(members):
        return [(min(points[i][a] for i in members),
                 max(points[i][a] for i in members)) for a in range(3)]

    def middle(members):
        return [sum(points[i][a] for i in members) / len(members)
                for a in range(3)]

    def dominant(index):
        return names[max(weights[index], key=weights[index].get)]

    def size_of(members):
        extent = box(members)
        return math.dist([extent[a][0] for a in range(3)],
                         [extent[a][1] for a in range(3)])

    # The chest's own half-width, taken from the largest piece that IS the chest:
    # a pad is the plate standing beyond it, while a strap that crosses the
    # shoulder reaches back inside it and is body.
    torso = max((ms for ms in pieces.values()
                 if sum(1 for i in ms if dominant(i).endswith(("spine1", "spine")))
                 * 10 >= len(ms) * 9), key=len, default=[])
    if not torso:
        return None
    half = max(abs(points[i][1]) for i in torso)
    joints = {name.split()[1]: worlds[index][1]
              for index, name in enumerate(names) if name.endswith("upperarm")}
    if not joints:
        return None

    pads = []
    for key, members in pieces.items():
        if (not PAD_POINTS[0] <= len(members) <= PAD_POINTS[1]
                or size_of(members) > PAD_ACROSS):
            continue
        if min(abs(points[i][1]) for i in members) <= half - 0.5:
            continue
        spot = middle(members)
        side = "l" if spot[1] > 0 else "r"
        if side not in joints or math.dist(spot, joints[side]) > PAD_REACH:
            continue
        pads.append((key, members, box(members), side))
    if not pads:
        return None

    # The sleeve each pad is strapped to: the biggest piece on that side whose
    # top reaches the shoulder. Found by position too, so a sleeve that lost its
    # bone is still the thing the pad is measured against.
    sleeves = {}
    for key, members in pieces.items():
        if any(key == pad[0] for pad in pads):
            continue
        left = sum(1 for i in members if points[i][1] > 0)
        right = len(members) - left
        side = ("l" if left * 10 >= len(members) * 9 else
                "r" if right * 10 >= len(members) * 9 else None)
        if side is None or side not in joints:
            continue
        if box(members)[2][1] < joints[side][2] - 12.0:
            continue
        if side not in sleeves or len(members) > len(sleeves[side]):
            sleeves[side] = members

    stuck = []
    for key, members, extent, _side in pads:
        for other, shell in pieces.items():
            if other == key or len(shell) > 400:
                continue
            inside = sum(1 for i in shell
                         if all(extent[a][0] - 0.5 <= points[i][a]
                                <= extent[a][1] + 0.5 for a in range(3)))
            if inside * 10 >= len(shell) * 9:
                stuck.append((key, other, shell))

    strays = 0
    for key, members, _extent, side in pads:
        arm = "bip01 %s upperarm" % side
        strays += sum(1 for i in members if dominant(i) != arm)
    missing = []
    for side in sorted(joints):
        if not any(pad[3] == side for pad in pads):
            missing.append("no shoulder pad on the %s side" % side)
        if side not in sleeves:
            missing.append("no sleeve on the %s side" % side)

    members_of = {key: members for key, members, _e, _s in pads}
    rest = {(key, other): stray_of_pad(points, members_of[key], shell)
            for key, other, shell in stuck}
    seat_rest = {key: nearest_of(points, members_of[key], sleeves[side])
                 for key, members, _e, side in pads if side in sleeves}

    worst, worst_pose = 0.0, None
    seat, seat_pose = 0.0, None
    for pose in BODY_POSES:
        landed = moved_points(names, first, sib, turns, spots, points, weights,
                              more=pose_nodes(names, pose))
        for key, other, shell in stuck:
            growth = stray_of_pad(landed, members_of[key], shell) - rest[(key, other)]
            if growth > worst:
                worst, worst_pose = growth, pose
        for key, members, _extent, side in pads:
            if key not in seat_rest:
                continue
            moved = nearest_of(landed, members, sleeves[side]) - seat_rest[key]
            if moved > seat:
                seat, seat_pose = moved, pose
    return (worst, worst_pose, len(pads), max(rest.values(), default=0.0),
            sum(len(shell) for _k, _o, shell in stuck), strays, seat, seat_pose,
            max(seat_rest.values(), default=0.0), missing)


def collar_control(path, reach=3.0, fewest=30):
    """A collar of the suit stands at each shoulder joint.

    The collar fills the joint a lifted arm opens, and it rides the collar bone
    so the arm swings out of it instead of carrying it away. A build that loses
    it - or that puts it on the ribs, which is what shipped as v266 - passes
    every other check in this file, because nothing else looks at what stands
    at the joint.

    The joint comes from the upper arm node's bind frame, composed out of the
    .jms node block by src/halo_pose.py: the same maths the game applies, not a
    second copy of it. The first version of this check measured the collar to
    the sleeve's nearest point, and a collar at v266's own offset passed it,
    because the sleeve moves wherever the collar does. A node's spot in a .jms
    is a translation in its parent's frame and not a world point, so it cannot
    be compared with a vertex directly; its bind frame can.
    """
    names, first, sib, turns, spots, points, weights, _triangles = parse(path)
    index = {name: k for k, name in enumerate(names)}
    worlds, _parent = bind_worlds(first, sib, turns, spots)
    found = []
    for side in ("l", "r"):
        joint = "bip01 %s upperarm" % side
        collar_bone = index.get("bip01 %s clavicle" % side)
        if joint not in index:
            found.append(("a suit collar stands at the shoulder joint", False,
                          "no %s node in the file" % joint))
            continue
        collar = [k for k, held in enumerate(weights)
                  if max(held, key=lambda node: held[node]) == collar_bone]
        if len(collar) < fewest:
            found.append(("a suit collar stands at the shoulder joint", False,
                          "%s side: %d point(s) ride the collar bone, bar %d"
                          % (side, len(collar), fewest)))
            continue
        middle = [sum(points[k][axis] for k in collar) / len(collar)
                  for axis in range(3)]
        gap = math.dist(middle, worlds[index[joint]][1])
        found.append(("a suit collar stands at the shoulder joint",
                      gap <= reach,
                      "%s side: %d point(s), middle %.2f from the joint (bar %.1f)"
                      % (side, len(collar), gap, reach)))
    return found


def collar_cloth_control(path, bar=0.12):
    """Both collars wear cloth from the same place on the map.

    The collar is the one piece of this model with no texture island of its
    own: its points take their coordinates from the plates around the joint.
    v273 picked the nearest face to each point, which is a coin toss between a
    plate carrying the unit's trim and a plain dark strap - the left shoulder
    came out trimmed, the right plain, and a player sees one shoulder wearing
    something the other is not. v264 showed the same blind spot in the other
    direction with a collar that sampled one black texel.

    The check is the average texture coordinate of each collar: if the two
    shoulders are wearing the same cloth, those averages agree. It measures the
    .jms the game compiles - no render, no eye.
    """
    lines = [line.rstrip("\r\n") for line in open(path, encoding="latin-1")]
    names, first, sib, turns, spots, points, weights, _tris = parse(path)
    index = {name: k for k, name in enumerate(names)}
    head = lines[0].split("\t")
    if len(head) < 3:
        head = lines[0].split()
    count = int(head[2])
    at = 1 + count
    at += 1 + int(lines[at])
    at += 1 + int(lines[at])
    at += 1 + int(lines[at])
    verts = int(lines[at])
    at += 1
    uvs = []
    for k in range(verts):
        field = lines[at + k].split("\t")
        if len(field) < 11:
            field = lines[at + k].split()
        uvs.append((float(field[9]), float(field[10])))
    found = []
    averages = {}
    for side in ("l", "r"):
        bone = index.get("bip01 %s clavicle" % side)
        collar = [k for k, held in enumerate(weights)
                  if max(held, key=lambda node: held[node]) == bone]
        if not collar:
            found.append(("both collars wear cloth from the same place on the map",
                          False, "%s side: no collar points" % side))
            return found
        mean_u = sum(uvs[k][0] % 1.0 for k in collar) / len(collar)
        mean_v = sum(uvs[k][1] % 1.0 for k in collar) / len(collar)
        spread = (sum((uvs[k][0] % 1.0 - mean_u) ** 2
                      + (uvs[k][1] % 1.0 - mean_v) ** 2 for k in collar)
                  / len(collar)) ** 0.5
        averages[side] = (mean_u, mean_v, spread)
    left_u, left_v, left_spread = averages["l"]
    right_u, right_v, right_spread = averages["r"]
    apart = max(abs(left_u - right_u), abs(left_v - right_v))
    uneven = abs(left_spread - right_spread)
    paired = apart <= bar and uneven <= bar
    mapped = left_spread >= 0.05 and right_spread >= 0.05
    found.append(("both collars wear cloth from the same place on the map",
                  paired and mapped,
                  "left %.3f/%.3f spread %.3f, right %.3f/%.3f spread %.3f - "
                  "%.3f apart, %.3f uneven (bar %.2f), spread bar 0.05"
                  % (left_u, left_v, left_spread, right_u, right_v,
                     right_spread, apart, uneven, bar)))
    return found


def controls(path, tolerance=1e-3):
    """Both checks, each one answering pass or fail - never "no data, so fine"."""
    found = []
    still, torn, _sq, _cs, _seen, open_at_rest, widest = measure(path, 0.0, 0.0)
    found.append(("no pose moves nothing", abs(still - 1.0) <= tolerance and torn == 0,
                  "worst x%.7f, %d torn (tolerance %.0e for the file's float32 quaternions)"
                  % (still, torn, tolerance)))
    follow, tested = follow_control(path)
    if follow is None or tested == 0:
        found.append(("the arm's vertices follow the arm", False,
                      "0 bones tested - the control could not run"))
    else:
        found.append(("the arm's vertices follow the arm", follow >= 0.5,
                      "worst bone carries x%.2f of its own travel over %d bones "
                      "(must be at least x0.50)" % (follow, tested)))
    worst, seen = rigid_control(path)
    if seen == 0:
        found.append(("rigid edges keep their length", False,
                      "0 edges tested - the control could not run, so it proves nothing"))
    else:
        found.append(("rigid edges keep their length", worst <= 1.0 + tolerance,
                      "worst x%.7f over %d edges" % (worst, seen)))
    found.extend(collar_control(path))
    found.extend(collar_cloth_control(path))
    return found


def worst_edges(path, shoulder, elbow, count=8):
    """Where the worst stretching is, so a fix can be aimed rather than guessed."""
    names, first, sib, turns, spots, points, weights, triangles = parse(path)
    worlds, parent = bind_worlds(first, sib, turns, spots)
    global first_of, sibling_of
    first_of, sibling_of = first, sib
    posed = posed_worlds(worlds, parent, turns, spots, names, shoulder, elbow)
    shift = []
    for index in range(len(names)):
        posed_r, posed_t = posed[index]
        back = inverse(worlds[index])
        shift.append((product(posed_r, back[0]),
                      tuple(posed_t[a] + carried(posed_r, back[1])[a] for a in range(3))))
    moved = []
    for point, ride in zip(points, weights):
        total = (0.0, 0.0, 0.0)
        for node, share in ride.items():
            rotation, spot = shift[node]
            turned = carried(rotation, point)
            total = tuple(total[a] + share * (turned[a] + spot[a]) for a in range(3))
        moved.append(total)
    edges = set()
    for a, b, c in triangles:
        for x, y in ((a, b), (b, c), (c, a)):
            edges.add((x, y) if x < y else (y, x))
    ranked = []
    for a, b in edges:
        was = math.dist(points[a], points[b])
        if was < 0.2:
            continue
        ranked.append((math.dist(moved[a], moved[b]) / was, a, b, was))
    ranked.sort(reverse=True)
    print("  worst edges at shoulder %d elbow %d" % (shoulder, elbow))
    for ratio, a, b, was in ranked[:count]:
        one = max(weights[a], key=weights[a].get)
        two = max(weights[b], key=weights[b].get)
        print("    x%.2f  %-18s %-18s  length %.3f -> %.3f  y %.2f"
              % (ratio, names[one], names[two], was, was * ratio,
                 (points[a][2] + points[b][2]) / 2.0))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        print("needs a compiled .jms to measure: without one there is nothing to "
              "say about a file, so this is a skip (exit 2), not a pass.")
        raise SystemExit(2)
    path = sys.argv[1]
    print("halo skinning: %s" % path.split("/")[-1])
    failed = 0
    for name, ok, detail in controls(path):
        print("  %s %s - %s" % ("PASS" if ok else "FAIL", name, detail))
        failed += 0 if ok else 1
    if failed:
        print("  the deformer is not trustworthy: %d control(s) failed" % failed)
        raise SystemExit(1)
    if len(sys.argv) > 2 and sys.argv[2] == "where":
        for shoulder, elbow in POSES[1:3]:
            worst_edges(path, shoulder, elbow)
    # The joints an animation bends that the arm poses never touched. This is the
    # section that answers the game rather than the shoulder: the run, the walk,
    # the crouch and the turn are hips, knees, ankles, spine and neck.
    names = parse(path)[0]
    worst_all, worst_pose, torn_all = 0.0, None, 0
    for pose in BODY_POSES:
        stretch, torn, _sq, _cs, _n, _g, _w = measure(
            path, 0.0, 0.0, more=pose_nodes(names, pose))
        if stretch > worst_all:
            worst_all, worst_pose = stretch, pose
        torn_all += torn
    # The floor is geometry: Halo's hip sits at the same height as its pelvis and
    # its knee 0.15 m from this avatar's at every scale the model can take, so a
    # 90 degree knee must stretch the band between them.
    body_ok = worst_all <= BODY_STRETCH_BAR and torn_all <= BODY_TORN_BAR
    print("  %s every joint an animation bends - worst x%.2f at %s, %d torn "
          "(of %d poses)"
          % ("PASS" if body_ok else "FAIL", worst_all,
             describe_pose(worst_pose) if worst_pose else "-", torn_all,
             len(BODY_POSES)))
    failed += 0 if body_ok else 1
    gap = piece_gap(path)
    if gap is None:
        print("  FAIL no piece leaves the model - the file has one piece, so "
              "the check tested nothing")
        failed += 1
    else:
        worst_gap, gap_pose, pieces, rest_gap = gap
        piece_ok = worst_gap <= PIECE_GAP_BAR
        print("  %s no piece leaves the model - %d pieces, gap x%.2f at rest, "
              "worst x%.2f at %s (bar x%.2f)"
              % ("PASS" if piece_ok else "FAIL", pieces, rest_gap, worst_gap,
                 describe_pose(gap_pose) if gap_pose else "-", PIECE_GAP_BAR))
        failed += 0 if piece_ok else 1
    armour = body_on_arm(path)
    if armour is None:
        print("  FAIL body armour stays on the body - no arm geometry found in "
              "this file, so the check tested nothing")
        failed += 1
    else:
        on_arm, off_arm, sizes = armour
        armour_ok = on_arm == 0 and off_arm == 0
        print("  %s body armour stays on the body - %d point(s) of body riding "
              "an arm, %d point(s) of an arm riding the body; the arms' own "
              "geometry is %s point(s) (bar 0)"
              % ("PASS" if armour_ok else "FAIL", on_arm, off_arm,
                 " + ".join("%d %s" % (sizes[side], side) for side in sorted(sizes))))
        failed += 0 if armour_ok else 1
    pad = pad_split(path)
    if pad is None:
        print("  FAIL each shoulder pad rides its arm - no pad found in this "
              "file, so the check tested nothing")
        failed += 1
    else:
        (split, split_pose, pad_count, rest_split, bits, strays,
         seat, seat_pose, seat_rest, missing) = pad
        pad_ok = (split <= PAD_SPLIT_BAR and seat <= PAD_SPLIT_BAR
                  and strays == 0 and not missing)
        if missing:
            inside = "; ".join(missing)
        elif bits:
            inside = ("the pieces standing inside grow %.2f from their pad at "
                      "%s (rest %.2f)"
                      % (split, describe_pose(split_pose) if split_pose else "rest",
                         rest_split))
        else:
            inside = "no piece is left standing inside"
        print("  %s each shoulder pad rides its arm - %d pad(s), %d of their "
              "points take another bone, %d piece(s) inside; %s; the pad leaves "
              "its sleeve by %.2f at %s (rest %.2f); bar %.2f"
              % ("PASS" if pad_ok else "FAIL", pad_count, strays, bits, inside,
                 seat, describe_pose(seat_pose) if seat_pose else "rest",
                 seat_rest, PAD_SPLIT_BAR))
        failed += 0 if pad_ok else 1
    for shoulder, elbow in POSES:
        stretch, torn, squash, squashed, count, gaps, widest = measure(path, shoulder, elbow)
        seam_ok = widest <= SEAM_OPEN_BAR
        print("  %s shoulder %3d elbow %3d -> stretch worst x%.2f, %d torn; "
              "squash worst x%.2f, %d collapsed  (of %d edges); "
              "%d seams open, widest %.4f (bar %.2f)"
              % ("PASS" if seam_ok else "FAIL", shoulder, elbow, stretch, torn,
                 squash, squashed, count, gaps, widest, SEAM_OPEN_BAR))
        failed += 0 if seam_ok else 1
    # A printed FAIL that leaves the exit status at zero is not a check: it is a
    # note. v258 was shipped on a run that printed PASS, and the knee had been
    # printing FAIL into a green exit for builds before it - which is exactly how
    # "get the number under the bar" came to look like progress.
    raise SystemExit(1 if failed else 0)
