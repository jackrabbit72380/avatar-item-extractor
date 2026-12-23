#!/usr/bin/env python3
"""The texture coordinates of the compiled .jms: on the sheet, and on the texels.

Usage:
    python3 tools/test_uvw.py "<item> superhigh.jms"

Why this exists. Halo CE's gbxmodel vertex stores one texture coordinate - u, v
and a w that is always zero - and tool.exe compiles whatever is written there
without a word. A coordinate that leaves the sheet wraps round the atlas and
draws another panel's paint; a face whose corners lie on one line of the sheet
draws a single stretched row or column; a face still on (0, 0) draws the atlas
corner as a flat patch. All three have shipped: v352 fixed two chest texels
that read the wrong island, and v354 still had 28 filled border caps whose UVW
ran off the edge of the sheet (86 corners, up to u 1.018, v 1.072) and 8
zero-area triangles in the band that closes the right thigh's opening - not in
a cap. v355 keeps every filled cap on the sheet and lays that band beside its
rim's column. v356 lays out the item's own 422 collapsed triangles on the base
map (844 with both windings) as thin strips beside their own line, and the
first-person arms share the item's gloves, so both now carry none; the
avatar's face sheet is not the item's and keeps its 506. v357 leaves out the
border-cap triangles that lay on a triangle the model already had (coincident
triangles, which tool.exe refuses); the zero-area counts, the sheet bounds and
the chest texels are unchanged from v356. v358 writes the first-person arms'
.jms into fp\\models again and leaves every coordinate as v357's.

What is asserted on the biped model:

  * every corner carries w = 0 and finite u, v;
  * every corner lies on the sheet, 0..1 (to 1e-4 for six-decimal rounding);
  * no face has all three corners on the atlas corner (0, 0);
  * zero-area UV triangles never exceed the bar: none on the base map or the
    body sheet, and 506 on the face sheet (the avatar's head, both windings),
    which is not the item's;
  * the chest keeps the texels the container's own sheet gives it (v371):
    the UVs are the container's own base-map layout (UV set 0, raw range
    u -3.63..3.96, v -3.00..4.63 on the 256x128 sheet) wrapped into 0..1 by
    whole tiles; no triangle crosses a tile edge, so the wrap samples the same
    texel. All 100 faces of the chest front (x > 3.2, |y| < 3.2, 48 < z <
    54.5) have every corner inside one of the two patches they are painted on:
    the 60 plate faces in px 93..125, rows 0..48 (measured u 0.3682..0.4824,
    v 0.6348..0.9888; mean paint 0.32 0.30 0.22, olive) and the 40 inset and
    vent faces in px 181..245, rows 53..101 (measured u 0.7109..0.9512,     v 0.2222..0.5781). The 8 sternum-shield faces (16 triangles with both
    windings) sit on the window's plain grey block, px 232..245, rows 66..88
    (every texel 0.44..0.48, channel spread 0.03 or less), not on the creased
    window px 220..244, rows 65..99 they read from v371 to v372 (its dark
    frame, shaded rows and diagonal crease drew the shield as a torn grey
    patch; v373 moves them). No face reads the v352 atlas boxes
    (GREY, OLIVE, FAN_CORNER) any more - that atlas is the avatar's, not the
    item's, and the biped reads the container sheet again (v352..v369:
    12/6/10). v370 tested UV set 1, the front projection, which is not the
    base map's layout at all.

On the first-person arms model (37 nodes, one material) the same slot rules
hold and the zero-area count is pinned to none - the arms share the item's
gloves, so v356's layout reaches them too.

Exit 2 means "no compiled model given": test_all.py counts that as a skip.
"""

import math
import sys

# Measured bars, faces with both windings. The item's own 422 collapsed base-map
# triangles (844 with both windings) are laid out since v356, and the
# first-person arms share them, so both bars are 0; the avatar's head is the
# only source left, 253 triangles (506 with both windings).
ZERO_UV_BIPED = (("base map", 0), ("face", 506), ("body", 0))
ZERO_UV_ARMS = 0

# The container's own sheet (256x128) is the biped's texture since v370, and
# since v371 it is read with the container's own UV layout (set 0, wrapped
# into 0..1 by whole tiles); the 1024 atlas v352..v369 sampled is the avatar's
# and is no longer written. The front chest (x > 3.2, |y| < 3.2, 48 < z <
# 54.5, 100 faces) is painted on two patches of that sheet: the olive plate
# (measured, 60 faces, every corner in px 93..125, rows 0..48) and the inset
# and vents (measured, 40 faces, every corner in px 181..245, rows 53..101).
# The sternum panel (13 faces, 16 triangles, both windings: the 8 grey-shield
# faces, the 4 fan faces under them and the 6-gon cap behind them) reads the
# sheet's own shield patch upright and mirrored about the grey window's centre
# column since v375: the grey window is px 231..250, rows 64..90 (centre column
# 240.5), the dark frame px 229..230 and 250..251, the olive bezel px 218..228
# with its dark outline (218) and highlight (219), the top bezel rows 53..61
# with the dark top frame line row 62, the flat dark bottom line row 91, the
# shadow rows 92..96 and the olive rows 97..99. The 8 shield faces are laid on
# px 220.6..240.5, rows 53.7..94.45, and their centre-line corners (y = 0)
# stand on the window's centre column at the rows below; the window's rows
# 64..90 sit above the flat dark line row 91 at z 51.0, and the top rivets
# (rows 55..62) stand whole on the top bezel. Since v377 the 5 fan faces under
# them are laid on the bezel's own round bottom rivet column (rivet px 221..227,
# rows 92..97): px 219.45..228.5, rows 86.75..97.45, their centre-line corners
# on px 228.5 at the rows below, the rivet at |y| 0.70, z 50.15. v376 laid the
# fan on px 218.6..229.3, rows 85.27..98.51 (the dark frame column in its
# middle, the grey ending on the V crease); v375 laid it on the window's own
# column (rows 88.5..96.5), which read the near-black row 91 and the shadowed
# rows 92..96 as a dark speckled wedge under the grey. v373/v374 stretched the
# window's plain grey block (px 232..245, rows 66..88) over the 8 shield faces
# alone - a flat-topped pale shield with no bezel - and v371/v372 laid them on
# the whole creased window. v370 pinned px 110..136, rows 51..66, which was UV
# set 1 - the front projection - not the base map's layout. The v352 atlas
# boxes (atlas x, row -> u, v) must read nothing: on the container sheet they
# fall on other panels' paint.
CHEST_PLATE = (93.0 / 256.0, 125.0 / 256.0,
               1.0 - 48.0 / 128.0, 1.0)
CHEST_INSET = (181.0 / 256.0, 245.0 / 256.0,
               1.0 - 101.0 / 128.0, 1.0 - 53.0 / 128.0)
SHIELD_PANEL = (220.6 / 256.0, 240.5 / 256.0,
                1.0 - 94.45 / 128.0, 1.0 - 53.7 / 128.0)
SHIELD_FAN_PANEL = (219.45 / 256.0, 228.5 / 256.0,
                    1.0 - 97.45 / 128.0, 1.0 - 86.75 / 128.0)
# (z, axis px, row): the panel's centre-line corners, y = 0.
SHIELD_PINS = ((54.618, 240.5, 53.7846), (52.159, 240.5, 79.1123),
               (50.673, 240.5, 94.4181), (50.673, 228.5, 90.016),
               (49.760, 228.5, 97.32))
CHEST_BOX = (3.2, 3.2, 48.0, 54.5)        # x > 3.2, |y| < 3.2, z between
CHEST_FACES = 100
CHEST_PLATE_FACES = 60
CHEST_INSET_FACES = 40
SHIELD_FACES = 16                         # 8 shield triangles, both windings
SHIELD_FAN_FACES = 16                     # 4 fan triangles + the 6-gon cap, both windings
GREY = (1000.0 / 1024.0, 1021.0 / 1024.0,
        1.0 - 452.0 / 1024.0, 1.0 - 374.0 / 1024.0)
OLIVE = (792.0 / 1024.0, 816.0 / 1024.0,
         1.0 - 496.0 / 1024.0, 1.0 - 454.0 / 1024.0)
FAN_CORNER = (1004.0 / 1024.0, 1.0 - 873.0 / 1024.0)
ATLAS_FACES = 0


def read_jms(path):
    """The texture coordinate slot and the faces of one .jms, by its counts."""
    lines = [line.rstrip("\r\n") for line in open(path, encoding="latin-1")]
    at = 0
    head = lines[at].split("\t")
    at += 1
    if len(head) != 3 or head[0] != "8200":
        raise ValueError("not a .jms: header is %r" % (lines[0][:40],))
    nodes = int(head[2])
    at += nodes
    count = int(lines[at])
    at += 1
    materials = [lines[at + k].split("\t")[0].lower() for k in range(count)]
    at += count
    at += 1 + int(lines[at])                  # markers
    at += 1 + int(lines[at])                  # regions
    count = int(lines[at])
    at += 1
    uvs, points, w_bad, not_finite = [], [], 0, 0
    for k in range(count):
        parts = lines[at + k].split("\t")
        points.append((float(parts[1]), float(parts[2]), float(parts[3])))
        u, v, w = float(parts[9]), float(parts[10]), float(parts[11])
        if w != 0.0:
            w_bad += 1
        if not (math.isfinite(u) and math.isfinite(v)):
            not_finite += 1
        uvs.append((u, v))
    at += count
    count = int(lines[at])
    at += 1
    faces = []
    for k in range(count):
        parts = lines[at + k].split("\t")
        faces.append((int(parts[1]),
                      int(parts[2]), int(parts[3]), int(parts[4])))
    return nodes, materials, uvs, points, w_bad, not_finite, faces


def uv_area(a, b, c):
    return abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))


def inside(point, box, slack=0.002):
    u0, u1, v0, v1 = box
    return u0 - slack <= point[0] <= u1 + slack and v0 - slack <= point[1] <= v1 + slack


def check(path):
    nodes, materials, uvs, points, w_bad, not_finite, faces = read_jms(path)
    failed = 0

    def report(ok, name, detail):
        nonlocal failed
        print("  %s %s - %s" % ("PASS" if ok else "FAIL", name, detail))
        failed += 0 if ok else 1

    report(w_bad == 0 and not_finite == 0,
           "every corner has w = 0 and finite u, v",
           "%d corners, %d with w != 0, %d not finite"
           % (len(uvs), w_bad, not_finite))

    outside = worst = 0
    for u, v in uvs:
        over = max(-u, u - 1.0, -v, v - 1.0, 0.0)
        if over > 1e-4:
            outside += 1
            worst = max(worst, over)
    report(outside == 0, "every corner lies on the sheet 0..1",
           "%d of %d outside%s"
           % (outside, len(uvs), "" if not outside else ", worst %.4f" % worst))

    on_corner = sum(1 for _s, a, b, c in faces
                    if all(abs(uvs[j][0]) <= 1e-6 and abs(uvs[j][1]) <= 1e-6
                           for j in (a, b, c)))
    report(on_corner == 0, "no face sits on the atlas corner (0,0)",
           "%d of %d faces" % (on_corner, len(faces)))

    zero = {}
    for shader, a, b, c in faces:
        if uv_area(uvs[a], uvs[b], uvs[c]) <= 1e-12:
            zero[shader] = zero.get(shader, 0) + 1
    if nodes == 37 or "face" not in " ".join(materials):
        allowance = ZERO_UV_ARMS
        count = sum(zero.values())
        report(count <= allowance,
               "zero-area UV triangles stay within the bar",
               "%d faces (bar %d)" % (count, allowance))
    else:
        parts, ok = [], True
        for tail, allowance in ZERO_UV_BIPED:
            count = sum(number for shader, number in zero.items()
                        if materials[shader].endswith(" " + tail))
            parts.append("%s %d (bar %d)" % (tail, count, allowance))
            ok = ok and count <= allowance
        report(ok, "zero-area UV triangles stay within the bar",
               "; ".join(parts))

        atlas = sum(1 for _s, a, b, c in faces
                    if all(inside(uvs[j], GREY) for j in (a, b, c))
                    or all(inside(uvs[j], OLIVE) for j in (a, b, c))
                    or any(abs(uvs[j][0] - FAN_CORNER[0]) < 1e-5
                           and abs(uvs[j][1] - FAN_CORNER[1]) < 1e-5
                           for j in (a, b, c)))
        report(atlas == ATLAS_FACES,
               "the chest reads the container sheet, not the avatar's atlas",
               "%d face(s) on the v352 atlas boxes (expected %d; 12/6/10 before "
               "v370)" % (atlas, ATLAS_FACES))
        front = in_plate = in_inset = shield = fan = 0
        centre = []
        for _s, a, b, c in faces:
            middle = [sum(points[j][axis] for j in (a, b, c)) / 3.0
                      for axis in range(3)]
            if not (middle[0] > CHEST_BOX[0] and abs(middle[1]) < CHEST_BOX[1]
                    and CHEST_BOX[2] < middle[2] < CHEST_BOX[3]):
                continue
            front += 1
            if all(inside(uvs[j], CHEST_PLATE) for j in (a, b, c)):
                in_plate += 1
            elif all(inside(uvs[j], CHEST_INSET) for j in (a, b, c)):
                in_inset += 1
            if all(inside(uvs[j], SHIELD_PANEL, slack=0.0005) for j in (a, b, c)):
                shield += 1
                for j in (a, b, c):
                    if abs(points[j][1]) < 0.002:
                        centre.append((points[j][2], uvs[j][0], uvs[j][1]))
            elif all(inside(uvs[j], SHIELD_FAN_PANEL, slack=0.0005) for j in (a, b, c)):
                fan += 1
                for j in (a, b, c):
                    if abs(points[j][1]) < 0.002:
                        centre.append((points[j][2], uvs[j][0], uvs[j][1]))
        report(front == CHEST_FACES and in_plate == CHEST_PLATE_FACES
               and in_inset == CHEST_INSET_FACES,
               "the chest front reads the container's own plate and inset paint",
               "%d of %d chest face(s): %d in the plate patch (expected %d), "
               "%d in the inset patch (expected %d), %d elsewhere"
               % (in_plate + in_inset, front, in_plate, CHEST_PLATE_FACES,
                  in_inset, CHEST_INSET_FACES,
                  front - in_plate - in_inset))
        hits = 0
        worst = 0.0
        missing = []
        for z, axis, row in SHIELD_PINS:
            want_u = axis / 256.0
            want_v = 1.0 - row / 128.0
            near = [corner for corner in centre
                    if abs(corner[0] - z) < 0.01
                    and abs(corner[1] - want_u) < 0.02]
            if not near:
                missing.append("z %.3f at px %.1f" % (z, axis))
                continue
            hits += 1
            for _z, u, v in near:
                worst = max(worst, abs(u - want_u), abs(v - want_v))
        report(shield == SHIELD_FACES and fan == SHIELD_FAN_FACES
               and hits == len(SHIELD_PINS) and worst < 2e-4,
               "the sternum panel reads the container's own shield patch, "
               "upright and centred, its fan on the bottom rivet column",
               "%d of %d shield triangle(s) inside px 220.6..240.5, rows "
               "53.7..94.45 (expected %d); %d of %d fan triangle(s) inside px "
               "219.45..228.5, rows 86.75..97.45 (expected %d); %d of %d "
               "centre-line corners on their pinned column and row, worst "
               "error %.5f%s"
               % (shield, SHIELD_FACES, SHIELD_FACES, fan,
                  SHIELD_FAN_FACES, SHIELD_FAN_FACES, hits,
                  len(SHIELD_PINS), worst,
                  (" missing " + ", ".join(missing)) if missing else ""))

    print("  corners %d, faces %d, materials %d, nodes %d"
          % (len(uvs), len(faces), len(materials), nodes))
    return failed


def main(argv):
    if not argv:
        print(__doc__)
        print("needs a compiled .jms to measure: without one there is nothing to "
              "say about a file, so this is a skip (exit 2), not a pass.")
        return 2
    ok = True
    for path in argv:
        print("uvw: %s" % path.split("/")[-1])
        try:
            failed = check(path)
        except (OSError, ValueError, IndexError) as error:
            print("  FAIL cannot read the file - %s" % error)
            failed = 1
        if failed:
            print("  %d UVW check(s) failed" % failed)
            ok = False
        else:
            print("  PASS: the UVW stays on the sheet and the chest reads its "
                  "measured texels")
        print("")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
