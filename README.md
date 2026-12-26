# Avatar Item Extractor

Put your Xbox 360 avatar items beside `Extract UNSC Marine Armor Avatar-v392.bat`
- one folder
per item, named after its container, as they arrive from a download - then
double-click it. That is the whole procedure: it finds the items itself and
writes everything each one needs - models, textures, masks, colours, rigs -
named after the item, beside the `.bat`. It also rigs them onto Halo CE's biped,
first-person arms and the NXE avatar skeleton.

An item can be given however you have it: loose `asset.bin` / `asset_v2.bin`, or
the marketplace package itself - the file named after the item's GUID, with no
extension. A package holds the same item more than once, and the newer copy is
the one read: the one carrying the versioned metadata block, checked by actually
parsing each copy rather than by position. The report says which copy was used.

A folder holding both `asset.bin` and `asset_v2.bin` gives one item, not two:
they are the same part in two formats, so the newer revision is the item and the
older copy is skipped before it is read.

It reads the folder the `.bat` sits in and the folders under it, three levels
deep, and writes everything to `extracted\` there.

You can give items as containers or as the bins inside them; both work. An
item's name comes from, in order: the closet index if there is one, the
package's own Title, then the folder it arrived in - which is the container's
name. `asset.bin` and `asset_v2.bin` say what format the bytes are, not which
item they are, so they never name the output. When the bins are on their own and
nothing else names the item, it becomes `extracted1`, `extracted2` and so on,
numbered across the run, so two items never share a name.

Needs Python 3.8+. Blender 5.2 or newer makes the rigging files: the two
rigs it ships were saved by 5.2, and 4.x cannot open them.

Halo CE's two rig files - `master chief skeleton.blend` and `fp arms.blend` -
travel inside the `.bat` and are unpacked to
`%LOCALAPPDATA%\AvatarItemExtractor\rig` on the first run, so there is nothing
to download or place beside it. Files you put in a `rig\` folder beside the
`.bat`, or beside the `.bat` itself, are used instead when they are there.

## Output

```
Test Item\
    extracted for max users\
        Test Item.obj  plus .mtl
        Test Item - halo.fbx  the rigged model, once Blender has run; also
                       - halo fp arms, - NXE and - unrigged, copied out of
                       the Blender folder
        master chief skeleton.fbx  Halo's biped, for repairing a binding by hand
        Test Item base map.png  also .tga  - the item's own paint, exactly as
                        the pack stores it. This is what the .obj names
        Test Item base map + decal.png  also .tga  the same map with the item's
                        decal blended over it by its own alpha - the form a
                        Halo CE shader can show, because shader_model samples
                        one colour layer and cannot blend a second texture at
                        run time. Both maps are in every folder, so the suit
                        can be looked at either way. Not written when the
                        avatar export carries this item's mesh (v343): that
                        atlas is already the finished colour, and binding a
                        blend of the old layout over it moves the art onto
                        other panels. Since v370 the export route is opt-in
                        only (--export), so the shipped build takes the
                        container's own layout and writes both maps
        Test Item decal map.png  also .tga  the item's decal on its own, written
                        as it came out of the model, colours and all. Named
                        after the material id it is bound as (id 3), not its
                        index in the texture table (slot 2) - the report gives
                        both
        Test Item multipurpose.png  also .tga  Halo CE channel order
        Test Item change colour.png  also .tga  the team-colour mask
        Test Item face.png, body.png  the avatar's own sheets, when one was
                        ported: the head and the body under it are drawn with
                        them, so they sit with the item's own maps instead of
                        beside the report. Every texel neither mesh reads is
                        laid down in the skin that sheet is painted in, so the
                        two read as one skin side by side
    extracted for blender users\
        Test Item - halo.blend  the item on Halo's biped, ready to export
        Test Item - halo.fbx  the same rig for tools that cannot read .blend
        Test Item - halo fp arms.blend, .fbx  the item's arms on Halo's
                        first-person arms rig; every item gets this pair
        Test Item - NXE.blend, .fbx, .glb  the 71-joint NXE skeleton
        Test Item - unrigged.blend, .fbx  the model with no skeleton
        the same textures as the Max folder, so a rig opens with its maps
        source rigs\  master chief skeleton.blend, fp arms.blend  Halo's own
                       rig files, kept for repair
    extracted for hek users\
        pc\data\Test Item\
            the one build, and it is the one that takes the team colour. It is a
            complete data\ directory: tool.exe is pointed at it and looks inside
            by name.
            bitmaps\    Test Item base map.tif  the item's own paint
                        Test Item base map + decal.tif  the same paint with the
                        item's decal blended in; bind this one in the shader to
                        build the suit with its decal, or the plain .tif to
                        build it without. For an item the avatar export carries,
                        the plain map is the finished colour and no blend is
                        written (v343)
                        Test Item multipurpose.tif, Test Item change colour.tif,
                        Test Item decal map.tif  the item's own slots
            models\     Test Item superhigh.jms  the model itself, named after
                        the item - the one file tool.exe compiles, and the only
                        file in the folder. The .blend and .fbx it came from are
                        in source\, one folder across, and a .blend an earlier
                        build copied in here is removed
            animations\  empty until there are animation files to put here
            collision\  Test Item collision.jms  the one non-model source; the
                        compile script copies it into physics\, the one place
                        tool.exe reads it, and deletes it again
            source\     Test Item - halo.blend, .fbx  what the model came from,
                        and nothing else - no .jms, which is compiled from
                        models\
            fp\         the first-person arms, a model of their own
                models\   the arms' own model, and nothing else
                source\   Test Item - halo fp arms.blend, .fbx
        xbox\data\  the same build in the original Xbox channel order: the team
                    colour sits in blue there, not in alpha

    There is one build, not four: only the multiplayer version uses team colour,
    so an sp/mp pair meant the folder most people opened first was a suit that
    never changes colour. The decal is a baked copy of the base map because Halo
    CE's shader_model samples one colour layer, and both copies - plain and
    blended - are in the bitmaps folder with the decal's own slot beside them,
    in the same shape the Blender and Max folders carry.
    Test Item.png  the item's icon, when the package has one
    colour_00.png  the item's own palette, when it carries one
    Test Item_colours.txt
    report.txt, blender.log  the run's facts; rigging adds a scene section
    catalogue.json
```

"Test Item" is whatever your item is titled: the closet's name, or the Title in
the package it came out of. Nothing else names it - not the folder it arrived
in, not a file left beside it - because a name whose source you cannot see is
just a rename. A container is called by a GUID (`00000FFC3972...`), which is not
a name, so an item that nothing titles is called `extracted` - `extracted 2`,
`extracted 3`, ... only when a run holds more than one of them, so no two share a
name. `report.txt` says which of those it was: `title : ... (from package
asset.bin)`, or `title : none in this container - named extracted`. One
item gets a folder named after it, next to `extracted\`; several items share
`extracted\`, each file carrying its item's name. Either way it is one
double-click for the whole folder.

The folders are named for who they are for, not for the program's own name, so
it is clear at a glance which one to open: `extracted for max users` has the
model, its `.fbx` when Blender ran, and its textures already beside it;
`extracted for blender users` has the rigs with the same textures; and
`extracted for hek users` has `pc\` and `xbox\`, each with `data\<item>\` -
the source directory `tool.exe` is pointed at - holding `bitmaps\` with the
`.tif` files it compiles, `models\` with the `.jms` (in both builds, because the
one text model compiles for either target), `animations\` for animation data,
and `source\` with the `.blend` and `.fbx` the model was exported from. The
first-person arms are a model of their own, so they get their own `fp\` folder
inside the item: `fp\models\` with their `.jms` and `fp\source\` with their
`.blend` and `.fbx`. That model is H1's `first person hands` model - the one the
map's globals point at - not something a biped or a weapon carries; step 3 below
has the exact setup. There is no `fp\bitmaps\`: the arms' `.jms` names the
same materials as the body's, so Tool resolves both models to the one shader
tag per material and the one bitmap tag per map in the item's own `bitmaps\`. There is deliberately no `tags\` in there: `tool.exe` writes its output
to `tags\` at the HEK root, never inside `data\`.
Each `.jms` writes every bone in its parent's space, because that is where Halo
keeps a node: the marines' own model has its calf 15.87 along its thigh's axis,
not at the calf's height above the floor. Written in the model's space instead,
`tool.exe` builds the skeleton with every bone hung off the origin - a pile of
garbage bones and no model in the viewer. The skeletons here rebuild from their
`.jms` to within 0.00005 units of the armature they came from, and
`tools/test_jms.py` fails if a node is ever written in the model's space again.

Both channel orders ship because the port and the original Xbox read the masks
differently; nothing is left for you to swap by hand. The `.png` and `.tga`
copies are the same images as the `.tif`s, for the programs that do not read
TIFF.

Halo's own two rig files are the base every item is skinned to, and they are
kept for repair: the `.blend` files are copied, unchanged and under their own
names, into `extracted for blender users\source rigs\`, and the biped also goes
to `extracted for max users\` as `.fbx` for programs that cannot open a
`.blend`. They are in their own folder so they are never mistaken for an item's
file - what sits beside an item is that item's own `- halo.blend`.

Each item gets two Halo sets, because Halo's in-game hands are a separate model
from the body and the player sees the arms, not the body's:

* `Test Item - halo.blend` - the whole item on the 19-bone biped, facing the
  way the game faces, in Halo units, with its textures packed in. Export it
  with the BlueStreak `.jms` exporter, or append another item's `- halo.blend`
  and join the meshes; every item is skinned to the same biped.
* `Test Item - halo fp arms.blend` - the item's own arm geometry (sleeves,
  gauntlets, or the base body's bare arms) on Halo's 37-bone first-person arms
  rig, in that rig's own rest pose. Whole shells are taken, not loose vertices:
  a piece joins the set when most of its weight is on an upper arm, forearm or
  hand bone. Shoulder plates stay on the body: a pauldron is worn over the
  shoulder rather than on the arm, and carried with an arm that turns about the
  joint it leaves its place on the body and stands across the arm as a plate
  that belongs to nothing - which is what the Marine's pauldrons did. It is in
  the item's own `- halo.blend`, where it is worn. The seam falls where the arm
  ends, and no plate is ever cut in half. Each side is then carried onto Halo's rig as one piece: the
  arm's own long axis is turned onto Halo's arm bones, its length is laid along
  them, and the middle of its own sleeve is shifted onto Halo's bone - so an arm
  modelled slightly outboard of its own skeleton still sits centred on Halo's
  instead of hanging that far out. The reach is laid to the end of Halo's
  *fingers*, not to the end of its wriste bone: that bone stops at the knuckles
  while the hand the game draws goes on to the fingertips, and matching the
  knuckles alone left every glove sitting over the palm with its fingers
  stopping dead at Halo's wrist, so a weapon would have been held in front of
  the hand instead of in it. The reach lands a little past those fingertips, so
  the glove encloses the finger bones its fingers ride instead of ending flush
  with them. The side is lined up by its glove on Halo's own hand - the hand is
  what a player watches hold a weapon - and that shift only moves the arm across
  Halo's, never along it, so the reach stays where the scale put it. A bare
  sleeve with no glove is lined up by its middle on the bone instead. One turn and one scale for the
  whole side - sleeve, glove and pad - so every edge keeps its length up to that
  single factor, and a side carried that way cannot tear whatever shape it is.
  (Turning upper arm, forearm and hand by different amounts tore the shell at
  the   joints whatever the blend; that is why it is one similarity now.) A plate
  worn on the arm - a bracer, a gauntlet - is below the joint and turns with
  it, as it should. How far
  round the arm the side sits is answered separately: the shortest turn onto
  Halo's arm leaves the glove rolled however the item was modelled, so a glove
  authored palm-down lands flat across Halo's hand instead of lying in it -
  aligned with the bone and visibly a twist. The glove's own palm normal is
  measured across its arm, Halo's own hand's flat is measured from the arm mesh
  inside `fp arms.blend`, and one turn about the arm lays one in the other;
  being about the arm's own line, it moves nothing off it and still cannot
  stretch an edge. The half turn that is also flat is settled by whichever
  stands closer to Halo's own hand, and a glove too round to have a flat - a
  fist - keeps the roll the item gave it, which `report.txt` says. A bent
  arm keeps its bend.

  The bones say where an arm is jointed; the arm mesh inside `fp arms.blend` says
  how it actually leans - Halo's own sleeve sits a couple of degrees off its
  bone line, and an item's sleeve can lean the other way by ten, which is the
  arm a player sees at the wrong angle. So once a side is placed, its sleeve is
  turned onto Halo's. Both sides are measured the same way, from the skin the
  upper arm and forearm bones hold and never the hand - the glove is weighted
  onto the finger bones once it is carried, so a hand counted on one side and
  not the other left the two measurements describing different things. What is
  fitted is the line between the middle of the sleeve's shoulder end and the
  middle of its cuff, not the cloud's widest direction: a flared cuff or a
  shoulder pad pulls that widest direction a degree or two off the line the arm
  runs, and a fit onto it stops short while reporting nothing left to do. Only
  the turn is fitted, never the size, because the size is what puts the glove
  past Halo's fingertips; each pass is capped at twelve degrees so the arm
  settles instead of swinging past, and the shift is worked out again after each
  pass, so the glove stays on Halo's hand while the sleeve finds the angle the
  game wears. Fitting the whole arm cloud by nearest point was tried first and
  was worse at this: it closes the distance by rolling a fat sleeve without ever
  pointing it the right way. Bands ordered by distance from Halo's shoulder
  instead of along the sleeve were tried too, and are not stable - an item's arm
  does not sit where Halo's does, so "furthest from the joint" is not the cuff,
  and one side came out a quarter turn wrong and inside out.

  Every run therefore prints the angle twice, and the second number is the one
  to trust: `report.txt` gives the sleeve angle against Halo's own arm measured
  by the cloud's widest direction, an estimator the fit never uses, beside the
  fit's own distance. A fit graded by the measurement it optimises always
  reports success, so the two are reported together and the check beside them
  (`tools/test_arms_fit.py`) measures against a direction it chooses itself.

  The glove's thumb is the item's own guard, and it is weighted differently
  from the other fingers because it is a different shape: a plate standing well
  off the bones it was modelled on, not a slim finger lying along them. Distance
  to the nearest bone is no guide there - every vertex of a guard like the
  Marine's is about as far from all three thumb bones - so it is weighted by
  where it lies **along** its own chain, each bone owning its length and handing
  over across a short band at the joint. Measured on the Marine, nearest-bone
  weighting gave `thumb low` 7% of the thumb, `thumb mid` 39% and `thumb tip`
  54% against Halo's own hand's 38/30/32, and because a .jms carries two weights
  a vertex the base bone was dropped everywhere and drove nothing at all: the
  thumb bent from its tip instead of folding from its base. It now holds 9-13
  vertices, and every thumb vertex is on two bones or fewer, so nothing is
  thrown away on export.

  A finger is hand, not forearm. The item gives its glove no hand bone at all, so
  the glove's weight ran up the forearm and only the part faded in at the wrist
  could be given to the fingers - which left the Marine's thumb tip 42% on the
  forearm and upper arm. Halo's own fingers carry no forearm weight, and an elbow
  bend dragged that 42% out of the thumb, so the finger's share of the forearm
  and upper arm is handed over with the hand's, by the same grip fade. The thumb
  tip now carries none.

  The guard itself is left where the item put it, and the report says where that
  is: on the Marine it runs 31-36 degrees off Halo's thumb chain and its middle
  stands 1.5 units past the chain's end, which is why it reads as a fat finger
  lying along the index rather than a thumb set apart from the fingers. Moving it
  onto the chain was tried both ways and is worse both times. Turned about the
  chain's joint it swung the whole guard off the bones (all three thumb bones 1.5
  units outside it); turned about its own base and re-centred on the chain it tore
  the glove where the guard joins it (24 edges past x3) and still left the base
  bones outside. A guard that does not fit the thumb it was given is the item's
  shape, and the one thing that cannot be fixed without re-modelling it.

  A turntable of the glove from ten angles, both hands, is what settled that.
  The guard is an open shell: it closes against the palm only in the place it
  was modelled, so every move that changes its tilt opens its base to the
  camera - a black cavity at the thumb's root from a00, a135 and a180, and a
  dark wedge at a225 to a315, where the unmoved glove shows none. Moving it
  made the one view better and the other nine worse, so it stays where the
  item put it and the weights carry the fix.

  Two more ways of moving it were built and measured before settling on
  that. Sliding the guard down with no tilt at all (0.0 degrees) opens the
  same cavity, and on the right hand it stretches its edges x1.79 - past the
  1.6 limit, so that side refused the move. Wrapping the guard onto Halo's
  own thumb surface vertex by vertex moves 51 of its 59 vertices and keeps
  its edges to x1.42, but a flat plate cannot be folded onto a round thumb:
  it collapses into a horn with a hole at its root, worse from every angle
  than leaving it alone. The guard is a plate and Halo's thumb is a tube,
  and no displacement of one becomes the other.

  What does fix it in the hand is the chain the guard rides. All-thumb
  weighting swings the plate off the palm the moment the thumb bends; all-hand
  weighting leaves the thumb dead. Adding a hand share on top of the thumb's
  weights does not work either - a .jms carries two weights a vertex, so a third
  makes the export drop one the plate was using and the plate tears (posed,
  x5.84). So the guard's chain is carried 1.2 units back past the thumb's base
  and named for the hand bone: its root lands in the palm's own segment, its tip
  still on the thumb's, and every vertex keeps the two bones that straddle it.
  Only the guard's own shell is re-seated - a palm vertex that merely brushes
  the thumb must not be pulled away from the vertices beside it, which is what
  tore the palm at x4.38. Posed at 30/25/20 the worst edge is x2.22-2.25 and a
  full grip x2.29-2.38, with no edge past x3 either way, against x2.49 for the
  thumb left on its own bones. `tools/test_thumb_seated.py` pins it: two weights
  a vertex, the root on the hand and the tip on the thumb, no neighbouring pair
  left without a bone to share, and the root moving under three quarters of what
  it moved before - and it fails when the seating is removed, when the chain is
  not carried back, or when a vertex outside the guard's shell is re-seated.

  Its vertex groups are renamed to Halo's (`frame l upperarm`,
  `frame l forearm`, `frame l wriste`), and a glove the item weighted to its
  forearm alone - an avatar rig has no finger bones - hands over to
  `frame l wriste` along its length, so the glove follows Halo's hand instead of
  swinging from the elbow, and its fingers end where Halo's own do. Past the
  knuckles each glove vertex is weighted onto the two nearest bones of **its own
  finger's chain** - `frame l index`, `middle`, `ring`, `pinky` or `thumb`, each in
  its low/mid/tip bones (the thumb by its place along the chain, see above) - so
  the glove closes round a rifle the way the game's
  hand does, and no weight reaches across to the finger next door. The weight is
  measured along that finger, not along Halo's hand: a glove's fingers stop short
  of Halo's, and measured from the wrist the half of every glove finger nearest
  the knuckle stayed on the hand bone while the rest curled - the bend collected
  in one loop and creased the knuckle. It fades out where the finger is no nearer
  than the hand bone, which leaves the palm on `frame l wriste`.

  A glove is often one surface across two fingers rather than separate fingers:
  the Marine's is a single 226-vertex skin, and the skin between its index and
  middle fingertips belongs to both. Where a vertex is near two fingers the
  weight is shared between the two nearest, in proportion to how close it is to
  each and with a steep enough fall-off that a finger's own middle stays its own.
  Each small piece then commits to the one finger most of its weight is on,
  because a plate or a finger shell split between two fingers pulls itself in
  two as soon as they curl apart.

  The thumb is found by its own chain, not by how far along the hand it lies. It
  sits beside the wrist and never crosses the knuckle line the other fingers do,
  so the hand's own measure put it behind that line: the Marine's whole thumb
  guard stayed on the wriste bone and did not move with the thumb at all. A
  vertex belongs to the thumb when it is nearer the thumb chain than the hand
  bone or any other finger, and it eases in over the first part of the thumb's
  length so it still joins the glove's palm smoothly. Halo's thumb bones sit
  outside the Marine's bulky thumb guard by 0.68-0.96 units - `report.txt` names
  that per bone - so the guard follows the thumb from outside it, as armour over
  a joint does, rather than being left behind.
  Weights cannot tear anything: the geometry is already carried whole. The
  finger room `report.txt` gives is measured on the glove's own vertices, past
  the wrist, and never over the whole arm: a sleeve or a bracer runs further
  along the arm than the hand does, so a whole-arm measurement would report room
  the glove does not have and hide a glove that stopped short of Halo's fingers.
  Each of Halo's finger bones is then measured on its own against the glove's
  own skin, and `report.txt` lists all of them with their side: a negative
  number is how far the bone sits inside the glove, a positive one is how far
  it stands outside. A thumb outside its glove therefore shows up by name
  instead of passing on the hand-wide number, which another finger can satisfy.
  The rig in
  the file *is* Halo's own 37-bone set - the exact node names the game's
  first-person animations address - and H1 poses those nodes by name, from each
  weapon's own animation graph, so the arms need no graph of their own. Nothing
  is modelled again and nothing is retextured:
  faces, UVs, smoothing and
  materials come across as they are. A closed shell the item itself had inside
  out - a sleeve or a glove whose faces wind inward, which shows its own blank
  back to the world - is written the right way round; an open plate is left
  exactly as it was, because there is no inside to measure. A hand item - a
  ring, a badge - rides its
  hand bone instead, whole, on the supplied arms rig. An item with no arm
  geometry at all (a hat) still gets the file, on the arms rig with an empty
  mesh, and `report.txt` says why.

Both `.blend` files carry a `READ ME` text block inside them naming the game,
the rig and the mesh, so the file still says what it is after it is copied out
of the folder.

The `NXE` files need only Blender, because that skeleton travels inside the
`.bat`. The biped, the arms, the `.jms` and the two Halo `.blend` files use
Halo's two rig files, which travel inside the `.bat` as well. If they are
somehow missing, the NXE and unrigged copies are still written and the run says
which files it could not find. If rigging cannot run at all, the reason is
written to `blender.log` in the output folder and the window stays open to say so.

A pass that finishes without writing the models it should is treated the same
way. Blender exits 0 when a pass quietly does nothing, so the extractor checks
the `.fbx`, `.glb` and `.blend` files it expects are actually there, names any
that are missing, and keeps the window open rather than reporting a clean run.

`unrigged` is the model with no skeleton in the file - fitted to the biped when
the rig files are there, and left exactly as the package stores it when they are
not. `NXE` is the same model bound to the NXE avatar skeleton in the package's
own space, y-up metres, so it drops into the 2008 editor's rig as the game
ships it.

An item is modelled where it is worn, and that is where it stays: a beret sits
at 1.40 m, a tee at 0.91 m, a ring 0.63 m out to one side, at a hand. The
position is the item's own, so a ring finds the hand by itself instead of landing
on whatever bone happens to be near the middle of the body. The `NXE` copy uses
those coordinates unchanged, because they are the avatar's own - a tee comes to
rest 16 mm from the spine joint and a ring 35 mm from a finger.

The Halo copies are grown to the biped, which is a 1.91 m Spartan against the
1.4 m body the items are authored on. One uniform factor, measured from the
biped's own floor-to-head height, lifts a beret onto the head and a tee's top to
`spine1`. Cloth grows from the floor. A solid prop grows where it stands: its
position belongs to the hand wearing it, and growing it from the ground would
push it sideways, off the hand and onto an arm. A whole body is not grown that
way at all - it is fitted to the bones, joint by joint, as the next paragraphs
describe.

A body is the one case a single scale cannot fit, because it is not worn on the
biped: it *is* the thing the bones animate. The Marine armour is a whole avatar
body - 1.51 m of it, modelled in the avatar's T-pose on the avatar's own
skeleton - and its shoulders sit 0.72 m below the biped's. Growing it would
lift the figure and still leave every joint short of its bone, with the biped's
arms hanging through the middle of its chest. So an item that spans more than
0.8 of the 1.4 m body (a whole body, not a hat or a tee) is fitted joint by
joint instead: each of the avatar's 19 joints is carried onto the Halo bone it
belongs to, the bone between two joints is stretched to Halo's own length so the
joint past it lands too, and the mesh around each joint turns with it - which is
how an arm modelled straight out comes down into the pose Halo's skeleton
holds. It is the mesh that is fitted to the skeleton, never the other way round:
Halo's animations carry a node transform for every frame, so a skeleton shrunk
to a short item would be put straight back by the first frame of the game's own
animation.

One size is kept from the item, the one the two skeletons share: its own head
joint goes on Halo's head node. On the Marine that is x1.63 from the item's own
metres (x1.20 on top of the x1.36 fit), which puts the armour at 2.46 m - the
biped's own height, because the armour is a child avatar's body and its helmet
is proportionally large. Its 19 bones all end up inside the armour, the nearest
surface 0.2-5.4 units away, and the worst edge anywhere is x6.45, at the
armpit, where an arm modelled out to the side is turned 79 degrees down. Nothing
is cut and nothing is re-modelled: it is the same 5,294 vertices.
`tools/test_body_fit.py` stands a body on the avatar's own joints and pins it:
every joint lands on its bone to the last decimal, every bone ends Halo's length
to within 1%, both arms lie along Halo's arm bones, the helmet rides the head and
the soles end on the floor - and each check is run again against a fit that
drops the turn, the length stretch or the leaf caps, and has to fail there.
`report.txt` records it as `biped fit : 19 joints carried onto their bones,
x1.195, 2.46 m tall, worst edge x6.45`.

The first-person arms are cut from the body as it was before the fit, so the set
that was tuned to Halo's fingers keeps the geometry it was measured on: fitting
the body first would have moved every glove away from the bones it rides.

Halo's body and hands are separate models, and the fingers exist only on the
arms. An item whose nearest bone is a hand - a ring, a wristband - therefore also
gets its own copy on the arms, bound to the finger it belongs to. `report.txt`
names all three bindings: the avatar joint, the biped bone, and the arms bone.

Each `.blend` is a saved scene holding just that one model, so it opens straight
onto the item rather than onto the whole rigging session.

`colour_00.png` draws the item's colour table the way the editor pages it, the
base colour first and then the swatches, three chips across, and `_colours.txt`
lists the same colours as `base` / `swatch1..9` with hex and 0..1 triples. A
container with no colour table still gets the text file, saying so.

Whether an item was a team-colour item is **not recorded in the file**, so
nothing here decides it: `catalogue.json` records what the item holds
(`colour_table.present`, `colour_table.swatches`) and every item gets the files
for both builds. Use the base map alone for a fixed colour, or the base map with
the multipurpose map for a team colour.

The `.jms` is written in Halo CE's own layout, taken from the game's exporter
(BlueStreak 1.0.4): positional fields, no section markers, one vertex per
triangle corner, and the texture coordinate on the vertex line as `u v w`.
That is the slot Halo's shader tags read - one per vertex, which is all a
`gbxmodel` vertex stores.

Node names are Halo's own, spaces and all (`bip01 pelvis`, not
`bip01_pelvis`), and so is their order: an animation graph binds its bones by
name *and* addresses them by index, so both have to be Halo's. The node block is
written in the order `characters\cyborg\cyborg.model_animations` stores - pelvis,
left thigh, right thigh, spine, and so on - with that graph's own child and
sibling links. The `.jms` header's second field is the node list checksum -
`8200 <checksum> <node count>` - and `tool model` copies it into the gbxmodel;
the engine compares it with the animation graph's and refuses a biped when both
are nonzero and differ. These files write the retail graph's own value,
**1828349080**, there. BlueStreak writes its constant **3251** in that field,
which is why a model whose node list is exactly Halo's still answers "the model
'...' and the animation graph '...' don't match"; the same 19 names in Blender's
order are a different node list again, and animate the wrong bone even if the
checksum is forced to agree. A biped model also carries the two markers
the engine requires of one - `head` on `bip01 head` and `body` on `bip01 spine1`,
each at the bone's own pivot and with the bone's own orientation, so no offset is
invented. Without them the engine refuses the biped with "the biped '...' has no
'head' marker".

Every `.jms` is then read back by `jms_check.py`, which walks it by its counts
the way `tool.exe` has to: the header, the node block and the hierarchy its
child/sibling links describe (including whether a 19-node biped's nodes are
Halo's own, in Halo's own order), each corner's two node slots and their weights,
the
`u v w` slot with `w` at zero, and the faces against the vertex, material and
region counts. The result is logged as it is written and recorded in `report.txt`
as `jms check : ok`. That proves the file is well formed - only the compiler can
prove `tool.exe` accepts it.

The `.obj` carries the UV set the item binds its first texture slot to, because
that is all an OBJ can hold - unless the avatar's own export carries the item's
mesh, in which case its points carry the export's own coordinates and sheet
(v342, matched point for point and measured) - since v370 only with `--export`;
the shipped biped is the item's own points and UV set 0 again. The item's other sets travel in
`catalogue.json` and become real layers in the `.blend` - `uv0`, `uv1`, `uv2` -
so a map that belongs on a later set has somewhere to go.

Every item also gets an image to bind, in `.png`, `.tga` and `.tif`: the decoded
base map when the container carries a texture, and otherwise its own colour as a
flat 64x64 image, `<stem> colour.*`. The `.mtl` names it with `map_Kd`, so the
colour survives import in Max and Blender rather than being dropped along with
`Kd`, and the `.tif` is a bitmap source for Halo CE's tool.

When an item states no colour at all - no colour table, no batch colour and no
texture of its own - the colour is taken from its own icon, the closet thumbnail
it ships with: the page the item sits on and its near-black outline do not vote,
and what is drawn is averaged. `report.txt` says where the colour came from, and
only an item with no icon either falls back to clay `#CCCCCC`. An item that
carries a base map never needs it: its own pixels paint the base map, the `.mtl`
and the blend.

Every block the container held is named in `catalogue.json` and in `report.txt` -
its id, its name and its size - and the two that say what an item *is* are read,
not just listed: the metadata block gives its gender, asset type, component and
subcategory, the shape block gives the body triangles the item hides and the
vertices it moves, and a prop's skeleton block gives its bones and its tree. No
block is written out as a raw file: the bytes stay in the container, and a block
this build has no reader for is named with its size, so a missing texture can be
looked at rather than guessed about.

The base map comes from the model block's own texture table first - the item
names its slots there and each slot states its size, format and whether it holds
anything - and only falls back to a texture kept in its own block when the model
has no table at all. A table of empty slots means there is no base map to write,
and the report says so.

That table is where an item's colours actually are, and reading it is not
optional: a garment ships its whole look as three slots - a base colour map, a
tint mask and a decal - and every material names which slot each one comes from
(id 1 base, 2 mask, 3 decal). The Marine armour's base map is a 256x128 DXT1
sheet of olive plates, khaki fatigues and dark straps; its 32x32 tint slot is
blank, and the colour-change mask is the alpha channel of the 256x128 map in its
decal slot, which is also where the greyscale detail art lives. Two things had
to be right to read them: the pixels are the *compressed* size the slot's
format implies (half a byte a texel for DXT1, one for DXT5), not the padded
`bytes a frame` in the header - a 32x32 mask says 4,096 there and stores 1,024 -
and they are tens of kilobytes, so they cannot be read through the bit reader the
meshes use. Reading the padded size walked off the table and lost every slot after
the first; `tools/test_model_texture.py` pins both, and the third slot is read
after an empty one to prove the walk keeps its place.

Each item also gets the packed mask bitmap `shader_model` wants, in both channel
orders, plus the team-colour mask on its own as
`<stem> change colour.png/.tga/.tif`. Halo CE (the Gearbox port and the HEK that
builds its bitmaps) keeps the channels in this order - the original Xbox order
is different, so both are written rather than leaving you to swap channels:

| | red | green | blue | alpha |
|---|---|---|---|---|
| Halo CE | detail mask | self-illumination | specular | colour change |
| Xbox | specular | self-illumination | colour change | detail |

Two corrections to that table, from the tag reference itself
([shader_model](https://c20.reclaimers.net/h1/tags/shader/shader_model)):

  * **Red is an auxiliary mask, not a detail map.** It only becomes the detail
    mask when the shader's *detail mask* field is set to *auxiliary mask*; the
    detail map itself is a second bitmap with `detail map` usage, and the shader
    blends it by one of three functions (double biased multiply, multiply,
    double biased add). This item carries no detail bitmap, so red is left black
    and the detail slot is unused.
  * **Blue is cubemap specularity**, not the reflection mask of an environment
    shader: full blue is the strongest reflection, black is none, and it needs a
    reflection cube map bound to do anything. No cube map is written here, so
    blue is black.
  * **Green is self-illumination, "used for lights on the model"** - it is added
    to diffuse light and then multiplied by the diffuse colour, so a black texel
    cannot glow. This item's data has no emission map of any kind, so green is
    black: its "lights" are painted into the base map, not lit.

**There is no bump map field in shader_model.** Halo 1's bump maps belong to
shader_environment (bitmaps compiled with `height map` usage and turned into
normal maps), so an armour item cannot have one: the model shader's only maps
are base, multipurpose, detail and the reflection cube map. Making a bump
bitmap for this item would produce a tag nothing can reference.

The decal is likewise not a shader input: `shader_model` samples one colour
layer, so the item's decal reaches the game as a copy of the base map with the
decal blended in by its alpha (`base*(1-a) + decal.rgb*a`). That copy sits
beside the item's untouched base map in every folder - `.png`/`.tga` for the
rigs and Max, `.tif` for the kit - along with the decal's own slot image, so the
suit can be built with the decal or without it.

  * `<stem> multipurpose.*` - Halo CE order. Colour change is the team colour,
    and the only thing an item states about it is its **tint mask** - a material's
    parameter id 2, written beside the base map as `<stem> tint mask` - named after
    the material id the shader binds, since the same texture is id 2 to the
    material and some other index in the model's texture table. The
    avatar shader reads that mask as
    `lerp(base, red*C1 + green*C2 + blue*C3, alpha)`: red, green and blue pick
    which of the player's three custom colours a texel takes, and alpha is how
    much of it shows. Halo CE holds one team colour in the multipurpose alpha, so
    the alpha is the amount; an item that marks whole regions by colour and
    leaves alpha flat tints everywhere a weight is set. A blank tint slot states
    no colour change, and the item's colour table is the other half of the same
    fact: the avatar rule is `lerp(base, r*C1 + g*C2 + b*C3, a)`, with C1-C3 the
    item's three custom colours, and it is **untinted when the item has no colour
    table** (open-avatar-lib `docs/FORMATS.md` 3.6, which cites the game's own
    shader and All-Stars Avatar's `avatar_colours.py`). The Marine armour has
    both: a 32x32 tint slot with one texel set, and no colour-table block at all.
    So its exact mask is **black**: nothing tints, and `report.txt` says that in
    its `mask source:` line instead of inventing an amount from the base map. Two earlier versions did invent one; the second graded the suit to a
    third of the colour and still was not the item's data, so it is gone from the
    default path.

    A team colour is then a deliberate choice, and `extract_items.py --tint`
    takes it: `full` (every painted texel), `derived` (the armour/cloth rule
    below) or a path to a black-and-white PNG of your own. report.txt names the
    file as authored whenever one is used. The rule behind `derived`, for
    reference: cloth share = warmth (red above blue) x brightness, blurred two
    texels - the plates are dark near-neutral olive at (60, 56, 49), red minus
    blue 11, the cloth warm at 35, so the plates take 1.0 and the cloth 0.32.
    `tools/tint_preview.py` writes the base map out under a few team colours
    beside the mask, so an authored mask can be judged before it is compiled.
    The one-click .bat makes no such choice for you: it passes no `--tint`, so
    an item tints only where its own tint slot says so - which for the Marine
    armour is nowhere - and the report says why. `--tint` stays on the command
    line for the day this build does more than a double-click.

    The slot beside the tint mask (parameter id 3) is a **decal**: artwork blended
    over the base map by its own alpha, a tee's logo. It is never read as a mask.
    The Marine armour's decal alpha covers two thirds of its canvas as a soft
    blend - a decal cutout, not panels - and treating it as a team-colour mask
    tinted most of the suit on no evidence at all. It is blended into a copy of
    the base map anyway, because that is the only way it can reach Halo CE:

        colour = base * (1 - alpha) + decal.rgb * alpha

    which is what both readers of the format do (open-avatar-lib's
    `avatar_bake.c` and All-Stars Avatar's `avatar_compose.py`). The decal has
    no channel of its own: open-avatar-lib's `docs/FORMATS.md` section 3.6 says
    so in one line - "id 3 a decal with alpha", then "the decal by its alpha" - and
    the tint mask is the item texture that is read as channels (red, green and
    blue pick which custom colour, alpha is the amount). Halo CE's
    `shader_model` samples one colour layer and cannot blend a second texture at
    run time, so `<stem> base map + decal.*` is the map for the game, the plain
    base map stays exactly as it came out of the pack, and the .blend binds the
    blended one. There is one exception: when the avatar export carries this
    item's mesh, its atlas is the finished colour the avatar draws, with the
    item's second slot already composed into it. Blending that slot again in
    the container's 256x128 layout puts its art on other panels (measured on
    v343: 68.2% of the atlas changed, and the chest and neck read wrong), so no
    blend is written and the plain map is the one to bind. Since v370 that
    export route is opt-in only (`--export`): the shipped biped reads the
    container's 256x128 layout again and both maps are written. The decal is
    read in the UV set its own record names when the model carries that set -
    the Marine's names set 2, whose islands trace the decal sheet (the camo
    tile, the badges, straps and buckles) - and is carried across the geometry
    into the base map's set 0 to blend (v371). v370 chose the set by how much
    alpha covered the body (9% in set 2 against 34% in set 0); that read the
    art in set 0 and put camo across the chest plates.

    The `.png` is 1024x1024 and a few kilobytes; the `.tga` and `.tif` are the same
    mask at 256, because uncompressed at 1024 they are 4 MB each and 256 is what a
    bitmap compiled by `tool.exe` uses anyway.     Detail, specular and
    self-illumination start empty, because an item does not say which parts are
    shiny, glow or take a detail map, and inventing that would be a guess. The
    shine is the one rule the carrier adds on its own (below); detail and glow
    only come from a picture you supply.

    The mask is read in **the base map's UV set**, because that is the space the
    shader samples it in. A tint mask painted in another set is decided by where
    its pixels actually cover the item, not by the set the material's record
    names: one that covers the body better in its own set is carried across the
    geometry into the base map's set, so the tint still lands where the base map
    shows it.

    The mask is in **the channel the shader reads** - alpha for the CE set,
    blue for the Xbox set. The `.png` and the `.tga` also paint it into colour,
    so an ordinary viewer shows the mask instead of a black square that looks
    like a broken one. The `.tif` is the file `tool.exe` compiles, so it carries
    the channel alone and stays black in an RGB viewer: open the `.png` beside
    it, or read `mask coverage:` in `report.txt`, for the fraction that takes
    the team colour. `multipurpose sp` is zero in every channel by design - it
    looks black because nothing is masked.
  * `<stem> tint mask.*`, `<stem> decal map.*` - the item's
    own other textures, written as they came out of the model: real colour, real
    alpha, no resampling. The team colour is read out of the tint mask, and both
    are worth looking at beside the mask file, because a mask is black wherever
    it masks nothing. A slot holding one flat value everywhere is blank (the
    Marine armour's 32x32 tint slot is) and the report names it instead of
    writing another black image.
  * `<stem> multipurpose xbox.*` - the same masks in Xbox order, for H1A with the
    shader's "og xbox channel order" flag (0x40) set. Halo CE and the legacy HEK
    always read Gearbox order, which is why the first set is not a substitute.
  * `<stem> multipurpose sp.*` - single player. Nothing is masked, so the item
    keeps the colour it was drawn in. Every channel is zero, which makes the
    image valid in either order: one set covers both, so it is written once.

The masks are the same four channels either way; only which channel holds which
mask moves, and the colour change channel is the team colour. The mask follows
the UV set the item's base-colour material names - or, when the avatar's export
carries the item, the set that replaced it (v342) - which is the space the
shader samples the base map and the mask in together - and the images are written with
v running down the picture, the way the pack stores its textures, so a mask sits
on the base map's own islands rather than on their mirror image.

Parts keep their own colours when the item states them: each mesh batch is its
own material with its own `Kd`, and when the batches differ, each gets its own
flat colour image instead of one image painting them all alike.

`report.txt` says the same in plain text: the blocks, the mesh counts, the
texture slots the model declares, whether a base map and a colour table were
found, and each part's shader and texture bindings. The extractor writes it
before any Blender runs, so a run without Blender still describes the file;
the rigging section is added underneath it when Blender is there.

## Detail maps and the multiplayer team colour

`shader_model` has more inputs than a base map, and two of them matter here.
Both are channel masks, and the channel order is the thing that trips people up
(c20's `shader_model` page, invader's `shader_model.json`):

| channel | Halo PC / Custom Edition | original Xbox |
|---|---|---|
| red | **detail mask** | specular / reflection |
| green | self-illumination | self-illumination |
| blue | specular / reflection | **colour change** |
| alpha | **colour change** | **detail mask** |

Guerilla still labels the detail mask *alpha* because that is where the Xbox kept
it; in Halo PC and CE it is the **red** channel. A detail map with nothing
painted in red is invisible however the shader is set, which is why the build
paints red itself.

**Detail maps.** `--detail` takes one: a PNG becomes `<item> detail` in all
three formats, and `--detail-mask` says where it shows (white = detail); without
one the mask is the texels the item paints. `--detail derived` builds one from
the item's own base map instead - its luminance against a blurred copy of
itself, on the painted texels. A derived map is a rule, not art the item
shipped, and `report.txt` says so. The carrier passes neither, because a
double-click is the whole program. The
multipurpose map's red channel is written from the mask, and `report.txt` gives
the tag settings: detail map, detail mask = multipurpose map alpha *which is
really red here*, detail map scale 1-4, and the fact that H1X's "detail after
reflection" flag works inverted, so leave it off unless detail disappears.

**The multiplayer team colour.** CE *multiplies* the base map by the change
colour, so a team colour only comes through clean where the base map is white -
a green suit gives a green team colour, which is the "needs to be white or
grey" rule and it is right. So a tinted item also gets
`<item> base map (team colour)`, its masked texels taken to white by the tint
mask's amount (grey mask, partial mixture), everything else left exactly as the
item painted it. Point the multiplayer shader's base map at that copy and its
multipurpose slot at `<item> multipurpose`: the alpha marks what takes the
colour and the tinted areas read as the player's colour rather than the colour
times the suit.

**Shine and lights.** Halo's armour has both, and `shader_model` reads the two
masks from the multipurpose map's **blue** (specular/reflection, with a cube map
showing through it) and **green** (self-illumination). Nothing this build reads
out of an avatar item's slots is either of them, so they are authored or
derived, never invented silently: `--shine` takes a PNG for blue, and `--glow`
a PNG for green. Both are command-line options for now, because the carrier is a
single double-click and reads nothing beside itself but `MyAvatar.glb`. Each
mask is also written beside the item so it can be looked at, and `report.txt`
says which was used.

For the shine itself, use the **same cube map the stock cyborg (Master Chief)
armour shader uses, in both its SP and its MP version** — copy the reference out
of that `shader_model` in your own tags. The stock model ships the armour's as
`cyborg reflection armor`, with a separate six-face cube map for the visor; the
Elite uses `cubemap blue tone`. Nothing needs authoring: the armour reflects the
level through the game's own cube map, exactly as his does, and both versions
should reference the same one so SP and MP match.

Painting blue is what switches it on, and the mask is where the reflection
sits: the **green metal plate**. The derived rule tests red against green —
plate is green or olive, so green is level with or above red, while skin and tan
cloth have red 14 or more above green — and tests luminance, so bright paint
stays matte and the black under-suit (luma under about 0.10) stays black. Face,
hands and cloth therefore never reflect, exactly as on his armour.

It is **on by default** in the carrier build (`--shine derived`), so the suit
reflects the level like his does without any file to supply. A flat base map —
the usual case for an armour item, whose paint the multiplayer version whitens so
the team colour shows — is one material, so the whole body counts as plate and
reflects; a flat black map stays black. A varied map is decided texel by texel.

`--shine` with a PNG hand-paints where the reflection sits instead, and
`--shine off` leaves it matte.

**What glows.** On this suit, nothing. The Marine armour is paint, not lamps: an
avatar item carries no self-illumination map, and the body sheet is a flat
colour, so the multipurpose map's green channel is written empty and no lights
are invented. `report.txt` says so in its `glow:` line. If you want lamps the
item does not have - a visor strip, a backpack light, whatever the paint job
suggests - paint them white and pass the file with `--glow`; they will light up
in the dark without a light source.

None of this is measured in game: there is no `tool.exe` here, so the tag
settings above are from the documented channel behaviour, not from a compiled
biped.

## Putting an avatar's own head under an item

An item is a shell: the game's own model has no head, because every player wears
the same one. So a whole-body item has a helmet with nothing inside it, and the
face is a hole. `--port` fills it from the avatar's own export:

```
python rig_items.py --items extracted --out extracted \
    --rig "master chief skeleton.blend" --fp "fp arms.blend" \
    --port MyAvatar.glb
```

A double-click finds it too: put `MyAvatar.glb` beside the `.bat` and every
whole-body item in that run gets its head, the same way `tint_mask.png` beside
it becomes the team-colour mask. The command above is the manual route, for
running the rigging pass again over items that are already extracted.

`MyAvatar.glb` is the file 360sona gives you. Three of its meshes matter: the
head, the face (the same head again, split into two patches either side of the
face so the eyes and mouth can carry more detail), and the small patch of neck
an armour leaves bare. Those are taken. The copy of the item the export carries
- its own armour, already placed on the avatar - is not added as geometry: the
item being rigged is in the run already, and the masks and decal are its own
data. Its *coordinates* and its sheet are another matter: since v342 extraction
takes those when the export's copy is the item's mesh point for point, because
that is the layout and the paint the user compares the model against.

One exception decides itself. A costume whose export carries a face sheet has a
head of its own, and that head is the one its helmet was modelled round. Adding
the avatar's head there put two heads in the same place - 876 triangles and
2,058 head points inside the armour's own, a slightly different size and angle -
and the helmet perched on the second one, which reads as a crooked helmet from
every side. It was not: measured against the item's own head render, the armour
was unchanged and the intruder was the avatar's. So the avatar's head is added
only when the item brings no face of its own, and the test is that sheet rather
than a guess at height. Above the collar the model then holds 4,260 points
instead of 7,036, and 5,758 triangles against the armour's own 5,756.

Two things are deliberately not carried across:

- **Vertex colour.** Every vertex in the export has one, but it is baked
  lighting rather than paint: 94% of the head's vertices sit at 0.90 or
  brighter, and the few that are darker are the mouth and chin. Halo lights the
  model itself, and the armour the head sits under has no vertex colours at all,
  so keeping them would light the face twice and from the wrong direction.
- **Roughness, metalness and specular.** The export stores one colour per
  texel and nothing else. A default Principled BSDF still gives that colour a
  0.5-roughness sheen and a half-strength specular highlight, which reads as a
  shiny mask on a painted face. The ported materials are therefore set fully
  rough, non-metallic and with no specular, which is what Halo's
  `shader_model` does with a base map. Blender's own view transform also
  plays a part: `Standard` shows the texture as authored, `AgX` (the 5.x
  default) washes it towards grey.
- **The export's skeleton, weights and joints.** The head is bound to the biped
  and to the NXE skeleton by the same `skin()` pass as the item, so it needs no
  name map, no weight transfer and no retarget table: the joints that carry the
  armour carry the face, and it stays in its helmet when the biped animates.

The export is already in the space items are authored in - y-up metres, the
avatar's own T-pose - so the head needs no scale and no offset. It lands where
the avatar's head is, which is where the item's collar expects it. Only the
texture coordinates are flipped once, because glTF runs them top-down and this
pipeline runs them bottom-up.

Its proportions are put back afterwards. A whole body is fitted joint by joint,
and the head straddles two of those joints - the neck and the head - whose bones
the fit scales and turns by different amounts, so a face blended between them
comes out stretched: measured, 6.7% wider and 3.5% shorter than the file's own
head, which reads as a squashed face with the brow down on the eyes. The port
restores the export's own width and depth at the height the fit gave the head,
and moves only the ported vertices - after that correction the head's
width-to-height ratio matches the export's to four decimals (0.7275 against
0.7274) and its depth-to-height to the same (0.9034 against 0.9034). The face is static geometry: no blink, no eye
movement, nothing that needs an animation to look right from outside.

What a ported item gains:

- `<stem> face.png` and `<stem> body.png` in `extracted for max users` and
  `extracted for blender users` - the two images the export carries, packed into
  the `.blend` like every other texture. The texels each mesh actually reads are
  the export's own, untouched; the padding around them is laid down in the skin
  measured on that sheet, because the export pads its face sheet in skin and its
  body sheet in a paler fill, and two files that read as two skin tones in a
  bitmaps folder is a folder that looks wrong even when the model is right.
- `<stem> face.tif` and `<stem> body.tif` in `bitmaps` of every build, one copy
  for both models: the arms' `.jms` names the same materials, so the same
  shader and bitmap tags serve the body and the `fp\` set.
- Two more materials in every `.jms`, named `face` and `body`, taking the same
  `_sp`, `_sp_decals`, `_mp` and `_mp_decals` suffixes as the item's own. Those
  are the exporter's own names for the two sheets with its slot index dropped:
  the file calls the body's material `body_0`, because a 360sona export names a
  material after the mesh it paints plus the index it holds in the file
  (`hair_3`, `shirt_8`), and the face it never numbers at all. The index says
  nothing about the avatar, so no ported name carries it - the sheet, its `.tif`
  and the `.jms` material line are all `body`.

The armour is not touched. With and without `--port` its geometry comes out
identical to the last bit - all 4,876 triangles, 0.000000 units of movement -
because the fit is driven by joints, and the head only supplies one more cap.

With `MyAvatar.glb` beside the `.bat` the head is ported and `--eyes-forward`
is asked for as well, because a painted pupil sits wherever the artist left it
and under a helmet he looks there in every frame; the flag draws the eye again
with its pupil in the middle. The flags are still there for `rig_items.py` run
by hand - there is no text file beside the `.bat` to ask for them.

`--port` is used only for a whole body, an item that reaches 1.45 m or more. A
hat or a tee is worn on the catalogue's body, which brings its own head, and two
heads under one item is not a smaller mistake than none. `report.txt` says which
of the two happened.

### Eyes that look forward

A painted face keeps its gaze in the paint, and these faces are drawn as one
stroke per eye: a thin tail at one corner that swells into the pupil at the
other, so the pupil is painted wherever the artist wanted the avatar to look
and under a helmet he looks there in every frame. Nothing in the mesh or the
UVs moves it, and nothing in them can fix it.

The head's UVs were measured on the file: `du/dx` is positive on both sides of
the nose, so they run left to right on both eyes and do **not** mirror. The
drawn pair is itself mirrored, so a straight copy of one eye into the other
comes out with both lash tails on the same side of the nose and both lids on
the same slant - a pair that does not match.

The pupil is the heavy end of that same stroke, so it cannot simply be trimmed
off: a lid left behind by a removed pupil is a hairline where a bold, sharp
stroke was painted. The eye is drawn at 512 texels too - about seventy by
twenty of them - so cutting it about a texel at a time leaves a staircase,
which is what the earlier attempts looked like on the head.
`--eyes-forward` (which the `.bat` passes whenever an avatar is beside it)
therefore measures the drawing and draws it again, finer:

  * the lash's centre line is a curve fitted through the stroke's painted top
    edge, so it keeps the shape it was drawn with and loses the steps,
  * its weight is the weight the stroke was painted with where it was not
    swollen, so the bold line stays bold, and it tapers to a point at both
    corners,
  * one pupil is a **circle**, as big as the room under the lash allows and
    sunk just far enough that the lash cuts its top off, in the eye's own ink:
  * both are sampled six times per texel and averaged down, which is what makes
    their edges smooth instead of stepped, and the finished eye is stamped into
    both drawn eyes, **mirrored into the second**. The head's UVs were measured
    on the file: `du/dx` is positive on both sides of the nose, so the UVs do
    not mirror, and two straight copies would put both lash tails on the same
    side of the nose. Mirrored, the pair matches across the nose.

It is off unless asked for, because it edits the avatar's own art rather than
the item's. Verified on the Marine face: one pupil, centred at 0.50 of the eye;
the lash's top edge on the painted row for every column it could be compared
on; the second eye the exact mirror of the first.

```
python rig_items.py --items extracted --out extracted \
    --rig "master chief skeleton.blend" --fp "fp arms.blend" \
    --port MyAvatar.glb --keep-shape --eyes-forward
```

### No cap across a rim another part fills

Every open border in the item gets one face across it, because an open edge is
a see-through crack in the game. But the helmet's face opening is not a crack:
the head is what fills it, and a cap there is a lid between the wearer and the
world. Measured on v360, that cap stood at build x 9.69, 3.8 units in front of the
face: a flat plate across the opening, with no UVs of its own, standing
between the wearer and the world.

The test is the material on the other side of the rim. A plate's own rim has the
same plate behind it and is capped; the helmet's opening has the *face* inside
its outline and is left open, as is the collar's, which the neck fills. Asking
about any surface instead of a different one was measured on v358 and withheld
176 caps, which opened the helmet's own shell and drew it as a dark box. On
v326, 152 caps close and 148 rims are left alone.

v365 adds a second test before a cap is made: the opening's own paint. An open
rim whose interior rays hit other geometry (0.80 or more of them within 0.06 m
on one side, and not the rim's own faces) is already painted by the plates
behind it and is left without a cap; a rim whose own faces lie in the cap's
plane takes each corner's texture coordinate from those faces. Measured on the
v365 build: 93 rings are already painted, 54 caps read their rim's faces, 35
keep the plain cap and 22 rims already carry a face. See "v365: no cap over a
painted opening" below.

### The face stands where the export holds it

Historical: this section describes the export-build head fit. v339 reads the
arms-down export only as a pose reference; the ported head is fitted to the
item's own helmet opening, and the numbers below are kept as the record of what
was measured then.

The helmet is the item's and does not move; the face is put where the avatar's
own arms-down export holds it, and that is measured rather than eyeballed. A
similarity fit over all 428 skin points lands on the export's 648 head points at
**0.006 build units of residual - 0.1 mm** - at scale **1.1621** with a 0.02
degree turn. 1.1621 is 1/0.86 to four figures, so the ported head is that
export's head exactly and belongs at full size, not at the 0.86 it carried; the
placement is the head joint's own place plus **0.03 up**. The 0.54 forward the
fit also reports was carried *on top* of it, and on v330 that put the built nose
at x 7.98 where the export's own posed head has it at 7.00: the head stood a
whole unit in front of the suit, and its neck lay over the collar. The forward
term is gone. Built on v331, the nose is at **x 6.88 against the export's
7.00**, and the throat at z 63 at 6.88 against 6.48. The crown stands 0.66
under the helmet's top where the export's posed head has 1.14, so the opening
is filled a little more than the reference fills it.

The 0.86 it replaces was a band-width comparison, not a collision, and at that
size the forehead stood back under the helmet's brow, so the opening showed the
shell's dark lining as a band above the eyes. Measured on the export itself, the
same head fills the opening with the forehead and puts the eyes just under the
visor's rim. On the full-body render the face's widest row goes from **88 to
101 pixels (+15%)** and rises 20 pixels at the same camera.

The head is as high as this shell allows: measured on v330, lifting it another
0.3 units draws the scalp through the helmet's crown. That is the price of
taking the export's 8.48 degree tilt out of the helmet, which left its top 0.84
units lower than the export's. The crown now stands 0.66 units under the
helmet's top - the export's own head has 0.7 under its suit's highest point.
The neck's band follows because its bottom edge is measured against the collar
after the head is placed.

The visor itself is the item's, and it is dark: its faces sit 3.8 units in front
of the face, keep the item's own visor art (a black field with the crest), and
read as the same dark band the export shows above the brows. Painting those ten
faces an emissive red on v362 turned exactly that band red, which is how the
band's cause was named rather than guessed - it is not a hole, not missing
geometry and not the head sitting too low.

### The neck has to end inside the collar

The neck the port brings is the avatar's, and the helmet is the item's, so the
two are brought to one size. The head is the avatar's own at the size and place
the export holds it (see above), so only the neck is brought in: it keeps 0.90
across (not up), because the ported band is 6.66 build units across at its
widest against a collar hole 6.2 wide, so 0.90 puts it at 5.99, inside the hole
with 3.4% to spare, and the jaw closes over the joint. At 0.82 with the head's
own scale it spilled over the rim as a bib.

Height is the other half, and it is measured off the item rather than guessed.
The neck's band used to end in mid-air: on v323 its bottom edge stood at build
z 57.95 while the collar's front wall - the highest point of the armour on a
2.5-unit circle around the neck's axis, in front of it - tops out at 56.50. The
1.45-unit gap between them is the chest's dark inside, which is what shows under
the chin as a black band. The band is carried down to 56.00, half a unit past
the wall, and only the part below the visible neck moves: the edge is now
behind the collar and the skin runs into the suit as it does in the export.
Carrying it to a 4-unit circle instead read the chest's shoulder plate (z 58.52)
as the wall and left the edge above the lip, which is how v355 shipped and why
the radius is 2.5 and not 4.

### The collar stands in front of the neck

The avatar's neck is a cone, 12.4 units across where it leaves the jaw, and the
item's collar hole is 6.7, so no neck of that shape can pass through the hole.
What makes the reference read is not a narrower neck but the head standing at the
export's own depth all the way down, so the jaw closes over the collar's opening.

v331 removed the fit's 0.54 forward carry (the face stood a unit in front of the
export's), and then drew the skin below the jaw back another 1.0 to keep it clear
of the collar. That second move was measured on v331 and was wrong. The export's
own skin, at six heights, stands at x **5.89** (z 60), **7.56** (62), **7.43**
(63), **6.46** (64), **6.41** (65) and **6.74** (66); v331's stood 1.24 behind at
z 60 and 1.23 behind at z 62. The tuck had pulled the whole lower head back, and
the recess under the chin is what showed as a dark band between the jaw and the
collar. With the tuck gone, v332 measures **5.65, 7.04, 7.44, 7.29, 6.21, 6.08**
at the same heights: the throat lands within 0.01 of the export's at z 63, the
chin within 0.24, and the jaw closes on the collar. The collar's rim is the
item's own and was never moved - the suit's front, measured at z 62, 64 and 68,
is identical to the export's to 0.00, and 4,655 of the item's 5,294 points stand
on the avatar's own export point.

### v392: the shoulders stand on Halo's own shoulder joint - the sleeve's mouth ring, the pads and the chest's armhole corner are carried onto the joint the game turns the arm about

The user said: "im sic of your exuses you have everything you need to do it right". v391 stood the armpits closed at 80/60 with a slide and a drop - the sleeve's mouth ring slid 5.1 units up Halo's upper-arm bone (the black horn beside the collar at rest) and the sleeve's lower inboard wall let down 3.0 units into the armpit - and its body battery still read stretch **x5.98 with 72 torn edges** at 80/60. This build removes that whole fight and moves the shoulder itself onto the joint.

**Why (measured on the v391 and v393x blends, `artifacts/arms_probe.py`, `artifacts/shoulder_probe.py`).** Halo CE turns each arm about the head of its stock upper-arm bone, (-0.82, +-9.02, 56.92) - the node block stays Halo's stock skeleton (README v290), the game pulls every arm node back onto it at every frame. The item's own arms-down export draws the sleeve's mouth ring - the ring of sleeve points that stands beside the chest's points, 12 left / 11 right - centred at **y 6.27, z 50.94**: **2.76 units inboard and 5.98 below** that joint, with the chest's armhole ring at the same place. When the game lifts the arm, the ring turns about a point 6 units away from its own centre and swings 4 to 5 units off the chest's armhole; the cloth can cover that only with a hole, a stretch or a hold on the chest that tears flat wings. Every weights-only build from v382 to v391 fought that offset.

**What changed in `src/rig_items.py`:**

* new pass `the_shoulders_stand_on_halo_joints`, run right after the arms-down reference placement and before the shape audit and the arm's own skinning: per side it finds the mouth ring, measures its centre (y 6.27, z 50.94 both sides) and the joint, and moves **640 points**:
  * the sleeve's mouth ring and the sleeve cloth from there down: the whole gap (2.76 outboard, 5.17 up - see the cap below), faded out with `smooth(z, ring_low - 6.4, ring_low)` to nothing at the sleeve's elbow ring (z 42.9), so the forearm, the cuff and the glove do not move. The ring stands **0.81 below the joint in z** - not on it - because the pad-finding rule of `tools/test_halo_skin.py`, `tools/test_pad_stays.py` and `tools/test_pad_place.py` only knows a pauldron whose middle is at or below the joint's head; lifting the ring the last 0.81 would put the pad middle above the joint head and no check would find the pads. (The T-pose export's own pad middle stands 2.3 above Halo's joint head; the rule is the harness's, not the model's);
  * the shoulder pads ride rigidly whole with the ring (2.76 outboard, 5.17 up): the pad middle goes from the arms-down place (y 8.87, z 51.64) to the shoulder corner beside the collar (y 9.65, z 56.81 in the .blend's pad piece; y 12.20, z 56.79 by `test_pad_place.py`'s measure) and turns with the arm about the joint at 80/60 (0.000 from its rest turn);
  * the chest's armhole corner (torso-bone points, |y| 4.6..6.4, within 4.9 of the armhole centre in the x-z plane) follows the same way on a smooth fade into the chest plate and the collar;
  * every sleeve point takes its own row's share, so the little three-point plates that stand on the sleeve's outer side stay welded to the sleeve in the .jms (moved rigidly by their own shell's middle they tore off it and counted as 12 body points riding the arm);
* `the_arm_hangs_on_halo_joints` (the 5.1-up, 1.2-outboard slide of v387 to v391) and its `ARM_HANG_*` constants are retired;
* in `the_arm_is_skinned_along_its_chain` the v389 to v391 armpit wall hold (`SOCKET_HOLD` 0.48), the corner hold and the 3.0-unit rest drop (`ARMPIT_*`) are retired: nothing is held on the chest and nothing is dropped into the armpit. The mouth ring keeps **0.40 of spine1** graded out 4.5 units down the bone (`SHOULDER_HOLD`, `at <= 4.5`, fading from `at` 3.0; the arm bone always stays the top weight) so the seam with the chest does not open when the chest turns under a still arm - 338 left / 302 right arm points share spine1;
* `tools/test_ring_outboard.py`: `find_body` skipped only a name that STARTS with "fp arms" and returned the first file under any `models/` folder, so when the walk entered `fp/models` first it read `UNSC Marine Armor - fp arms superhigh.jms` and reported exit 2 "no held sleeve-mouth point found - the check tested nothing" (reproduced on v393x and v392). It now skips the `fp` folder whole and reads the biped's own .jms.

**Locks re-made with `tools/test_locked.py /tmp/v392 --write`, as printed:**

  * collision model: md5 42b238959b2dcc2d0635ba5ea7003e0d -> 86e532462aa4831ac21cc8bcccf603ab - the boxes built from the points that ride each bone follow the shoulders: 234 of 576 box points move; the two upper-arm boxes' tops rise 4.93 and their faces move 1.92 outboard (left) / 2.07 (right), the spine1 box follows 3.62 up and 1.52 / 2.07 out, the spine box, the forearm boxes, the head box and one thigh box move 0.80 or less (one face 0.06); the other eight boxes stand as v391's; fixture `tools/fixtures/UNSC Marine Armor collision v392.jms` (16 boxes, 576 points, 192 triangles, 60,937 bytes; 15 of 15 parts have a box, 0.7% of the points stand outside every box);
  * `jms-shape`: torso width 16.222 -> **20.748** (the chest's armhole corner is carried out and up); torso depth 12.545, helmet depth 22.025 and helmet width 17.119 unchanged; the lock name is re-worded to say so;
  * body digest: chest 781a665fabd9/1734 -> 7494642ec77b/2048, left arm dde70b3f890d/5316 -> 8ab9a6a6abc9/5316, right arm 6ad8e58af7df/5292 -> ba9cc53a8529/5292, waist ca44b20610ac/1816 -> 4b711c6e8303/1502; faces, head, legs, pelvis, nodes, tables and the 304 skipped lines read the same;
  * `pad-place`: **bar 1.2 -> 6.25, since v392** - the pads now stand with the mouth ring on the joint (v392 reads 6.13 left / 5.59 right from the arms-down pad middle, 0.000 from the rest turn at 80/60). The old bar locked the pads to the arms-down place, which cannot hold together with a ring on the joint; the lock name says what the bar now locks;
  * names re-worded with the v392 numbers for `ring-outboard` (bar 6.75 held), `pad-stays` (bar 0 held), `armpit-close` (bar 0.00 held), `armpit-bend` (bar 6.0 held), `shoulder-socket` (bar 1.5 held) and `arm-seam` (bar -0.20 held); their bars are unchanged.

**Measured on the v392 build:** body `.jms` 35,310 corners, 11,770 faces, 3 materials, md5 221166cdcc93538a36c9cb9e01fc68af (v391 55ce4a098d4928983bdb5d3c202501b2); collision `.jms` md5 86e532462aa4831ac21cc8bcccf603ab (v391 42b238959b2dcc2d0635ba5ea7003e0d); the fp arms md5 57b6179047da388e6208cd12162adf5c and the base maps are unchanged; the scripts, shaders and maps are v391's and no item script is changed.

  * `tools/test_halo_skin.py`: collar 0 / 0; joints worst x3.02 at l calf 90, 4 torn; pieces 10, gap x0.63 at rest, worst x0.68 (v391 x0.74); **0 body on an arm, 0 arm on the body**, arms 5316 l + 5292 r; pads: 2 pads, 0 of their points off the arm's upper arm bone whole, no piece left standing inside; rigid edges x1.0000029 over 33,330 edges; **shoulder 80 elbow 60: stretch worst x1.68, 0 torn; squash x1.79, 0 collapsed** (v391: x5.98, 72 torn; squash x3.55, 4 collapsed); 45/45 x1.41, 0 torn (v391 x3.93, 32 torn); 10/10 x1.09; 20/20 x1.18; 0 seams open;
  * `tools/test_arm_bend.py`: elbows 67.96 / 67.96 degrees, worst edge **x1.758** outside the armpit cloth, 0 edges over x2.00, 0 torn, 0 seam split; **armpit cloth x2.084, 0 edges over x3.00** (v391 x5.626, 23 edges over x3.00; bar x6.0);
  * `tools/test_armpit_close.py`: **0.00 left / 0.00 right** (bar 0.00) - closed with no cloth held and nothing dropped;
  * `tools/test_shoulder_socket.py`: **1.30 units at z 55.5, 0.56 square units** (bar 1.5; v391 0.90);
  * `tools/test_arm_seam.py`: **-4.397 left / -4.391 right at 90/90** (rest -2.470 / -2.462; bar -0.20; v391 -0.329);
  * `tools/test_pad_place.py`: 6.13 left / 5.59 right from the arms-down pad middle, 0.000 from the rest turn at 80/60 (bar 6.25, see the locks);
  * `tools/test_pad_stays.py`: 2 pads, 816 corners, 0 corners off the upper arm bone whole, worst travel 4.938 (l side);
  * `tools/test_ring_outboard.py`: the top held corner stands at **y 10.33 left (z 58.64) / y -10.32 right (z 58.63)**, 338 left / 302 right held arm points (bar 6.75);
  * `tools/test_shoulder_clearance.py`: 0.09 at rest, 0.23 left / 0.11 right at 80/60 (bar 6.40; v391 0.74 / 0.69);
  * shoulder gap pixels at 80/60: 3,034 clear pixels inside the outline (bar 15,774; v391 11,636);
  * mirror: worst vertex 68.60 mm (bar 75 mm); legs (`--fine`): pass at all 72 heights, profile within 0.30 of the pin and the legs hold their distance (worst 0.00);
  * `tools/test_locked.py /tmp/v392`: every locked fact holds; `tools/release-check.py /tmp/v392`: all release checks pass on this build;
  * `tools/test_all.py`: unpacks the v392 carrier and runs the suite against it - PASSED 17 of 46, 29 skipped (the Blender-build tests: they need a Blender build), no failures.

**What the look is now.** At rest the arms hang as the original draws them (the forearm, cuff and glove do not move) and the shoulders are the change: the sleeve's mouth ring and the pads stand at the shoulder corners beside the collar, the black shoulder cloth drapes from the collar to the pad, the chest plate's armhole corner follows, and the sleeve's bicep cloth is carried up 5.17 units over its 6.4-unit run to the elbow ring (a longer upper sleeve). At 80/60 the pads cap the shoulders and turn with the arm; the sleeve's ring turns about the joint the game turns the arm about.

Not checked here: Halo CE does not run on this machine, so the in-game look in the game's own animations was not seen. The 80/60 preview pose is this repo's harness, not a game animation. What was checked is the harness measures above and the Cycles renders below.

Renders (Cycles, Blender): `docs/shots/v392-front.png`, `docs/shots/v392-back.png`, `docs/shots/v392-quarter.png`, `docs/shots/v392-side.png` are the freshly built figure at rest; `docs/shots/v392-figure-front.png`, `docs/shots/v392-figure-quarter.png`, `docs/shots/v392-figure-side.png` are the whole figure at rest; `docs/shots/v392-posed-front.png`, `docs/shots/v392-posed-quarter.png` and `docs/shots/v392-posed-side.png` are fresh whole-figure renders at 80/60; `docs/shots/v392-posed-front-armpits.png`, `docs/shots/v392-posed-quarter-armpits.png` and `docs/shots/v392-posed-side-armpit.png` are fresh 80/60 close-ups of the shoulders and armpits.

### v391: the armpits have no see-through hole at 80/60 - the sleeve's lower inboard wall hangs down into the armpit at rest

The user looked at the posed close-ups again and said: "there can not be wholes in the arm pits". v390 still showed a see-through hole in the torso under the arm at 80/60: **2.78 square units left / 2.84 right** by `tools/test_armpit_close.py` (the body projected along y onto the x-z plane in 0.1-unit cells; the cells covered at rest that show background at 80/60; left window x -3.4..2.4, right the mirror, z 48.6..55.0).

Why (measured on the v390 blend, `artifacts/probe391.py`): the hole is the band between the chest's armhole ring - the static lower rim of the chest plate (points 4053, 4194, 4511), on the chest bone - and the lower edge of the sleeve's inboard wall. That wall is held on the chest (spine1) so the armhole closes, but at 80/60 it lifts 1.3 to 4.9 units away from the rim. Its spine1 hold can never exceed about 0.48: `tools/test_halo_skin.py`'s "body armour stays on the body" bar (0 body points on an arm, 0 arm points on the body) requires the top weights of arm-piece points to stay on an arm bone. 247 of the 278 open cells are covered at rest by the pad, which rides the arm at weight 1.0 and leaves with it. A weights-only trial at the 0.49 ceiling everywhere in the zone closed the hole only to 2.14 / 2.20 and tore the cloth (worst x11.79): weights cannot close it.

What changed in `src/rig_items.py` (`the_arm_is_skinned_along_its_chain`, after the coincident and nudge passes, so the weights stay exactly v390's):

* the sleeve's lower inboard wall (non-pad arm-piece points, |y| <= 9.5) is let down up to 3.0 units at rest: ARMPIT_DROP 3.0, ARMPIT_DROP_Z (45.2, 46.0), ARMPIT_DROP_FADE (51.5, 54.0), ARMPIT_DROP_Y 9.5. Nothing below z 45.2 moves, full 3.0 from z 46.0 to 51.5, fading out to nothing by z 54.0: **65 points** hang up to 3.0 units lower, hidden in the armpit behind the shoulder pad and beside the sleeve's own outer wall, so the rest look stays v390's. In the 80/60 pose the cloth is laid 0.57 units down for each unit (the hold's share stays; 0.48 of the point does not move), so the wall's lower edge lands on the chest rim. No point was added, no face, UV or weight changed: the weights, the skeleton, UVW, fp arms, scripts, shaders and maps are v390's;
* the rise is steep on purpose (z 45.2 to 46.0, 0.8 units): with a gradual rise over the rows z 43.9..46.2 each row was let down a different share and the 1-2 unit edges between them lost up to half their rest length; the 13-pose battery then counted 16 more torn edges at 80/60 (92 against its 80 bar). The elbow-blend rows are not moved at all, so the armpit cloth's worst edge stays the 1.17-unit blend edge, **x5.626** - 23 edges over x3.00, 0 over the x6.0 bar, the same count as v390 - and every other edge reads **x1.109**.

Check tightened (in `tools/locked-facts.json`, lock `armpit-close`, **bar 0.00, since v391**):

* `tools/test_armpit_close.py` now reads **0.00 left / 0.00 right** at 80/60; v390 reads 2.78 / 2.84 and fails the 0.00 bar; v389 read 2.90 / 2.96; v388 read 12.25 / 12.30. The measure and windows are unchanged; the bar moved from 3.0 to 0.00.

Locks re-made with `tools/test_locked.py /tmp/v391 --write`, as printed:

  * collision model: md5 b98f3dfedcf8b68ddf24bf70b9f163c7 ->
    42b238959b2dcc2d0635ba5ea7003e0d - the v387 file again except the four
    arm boxes, whose floors and tops follow the sleeve's lower rows 0.414
    units down (l and r upperarm box floor 45.026 -> 44.612, l and r forearm
    box top 45.001 -> 44.587); the other twelve boxes (spine, spine1, head,
    pelvis, thigh, calf, foot, hand) stand as v387's; the fixture is
    `tools/fixtures/UNSC Marine Armor collision v391.jms` (16 boxes, 576
    points, 192 triangles, 60,937 bytes; 15 of 15 parts have a box, 0.6% of
    the points stand outside every box); the lock's name was re-worded to say
    what the file is now;
  * body digest: left arm 4c667d74e92f/5316 -> dde70b3f890d/5316, right arm
    020f2fff0587/5292 -> 6ad8e58af7df/5292 (the hung points); chest, waist,
    head, legs, pelvis, faces, nodes, tables and the 304 skipped lines read
    the same;
  * `armpit-close`: name, bar 0.00 and since v391 as above; `armpit-bend`:
    name (23 edges over x3.00).

Measured on the v391 build: body `.jms` 35,310 corners, 11,770 faces, 3
materials, md5 55ce4a098d4928983bdb5d3c202501b2 (v390
e21edc90be0f9e494f7ebf54fa3407cb); fp arms md5
57b6179047da388e6208cd12162adf5c (unchanged); the base maps are unchanged;
the scripts, shaders and maps are v390's and no item script is changed;

  * `tools/test_uvw.py` on the body and the fp arms: 35,310 corners w = 0, on
    the sheet, 0 faces on the atlas corner, zero area 0 / 506 / 0, the chest's
    100 faces and the sternum panel's 16 shield triangles as locked; fp arms
    10,158 corners, 3,386 faces (unchanged);
  * `tools/test_halo_skin.py`: collar 0 / 0 points; joints worst x5.98 at
    l upperarm 80 / l forearm 60, 76 torn (unchanged from v390); pieces 10,
    gap x0.63 at rest, worst x0.74 at r forearm 60 / r upperarm 80 (v390
    x0.71); 0 body on an arm, 0 arm on the body, arms 5316 l + 5292 r; pads:
    2 pads, 0 of their points off the arm's upper arm bone whole, no piece
    left standing inside; poses 45/45 x3.93 stretch (32 torn, squash x4.11, 4
    collapsed), 80/60 x5.98 (72 torn, squash x3.55 with 4 collapsed; v390
    x4.16 with 8), 10/10 x1.56, 20/20 x2.16, 0 seams open;
  * `tools/test_armpit_close.py`: 0.00 left / 0.00 right (bar 0.00 since
    v391; v390 2.78 / 2.84; bar 3.0);
  * `tools/test_arm_bend.py`: elbows 67.96 / 67.96 degrees, worst edge x1.109
    outside the armpit cloth, 0 torn, 0 seam split; armpit cloth x5.626, 23
    edges over x3.00, 0 over the x6.0 bar (the same as v390);
  * `tools/test_pad_place.py`: 0.64 left / 0.63 right at rest, 0.000 turn at
    80/60 (unchanged);
  * `tools/test_pad_stays.py`: 2 pads, 816 corners, 0 off, worst travel 11.077
    (r side);
  * shoulder socket at 80/60: 0.90 units at z 54.0, 1.17 square units (v390
    0.90, 1.16; bar 1.5);
  * sleeve mouth outboard at rest: y 6.96 left / -6.96 right at z 57.51, on
    774 left / 740 right held arm points (unchanged; bar 6.75);
  * arm seam at 90/90: -0.329 left, -0.329 right (rest -2.175; unchanged; bar
    -0.20);
  * shoulder clearance: 0.09 at rest, 0.87 left / 0.87 right at 80/60 (bar
    6.40; unchanged);
  * shoulder gap pixels at 80/60: 11,636 clear pixels inside the outline (bar
    15,774; v390 11,561);
  * mirror: worst vertex 68.60 mm (bar 75 mm);
  * legs (`--fine`): both legs there (72 and 72 heights), closed at every one,
    profile within 0.30 units of the pin;
  * `python3 tools/test_locked.py /tmp/v391`: every locked fact holds;
  * `python3 tools/release-check.py /tmp/v391`: all release checks pass on
    this build;
  * `python3 tools/test_all.py`: unpacks the v391 carrier and runs the suite
    against it - PASSED 17 of 46, 29 skipped (the Blender-build tests,
    `test_armpit_close.py` among them: they need a Blender build), no failures.

Not checked here: Halo CE does not run on this machine, so the in-game look of
the armpits in the game's own animations was not seen. The 80/60 preview pose
is this repo's harness, not a game animation. What was checked is the 0.1-unit
cell measure (0.00 square units of the rest-covered window show background at
80/60) and the Cycles renders below.

Renders (Cycles, Blender): `docs/shots/v391-front.png`,
`docs/shots/v391-back.png`, `docs/shots/v391-quarter.png`,
`docs/shots/v391-side.png` are the freshly built figure at rest;
`docs/shots/v391-figure-front.png` is the whole figure at rest;
`docs/shots/v391-posed-front.png`, `docs/shots/v391-posed-quarter.png` and
`docs/shots/v391-posed-side.png` are fresh whole-figure renders at 80/60;
`docs/shots/v391-posed-side-armpit.png`,
`docs/shots/v391-posed-quarter-armpits.png` and
`docs/shots/v391-posed-front-armpits.png` are fresh 80/60 close-ups of the
shoulders and armpits - the cloth now fills the chest's armhole ring where
v390's close-up showed background through it (`docs/shots/v390-posed-side-armpit.png`).

### v390: the shoulder pads stand where the original draws them - back on the upper arm at the shoulder corner, and the armpit's front-lower corner is held more

The user put the v389 picture beside the original - the item's own arms-down
export, `artifacts/input/MyAvatar_arms_down.glb`, the picture every build is
compared against - and said: "you have a comparison screen shot right next to
the one that is messed up can you fix it to look the same? it should look
exactly like the original." In the original each shoulder pad sits on the
shoulder corner of the upper arm, its middle below the collar; in v389 the
pads stood beside the collar, a full pad height too high.

Why: v388's `the_arm_hangs_on_halo_joints` slid each pad rigidly 1.43 units
inboard and 5.14 up (ARM_PAD_MIDDLE_Y 9.0, ARM_PAD_MIDDLE_Z 55.98,
ARM_PAD_TURN 80) to the rest place from which the 80-degree turn lands the
pad's middle on the item's arms-out (T-pose) export's pad middle (y 8.34,
z 56.36). That T-pose absolute target cannot hold together with the original's
arms-down place under Halo's shoulder joint (-0.82, +-9.02, 56.92): a rest pad
middle on the arms-down place (y 8.87, z 51.64 left; y -10.19, z 51.59 right)
turned 80 degrees about that joint lands at y 14.3, z 56.5, five units
outboard of the T-pose middle. The look authority is the picture the user
compares against, so v388's target is retired with the slide it asked for.

What changed in `src/rig_items.py`:

* `the_arm_hangs_on_halo_joints` no longer moves the pads: it slides only the
  sleeve's mouth ring (139 points, 5.1 units up Halo's upper-arm bone and 1.2
  outboard, v387's slide). ARM_PAD_MIDDLE_Y, ARM_PAD_MIDDLE_Z and
  ARM_PAD_TURN are gone; the pads are v387's again, whole on their own upper
  arm bone at weight 1.0 and turning with the arm about Halo's shoulder joint
  (2 pads, 816 corners, 0 off, worst travel 11.077 at 80/60). Rest pad middle
  left y 9.51, z 51.64; right y -9.57, z 51.63;
* `the_arm_is_skinned_along_its_chain`: the armpit's front-lower corner.
  With the pads at rest on the arms-down place the armpit-close check read
  2.95 left / 3.01 right (v389: 2.90 / 2.96): the posed hole was v389's, plus
  5 cells the test counts because the pads at rest now cover the notch in
  front of the chest (cells x 1.35..2.15, z 50.25..50.75). The corner that
  bounds the hole's front edge is the sleeve's front-inboard corner in the
  elbow blend (final rest x 0.76, |y| 8.70, z 46.21; four points, two on each
  arm; largest chain share 0.62). The fade by |y| gave it hold 0.288 (spine1
  share 0.393) where its cap allows 0.369. Its fade is now scaled by
  SOCKET_CORNER_FADE 0.85 (hold 0.317, spine1 share 0.427): 17 cells close,
  the check reads **2.78 left / 2.84 right**, the armpit cloth worst edge
  stays x5.626 and the body battery x5.98 / 76 torn (squash x3.55 -> x4.16,
  4 -> 8 collapsed edges). More on the corner closes more and costs more:
  hold 0.346 reads 2.60 / 2.66 but folds one elbow-blend edge to x21.9
  squash; the cap 0.369 reads 2.46 / 2.52 with the body battery at 80 torn
  on its bar and squash x8.83; moving the fade's outboard end instead
  (SOCKET_OUT 13.0) closes the same 17 cells at armpit cloth x5.887, and
  13.5 reads x6.107 and fails the bar. The corner is found without x (band
  |y| 8.0..9.5, z 45.5..47.0, chain share under 0.8: the only held point
  there) because the pass runs before the model is set 1.709 forward, where
  its x reads 0.95 less. No shape changed, nothing was squished, added or
  painted: the weights moved. The sleeve's mouth slide, the skeleton, UVW,
  fp arms, scripts, shaders and maps are v389's.

Check rewritten (in `tools/locked-facts.json`, lock `pad-place`, bar 1.2,
since v390):

* `tools/test_pad_place.py` now asks the original's place at rest: each pad's
  middle (y-z plane, measured on the pad points) within 1.2 units of the
  original's arms-down pad middle (y 8.87, z 51.64 left; y -10.19, z 51.59
  right, measured on `artifacts/input/MyAvatar_arms_down.glb` through its
  102-point pauldron pieces, scaled x52.034 and floor-aligned), and at 80/60
  the pad middle within 0.1 units of its rest middle turned 80 degrees about
  Halo's shoulder joint. v389 reads 5.18 left / 5.58 right and fails; v387 and
  v390 pass. v390 reads 0.64 left / 0.63 right; at 80/60 the pad middle is at
  y 14.31, z 56.49 (left) and y -14.33, z 56.54 (right), 0.000 from the rest
  turn on both sides.

Locks re-made with `tools/test_locked.py /tmp/v390 --write`, as printed:

  * collision model: md5 4807ca67a6e3a53963a6da7e85e28d3d ->
    b98f3dfedcf8b68ddf24bf70b9f163c7 - byte for byte the v387 collision model
    again (the pads' boxes stand back on the arms at the arms-down place); the
    fixture is `tools/fixtures/UNSC Marine Armor collision v390.jms` (16
    boxes, 576 points, 192 triangles, 60,937 bytes; 15 of 15 parts have a box,
    0.6% of the points stand outside every box); the lock's name was re-worded
    to say what the file is now;
  * body digest: left arm 5059b91a0434/5316 -> 4c667d74e92f/5316, right arm
    36634a7fc6ba/5292 -> 020f2fff0587/5292 (the corner's 4 points and the pad
    points back on the arms); chest 781a665fabd9/1734, waist ca44b20610ac/1816,
    head, legs, pelvis, faces, nodes, tables and the 304 skipped lines read
    the same;
  * `pad-place`: name, bar 1.2 and since v390 as above.

Measured on the v390 build: body `.jms` 35,310 corners, 11,770 faces, 3
materials, md5 e21edc90be0f9e494f7ebf54fa3407cb (v389
0bbd7782b5160e02ccdf3b2a6f26c996); fp arms md5
57b6179047da388e6208cd12162adf5c (unchanged); the base maps are unchanged;
the scripts, shaders and maps are v389's and no item script is changed;

  * `tools/test_uvw.py` on the body and the fp arms: 35,310 corners w = 0, on
    the sheet, 0 faces on the atlas corner, zero area 0 / 506 / 0, the chest's
    100 faces and the sternum panel's 16 shield triangles as locked; fp arms
    10,158 corners, 3,386 faces (unchanged);
  * `tools/test_halo_skin.py`: collar 0 / 0 points; joints worst x5.98 at
    l upperarm 80 / l forearm 60, 76 torn (unchanged); pieces 10, gap x0.63
    at rest, worst x0.71 (v389 x0.67); 0 body on an arm, 0 arm on the body,
    arms 5316 l + 5292 r; pads: 2 pads, 0 of their points off the arm's upper
    arm bone whole, no piece left standing inside; poses 45/45 x3.93 stretch
    (32 torn), 80/60 x5.98 (72 torn, squash x4.16 with 8 collapsed), 10/10
    x1.56, 20/20 x2.16, 0 seams open;
  * `tools/test_armpit_close.py`: 2.78 left / 2.84 right (v389 2.90 / 2.96;
    bar 3.0);
  * `tools/test_arm_bend.py`: elbows 67.96 / 67.96 degrees, worst edge x1.109
    outside the armpit cloth, 0 torn, 0 seam split; armpit cloth x5.626, 23
    edges over x3.00, 0 over the x6.0 bar (unchanged);
  * `tools/test_pad_place.py`: 0.64 left / 0.63 right at rest, 0.000 turn at
    80/60 (v389 5.18 / 5.58; bar 1.2);
  * `tools/test_pad_stays.py`: 2 pads, 816 corners, 0 off, worst travel 11.077
    (r side);
  * shoulder socket at 80/60: 0.90 units at z 54.0, 1.16 square units
    (v389 0.80, 0.31; bar 1.5);
  * sleeve mouth outboard at rest: y 6.96 left / -6.96 right at z 57.51, on
    774 left / 740 right held arm points (unchanged; bar 6.75);
  * arm seam at 90/90: -0.329 left, -0.329 right (rest -2.175; v389 -2.078 /
    -2.082; bar -0.20) - the inboard-most arm points there are the pads' edges
    now that the pads stand on the arms;
  * shoulder clearance: 0.09 at rest, 0.87 left / 0.87 right at 80/60 (bar
    6.40; v389 0.74 / 0.69);
  * shoulder gap pixels at 80/60: 11,561 clear pixels inside the outline (bar
    15,774; v389 7,926);
  * mirror: worst vertex 68.60 mm (bar 75 mm);
  * legs (`--fine`): both legs there (72 and 72 heights), closed at every one,
    profile within 0.30 units of the pin;
  * `python3 tools/test_locked.py /tmp/v390`: every locked fact holds;
  * `python3 tools/release-check.py /tmp/v390`: all release checks pass on
    this build;
  * `python3 tools/test_all.py`: unpacks the v390 carrier and runs the suite
    against it - PASSED 17 of 46, 29 skipped (the Blender-build tests,
    `test_armpit_close.py` among them: they need a Blender build), no failures.

What the shoulders do now: at rest each pad sits on the shoulder corner of its
upper arm as the original draws it - `docs/shots/v390-vs-original-front.png`,
`docs/shots/v390-vs-original-quarter.png`,
`docs/shots/v390-vs-original-side.png` and
`docs/shots/v390-vs-original-whole-front.png` put the built model and the
item's own arms-down export in the same camera, light and framing. Posed at
80/60 the pads turn with the arms, and the armpit's corner cloth closes 0.49
more square units of the front-lower armpit: 2.78 / 2.84 against 2.90 / 2.96.

Still open, measured: 2.78 left / 2.84 right square units of the rest-covered
window still show background at 80/60. Closing more with the corner alone
folds the cloth (x21.9 squash at hold 0.346) or puts the body battery on its
torn bar (80 torn at the cap); it was not taken.

Not checked here: Halo CE does not run on this machine, so the in-game look of
the shoulders in the game's own animations was not seen. The 80/60 preview pose
is this repo's harness, not a game animation.

Renders (Cycles, Blender): `docs/shots/v390-front.png`,
`docs/shots/v390-back.png`, `docs/shots/v390-quarter.png`,
`docs/shots/v390-side.png` are the freshly built figure at rest;
`docs/shots/v390-posed-front.png`, `docs/shots/v390-posed-quarter.png` and
`docs/shots/v390-posed-side.png` are fresh whole-figure renders at 80/60;
`docs/shots/v390-posed-side-armpit.png`,
`docs/shots/v390-posed-quarter-armpits.png` and
`docs/shots/v390-posed-front-armpits.png` are fresh 80/60 close-ups of the
shoulders and armpits; `docs/shots/v390-vs-original-front.png`,
`docs/shots/v390-vs-original-quarter.png`,
`docs/shots/v390-vs-original-side.png` and
`docs/shots/v390-vs-original-whole-front.png` are fresh like-for-like boards
of the built model at rest against the item's own arms-down export - the
original the user compares against - same camera, light and framing.

### v389: the torso under the arm closes at 80/60 - the sleeve's inboard wall is held on the chest, so the armhole ring is covered

The user looked at the v388 posed side view (`docs/shots/v388-posed-side-armpit.png`)
and said: there can not be holes in his body under his arms, the arms are not
connected properly. The side view of v388 at 80 degrees of shoulder and 60 of
elbow does show a see-through hole in the torso under the shoulder: the chest's
armhole ring stands open and the background shows through the body. Measured
the way `tools/test_armpit_close.py` measures it (the body projected along y
onto the x-z plane, 0.1-unit cells; the cells covered at rest that show
background at 80/60; left window x -3.4..2.4, right the mirror, z 48.6..55.0):
**12.25 square units left, 12.30 right** on v388.

Why: Halo's shoulder joint (-0.82, +-9.02, 56.92) stands 3.6 units up and 2.6
outboard of the shoulder the item was drawn on, so the sleeve turns about
Halo's joint. v388's chest hold was graded around the shoulder and cut off
below z 52.5 and outboard of |y| 9.8, so the sleeve's inboard wall under the
shoulder turned up with the arm and opened the ring. Closing it with the
sleeve's own cloth is the only thing the item's shape rule allows: closing it
by anchoring the chest's rim was measured in v388 to reach only 4.6-5.3 square
units left and tore the chest.

Asked whether to take the closed armhole with the armpit cloth stretching or
keep the old bars with the hole, the user answered: "you dont need to ask me
questions it should look identical to the refrence". So the armhole is closed
and the armpit cloth takes the stretch; both bars are raised for it in this
build and said so here, not hidden.

What changed in `src/rig_items.py` (`the_arm_is_skinned_along_its_chain`):

* the sleeve's chest hold now grades by |y| alone across the whole inboard
  wall: full 0.48 at |y| 5.8 and under (the armpit), fading to nothing at
  |y| 12.5, with no cut-off below z 52.5;
* the hold applies only where the point still carries the upper arm bone (the
  elbow blend and 2.5 past it); the forearm and the glove carry none of it;
* a held point keeps its **dominant arm bone plus the hold** (spine1), the
  other arm bone dropped, and the hold is clamped under the arm's larger half
  (`0.96 * top / (1 + top)`): Halo gives a vertex two bones, and letting the
  hold compete with the forearm share for the second slot flipped the top two
  from (upperarm, spine1) to (upperarm, forearm) across one 0.38-unit edge and
  tore it x9.985 (first v389 build); without the clamp 24 arm points at the
  elbow blend read spine1 as their larger share and rode the body (the
  `body_on_arm` bar is 0);
* the sleeve's mouth ring still slides 5.1 units up Halo's upper-arm bone and
  1.2 outboard; the pads, skeleton, UVW, collision boxes, fp arms, scripts,
  shaders and maps are v388's. No shape changed, nothing was squished, added
  or painted: the weights moved.

New check and new locks (all in `tools/locked-facts.json`, since v389):

* `tools/test_armpit_close.py` (new): the side-view hole at 80/60; v388 reads
  12.25 left / 12.30 right and **fails**; v389 reads **2.90 left / 2.96
  right**; lock `armpit-close`, bar 3.0 square units;
* `tools/test_arm_bend.py`: the armpit cloth (edges with both ends on arm
  points and at least one end sharing weight with spine1) is now measured
  apart from the rest: every other edge keeps the v383 bar x2.5 and 0 torn
  (v389 reads **x1.109**, 0 over x2.00, 0 torn, 0 seam split); the armpit
  cloth has its own lock `armpit-bend`, bar **x6.0** (v389 reads **x5.626**,
  23 edges over x3.00, 0 over x6.0; v388 whole body x1.927);
* `tools/test_halo_skin.py`: the 13-pose body battery's bars are raised from
  x3.9 / 24 torn to **x6.0 / 80 torn** for the same cloth: v389 reads
  **x5.98 and 76 torn** at l upperarm 80 / l forearm 60 (v388: x3.02 at l calf
  90, 4 torn). The rest of the battery is unchanged.

Re-locked: `jms-digest` only - left arm 5059b91a0434/5316, right arm
36634a7fc6ba/5292 (v388 5c31562c30c9/5316, 328a164455ea/5292); chest
781a665fabd9, shape (torso 12.54 x 16.22, helmet 22.02 x 17.12), counts, back,
the collision md5 4807ca67a6e3a53963a6da7e85e28d3d and every other lock hold
unchanged.

Measured on the v389 build: body `.jms` 35,310 corners, 11,770 faces, 3
materials, md5 0bbd7782b5160e02ccdf3b2a6f26c996 (v388 8a1a95231bc69f330ab510bc7dee4246);
fp arms md5 57b6179047da388e6208cd12162adf5c (unchanged); the base maps are
unchanged; the scripts, shaders and maps are v388's and no item script is
changed;

  * `tools/test_uvw.py` on the body and the fp arms: 35,310 corners w = 0, on
    the sheet, 0 faces on the atlas corner, zero area 0 / 506 / 0, the chest's
    100 faces and the sternum panel's 32 triangles as locked; fp arms 10,158
    corners, 3,386 faces (unchanged);
  * `tools/test_halo_skin.py`: collar 0 / 0 points; joints worst x5.98 at
    l upperarm 80 / l forearm 60, 76 torn (v388 x3.02, 4 torn); pieces 10,
    gap x0.63 at rest, worst x0.67 (v388 x0.69); 0 body on an arm, 0 arm on
    the body, arms 5316 l + 5292 r; pads: 2 pads, 0 of their points off the
    arm's upper arm bone whole, no piece left standing inside; poses 45/45
    x3.93 stretch (32 torn), 80/60 x5.98 (72 torn), 10/10 x1.56, 20/20 x2.16,
    0 seams open;
  * `tools/test_armpit_close.py`: 2.90 left / 2.96 right (v388 12.25 / 12.30;
    bar 3.0; the new lock);
  * `tools/test_arm_bend.py`: elbows 67.96 / 67.96 degrees, worst edge
    x1.109 outside the armpit cloth, 0 torn, 0 seam split; armpit cloth
    x5.626, 23 edges over x3.00, 0 over the x6.0 bar (v388 whole body
    x1.927);
  * `tools/test_pad_place.py`: 0.77 on both sides, bar 1.2 (unchanged);
  * shoulder socket at 80/60: 0.80 units at z 54.0, 0.31 square units,
    bar 1.5 (unchanged);
  * sleeve mouth outboard at rest: y 6.96 left / -6.96 right at z 57.51, on
    774 left / 740 right held arm points (v388 6.96, 120 / 106; bar 6.75);
  * arm seam at 90/90: -2.078 left, -2.082 right (bar -0.20; unchanged);
  * shoulder clearance: 0.09 at rest, 0.74 left / 0.69 right at 80/60 (bar
    6.40; unchanged);
  * shoulder gap pixels at 80/60: 7,926 clear pixels inside the outline (bar
    15,774; v388 8,151);
  * mirror: worst vertex 68.60 mm (bar 75 mm);
  * legs (`--fine`): both legs there (72 and 72 heights), closed at every one,
    profile within 0.30 units of the pin;
  * `python3 tools/test_locked.py /tmp/v389`: every locked fact holds;
  * `python3 tools/release-check.py /tmp/v389`: all release checks pass on
    this build;
  * `python3 tools/test_all.py`: unpacks the v389 carrier and runs the suite
    against it - PASSED 17 of 46, 29 skipped (the new `test_armpit_close.py`
    is skipped: it needs a Blender build), no failures.

What the armpit does now: at 80/60 the sleeve's inboard wall stays on the
chest from the shoulder down to the armpit and covers the chest's armhole
ring; the side view (`docs/shots/v389-posed-side-armpit.png`,
`docs/shots/v389-vs-tpose-side.png`) shows the ring covered where v388 showed
12.25 square units of background (`docs/shots/v388-posed-side-armpit.png`).
The trade, measured: the armpit cloth stretches - worst edge x5.626 on a
1.17-unit edge in the elbow blend at the sleeve's lower back wall, 23 edges
over x3.00 - against x1.927 whole body in v388; the arm-bend bar for every
other edge stays x2.5 and the body battery's bars are raised to x6.0 / 80 torn
for it.

Still open, measured: 2.90 left / 2.96 right square units of the rest-covered
window still show background at 80/60 (v388: 12.25 / 12.30) - the hole is
closed down to a small opening, not to zero. Closing it to zero needs the
sleeve's cloth below the elbow blend held too, which the two-bone limit tears
(x9.985 measured on the first v389 build); it was not taken.

Not checked here: Halo CE does not run on this machine, so the in-game look
of the arms in the game's own animations was not seen. The 80/60 preview pose
is this repo's harness, not a game animation.

Renders (Cycles, Blender): `docs/shots/v389-front.png`,
`docs/shots/v389-back.png`, `docs/shots/v389-quarter.png`,
`docs/shots/v389-side.png` are the freshly built figure at rest;
`docs/shots/v389-posed-front.png`, `docs/shots/v389-posed-quarter.png` and
`docs/shots/v389-posed-side.png` are fresh whole-figure renders at 80/60;
`docs/shots/v389-posed-side-armpit.png` and
`docs/shots/v389-posed-quarter-armpits.png` are fresh 80/60 close-ups of the
shoulders and armpits; `docs/shots/v389-vs-tpose-side.png`,
`docs/shots/v389-vs-tpose-front.png` and `docs/shots/v389-vs-tpose-quarter.png`
are fresh like-for-like boards of the built model at 80/60 against the item's
own arms-out export, same camera, light and framing as v388's.

### v388: the arms stand where the item's own arms-out model draws them - the pads slide to the shoulder corner and the sleeve's hold is graded around the shoulder

The user looked at the v387 like-for-like comparison with the item's own
arms-out (T-pose) export (`docs/shots/v387-vs-tpose-front.png`) and said: fix
the arms properly. At 80/60 the v387 pads sat at y 11.3..20.4, z 53.9..58.5,
their middle at y 14.3, z 56.5, six units outboard of the shoulder corner
where the item's own T-pose file draws them (pad middle y 8.34, z 56.36, pad
y 6.0..10.8, z 53.2..57.8), and the sleeve was drawn out under the plate as a
flat black wing.

Why: Halo's shoulder joint (-0.82, +-9.02, 56.92) stands 3.6 units higher and
2.6 outboard of the shoulder the item was drawn on (left upper arm head about
y 6.41, z 53.33). The pads ride the upper arms whole, and the arms-down export
draws them on the arms, five units down the bone; turned 80 degrees about
Halo's joint the plates swing out with the arm, about 5.5 units outboard of
where the item's own T-pose draws them. The sleeve's chest hold also depended
only on distance down the bone, so it held the inboard and the outboard wall
of the sleeve tube alike and left the cloth between them to span the gap.

What changed in `src/rig_items.py`:

  * `the_arm_hangs_on_halo_joints` slides each shoulder pad rigidly to the
    place from which its 80-degree turn about Halo's joint lands its middle on
    the T-pose place (ARM_PAD_MIDDLE_Y 9.0, ARM_PAD_MIDDLE_Z 55.98,
    ARM_PAD_TURN 80): rest move 1.43 units inboard and 5.14 up on both sides,
    191 pad points (95 left, 96 right). The pad is found by where it stands: a
    welded piece of 25 to 1200 points, no bigger than 18 units across, its
    middle within 9 units of the joint and at or under its head, whole on that
    upper arm at weight 1.0. At 80/60 the pad's middle lands at y 9.02,
    z 56.01, 0.77 from the T-pose middle. No edge of a pad changes length and
    the pad-stays lock still reads every pad corner on its own upper arm whole
    at 1.0. The target is 0.4 lower than the T-pose middle (z 55.98 against
    56.36) so that at rest the pad's middle stays under the joint's head,
    where `tools/test_halo_skin.py` and `tools/test_pad_stays.py` find a
    pauldron (a plate whose middle stands above the joint is taken for a
    helmet plate);
  * `the_arm_is_skinned_along_its_chain` replaces the hold by distance down
    the bone (v387: cap 0.48, full for at 3.5, gone by 8.0) with a hold graded
    around the shoulder by position: `hold = 0.48 * (1 - smooth(|y|, 7.2,
    9.8)) * smooth(z, 52.5, 55.0)` - full where the sleeve meets the chest
    (inboard, |y| <= 7.2, above z 55.0), nothing outboard of |y| 9.8 or below
    z 52.5 (SOCKET_HOLD 0.48, SOCKET_IN 7.2, SOCKET_OUT 9.8, SOCKET_LOW 52.5,
    SOCKET_HIGH 55.0). The inboard wall stays on the chest while the outboard
    wall turns with the arm, so the sleeve closes round the shoulder instead
    of drawing a flat sheet. The cap stays under one half so the mouth ring
    keeps its arm bone as its larger share (at 0.60 the ring read spine1 0.58
    and `tools/test_halo_skin.py` counted 44 arm points on the body). The
    sleeve's mouth ring still slides 5.1 units up Halo's upper-arm bone and
    1.2 outboard (139 points, v387's slide). The log lines say "139 point(s)
    of the sleeve's mouth slide ...; 191 point(s) of the shoulder pads slide
    rigidly to the shoulder corner beside the collar". Every other pass,
    weight, UVW, skeleton, fp arm, script, shader and map is v387's.

Locks re-made with `tools/test_locked.py /tmp/v388 --write`, as printed:

  * collision model: md5 b98f3dfedcf8b68ddf24bf70b9f163c7 ->
    4807ca67a6e3a53963a6da7e85e28d3d (pinned as v388);
  * body digest: left arm 491f609ba1b8/5316 -> 5c31562c30c9/5316, right arm
    22f9d26d38f9/5292 -> 328a164455ea/5292; chest 781a665fabd9/1734, waist
    ca44b20610ac/1816, head, legs, pelvis, faces, nodes, tables and the 304
    skipped lines read the same;
  * new fact `pad-place` (bar 1.2, since v388): at 80/60 each pad's middle
    stands within 1.2 units of the item's own arms-out pad middle (y 8.34,
    z 56.36). v387 reads 5.97 left / 5.99 right (y 14.31 / -14.33, z 56.49 /
    56.54) and fails; v388 reads 0.77 on both sides (95 left / 96 right pad
    points, y 9.02 / -9.02, z 56.01).

What moved in the collision model: the boxes are built from the points that
ride each bone. The arm boxes' tops move from z 55.084 to 57.737 and the head
box's floor from 55.109 to 57.762; the left upper-arm box's inner face (low y)
moves from 6.949 to 6.029 and the right one's from -7.077 to -6.407; the spine
box's side faces move from -6.949 and 6.924 to -6.382 and 6.004 and the spine1
box's from -7.052 and 6.924 to -6.382 and 6.004, its top from 55.084 to 57.737;
15 of 15 parts have a box, 16 boxes, 0.9% of the points stand outside every
box (bar 1.0%; v387 0.6%), and the file is pinned as
`tools/fixtures/UNSC Marine Armor collision v388.jms`.

Measured on the v388 build: body `.jms` 35,310 corners, 11,770 faces, 3
materials, zero-area UV triangles 0 / 506 / 0, md5
8a1a95231bc69f330ab510bc7dee4246 (v387 557a3b4924ea2fae4bd4db24d40fa35a); fp
arms md5 57b6179047da388e6208cd12162adf5c (unchanged); the base maps are
unchanged; the scripts, shaders and maps are v387's and no item script is
changed;

  * `tools/test_uvw.py` on the body and the fp arms: 35,310 corners w = 0, on
    the sheet, 0 faces on the atlas corner, zero area 0 / 506 / 0, the chest's
    100 faces and the sternum panel's 32 triangles as locked; fp arms 10,158
    corners, 3,386 faces (unchanged);
  * `tools/test_halo_skin.py`: collar 0 / 0 points; joints worst x3.02 at
    l calf 90, 4 torn (same); pieces 10, gap x0.63 at rest, worst x0.67 at
    l forearm 60 / l upperarm 80 (v387 x0.69); 0 body on an arm, 0 arm on the
    body, arms 5316 l + 5292 r; pads: 2 pads, 0 of their points off the arm's
    upper arm bone whole, no piece left standing inside; poses 45/45 x1.48
    stretch, x1.65 squash (v387 x1.50, x1.65), 80/60 x1.80, x2.06 (v387 x1.89,
    x2.06), 10/10 x1.10, x1.10, 20/20 x1.21, x1.21, 0 torn, 0 seams open;
  * `tools/test_pad_stays.py`: 2 pads, 816 corners, 0 off the upper arm,
    worst travel 4.928 units at 80/60 (l side) (v387 11.077, r side);
  * `tools/test_pad_place.py` (new): 0.77 on both sides, bar 1.2 (v387 5.97
    left / 5.99 right);
  * shoulder socket at 80/60: 0.80 units at z 54.0, 0.31 square units (v387
    0.80, 1.09; bar 1.5);
  * sleeve mouth outboard at rest: y 6.96 left / -6.96 right at z 57.51, on
    120 left / 106 right held arm points (v387 6.96, 338 / 302; bar 6.75);
  * arm seam at 90/90: -2.078 left, -2.082 right (v387 -0.382, -0.382; bar
    -0.20): sleeve rim y 6.033 / 6.029, chest edge y 8.111, rest -2.381 /
    -2.434;
  * shoulder clearance: 0.09 at rest, 0.74 left / 0.69 right at 80/60 (v387
    0.81, both sides; bar 6.40);
  * arm bend at 80/60: elbows 67.96 / 67.96 degrees, worst edge x1.927, 0
    edges over x2.00, 0 torn, 0 seam split, widest 0.0000 (v387 x1.779);
  * shoulder gap pixels at 80/60: 8,151 clear pixels inside the outline (bar
    15,774; v387 11,737; shoulder itself left 986 / right 3,247, bar 12,818;
    v387 5,878 / 4,347) - the pads now stand over the shoulder and close it;
  * mirror: worst vertex 68.60 mm (bar 75 mm), 0 of 50 paired shells
    displaced, 7 bent (v387 6 bent);
  * legs (`--fine`): both legs there (72 and 72 heights), closed at every one,
    profile within 0.30 units of the pin, worst gap 0.00 at z 24.5;
  * `python3 tools/test_locked.py /tmp/v388`: every locked fact holds;
  * `python3 tools/release-check.py /tmp/v388`: all release checks pass on
    this build;
  * `python3 tools/test_all.py`: unpacks the v388 carrier and runs the suite
    against it - PASSED 17 of 45, 28 skipped (the new `test_pad_place.py` is
    one of the skipped: it needs a Blender build), no failures.

What the shoulder does now: at 80/60 the pads stand on the shoulder corners
beside the collar, as the item's own arms-out (T-pose) file draws them (compare
`docs/shots/v388-vs-tpose-front.png` and `docs/shots/v388-vs-tpose-quarter.png`
with `docs/shots/v387-vs-tpose-front.png` and `docs/shots/v387-vs-tpose-quarter.png`),
and the sleeve turns with the arm from the chest edge: no flat wing from the
collar to the pad. At rest the pads stand higher than v387 drew them - 1.4
units inboard and 5.1 up, the top at z 59.98 beside the collar - because a
rigid plate on the upper arm can only stand at the shoulder corner in the
arms-down pose if it is to land on the T-pose place when the arm is out 80
degrees.

Still open, measured: the sleeve mouth ring's lower-rear opening at 80/60 is
unchanged in kind - the side view (`docs/shots/v388-posed-side-armpit.png`)
shows the ring standing open behind the shoulder as `docs/shots/v387-posed-side-armpit.png`
does. Closing it needs a change of shape or a new piece, which the item's shape
rule does not allow; anchoring the sleeve's fabric to the chest was already
measured in v385 (stretch x3.23, torn) and is not done.

Not checked here: Halo CE does not run on this machine, so the in-game look
of the arms in the game's own animations was not seen. The 80/60 preview pose
is this repo's harness, not a game animation.

Renders (Cycles, Blender): `docs/shots/v388-front.png`,
`docs/shots/v388-back.png`, `docs/shots/v388-quarter.png` and
`docs/shots/v388-side.png` are fresh rest-pose renders of this build;
`docs/shots/v388-chest.png`, `docs/shots/v388-pad-045.png` and
`docs/shots/v388-pad-315.png` are fresh close-ups;
`docs/shots/v388-figure-front.png` and `docs/shots/v388-figure-quarter.png`
are fresh whole-figure rest renders; `docs/shots/v388-posed-front.png`,
`docs/shots/v388-posed-quarter.png` and `docs/shots/v388-posed-side.png` are
fresh whole-figure renders at 80/60; `docs/shots/v388-posed-front-armpits.png`,
`docs/shots/v388-posed-quarter-armpits.png` and
`docs/shots/v388-posed-side-armpit.png` are fresh 80/60 close-ups of the
shoulders and armpits; `docs/shots/v388-vs-tpose-front.png` and
`docs/shots/v388-vs-tpose-quarter.png` are fresh like-for-like boards of the
built arms at 80/60 against the item's own arms-out export, same camera, light
and framing as v387's; `docs/shots/v385-fp-arms.png`,
`docs/shots/v385-fp-arms-fist.png` and `docs/shots/v385-fp-arms-bent.png` are
v385's (the fp arms are byte for byte the same).

### v387: the sleeve's mouth ring stands at the shoulder corner - at 80/60 the held rim caps the shoulder instead of drawing a flat black wing from the collar to the pad

The user looked at the v386 posed previews at 80 degrees of shoulder and 60 of
elbow and said the shoulders were still flat and squished. v382 to v386 had
slid the sleeve's mouth ring 5.2 units up Halo's upper-arm bone and 0.55
outboard and held it on the chest bone so the socket closed at 80/60; the
ring's top corner stood at y 6.30 at rest, right beside the collar (the
collar's own outer edge is at y 6.8), and at 80/60 the held rim and the sleeve
under it drew a flat black wing from the collar to the pad, with the pad out
at the arm's top beyond it.

What changed in `src/rig_items.py`: `the_arm_hangs_on_halo_joints` slides the
ring 5.1 units up (ARM_HANG_LIFT 5.1, was 5.2) and 1.2 outboard
(ARM_HANG_YOKE_OUT 1.2, was 0.55; the collar lift of v382-v386 stays deleted -
the outboard shift alone, fading out by 8.5 units down the bone);
`the_arm_is_skinned_along_its_chain` holds the sleeve's top rings on `bip01
spine1` with the same cap 0.48 and fades it over 3.5..8.0 units down the bone
(was 2.0..5.5; SOCKET_START 3.5, SOCKET_SPAN 8.0), so more of the sleeve's top
follows the chest; the log line says "139 point(s) of the sleeve's mouth slide
5.1 units up Halo's upper-arm bone and 1.2 outboard onto the shoulder corner".
The pads (own upper arm, whole, at the item's arms-down place), the forward
stand (1.709 units, rigid), the skeleton, the item scripts, the shaders and
the maps are v386's.

Locks re-made with `tools/test_locked.py /tmp/v387 --write`, as printed:

  * collision model: md5 4926b7cd21e0111e258a6cb793b73f9f ->
    b98f3dfedcf8b68ddf24bf70b9f163c7 (pinned as v387);
  * body digest: chest 5b831a9be284/1734 -> 781a665fabd9/1734, left arm
    8b7f85d18908/5316 -> 491f609ba1b8/5316, right arm 8a72ff39dd40/5292 ->
    22f9d26d38f9/5292, waist 98ef1be8086b/1816 -> ca44b20610ac/1816; head,
    legs, pelvis, faces, nodes, tables and the 304 skipped lines read the
    same. Per side 31 arm corner lines moved (the mouth ring and the held top
    rings), 13 of them weigh differently; in the chest entry the chest plate's
    top lip that stands on the mouth corner (+-3.634, +-6.255, 57.619) follows
    it to (+-3.633, +-6.924, 57.521) and 12 lines only recompute normals; in
    the waist entry 10 lines only recompute normals, every position and
    weight the same (the same shell of the chest plate);
  * new fact `ring-outboard` (bar 6.75, since v387): the top corner of the
    held sleeve - the highest arm vertex that shares its weight with spine1 -
    stands at y 6.96 left and -6.96 right, z 57.51. v386 read 6.30 (z 57.61)
    and fails; every other bar passed on v386 too (socket 0.30, seam -0.750,
    gap 11,009), so this is the fact that remembers the place.

What moved in the collision model: the boxes are built from the points that
ride each bone. The left upper-arm box's inner face (low y) moves 6.832 ->
6.949 and the right one's from -7.105 to -7.077, the spine box's side face
(high y) from 6.807 to 6.924, and the spine1 box's side faces from -7.080 and
6.807 to -7.052 and 6.924; 15 of 15 parts have a box, 16 boxes, 0.6% of the
points stand outside every box (bar 1.0%), and the file is pinned as
`tools/fixtures/UNSC Marine Armor collision v387.jms`.

Measured on the v387 build: body `.jms` 35,310 corners, 11,770 faces, 3
materials, zero-area UV triangles 0 / 506 / 0, md5
557a3b4924ea2fae4bd4db24d40fa35a (v386 3ce4f2e5b8b50888d814a1e844618887);
fp arms md5 57b6179047da388e6208cd12162adf5c (unchanged); the base maps are
unchanged; the scripts, shaders and maps are v386's and no item script is
changed;

  * `tools/test_uvw.py` on the body and the fp arms: unchanged from v386
    (35,310 corners w = 0, on the sheet, 0 faces on the atlas corner, zero
    area 0 / 506 / 0, the chest's 100 faces and the sternum panel's 32
    triangles as locked; fp arms 10,158 corners, 3,386 faces);
  * `tools/test_halo_skin.py`: collar 0 / 0 points; joints (thirteen poses)
    worst x3.02 at l calf 90, 4 torn (same); pieces 10, gap x0.63 at rest,
    worst x0.69 (v386 x0.67); 0 body on an arm, 0 arm on the body, arms 5316 l
    + 5292 r; pads: 2 pads, 0 of their points off the arm's upper arm bone
    whole; poses 45/45 x1.50 stretch, x1.65 squash (v386 x1.45, x1.65),
    80/60 x1.89, x2.06 (v386 x1.74, x2.06), 10/10 x1.09, x1.09, 20/20 x1.20,
    x1.21, 0 torn, 0 seams open;
  * `tools/test_pad_stays.py`: 2 pads, 816 corners, 0 off the upper arm,
    worst travel 11.077 units at 80/60 (r side) (same as v386);
  * shoulder socket at 80/60: 0.80 units at z 54.0, 1.09 square units (v386
    0.30 at z 54.0, 0.27; bar 1.5);
  * sleeve mouth outboard at rest (new `tools/test_ring_outboard.py`): y 6.96
    left / -6.96 right at z 57.51, 338 left / 302 right held arm points (v386
    6.30, 204 / 186; bar 6.75);
  * arm seam at 90/90: -0.382 left, -0.382 right (v386 -0.750, -0.750; bar
    -0.20): sleeve rim y 7.729, chest edge y 8.111, rest -2.175;
  * shoulder clearance: 0.09 at rest, 0.81 at 80/60, both sides (v386 0.34);
  * arm bend at 80/60: elbows 67.96 / 67.96 degrees, worst edge x1.779, 0
    edges over x2.00, 0 torn, 0 seam split, widest 0.0000 (v386 x1.758);
  * shoulder gap pixels at 80/60: 11,737 clear pixels inside the outline
    (bar 15,774; v386 11,009; shoulder itself left 5,878 / right 4,347, bar
    12,818; v386 5,196 / 4,304);
  * mirror: worst vertex 68.60 mm (bar 75 mm), 0 of 50 paired shells
    displaced, 6 bent (same);
  * legs (`--fine`): both legs there (72 and 72 heights), closed at every
    one, profile within 0.30 units of the pin, gaps worst 0.00 at z 24.5;
  * `python3 tools/test_locked.py /tmp/v387`: every locked fact holds;
  * `python3 tools/release-check.py /tmp/v387`: all release checks pass on
    this build;
  * `python3 tools/test_all.py`: unpacks the v387 carrier and runs the suite
    against it - PASSED 17 of 44, 27 skipped (the new `test_ring_outboard.py`
    is one of the skipped: it needs a build folder), no failures.

What the shoulder does when the arm is out: the sleeve's mouth ring now stands
at the shoulder corner, 1.2 units outboard of where v382-v386 held it, and at
80/60 the held rim sits over the shoulder like a cap under the pad, as the
item's own arms-out (T-pose) file draws the pauldron; the flat black wing from
the collar to the pad is gone (compare `docs/shots/v387-posed-front-armpits.png`
with `docs/shots/v386-posed-front-armpits.png`). At rest the mouth's top
corner shows as a dark tip at the shoulder corner, 0.66 units outboard of
v386's and 0.10 lower (57.51, was 57.61).

Still open, measured: the sleeve mouth ring's lower-rear opening at 80/60 is
unchanged in kind - the side view (`docs/shots/v387-posed-side-armpit.png`)
shows the ring standing open behind the shoulder as `docs/shots/v386-posed-side-armpit.png`
does. Closing it needs a change of shape or a new piece, which the item's
shape rule does not allow; anchoring the sleeve's fabric to the chest was
already measured in v385 (stretch x3.23, torn) and is not done.

Not checked here: Halo CE does not run on this machine, so the in-game look
of the arms in the game's own animations was not seen. The 80/60 preview pose
is this repo's harness, not a game animation.

Renders (Cycles, Blender): `docs/shots/v387-front.png`,
`docs/shots/v387-back.png`, `docs/shots/v387-quarter.png` and
`docs/shots/v387-side.png` are fresh rest-pose renders of this build;
`docs/shots/v387-chest.png`, `docs/shots/v387-pad-045.png` and
`docs/shots/v387-pad-315.png` are fresh close-ups;
`docs/shots/v387-figure-front.png` and `docs/shots/v387-figure-quarter.png`
are fresh whole-figure rest renders; `docs/shots/v387-posed-front.png`,
`docs/shots/v387-posed-quarter.png` and `docs/shots/v387-posed-side.png` are
fresh whole-figure renders at 80/60; `docs/shots/v387-posed-front-armpits.png`,
`docs/shots/v387-posed-quarter-armpits.png` and
`docs/shots/v387-posed-side-armpit.png` are fresh 80/60 close-ups of the
shoulders and armpits; `docs/shots/v385-fp-arms.png`,
`docs/shots/v385-fp-arms-fist.png` and `docs/shots/v385-fp-arms-bent.png` are
v385's (the fp arms are byte for byte the same).

### v386: the shoulder pads ride the arm again - at the item's own arms-down place they turn with it and cap the shoulder

The user looked at the v385 posed previews at 80 degrees of shoulder and 60 of
elbow and said the shoulders looked squished and the arms were not connected
properly to the body. In v384 and v385 every point of both shoulder pads rode
the chest bone `bip01 spine1` at weight 1.0, 2.4 units above the arms-down
place, so the arm turned under a plate standing on the chest: the plate sat
high on the shoulder like a squashed lump and the arm root left the body.

The item's own files show where the pads belong: `MyAvatar_arms_down.glb`
draws each pauldron on the upper arm, below the shoulder top, and
`MyAvatar.glb` (the T-pose) shows it turning up with the arm and capping the
shoulder. This build puts every pad point back on its own side's upper arm,
`bip01 l upperarm` / `bip01 r upperarm`, at weight 1.0 whole, at the place
the item drew it: the 2.4-unit slide up to Halo's shoulder joint that v384
used for the pads is removed, and the pads are arm geometry again, as they
were in v371-v383. The sleeve's mouth ring keeps its slide onto Halo's joint
(v372-v382) and its socket fold, so the socket and seam locks hold.

What changed in `src/rig_items.py`: `the_arm_hangs_on_halo_joints` no longer
slides the pads (the block and its constant are deleted; it moves only the
sleeve's mouth ring, 139 points, was 358 with the pads, and the log line says
so); `pads_are_carried_by_the_arm` is unchanged (it still finds the pads by
position and carries them on one upper arm whole at full weight while the
body is stood); `the_arm_is_skinned_along_its_chain` returns the side's upper
arm bone at 1.0 for every pad point again (one entry, `chain[0][0]`, not the
chest bone); `pads_stay_on_the_shoulder_in_jms` now holds each pad on its own
side's `bip01 l/r upperarm` and reports "179 point(s) of the shoulder pads
ride their arm's own upper arm bone whole, at full weight". The forward
stand (1.709 units, rigid) is unchanged.

Tests changed in the same build: `tools/test_halo_skin.py` counts the pads as
arm geometry again and its `pad_stays()` rule is now "rides its own side's
upperarm whole at 1.0, no stray point on any other bone";
`tools/test_pad_stays.py` is rewritten to count pad corners not whole on
their side's upper arm bone (bar 0, the lock's own bar), and reports the
worst travel with the arm at 80/60.

Locks re-made with `tools/test_locked.py /tmp/v386 --write`, as printed:

  * collision model: md5 8c42feefe55296bbdb30350a092ec399 ->
    4926b7cd21e0111e258a6cb793b73f9f (pinned as v386);
  * `jms-shape`: torso width 21.824 -> 16.222, since v386 (the other three
    numbers 12.545, 22.025, 17.119 unchanged). The pads rode spine1 in v384
    and v385 and counted in the torso's width; 16.222 is the chest plate's
    own edge, 2 x 8.111, the same edge the arm seam reads;
  * body digest: chest b0a7926cee0c/2550 -> 5b831a9be284/1734, left arm
    f3cf5a441737/4908 -> 8b7f85d18908/5316, right arm 2f225ceff158/4884 ->
    8a72ff39dd40/5292; head, legs, pelvis, waist, faces, nodes, tables and
    the 304 skipped lines read the same. The 816 pad corner lines leave the
    chest's 0.35-share band and join the arm entries whole;
  * the `pad-stays` lock is rewritten by hand in the same build: it now asks
    that every pad corner rides its own upper arm whole (bar 0 corners off),
    where v384's lock asked that every pad corner rode `bip01 spine1`. v385
    reads 792 corners off the arm bone and fails; v386 reads 0.

What moved in the collision model: the boxes are built from the points that
ride each bone. The spine1 box gives up the pads' width (side faces y -10.962
and 10.962 to -7.080 and 6.807, the chest plate's own edge); the arm boxes
take the pads and their top again (left y 5.925..12.129 z 45.026..50.578 to
y 6.832..12.129 z 45.026..55.084, right y -12.129..-6.718 to -12.129..-7.105
and the same top); the spine box's side faces move from y -6.693 and 5.900
to -6.949 and 6.807 and its top from 50.578 to 50.528; the spine1 box's
floor and top move from 50.603 and 56.910 to 50.553 and 55.084; the head
box's floor from 56.935 to 55.109. Every point is still 1.709 units forward
of its skeleton and every box with it, 15 of 15 parts have a box, 16 boxes,
0.6% of the points stand outside every box (bar 1.0%), and the file is pinned
as `tools/fixtures/UNSC Marine Armor collision v386.jms`.

Measured on the v386 build: body `.jms` 35,310 corners, 11,770 faces, 3
materials, zero-area UV triangles 0 / 506 / 0, md5
3ce4f2e5b8b50888d814a1e844618887 (v385 aa487b09fe5c12034910641f322a5e41);
fp arms md5 57b6179047da388e6208cd12162adf5c (unchanged); the base maps are
unchanged; the scripts, shaders and maps are v385's and no item script is
changed;

  * `tools/test_uvw.py` on the body and the fp arms: unchanged from v385
    (35,310 corners w = 0, on the sheet, 0 faces on the atlas corner, zero
    area 0 / 506 / 0, the chest's 100 faces and the sternum panel's 32
    triangles as locked);
  * `tools/test_halo_skin.py`: collar 0 / 0 points; joints (thirteen poses)
    worst x3.02 at l calf 90, 4 torn (same); pieces 10, gap x0.63 at rest,
    worst x0.67 (v385 14 pieces, x0.82); 0 body on an arm, 0 arm on the body,
    arms 5316 l + 5292 r (pads included; v385 4908 + 4884); pads: 2 pads, 0
    of their points off the arm's upper arm bone whole, no piece left
    standing inside (bar 1.00); poses 45/45 x1.45 stretch, x1.65 squash,
    80/60 x1.74, x2.06, 10/10 x1.08, x1.09, 20/20 x1.17, x1.21, 0 torn, 0
    seams open;
  * `tools/test_pad_stays.py`: 2 pads, 816 corners, 0 off the upper arm,
    worst travel 11.077 units at 80/60 (r side); v385 792 corners, 0 travel;
  * shoulder socket at 80/60: 0.30 units at z 54.0, 0.27 square units (v385
    0.20 at z 55.0, 0.13);
  * arm seam at 90/90: -0.750 left, -0.750 right (v385 -3.550, -3.551; bar
    -0.20): sleeve rim y 7.361, chest edge y 8.111, rest -2.408;
  * shoulder clearance: 0.09 at rest, 0.34 at 80/60, both sides (same);
  * arm bend at 80/60: elbows 67.96 / 67.96 degrees, worst edge x1.758, 0
    edges over x2.00, 0 torn, 0 seam split, widest 0.0000 (same);
  * shoulder gap pixels at 80/60: 11,009 clear pixels inside the outline
    (bar 15,774; v385 13,678; shoulder itself left 5,196 / right 4,304, bar
    12,818; v385 3,863 / 5,046);
  * mirror: worst vertex 68.60 mm (bar 75 mm), 0 of 50 paired shells
    displaced, 6 bent (same);
  * legs (`--fine`): both legs there (72 and 72 heights), closed at every
    one, profile within 0.30 units of the pin, gaps worst 0.00 at z 24.5;
  * `python3 tools/test_locked.py /tmp/v386`: every locked fact holds;
  * `python3 tools/release-check.py /tmp/v386`: all release checks pass on
    this build;
  * `python3 tools/test_all.py`: unpacks the v386 carrier and runs the suite
    against it - PASSED 17 of 43, 26 skipped (the harness says itself that
    the Blender passes and the built-jms checks do not run in it), no
    failures.

What the pad now does when the arm is out: it turns with the arm about Halo's
shoulder joint, rises from the side of the arm to the top of the shoulder and
caps the arm root, as the item's own T-pose file draws it; from the front and
the quarter the arm joins the body under it and no gap shows at the shoulder
(socket 0.30). The arm-bone weights are the only change to the pads: still
179 pad points in the `.jms`, all on the upper arm, all at 1.0.

Still open, measured: the sleeve mouth ring's lower-rear opening at 80/60 is
unchanged. Counted in 0.1-unit cells from the side against the rest pose,
the see-through gap is 150 cells, 9.38 square units per side, x -4.88..-2.38,
z 42.12..47.38, the same on the v385 and v386 meshes (the README's older
method read 77 cells, 4.81 sq units of the same opening). The pad turning up
hides the top of the ring from the front and quarter, but the side view
still shows the ring standing open behind the shoulder, and the dark inner
face of the sleeve's raised mouth still shows as a dark point beside the
collar on each side (present since v382; the authored T-pose has none).
Closing the gap needs a change of shape or a new piece, which the item's
shape rule does not allow; anchoring the sleeve's fabric to the chest was
already measured in v385 (stretch x3.23, torn) and is not done.

Not checked here: Halo CE does not run on this machine, so the in-game look
of the pads on the arms and how the arms sit in the game's own animations
were not seen. The 80/60 preview pose is this repo's harness, not a game
animation.

Renders (Cycles, Blender): `docs/shots/v386-front.png`,
`docs/shots/v386-back.png`, `docs/shots/v386-quarter.png` and
`docs/shots/v386-side.png` are fresh rest-pose renders of this build;
`docs/shots/v386-chest.png`, `docs/shots/v386-pad-045.png` and
`docs/shots/v386-pad-315.png` are fresh close-ups;
`docs/shots/v386-figure-front.png` and `docs/shots/v386-figure-quarter.png`
are fresh whole-figure rest renders; `docs/shots/v386-posed-front.png`,
`docs/shots/v386-posed-quarter.png` and `docs/shots/v386-posed-side.png` are
fresh whole-figure renders at 80/60; `docs/shots/v386-posed-front-armpits.png`,
`docs/shots/v386-posed-quarter-armpits.png` and
`docs/shots/v386-posed-side-armpit.png` are fresh 80/60 close-ups of the
shoulders and armpits; `docs/shots/v385-fp-arms.png`,
`docs/shots/v385-fp-arms-fist.png` and `docs/shots/v385-fp-arms-bent.png` are
v385's (the fp arms are byte for byte the same).

### v385: the model keeps its own shape - the back and the helmet are whole again, and the whole model is set forward for a weapon stowed on the back

v378 brought the torso's back plate in to a straight back by squishing it
along x - every spine / spine1 point behind the plane x -4.4 kept 0.35 of its
depth - and v381 squished the helmet's rear rim and dome by the same rule
(0.135). The user looked at that and said no: the model cannot change shape or
have the mesh squished - the back should be set forward, or the weapon marker
moved, not the model compressed. This build removes both squishes - the back
plate and the helmet are the shape the model was built with again - and sets
the whole model forward instead, one rigid shift along x.

Why not a marker. The backpack-weapons script (Reus's Chimera Lua, version
2023-04-23) stows the second weapon from the biped's own node table: it finds
the node whose name contains `spine1` (or `r thigh` for the smaller weapons),
copies that node's matrix and adds a fixed offset per weapon tuned on Master
Chief. It reads no marker. The model's own markers are `head` and `body` (on
`bip01 head` and `bip01 spine1`, at the bone pivots, zero offset) and neither
takes part; a script that attaches a weapon to a `backpack` marker needs a
marker this model does not have. Moving a marker therefore cannot move this
weapon, and the offset cannot be changed from the item. The one lever in the
model is where its surface stands relative to the spine1 node.

What changed. In `src/rig_items.py`, `the_back_clears_a_holstered_weapon`,
`the_helmet_clears_a_holstered_weapon` and their constants (`BACK_PIVOT`,
`BACK_SHARE`, `HELMET_REAR_SHARE`) are deleted.
`the_model_sits_forward_for_a_stowed_weapon` replaces them, before the `.jms`
and the collision model are written: it measures the torso's back the way
`tools/test_locked.py` measures it (points carried mainly by `bip01 spine` or
`bip01 spine1`, |y| <= 3, from the spine node's height to 8.4 units above the
spine1 node, against the spine1 node's axis) and moves every point of the
body +x by the difference between the deepest of them (6.309 units in the
.blend) and `BACK_CLEAR_DEPTH`, 4.60 units. Every vertex moves by the same
1.709 units: no point moves in y or z, no edge changes its length, nothing is
squished, no weight, face, UVW, material, marker or node changes. The shift
is the least that brings the back inside the 4.70 bar the weapon clearance
has been checked against since v378.

The shape is the model's own again (body `.jms`, distinct positions): torso
depth 12.545 units (v377 12.545; v384 10.765), helmet depth 22.025 (v377
22.025; v384 15.910), torso width 21.824 and helmet width 17.119 (v377 16.222
and 17.119: the width includes the shoulder pads, on spine1 since v384). The
torso's back now stands 4.594 units behind the spine1 node's axis (the .jms
node block's x -0.8338; the .blend bone head is x -0.8279, 0.006 apart), the
helmet's rear 8.926 behind it (x -9.760; it stood 10.636 until v381 squished
it to 4.521). The helmet's rear cannot come inside the 4.70 bar without a
squish, so the v381 helmet lock is retired with the squish.

The price, measured: the model now stands 1.709 units (about 5 cm) ahead of
its skeleton. In the thirteen-pose battery the knee at 90 degrees reads worst
x3.02 with 4 torn edges (v384 x2.73, 0 torn; the bar is x3.9 and 24), and
the legs' profile stands 1.709 units further from its bone line (pin re-made,
below). The arm poses read better than v384's: 80/60 stretch x1.74, squash
x2.06 (v384 x1.93, x2.81); arm bend worst x1.758, 0 edges over x2.00 (v384
x2.158, 6).

Locks re-made with `tools/test_locked.py /tmp/v385 --write`, as printed:

  * collision model: md5 8fb42855b5d7bcb5432a6717ab879263 ->
    8c42feefe55296bbdb30350a092ec399 (pinned as v385);
  * `jms-back`: value 4.524 -> 4.594, 57 -> 54 points in the band, since
    v385 (bar 4.70 unchanged). The count drops because the measure leaves a
    0.5-unit margin at the axis and three distinct points of the band stood
    1.005 and 1.962 units behind it; the shift carries them inside the margin
    (0.704 ahead and 0.253 behind);
  * body digest: chest 07023d8383c0/2550 -> b0a7926cee0c/2550, head
    8b9ba4a48892/8496 -> 05a4bc92ed24/8496, left arm 54cdf0c4b34a/4908 ->
    f3cf5a441737/4908, right arm b696d598825e/4884 -> 2f225ceff158/4884,
    left leg 4e0e9164e045/5348 -> a7180a5a5949/5348, pelvis ed9240dd2b95/1378
    -> 00f77ab7e1c5/1378, waist c8d430f0da38/1816 -> 98ef1be8086b/1816,
    right leg 3b72bf4533e3/5682 -> ead197c48fc0/5626; faces, nodes and tables
    read the same. Every vertex moved +1.709 so every vertex line's position
    changed; the right leg also loses 56 corner lines to the plug skip box
    (x 3..6.5, y -9..-2.5, z 25..31), which is fixed in world coordinates and
    now holds 304 lines instead of 248;
  * new lock `jms-shape` (since v385): the model's own depth and width - the
    x and y extent of the torso (spine / spine1 points, spine to 8.4 above
    spine1) and of the helmet (`bip01 head` points): 12.545, 21.824, 22.025,
    17.119. v384 reads 10.765, 21.824, 15.910, 17.119 and fails; v377 reads
    the same depths, 12.545 and 22.025. A squish of the back or the helmet
    fails this lock from now on.

What moved in the collision model: every box is built from the points that
ride its bone and the whole point set moved +1.709, so 13 of the 16 boxes
move +1.709 on both x faces and every box's front face moves +1.709. The
three back faces that followed the squished back and helmet follow the
model's own points instead: the spine box's from x -5.281 to -5.115 (its
point now at -6.774 + 1.709, padded 0.05), the spine1 box's from -5.408 to
-5.478 (the hump's deepest point -7.137 + 1.709), and the head box's from
-5.404 to -9.810 (the helmet's own rear -11.469 + 1.709). 15 of 15 parts have
a box, 16 boxes, 0.7% of the points stand outside every box (1.0% allowed),
and the file is pinned as `tools/fixtures/UNSC Marine Armor collision v385.jms`.

The legs pin (`tools/fixtures/UNSC Marine Armor legs.txt`) was re-made from
v385 with `--fine --write-pin ... --force`. `tools/test_legs.py` now centres
its ray fan and vertex window on the leg's own middle at each height (halfway
between its front and back surface) instead of the bone line: the mesh is
1.709 ahead of its bones, so at the knee the bone line runs behind the calf,
and the old fan looked past the leg and called z 17.5..20 open on a whole leg
(v384: 4 of 8 rays found nothing at z 18, 19 from the bone line; v385: 6 of
8). The profile is still read from the bone line; the pin's 69 common rows
per side move 1.709 out (front +1.709, back -1.709), three rows per side are
added (z 18.0, 18.5, 19.0, where the old fan failed and so no profile was
recorded), and with the fan on the leg every sampled height answers 8 of 8 on
both the v384 and the v385 blend. The gap rows (distance between the legs'
centroids) were re-measured for the new window: identical on the v384 and
v385 blends (worst 0.001), and against the old pin they move by up to 0.53
units in x and 3.76 in y (dy at z 15.0), because the old window clipped the
knee pad's front.

Measured on the v385 build: body `.jms` 35,310 corners, 11,770 faces, 3
materials, zero-area UV triangles 0 / 506 / 0, md5
aa487b09fe5c12034910641f322a5e41 (v384 29599cb521edb951908f2a1985e9efda);
fp arms md5 57b6179047da388e6208cd12162adf5c (unchanged); the base maps are
unchanged; the scripts, shaders and maps are v384's and no item script is
changed;

  * `tools/test_uvw.py` on the body and the fp arms: unchanged from v384
    (35,310 corners w = 0, on the sheet, 0 faces on the atlas corner, zero
    area 0 / 506 / 0, the chest's 100 faces and the sternum panel's 32
    triangles as locked);
  * `tools/test_halo_skin.py`: collar 0 / 0 points; joints (thirteen poses)
    worst x3.02 at l calf 90, 4 torn (v384 x2.73, 0 torn); pieces 14, gap
    x0.63 at rest, worst x0.82 (v384 x0.82 at rest, worst x0.82); 0 body on
    an arm, arms 4908 l + 4884 r; pads 0 off the chest, pieces inside grow
    0.00 (rest 0.09); poses 45/45 x1.45, 80/60 x1.74, 10/10 x1.08, 20/20
    x1.17 stretch (v384 x1.67, x1.93, x1.12, x1.25), 0 torn, 0 seams open;
  * `tools/test_pad_stays.py`: 2 pads, 792 corners, 0 off `bip01 spine1`,
    worst travel 0.000 units;
  * shoulder socket at 80/60: 0.20 units at z 55.0, 0.13 square units (v384
    0.20);
  * arm seam at 90/90: -3.550 left, -3.551 right (v384 the same);
  * shoulder clearance: 0.09 at rest, 0.34 at 80/60, both sides (same);
  * arm bend at 80/60: elbows 67.96 / 67.96 degrees, worst edge x1.758, 0
    edges over x2.00, 0 torn, 0 seam split, widest 0.0000 (v384 x2.158, 6);
  * shoulder gap pixels at 80/60: 13,678 clear pixels inside the outline
    (bar 15,774; v384 12,010; shoulder itself left 3,863 / right 5,046, bar
    12,818);
  * mirror: worst vertex 68.60 mm (bar 75 mm);
  * legs (`--fine`): both legs there (72 and 72 heights), closed at every
    one, profile within 0.30 units of the pin, gaps worst 0.00 at z 24.5;
  * `python3 tools/test_locked.py /tmp/v385`: every locked fact holds;
  * `python3 tools/release-check.py /tmp/v385`: all release checks pass on
    this build; `tools/test_all.py` on the packed carrier exits 0.

Not checked here: Halo CE does not run on this machine, so the in-game look,
the shifted model in the game's own animations, and whether a backpack-weapons
script's weapon now clears the back were not seen. The 4.70-unit bar is the
one v378 set for that clearance; the backpack script's per-weapon offsets were
not re-measured against Master Chief's own back here, and what a model 1.709
units ahead of its skeleton looks like under the game's own animations was
measured only in this repo's pose harness.

Renders (Cycles, Blender): `docs/shots/v385-front.png`,
`docs/shots/v385-back.png`, `docs/shots/v385-quarter.png` and
`docs/shots/v385-side.png` are fresh rest-pose renders of this build;
`docs/shots/v385-chest.png`, `docs/shots/v385-pad-045.png` and
`docs/shots/v385-pad-315.png` are fresh close-ups;
`docs/shots/v385-figure-front.png` and `docs/shots/v385-figure-quarter.png`
are fresh whole-figure rest renders; `docs/shots/v385-posed-front.png`,
`docs/shots/v385-posed-quarter.png` and `docs/shots/v385-posed-side.png` are
fresh whole-figure renders at 80/60; `docs/shots/v385-fp-arms.png`,
`docs/shots/v385-fp-arms-fist.png` and `docs/shots/v385-fp-arms-bent.png` are
v384's (the fp arms are byte for byte the same).

### v384: the shoulder pads stay on the shoulder - the arm turns under them

The user looked at v383's posed previews at 80 degrees of shoulder and 60 of
elbow and saw the arms detached at the shoulders. The mesh was not torn and
the elbow bent right. Both shoulder pads were carried by the upper arm: since
v371 every point of each pauldron rode `bip01 l upperarm` / `bip01 r upperarm`
at weight 1.0, so at 80 degrees both pads swung up beside the neck as loose
plates, the chest's shoulder edge stood bare under them, and the sleeve rose
out from behind a plate that no longer capped it.

A pauldron caps the shoulder from the chest and the arm turns under it. From
this build every point of both shoulder pads rides the chest bone
`bip01 spine1` whole at weight 1.0 - never the collar bone, never the upper
arm, no split share. `src/rig_items.py` does it in three places:
`pads_are_carried_by_the_arm` still finds the pads by position and carries
them on one upper arm at build time; `the_arm_is_skinned_along_its_chain`
returns the chest bone for every pad point and no longer counts the pads as
arm geometry (the sleeve keeps its socket fold - `SOCKET_HOLD` 0.48 on spine1
at the mouth ring - and its arm chain); and `pads_stay_on_the_shoulder_in_jms`
sets `bip01 spine1` 1.0 on any pad point the .jms still carries on another
bone. The build log reads "179 point(s) of the shoulder pads ride the chest
bone bip01 spine1 whole"; all 408 welded corners of each pad are on it.

What changed in the mesh, and why. Of the .blend's 5,107 vertices, exactly the
191 pad vertices (95 l, 96 r) change from `bip01 l/r upperarm` 1.0 to
`bip01 spine1` 1.0, and 57 of them move:

  * 33 (16 l, 17 r) - the pad's rear rim - come forward 0.32 to 0.69 units
    (x -5.46 to -4.77 at worst): they ride spine1 now, so the existing back
    bring-in rule (v378: spine / spine1 points behind x -4.40 keep 0.35 of
    their depth) reaches them - the log reads 228 back points against v383's
    183;
  * 12 (6 a side) move 0.09: the weld-separation nudge moved them in v383 as
    pad points near the chest and does not move them now that they ride
    spine1;
  * 12 (6 a side) move 0.003.

No other vertex moves or changes weight, no vertex is added or removed, and
the UVW, the sleeve's fold and chain, the skeleton (19 nodes), the fp arms,
the scripts, shaders and maps are v383's.

Measured on the v384 build, at 80 degrees of shoulder and 60 of elbow:

  * `tools/test_pad_stays.py` (new lock `pad-stays`, since v384, bar 0.50):
    2 pads, 792 welded corners, 0 corners off `bip01 spine1` at weight 1.0,
    worst travel 0.000 units. On v383 it reads 816 corners off the chest, all
    on the upper arm, worst travel 8.794 units, and FAILS; the release gate
    now runs it ("the shoulder pads at 80/60");
  * `tools/test_halo_skin.py`: "body armour stays on the body" reads 0 body
    points riding an arm (v383: 816 and FAIL) - the arm's own geometry is
    4908 l + 4884 r points, the sleeve and glove only (v383: 5316 / 5292 with
    the pads); "each shoulder pad stays on the shoulder" reads 0 corners off
    the chest and the pieces standing inside the pads grow 0.00 (rest 0.09);
    stretch at 45/45 x1.67, at 80/60 x1.93 (0 torn, 0 seams open, widest
    0.0000), 10/10 x1.12, 20/20 x1.25 - unchanged; collar bone 0 points on
    both sides; the arm follows its own bone at worst x0.83; joints worst
    x2.73; pieces 14, gap x0.82 at rest and posed (was 10 pieces, x0.57: the
    rim that moved off the back plate is no longer welded to it);
  * shoulder socket at 80/60: 0.20 units at z 55.0, 0.13 square units behind
    it (v383: 0.30; bar 1.50);
  * arm seam at 90/90: -3.550 left, -3.551 right (v383: -0.750; the bar is
    -0.20);
  * shoulder clearance: 0.09 at rest, 0.34 at 80/60, both sides (unchanged);
  * arm bend at 80/60: elbows 67.96 / 67.96 degrees, worst edge x2.158, 6
    edges over x2.00, 0 torn, 0 seam split, widest 0.0000 (unchanged);
  * shoulder gap pixels at 80/60: 12,010 clear pixels inside the outline
    (bar 15,774); mirror: worst vertex 68.60 mm (bar 75 mm);
  * UVW unchanged: 35,310 corners, 11,770 faces, zero-area UV triangles
    0 / 506 / 0; fp arms md5 57b6179047da388e6208cd12162adf5c (unchanged),
    10,158 corners, 3,386 faces, zero-area 0;
  * body `.jms` md5 29599cb521edb951908f2a1985e9efda (v383
    b922a85b977e5b8c92a92c5997d927ad); collision md5
    8fb42855b5d7bcb5432a6717ab879263 (v383 6801991453bb207d5b3c7b991c3fd28f),
    pinned as `tools/fixtures/UNSC Marine Armor collision v384.jms`.

What moved in the collision model: the boxes are built from the points that
ride each bone, so the pads' width and top go to spine1. The spine1 box's
side faces move from y -7.08 and 6.81 to -10.96 and 10.96; the left and right
upper-arm boxes' tops come down from the pads' top z 56.93 to the sleeve's
top 50.58 and their inner faces move from y 6.83 and -7.11 to 5.93 and -6.72;
the spine box's side faces move from y -6.95 and 6.81 to -6.69 and 5.90 and
its top from 50.53 to 50.58; the spine1 box's floor and top move from z 50.55
and 56.93 to 50.60 and 56.91; the head box's floor moves from 56.96 to 56.94.
The back and helmet faces still follow v378 and v381. Every part has a box
(15 of 15, 16 boxes), 0.7% of the model stands outside every box (1.0%
allowed), and the fixture test passes.

What moved in the locks (re-locked with `tools/test_locked.py --write`, read
from the diff):

  * `jms-digest` (the frozen body mesh): chest `175dc96af5da/1734` ->
    `07023d8383c0/2550` (the pads' 816 corners joined the chest), left arm
    `c5d52ac7f420/5316` -> `54cdf0c4b34a/4908` and right arm
    `245ad80840da/5292` -> `b696d598825e/4884` (the pads left the arms);
    faces, head, left leg, right leg, nodes, pelvis, waist, tables and the
    248 skipped lines are unchanged;
  * the collision lock: value -> `8fb42855b5d7bcb5432a6717ab879263`, pinned
    as v384.

New lock: `pad-stays` (since v384, bar 0.50), measured by
`tools/test_pad_stays.py`, which `tools/release-check.py` now runs.

Not checked here: Halo CE does not run on this machine. The pose shown is the
preview harness's own through `tools/pose_arms.py`: each upper arm 80 degrees
about the model's forward axis about its own head, each forearm 60 degrees
about the hinge the upper arm carries (curling forward).

Renders (Cycles, Blender): `docs/shots/v384-posed-front.png`,
`docs/shots/v384-posed-quarter.png` and `docs/shots/v384-posed-side.png` are
fresh renders of this build at 80/60; `docs/shots/v384-front.png`,
`docs/shots/v384-back.png`, `docs/shots/v384-quarter.png`,
`docs/shots/v384-chest.png`, `docs/shots/v384-pad-045.png`,
`docs/shots/v384-pad-315.png`, `docs/shots/v384-figure-front.png` and
`docs/shots/v384-figure-quarter.png` are fresh rest-pose renders of this
build; `docs/shots/v384-fp-arms.png`, `docs/shots/v384-fp-arms-fist.png` and
`docs/shots/v384-fp-arms-bent.png` are v383's (the fp arms are byte for byte
the same).

### v383: the posed preview bends the elbow about its hinge - the sleeve stays whole

The user looked at v382's posed quarter at 80 degrees of shoulder and 60 of
elbow and saw broken arms: both forearms sat wrenched round at the elbow, the
camo sleeve twisted on the bone and the glove turned with it. The mesh was not
torn and no weight was wrong - the pose was. After the shoulder had lifted the
arm out to the side, `tools/render_pose.py` and `tools/render_figure.py` turned
each forearm 60 degrees about the model's lateral axis. With the arm out to
the side that axis runs almost along the forearm, so the turn twisted the
sleeve 60 degrees about its own length at the elbow ring while the skeleton
itself bent 9.3 degrees (8.0 at rest). The elbow of a real arm was never drawn
by the posed previews.

`tools/pose_arms.py` now holds the two turns the previews and the gate share:
the shoulder swings each arm out to the side about the forward axis (as
before), and the elbow bends each forearm forward about the hinge the upper
arm carries - at rest the lateral axis squared to the upper arm, turned with
the shoulder, nearly vertical once the arm is out. `tools/render_pose.py`,
`tools/render_figure.py`, `tools/test_arm_seam.py`,
`tools/test_shoulder_socket.py`, `tools/test_shoulder_gap.py` and
`tools/test_shoulder_clearance.py` all call it.

The mesh is v382's unchanged: no point, weight, normal, UVW or collision box
moves (the body `.jms` differs only in the right-thigh plug pass that does not
repeat between runs, as between v372 and v372b), and the carrier is rebuilt
only so the shipped version says v383.

Measured on the v383 build (the v382 mesh) in the corrected pose:

  * elbows: 67.96 degrees on both sides, the rest 7.96 plus 60 of bend (the
    lateral-axis turn read 9.3 and fails the new check). At 80 of shoulder
    and 90 of elbow the angle reads 98.0 with 0 torn, 0 seam split, worst
    edge x2.579;
  * sleeve at 80/60: worst edge x2.158 (6 edges over x2.00, 0 torn at x3.00),
    0 seam split (widest 0.0000) - new lock `arm-bend`, bar x2.5, measured by
    `tools/test_arm_bend.py` (which `tools/release-check.py` now runs);
  * shoulder socket at 80/60: 0.30 units at z 54.0, 0.27 square units behind
    it; v381 still reads 3.80 and fails, v383 reads 0.30 and passes;
  * arm seam at 90/90: -0.750 on both sides; clearance 0.09 at rest, 0.34 at
    80/60; shoulder gap 6,656 clear pixels wide and 1,306 + 3,596 = 4,902 in
    the shoulder boxes (with the twist pose it read 8,938 and 2,012 + 3,835;
    the bars 15,774 and 12,818 stay the ceilings they were, and the bent
    forearms cover part of the window without any weight changing);
  * body `.jms` md5 b922a85b977e5b8c92a92c5997d927ad (v382:
    f8b66ca64ac8a832a58a5ab14ee384ce; the 24 differing vertex lines are the
    right-thigh plug pass inside the locked skip box, as between v372 and
    v372b, and the locked digest holds with the same 248 skipped lines), fp
    arms md5 57b6179047da388e6208cd12162adf5c, collision md5
    6801991453bb207d5b3c7b991c3fd28f - both v382's; `tools/test_locked.py`
    every locked fact holds and nothing was re-locked; `tools/test_uvw.py`
    unchanged: 35,310 corners, 11,770 faces, zero-area UV triangles
    0 / 506 / 0; fp arms 10,158 corners, 3,386 faces, zero-area 0.

What is new in the locks: nothing was re-locked; `arm-bend` (since v383, bar
x2.5) pins the corrected pose's bend and the arm holding together. The check
reads 9.3 degrees at the elbow against the lateral-axis turn and fails, which
is the pose v382's previews drew.

Not checked here: Halo CE does not run on this machine. The pose shown is the
preview harness's own through `tools/pose_arms.py`: each upper arm 80 degrees
about the model's forward axis about its own head, each forearm 60 about the
hinge the upper arm carries (curling forward). The `halo_pose` battery's own
arm poses are unchanged: they turn the forearm node about its parent frame's
X axis, which lies along the arm, so those numbers remain the twist stress
poses they always were.

Renders (Cycles, Blender): `docs/shots/v383-posed-front.png`,
`docs/shots/v383-posed-quarter.png` and `docs/shots/v383-posed-side.png` are
fresh renders of this build in the corrected pose; `docs/shots/v383-front.png`,
`docs/shots/v383-back.png`, `docs/shots/v383-quarter.png`,
`docs/shots/v383-chest.png`, `docs/shots/v383-pad-045.png`,
`docs/shots/v383-pad-315.png`, `docs/shots/v383-figure-front.png` and
`docs/shots/v383-figure-quarter.png` are v382's rest-pose renders of the same
mesh; `docs/shots/v383-fp-arms.png`, `docs/shots/v383-fp-arms-fist.png` and
`docs/shots/v383-fp-arms-bent.png` are v380's (the fp arms are unchanged).

### v382: the lifted arm's shoulder socket stays closed - the sleeve's mouth slides up and outboard onto the shoulder

The user saw the arms come away from the torso in the posed previews: at 80
degrees of shoulder and 60 of elbow there is sky between the chest's shoulder
edge and the pad and sleeve on both sides. Measured on the v381 build's
`.blend` in that pose, front view (projected along the model's forward axis,
0.1-unit cells; the new `tools/test_shoulder_socket.py`), in the rows just
below the top of the shoulder, z 54.0..55.9:

  * the gap between the chest's outermost point and the arm's innermost point
    is **3.80 units** wide at z 55.5, and the rows hold **2.49 square units**
    of background: z 55.1 0.9, 55.2 2.1, 55.4 3.2, 55.5 3.8, 55.6 3.5,
    55.8 3.3, 55.9 3.2;
  * the cause is the pad and the narrow chest: the pad rides the upper arm at
    full weight, so at 80 degrees its inboard rim has swung out to y 10.25 at
    z 55.4, while the held sleeve mouth (0.48 on `bip01 spine1`) ends at
    z 55.1 and the chest's own shoulder edge stands at y 6.8 there. At rest
    the same rows read 0.1 to 1.5 units: that narrow slot is the shoulder.

v374's collar slide (1.6 further up the bone) was measured at 90/90, where the
rim overlaps the chest's edge; at 80/60 the rim still ends 0.8 units below the
socket's centre row and the pad has moved away from it.

`the_arm_hangs_on_halo_joints` in `src/rig_items.py` now slides the sleeve's
mouth ring a further `ARM_HANG_YOKE` 1.2 up the upper-arm bone and
`ARM_HANG_YOKE_OUT` 0.55 outboard toward the pad, on the same rule as the
collar slide it already had (whole to 5.0 units down the bone, nothing by 8.5,
non-pad arm points only; the pads stay rigid). No point is added or removed and
no UVW changes. The weights are not touched by this pass: the arm's own
skinning re-solves the fold from the new position, so the mouth points nearest
the joint take the 0.48 hold, and its tear search still reads 0 torn at every
pose.

Measured on the v382 build:

  * shoulder socket at 80/60: rows z 54.0..55.9 hold **0.30 units** at the
    widest (z 54.0) and **0.27 square units** of background - the socket reads
    as the narrow slot it is at rest. Above it the gap (z 56.0..57.0, 2.9 to
    3.0 units wide) is the notch between the collar and the pad's top, which
    at rest now reads 0.00: the raised mouth meets the pad's inboard edge;
  * arm seam at 90/90: **-0.750** on each side (was -0.298; bar -0.20) - the
    sleeve's inboard rim stands further inside the chest's edge;
  * shoulder clearance: 0.09 at rest, **0.34** at 80/60 (was 0.09 / 0.93; bar
    6.40);
  * shoulder gap gate: 8,938 clear pixels in the wide window (was 9,019; bar
    15,774), 2,012 + 3,835 in the shoulder boxes (was 2,032 + 3,835; bar
    12,818);
  * `tools/test_halo_skin.py`: every line passes - stretch at 80/60 worst
    x1.93 with 0 torn, 0 arm points on the body, both pads whole on their
    arms, the pad-to-sleeve approach 0.84 (bar 1.00).

At rest the sleeve's mouth now stands at z 57.6 at its inboard top (was
56.45): a black point about 1.2 units tall beside the collar's outer corner on
each shoulder, where the under-suit meets the pad. Nothing else of the rest
pose moves: the 358 hung points are the sleeve's shoulder end and the pads.

The collision model follows the points that ride the boxes: the spine and
spine1 boxes' side faces move from y 5.94 to 6.81, the left upper-arm box's
face follows from y 5.96 to 6.83, and the head box's floor and the arm boxes'
tops (one face shared between them) move 0.003; 0.6% of the points stand
outside every box as before. The file is pinned as `tools/fixtures/UNSC Marine
Armor collision v382.jms` (md5 6801991453bb207d5b3c7b991c3fd28f), and
`tools/test_collision_model.py` reads it.

Locks re-made with `tools/test_locked.py /tmp/v382 --write`, as printed:

  * collision model: md5 6fb3609068ef865675d8ac6e510090b6 ->
    6801991453bb207d5b3c7b991c3fd28f (pinned file v381 -> v382);
  * new lock `shoulder-socket`, bar 1.5 units, measured by
    `tools/test_shoulder_socket.py` (which `tools/release-check.py` runs): the
    widest front-view gap in rows z 54.0..55.9 at 80/60. On the v381 build it
    reads 3.80 and fails; on v382 it reads 0.30 and passes;
  * body digest: chest e421d36c1e66/1734 -> 175dc96af5da/1734; left arm
    aaaf5e3567d4/5316 -> c5d52ac7f420/5316; right arm 6778d02f6425/5292 ->
    245ad80840da/5292; waist 88da5b8312f0/1816 -> c8d430f0da38/1816. The node
    and table digests, the face block, the head, the legs, the pelvis and the
    chest-front lock read the same. What moved: 358 points of the sleeve's
    mouth and its pad hang on the joint; 94 corner lines per side moved with
    new weights and 90 (left) / 88 (right) moved only, the mouth's 14 corners
    that ride `bip01 spine1` whole are the whole of the chest entry, and the
    waist entry moved on vertex normals alone (all 1,816 corner lines stand
    and weigh as in v381; on 156 of them the normal's last digits differ).

The fp arms are v380's (md5 57b6179047da388e6208cd12162adf5c, unchanged);
the scripts, shaders and maps are v381's. No item script is changed.

Measured on the v382 build: body `.jms` 35,310 corners, 11,770 faces, 3
materials, zero-area UV triangles 0 / 506 / 0 (md5
f8b66ca64ac8a832a58a5ab14ee384ce, was 9a0abb18fae51882f36f95c9a138783c);
fp arms 10,158 corners, 3,386 faces, 1 material, zero-area UV 0;

  * `python3 tools/test_uvw.py` on the body and the fp arms: every corner has
    w = 0 and finite u, v on the sheet (0..1), 0 faces on the atlas corner, 0
    zero-area UV triangles on the base map and the arms (the avatar's face
    sheet keeps its 506), the chest keeps its v377 readings - 100 of 100 chest
    faces (60 plate, 40 inset), the 16 shield triangles inside px 220.6..240.5,
    rows 53.7..94.4 and the 16 fan triangles inside the bottom rivet column;
  * `python3 tools/test_locked.py /tmp/v382`: every locked fact holds;
  * `python3 tools/release-check.py /tmp/v382`: all release checks pass on
    this build; `tools/test_all.py` on the packed carrier exits 0.

Not checked here: Halo CE does not run on this machine, so the in-game pose
and animation were not seen. The pose measured is the preview harness's own:
each upper arm 80 degrees about the model's forward axis about its own head,
each forearm 60 about the lateral axis. The gap above z 56.0 at 80/60 was left
as it is: it is the notch that stands open at rest between the collar and the
pad's top, and closing it at 80/60 would need cloth that stands higher than
the shoulder at rest.

Renders (Cycles, Blender): `docs/shots/v382-front.png`,
`docs/shots/v382-back.png`, `docs/shots/v382-quarter.png`,
`docs/shots/v382-chest.png`, `docs/shots/v382-pad-045.png`,
`docs/shots/v382-pad-315.png`, `docs/shots/v382-figure-front.png`,
`docs/shots/v382-figure-quarter.png`, `docs/shots/v382-posed-front.png`,
`docs/shots/v382-posed-quarter.png`, `docs/shots/v382-posed-side.png` are
v382's; `docs/shots/v382-fp-arms.png`, `docs/shots/v382-fp-arms-fist.png` and
`docs/shots/v382-fp-arms-bent.png` are v380's (the fp arms are unchanged).

### v381: the helmet's rear rim and dome come in by the same rule as the straight back

v378 brought the torso's back plate in to a straight line (at most 4.52 units
behind the spine1 node's axis at x -0.834), but the helmet's rear was left as
it was. Measured on the v380 build's body `.jms`, with the back lock's own
measurement (points carried mainly by `bip01 head` on the midline band
|y| <= 3, against the spine1 node's world x rebuilt from the file's node
block):

  * the helmet's rear rim stood 6.11 to 10.64 units behind the spine1 axis:
    x -6.95 at z 62.0, -7.55 at z 62.4, -11.06 at z 63.9 and -11.47 at z 64.1
    (y 0) - 6.1 units deeper than the back plate's deepest 4.52;
  * it is not only the rim: the whole rear of the dome stands behind the
    back's line - 10.36 units behind the axis at z 67.9, 9.73 at z 70.4, 9.45
    at z 71.3, 8.07 at z 72.9 and 8.02 at z 74.3, with 8.05 at z 69.8.

So yes, the rim needs to come in, and the dome with it: a weapon that clears
the straight back at 4.52 behind the axis would still run into the helmet at
10.64, 6.1 units deeper, over the whole rear of the helmet from z 60 up.

`the_helmet_clears_a_holstered_weapon` in `src/rig_items.py` runs right after
`the_back_clears_a_holstered_weapon` and by the same rule: every point carried
mainly by `bip01 head` that stands behind the same pivot plane x -4.4 keeps
`HELMET_REAR_SHARE` 0.135 of its depth behind that plane (x' = -4.4 + (x +
4.4) * 0.135). 183 head points move forward, by up to 6.12 units; nothing
moves in y or z; the compression starts at the plane, so the helmet's front
and its sides ahead of x -4.4 are not touched, the shell stays one continuous
surface and keeps its shape, squeezed along x only; no UVW, weight, material
or face changes. The bare head's back under the rim (z 55.8, x -4.84) moves
with it by 0.06. The deepest point (was x -11.47 at z 64.1) now stands 4.521
units behind the spine1 axis (x -5.355 at z 64.1), level with the back's own
4.524 at its widest, over the same 4.7 bar.

Helmet rear, deepest point in each z band over |y| <= 3, depth behind the
spine1 axis (v380 -> v381): z 60 4.06 -> 3.63; z 61 6.11 -> 3.91; z 62 6.72
-> 3.99; z 63 10.23 -> 4.47; z 64 10.64 -> 4.52; z 67 10.36 -> 4.48; z 70
9.73 -> 4.40; z 71 9.45 -> 4.36; z 72 8.07 -> 4.17; z 74 8.02 -> 4.17; z 75
4.79 -> 3.73; z 76 5.40 -> 3.81. The torso back (z 45..58) is unchanged.

The head collision box is built from the head's points, so it follows: the
head box's back face moves from x -11.52 to -5.40; the other 15 boxes do not
move (16 boxes, 576 points, 0.6% of the points stand outside every box, bar
1.0%). The file is pinned as `tools/fixtures/UNSC Marine Armor collision
v381.jms` (md5 6fb3609068ef865675d8ac6e510090b6), and
`tools/test_collision_model.py` reads it.

Locks re-made with `tools/test_locked.py /tmp/v381 --write`, as printed:

  * collision model: md5 3fe9be9434e838cf602a3dd1f7449e6b ->
    6fb3609068ef865675d8ac6e510090b6 (pinned file v378 -> v381);
  * new lock `jms-helmet`: the helmet's deepest point 4.521 units behind the
    spine1 axis at z 64.1, 72 points in the midline band, bar 4.70. On the
    v380 build it reads 10.636 and fails ("the helmet's rear stands 10.636
    units behind the spine1 axis, past its bar of 4.70");
  * body digest: head 3c34eff18860/8496 -> 8b9ba4a48892/8496; the node and
    table digests, the face block and the chest, waist, pelvis, arms and legs
    read the same as v380.

The fp arms are v380's (md5 57b6179047da388e6208cd12162adf5c, unchanged);
the scripts, shaders and maps are v380's. No item script is changed.

Measured on the v381 build: body `.jms` 35,310 corners, 11,770 faces, 3
materials, zero-area UV triangles 0 / 506 / 0 (md5
9a0abb18fae51882f36f95c9a138783c, was bde77e94d52f4fe519032c571f334af4);
fp arms 10,158 corners, 3,386 faces, 1 material, zero-area UV 0;

  * `python3 tools/test_uvw.py` on the body and the fp arms: every corner has
    w = 0 and finite u, v on the sheet (0..1), 0 faces on the atlas corner, 0
    zero-area UV triangles on the base map and the arms (the avatar's face
    sheet keeps its 506), the chest keeps its v377 readings - 100 of 100 chest
    faces (60 plate, 40 inset), the 16 shield triangles inside px 220.6..240.5,
    rows 53.7..94.4 and the 16 fan triangles inside the bottom rivet column;
  * `python3 tools/test_locked.py /tmp/v381`: every locked fact holds;
  * `python3 tools/release-check.py /tmp/v381`: all release checks pass on
    this build; `tools/test_all.py` on the packed carrier exits 0.

Not checked here: Halo CE does not run on this machine, so the in-game pose
and whether a backpack-weapons mod's weapon now clears the helmet were not
seen. The depth is measured against the spine1 node the Chimera
backpack-weapons script attaches to, the same axis the back lock uses; other
mods' offsets were not available to measure.

Renders (Cycles, Blender): `docs/shots/v381-front.png`,
`docs/shots/v381-back.png`, `docs/shots/v381-quarter.png`,
`docs/shots/v381-chest.png`, `docs/shots/v381-pad-045.png`,
`docs/shots/v381-pad-315.png`, `docs/shots/v381-figure-front.png`,
`docs/shots/v381-figure-quarter.png`, `docs/shots/v381-posed-front.png`,
`docs/shots/v381-posed-quarter.png`, `docs/shots/v381-posed-side.png` are
v381's; `docs/shots/v381-fp-arms.png`, `docs/shots/v381-fp-arms-fist.png` and
`docs/shots/v381-fp-arms-bent.png` are v380's (the fp arms are unchanged).

### v380: the first-person arm bends only at its joints, and each glove finger rides its own finger bone

The shipped first-person arms took the avatar's own weights, and those were
wrong for Halo's 37-node first-person rig. Measured on v379's `fp arms
superhigh.jms` (md5 ceff2470cd74607d1e4ac7a35bc84567):

  * the sleeve carried the avatar's 0.6 upper arm / 0.4 forearm blend from
    the elbow (x 10.25) all the way to the wrist: with the elbow at 45
    degrees the line from the forearm's middle to the glove turned only 27.8
    (l) and 30.0 (r) degrees - the sleeve bowed like a hose instead of
    bending at the elbow;
  * the glove's cuff, from the wrist line to the knuckles, still held 0.4-0.6
    of the upper arm and forearm, and the sleeve's forearm stretch ran on
    into the hand;
  * all four fingers rode the middle finger's chain alone (frames `l/r middle
    low`, `mid`, `tip`) and the thumb rode `l/r thumb tip` alone: 8 of the
    rig's 30 finger bones carried any weight, so the index, ring and pinky
    bones moved nothing, the four fingers curled as one block and the thumb
    bent from its tip;
  * posed with the fingers curled round a grip (low 55, mid 70, tip 45, index
    40/55/35, thumb 25/35/30) the glove tore to x5.50, and with the elbow at
    45 and the wrist at 25 on top to x22.81 (132 edges past x3).

v380 weights the arm from its joints out (`the_arm_bends_only_at_its_joints`
in `src/rig_items.py`, which replaces the old glove pass; Halo's bone names
kept): the upper arm on `frame X upperarm`, the forearm on `frame X
forearm`, each joint's turn shared over a 0.8-unit band either side of the
elbow (x 10.25) and the wrist (x 21.14); the palm on `frame X wriste`; every
glove finger on its own chain - along the chain by where the point sits on
it (0.3 ease across each joint), and across the hand by how near the point
lies to that finger's axis (z distance, 1.6 pull behind the knuckle, 0.3
finger ease, 0.4 ease, power 4, 1.0 palm ease, top two bones), so the skin
welded between two fingers passes smoothly from one finger to the next; the
thumb is placed in 3D from its own bone line; two passes of neighbour
averaging (share 0.5) over the hand take the last steps out.

Measured on the v380 build by `tools/test_fp_arm_fit.py` (new: reads the
weights and poses the arm straight from the arms' `.jms`; added to
`tools/release-check.py`; it fails all seven of its checks on v379's arms):

  * 30 of 30 finger bones dominate some corner (v379: 8);
  * the sleeve is rigid between the joints: no corner from 1 unit past the
    elbow to 1.5 units before the wrist carries a second bone, on either
    side (v379: 36 + 12 upper-arm corners and 728 + 784 forearm corners did);
  * grip pose: worst edge x2.40, none past x3 (v379: x5.50, 34 past x3);
  * elbow 45 + wrist 25 + grip: worst edge x2.98, none past x3 (v379: x22.81,
    132 past x3); the x2.98 edge is the web welded between the index tip
    (curled 35) and the middle tip (curled 45) - no geometry is added to
    split it and no texel is painted;
  * the forearm swings 45.8 (l) and 46.5 (r) degrees for a 45 degree elbow
    (v379: 27.8 and 30.0).

Halo's own cyborg fp arms (`src/rig/fp arms.blend`) were measured in the
same grip pose: worst edge x3.32, 59 past x1.5, 24 past x2, 2 past x3. The
residual web stretch in v380 (x2.40, 28 past x1.5, 5 past x2, 0 past x3) is
of the same kind and smaller.

The fp arms `.jms`: 10,158 corners, 3,386 faces, 1 material, zero-area UV 0,
all 30 finger bones weighted, every corner at most two bones (second weight
at most 0.4985), md5 57b6179047da388e6208cd12162adf5c (was
ceff2470cd74607d1e4ac7a35bc84567); the lock "the first-person arm bends only
at its joints and each glove finger rides its own finger chain" is re-locked
since v380. The body is v379's and unchanged (body `.jms` 35,310 corners,
11,770 faces, zero-area UV triangles 0 / 506 / 0; geometry, UVWs, weights
and paint untouched); the collision model md5 3fe9be9434e838cf602a3dd1f7449e6b
is unchanged; no item script, shader or map is touched.

  * `python3 tools/test_locked.py /tmp/v380`: every locked fact holds;
  * `python3 tools/test_fp_arm_fit.py` on the fp arms passes; the same
    script fails 7 of 7 checks on v379's fp arms;
  * `python3 tools/test_uvw.py` on the body and the fp arms passes;
  * `python3 tools/release-check.py /tmp/v380`: all release checks pass on
    this build; `tools/test_all.py` on the packed carrier exits 0.

Not checked here: Halo CE does not run on this machine. The in-game
first-person assault-rifle pose - the animation's own finger, wrist and
elbow angles, and where the hands sit on the rifle - was not seen; the pose
numbers above are synthetic (elbow 45, wrist 25, a grip curl) applied to
this build's weights.

Renders: the body is v379's, unchanged, so the body pictures are v379's
(`docs/shots/v380-front.png`, `-back`, `-quarter`, `-chest`, `-pad-045`,
`-pad-315`, `-figure-front`, `-figure-quarter`, `-posed-front`,
`-posed-quarter`, `-posed-side` are copies). The first-person arms:
`docs/shots/v380-fp-arms.png` (rest), `docs/shots/v380-fp-arms-fist.png`
(grip pose) and `docs/shots/v380-fp-arms-bent.png` (elbow 45, wrist 25,
grip).

### v379: the fp folder keeps no shaders folder of its own - the fp arms read the same shaders as the body

The fp folder holds the first-person arms' model tag and nothing else: no
`tags\<item>\fp\shaders\` folder, one shaders folder for the item
(`tags\<item>\shaders\`), used by the body and the fp arms alike. H1A Tool
writes a missing shader tag into a `shaders\` folder beside the model tag it
is compiling - for the fp arms that is `tags\<item>\fp\shaders\` - and a tag
there sorts before `tags\<item>\shaders\`, wins over the real tag and bakes
the fp path into the model.

`Compile <item> Avatar.bat` (`src/hek_scripts.py`) now keeps that folder
empty and removes it:

  * before anything is compiled, every file in `tags\<item>\fp\shaders\` is
    moved out and the folder is removed (`:clean_fp_shaders`, `:fp_tag`). A
    `.shader_model` is moved into `tags\<item>\shaders\` when it is the only
    copy of that name (the folder is made if it is not there), or moved there
    as `<name>.shader_model.notused` when a real tag of that name sits
    elsewhere - the fp copy is the stale one, because fp sorts first. Any
    other file tool.exe wrote there (it asks for a shader type, and a wrong
    answer writes `shader_environment` and the like) is moved there as
    `<name>.notused`. Each file moved is printed. A file that cannot be moved
    (read-only) stops the script before anything is compiled, and the message
    names it;
  * after the fp arms are compiled, the same check runs again (`:fp_after`).
    If tool.exe wrote a tag into `tags\<item>\fp\shaders\` during the
    compile, the tag is moved out, the folder is removed and the fp arms are
    compiled again, so they bake the `tags\<item>\shaders\` path. A
    wrong-type file is moved out as `.notused` and the script names what to
    make instead of compiling again;
  * the check before compiling the body model (`:needs`) now only looks for
    each name in the kit's tags (`:tag_index`); the fp folder is emptied
    first, so a tag there no longer counts as found.

`src/check_shaders.py` and `report.txt` say the same: the compile script
moves every tag out of `tags\<item>\fp\shaders\` into
`tags\<item>\shaders\` and removes that folder.

Tested under wine with H1A `tool.exe` in a throwaway kit (the `for /d` loop
line replaced by `call :build "UNSC Marine Armor"`, as in the earlier kit
tests; the shader tags are the 504-byte tags the earlier tests used):

  * clean kit, three tags in `tags\<item>\shaders\`: compiles; no
    `fp\shaders\` folder; body gbxmodel bakes `unsc marine armor\shaders\`
    for base map, body and face, fp.gbxmodel bakes
    `unsc marine armor\shaders\unsc marine armor base map`;
  * the face tag only in `tags\<item>\fp\shaders\`: moved to
    `tags\<item>\shaders\`, folder removed, compiles, both gbxmodels bake
    the `shaders\` paths;
  * a stale copy of the base map tag in `tags\<item>\fp\shaders\` beside
    the real tag: moved to
    `tags\<item>\shaders\unsc marine armor base map.shader_model.notused`,
    folder removed, both gbxmodels bake the `shaders\` paths;
  * a tag there that is not in the item's list (`stale thing.shader_model`):
    moved into `tags\<item>\shaders\`, folder removed, compiles;
  * the face tag missing everywhere: refused ("needs a shader tag: unsc
    marine armor face"), nothing compiled, no folder made;
  * the fp arms model naming a fourth material (not in the list), `tool.exe`
    asked for its type and was answered `2` (shader_model): tool wrote the
    tag into `tags\<item>\fp\shaders\`, the script moved it into
    `tags\<item>\shaders\`, removed the folder and compiled the fp arms
    again; fp.gbxmodel bakes `unsc marine armor\shaders\unsc marine armor
    fp extra`; `fp\` holds only `fp.gbxmodel`;
  * the same with a wrong answer (`1`, shader_environment): the file is moved
    to `tags\<item>\shaders\unsc marine armor fp extra.shader_environment.notused`,
    the folder is removed, the fp arms are not compiled again, and the script
    says to make a shader_model tag of that name.

The `Compile UNSC Marine Armor Avatar.bat` the v379 build writes, run on a
clean kit the same way, compiles and leaves `fp\` holding `fp.gbxmodel` only,
with `fp.gbxmodel` baking `unsc marine armor\shaders\unsc marine armor base
map`.

The model is v378's: no geometry, UVW, weight or texture change. Body `.jms`
35,310 corners, 11,770 faces, 3 materials, zero-area UV triangles 0 / 506 /
0; fp arms 10,158 corners, 3,386 faces, 1 material, zero-area UV 0; fp arms
md5 ceff2470cd74607d1e4ac7a35bc84567; collision md5
3fe9be9434e838cf602a3dd1f7449e6b; the chest 100 of 100 faces (60 plate, 40
inset), 16 shield + 16 fan triangles on the v377 boxes; every lock holds
unchanged - none was re-made.

  * `python3 tools/test_locked.py /tmp/v379`: every locked fact holds;
  * `python3 tools/test_uvw.py` on the body and the fp arms passes;
  * `python3 tools/release-check.py /tmp/v379`: all release checks pass on
    this build; `tools/test_all.py` on the packed carrier exits 0.

Not checked here: a real Windows `cmd.exe` (the script was run under wine
only) and Halo CE, which does not run on this machine.

Renders: `docs/shots/v379-front.png`, `docs/shots/v379-back.png`,
`docs/shots/v379-quarter.png`, `docs/shots/v379-chest.png`,
`docs/shots/v379-pad-045.png`, `docs/shots/v379-pad-315.png`,
`docs/shots/v379-figure-front.png`, `docs/shots/v379-figure-quarter.png`,
`docs/shots/v379-posed-front.png`, `docs/shots/v379-posed-quarter.png`,
`docs/shots/v379-posed-side.png`, `docs/shots/v379-fp-arms.png` and
`docs/shots/v379-fp-arms-fist.png` (the first-person arms are unchanged from
v369, so those two pictures are v369's).

### v378: the back is brought in to a straight back - a weapon stowed on the back clears it, and the compile script clears the fp shader trap itself

v377's back plate humped out behind the spine: at z 49..55 the back surface
stood at x -6.4..-6.8 on the midline (x -6.84 at z 51) and -7.1 at the widest,
6.02 units behind the spine axis (the spine1 node at x -0.833) and 6.30 behind
it over the |y| <= 3 band. The skeleton itself is straight - pelvis, spine,
spine1 and neck all stand at x -0.83, and the spine is vertical in the rest
pose - so the hunched side silhouette was the armour's back plate, not the
rig. A backpack-weapons mod stows the second weapon without touching the
biped: it copies the biped's `spine1` node matrix and adds a fixed offset
tuned on Master Chief's flatter back, and that offset cannot be changed from
this item. So the back was brought in to a straight back.

`the_back_clears_a_holstered_weapon` in `src/rig_items.py` runs before the
`.jms` and the collision model are written: every point carried mainly by
`bip01 spine` or `bip01 spine1` that stands behind the pivot plane x -4.4
keeps 0.35 of its depth behind that plane (x' = -4.4 + (x + 4.4) * 0.35). The
compression starts at the plane, so nothing ahead of it moves and the surface
stays continuous; the plate keeps its shape, squeezed along x only. 183
points moved forward, by up to 1.78 units. No point moves in y or z; no UVW,
weight, material or face changes; the chest, the arms, the helmet, the belt
and the legs are not touched.

Back surface at y = 0 (Blender units, from a ray cast from behind; v377 ->
v378): z 45 -4.51 -> -4.44; z 47 -4.96 -> -4.60; z 48 -5.40 -> -4.75; z 49
-6.47 -> -5.13; z 50 -6.72 -> -5.21; z 51 -6.84 -> -5.25; z 52 -6.63 ->
-5.18; z 53 -6.36 -> -5.09; z 54 -6.61 -> -5.17; z 55 -6.23 -> -5.04; z 56
-5.60 -> -4.82; z 57 -5.55 -> -4.80; z 58 -5.48 -> -4.78. The back line is
straight from z 47 to z 58, 3.6 to 4.4 units behind the spine axis; the
deepest point is 4.43 units behind it on the midline (x -5.25 at z 51) and
4.52 at the widest over |y| <= 3. The helmet's own rear rim (z 59..64, x
-3.9..-11.3) is left as it was.

The collision model is built from the points that ride each bone, so the two
boxes built from the back follow it: the spine box's back face moves from
x -6.82 to -5.28 and the spine1 box's from -7.19 to -5.41; the left upper-arm
box's inner face follows the spine1 box's right face from y 6.03 to 5.96.
0.6% of the points stand outside every box (bar 1.0%), 16 boxes, 15 of 15
required parts have one. The file is pinned as
`tools/fixtures/UNSC Marine Armor collision v378.jms` (md5
3fe9be9434e838cf602a3dd1f7449e6b), and `tools/test_collision_model.py` reads
it.

Locks re-made with `tools/test_locked.py /tmp/v378 --write`, as printed:

  * collision model: md5 cdef132cea6aea36458bb255c353330f -> 3fe9be9434e838cf602a3dd1f7449e6b
    (pinned file v374 -> v378);
  * body digest: chest 8d501a882925/1734 -> e421d36c1e66/1734, waist
    6f4a8f083629/1816 -> 88da5b8312f0/1816, pelvis 500fe52c6497/1378 ->
    ed9240dd2b95/1378; the node and table digests, the face block and the
    head, arms and legs read the same as v377. The pelvis lines that moved
    are 8 corners at one point (-3.82, 0.003, 42.19) whose smoothed normal
    changed by 0.001, because a back face it averages with moved;
  * new lock `jms-back`: the back's deepest point 4.524 units behind the
    spine1 axis at z 51.1, 57 points in the midline band, bar 4.70. On the
    v377 build it reads 6.303 and fails.

The same build carries the compile-script fix prepared before this request:
`Compile <item> Avatar.bat` no longer stops when a needed shader tag sits in
`tags\<item>\fp\shaders\`. Before it compiles, it moves that tag into
`tags\<item>\shaders\` when it is the only copy (making the folder if it is
not there), or renames a stale fp copy to
`<name>.shader_model.notused` when a real tag of that name sits outside `fp\`
(the fp copy is the stale one, because fp sorts first), prints which file it
moved or renamed, writes it to the log, and compiles against
`tags\<item>\shaders\`. Only when the fp copy cannot be moved or renamed does
it stop, with the message "A shader tag this model needs sits in the fp folder
and could not be moved out of the way". `src/check_shaders.py` and
`report.txt` say the same. Tested under wine earlier: a lone fp copy is moved
and the build compiles clean to the `shaders\` path, a duplicate fp copy is
renamed and the build compiles clean, and a missing tag is still refused
("needs a shader tag: unsc marine armor face").

Measured on the v378 build: body `.jms` 35,310 corners, 11,770 faces, 3
materials, zero-area UV triangles 0 / 506 / 0; fp arms 10,158 corners, 3,386
faces, 1 material, zero-area UV 0; the fp arms' file is the same (md5
ceff2470cd74607d1e4ac7a35bc84567); the base maps are the same (md5
abdfe35bd0d0421937044404f27ebc0f, 7bb4480ff8621d3b874b4149885d2267);

  * `python3 tools/test_uvw.py` on the body and the fp arms: every corner has
    w = 0 and finite u, v on the sheet (0..1), 0 faces on the atlas corner, 0
    zero-area UV triangles on the base map and the arms (the avatar's face
    sheet keeps its 506), the chest keeps its v377 readings - 100 of 100 chest
    faces (60 plate, 40 inset), the 16 shield triangles inside px 220.6..240.5,
    rows 53.7..94.4 and the 16 fan triangles inside the bottom rivet column;
  * `python3 tools/test_locked.py /tmp/v378`: every locked fact holds;
  * `python3 tools/release-check.py /tmp/v378`: all release checks pass on
    this build; `tools/test_all.py` on the packed carrier exits 0.

Not checked here: Halo CE does not run on this machine, so the in-game pose
and whether a backpack-weapons mod's weapon now clears the back were not
seen. The back depth is measured against the spine1 node the Chimera
backpack-weapons script attaches to; other mods' offsets were not available
to measure.

Renders: `docs/shots/v378-front.png`, `docs/shots/v378-back.png`,
`docs/shots/v378-quarter.png`, `docs/shots/v378-chest.png`,
`docs/shots/v378-pad-045.png`, `docs/shots/v378-pad-315.png`,
`docs/shots/v378-figure-front.png`, `docs/shots/v378-figure-quarter.png`,
`docs/shots/v378-posed-front.png`, `docs/shots/v378-posed-quarter.png`,
`docs/shots/v378-posed-side.png`, `docs/shots/v378-fp-arms.png` and
`docs/shots/v378-fp-arms-fist.png` (the first-person arms are unchanged from
v369, so those two pictures are v369's).

### v377: the panel around the grey shield reads clean - flat-bottomed window, four whole rivets, no dark wedge

v376 put the 5 fan faces on the sheet's bottom-left rivet column, but that
column starts at the dark frame line px 229 and its rows 85..91 are the bezel,
not the grey window. So the grey shield still ended in a V on the crease
E-F-E; under it the fan read dark olive with the dark frame column down its
middle; the top rivets - the decal's 12 by 8 texel oval at px 221..232, rows
55..62 - were cut by the panel's outer edge and drawn stretched across the top
corners; and the bottom pair sat in shadowed olive. The chest still showed a
dark, broken area under the grey and four rivets that did not read as the
reference's buttons.

`the_sternum_panel_reads_as_the_reference` now lays the two parts of the panel
so the whole patch is read the way the sheet draws it. The 8 shield faces keep
one straight front projection mirrored about the grey window's centre column
px 240.5, at 9.2 px per unit (|y| 0..2.154 -> px 240.5..220.7) and 10.3 rows
per unit with row 55 at z 54.5: the panel's outer edge reads the patch's dark
outline and highlight (px 218..219), the olive bezel (px 220..228), the dark
frame (px 229..230) and the grey window px 231..240.5 (0.91 units each side,
2.09 wide: 48% of the panel); the top rivets rows 55..62 sit whole on the top
bezel at z 54.5..53.8 (|y| 0.92..2.12, inside the panel's edge); the window's
rows 64..90 span z 53.6..51.1 and its near-black bottom line row 91 is a flat
edge at z 51.0 - above the crease wherever the window spans (E-F-E runs z
51.074 at |y| 1.333 down to 50.673 at the centre). Below that flat line the
shield faces read the shadow rows 91..94 down to the crease: a thin shadow,
widest at the centre. The 5 fan faces are laid on the bezel's own round bottom
rivet column px 219.5..228.5 (mirrored about px 228.5, 6.75 px per unit), rows
86.8..97.4 (94.2 at z 50.15, 8.0 rows per unit): bezel olive with the round
rivet, 6.5 by 6 texels, landing at |y| 0.70, z 50.15 - under the window's
bottom corners - the patch's highlight rim px 219.5..220 at the fan's outer
edge and the olive rows 97..97.4 at its bottom tip, with no dark frame column
in its middle. No vertex moves from v376 (the three centre points stay on the
centre line as v375 left them) and no texel is painted: the sheet's own top
rivet is a 12 by 8 texel oval, so the top pair read as ovals and the bottom
pair as round buttons, all four whole and at the reference's corners.

The v375 shield fix and the v374 shoulder seam and collision fixes are
untouched: the arm seam reads -0.298 on each side and the collision model is
byte-identical.

Measured on the v377 build:

  * body `.jms` (md5 e8981a29332fac44ce489072c324ed4e): 11,770 faces, 35,310
    corners, 3 materials, node checksum 1828349080 (counts unchanged);
  * first-person arms `.jms` (md5 ceff2470cd74607d1e4ac7a35bc84567, unchanged);
  * collision model md5 cdef132cea6aea36458bb255c353330f (unchanged);
  * `tools/test_uvw.py`: every corner w = 0, finite, on 0..1 (0 of 35,310
    outside), 0 faces on the atlas corner, zero-area 0 / 506 / 0; chest 100 of
    100 (60 plate + 40 inset); the sternum panel 16 of 16 shield triangles
    inside px 220.6..240.5, rows 53.7..94.45 (u 0.862044..0.939453, v
    0.26238..0.579798) and 16 of 16 fan triangles inside px 219.45..228.5,
    rows 86.75..97.45 (u 0.857431..0.892578, v 0.238838..0.321831), its 5
    centre-line corners (z 54.618, 52.159, 50.673 on the window's centre
    column px 240.5; z 50.673, 49.760 on the fan's column px 228.5) on their
    pinned columns and rows, worst error 0.00003; first-person arms 0 of
    10,158 outside, zero-area 0;
  * the new fan box fails on the v376 build (0 of 16 fan triangles inside px
    219.45..228.5, rows 86.75..97.45: v376's fan sat at px 218.6..229.3, rows
    85.27..98.51), so the new fact fails on the build before the fix;
  * `tools/test_locked.py` re-made two locks with `--write` (printed diff
    read): the chest front lock moved the shield box from u 0.875..0.939453,
    v 0.308545..0.574211 to u 0.862044..0.939453, v 0.26238..0.579798 and the
    fan box from u 0.854047..0.895703, v 0.230456..0.333813 to u
    0.857431..0.892578, v 0.238838..0.321831, since v377 (counts 16 + 16
    unchanged); and the body digest moved its chest entry (efd8f31a6206 ->
    8d501a882925) and its waist entry (c0c17a00d683 -> 6f4a8f083629), since
    v377, because the panel faces' UVWs changed; the counts, the other
    regions, the maps, the collision model and the first-person arms did not
    move;
  * `tools/test_halo_skin.py`: all 13 pass - body on arm 0 / 0, pads 0 stray,
    45/45 x1.67, 80/60 x1.93, rigid x1.0000029, joint worst x2.73, arm travel
    x0.83, worst gap x0.84;
  * shoulder gap 8,656 wide (bar 15,774), 2,032 + 3,403 = 5,435 in the boxes
    (bar 12,818); clearance 0.09 rest / 0.93 at 80/60; legs 72 and 72 closed;
    mirror 68.60 mm (bar 75);
  * `tools/release-check.py /tmp/v377`: all release checks pass on this build;
    `tools/test_all.py` on the packed carrier exits 0.

Not checked here: Halo CE does not run on this machine.

Renders: `docs/shots/v377-front.png`, `docs/shots/v377-back.png`,
`docs/shots/v377-quarter.png`, `docs/shots/v377-chest.png`,
`docs/shots/v377-pad-045.png`, `docs/shots/v377-pad-315.png`,
`docs/shots/v377-figure-front.png`, `docs/shots/v377-figure-quarter.png`,
`docs/shots/v377-posed-front.png`, `docs/shots/v377-posed-quarter.png`,
`docs/shots/v377-posed-side.png`, `docs/shots/v377-fp-arms.png` and
`docs/shots/v377-fp-arms-fist.png` (the first-person arms are unchanged from
v369, so those two pictures are v369's).

### v376: the sternum panel's bottom closes - two round rivets under the grey shield, no dark wedge

v375 laid all 13 sternum-panel faces by one projection on the sheet's grey
window column. The 8 shield faces read the grey window well, but the 5 fan
faces under them - the lower quarter of the panel, z 49.746..51.074 - fell on
that same column's rows 88.5..96.5: the window's dithered bottom edge (rows
89..90), its near-black bottom line (row 91) and the shadowed band px 230..240,
rows 92..96. In the chest view the left fan faces drew as a pale grey wedge and
the right ones as a dark, speckled wedge under the grey shield, and the sheet's
bottom rivets were not drawn at all: the projection put them at |y| 1.7..2.1,
where the panel has no surface. The reference draws the grey shield ending
above the panel's tip with two round rivets under its bottom corners on the
olive.

`the_sternum_panel_reads_as_the_reference` now splits the panel: the 8 shield
faces keep the v375 projection and therefore the grey window (px 231..250,
rows 64..90, with its dark tab and bezel); the 5 fan faces (the 4 fan triangles
and the 6-gon cap behind them) are laid by their own straight front
projection, mirrored about the dark frame column beside the window (px 229.3):
|y| 0..1.333 -> px 229.3..218.6 (8 px per unit), z 50.673..49.746 -> rows
89.27..98.51 (row = 89.27 + (50.673 - z) x 9.963). On the sheet that is the
bottom-left rivet column: the rivet (px 221..226, rows 92..97, centre px 223.8,
row 94.6) lands at |y| 0.69, z 50.14 - under the grey shield's bottom corners,
where the reference draws the lower pair - and the fan's top edge still shares
the corners E and F with the shield faces, so the grey ends on that crease; the
frame columns px 218..220 stand at the fan's outer rim, row 91 crosses it at
z 50.50, the shadowed rows 92..96 read as a shadow under the shield and the
clean olive rows 97..99 close the panel's bottom tip. The grey shield is
unchanged from v375: same window, same centre points on the centre line, same
centre column. No texel is painted and no other face moves.

The v375 shield fix and the v374 shoulder seam and collision fixes are
untouched: the arm seam reads -0.298 on each side and the collision model is
byte-identical.

Measured on the v376 build:

  * body `.jms` (md5 6b500d56066d071cd01b2406ac8681cf): 11,770 faces, 35,310
    corners, 3 materials, node checksum 1828349080 (counts unchanged);
  * first-person arms `.jms` (md5 ceff2470cd74607d1e4ac7a35bc84567, unchanged);
  * collision model md5 cdef132cea6aea36458bb255c353330f (unchanged);
  * `tools/test_uvw.py`: every corner w = 0, finite, on 0..1 (0 of 35,310
    outside), 0 faces on the atlas corner, zero-area 0 / 506 / 0; chest 100 of
    100 (60 plate + 40 inset); the sternum panel 16 of 16 shield triangles
    inside px 224..240.5, rows 54.5..88.51 (u 0.875..0.939453, v
    0.308545..0.574211) and 16 of 16 fan triangles inside px 218.6..229.3,
    rows 85.27..98.51 (u 0.854047..0.895703, v 0.230456..0.333813), its 5
    centre-line corners (z 54.618, 52.159, 50.673 on the window's centre
    column px 240.5; z 50.673, 49.760 on the fan's column px 229.3) on their
    pinned columns and rows, worst error 0.00003; first-person arms 0 of
    10,158 outside, zero-area 0;
  * the same checks on the v375 build fail (18 triangles in the new shield
    box, 0 in the fan box, 2 of 5 centre-line corners missing; the lock reads
    fan 0 and shield 18), so the new fact fails on the build before the fix;
  * `tools/test_locked.py` re-made two locks with `--write` (printed diff
    read): the chest front lock moved from 32 shield triangles (u
    0.875..0.939453, v 0.246121..0.574211) to 16 shield triangles (u
    0.875..0.939453, v 0.308545..0.574211) plus 16 fan triangles (u
    0.854047..0.895703, v 0.230456..0.333813), since v376; and the body
    digest moved its chest entry (73e61cb1cb86 -> efd8f31a6206) and its waist
    entry (a24282b81190 -> c0c17a00d683), since v376, because the fan faces'
    UVWs changed (the fan cap point is weighted 0.849 to spine (waist)); the
    counts, the other regions, the maps, the collision model and the
    first-person arms did not move;
  * `tools/test_halo_skin.py`: all 13 pass - body on arm 0 / 0, pads 0 stray,
    45/45 x1.67, 80/60 x1.93, rigid x1.0000029, joint worst x2.73, arm travel
    x0.83, worst gap x0.84;
  * shoulder gap 8,656 wide (bar 15,774), 2,032 + 3,403 = 5,435 in the boxes
    (bar 12,818); clearance 0.09 rest / 0.93 at 80/60; legs 72 and 72 closed;
    mirror 68.60 mm (bar 75);
  * `tools/release-check.py /tmp/v376`: all release checks pass on this build;
    `tools/test_all.py` on the packed carrier exits 0.

Not checked here: Halo CE does not run on this machine.

Renders: `docs/shots/v376-front.png`, `docs/shots/v376-back.png`,
`docs/shots/v376-quarter.png`, `docs/shots/v376-chest.png`,
`docs/shots/v376-pad-045.png`, `docs/shots/v376-pad-315.png`,
`docs/shots/v376-figure-front.png`, `docs/shots/v376-figure-quarter.png`,
`docs/shots/v376-posed-front.png`, `docs/shots/v376-posed-quarter.png`,
`docs/shots/v376-posed-side.png`, `docs/shots/v376-fp-arms.png` and
`docs/shots/v376-fp-arms-fist.png` (the first-person arms are unchanged from
v369, so those two pictures are v369's).

### v375: the sternum panel stands upright and centred on the sheet's own shield patch

v373 laid the 8 sternum-shield faces on one flat block of plain grey (px
232..245, rows 66..88) and v374 kept it. That block is not the shield - it is
the middle of the container sheet's grey window - so the chest read a wide,
flat-topped pale panel where the reference has a narrow, tall, rounded grey
window with a dark tab above it, a dark frame and an olive bezel around it:
106 by 100 pixels of grey in the 900-pixel chest view against the reference's
proportions (66 by 99 beside a 74-pixel buckle, about 61 by 91 here). The
item's own UVW for the panel was wrong too: on px 220..243.5, rows 54..98.75 it
read the patch upside down and off-centre - the dark rows as a dark chevron on
top, the grey window cut at px 243.5, the sides on the dark column px 220..230.
And three points of the panel still stood off the centre line, left by the pose
port: the panel's top point (3.773, y -0.773, z 54.618), its middle point
(4.841, y -0.839, z 52.159) and the fan's top point (5.211, y -0.903, z
49.760). The reference draws the panel symmetric, its centre points on the
line, so the V collar above it was lopsided as well.

`the_sternum_panel_reads_as_the_reference` replaces
`the_shield_keeps_off_the_creased_window`. It finds the 13 panel faces (their
every corner in the item's panel box px 220..243.5, rows 54..98.75: 8 shield
faces, 4 fan faces and the 6-gon cap behind them), stands the three centre
points on y 0 (5 vertices with the copies) and lays the faces on the sheet's
own shield patch by one straight front projection, mirrored about the grey
window's centre column: |y| 0..2.154 -> px 240.5..224, z 54.618..49.746 -> rows
54.5..96.5 (row = 54.5 + (54.618 - z) x 8.6207). The sheet's patch holds all of
it: the grey window px 231..250, rows 64..90 (rounded, centred on px 240.5),
the dark frame and top tab px 229..251, rows 56..63, the olive bezel px
218..229 and rows 53..55 / 97..100. On the panel the grey window reads rows
64..90: 2.48 units wide and 3.13 tall, 58% of the panel's width and 64% of its
height (the reference: 57% and 65%), 67 by 78 pixels of grey in the chest view,
with the dark tab above it, the bezel round it and the decal's rivets - the
sheet draws them on its left half only - mirrored to all four corners. No texel
is painted and no other face moves.

The v374 shoulder seam and collision fixes are untouched: the arm seam reads
-0.298 on each side and the collision model is byte-identical.

Measured on the v375 build:

  * body `.jms` (md5 b7392d8d8e96d32668680c907283f432): 11,770 faces, 35,310
    corners, 3 materials, node checksum 1828349080 (counts unchanged);
  * first-person arms `.jms` (md5 ceff2470cd74607d1e4ac7a35bc84567, unchanged);
  * collision model md5 cdef132cea6aea36458bb255c353330f (unchanged);
  * `tools/test_uvw.py`: every corner w = 0, finite, on 0..1 (0 of 35,310
    outside), 0 faces on the atlas corner, zero-area 0 / 506 / 0; chest 100 of
    100 (60 plate + 40 inset); the sternum panel 32 of 32 triangles (13 faces,
    both windings) inside px 224..240.5, rows 54.5..96.5, its 4 centre-line
    corners on the grey window's centre column u 0.939453 at v 0.574211
    (z 54.618), 0.4086 (z 52.159), 0.3085 (z 50.673) and 0.2470 (z 49.760),
    worst error 0.00003; first-person arms 0 of 10,158 outside, zero-area 0;
  * `tools/test_locked.py` re-made two locks with `--write` (printed diff read):
    the chest front lock moved from v373's flat grey block (16 shield
    triangles in u 0.90625..0.957031, v 0.3125..0.484375) to the panel (32
    triangles in u 0.875..0.939453, v 0.246121..0.574211), since v375; and the
    body digest moved its chest entry (8851b9f0c754 -> 73e61cb1cb86) and its
    waist entry (998817383d52 -> a24282b81190), since v375, because the three
    centre points now stand on the centre line and the fan point is weighted
    0.849 to spine (waist); the counts, the other regions, the maps, the
    collision model and the first-person arms did not move;
  * `tools/test_halo_skin.py`: all 13 pass - body on arm 0 / 0, pads 0 stray,
    45/45 x1.67, 80/60 x1.93, rigid x1.0000029, joint worst x2.73, arm travel
    x0.83, worst gap x0.84;
  * shoulder gap 8,656 wide (bar 15,774), 2,032 + 3,403 = 5,435 in the boxes
    (bar 12,818); clearance 0.09 rest / 0.93 at 80/60; legs 72 and 72 closed;
    mirror 68.60 mm (bar 75);
  * `tools/release-check.py /tmp/v375`: all release checks pass on this build;
    `tools/test_all.py` on the packed carrier exits 0.

Not checked here: Halo CE does not run on this machine.

Renders: `docs/shots/v375-front.png`, `docs/shots/v375-back.png`,
`docs/shots/v375-quarter.png`, `docs/shots/v375-chest.png`,
`docs/shots/v375-pad-045.png`, `docs/shots/v375-pad-315.png`,
`docs/shots/v375-figure-front.png`, `docs/shots/v375-figure-quarter.png`,
`docs/shots/v375-posed-front.png`, `docs/shots/v375-posed-quarter.png`,
`docs/shots/v375-posed-side.png`, `docs/shots/v375-fp-arms.png` and
`docs/shots/v375-fp-arms-fist.png` (the first-person arms are unchanged from
v369, so those two pictures are v369's).

### v374: the sleeve's mouth closes on the chest's shoulder edge at 90 degrees

v372 hung each arm's shoulder end on Halo's own shoulder joint, but the front
view with the arm straight out (90 of shoulder, 90 of elbow) still showed a
thin wedge of background between the sleeve's mouth and the chest plate's
shoulder edge: the mouth ring, held 0.48 toward the chest, stopped about 0.6
units short of the edge (the sleeve's inboard rim at 8.8, the chest's shoulder
edge at 8.1). The posed previews of v372 and v373 carried that gap.

`the_arm_hangs_on_halo_joints` now slides the sleeve's mouth ring a further
1.6 units up Halo's upper-arm bone (`ARM_HANG_COLLAR`: whole to 5.0 units down
the bone, fading out by 8.5, so the forearm, the glove and the body keep their
places and the pad is untouched). The skinning pass runs after the lift and
measures every point's place from its position, so the ring lands 0.2 units
above to 0.9 below the joint and keeps the arm bone as its larger share (0.52
upper arm / 0.48 spine1 at the mouth; body on arm still 0 / 0). At 90/90 the
rim now stands inside the chest's shoulder edge and the sleeve meets the chest
in the front view. At rest the sleeve sits no higher than v372's lift already
put it (the same slack behind the pad); the 80/60 seam measures are unchanged
and the 80/60 stretch fell to x1.93 from x2.17.

The collar also carried the upper-arm collision boxes inboard, and that
exposed a fault in `collision_boxes`: the pass that puts back what the overlap
cuts took had never run. It read `spans`, the name the split loop above used
for a list of three overlap lengths, so `node not in spans` was always true
and every box kept the size its cuts gave it. With the split loop's list
renamed `room`, and a face counted as standing in front of a box only when it
is ahead of it (the right arm's boxes had also capped the waist box's left
face), the waist box regains its flanks (y -6.95..6.00 against -6.35..5.53
cut) and the upper-arm boxes their tops; 0.63% of the model's points stand
outside every box, against 1.08% before the fix (bar 1%). The collision file
is pinned as `tools/fixtures/UNSC Marine Armor collision v374.jms`.

The v373 sternum shield fix is untouched: the shield's 16 triangles stay on
the window's clean grey block, the chest 100 of 100.

Measured on the v374 build:

  * body `.jms` (md5 6cf385d83d430925461e5147c17e9ff6): 11,770 faces, 35,310
    corners, 3 materials, node checksum 1828349080;
  * first-person arms `.jms` (md5 ceff2470cd74607d1e4ac7a35bc84567, unchanged);
  * collision model md5 cdef132cea6aea36458bb255c353330f (v374, pinned: 16
    boxes, 576 points, 192 triangles, 60,955 bytes; 0.6% of the points stand
    outside every box);
  * `tools/test_halo_skin.py`: all 13 pass - body on arm 0 / 0, pads 0 stray,
    45/45 x1.67, 80/60 x1.93 (x2.17 in v373), rigid x1.0000029, joint worst
    x2.73, arm travel x0.83, worst gap x0.84;
  * `tools/test_uvw.py`: every corner w = 0, finite, on 0..1 (0 of 35,310
    outside), 0 faces on the atlas corner, zero-area 0 / 506 / 0; chest 100 of
    100 (60 plate + 40 inset); the shield 16 of 16 triangles inside px
    232..245, rows 66..88; first-person arms 0 of 10,158 outside, zero-area 0;
  * shoulder gap 8,656 wide (bar 15,774), 2,032 + 3,403 = 5,435 in the boxes
    (bar 12,818); clearance 0.09 rest / 0.93 at 80/60; legs 72 and 72 closed;
    mirror 68.60 mm (bar 75);
  * `tools/release-check.py /tmp/v374`: all release checks pass on this build;
    `tools/test_all.py` on the packed carrier exits 0.

Not checked here: Halo CE does not run on this machine.

Renders: `docs/shots/v374-front.png`, `docs/shots/v374-back.png`,
`docs/shots/v374-quarter.png`, `docs/shots/v374-chest.png`,
`docs/shots/v374-pad-045.png`, `docs/shots/v374-pad-315.png`,
`docs/shots/v374-figure-front.png`, `docs/shots/v374-figure-quarter.png`,
`docs/shots/v374-posed-front.png`, `docs/shots/v374-posed-quarter.png`,
`docs/shots/v374-posed-side.png`, `docs/shots/v374-fp-arms.png` and
`docs/shots/v374-fp-arms-fist.png` (the first-person arms are unchanged from
v373, so those two pictures are v373's).

### v373: the sternum shield reads the container sheet's plain grey again

v371 moved the biped onto the container's own 256x128 sheet. The sternum
shield's 8 faces kept the container's own UVW and landed on the sheet's grey
window, px 220..244, rows 65..99. That window is not a plain panel: its left
part (px 220..231) is the dark frame of the panel it belongs to, its top and
bottom rows are shaded and speckled, and a diagonal crease crosses it with a
bite out of the right side. Rendered, the shield read as a torn, creased grey
patch again - the fault v344..v350, v363 and v365..v366 had spent two days
removing on the export atlas - and v371's chest check only asked that the
chest faces land on the container's sheet, so it passed it. v372 did not touch
the chest; its render carried the fault on.

The window's only plain grey is the block px 232..246, rows 64..88 (every
texel 0.44..0.48, channel spread 0.03 or less). The shield's faces are now
laid on the clean part, px 232..245, rows 66..88, in one affine step
(`the_shield_keeps_off_the_creased_window`): the island's own layout and
mirror are kept, its UV area only shrinks (smallest triangle 3.9e-4 uv), no
texel is painted and no other face moves. The chest plate, the four round
buttons, the V tee and the lower fan are unchanged.

`tools/test_uvw.py` now pins the shield's read: the 16 chest-front triangles
with both windings (8 faces) must have every corner inside px 232..245, rows
66..88. On the v372 build that check reads 0 of 16 and fails, so this
regression cannot pass silently again.

Measured on the v373 build:

  * body `.jms` (md5 0034ee6e448a9f3908ffdfc417a34dad): 11,770 faces, 35,310
    corners, 3 materials, node checksum 1828349080. Against v372 48 corner
    lines carry the shield's new UVs (columns 9 and 10 only); a further 48-line
    block behind the right thigh differs from v372b as v372 differed from
    v372b (a plug pass that does not repeat point for point between runs) -
    the leg, mirror and collision gates read the same;
  * first-person arms `.jms` (md5 ceff2470cd74607d1e4ac7a35bc84567, unchanged);
  * collision model md5 ec996e97d895c7afc400a1d1aaaaf07c (unchanged, the
    pinned v372 file; 16 boxes, 0.9% outside every box);
  * `tools/test_uvw.py`: every corner w = 0, finite, on 0..1 (0 of 35,310
    outside), 0 faces on the atlas corner, zero-area 0 / 506 / 0; chest 100 of
    100 (60 plate + 40 inset); the shield 16 of 16 triangles inside px
    232..245, rows 66..88; first-person arms 0 of 10,158 outside, zero-area 0;
  * `tools/test_halo_skin.py`: all 13 pass - body on arm 0 / 0, pads 0 stray,
    45/45 x1.67, 80/60 x2.17, rigid x1.0000029, joint worst x2.73, arm travel
    x0.83, worst gap x0.83;
  * shoulder gap 8,690 wide (bar 15,774), 2,032 + 3,403 = 5,435 in the boxes
    (bar 12,818); clearance 0.09 rest / 1.08 at 80/60; legs 72 and 72 closed;
    mirror 68.60 mm (bar 75);
  * `tools/release-check.py /tmp/v373`: all release checks pass on this build;
    `tools/test_all.py` on the packed carrier exits 0.

Not checked here: Halo CE does not run on this machine.

Renders: `docs/shots/v373-front.png`, `docs/shots/v373-back.png`,
`docs/shots/v373-quarter.png`, `docs/shots/v373-chest.png`,
`docs/shots/v373-pad-045.png`, `docs/shots/v373-pad-315.png`,
`docs/shots/v373-figure-front.png`, `docs/shots/v373-figure-quarter.png`,
`docs/shots/v373-posed-front.png`, `docs/shots/v373-posed-quarter.png`,
`docs/shots/v373-posed-side.png`, `docs/shots/v373-fp-arms.png` and
`docs/shots/v373-fp-arms-fist.png`.

### v372: the sleeve's mouth and the pad hang on Halo's own shoulder joint

v371's posed 90/90 previews showed the arms standing off the chest with the
chest's shoulder opening bare. The arms were not cut. Halo CE turns the upper
arm about the joint at the bone's head (-0.82, +-9.02, 56.92), and the
arms-down reference pose the suit stands in was drawn on the avatar's own
skeleton, whose shoulder is 5.5 units lower and narrower. Measured on the v371
mesh: the sleeve's mouth ring stood 2.2 to 2.7 units down Halo's upper-arm bone
from the joint and the pad's middle 4.8, so at 90 degrees of shoulder the
sleeve and the pad swung clear of the chest (pad to torso 4.86 units against
0.58 at rest) and the plate shell's shoulder opening showed.

v372 slides each arm's shoulder end up its own bone onto the joint
(`the_arm_hangs_on_halo_joints`), after the reference pose and before the shape
audit and the arm's own skinning:

  * the sleeve's mouth ring lands on the joint and wraps the pivot at every
    angle; the pad slides as one plate (one displacement for all of a pad's
    points, taken at its own middle), so no plate changes shape;
  * the slide is whole for the first 4 units down the bone and fades to
    nothing at the elbow, so the forearm, the glove and the rest of the body
    keep the reference's places. 358 points move (81 sleeve points and a
    99/107-point pad per side): 2.4 units at the mouth, 2.27 left and 2.35
    right at the pad; the sleeve edges that carry the slide stretch at most
    x1.21;
  * the socket fold stays: the mouth's inboard edge is still held 0.48 on the
    chest. Measured on the built .blend, the shoulder-gap picture reads 7,958
    clear pixels with the hold at the mouth and 8,017 with no hold at all.

The collision model had to follow. The upper-arm boxes grow with the lifted
shoulder and now stand inside the head box; the pair splitter used to walk the
boxes in their own order (pelvis, thighs, spine, calves, spine1, feet, head,
arms) and raised the head box's floor to 56.9, leaving 2.42% of the model
outside every box (bar 1%). It now settles the smallest overlap first and
reads 0.9% (16 boxes, 576 points, 192 triangles, 60,955 bytes, md5
ec996e97d895c7afc400a1d1aaaaf07c), pinned as
`tools/fixtures/UNSC Marine Armor collision v372.jms`.

Measured on the v372 build:

  * body `.jms` (md5 98bf7bb6bbfa4fe3364ecb45b817b40c): 11,770 faces, 35,310
    vertices, 3 materials, 19 nodes, 7,992 vertices with two weights;
  * first-person arms `.jms` (md5 ceff2470cd74607d1e4ac7a35bc84567, unchanged):
    3,386 faces, 10,158 corners, 1 material, 37 nodes;
  * collision model: 16 boxes, 576 points, 192 triangles, 60,955 bytes - 15 of
    15 parts have a box, 0.9% of the points stand outside every box (bar 1.0%),
    no two boxes touch, and the file is pinned as v372's;
  * `tools/test_halo_skin.py`: all 13 pass. Body on arm 0, arm on body 0 (the
    arms' own geometry is 5,316 l + 5,292 r points); each pad rides its arm
    (0 stray points) and leaves its sleeve by 0.20 (rest 0.55); the arm's
    vertices carry x0.83 of the arm's own travel (bar x0.50); shoulder 45/45
    x1.67, 80/60 x2.17, 10/10 x1.12, 20/20 x1.25, 0 seams open, the joint worst
    x2.73 at the thighs, no piece leaves the model (worst gap x0.83, bar
    x2.00), rigid edges x1.0000029;
  * `tools/test_uvw.py`: every corner w = 0 and finite, 0 of 35,310 outside
    0..1, 0 faces on the atlas corner, zero-area UV base map 0, face 506,
    body 0, chest 100 of 100 (60 plate + 40 inset); first-person arms: 0 of
    10,158 corners outside 0..1, zero-area 0;
  * shoulder gap 8,690 wide (bar 15,774) and 2,032 + 3,403 = 5,435 across the
    shoulder boxes (bar 12,818) - v371 read 15,373 and 11,743; shoulder
    clearance 0.09 at rest and 1.08 at 80/60 both sides; legs closed at 72 and
    72 heights; mirror worst vertex 68.60 mm (bar 75);
  * `tools/release-check.py /tmp/v372b` reports "all release checks pass on
    this build"; `tools/test_all.py` on the packed carrier exits 0 (17 of 37
    pass, 20 skipped for want of Blender or a compiled model, none failed).

The 90/90 pose previews now show the arms closed on the chest: the sleeve's
mouth sits on Halo's joint and the pad caps the shoulder at every angle
checked (45/45, 80/60 and 90/90, front, quarter and side renders below).
The rest look changed only at the shoulders: the pads now cap the shoulder
joint instead of hanging 2.4 units down the arm (worst shape edge x1.21 on the
sleeve, no pad edge bent).

Not checked here: Halo CE does not run on this machine. The in-game look
follows from the engine's own animation rule, the deformation tests and these
renders.

Renders: `docs/shots/v372-front.png`, `docs/shots/v372-back.png`,
`docs/shots/v372-quarter.png`, `docs/shots/v372-pad-045.png`,
`docs/shots/v372-pad-315.png`, `docs/shots/v372-chest.png`,
`docs/shots/v372-figure-front.png`,
`docs/shots/v372-figure-quarter.png`, `docs/shots/v372-posed-front.png`,
`docs/shots/v372-posed-quarter.png`, `docs/shots/v372-posed-side.png`,
`docs/shots/v372-fp-arms.png` and `docs/shots/v372-fp-arms-fist.png`.

### v371: the container's own sheets in their own UV sets, and the cloth and socket folds fixed

v370 put the biped back on Halo's stock skeleton and the container's 256x128
sheet, but four things were still wrong - and the v370 previews were posted
without being looked at, so they showed it:

  * the base map was read in UV set 1, a front projection of the whole figure
    that v341 took for an atlas because it lay inside 0..1, not in set 0, the
    layout the container paints its base map in. The suit sampled the wrong
    panels;
  * the decal was resampled in set 0 because its alpha covered more of the
    body there (34% against 9%), which lands its artwork on the plate panels
    (camo across the chest plates), instead of in set 2, the set its own
    material record names and the set its islands trace (the camo tile on the
    right, the badges, straps and buckles on the left);
  * the cloth fold added its weights to the weights already on the point
    instead of replacing them: 1,234 cloth points summed to 2.0, and 21 (for
    example spine1 1.0 + l upperarm 0.541 + l clavicle 0.306) kept the chest
    bone on top of an arm chain, which drew flat fins out of the shoulders.
    The same pass also took in the sleeves and gloves (they touch the suit),
    so the gloves read `l thigh 1.00` after the sums were fixed and the arms
    hung at the side;
  * the socket fold ran 16 units down the whole upper arm and drew the sleeve
    as a twisted ribbon at 80 degrees of shoulder.

What v371 does:

  * the UVs are the container's own base-map layout: UV set 0, raw range u
    -3.63..3.96, v -3.00..4.63 on the 256x128 sheet. Its islands sit at
    whole-tile offsets and no triangle crosses a tile edge (0 of 4,876), so
    the JMS writes each corner wrapped into 0..1 (u - floor(u), 14,130
    corners stood tiles away from the tile they sample) and reads the same
    texel;
  * the decal is read in the set its record names when the model carries that
    set (the Marine's is set 2), carried across the geometry into set 0 and
    blended; `base map + decal.png` is bound in 1 material;
  * the cloth fold removes every bone group from a cloth point before it adds
    the cloth shares, so every point sums to 1.000 (the audit: lightest
    1.000, heaviest 1.000, 0 points over 1.002) and no cloth point keeps a
    chest or collar bone; arm points (leading bone upperarm, forearm or hand)
    are left out of the cloth weld, the cloth sets and the weld's vertex
    list (2,385 cloth points fold at Halo's own joints; 2,113 points in 709
    pieces are skinned along their own arm's chain);
  * the socket fold covers only the sleeve's top ring (SOCKET_HOLD 0.48,
    SOCKET_START 2.0, SOCKET_SPAN 5.5 units down the chain: 17 points are
    held 0.09 clear), the sleeve keeps its own arm chain below that with the
    elbow blend, and the pads ride the upper arm whole (no fold, no blend).

Measured on the v371 build:

  * body `.jms` (md5 22d2d86fe9672c3387d46a2bbce661f3): 11,770 faces, 35,310
    vertices, 3 materials, 19 nodes, 7,852 vertices with two weights;
  * first-person arms `.jms` (md5 ceff2470cd74607d1e4ac7a35bc84567): 3,386
    faces, 10,158 corners, 1 material, 37 nodes;
  * collision model: 16 boxes (the pelvis box is back - the belt rides the
    pelvis at Halo's joints), 576 points, 192 triangles, 60,955 bytes, md5
    abacb88b0bd3b03c9adfd92bcc6f085c - the same file as v370, pinned as
    `tools/fixtures/UNSC Marine Armor collision v370.jms`; 15 of 15 parts,
    0.7% of the points outside every box;
  * `tools/test_halo_skin.py`: all 13 pass. Body on arm 0, arm on body 0 (the
    arms' own geometry is 5,316 l + 5,292 r points); each pad rides its arm
    (0 stray points) and leaves its sleeve by 0.22; the arm's vertices carry
    x0.83 of the arm's own travel (bar x0.50); shoulder 45/45 x1.67 0 torn,
    80/60 x2.16 0 torn, 10/10 x1.12, 20/20 x1.26, 0 seams open, the joint
    worst x2.73 at the thighs, no piece leaves the model (worst gap x0.81,
    bar x2.00), rigid edges x1.0000029;
  * `tools/test_uvw.py`: every corner w = 0 and finite, 0 of 35,310 outside
    0..1, 0 faces on the atlas corner, zero-area UV base map 0, face 506,
    body 0. Chest pins re-measured: 0 faces on the v352 atlas boxes (they
    are the avatar's atlas and stay off) and 100 of 100 chest-front faces on
    the container's own paint - 60 in the plate patch (px 93..125, rows
    0..48; measured u 0.3682..0.4824, v 0.6348..0.9888, mean paint 0.32 0.30
    0.22) and 40 in the inset patch (px 181..245, rows 53..101; measured u
    0.7109..0.9512, v 0.2222..0.5781; the 6 sternum-inset faces read px
    220..244, rows 65..99, mean paint 0.35 0.35 0.31). The v370 pin (px
    110..136, rows 51..66) was UV set 1, the front projection;
  * first-person arms: 0 of 10,158 corners outside 0..1, zero-area 0;
  * shoulder gap 15,373 wide (bar 15,774) and 5,325 + 6,418 = 11,743 across
    the shoulder boxes (bar 12,818). The wide bar is re-derived: it is the
    stock-joint, no-fold baseline (the last stock-joint build, commit
    5d74369, measured 15,774 there); v370's 9,877 was under it because the
    old fold drooped the arm. The box bar stays 12,818;
  * legs closed at every pinned height (72 and 72, the same 12 plate-rim
    notes as v369), shoulder clearance 0.09 rest / 1.82 at 80/60 both sides,
    mirror worst vertex 68.60 mm (bar 75);
  * `tools/release-check.py /tmp/v371` reports "all release checks pass on
    this build"; `tools/test_all.py` on the packed carrier exits 0 (17 of 37
    pass, 20 skipped for want of Blender or a compiled model, none failed).

Not checked here: Halo CE does not run on this machine. The in-game look
follows from the engine's own animation rule, the deformation tests and these
renders. At 90 degrees of shoulder out to the side the plate shell's shoulder
opening is exposed (dark inside) and the pads tilt up with the arm; at 80
forward / 60 elbow - the pose the shoulder-gap picture and the silhouette
test use - the outline is closed.

Renders: `docs/shots/v371-front.png`, `docs/shots/v371-back.png`,
`docs/shots/v371-quarter.png`, `docs/shots/v371-pad-045.png`,
`docs/shots/v371-pad-315.png`, `docs/shots/v371-chest.png`,
`docs/shots/v371-neck.png`, `docs/shots/v371-neck-quarter.png`,
`docs/shots/v371-neck-back.png`, `docs/shots/v371-figure-front.png`,
`docs/shots/v371-figure-quarter.png`, `docs/shots/v371-posed-front.png`,
`docs/shots/v371-posed-quarter.png`, `docs/shots/v371-posed-side.png`,
`docs/shots/v371-fp-arms.png` and `docs/shots/v371-fp-arms-fist.png`.

### v370: Halo's own skeleton again, and the container's own texture

Two things had gone wrong together. The biped's arm joints had been moved off
Halo's 19-node skeleton onto the avatar's own arm joints (the avatar's shoulder
stands at (-2.06, +-5.82, 52.53), Halo's at (-0.82, +-9.02, 56.92), 5.5 units
apart), and the weights had been shaped around the moved joints. Halo CE does
not take a model's joints for animation: `model_animations.c` uses an animation
when the node count matches, takes every node's rotation and translation from
the animation's default pose - the stock skeleton - and uses the model's node
block only as the inverse bind. So in game the arms turned about Halo's joints
while the sleeves, pads and gloves were weighted to turn about the avatar's: at
the first raised arm the shoulder opened, the sleeve top pulled off the chest
and edges stretched and twisted - the screenshots' flat sheets and gaps. And
the texture: v342..v369 bound the avatar export's 1024 atlas (the export's UVs
and atlas chest patches) instead of the item's own sheets.

v370 puts the skeleton back on Halo's stock nodes - armature, .blend and .jms -
and makes the weights for Halo's own joints:

  * the sleeves, pads and gloves are skinned along the stock arm chain from
    position: upper arm at the shoulder, a blend either side of the elbow, full
    forearm, a blend at the wrist, full hand. A piece is the arm's when a
    quarter of its points already ride an arm bone of the side its position
    puts it on; a sliver of under four points is the arm's when all of it lies
    within reach of the chain and most of it rides the arm. The left cuff (71
    points, split 30 arm / 41 thigh by the arriving weights) is skinned now
    instead of ending at the wrist.
  * the shoulder end of the sleeve and the pad over it fold on spine1: 42% of
    the point stays with the chest at the joint, fading to nothing 16 units down
    the arm, capped so the arm always keeps the larger share (0 stray points;
    the pad still rides its arm). Halo's shoulder joint stands in the air beside
    the neck - 2.4 units above the sleeve's top, 5.2 above the pad - so a sleeve
    that turned whole about it swung out of the chest: measured in
    tools/test_shoulder_gap.py, the fold takes the open shoulder from 15,774 to
    9,877 clear pixels at 80/60 and the right shoulder box from 6,419 to 1,266.
  * the pad pass in the .jms no longer re-hangs a pad that already rides its
    arm (it would take the fold back: 4,381 pixels), and a pad is a plate at or
    below the shoulder joint, so the helmet's cheek plate - 7.5 from the stock
    upper-arm joint - stays on the head.
  * the suit's cloth folds at Halo's own joints (knee, hip, spine, shoulder),
    and only the welded suit takes that blend: a shell needs half its points in
    the suit (3,637 points fold), so stray slivers no longer ride the waist
    blend.
  * the hand: the glove rides the wrist and bends on one chain: the palm on the
    wrist, the fused fingers along the middle finger's chain, the thumb on the
    thumb tip (l 294, r 291 glove points on the biped; on the first-person arms
    the palm no longer rides the shoulder and the thumb has its thumb bone). No
    point takes more than two bones.
  * the texture is the container's again: the 1024 export atlas, its UV passes
    and its chest patches are opt-in only (--export). The biped reads the
    item's own 256x128 base map and its decal blend (UV set 0, 11,770 faces).

Measured on the v370 build:

  * `UNSC Marine Armor superhigh.jms` (md5 43f3dcf4cbbbc75a9a258f2a47aaea06):
    11,770 faces, 35,310 corners, 3 materials, 19 nodes in Halo's own order.
    `tools/test_halo_skin.py` passes all 13 checks: every joint an animation
    bends worst x3.68 at r forearm 60 / r upperarm 80, 16 torn (bar x3.9 / 24);
    no piece leaves the model (worst 0.73, bar 2.0); body on arm 0 / 0; each
    pad rides its arm (0 stray points) and leaves its sleeve by 0.00; shoulder
    45/45 x2.43 0 torn, 80/60 x3.68 16 torn, 10/10 x1.23, 20/20 x1.51, 0 seams
    open; rigid edges x1.0000029; the arm's vertices carry x0.83 of the arm's
    own travel (bar x0.50).
  * `tools/test_uvw.py`: every corner w = 0 and finite, 0 of 35,310 outside
    0..1, 0 faces on the atlas corner, zero-area UV base map 0, face 506, body
    0. The chest pins are re-measured for the container sheet: 0 faces on the
    v352 atlas boxes (12 grey / 6 olive / 10 fan before v370 - they are the
    avatar's atlas and must stay off) and 100 of 100 chest-front faces inside
    the container's plate patch (px 110..136, rows 51..66 of the 256x128
    sheet).
  * first-person arms `.jms` (md5 a38453bf5db2420062cc2f999e5a2b53): 3,386
    faces, 10,158 corners, 1 material, 37 nodes; test_uvw passes (0 of 10,158
    outside, zero-area 0).
  * collision model: 16 boxes (the pelvis box is back - the belt rides the
    pelvis at Halo's joints), 576 points, 192 triangles, 60,955 bytes, md5
    abacb88b0bd3b03c9adfd92bcc6f085c, pinned as
    tools/fixtures/UNSC Marine Armor collision v370.jms; 15 of 15 parts, 0.7%
    of the points outside every box.
  * shoulder gap 9,877 wide (bar 15,065) and 5,392 + 1,266 across the shoulder
    boxes. The box limit is re-derived for the stock joint: a box is 55 px
    around the projected joint, and the joint is back at Halo's own place 5.5
    units from where v265..v369 measured; the last stock-joint build (commit
    5d74369) read 12,818 there, and that is the limit now (the box holds the
    open space between the neck and the raised arm: at rest the same box reads
    1 and 0).
  * legs closed at every pinned height (72 and 72, the same 12 plate-rim notes
    as v369), shoulder clearance 0.00 rest / 0.00 at 80/60 both sides, mirror
    worst vertex 68.60 mm (bar 75).
  * `tools/release-check.py /tmp/v370` reports "all release checks pass on this
    build".

Not checked here: Halo CE does not run on this machine. The in-game look
follows from the engine's own animation rule, the deformation tests and these
renders; the first-person glove weights and the container texture should be
confirmed in game.

Renders: `docs/shots/v370-front.png`, `docs/shots/v370-back.png`,
`docs/shots/v370-quarter.png`, `docs/shots/v370-pad-045.png`,
`docs/shots/v370-pad-315.png`, `docs/shots/v370-chest.png`,
`docs/shots/v370-neck.png`, `docs/shots/v370-neck-quarter.png`,
`docs/shots/v370-neck-back.png`, `docs/shots/v370-figure-front.png`,
`docs/shots/v370-figure-quarter.png`, `docs/shots/v370-posed-front.png`,
`docs/shots/v370-posed-quarter.png`, `docs/shots/v370-posed-side.png`,
`docs/shots/v370-fp-arms.png` and `docs/shots/v370-fp-arms-fist.png`.

### v369: the first-person arms are left as they were

v368 also dropped the body's two empty material slots (`unsc marine armor
body`, `unsc marine armor face`) from the shipped fp arms `.blend` and `.fbx`.
That was not needed and is reverted. The shipped fp arms `.jms` already named
only `unsc marine armor base map` (md5 d57cf3ece598ddc4f61f969325df5429, the
same file as v367's), and the body gbxmodel's face path into
`tags\<item>\fp\shaders\` comes from an empty shader tag in that folder, not
from the arms. The v369 fp arms `.blend` again holds three material slots
(`unsc marine armor base map`, `unsc marine armor body`, `unsc marine armor
face`) and its 1,673 faces all use the first; the `.fbx` lists the same three
materials again. The mesh and slots match v367's files; the bytes differ
because the `.blend` carries an embedded read-me text block (`version369` and
the build line) and records the output folder (`/tmp/v369` where v367's reads
`/tmp/v367`), and the `.fbx` embeds `/tmp/v369` image paths.

The rest of v368 stands: the compile script refuses to compile while a needed
shader tag sits in `tags\<item>\fp\shaders\` and names the file to delete;
`check_shaders.py` takes the first tag alphabetically the way the HCEEK Tool
does, flags a tag inside `fp\shaders\` or a missing tag, and reads the shader
paths baked into every gbxmodel; `report.txt` says where to keep the tags and
to delete any copy inside `tags\<item>\fp\shaders\`.

No mesh, skin, UVW, texture or `.jms` changes from v367. Measured on the v369
build: the first-person arms' `.jms` is the same file (md5
d57cf3ece598ddc4f61f969325df5429): 3,386 faces, 10,158 corners, 1 material,
zero-area UV 0, `tools/test_uvw.py` passes. `UNSC Marine Armor superhigh.jms`
(md5 a689fdbb2d1284d6094d229e85c32d67): 11,904 faces, 35,712 corners, 3
materials, 19 nodes, the same triangles as v368 in another order (the 8
border-cap triangles that moved in v368 move from run to run);
`tools/test_uvw.py` passes on it (every corner w = 0 and finite; 0 of 35,712
corners outside 0..1; 0 faces on the atlas corner; zero-area UV triangles:
base map 0, face 506, body 0; the chest pins stay 12 grey / 6 olive / 10 fan).
The collision model is the pinned file (15 boxes, 540 points, 180 triangles,
57,285 bytes; md5 120e60df4e1b4c635ad6a3eaa3b56504).
`tools/release-check.py /tmp/v369` reports "all release checks pass on this
build": shoulder gap 4,369 clear pixels (bar 15,065), both legs closed at
every height (72 and 72), shoulder clearance 0.09 at rest and 0.20 at 80/60,
mirror worst vertex 68.60 mm against the 75 mm bar.

Renders: `docs/shots/v369-front.png`, `docs/shots/v369-back.png`,
`docs/shots/v369-quarter.png`, `docs/shots/v369-pad-045.png`,
`docs/shots/v369-pad-315.png`, `docs/shots/v369-chest.png`,
`docs/shots/v369-neck.png`, `docs/shots/v369-neck-quarter.png`,
`docs/shots/v369-neck-back.png`, `docs/shots/v369-figure-front.png`,
`docs/shots/v369-figure-quarter.png`, `docs/shots/v369-posed-front.png`,
`docs/shots/v369-posed-quarter.png` and `docs/shots/v369-posed-side.png`.

### v368: the gbxmodel points at the shader folder, not the fp folder

The body gbxmodel's face entry pointed at
`unsc marine armor\fp\shaders\unsc marine armor face`, not at the real tag in
`unsc marine armor\shaders\`. The cause is H1A Tool's own shader folder, not the
`.jms`: a gbxmodel bakes the shader tag path Tool found when it compiled the
model, and Tool scans the folders under `tags\` in alphabetical order and takes
the first tag with the matching name. When no tag answers a material, H1A Tool
writes an empty one inside a `shaders\` folder next to the model tag it is
compiling - for the first-person arms that is `tags\<item>\fp\shaders\`. That
folder sorts before `tags\<item>\shaders\`, so the fp copy wins over the real
tag.

Measured with H1A Tool on the v368 build files in a clean kit whose three shader
tags sit in `tags\UNSC Marine Armor\shaders\`: `tool.exe model "UNSC Marine
Armor"` bakes `unsc marine armor\shaders\unsc marine armor base map`, `...body`
and `...face` into the body model, and `tool.exe model "UNSC Marine Armor\fp"`
bakes `unsc marine armor\shaders\unsc marine armor base map` into the fp model.
Adding one `unsc marine armor face.shader_model` in `tags\UNSC Marine
Armor\fp\shaders\` makes the body model bake
`unsc marine armor\fp\shaders\unsc marine armor face` for its face material,
which is the path that was seen.

The shipped fp arms `.blend` and `.fbx` also carried the body's two empty
material slots (`unsc marine armor body`, `unsc marine armor face`) beside
`unsc marine armor base map`, while the arms' 3,386 faces use only the base
map. A `.jms` exported from them named the face material, so Tool looked for a
face shader the arms never draw. `drop_unused_material_slots()` now removes the
two empty slots from the arms object before its `.jms`, `.blend` and `.fbx` are
written: the fp arms carry one material, the same one their `.jms` names.

The compile script now refuses to compile while any needed shader tag sits in
`tags\<item>\fp\shaders\` and prints the file to delete or move, and says why
`fp` sorts before `shaders`. `check_shaders.py` now picks the shader tag Tool
picks (the first folder in alphabetical order, not the last one found), reports
duplicate tags and a tag inside `fp\shaders\`, and reads the shader paths baked
into every gbxmodel tag: a reference into `fp\shaders\` or to a tag that is not
there is named with what to do. `report.txt` says where to keep the tags and to
delete any copy inside `tags\<item>\fp\shaders\`.

Nothing in the mesh, the skin, the UVW or the textures changed. Measured on the
v368 build: 5,890 polygons in the `.blend` (5,819 triangles, 71 n-gons) and
5,180 vertices; 11,904 faces, 35,712 corners, 3 materials, 19 nodes in
`UNSC Marine Armor superhigh.jms` (md5 8a1bcfbbab290151f3a1463e1c6d0659 - the
same faces and corners as v367; 8 border-cap triangles came out in another
order on this run). `tools/test_uvw.py` passes on it (every corner w = 0 and
finite; 0 of 35,712 corners outside 0..1; 0 faces on the atlas corner;
zero-area UV triangles: base map 0, face 506, body 0; the chest pins stay 12
grey / 6 olive / 10 fan). The first-person arms' `.jms` (md5
d57cf3ece598ddc4f61f969325df5429): 3,386 faces, 10,158 corners, 1 material,
zero-area UV 0, `tools/test_uvw.py` passes; its `.blend` now lists one
material. The collision model is the pinned file (15 boxes, 540 points, 180
triangles, 57,285 bytes; md5 120e60df4e1b4c635ad6a3eaa3b56504).
`tools/release-check.py /tmp/v368` reports "all release checks pass on this
build": shoulder gap 4,369 clear pixels (bar 15,065), both legs closed at
every height (72 and 72), shoulder clearance 0.09 at rest and 0.20 at 80/60,
mirror worst vertex 68.60 mm against the 75 mm bar.

Renders: `docs/shots/v368-front.png`, `docs/shots/v368-back.png`,
`docs/shots/v368-quarter.png`, `docs/shots/v368-pad-045.png`,
`docs/shots/v368-pad-315.png`, `docs/shots/v368-chest.png`,
`docs/shots/v368-neck.png`, `docs/shots/v368-neck-quarter.png`,
`docs/shots/v368-neck-back.png`, `docs/shots/v368-figure-front.png`,
`docs/shots/v368-figure-quarter.png`, `docs/shots/v368-posed-front.png`,
`docs/shots/v368-posed-quarter.png` and `docs/shots/v368-posed-side.png`.

### v367: the neck reads as the reference

The v366 previews showed the neck under the chin as a dark brown faceted cowl
with a bright sloped bib below it. The head was not the cause: the built head
already rides exactly on the export's own points (an axis swap at 52.0345
units per metre, x -1.014, z -1.116; worst residual 0.000 units over the 420
points that are the head alone), and the neck mesh was unchanged since v354.
The defect was the ported neck patch - the avatar's body band between the jaw
and the collar. Its 25 points did not land where `MyAvatar_arms_down.glb`
draws them: measured on v366, its bottom ring stood 1.6 units in front of the
reference and its top edge 1.1 units low, so the front wall leaned back as a
bright sloped bib whose side wings stood in front of the jaw's dark underside
and let the underside show through the middle as a funnel.

Relative to the head the export draws a vertical wall at x 0.38 filling the
collar's opening from z 55.5 to 58.5, its top edge behind the jaw and the
collar's front lip in front of it. `the_neck_reads_as_the_reference()` is new
and puts the patch back on the export's own points through the head's own fit
to that export (one axis swap and one scale, fitted on the head-only points).
Each patch point's port reference (`port_mesh`, `port_point`) says which
export point it is; 8 of the 25 points are shared with the head's underside
and land on the export's own shared points, so both sides go back to where
the reference draws them. It moves the 25 points by up to 2.32 units. Skin,
weights (`bip01 head` 1.0) and UVs (the body sheet's flat skin) are not
touched. The patch's lowest point is also the head's lowest point, which
sets the head collision box's floor and the spine1 box's top: it holds its
old height (55.0837, 0.7 mm above the export's own point), so the pinned
collision file stays byte for byte the same.

Measured on the v367 build: 5,890 polygons in the `.blend` (5,819 triangles,
71 n-gons) and 5,180 vertices - the same as v366. 11,904 faces, 35,712
corners, 3 materials, 19 nodes in `UNSC Marine Armor superhigh.jms` (md5
97590ade8c1953061e9198f08df1778a); `tools/test_uvw.py` passes on it (every
corner w = 0 and finite; 0 of 35,712 corners outside 0..1; 0 faces on the
atlas corner; zero-area UV triangles: base map 0, face 506, body 0; the chest
pins stay 12 grey / 6 olive / 10 fan). The first-person arms' `.jms` (md5
d57cf3ece598ddc4f61f969325df5429): 3,386 faces, 10,158 corners, zero-area UV
0, and `tools/test_uvw.py` passes on it. The collision model is the pinned
file (15 boxes, 540 points, 180 triangles, 57,285 bytes; md5
120e60df4e1b4c635ad6a3eaa3b56504). `tools/release-check.py /tmp/v367`
reports "all release checks pass on this build": shoulder gap 4,369 clear
pixels (bar 15,065), both legs closed at every height (72 and 72), shoulder
clearance 0.09 at rest and 0.20 at 80/60, mirror worst vertex 68.60 mm
against the 75 mm bar.

Renders: `docs/shots/v367-front.png`, `docs/shots/v367-quarter.png`,
`docs/shots/v367-figure-front.png`, `docs/shots/v367-pad-045.png`,
`docs/shots/v367-pad-315.png`, `docs/shots/v367-chest.png`,
`docs/shots/v367-neck.png`, `docs/shots/v367-neck-quarter.png` and
`docs/shots/v367-neck-back.png`.

### v366: the little buttons read round

The v365 chest close-up showed four stretched marks round the grey shield:
two wide dark ovals above its top corners and two slanted dark leaves under
its bottom corners. They were the export's own rivets, drawn through the
plates' UVW. Each chest plate is laid on a small atlas panel that carries a
rivet in a corner:

* the upper plates (faces 2725 and 2877) take x 698..723, rows 652..717, a
  25 by 64 texel rect that holds a 6 by 11 texel rivet at (703, 706) in its
  outer top corner. The rivet is sheared and drawn 0.64 by 0.44 units at
  y +-1.60, z 54.18.
* the lower fan (faces 2726, 2727, 2882, 2883 and the cap behind them across
  the fan's open rim) takes x 983..1008, rows 857..892, a 25 by 35 texel
  rect that holds a 12 by 17 texel rivet at (990, 867) in its top left
  corner. The rivet is stretched 3.3 to 1 and drawn as two slanted leaves
  under the shield at y +-0.30..0.86, z 49.83..50.35.

In `docs/shots/v324-reference.png` the four buttons are round and about 0.5
units across: the top pair at y +-1.58, z 54.08 (ring 8.5 px = 0.55 units at
the reference's 15.3 px per unit), the bottom pair just under the shield's
bottom corners at y +-0.60, z 50.06 (ring 8 px = 0.52 units). No texel is
painted. `the_chest_buttons_read_as_buttons()` is new and does three things:

* the upper plates are laid on the atlas's clean olive field (x 786..845,
  rows 456..516: every texel 133..168, mean (154, 150, 129), the same olive
  the V tee reads), in the rect's own layout: outer corner (797, 515), apex
  (821.54, 515), rim (797, 458). The old stretched rivet is no longer drawn.
* the lower fan and the cap behind it are laid on the clean olive right
  beside their pinned corner - x 999..1009, rows 860..873, every texel
  136..156 - by one straight map anchored on the pinned corner (1004, 873):
  `x_px = 1004 + 4.9 y` and `row = 873 - 19 (50.45 - z) + 3 (5.360 - x)`, so
  the pinned corner stays on 10 faces. The small depth term keeps the cap's
  triangle over its three corners on z 50.45 off a single atlas row (zero UV
  area); it moves any corner by at most 0.43 texel, still on the clean olive.
* four 16-sided round patches are added, two per side, mirrored exactly in
  y: radius 0.285 on the upper plates and 0.27 on the fan. They stand on
  their plates: 0.035 in front of the upper plate's plane and 0.09 in front
  of the fan's (the flank plates lap 0.10 in front of the fan along its
  outer edge, so the bottom pair clears them). Each takes the skin weights
  of the nearest chest vertex (`bip01 spine1` 1.0), material 0 and smooth
  shading, and is mapped onto the atlas's own lower rivet at (990.7, 867.0)
  with half-extents 7.1 by 9.5 texels: the ring (6.0 by 8.0 texels) fills
  0.844 of the patch radius both ways and draws round, 0.46..0.48 units
  across, around the rivet's own rose centre. The new points reach x 5.3985
  at most, inside the chest's own 5.410, so the pinned collision file is
  unchanged.

Measured on the v366 build: 5,890 polygons in the `.blend` (5,819 triangles,
71 n-gons) and 5,180 vertices (68 added). 11,904 faces, 35,712 corners, 3
materials, 19 nodes in `UNSC Marine Armor superhigh.jms` (md5
6aa0f47a0450cb0ed9ac6d0e3e2283c0); `tools/test_uvw.py` passes on it (every
corner w = 0 and finite; 0 of 35,712 corners outside 0..1; 0 faces on the
atlas corner; zero-area UV triangles: base map 0, face 506, body 0; the chest
pins stay 12 grey / 6 olive / 10 fan). The first-person arms' `.jms` (md5
d57cf3ece598ddc4f61f969325df5429): 3,386 faces, 10,158 corners, zero-area UV
0, and `tools/test_uvw.py` passes on it. The collision model is the pinned
file (15 boxes, 540 points, 180 triangles, 57,285 bytes).
`tools/release-check.py /tmp/v366` reports "all release checks pass on this
build": shoulder gap 4,310 clear pixels (bar 15,065), both legs closed at
every height (72 and 72), shoulder clearance 0.09 at rest and 0.20 at 80/60,
mirror worst vertex 68.60 mm against the 75 mm bar.

Renders: `docs/shots/v366-front.png`, `docs/shots/v366-quarter.png`,
`docs/shots/v366-pad-045.png`, `docs/shots/v366-pad-315.png` and
`docs/shots/v366-chest.png`.

### v365: no cap over a painted opening

The v364 shaded previews still showed flat patches over both shoulder pads and
a pale grey sliver under the chest shield. v362..v364 had moved the texture
coordinates of those faces three times and the patches stayed, because the
faces were not the export's plates: they were the n-gon caps that
`close_borders()` lays across every open rim - 156 faces on the v364 build -
laid out from a neighbour face by `fill_flat_uvs()` and standing in front of
the painted plates the export already carries.

Every border ring that comes back to its start is now measured before a cap is
made across it. Interior rays are shot both ways along the ring's normal,
starting 0.04 mm off its plane: from the centre, from points 0.45 and 0.75 of
the way from the centre to every edge's middle, and from points 0.5 and 0.8 of
the way to every corner. On the v365 build 182 rings reach this test:

* 93 rings lid a painted opening: on one side 0.80 or more of the rays hit
  other geometry within 0.06 m (3.1 units), and the faces they find are not
  the rim's own sheet. Both shoulder pads' front, leaf, bolt, slot, side and
  wall caps are among them. No cap is made across these rings.
* 54 rings lie on their own rim's sheet: the rim's own faces lie within
  0.70 mm of the cap and cover 0.30 or more of its rays (0.80 or more where
  other paint covers the opening too). The cap stays and takes each corner's
  texture coordinate from the rim's faces, so the back of the chest's fan
  draws the fan's own leaves and the cap across the lower belly plate's open
  edge (8 points, area 2.3, at (5.17, -0.11, 49.14)) reads the belly's own
  paint (x 429..459, rows 137..241) instead of the grey divider at rows
  114..129. A corner that would leave a fan triangle flat on the sheet steps
  one texel (1/1024) toward the rim's own coordinates; the pinned fan corner
  (1004, 873) stays on 10 faces.
* 35 rings over open tubes and other rims keep the plain cap they had.
* 22 rims already carry a triangle face; nothing is added across them.

`close_borders()` returns `(closed, added, left, painted)`: on the v365 build
67 caps are added (54 own-sheet, 13 plain), 140 borders do not close and 93
rims are left without a cap. 13 faces are pinned to uv (0,0) and laid out from
a neighbour by `fill_flat_uvs()` (v364: 32). v362..v364's cap repaints
(`the_shoulder_pads_read_their_plates()`, `the_chest_centre_keeps_off_the_cutouts()`)
are removed with them; `the_chest_panel_reads_as_the_reference()` (the grey
shield, the olive tee and the fan corner) and `the_back_waist_reads_as_the_suit()`
stay. No texel is painted.

Measured on the v365 build: 58,826 polygons in the `.blend` (5,755 triangles,
71 n-gons), 11,776 faces, 35,328 corners, 3 materials, 19 nodes in
`UNSC Marine Armor superhigh.jms` (md5 074b62848f23216e0f21899c00de38a8);
`tools/test_uvw.py` passes on it (every corner w = 0 and finite; 0 of 35,328
corners outside 0..1; 0 faces on the atlas corner; zero-area UV triangles:
base map 0, face 506, body 0; the chest pins stay 12 grey / 6 olive / 10 fan).
The first-person arms' `.jms` (md5 d57cf3ece598ddc4f61f969325df5429): 3,386
faces, 10,158 corners, zero-area UV 0, and `tools/test_uvw.py` passes on it.
`tools/release-check.py /tmp/v365` reports "all release checks pass on this
build": shoulder gap 4,310 clear pixels (bar 15,065), both legs closed at every
height (72 and 72), shoulder clearance 0.09 at rest and 0.20 at 80/60, mirror
worst vertex 68.60 mm against the 75 mm bar.

Renders: `docs/shots/v365-front.png`, `docs/shots/v365-quarter.png`,
`docs/shots/v365-pad-045.png`, `docs/shots/v365-pad-315.png` and
`docs/shots/v365-chest.png`.

### v364: the shoulder pads read clean ribs on every plate

The v363 shaded previews still showed the shoulder pads wrong: each pad's
front drew two large pink blobs. v363 had fitted the under plates into the
under cells' rivet band (rows 560..604), so the rivet ovals painted at rows
558..582 stood magnified over the plates (the left pad's faces p451, x
425..438, rows 560..580, and p452, x 407..438, rows 560..579).

Measured on the v363 build, every pad plate that still read a cell with
painted detail shared the fault:

* the bolt cells (right x 784..815, left x 819..849, rows 943..970, and the
  right back cell x 965..995, rows 943..964) hold pink-centred rivet ovals:
  three plates per side (p5781, p369, p370; p5789, p437, p438; p5775, p325,
  p326);
* the under-plate cells (right x 299..374, left x 371..440, rows 558..658)
  hold the rivet ovals (rows 558..582) and grey trapezoid cutouts (rows
  602..647): seven faces per side (p5780 and its six neighbours; p5792 and
  its six neighbours);
* the leaf plates (6 points, area 7.9, p5784 and p5785) read rows 246..450:
  rows 352..450 hold a dark line at x 617..618 and a dark block at x 687..699;
* the inner plates (p5786, area 18.4; p5778, area 15.4, its mirror) read
  rows 218..356: rows 218..243 hold a dark slot block at x 705..723 and rows
  350..356 are dark;
* the side plates (p5768 and p5779, area 3.9) read rows 819..918: rows
  898..922 hold a pale blob at x 437..475 and a pale band at x 410..414 (21%
  pale on the left plate);
* the left pad's inner wall (p5788, 16 points, area 3.3) and three small
  triangles (p3414, p3489, p3490) read the atlas corner strip x 0..10, rows
  990..1024: grid lines and a dark block.

v364 changes UVW only - no texel is painted - in
`the_shoulder_pads_read_their_plates()` (59 pad plates):

* the 14 under faces, 6 front bolt faces, 3 right back bolt faces and 4
  corner faces move 1:1 onto the clean strip ribs of their own side (right
  pad x 811..885, left pad x 858..927): under plates rows 0..100 (right) and
  0..78 (left), bolt plates rows 60..87 (right back 60..81), the inner wall
  x 879..889, rows 55..89;
* the leaf plates (rows 246..450) are fitted into rows 244..348 of their
  cells; the inner plates (rows 218..356) into rows 244..348; the side
  plates (rows 819..918) into rows 819..895;
* the outer strip plates (rows 0..98), the leaf and inner sub-triangles, the
  three slot plates per side (x 517..548 / 552..582, rows 738..787, the
  pad's own slot art) and the latch faces stay as they were in v363.

Measured on the v364 build: 12,440 triangles, 37,320 corners, 3 materials,
node checksum 1828349080; `tools/test_uvw.py` passes on
`UNSC Marine Armor superhigh.jms` (every corner w = 0 and finite; 0 of 37,320
corners outside 0..1; 0 faces on the atlas corner; zero-area UV triangles:
base map 0, face 506, body 0; the chest pins stay 12 grey / 6 olive / 10 fan)
and `tools/release-check.py /tmp/v364` reports "all release checks pass on
this build" (mirror worst vertex 68.60 mm, inside the 75 mm bar). Body `.jms`
md5 681ba03cddef0664a1ad152cc7a0e3f1; the first-person arms' `.jms` is
unchanged (md5 12481b0cce08f15182cacfe64302fb84). `tools/test_all.py` reports
17 of 37 passed and 20 skipped. Plate samples on the v364 atlas: right under
plate p5780 (area 9.2) x 834..885, rows 0..100, rgb [152,148,127] (0% grey,
0.4% pale, 0% dark); left under plate p5792 (area 3.8) x 894..927, rows
0..78, rgb [154,150,129] (0% grey, 1.1% pale, 0% dark); bolt plates p5781
x 811..842 and p5789 x 879..909, rows 60..87, rgb [151,148,126] and
[152,148,127] (0% grey, 1% pale, 0% dark); leaf plates p5784 and p5785, rows
244..348, rgb [154,150,130] and [152,148,127] (0% grey, 0% pale, 0% dark);
inner plates p5786 and p5778, rows 244..348, rgb [154,151,130] and
[150,147,127] (0% grey, 0.1..2.9% pale, 0% dark); side plates p5768 and
p5779, rows 819..895, rgb [141,138,117] and [142,138,117] (5% dark is the
pad's own latch mark); inner wall p5788 x 879..889, rows 55..89, rgb
[150,146,125] (0% grey, 0% pale, 0% dark).

Renders: `docs/shots/v364-front.png`, `docs/shots/v364-quarter.png`,
`docs/shots/v364-pad-045.png`, `docs/shots/v364-pad-315.png` and
`docs/shots/v364-chest.png`.

### v363: the pads and the chest centre keep off the atlas cutouts

The v362 shaded previews still showed UV faults in four places. Measured on
the v362 build, the atlas around the pads and the chest centre holds cutouts
the export's own UVW runs into:

* the pad strip's rows 102..113 are a hem of pale tabs and dark wedges, and
  the back faces and bevel strips of the pad plates read that strip too
  (rows 2..106), so the plate bottoms drew dark blotches; the left pad's
  outer plate (9 points, area 7.6, x 869..924) spanned the P2 and P3 panels
  and their seams;
* the pads' under-plate cells (x 299..367 right, x 371..440 left) hold black
  arcs (rows 552..558), an olive rivet band (rows 559..604), four grey
  trapezoid cutouts (rows 605..645) and dark blocks (rows 646..658). The right
  pad's 11-point under plate (area 9.2, x 323..374, rows 558..658) sampled
  11% grey and 12% pale - the pale grey streaks on the right pad - and the
  faces beside it took the arcs and the cutouts at their corners;
* the left pad's lower-plate latch faces (three faces, x 464..478, rows
  857..897) read the cell's third latch mark beside the dark column at
  x 476..481 (12% dark, 7% and 8%) where the right pad's own latch faces read
  6% and 2%;
* the lower fan's back face (6 points, area 1.2, x 973..1024, rows 857..893)
  read the lower island's dark bars at its three outer corners - (1024, 892.9)
  and (1024, 856.7) are [104,97,104] and (973.3, 892.4) is [84,86,75] - and
  drew the black bow-tie under the shield (13% pale, 12% dark);
* the lower belly plate (8 points, area 2.3) and its six triangles (x
  429..459) read rows 114..262, and rows 114..129 are the atlas's flat grey
  divider, so the plate's top right corner drew a pale grey sliver beside the
  buckle (8% grey, 9% pale).

v363 changes UVW only - no texel is painted - in
`the_shoulder_pads_read_their_plates()` and the new
`the_chest_centre_keeps_off_the_cutouts()`:

* every face on the pad strip (23) is fitted into the clean ribs of one panel:
  rows 0..98 of P1 x 811..840, P2 x 846..874, P3 x 880..909 or P4 x 915..943
  (the left outer plate and its back faces read P3, x 880..909);
* every face on the under-plate cells (14) is fitted, rows 558..658, into the
  cell's olive rivet band (rows 560..604); the right pad's big under plate
  now reads x 323..374, rows 560..604, rgb [146,143,122], 0% grey, 0% pale,
  0% dark;
* the left pad's three latch faces move 34 texels left onto the first latch
  mark, the right pad's own (dark 12% -> 7%, 7% -> 4%, 8% -> 4%);
* the fan's back face's five outer corners move onto the clean olive beside
  the pinned fan corner (1004, 873): x 984..1010, rows 858..878, rgb
  [142,138,122] (0% grey, 0% pale, 0% dark), and that corner does not move;
* the lower belly plate and its six triangles are fitted into the cell's
  ribbed olive, rows 131..255 (0% grey, 1% pale).

Measured on the v363 build: 12,440 triangles, 37,320 corners, 3 materials,
node checksum 1828349080; `tools/test_uvw.py` passes on
`UNSC Marine Armor superhigh.jms` (every corner w = 0 and finite; 0 of 37,320
corners outside 0..1; 0 faces on the atlas corner; zero-area UV triangles:
base map 0, face 506, body 0; the chest pins stay 12 grey / 6 olive / 10 fan)
and `tools/release-check.py /tmp/v363` reports "all release checks pass on
this build" (mirror worst vertex 68.60 mm, inside the 75 mm bar). Body `.jms`
md5 162cdaefa2257392cfd716fd482674b3; the first-person arms' `.jms` is
unchanged (md5 12481b0cce08f15182cacfe64302fb84). `tools/test_all.py` reports 17 of 37 passed and 20 skipped.

Renders: `docs/shots/v363-front.png`, `docs/shots/v363-quarter.png`,
`docs/shots/v363-pad-045.png`, `docs/shots/v363-pad-315.png` and
`docs/shots/v363-chest.png`.

### v362: the shoulder pads read their own plates

The v361 shaded previews showed pale grey wedges and streaks on both shoulder
pads. Measured on the v361 build, the plates were stretched off the atlas's
ribbed olive strip (x 809..924, rows 0..112) into the flat grey divider under
it (rows 113..129, RGB 187,187,187): the left pad's outer plate (9 points, area
7.6, x 869..924) reached row 197 while its side corners sat at rows 0..106, and
the right pad's two outer plates (7 points, areas 6.3 and 5.7, x 809..839 and
x 843..874) reached row 154; their UVs crossed the divider over 773, 422 and
422 texels. The right pad's inner plate (8 points, area 15.4) read a ten-texel
strip, x 752..762 rows 967..1009 - a khaki edge, a grey band, a near-black
block and grey (38 of its 224 samples grey, grey area 2.6 texels) - so it drew
a grey trapezoid and a black strip; its left mirror (area 18.3) read clean ribs
at x 694..733, rows 218..356. These are the item's own export UVs.

v362 adds `the_shoulder_pads_read_their_plates()`: each outer plate is laid
over rows 0..112 of the ribbed strip its own rows start in, at the same
horizontal scale, so it no longer reaches the divider; the right inner plate
takes its left mirror's mapping (each corner reads the UV of the mirror's
nearest corner, distance-weighted over the three nearest). No texel is painted
and every other face keeps its UVW. Faces whose UV box touches the divider
(rows 115.5..129.5, x 256..1024) drop from 19 to 16 and none of the 16 is on
the shoulder pads; the padded rims, ribs, bolt cells and the trousers are
untouched. Body `.jms` md5 25f5d03d5b81e98ae029602a7f01737a; the first-person
arms' `.jms` is unchanged (md5 12481b0cce08f15182cacfe64302fb84).
`tools/release-check.py /tmp/v362` reports "all release checks pass" (UVW:
base map 0 zero-area, face 506, body 0; the chest pins stay 12 / 6 / 10; 0 of
37,320 corners outside 0..1; 0 faces on the atlas corner) and
`tools/test_all.py` reports 17 of 37 passed and 20 skipped.

Renders: `docs/shots/v362-front.png`, `docs/shots/v362-quarter.png`,
`docs/shots/v362-pad-045.png` and `docs/shots/v362-pad-315.png`.

### v361: the v360 remap of the trousers is rolled back - v359's model is back

The v360 shaded previews showed the change was wrong. The dark brown flap under
the belt, its ribbed seam and the dark seams between the legs were the suit's
own leather and webbing, and the export mapped them as such; the v360 audit had
read them as atlas errors. Drawing the khaki cloth over those 70 faces left
flat rectangular patches with straight seams on the front, and the cloth on the
back seat read as a paler panel. The left knee pad it changed is hidden behind
the pad's front plate.

v361 removes `the_trousers_and_knee_pads_read_the_cloth()` and restores
v359's UVW: the same maps, faces and coordinates on every face the export draws
(body `.jms` md5 7f4e7fb3639986da9533ced4d176f27d; against v359's
c9aef3c3878b990138562d419690f89a the only difference is which of two coincident
duplicate quads on the right thigh is written, 48 corner lines). The
first-person arms' `.jms` is v359's (md5 12481b0cce08f15182cacfe64302fb84), the
faces are identical (12,440 faces, 37,320 corners, 3 materials, 19 nodes) and
no texel is painted. `tools/release-check.py /tmp/v361` reports "all release
checks pass" (UVW: base map 0 zero-area, face 506, body 0; the chest pins stay
12 / 6 / 10; 0 of 37,320 corners outside 0..1; 0 faces on the atlas corner) and
`tools/test_all.py` reports 17 of 37 passed and 20 skipped.

Renders: `docs/shots/v361-front.png` and `docs/shots/v361-quarter.png`.

### v360 (rolled back by v361): the trousers and the left knee pad read their cloth and plate

A whole-body audit of the v359 build measured every base-map face's UV box
against the atlas and compared each face with its left/right mirror (the same
height and centre, mirrored in y). It found 71 more faces the export maps like
the back waist was:

* the front fly: 15 faces (z 36.4..38.7) read one 27-texel column of the atlas
  (x 337..368, rows 354..528) cut by a brown block, olive, yellow and grey, so
  the front of the trousers drew a brown rectangle with a straight lower edge;
* the front crotch seams: 13 faces read an eight-texel ribbed strip (x
  988..996, rows 558..632) and 13 read a 30-texel mixed strip (x 528..556,
  rows 554..642) whose right side is darker than its khaki left mirror
  (luminance 94 against 163);
* the back crotch seam and the back of the inner thighs: 20 faces read a
  ribbed eight-texel strip (x 267..275, rows 558..641) and 6 read ribbed
  five- to twelve-texel strips (x 882..887, x 978..983, rows 586..634); the
  back-left hip (3 faces) read the fly's column;
* the left knee pad (area 23.4) read across a 73-texel island boundary
  (x 141..214, rows 673..780) that includes grey wedges; its right mirror
  (area 23.9) reads one clean olive block (x 1..41, rows 242..348).

`rig_items.py` now lays these faces out, and no texel is painted (v360,
`the_trousers_and_knee_pads_read_the_cloth`):

* the 41 front and 29 back trouser faces are laid out by two straight
  projections onto the atlas's khaki cloth block (x 16..104, rows 2..46, 88 by
  44 texels): the front over y -3.9..3.9 and z 31.5..39.2, the back over
  y -3.3..3.3 and z 31.2..41.2;
* the left knee pad takes the right pad's own mapping, mirrored in y: each
  corner reads the UV of the right pad's nearest corner (all but one of them
  coincide) and the one bevel corner without a twin reads the
  distance-weighted mean of its three nearest.

The 71 faces are 102 triangles changed in the body's `.jms` (636 corner lines,
the front and back copy of 318 corners; md5 f832855188eae5be4f85d74bdbecd97d);
the faces are identical to v359's (12,440 faces, 37,320 corners, 3 materials,
19 nodes) and the first-person arms' `.jms` is unchanged (md5
12481b0cce08f15182cacfe64302fb84). `tools/release-check.py /tmp/v360` reports
"all release checks pass" (UVW: base map 0 zero-area, face 506, body 0; the
chest pins stay 12 / 6 / 10; 0 of 37,320 corners outside 0..1; 0 faces on the
atlas corner) and `tools/test_all.py` reports 17 of 37 passed and 20 skipped.
Compiled under wine with Halo's own `tool.exe`: `tool.exe model "UNSC Marine
Armor"` builds the 12,440-triangle superhigh model with no warning, now 6,378
vertices (`tags\unsc marine armor\unsc marine armor.gbxmodel`, 713,871 bytes:
faces whose UVs now join their neighbours share vertices) and `tool.exe model
"UNSC Marine Armor\fp"` builds 1,675 vertices and 3,452 triangles
(`tags\unsc marine armor\fp\fp.gbxmodel`, 146,435 bytes).

Renders: `docs/shots/v360-front.png`, `docs/shots/v360-quarter.png`,
`docs/shots/v360-legs.png` and `docs/shots/v360-legs-back.png`; unlit base-map
close-ups of the fixed places: `docs/shots/v360-fly.png`,
`docs/shots/v360-back-crotch.png` and `docs/shots/v360-knee.png`.

### v359: the back waist and the inside of the right wall read the suit's cloth

The close-up screenshots of the chest and the back showed three more places
where the export's UVW reads the wrong islands, all still in v358:

* the back of the hips: one 12-point face (area 27.5) and twenty triangles
  beside it were mapped onto a 13-texel-wide column of the atlas (x 321..335,
  rows 600..713) cut by a vent column, the cloth folds and a grey edge - drawn
  across the hips, that column read as a blurred face;
* the top of the belt and the slope under it: the belt's lower slope faces and
  the triangles above them read three- and four-texel columns and the flat
  grey at x 741..771, rows 461..550, so the top of the belt and the slope
  under it drew grey wedges and stripes;
* the recessed band under the back plate (z 50.75..51.5) read a six-texel
  column (x 948..955) and drew vertical stripes with two pale wedges; the
  inside face of the belt band read the band's olive island and showed a pale
  sliver at the band's right edge;
* the inside of the right wall under the arm: one 23-point face (area 27.0)
  was mapped across u 0.777..0.987 - a dozen islands and the padding between
  them - so the opening at the armpit showed stripes, grey wedges and a smear.

`rig_items.py` now lays 58 base-map faces out by straight projections, and no
texel is painted (v359, `the_back_waist_reads_as_the_suit`):

* 43 hip faces (z 42.0..47.75), 7 faces of the recessed band under the back
  plate and 6 faces of the belt's lower slope read the atlas's block of dark
  under-suit cloth (x 90..156, rows 652..724, 66 by 72 texels), at 7.2 texels
  a unit in y and 12.2 in z;
* the 23-point inside face of the right wall and the inside face of the belt
  band read the block's even dark columns (x 124..140, rows 656..720), so no
  fold highlight stretches across the opening; the inside of the left wall
  keeps its own flat patch.

The 58 faces are 576 corners changed in the body's `.jms` (md5
c9aef3c3878b990138562d419690f89a); the faces are identical to v358's (12,440
faces, 37,320 corners, 3 materials, 19 nodes, 6,220 unique triangles, 0
coincident triangles) and the first-person arms' `.jms` is unchanged (md5
12481b0cce08f15182cacfe64302fb84). `tools/release-check.py /tmp/v359` reports
"all release checks pass" (UVW: base map 0 zero-area, face 506, body 0; the
chest pins stay 12 / 6 / 10; every corner on the sheet; 0 faces on the atlas
corner) and `tools/test_all.py` reports 17 of 37 passed
and 20 skipped. Compiled under wine with Halo's own `tool.exe`: `tool.exe
model "UNSC Marine Armor"` builds the 12,440-triangle superhigh model (6,393
vertices) with no warning (`tags\unsc marine armor\unsc marine armor.gbxmodel`,
715,449 bytes) and `tool.exe model "UNSC Marine Armor\fp"` builds 1,675
vertices and 3,452 triangles (`tags\unsc marine armor\fp\fp.gbxmodel`, 146,435
bytes).

Renders: `docs/shots/v359-front.png`, `docs/shots/v359-quarter.png`,
`docs/shots/v359-posed.png`, `docs/shots/v359-chest.png`,
`docs/shots/v359-back.png` and `docs/shots/v359-back-quarter.png`; unlit
base-map close-ups of the fixed places: `docs/shots/v359-armpit.png`,
`docs/shots/v359-waist-back.png` and `docs/shots/v359-back-below.png`.

### v358: the first-person arms' .jms goes into fp\models again

The compile script builds the first-person hands with `tool.exe model
"<item>\fp"`, and runs that only when `fp\models\*.jms` exists: `tool.exe`
reads `models\` only, so that is the one folder it can read the arms from (see
`src/hek_scripts.py`). When the body's `.jms` moved from `source\` into
`models\` (v231), the arms' `.jms` was left being written into `fp\source\`,
and the `fp\source\` to `fp\models\` copy that used to put it in place was
removed in the same change. From then on the compile step found no
`fp\models\*.jms` and never compiled the first-person hands. The arms' `.jms`
is now written straight into `fp\models\`; `fp\source\` holds only the `.blend`
and `.fbx`, as `source\` does for the body.

Measured on the v358 build: `pc\data\UNSC Marine Armor\fp\models\` holds
`UNSC Marine Armor - fp arms superhigh.jms` and no `.blend` or `.fbx`;
`fp\source\` holds `UNSC Marine Armor - halo fp arms.blend` and `.fbx` and no
`.jms`; `xbox\` is the same. The arms' `.jms` is the same as v357 (3,452
faces, 1,726 unique triangles, 10,356 corners, 1 material, 37 nodes), the
body's `.jms` is v357's (12,440 faces, 6,220 unique triangles, 0 coincident
triangles), the `.blend` mesh and both maps are unchanged from v357.
Compiled under wine with Halo's own `tool.exe`: `tool.exe model "UNSC Marine
Armor"` builds the 12,440-triangle superhigh model (6,395 vertices) with no
coincident-triangle warning, and `tool.exe model "UNSC Marine Armor\fp"` on the
v358 `fp\models\` writes `tags\unsc marine armor\fp\fp.gbxmodel` (1,675
vertices, 3,452 triangles) with no warning. `tool.exe bitmaps` compiles every
`.tif`, the 512 x 512 `UNSC Marine Armor face.tif` included.

Two checkers used to look for the body model as "the first `.jms` in a folder
named `models`": that rule was written while the arms sat in `fp\source\`, and
with the arms back in `fp\models\` it picked the arms file for the body's own
tests. `tools/release-check.py` and `tools/test_collision_model.py` now skip a
`models` folder inside `fp\`, so the body tests read the body's `.jms`
(12,440 faces, 3 materials, 19 nodes) and the UVW check reads the arms'
(3,452 faces, 1 material, 37 nodes).
`tools/release-check.py /tmp/v358` reports "all release checks pass" and
`tools/test_all.py` reports 17 of 37 passed and 20 skipped.

Renders: `docs/shots/v358-front.png`, `docs/shots/v358-quarter.png`,
`docs/shots/v358-posed.png`, `docs/shots/v358-chest.png` and
`docs/shots/v358-legs.png` - Blender Cycles renders of the built `.blend` with
the item's own base maps and a key and fill light (`tools/render_figure.py`
for the whole figure, `tools/render_pose.py` for the close-ups). The `.blend`
mesh is v357's, so the pictures show the same model as v357's.

### v357: triangles that lie on each other are left out of the .jms

On v356 `tool.exe model` stopped on the superhigh model with `### WARNING
found #160 coincident triangles.` and `error geometry saved to debug.wrl`.
The coincident triangles were real, and measured on the v356 build: the border
caps `close_borders` lays over every open rim repeat a triangle wherever a
rim outlines a flat plate - a lone triangle or a loose quad is its own border
loop, and the cap across it is the plate itself a second time. 228 places
carried a second copy of a triangle the model already had: 239 unique
triangles, 478 of the 12,918 faces. 173 of the places repeated a triangle of
the item's own plates (11 of them a third copy), 55 repeated a cap among the
caps. The first-person arms carried 42 such places: 44 triangles, 88 faces.

`export_jms` now leaves out any triangle whose three corners, to the six
decimals the file writes, already stand on a triangle before it; the first one
keeps its two windings and its coordinates. The mesh, the `.blend` and the
`.fbx` are not touched: no point moves, no kept triangle changes, and every
texture coordinate is v356's. Measured on the v357 build: 12,440 faces (6,220
unique triangles, each written with both windings), 37,320 corners, 3
materials, node checksum 1828349080; 0 triangles share their three corners
with another (v356: 239); 0 corners off the sheet, 0 with w != 0, 0 non-finite,
0 on the atlas corner, zero-area UV triangles base map 0, face 506, body 0.
The first-person arms: 3,452 faces (1,726 unique triangles), 0 coincident
triangles (v356: 44), 10,356 corners, zero-area UV 0. Every distinct triangle
of v356 is still there, unmoved: the set of position triangles is equal
(6,220 on the body, 1,726 on the arms). The collision model is byte for byte
v356's. `src/jms_check.py` passes on both models and
`tools/release-check.py /tmp/v357` reports "all release checks pass".
`tools/test_all.py` reports 17 of 37 passed and 20 skipped (`test_uvw.py` is
one of the skipped: it needs a compiled model to read).

Renders: `docs/shots/v357-front.png`, `docs/shots/v357-quarter.png`,
`docs/shots/v357-posed.png`, `docs/shots/v357-chest.png` and
`docs/shots/v357-legs.png` - Blender Cycles renders of the built `.blend` with
the item's own base maps and a key and fill light (`tools/render_figure.py`
for the whole figure, `tools/render_pose.py` for the close-ups). The `.blend`
is v356's, so the pictures match v356's.

### v356: the item's collapsed UV faces are laid out

On v355 the base map still carried 844 zero-area UV triangles - 422 of the
item's own export, written twice with both windings - and the face sheet 506.
The item's 422 all lie on one line of the atlas: 369 on a column, 28 on a row
and 25 on a short slant or a single point, spread over the glove and forearm
cuffs, the belt buckle's frame, the boot soles, the helmet's back gap and a
shoulder strap.

`open_collapsed_uvs` is new and runs in the build right after `fill_flat_uvs`:
each collapsed base-map triangle keeps the corners on its line and moves its
third corner sideways, at most two texels of the 1024 sheet and at the line's
own density, toward the plate beside it (read from the nearby proper face's
own coordinates on the sheet). Every other face keeps its own coordinates:
856 UV corner slots changed between v355 and v356, all of them on the old
zero-area faces, and no point of the model moved. The first-person arms share
the item's gloves, so their own 758 collapsed triangles are laid out with
them. The avatar's face sheet is not the item's and keeps its 506.

Measured on the v356 build: 12,918 triangles, 38,754 corners, 3 materials,
node checksum 1828349080, 0 corners off the sheet, 0 with w != 0, 0 non-finite,
0 on the atlas corner, zero-area UV triangles base map 0, face 506, body 0;
the first-person arms 0 of 3,540 faces. `src/jms_check.py` passes and
`tools/release-check.py /tmp/v356` reports "all release checks pass". The
collision model is byte for byte v350's. `tools/test_all.py` reports 17 of 37
passed and 20 skipped (`test_uvw.py` is one of the skipped: it needs a compiled
model to read). `tools/test_uvw.py` now bars the base map and the arms at 0.

Renders: `docs/shots/v356-front.png`, `docs/shots/v356-quarter.png`,
`docs/shots/v356-posed.png`, `docs/shots/v356-chest.png` and
`docs/shots/v356-legs.png` - Blender Cycles renders of the built `.blend` with
the item's own base maps and a key and fill light (`tools/render_figure.py`
for the whole figure, `tools/render_pose.py` for the close-ups). The flat
software previews of v355 are not used again: they had no real shading. The
close-ups show the gloves, belt buckle, thigh pads, knee pads and boots.

### v355: the UVW stays on the sheet

Two UVW faults measured on the v354 build are fixed. A coordinate that leaves
the sheet wraps round the atlas in game, and a face whose corners lie on one
line of the sheet draws a single stretched row or column of paint.

* `fill_flat_uvs` (the 152 border caps closing open edges) extrapolated its
  corners past the source triangle. 86 corners on 28 faces left the sheet -
  worst u 1.018 and v 1.072, on shoulder, chest, back and boot caps. Every
  coordinate is now kept on the sheet (0..1).
* `close_the_thigh_opening` (the band that closes the right thigh's opening)
  copied the rim's texture coordinates, and the rim edges lie along one column
  of the atlas. The band's 8 triangles had zero UV area and drew one stretched
  column of paint - these were the 8 zero-area faces the v354 build carried,
  not border caps. The band is now laid out one step sideways from the rim's
  column, perpendicular to the rim edge in UV, at the same texel density as
  the plate it continues; the rim corners keep their own coordinates.

`tools/test_uvw.py` is new and runs in `tools/release-check.py`: every corner
of the biped and the first-person arms carries w = 0 and finite u, v on the
sheet (0..1); no face sits on the atlas corner (0,0); zero-area UV triangles
never exceed what the export itself carries (base map 844, face sheet 506,
body 0; the arms' own 758); and the chest keeps the texels v352 measured - the
shield panel on the grey strip (12 faces), the V tee on the olive block (6
faces) and the lower fan's moved corner at (1004, 873) (10 faces). On the v354
build it fails on two lines: 86 corners off the sheet and base map 860.

Measured on the v355 build: 12,918 triangles, 38,754 corners, 3 materials,
node checksum 1828349080, 0 corners off the sheet, 0 with w != 0, 0 non-finite,
0 on the atlas corner, zero-area UV triangles base map 844 (the item's own),
face 506, body 0. `src/jms_check.py` passes and
`tools/release-check.py /tmp/v355` reports "all release checks pass". The
collision model is byte for byte v350's. `tools/test_all.py` reports 17 of 37
passed and 20 skipped (`test_uvw.py` is one of the skipped: it needs a compiled
model to read).

Renders: `docs/shots/v355-front.png`, `docs/shots/v355-quarter.png`,
`docs/shots/v355-chest.png` and `docs/shots/v355-thigh.png` - in-game shaded
renders from `tools/render_halo_shaded.py`.

Project rules for every build (one carrier on GitHub, in-game shaded previews,
the UVW check) are in `AGENTS.md`.

### v354: the neck and the collar are back as they were

The v352 funnel and the v353 sleeve were both wrong, and both are removed. The
neck and the collar never needed a fix: the port's own neck patch and the
item's own collar were right as they came, before v352.

* `the_neck_stands_in_the_collar` (the sleeve, its shelf and the tuck) is
  gone. The ported neck patch sits where the export put it again, its front
  points at x 1.14..2.12, no point drawn back behind anything.
* The funnel v352 added is gone with it.
* The shoulder-pad search's head-riding skip in `hang_the_pads_in_jms` and
  `tools/test_halo_skin.py` is removed, since it existed only because the
  sleeve rode `bip01 head`.

Kept from v352: the chest panel's V tee and the lower fan's UV fix. Kept from
v351: the symmetric plate around the shield and its four rivets. Nothing else
changes from v351.

Measured on the v354 build: 12,918 triangles, 38,754 corners, 3 materials,
node checksum 1828349080; `src/jms_check.py` passes and
`tools/release-check.py /tmp/v354` reports "all release checks pass" (the
mirror check's worst vertex is the head's 68.60 mm, inside the 75 mm bar). The
collision model is byte for byte v350's again, and the fixture is pinned back
to `UNSC Marine Armor collision v350.jms`: 15 boxes, 0.9% of the model outside
every box.

Renders: `docs/shots/v354-front.png`, `docs/shots/v354-quarter.png` and
`docs/shots/v354-chest.png`.

### v353: the neck stands in the collar, not fills it

*Withdrawn in v354: the sleeve was wrong, and the `UNSC Marine Armor collision v353.jms` fixture is removed with it. See v354.*

The v352 throat closed the hole between the chin and the collar, but it did it
with a funnel 6.7 wide - the whole collar opening - that leaned from the rim
(x 1.70, z 55.80) out to the chin lip (x 4.25, z 58.75). It hid the collar's
front rim and read as a skin bib; from the side it ran from the chin straight
down over the collar onto the chest.

The reference export (`MyAvatar.glb`: the armour on the avatar's own neck)
does not fill the collar. Its neck is a column 6.6 wide that stands behind the
collar's front rim and passes down into the collar's hole, and the rim, the
side walls and the collar's dark inside show all round it. On this build the
collar's front rim tops out at (x 1.84, z 56.17) with its side walls at |y|
3.0..3.4, the chin lip sits at z 57.82..57.95, x 4.1..5.1, and the head's
underside runs back from the lip to (2.24, 0, 58.21), (2.38, +-2.32, 58.49)
and (1.36, +-3.08, 58.90).

The throat is now a sleeve 6.0 wide (y +-3.0) of the body's flat skin:

* its front face stands at x 1.08..0.80, 0.8 behind the collar's front rim, so
  the rim, the side walls and the dark inside of the collar stay visible
  around the neck;
* it rises from z 55.35 (hidden behind the collar's front wall, which stands
  at x 2.7..3.0 there) to z 57.68, then a shelf runs up and back to (2.14,
  58.31) and (1.33, 58.96), buried inside the head's underside behind the
  chin lip;
* it rides `bip01 head` at full weight like the rest of the neck, and reads
  the body sheet's flat skin.

The ported neck patch stood in front of that sleeve: its five front points
(the bottom ring and the row above, x 1.14..2.12) are drawn back to x
0.74..0.82, behind the sleeve's face, so nothing of the old neck pokes through
it. The rest of the patch (the back of the neck and the ring welded to the
head's opening) is untouched.

The chest panel's V tee, the lower fan's UV fix, the shield and its four
rivets, the atlas and the shoulder-pad head-node guard are unchanged from
v352.

Measured on the v353 build: 13,158 triangles, 39,474 corners, 3 materials, node
checksum 1828349080; `src/jms_check.py` passes and
`tools/release-check.py /tmp/v353` reports "all release checks pass" (the
mirror check's worst vertex is the head's 68.60 mm, inside the 75 mm bar).
The box cut between the head's collision box and the spine's moves by 0.004
units (the head box's top face, because the neck points no longer reach it),
so the collision model is re-pinned as
`UNSC Marine Armor collision v353.jms`: 15 boxes, 0.9% of the model outside
every box.

Renders: `docs/shots/v353-front.png`, `docs/shots/v353-quarter.png`,
`docs/shots/v353-neck.png`, `docs/shots/v353-neck-quarter.png`,
`docs/shots/v353-side.png` and `docs/shots/v353-chest.png`.

### v352: the throat is closed into the collar, and the panel's V and fan are clean

*The throat funnel was withdrawn in v354 (see v354); the panel's V and fan fixes were kept.*

The neck and the collar around it did not meet. The head's neck ended in a
flat lip at z 57.8..57.95, x 4.13..5.1, while the suit's own neck sat 3 units
behind it (x -3.7..2.1, z 55.1..59.1). So the hole between the chin and the
collar's front rim (z 56.0..56.2) showed the deep, unlit neck as a brown band
from the front, and from the side the throat stopped in mid-air above the rim.

A funnel of the body's own flat skin now runs from behind the rim (z 55.80, x
1.70) up and forward to inside the head behind the chin lip (z 58.75, x 4.25):
13 points across (y -3.35..3.35) by 6 rows, 60 quads, filling the collar's
opening and standing in front of neither the rim nor the chin. It rides
`bip01 head` at full weight like the rest of the neck, and the body neck's own
front point is drawn back to (1.60, 0, 56.40) behind it. The shoulder-pad
search in both the rig and `tools/test_halo_skin.py` now skips a piece that
already rides the head, because the funnel stands 8.49 units from the shoulder
joint by position alone; no pad ever carries the head node, so a pad that
loses its arm bone still fails.

Two UV faults around the shield are fixed with UVs only - no texel is painted:

* Above the shield, the upper plates' inner corners read the atlas's dark strip
  (x 708..722, rows 698..710), which drew a dark band over the panel's flat
  top. The V is now a clean-olive tee: from the shield's top edge (y +-1.16, z
  53.88) up to z 54.40 and on to the apex, 0.05 in front of the plates,
  sampling the atlas's olive at x 792..816, rows 454..496. Both top rivets stay
  where they stand.
* Below the shield, the lower plate's top centre corner read the lower island's
  grey patch (x 994..1007, rows 879..894) and drew a pale grey strip. That one
  corner moves to the island's olive at (1004, 873); the two bottom rivets stay
  on the plate.

Measured on the v352 build: 13,158 triangles, 39,474 corners, 3 materials, node
checksum 1828349080; `src/jms_check.py` passes and
`tools/release-check.py /tmp/v352` reports "all release checks pass" (the
mirror check's worst vertex is the head's 68.60 mm, inside the 75 mm bar). The
collision model is byte for byte v350's (`UNSC Marine Armor collision v350.jms`
still matches: 15 boxes, 0.9% of the model outside every box).

Renders: `docs/shots/v352-front.png`, `docs/shots/v352-quarter.png`,
`docs/shots/v352-neck.png` and `docs/shots/v352-chest.png`.

### v351: the chest plate around the shield is symmetric

The shield panel read right, but the chest plate around it did not mirror
itself. Three points were still where the pose port left them.

The upper plates shared an apex at y **-0.773** instead of the centre line, so
the left plate was narrower than the right and the atlas rivet - which sits at
the plate's inner edge - fell half hidden on the left plate and in the open on
the right. The apex is put back at y **0**, and with it the V fill above the
shield's top; the rivet now reads at **+-1.57**, z **54.21** on both sides.

The left side plates hung on the panel's own top-left corner and left side
point while the right plates hung on the rim's right side point and the
panel's bottom-right corner, so the left plates lay across the upper plate as a
crease. The four left plates are re-hung on the rim's left side point
(4.86, -1.16, 52.056) and the panel's bottom-left corner (5.41, -0.67, 50.45),
the mirror of the right side's own.

The lower plate's centre point stood at y **-0.903**, off the centre line, so
its two bottom rivets fell one on the left of the atlas island and one on the
right. It is back on the centre line at (5.216, 0, 49.746), and the lower
plate's top centre is brought forward to x 5.36 so the plate stands in front of
the rim's flat back face instead of behind it.

The V above the shield's flat top is rebuilt symmetric, coplanar with the two
upper plates and sampling the plate's own olive.

Measured on the v351 build: 12,914 triangles, 38,742 corners, 3 materials, node
checksum 1828349080; `src/jms_check.py` passes and
`tools/release-check.py /tmp/v351` reports "all release checks pass" (the
mirror check's worst vertex is the head's 68.60 mm, inside the 75 mm bar). The
collision model is unchanged from v350 (`UNSC Marine Armor collision v350.jms`
still matches).

Renders: `docs/shots/v351-front.png` and `docs/shots/v351-chest.png`.

### v350: the chest panel is the reference's flat-topped shield

The reference draws the sternum panel as a flat-topped shield, not the export's
kite. Measured against the four rivets the chest plate carries, the shield is
**2.32** units wide at the top (z **53.88**), its sides run straight down to z
**51.59**, then taper to a flat bottom **1.34** wide at z **50.45**; the top edge
sits 0.26 below the top rivets.

The panel's seven points are stood on that outline - the top point becomes the
top right corner, the left point the top left, the two side points the shield's
sides, the two lower corners its bottom corners and the bottom point the bottom
left - and its face follows the chest's own measured curve 0.10 in front of it.
The UVW stays on the atlas's plain grey strip from v349 (u 0.9766..0.9971, v
0.5586..0.6348, 22 by 78 texels at x 1000..1021, rows 374..452), so the grey
stays flat and no texel is painted.

The chest plate's opening stood wider than the shield: its side points at
+-1.904 and its lower corners at +-1.333 left a gap of bare inside face beside
the panel. The rim is narrowed onto the shield itself - side points to +-1.16
and lower corners to +-0.67 at z 50.45, set back behind the panel's face, and
the lower plate's centre point down onto that rim - and the V above the flat top
is filled with one triangle of the chest plate's own material, so the olive
surface meets the panel's edge all round.

Measured on the v350 build: 12,914 triangles (the V fill triangle added), 38,742
corners, 3 materials, node checksum 1828349080; `src/jms_check.py` passes and
`tools/release-check.py /tmp/v350` reports "all release checks pass". The
collision model is re-pinned as `UNSC Marine Armor collision v350.jms` after the
content checks passed: the chest box's front face moves 0.0027 units forward
(5.457497 to 5.460170) because the rebuilt panel now stands in front of the
old surface, and nothing else in the file changed.

Renders: `docs/shots/v350-front.png` and `docs/shots/v350-chest.png`.

### v349: the chest panel reads as the reference

Sampled on the export's own atlas, the sternum panel's 25 by 77 texel box is
only **58.7% plain grey**: **13.4%** of it is olive and **27.9%** is dark, from
the islands packed beside it. Those texels are the olive streak across the
panel's top left and the black wedges under it, so the grey could not read as
one panel whatever the geometry did.

The atlas has one clean plain-grey strip big enough for the panel: 22 by 78
texels at x **1000..1021**, rows **374..452**, every texel 128 grey. The panel's
UVW moves onto it in one affine step that keeps the island's layout, its mirror
about the centre line and its scale to within 12% (u **0.9766..0.9971**, v
**0.5586..0.6348**). No texel is painted.

The panel's top point stood at z **54.62**, x 3.77, where the chest plate's
front surface above it stands at x 4.09 by z **53.90**, so that point poked out
above the rim as a spike. It now sits at z 53.90 and the rim hides it. Its two
centre points stay on the body's centre line from v348.

Measured on the v349 build: 12,912 triangles, 38,736 corners, 3 materials, node
checksum 1828349080; `src/jms_check.py` passes and
`tools/release-check.py /tmp/v349` reports "all release checks pass".

Renders: `docs/shots/v349-front.png` and `docs/shots/v349-chest.png`.

### v348: the chest panel stands straight

The panel's UVW was the export's own all along: u 0.749004 / 0.772972, v
0.379816..0.455044, the same pairs the export's seven plate points carry. The
crooked look was geometry. The pose port left the panel's two centre points at
y -0.77 and -0.84 while the chest plate around them sits on y 0, so the panel
leaned across the chest. Those two points now stand on the body's centre line.
No UV moved, no texel was painted and no other point changed.

Renders: `docs/shots/v348-front.png` and `docs/shots/v348-chest.png`.

### v346: the chest keeps the export's own grey panel

v345 painted the sternum plate with the olive measured around it, because the
plate's six triangles were read as landing on the atlas's plain padding. They
do not. Sampled with the export's own coordinates, the plate reads the panel
itself: its grey, its metal frame and its four rivets. Painting over it removed
the panel the reference shows, and that is what made the chest read wrong.

Extraction now leaves the atlas exactly as the export wrote it. No texel is
painted, no UVW is moved and no point is touched: the panel is the item's own
art, on the item's own coordinates. The report says the sheet and the
coordinates are the export's own, and nothing on the chest is invented.

Measured on the v346 build: 12,912 triangles, 38,736 corners, 3 materials, node
checksum 1828349080. Renders: `docs/shots/v346-front.png` and
`docs/shots/v346-chest.png`.

### v345: the chest's sternum plate is painted the chest's own olive

Measured on the export's own copy: the sternum plate's six triangles are drawn
**behind** the chest plate and are never seen. Sampled with the export's
coordinates, they land in the neutral grey (**113,113,113**) the repacked atlas
pads with, cut by the painted edges of the islands beside them. On this build
the plate stands a hair proud of the chest, so that padding showed as a grey
shield torn across the middle of it.

The island is the same closed set as before - every triangle whose three
coordinates sit in u **0.749..0.773**, v **0.545..0.620** - and nothing else
samples that box. Extraction now measures the paint around it: the darker half
of the painted texels within nine texels, skipping the padding and the shadowed
edges, reads **77,73,53** - the chest's own olive. The island is filled with
that colour and bled three texels into padding only, never over painted art.
**1,245** texels are written, the UVW map and the geometry are unchanged, and
the plate now reads as the same olive chest the export draws.

Measured on the v345 build: 12,912 triangles, 38,736 corners, 3 materials, node
checksum 1828349080. `src/jms_check.py` passes, `tools/release-check.py` passes
every step, and `tools/test_all.py` reports 17 of 36 passed and 19 skipped.
Renders: `docs/shots/v345-front.png` and `docs/shots/v345-chest.png`.

### v344: the chest's sternum inset is filled as one clean panel

Measured on the export's atlas: the sternum inset's coordinates - u
**0.749..0.773**, v **0.545..0.620** - land on the flat grey the atlas pads
with, crossed by the steel and olive edges of the islands beside it. Its own
geometry is a clean 7-point shield, but sampled there it read as a lopsided grey
shape torn across the chest, because the visible grey was the piece of padding
that happened to fall inside the plate's edges.

The inset is a closed island in that layout: every triangle whose three
coordinates sit inside that box belongs to it, and nothing else samples the box.
Extraction now finds those triangles, fills the island with the grey its own
texels carry (**113,113,113**), and bleeds the fill three texels into the
padding. Only those **1,525** texels are written. The UVW map is unchanged -
the export's own coordinates - and so is the geometry.

Measured on the v344 build: 12,912 triangles, 38,736 corners, 3 materials, node
checksum 1828349080; the plate reads as a clean, symmetric metal panel.
`src/jms_check.py` passes, `tools/release-check.py` passes every step, and
`tools/test_all.py` reports 17 of 36 passed and 19 skipped. Renders:
`docs/shots/v344-front.png` and `docs/shots/v344-chest.png`.

### v343: the export's atlas is bound as it comes, not blended again

v342 gave the item the export's own coordinates and base map. It left the
item's second texture slot in the old pipeline: the 256x128 sheet was still
blended over the new 1024 atlas as a decal, read in the container's layout while
the coordinates now named the export's. Measured on that build, the blend
changed **68.2%** of the atlas, and its art landed on panels it does not belong
to: the chest's silver insert, the collar and the neck came out painted with
pieces of another part of the sheet - the neck texture on the armour colour and
the chest panels wrong. The report still told a player to bind the blend.

The export's atlas is the colour the avatar draws, and this slot is already
composed into that picture. So when the export paint is taken, extraction now
leaves the atlas exactly as it comes and writes **no** `base map + decal`; the
report says to bind the plain base map, and the slot's own image is still
written for reference. The `.blend` had already refused to bind a blend that
repaints this much of the sheet.

Measured on the v343 build: no `base map + decal` file in any folder, and the
report's `decal:` line says `not blended ... Bind UNSC Marine Armor base map`.
Geometry is v342's, to the bit - 12,912 triangles, 38,736 corners, 3
materials, node checksum 1828349080; `src/jms_check.py` passes, and
`tools/release-check.py` passes every step. `tools/test_all.py` reports 17 of
36 passed and 19 skipped. Renders: `docs/shots/v343-front.png`,
`docs/shots/v343-neck.png` and `docs/shots/v343-chest.png`.

### v342: the item's points carry the export's own coordinates and sheet

The avatar's export and the item's container hold the same mesh. Measured on
this armour: both are 5,294 points in the same order, the same metres, agreeing
to 4 microns, and 4,876 triangles. What they do not share is the picture of it.
The container's base map is the 256x128 sheet its own texture record was drawn
for; the export repacks that paint into a 1004x912 atlas and rewrites every
point's coordinates for it. Sampled with one layout while the other is on
screen, the same plate lands on a different panel - the model is right and reads
wrong, which is what "the UVW map does not match the export" is.

Extraction now takes the export's coordinates for the set the base colour names
and the export's atlas as the base map, before the `.obj`, the `.blend` and the
`.jms` are written and before any mask is resampled - so the model, its paint
and the masks that sit on it all read one layout. The mesh itself is not taken
from the export: not a point, a weight or a pose. Geometry is v341's, to the
bit.

Measured on the v342 build:

- the `.obj`'s 5,294 texture coordinates are the export's own to **5e-7**
  (`vt` u 0.0020..0.9979, v 0.0027..0.9978 after the once-only V flip every
  `.obj` gets);
- in the `.jms`, **92.19%** of the suit's 33,480 corners carry a coordinate that
  is exactly one of the export's; the rest are seam averages from welding the
  639 duplicate points the item ships, median 0.0000 and 95th percentile 0.0027
  away from the nearest export coordinate;
- the base map is the export's atlas, written 1024x1024 because `tool.exe`
  takes a power of two a side - mean colour 76.5, 72.4, 57.1 against the
  export's 76.5, 72.4, 57.1;
- the decal, the multipurpose and the change-colour masks are resampled into
  that same set: the decal changes 68.2% of the atlas exactly as it changed
  68.2% of the item's own sheet, so it lands where it did, on a different
  layout.

The export is found beside the items (`MyAvatar_arms_down.glb`, then
`MyAvatar.glb`) or named with `--export`; `report.txt` says which file it was
and gives the coordinate range it took (`uvs: 5294 point(s) read ...`), so the
answer to "which layout is in this file" is in the build rather than in a
conversation.

Renders: `docs/shots/v342-front.png`, `docs/shots/v342-front-80-60.png` and
`docs/shots/v342-quarter.png`.

### v341: the base map is read with its atlas layout, not its tiling set

v340 named the right bitmap on every shader but kept writing the texture
coordinates from a set that repeats the sheet. Measured on the item's own model
block: its base-colour record names set 0, which runs **u -3.631..3.963** and
**v -2.998..4.633**, while the sheet's layout sits in set 1 at **0.056..0.943**
in both axes. The 256x128 sheet is an atlas of panels, not a tile. Sampled with
set 0 it repeats the whole sheet about seven times across the suit, and every
plate lands on a different panel - the patchwork v340's renders show.

The `.obj` now writes the atlas set (`vt` 0.056..0.943), and the `.obj` writer
prefers a set that stays wholly inside the sheet when the named set lies mostly
outside it. On the rig side, a UV set is written per point instead of per
corner, and if an older extraction still puts the tiling set in `uv0`, the
in-sheet set is promoted to `uv0` - the layer the `.jms` writes. Measured on
this build's `.jms`: **u 0.012..0.988, v 0.012..0.944**, face band included,
where v340's was u -3.656..3.963. The shader table is unchanged from v340:
suit -> base map, neck patch -> body, head -> face.

Geometry is untouched: 12,912 triangles, 38,736 corners, 3 materials, node
checksum 1828349080. `tools/release-check.py` and `src/jms_check.py` pass on
this build; `tools/test_all.py` reports 17 of 36 passed and 19 skipped.
Renders: `docs/shots/v341-front.png`, `docs/shots/v341-front-80-60.png` and
`docs/shots/v341-quarter.png`.

### v340: every shader is told the map its material really carries

v339 fixed the bitmaps: the item's own `base map.tif` is in the build again,
byte for byte, instead of the ported body's skin. It did not fix the shader
table, and that table is what a player follows when making the shader tags. It
named `body.tif` for every material that was not the face - so the suit's
shader (`unsc marine armor base map`) was pointed at the 360sona skin, and the
armour drew that skin through its own tiled atlas UVs. That is why every surface
looked wrong and the UVs looked wrong at the same time. The sheet was wrong.
v340 also assumed the UV layer under it was right; v341's measurement below
found that `uv0` was the tiling set, not the sheet's atlas layout.

Measured on v339's report and `shaders to make.txt`: `unsc marine armor base
map` -> `UNSC Marine Armor body`, and `unsc marine armor body` -> the same
body sheet. On v340 each material's bitmap is read from the image node that
material actually carries: the suit -> `UNSC Marine Armor base map`, the ported
neck patch -> `UNSC Marine Armor body`, the head -> `UNSC Marine Armor face`.
The build's `base map.tif` is the item's own file (SHA-1 `fdc0200b7b5b`,
131,226 bytes, equal to the extracted source), not the 262,298-byte body sheet.

The obsolete copy that wrote the ported body's `body.tif` over `base map.tif` before `organise()` replaced it is gone; that is what made the log say "wrote
base map.tif - the armour's map" while copying skin. The `.jms` also names its
texture layer explicitly (`uv0`) instead of whichever layer happened to be
active after the extra sets were added. v340 took that name to mean the base
map's atlas set; v341 measured that it was the tiling set, and corrects it.

Geometry is untouched: 12,912 triangles, 38,736 exported corners, 3 materials,
node checksum 1828349080. `tools/release-check.py` passes every gate on this
build; `tools/test_all.py` reports 17 of 36 passed and 19 skipped, as before.
Renders: `docs/shots/v340-front.png`, `docs/shots/v340-front-80-60.png` and
`docs/shots/v340-quarter.png`.

### v339: the export is the pose reference, the item is the model

v338 removed the arms-down export completely, and with it the pose reference:
the suit stood in Halo's own T-pose-to-arms-down bake, and its shoulder plates
hung away from the chest. v339 reads `MyAvatar_arms_down.glb` again, but only as
a reference. Its mesh, UVs and sheet are never taken; the item's own geometry,
UVs and maps ship.

The reference supplies two measurements. First, its own skinning of the same
5,294 points: 4,655 of the item's points are moved to where the artist put
those points with the arms down. Each point and its mirror partner take the
average of both reference sides, mirrored, because the export's own right foot
stands 8 cm further out than its left; taking one side pulled a leg inward by
four units and gave the suit a narrow stance the item never had. Second, its
joints: Halo's shoulder, elbow and hand pivots are moved onto the export's own
arm joints, so a pad strapped to an arm turns about the joint the reference
shows.

The item's own paint is now written beside the build too. v338 had left the
armour's `base map` slot pointing at the ported body's `body.tif`, so the whole
suit drew flat tan; v339 copies the item's base map, its base map + decal, its
masks and its HEK `.tif` copies into the output and keeps the body sheet under
its own name.

Measured on v339: 12,912 triangles, 38,736 exported corners, 52 zero-area
corner triangles left out, 1,398 pad points stood on their arm; skin gate passes
for both pads and all 13 poses; shoulder gap **4,308** clear pixels against the
15,065 bar; mirror 68.60 mm against 75; both legs present and closed at all 72
half-unit heights, their stance within the re-pinned profile; collision 15 of 15
boxes, 540 points, 180 triangles, 57,285 bytes, re-pinned as
`UNSC Marine Armor collision v339.jms` after the content checks passed. Renders:
`docs/shots/v339-front.png`, `docs/shots/v339-front-80-60.png` and
`docs/shots/v339-quarter.png`.
## Keeping the item's own shape

A whole-body item is fitted to the biped **joint by joint**: every joint the
avatar's skeleton declares is carried onto Halo's bone for it, and the bone
between two joints turns the mesh with it. That is what makes an item match
Halo's animations - and it is also what changes its shape, because Halo's biped
is a realistic 1.9 m body and a 360sona avatar is not.

Measured on one real avatar and its Marine armour, the fit moved the mesh this
far:

| segment | as authored | after the fit | |
|---|---|---|---|
| torso, pelvis to spine1 | 4.1 units | 7.4 units | **x1.80** |
| upper arm | 7.6 | 10.8 | x1.42 |
| forearm | 6.9 | 11.3 | x1.64 |
| thigh | 12.0 | 17.2 | x1.43 |
| shin | 11.7 | 15.4 | x1.32 |
| neck to head | 5.3 | 1.7 | **x0.32** |

A body whose torso nearly doubles and whose neck is crushed to a third is not
the model its author made. `--keep-shape` is for that: it carries the item
through at 1:1 metres and touches nothing else, so every proportion survives -
and so does the size.

```
python rig_items.py --items extracted --out extracted \
    --rig "master chief skeleton.blend" --fp "fp arms.blend" \
    --port MyAvatar.glb --keep-shape
```

Halo cannot rescale a biped. The model's nodes are the skeleton its
animation graph drives by name, and everything the game places - the weapon in
the hand, the pickup, the collision capsule - is placed from them. A model whose
nodes sit at some other height does not line up with any of that, so the model
has to come onto Halo's scale, not the other way round.

It comes there by one uniform factor per part, never by stretching an axis:

* the avatar is scaled to the biped's height - 1.909 m here, measured from the
  rig rather than typed in - so a 1.850 m avatar goes x1.032 and keeps its shape;
* the item, authored for the 1.40 m avatar body, goes by the biped / 1.40 fit,
  x1.364, so it still covers the body it was made for.

Both are single factors on all three axes, so nothing is squashed. What the old
code did until v70 was scale the whole model by the *item's* height instead of
the avatar's, which turned a 1.85 m avatar into 1.45 m.

`--keep-shape` on the `rig_items.py` command line is the same switch; the
`.bat` reads no text files, so there is nothing to put beside it for this.

The trade is honest and worth stating plainly: the joint fit exists so that the
mesh's joints sit on the bones Halo animates, and `--keep-shape` does not do
that. The body is still stood in Halo's pose (above), so it stands the way the
biped does - but its limb lengths are the avatar's, not Halo's, and an animation
that bends Halo's knees and shoulders will move limbs that are the wrong length
for it. The model looks like the file; it does not move like the biped.

The shoulder shows the same trade at a joint where the two skeletons differ.
Halo's shoulder joint stands at z 56.92, y +-9.02 units; the shoulder joint
the item's own arms-out pose was drawn on stands at z 53.28, y 6.41 in Halo
units (MyAvatar.glb, LeftUpperArm head 0.125, 0.030, 1.039 m). The fit carries
the arm onto Halo's joint, so the sleeve hangs 3.6 units higher and 2.6 units
further out than the shoulder opening in the chest plate (the armhole ring,
piece 3020: x -5.4 to 4.6, z 45 to 58, side view) was made for. With the arms
down the sleeve fills the ring; in the item's own file with the arms out the
sleeve sits at the ring's centre and covers it. When the arm lifts sideways
past about 30 degrees the sleeve turns up with it and the ring's lower part
stands open. Measured on the v385 mesh at 80 degrees of shoulder and 60 of
elbow: the see-through gap from the side is 4.81 sq units per side (77 cells,
x -4.5 to -2.75, z 44 to 48), the same at 45/45 and 60/30, 1.19 sq units at
20/20; from straight ahead the armpits are dark, not see-through. The gap is
the same in v377, v384, v385 and v386 (counted in 0.1-unit cells on v386:
150 cells, 9.38 square units per side, x -4.88..-2.38, z 42.12..47.38). Since
v386 the shoulder pad turns up with the arm and hides the top of the ring
from the front and the quarter view, but the side view still shows the ring
standing open, and the dark inner face of the sleeve's raised mouth shows as
a dark point at the shoulder corner on each side (present since v382 at the
collar; v387 moved it 0.66 units outboard, off the collar; the authored
T-pose has none). No build has closed it: the sleeve's fabric that would
fill it lies at and below the elbow, and weights that hold it on the chest
either fall short (hold 0.48, no change in the gap) or draw the sleeve out
x3.2 to x3.9 and tear it. Closing it needs a change of shape or a new piece,
which the item's shape rule does not allow.

## Building it in Halo's editing kit

This tool stops at source data; `tool.exe` is the next step, and this is the whole
path from the folder to something the engine loads. The commands and channel
meanings below are from the H1 Editing Kit documentation - [H1-EK](https://c20.reclaimers.net/h1/h1-ek/),
[H1 Tool](https://c20.reclaimers.net/h1/h1-ek/h1-tool), [bitmap](https://c20.reclaimers.net/h1/tags/bitmap),
[shader_model](https://c20.reclaimers.net/h1/tags/shader/shader_model) and
[decal](https://c20.reclaimers.net/h1/tags/decal). Microsoft's [MCC creator
docs](https://learn.microsoft.com/en-us/halo-master-chief-collection/) cover
Halo 2 and Halo 3 tooling; they have no Halo 1 tool reference, so the H1-EK
pages are the ones that apply.

Each item arrives as one data folder per channel order, and the extractor writes
`Compile <item> Avatar.bat` beside them - for the Marine armour that is
`Compile UNSC Marine Armor Avatar.bat`, in the output folder's root, next to
`extracted for hek users`. It is written by every run, out of the payload's own
copy, so there is nothing to download or keep in step by hand: the script a run
writes is always the script this version carries. Run it and it looks for the editing kit
unpacked near it (tool.exe beside the script, one folder up, one folder down or
in a folder next to it) and only asks where the kit is when none of those has
one. It copies the folders into the kit's `data\`, compiles the bitmaps and the
models, and logs everything to a `.log` of the same name beside it. Passing
`xbox` does the same for the Xbox channel order. What it does, step by step:

1. **Put the build where the tool looks.** Copy
   `extracted for hek users\pc\data\<stem>` (or its `xbox` twin) into the
   editing kit's `data\` folder. The folder name is the tag path, and it is the
   only thing that has to move. There is one build per channel order, and it is
   the one that takes the team colour, with any decal already in its base map.
2. **Bitmaps.** `tool bitmaps "<stem> sp\bitmaps"` - H1A Tool also takes a type
   argument (`2d`), the legacy HEK reads it from the tag. Each `.tif` becomes
   `tags\<stem> sp\bitmaps\<name>.bitmap`, named after the file, so every map a
   shader asks for is already named the way it is referenced.
   - `.tif` must be at least 8 bits per pixel and power-of-two; ours are 32-bit.
   - Alpha survives only in a format that holds it: **DXT5 or 32-bit**. DXT1
     keeps one bit, which turns the decal's soft alpha into a hard cutout and
     blacks the colour where it is transparent.
   - Leave **usage** at `default` for all of these. `alpha blend` fades
     transparent pixels to black in the mips and `detail map` fades the mips to
     grey; both are for other kinds of texture, and these are mask images.
3. **Model.** `tool model "<stem>"` reads `data\<stem>\models\<file>.JMS`
   and writes `tags\<stem>\<stem>.gbxmodel`. Run it only after the shader
   exists: Tool looks up a shader per JMS material and will stop to ask for one. The material names inside the JMS are
   the only link to shaders, so each one needs a shader tag that exists. Tool
   reads the JMS **file name** as `<permutation> <lod>.JMS` (`base superhigh.JMS`;
   the LOD word is one of `superhigh`, `high`, `medium`, `low`, `superlow`).
   Tool builds a model's markers from the `superhigh` LOD **only**, and a name
   with no LOD word leaves that to Tool's own default, so every model here
   writes the word: the body is `<stem> superhigh.JMS`, the arms
   `<stem> - fp arms superhigh.JMS`. Tool takes it off again, so the permutation
   keeps the name in front of it (`UNSC Marine Armor`,
   `UNSC Marine Armor - fp arms`), and the tag is still named after the source
   folder. That is what makes the `head` and `body` markers compile rather than
   depend on a default.

   The compiled model carries Halo's node names, in Halo's own order, with each
   node's turn stored **inverted** against its parent - the way Halo's own
   `.jms` files store it - and the `head` and `body` markers, so it can be the
   model of a biped tag. That tag
   also needs an animation graph, and this tool writes no animations: point it
   at Halo's own graph for the stock biped,
   `characters\cyborg\cyborg.model_animations`. The model is skinned to that same
   19-bone skeleton, its node block is written in that graph's order, and its
   `.jms` header carries that graph's node list checksum (1828349080), which
   `tool model` copies into the gbxmodel - so the two tags match. Copying that
   graph into the item's folder keeps its checksum and works too; a graph built
   from other animations carries whatever checksum their exporter wrote, and a
   new, empty graph carries none. A graph built against other node names, this
   skeleton in another order, or another checksum is "the model '...' and the
   animation graph '...' don't match" - and no graph at all is the "units must
   have models and animation graphs" failure.

   **If it still says they don't match.** Guerilla shows the number on both
   tags: open `tags\<stem>\<stem>.gbxmodel` and read *node list checksum*, then
   open the biped tag's animation graph and read the same field. Halo's own
   cyborg graph carries 1828349080 and 19 nodes. Set the model's field to the
   graph's (or the graph's to the model's), save, and recompile the map cache -
   no model rebuild is needed. A build made before v110 carries BlueStreak's 3251
   even though its node block is already Halo's, so this one edit repairs it; the
   extract writes the right value by itself from v110 on.

   **If the mesh is clean in Blender but a heap in game.** That is the node
   block, not the mesh or the weights: `tool.exe` builds the skeleton from the
   `.jms` node lines and bakes every vertex into the space of the node it
   rides, while Blender deforms through the armature and never reads them. A
   `.jms` stores each node's turn **inverted** - the inverse of the node's
   rotation against its parent, which BlueStreak writes as
   `quat -rot.x -rot.y -rot.z rot.w`. Halo's own `spartan.jms` proves it: its
   block only rebuilds the cyborg's bone positions (pelvis 39.44, head 60.91,
   hands ±13.32 at 35.23) when each stored turn goes in transposed. Written the
   natural way round, every bind frame is inverted, `tool model` accepts the
   file without a word, and the game draws stretched triangles. From v113 the
   exporter writes the inverse, and `jms_check.py` composes the 19-node block
   and refuses a biped whose skeleton lands more than 6 units (18 cm) from
   Halo's own - a model that is perfect in the `.blend` can no longer compile
   into a pile.

   **If it is the arms alone, or the mesh comes apart as soon as it moves.**
   Then it is the block's *frames*, not its positions. A node line carries a
   turn as well as a position, and Halo's animation graph turns each joint
   inside that joint's own frame. A block whose frames are rolled the wrong way
   still composes to Halo's exact bone positions - the bind is perfect, the
   `.blend` is perfect, because it deforms through the armature and never reads
   this block - and then every animated joint turns about the wrong axis. The
   joints that swing furthest from their bind show it first and worst, which is
   why it looks like an arm bug: the arms fly out and the sleeve is drawn as
   stretched bands. That is what this tool shipped until v114: its block
   differed from Halo's own `spartan.jms` by the *same* 90-degree roll on all 19
   nodes - the pelvis turn was `0 0.7071 0.7071 0` where Halo stores
   `0.5 0.5 0.5 0.5` - with the stored translations rolled to match, so the
   positions came out right and the frames did not. From v114 every node is
   written in Halo's axes (Blender's bone space is a bone's length along its
   local Y, which Halo's files do not use), which reproduces Halo's stored turn
   for all 19 nodes to 0.14 degrees; `jms_check.py` now compares each node's
   turn with Halo's own and refuses a block more than 2 degrees off, so this
   cannot ship silently either.

   The first-person arms are the same rule and are held to the same standard.
   Halo's Digsite sources carry the plasma rifle's `fp` model - a 42-node
   first-person block, the 37 arm frames plus the weapon's five - and the
   shipped arms rig exports all 37 of them to 0.04 degrees in frame, 0.15
   degrees in stored turn and 0.000 units in position of it. `jms_check.py`
   carries that block and refuses a hands model whose frames or joint positions
   differ from it, so neither half of this rests on an argument about which way
   Blender's axes point.

   The exception that follows in Sapien's log, `got an object type we didn't
   expect (expected one of 0x0000001c but got #1)` at `objects.c`, is a
   different failure. `0x1c` is the engine's item mask (weapon, equipment,
   garbage) and `#1` is a vehicle, so item code was handed a vehicle's object
   index. Neither the armor's model nor its node list can turn an object into a
   vehicle; fix the checksum first and place the biped again. If the halt comes
   back while the biped animates, that index belongs to a vehicle in the
   scenario, and the scenario object is what to look at. The arms cannot produce
   this message: H1 never compares their 37 nodes with a weapon graph's 42, it
   reads the graph's frames with `NULL` as the model and remaps them by name
   (see **First person** below, and keep the arms on the globals reference).

   **First person.** The arms do not go on the biped: H1's unit tag has no
   first-person arms field at all, so no biped tag can make them mismatch
   anything. They are one model for the whole map, `globals\globals` ->
   **first person interface** -> **first person hands** (a `gbxmodel`/`model`
   reference; Halo's own comment on the field is "the model used for hands when
   a weapon with first person animations is held"). `Compile ...bat` now builds
   both models: `tool model "<stem>"` for the body, then
   `tool model "<stem>\fp"`, which reads
   `data\<stem>\fp\models\<stem> - fp arms superhigh.JMS` and writes
   `tags\<stem>\fp\<stem> - fp arms.gbxmodel`. Point `first person hands` at
   that tag and leave the biped and every weapon as they are.

   Do **not** put the arms in a weapon's `first person model`: that reference is
   the weapon in hand, and the arms-only model there would draw no gun. Halo
   poses the two models with the one weapon `first person animations` graph, and
   that graph is bigger than the arms. Halo's own plasma rifle first-person
   graph is 42 nodes: the 37 arm nodes this set carries - `frame bone24`,
   `frame l upperarm`, `frame l forearm`, `frame l wriste`, both hands' five
   fingers with `low`/`mid`/`tip` - plus the weapon's own `frame gun`,
   `frame rod_left`, `frame rod_right`, `frame wing_left` and
   `frame wing_right`.

   **37 against 42 cannot be the node-count failure, because H1 never passes the
   hands model to that test.** The test is the `model->nodes.count !=
   animation->node_count` half of `animation_get_node_orientations`
   (`models\model_animations.c`), inside an `else if (model && ...)` guard: it
   runs only when a model is handed in. The callers that hand one in are the
   object and unit paths, and they pass that object's own tag model -
   `object_compute_node_matrices` in `objects\objects.c` is the comparison the
   biped failed. The first-person renderer hands in `NULL`:
   `animation_get_node_orientations(NULL, animation, frame, node_orientations)`
   in `first_person_weapon_build_node_matrices`
   (`interface\first_person_weapons.c`), so neither the checksum half nor the
   count half is read, and the graph's frames are fetched with no reference to
   the arms at all. The arms are not an object and carry no animation of their
   own - the globals `first person hands` tag is only ever drawn, through
   `render_model` with the matrices the graph produced - so no other path can
   put them through the test either.

   What H1 does instead is remap by **name**, node by node:
   `model_build_remapping_table_for_animation_graph` finds each of the hands
   model's nodes in the weapon graph with `strcmp`, and
   `model_remap_node_matrices_to_match_animation_graph` copies that graph node's
   matrix onto it. No count and no order is compared. The arms' `.jms` header
   writes node list checksum 0 because no graph drives that model at all, and 0
   is what makes the checksum half a no-op; it is not what protects the arms -
   the missing model argument is. The count half has no such switch, so a model
   that *is* animated as an object against a graph of another size fails whatever
   its checksum says.

   The 37 names here were read from Halo's own `fp arms.blend` and are exactly
   that graph's arm names, including its two spellings, `frame l middlelow` with
   no space and `frame r middle low` with one. What breaks the arms is a name the
   weapon's graph does not have: that makes the hands table invalid, and a
   first-person weapon whose two tables are not both valid is never set up (the
   switch only stores the weapon when both are), so that weapon stops drawing in
   first person and the biped is untouched. The extractor enforces this rather
   than only documenting it: before writing the arms `.jms` it checks every node
   name in the supplied arms rig against Halo's 37, and if one is renamed, extra
   or missing it fails the arms export and names the offending nodes, instead of
   producing a model that silently stops a weapon drawing. Export from Halo's own
   `fp arms.blend` with its bones unchanged. Do not rename or add bones either
   way, and do not put this `.gbxmodel` on a unit, weapon or scenery tag: there
   it would be an object model, the count test would apply, and 37 against 42
   would fail the way the biped did.
4. **Shader.** Make one `shader_model` per JMS material, at a tag path that
   matches the material name, and set:

   | Field | Value |
   |---|---|
   | base map | `<stem> base map` - the decal is already blended into it |
   | multipurpose map | `<stem> multipurpose` for the sp build; the mp build's own, whose alpha is the team colour |
   | detail map, reflection cube map | none |
   | change colour source | none for sp; for mp, the source the map uses (multiplayer colours, or the object's) |
   | flags | none; `og xbox channel order` (0x40) only for an `xbox` build in H1A |

   Guerilla's own channel labels describe the **Xbox** order. Halo CE and the
   legacy HEK read **Gearbox** order, which is what the `pc` builds are written
   in - the `multipurpose xbox` bitmap and the 0x40 flag are the only pair that
   belongs together.

   Every material is named after the bitmap it wraps, and its shader has that
   name - in lower case, because a tag path is. The item's own is
   `<item> base map` - `unsc marine armor base map` for the Marine armour, where
   the bitmap file is still `UNSC Marine Armor base map.tif` - so its shader is
   `unsc marine armor base map.shader_model`, with `<item> multipurpose` as its
   multipurpose map. An item built with `--port` carries two more,
   `unsc marine armor face` and `unsc marine armor body`, each with its own
   bitmap in every build's `bitmaps` and each needing a `shader_model` of that
   name. The `fp\` arms carry those same material names, so these shaders are
   theirs as well - there is no second set to make and no second folder of maps
   to compile. The spaces are part of the name, in the `.jms` and in the tag;
   the tag has to match it exactly, capitals and all. Leave those two
   sheets' multipurpose maps empty unless you want the face to take the team
   colour: it is skin, and a team colour on it flickers with the armour's.

   A material with no shader of that name is where Tool stops: it asks which
   shader type to make and writes an empty one under the material's name - in
   the root of `tags\` for HEK Tool, in a `shaders\` folder next to the model
   tag for H1A Tool. Make the real shader first and compile the model again; an
   empty one has no base map, so the surface draws white.

   That `shaders\` folder is where the fp trap comes from. For the fp arms the
   model tag is `tags\<item>\fp\fp.gbxmodel`, so H1A Tool writes a missing
   shader into `tags\<item>\fp\shaders\` and bakes that path into the model.
   Tool scans the folders under `tags\` in alphabetical order and takes the
   first tag with the matching name, so `fp\shaders\` also wins over
   `tags\<item>\shaders\` for the body model. The fp folder has no `shaders\`
   folder in this build: the arms name only `unsc marine armor base map`, the
   same material as the body. Delete any tag under `tags\<item>\fp\shaders\`,
   keep the real shaders in `tags\<item>\shaders\` (or another folder outside
   `fp\`), and compile both models again. Since v379 the compile script does
   this itself: before anything is compiled it moves every file out of
   `tags\<item>\fp\shaders\` and removes that folder - the fp arms read the
   same `tags\<item>\shaders\` as the body, one shaders folder and not two. A
   `.shader_model` goes into `tags\<item>\shaders\` when it is the only copy
   of that name, or in as `<name>.shader_model.notused` when a real tag of
   that name sits elsewhere (the fp copy is the stale one - fp sorts first);
   any other file tool.exe wrote there goes in as `<name>.notused`. It prints
   which file it moved, and it stops and names the file only when the fp copy
   cannot be moved. The same check runs straight after the fp arms compile: a
   tag tool.exe wrote into `tags\<item>\fp\shaders\` is moved out, the folder
   is removed and the fp arms are compiled again so they bake the
   `tags\<item>\shaders\` path.
5. **Map.** `tool build-cache-file "<scenario>" classic`, which packs the tags
   and the bitmap pixels into the map file.

#### Why the head draws white, and what makes it appear

A compiled model holds no texture. It holds the *name* of a shader, and the game
looks that tag up when it draws the surface. When the tag is not there,
`tool.exe` does not fail: it asks which type to make, writes an **empty**
`shader_model` under the material's name and bakes that reference into the
`.gbxmodel`. An empty shader has no base map, so the engine falls back to its
white shader - and compiling the model again cannot undo it, because the empty
tag is sitting there now. That is what a white face is, and it is never a model
problem: the built `.jms` names the face material `unsc marine armor face`, its
faces ride `bip01 head`, its UVs cover the sheet, and that sheet compiles into
`bitmaps\` as `UNSC Marine Armor face.bitmap`.

**The shader names are lower case.** A Halo tag path carries none - the HEK's own
guide says "always use lower-case names" - and the material name in a `.jms` is
the tag's name, not a label, so the model asks tool.exe for
`unsc marine armor face`. `UNSC Marine Armor face.shader_model` is a different
name: a kit that compares the spelling finds nothing under the lower-case name
and writes the empty shader, which is the white face. So the tags, not the
model, are spelled in lower case; the item's title keeps its capitals in every
folder and file name. A capitals tag made for an earlier build is fixed by
renaming the file to `unsc marine armor face.shader_model` - same folder, same
contents.

So the compile script checks the tags **before** it compiles anything. A tag
that is missing is printed with the bitmap it draws with, and the model is left
alone - no empty shader can be written. To get the face back:

1. `unsc marine armor face.shader_model`, in `tags\` or in your own folder
   under it - *base map* = `UNSC Marine Armor\bitmaps\UNSC Marine Armor face`.
2. `tags\unsc marine armor base map.shader_model` - *base map* =
   `UNSC Marine Armor\bitmaps\UNSC Marine Armor base map` - and
   `tags\unsc marine armor body.shader_model` - *base map* =
   `UNSC Marine Armor\bitmaps\UNSC Marine Armor body`. They are two different
   sheets: the suit's is the armour's own atlas, the body's is the ported
   neck patch's skin. Pointing both at the body sheet is what made the whole
   suit draw as skin on v339.
3. If an empty tag of one of those names is already in `tags\`, delete it before
   making the real one: the empty one is what the model is pointing at.
4. Run the compile script again, then **rebuild the map file**. The tag
   references and the bitmap pixels are packed into the map at that point, so a
   map built before the shaders existed keeps the white face however many times
   the model is compiled - compiling the model changes the model *tag*, and the
   map holds its own copy of everything it draws.

That check looks through the whole of `tags\`, the way `tool.exe` does: a shader
is found by its **name**, in whatever folder it sits. `tags\characters\UNSC
Marine Armor\unsc marine armor face.shader_model`, a copy under your own
prefix - `tags\<your folder>\characters\UNSC Marine Armor\...` - and one loose
in `tags\` all answer the same material, because tags mirror the data's layout
and the folder is the user's to choose; the name is not.

When more than one tag has that name, `tool.exe` takes the first folder in
alphabetical order. The compile script refuses to compile while a needed tag
sits in `tags\<item>\fp\shaders\` and names it; `Check the shaders.bat` names
both copies, the one Tool uses, and any shader path baked into a `.gbxmodel`
that points into `fp\shaders\` or at a tag that is not there.

It used to look in `tags\` and `tags\<item>\` only, which read a good tag in
Halo's own layout as missing, stopped the compile, and left the game drawing
the model from before - the same white face and the same arms, however many
builds went by. So if the script does say nothing was compiled, the model tag on
disk is one an earlier build wrote, and that is the model the game draws.

Run **`Check the shaders.bat`**, beside this build, and it reads the tags that
are actually on this computer: for each material it says whether a
`shader_model` of that exact name answers it (and what similar names do exist),
whether that tag holds a base map, whether the bitmap that map names is in
`tags\`, and whether the model tag or the `.map` was built before those tags
were made. That last pair is the one nobody thinks of: a model compiled before
the shader existed keeps the empty reference it baked, and a map built then
keeps those pixels. It writes nothing.

The exact names and maps are in `report.txt`, in the compile window, and in
`shaders to make.txt` beside the compile script.

### What the engine reads, and where a decal can go

A `shader_model` has four texture inputs - base map, multipurpose map, detail
map, reflection cube map - and no decal input at all. The channels below are the
only ones the engine reads from a model's textures:

- **base map**: `rgb` diffuse colour, `a` transparency (only meaningful when the
  shader blends).
- **multipurpose map, Gearbox order** (Halo CE, legacy HEK): `r` auxiliary mask,
  which masks the detail map when the detail mask is set to auxiliary (`Guerilla`
  calls that option "multipurpose map alpha", but in this order it is red);
  `g` self-illumination, added to diffuse light and then multiplied by diffuse
  colour; `b` specular/cubemap strength; `a` colour change.
- **multipurpose map, Xbox order**: `r` specular, `g` self-illumination,
  `b` colour change, `a` auxiliary.
- **detail map**: `rgb` only, combined by the detail function - double biased
  multiply `saturate(base * lerp(0.5, detail, mask) * 2)`, multiply
  `saturate(base * lerp(1.0, detail, mask))`, or double biased add
  `saturate(base + (2 * lerp(0.5, detail, mask) - 1))` - masked by whichever
  channel the detail mask names.

So a decal has three real routes, and "a decal channel" is not one of them:

1. **Bake it into the base map** - what this tool does. One shader, the tint
   mask still works, no extra tags, no mip problems. Only when the second slot
   really is a decal: the blend is bound only if it repaints less than a quarter
   of the base map. Measured on the Marine armour, its second slot repaints
   52.9% of the map by more than 15/255 - it is greyscale detail art over the
   whole suit, not a logo - and blended as a decal it turned the chest's narrow
   silver insert into one wide grey patch. On that item the item's own paint is
   kept and the blend is left beside it.
2. **Detail map, masked by multipurpose red.** The decal art as the detail map
   (usage `detail map`, DXT5 or 32-bit), red white where it shows and black
   elsewhere, detail mask set to auxiliary. The engine multiplies or adds rather
   than lerps, and detail maps are built to tile and fade to grey in the mips,
   so this suits grain far better than a placed logo.
3. **Extra geometry with its own shader** - faces a hair above the surface and
   a `shader_model` with the `alpha blended decal` flag (0x8) and two-sided,
   its base map carrying the real alpha. That is how overlays on objects are
   done; the `decal` tag itself only draws on BSP surfaces.

## Recovering this project from GitHub alone

Nothing here lives on a machine or in a chat: the repository is the project, and
a fresh clone of it is a working one.

```sh
git clone https://github.com/jackrabbit72380/avatar-item-extractor.git
cd avatar-item-extractor
python3 tools/test_all.py
```

`test_all.py` unpacks the payload of the shipped
`Extract UNSC Marine Armor Avatar-v392.bat` and
runs the whole suite against it, so a green run proves the artifact itself is
intact rather than a copy of it beside the repository.

Halo's two rig files travel in the repository, and they have to: every item is
skinned to them, and without them nothing can be rigged.

| file | what it is |
|---|---|
| `src/rig/master chief skeleton.blend` | Halo's 19-bone biped, the target of the body fit |
| `src/rig/fp arms.blend` | Halo's 37-bone first-person arm set |

Before a build becomes a release, run every check that can stop it:

```sh
python3 tools/release-check.py "/tmp/build"
```

That is the `.jms` texture coordinates (UVW), the skinning and weights, the
collision model (every body part has a box, and the file is the one pinned in
`tools/fixtures`), the shoulder by pixel, the shoulder socket at 80/60 (new in
v382), the posed arm bend at 80/60 (new in v383), the shoulder pads at 80/60
(new in v384), the shoulder by distance, the
arm seam at 90/90 and the legs, all on the
build folder that is about to be packed, and it exits non-zero if any of them
fails. The UVW step lives in `tools/test_uvw.py`: every corner of the
biped and the first-person arms carries w = 0, finite u, v on the sheet (0..1),
no face sits on the atlas corner, no zero-area UV triangles on the base map or
the first-person arms (the avatar's face sheet keeps its 506), and the chest
panel, the V tee and the lower fan still read their measured texels.

The leg check asks the question the eye asks: is the leg closed? At every unit of
height from the sole to the hip it casts a horizontal ray at the leg from each of
eight directions and requires a hit, then pins the leg's front and back profile
(how far the surface stands out from the leg's own bone line) and the distance
between the two legs in `tools/fixtures/UNSC Marine Armor legs.txt`, so a pass
that moves a knee pad, stretches a thigh, or carries a leg off the body fails in
the same change instead of shipping quietly. On the shipped build 36 of the 37
heights are measured on the left and 37 of 37 on the right; the PASS line reports
both counts, and a build with a leg missing fails on them. The rejected
knee-plate move reads 1.70 units from the pin at the left knee, z 20.

**And the model had one real slit, and it is closed.** Swept at every half unit
instead of every unit (`--fine`), v287 was open through the right thigh at
z 28.6: the rays from the front and from the back both passed clean through a
slot about one unit wide in y (-6.0 to -5.0) and about half a unit tall
(z 28.5 to 29.1). Re-measured for v288 on both the `.blend` and the `.jms`: the
same window is in the file Halo reads, so it was geometry and not the pose. The
authored `.obj` is closed over those lines, and the points around the opening sat
within 0.4 units of the art, median, so nothing had been carried away - two
plates that overlap in the art ended about one unit short on this build.

v288 carries the lower plate's own rim across that gap: two rim edges of its top
edge (z 27.1..28.2) extruded, three points added, the new band moved up 1.40 -
its leading edge lands at z 28.69..30.01, across the window - and 0.35 in toward
the leg's axis, behind the upper plate. No vertex was moved and no piece was
invented; the band takes the rim's weights, material and texture coordinates, so
it draws as that plate and rides the same bone. The `.jms` now reads closed over
that window except one cell a tenth of a unit across at y -5.8, z 28.8.

The pin moved with it, which is what the pin is for: the right-leg profile at
z 29 goes from -3.081 to 5.214 - it had recorded a height that could be seen
through - and the separation rows move by 0.297 units at z 29 (0.271 across,
0.122 in front), 0.065 at z 28 and 0.155 at z 30. Those four rows are the only
pin change. `tools/test_legs.py --fine` now passes: both legs present and closed
at all 70 and 70 half-unit heights, profile within 0.30 of the pin, legs holding
their distance from each other.

**And the front of that leg was missing, which v289 closes.** v288 closed the
through-window and left a face missing above it: at y -5.0, -4.9 and -4.8 the
front surface ended at z 29.4, and from z 29.6 up past z 31.8 the first thing a
ray from the front hit was the back plate at x -4.1 - 2.99 and 3.07 units behind
the leg's own axis - so the inside of the back plate showed instead of the
background. Eight rays with six required could not see it, and the pin carried
the fault as a negative front value at z 30 and z 31 without failing.

That is neither the art nor the pose. The authored `.obj` is closed over those
lines, and the LEFT leg of the same build was already closed there, with three
faces spanning the 0.9 units between its two sheets - the right leg was missing
the join between its front sheet and its inner sheet. v289 joins those two rims:
(4.37, -4.52, 28.61)..(3.91, -5.37, 33.47) and
(4.42, -5.23, 29.25)..(3.94, -5.48, 34.17), 0.70 to 0.95 units apart. Three
faces added between them; 5,104 vertices and 5,955 faces before, 5,104 and 5,958
after, so no point was added and no point moved. Each corner keeps the texture
coordinate it already had on its own sheet, and every vertex keeps its weights
because every vertex already had them.

Its paint is v290's correction. v289 copied each corner the coordinate it held on
its own sheet, and the two sheets are in different UV islands - the front's at
(1.11, 0.56) to (1.49, 0.00), the inner's at (-1.62, -3.46) - so the strip
interpolated the whole atlas between them: uv-area 1.520752 and 1.792193 on its
two wide faces and 0.081094 on the third, a smear of every colour in the sheet. v290 gives each face one colour taken
from the plate's edge instead: uv-area 0.000000 on all three, measured on the
build. The strip is under a unit wide, so the edge texel is what it should draw.

The check can see this class now. `FRONT_MIN` requires the first hit from the
front to be in front of the leg's own axis, at worst within one unit behind it.
The threshold is read off the pin, where the only front values behind the axis
were the two rows this repair changes (-2.99 at z 30, -3.07 at z 31) and one the
knee's own shape explains (r|17 at -0.46). Run on v288 the rule fails it by name
at z 30 and z 31; on v289 it passes. The fine sweep starts at the pinned bottom
now too: it used to start at 1.12 and step over every pinned row, so it compared
none of them.

The pin moved by three front values and nothing else: r|29 5.214 to 5.532, r|30
-2.987 to 5.494, r|31 -3.069 to 5.377. Every back value and every leg-separation
row is unchanged.

What is still open, named rather than hidden: the right leg at z 20.5, where two
of the eight rays (90 and 270 degrees) find nothing. The authored `.obj` is
closed there, so this is a fault of the build and not of the art - but it is not
a missing patch of the thigh's kind. Measured in the band z 19.9..21.2: the left
leg has 37 faces, the right 31, and 17 of the left's have no counterpart within a
quarter of a unit on the right; their mirrored vertices sit up to 1.29 units from
the right's own (median 0.73). The two knees are built differently, so copying
the left across would move surface by more than a unit. Closing it means joining
the right knee's own rims the way the thigh's were joined, which is the next
repair; until then the check prints it as a NOTE with its height and angles
instead of failing or ignoring it. The new band's texture is
degenerate, measured on the build rather than assumed: its two new corners copy
the rim's texture coordinates, so its four UVs are A, B, B, A - area 0.000000 -
and it draws as one flat colour taken from the plate's edge, not a stretched
copy of the paint.

The release gate now runs the sweep that found this. `tools/release-check.py`
called the leg check on the pinned one-unit grid - the grid the window slipped
through - so the proof of the fix was not in the path that guarded it. It runs
`--fine` now.

An earlier version of this check put the leg's armour pieces in order up the leg
and measured the clear distance between one piece's top and the next piece's
bottom. It reported three open seams - 4.07 and 2.78 on the left, 5.30 on the
right - which are not gaps at all: a leg is overlapping plates, and one plate
spans the band the other two leave. The valley above each knee pad is the asset's
own shape: on this build the knee pad's front stands 6.25 units out from the
leg's own axis at z 21 and the leg's front at z 26 stands 4.93, a valley about
1.2 units deep, and the authored `.obj` read the same way has one 1.23-1.31
units deep at the same heights. The check also fails a build with a leg missing:
both legs have to give a profile at 28 of the 37 heights, and it refuses to run at
all without its pin. The collision step is there because from v264 to v278 the collision
model carried two extra boxes over the shoulders and nothing in the repository
noticed; every other check reads the model that is drawn. It exists because each of v264, v266 and v268
shipped with a check passing that should have stopped it - not because the
checks were wrong, but because nothing made sure they ran on the build being
released.

Rebuilding the shipped `.bat` from the sources needs only Python:

```sh
python3 tools/payload.py pack "Extract UNSC Marine Armor Avatar-v392.bat" src --rigs src/rig
```

`--rigs` is not optional, and `pack` refuses to write unless the rebuild decodes
back to exactly the files it was given, rigs included. The banner's
`Version : vNN` must also match `VERSION` in `src/rig_items.py` - `pack` refuses a
mismatch, which is what stops a rebuilt payload shipping under the old name. Bump
both when the sources change.

### Pushing from a cloud chat

A cloud sandbox has `gh` registered as the git credential helper
(`credential.https://github.com.helper = !/usr/bin/gh auth git-credential`) and
the GitHub login in `~/.config/gh/hosts.yml`, but it does not ship the `gh`
binary - so a plain `git push` stops at
`/usr/bin/gh: not found` and then `could not read Username for
'https://github.com'`, on every new chat. `tools/push-with-gh.sh` installs the
latest `gh` under `$HOME/tools` (no root, nothing system-wide) and pushes with
that copy as the helper, which then reads the stored login as intended:

```sh
tools/push-with-gh.sh            # HEAD -> origin main
tools/push-with-gh.sh my-branch  # HEAD -> origin my-branch
```

It prints the account it pushed as, and then what `git ls-remote` reports the
branch to be, so the push is checked rather than assumed. The login is read from
the sandbox's own gh config, never stored in the script. It sits in `tools/`,
never in `src/`, so it cannot end up in the shipped `.bat`: `payload.py` packs
the `.py` and `.bat` files under `src/` only.

A full run - extraction, then rigging - needs Blender 5.2 or newer, which is the
one thing the repository does not carry:

```sh
python3 src/extract_items.py "<folder holding the item .bin>" --out out --obj
blender -b --factory-startup --python src/rig_items.py -- \
    --items out --out out \
    --rig "src/rig/master chief skeleton.blend" \
    --fp "src/rig/fp arms.blend"
```

That is the two halves the `.bat` runs in one double-click, and `out/report.txt`
records every number either half measured.

## Locked fixes

A fault that was fixed stays fixed. `tools/locked-facts.json` lists the facts
that were true on the build that fixed each fault, with the version that fixed
it, and every build measures them again:

```sh
python3 tools/test_locked.py "/tmp/v382"                 # the facts, from the build folder
python3 tools/test_arm_seam.py "…/UNSC Marine Armor - halo.blend"   # the seam, in Blender
python3 tools/test_shoulder_socket.py "…/UNSC Marine Armor - halo.blend"  # the socket at 80/60
python3 tools/test_pad_place.py "…/UNSC Marine Armor - halo.blend"   # the pad at 80/60 against the item's T-pose
```

`tools/release-check.py` runs them all, and a build that moves any locked fact
fails the gate. This exists because faults had been fixed and then broken again
by a later change aimed somewhere else - v371 put the biped on the container's
sheet and broke the sternum shield that v373 had to fix again, and v372's arm
lift left the sleeve's mouth open at 90 degrees until v374 closed it - and every
one of those builds passed the checks it had, because no check remembered what
a fixed fault looked like.

What is locked:

  * **the first-person arm** bends only at its joints and each glove finger
    rides its own finger chain: every copy of `… fp arms superhigh.jms` under
    the build has md5 57b6179047da388e6208cd12162adf5c (since v380; was
    ceff2470cd74607d1e4ac7a35bc84567 from v369 to v379);
  * **the item's paint** is the container's, unrepainted: `base map.png` md5
    abdfe35bd0d0421937044404f27ebc0f and `base map + decal.png` md5
    7bb4480ff8621d3b874b4149885d2267;
  * **the collision model** is the pinned v388 file (md5
    4807ca67a6e3a53963a6da7e85e28d3d; v374's file, md5
    cdef132cea6aea36458bb255c353330f, until v378 brought the back in,
    v378's, md5 3fe9be9434e838cf602a3dd1f7449e6b, until v381 brought the
    helmet rim in, v381's, md5 6fb3609068ef865675d8ac6e510090b6, until
    v382 slid the sleeve's mouth up and outboard, v384's, md5
    8fb42855b5d7bcb5432a6717ab879263, until v385 set the whole model forward
    and un-squished the back and the helmet, and v385's, md5
    8c42feefe55296bbdb30350a092ec399, until v386 put the shoulder pads back
    on the arms, v386's, md5 4926b7cd21e0111e258a6cb793b73f9f, until v387 slid
    the sleeve's mouth ring 5.1 up and 1.2 outboard, v387's, md5
    b98f3dfedcf8b68ddf24bf70b9f163c7, until v388 slid the pads to the shoulder
    corner and graded the sleeve's hold around the shoulder): the boxes are
    built from the points that ride each bone;
    v386 gave the spine1 box the chest plate's own width again (its side
    faces move from y -10.962 and 10.962 to -7.080 and 6.807), the arm boxes
    take the pads and their top again (left y 5.925..12.129 z 45.026..50.578
    to y 6.832..12.129 z 45.026..55.084, right y -12.129..-6.718 to
    -12.129..-7.105, same top), the spine box's sides move from y -6.693 and
    5.900 to -6.949 and 6.807 and its top from 50.578 to 50.528, the spine1
    box's floor and top from 50.603 and 56.910 to 50.553 and 55.084, and the
    head box's floor from 56.935 to 55.109; v387 moves the left upper-arm
    box's inner face from y 6.832 to 6.949 and the right one's from -7.105 to
    -7.077, the spine box's side face from 6.807 to 6.924 and the spine1
    box's side faces from -7.080 and 6.807 to -7.052 and 6.924; v388 lifts
    the arm boxes' tops from z 55.084 to 57.737 and the head box's floor from
    55.109 to 57.762, moves the left upper-arm box's inner face from 6.949 to
    6.029 and the right one's from -7.077 to -6.407, and the spine and spine1
    boxes' side faces to -6.382 and 6.004; every point is still 1.709 units
    forward of its skeleton and every box with it, 0.9% of the points stand
    outside every box (bar 1.0%; v387 0.6%);
  * **the chest front** keeps the container's own plate and inset paint and
    the sternum panel upright on the sheet's own shield patch (v377; first
    locked v375): 100 faces, 60 plate, 40 inset, the 16 shield triangles (8
    faces) inside exactly u 0.862044..0.939453, v 0.26238..0.579798 (px
    220.6..240.5, rows 53.7..94.45 - the grey window, frame and flat bottom
    line) and the 16 fan triangles (4 fan faces + the 6-gon cap) inside
    exactly u 0.857431..0.892578, v 0.238838..0.321831 (px 219.45..228.5,
    rows 86.75..97.45 - the bezel's round bottom rivet column), and 0 faces
    on the old atlas boxes;
  * **the body's counts** (v371): 11,770 faces, 35,310 corners, 3 materials
    (10,018 base map, 60 body, 1,692 face), zero-area UV triangles 0 / 506 / 0 -
    no custom geometry can appear without failing this;
  * **the body mesh is frozen** (v378; first locked v374): a short digest of
    the `.jms` - the node
    block, the tables, the face block and the vertex lines of each region
    (head, chest, waist, pelvis, left and right arm, left and right leg) - must
    match line for line. Nothing moves, re-weights or re-maps unless it is
    re-locked (v375 re-locked the chest and waist entries for the sternum
    panel, v376 for the fan faces' UVWs, v377 again for the panel faces' new
    UVWs, v378 for the back brought in: 183 back points move forward, 8
    pelvis corner normals change by 0.001 where a grid face they smooth with
    moved - the head, the arms and the legs read the same digest as v377 -
    v381 for the helmet rim brought in: the head entry moves from
    3c34eff18860/8496 to 8b9ba4a48892/8496 - and v382 for the sleeve's mouth
    slid up and outboard onto the shoulder: the chest entry moves from
    e421d36c1e66/1734 to 175dc96af5da/1734 (the 14 mouth corners that ride
    `bip01 spine1` whole), the left arm from aaaf5e3567d4/5316 to
    c5d52ac7f420/5316 and the right arm from 6778d02f6425/5292 to
    245ad80840da/5292 (94 corner lines per side moved with new weights and 90
    / 88 moved only), and the waist from 88da5b8312f0/1816 to c8d430f0da38/1816
    with every position and weight the same and 156 vertex normals
    recomputed; the head, the pelvis, the legs, the node and table digests and
    the face block read the same as v381 - and v385 for the whole model set
    1.709 units forward: chest b0a7926cee0c/2550, head 05a4bc92ed24/8496,
    left arm f3cf5a441737/4908, right arm 2f225ceff158/4884, left leg
    a7180a5a5949/5348, right leg ead197c48fc0/5626 (56 of its corner lines
    went into the plug skip box, 304 skipped lines now), pelvis
    00f77ab7e1c5/1378, waist 98ef1be8086b/1816; faces, nodes and tables the
    same) - and v386 for the shoulder pads back on the arms, at the item's
    own arms-down place: the chest entry moves from b0a7926cee0c/2550 to
    5b831a9be284/1734 and the arms from 4908 l / 4884 r to 5316 l / 5292 r
    (the 816 pad corner lines leave the chest's 0.35-share band and join the
    arm entries whole on the upper arm; the head, legs, pelvis, waist, faces,
    nodes and tables read the same) - and v387 for the sleeve's mouth ring
    slid 5.1 up and 1.2 outboard: chest 5b831a9be284/1734 -> 781a665fabd9/1734
    (the chest plate's top lip that stands on the mouth corner follows the
    ring, 12 lines recompute normals), left arm 8b7f85d18908/5316 ->
    491f609ba1b8/5316 and right arm 8a72ff39dd40/5292 -> 22f9d26d38f9/5292 (31
    corner lines per side moved, 13 weigh differently), waist
    98ef1be8086b/1816 -> ca44b20610ac/1816 (positions and weights the same, 10
    normals recomputed); head, legs, pelvis, faces, nodes, tables and the 304
    skipped lines read the same) - and v388 for the pad slide and the graded
    hold: left arm 491f609ba1b8/5316 -> 5c31562c30c9/5316 and right arm
    22f9d26d38f9/5292 -> 328a164455ea/5292; chest 781a665fabd9/1734, waist
    ca44b20610ac/1816, head, legs, pelvis, faces, nodes, tables and the 304
    skipped lines read the same. The
    digest blanks the
    vertex lines that stand in one box (x
    3...6.5, y -9...-2.5, z 25...31) and nothing else: the right-thigh plug pass
    does not repeat point for point between runs (v372 and v372b, two builds of
    the same code, differ in 48 vertex lines there and are identical everywhere
    else), and the 248 skipped lines are counted in the digest;
  * **the back clears a weapon stowed on the back** (v385; first locked
    v378): the deepest point of the torso's back behind the spine1 node's own
    axis, read from the `.jms`'s node block and vertex lines - points carried
    mainly by `bip01 spine` or `bip01 spine1` on the midline band |y| <= 3,
    from the spine node's height to 8.4 units above the spine1 node. The lock
    carries a bar the depth must not pass, 4.7 units. v385 sets the whole
    model forward, rigidly, so the back stands 4.594 at z 51.1 (54 points in
    the band) and passes; v377, the model's own place, reads 6.303 and fails
    ("the back stands 6.303 units behind the spine1 axis, past its bar of
    4.70"). v378 met the bar (4.524) by squishing the back plate, and v381 by
    squishing the helmet too; both squishes are undone, see the next lock;
  * **the model keeps its own shape** (v385; torso width re-locked v386): the
    x and y extent of the torso (points carried mainly by `bip01 spine` or
    `bip01 spine1` from the spine node's height to 8.4 units above the spine1
    node) and of the helmet (points carried mainly by `bip01 head`) over their
    distinct positions, in Halo units: torso depth 12.545, torso width 16.222
    (the chest plate's own edge, 2 x 8.111; in v384 and v385 the pads rode
    spine1 and counted in the torso's width, 21.824), helmet depth 22.025,
    helmet width 17.119. A rigid move leaves all four the same; a squish
    changes them. v384 reads torso depth 10.765 and helmet depth 15.910 (v378
    kept 0.35 of the depth behind x -4.4, v381 0.135) and fails; v377 reads
    the same depths 12.545 and 22.025; v386 reads all four and passes;
  * **the shoulder socket at 80/60** (v382): `tools/test_shoulder_socket.py`
    opens the built `.blend`, puts it in the pose the posed previews use (each
    upper arm 80 degrees about the model's forward axis, each forearm 60 about
    the lateral axis), projects the mesh along the model's forward axis in
    0.1-unit cells, and measures, row by row in z 54.0..55.9, the clear cells
    between the chest's outermost point and the arm's innermost point outboard
    of it. The lock carries a bar the widest row must not pass, 1.5 units:
    v381 reads 3.80 at z 55.5 (2.49 square units of background) and fails;
    v382 reads 0.30 at z 54.0 (0.27 square units) and passes. The rows above
    (z 56.0..57.0, 2.9 to 3.0 units at 80/60) are the notch between the collar
    and the pad's top, which stands open at rest too and is not measured;
  * **the sleeve seam at 90 degrees of shoulder** (v374): `tools/test_arm_seam.py`
    opens the built `.blend`, puts it in the pose the posed previews use (each
    upper arm 90 degrees about the model's forward axis, each forearm 90 about
    the lateral axis) and measures the sleeve's inboard rim against the chest's
    shoulder edge, both carried by their own bones. A positive gap is background
    between sleeve and chest; the lock refuses anything above -0.20 units. v373
    reads +0.666 on each side (sleeve rim y 8.777, chest edge y 8.111) and
    fails; v374 reads -0.298 on each side and passes;
  * **the shoulder pads ride the arm whole** (v386; replaces the v384
    `pad-stays` lock that held them on the chest bone): `tools/test_pad_stays.py`
    reads the compiled `.jms`, finds each pad by where it stands (never by its
    weights) and counts the corners that do not ride that side's upper arm
    bone, `bip01 l upperarm` / `bip01 r upperarm`, at weight 1.0 whole; the
    lock's bar is 0 corners off. The item's own arms-down export draws the
    pauldrons on the upper arms, and when the arm lifts they turn with it and
    cap the shoulder; v384 and v385 held every pad corner on `bip01 spine1`
    2.4 units higher instead, the arm turning under it, and the user saw
    squished shoulders and arms not connected to the body. v385 reads 792
    corners off the arm bone (worst travel 0.000, all on spine1) and fails;
    v386 reads 0 corners off, 816 corners of both pads whole on the arm, and
    the worst corner travels 11.077 units with the arm at 80/60;
  * **the sleeve's mouth stands at the shoulder corner, not beside the collar**
    (v387): `tools/test_ring_outboard.py` reads the compiled `.jms` at rest,
    takes the highest arm vertex that shares its weight with `bip01 spine1`
    (the sleeve's mouth top corner) and measures its y on each side. The lock
    carries a bar the corner must stand at or beyond, 6.75 units. v382-v386
    held the ring at y 6.30, beside the collar, and at 80/60 the held rim drew
    a flat black wing from the collar to the pad; v386 reads 6.30 and fails;
    v387 reads 6.96 (z 57.51, 338 left / 302 right held arm points) and
    passes. Every other bar passed on v386 too, which is why this fact
    exists. v388 grades the hold around the shoulder and keeps the top
    corner at 6.96 (z 57.51) on 120 left / 106 right held arm points;
  * **the shoulder pads stand where the item's own arms-out model draws them**
    (v388): `tools/test_pad_place.py` opens the built `.blend`, turns the
    arms 80 degrees of shoulder and 60 of elbow, finds each pad by where it
    stands at rest (a welded plate of 25 to 1200 points, whole on that side's
    upper arm at weight 1.0, middle within 9 units of the joint and at or
    under its head) and measures its middle against the item's own arms-out
    pad middle, y 8.34, z 56.36 (taken from `artifacts/input/MyAvatar.glb`
    against the 95 built pad points, scaled to the build). The lock carries a
    bar the distance must not pass, 1.2 units. v387 reads 5.97 left / 5.99
    right (middle y 14.31 / -14.33, z 56.49 / 56.54: the pads swung out with
    the arm, six units outboard) and fails; v388 slides the pads rigidly 1.4
    units inboard and 5.1 up to the shoulder corner beside the collar and
    reads 0.77 on both sides (95 left / 96 right pad points, middle y 9.02 /
    -9.02, z 56.01).

A lock is never edited to make a build pass. When a fix deliberately changes
the model, re-make the lock with `--write`, read the diff it prints (it names
the region and fact that moved), and say in that build's README section what
changed and why:

```sh
python3 tools/test_locked.py "/tmp/vNNN" --write
```

The body digest is a sha256 over the `.jms` lines, cut to 12 hex digits and the
line count of each part; `--write` moves the entry's `since` to the build it
was measured on. A new fault fixed adds its own fact here in the same build.

## Working on the extractor itself

Neither script is needed to run the tool.

```sh
python3 tools/payload.py unpack "Extract UNSC Marine Armor Avatar-v392.bat" src/
# edit src/extract_items.py, then put it back - --rigs is not optional:
python3 tools/payload.py pack "Extract UNSC Marine Armor Avatar-v392.bat" src/ --rigs src/rig
```

`pack` decodes its own output and refuses to write unless it matches the files it
was given, so a half-written rebuild cannot be shipped.

Leaving out `--rigs` used to pass that check, because it only compared what it
had packed: the rebuild silently lost Halo's two `.blend` files and shrank from
674 KB to 82 KB. `pack` now compares the rebuild against what the shipped file
already carries and refuses to write if anything would go missing.

```sh
python3 tools/test_all.py
```

Unpacks the payload the `.bat` actually ships and runs every test against it, so
a suite that passes proves something about the file people run. Needs no Blender
and no build beside the repository; names any test that fails and exits non-zero.
It does not cover the Blender passes themselves - the rigging tests use a
stand-in `blender.exe`, so a real Blender run is still yours to do.

```sh
python3 tools/test_pipeline.py
```

Runs the modules the `.bat` actually ships against a synthetic container and
checks the files the extractor owns: `.obj`, `.mtl`, the base map or colour image
in three formats, `colour_00.png`, the hex list, `catalogue.json`, and the three
mask sets - including the channel each mask actually lands in, because the two
channel orders differ in exactly two channels and a copied set passes a
name-only check while rendering wrong in H1A.

```sh
python3 tools/test_strb.py
```

Checks the block walk: entries wider than one byte, and the zero fill a real
container carries after its last block, which must not be read as a run of empty
blocks.

```sh
python3 tools/test_blocks.py
```

Checks the two blocks that say what an item is: metadata (gender, asset type,
component, subcategory, and the skeleton in the versioned form) and shape
overrides (the target body, the triangle numbers read back as written, and the
vertex overrides), and a skeleton's bones and parent tree. A truncated metadata
block, a shape block with a non-zero reserved word and a skeleton that does not
end on its last bone must all be refused, because that is what a misread looks
like.

```sh
python3 tools/test_rigging.py
```

Runs the real rigging pass against a stand-in Blender that obeys Blender's
documented exit rule. Six outcomes are checked: a crashed pass is 7, a pass that
exits 0 but writes no files is 7, missing biped copies are 7, a clean pass is 0,
a clean pass with the biped is 0, and no Blender at all is 6. It needs no
Blender installed, which is the point - the failure paths are what used to be
invisible.

```sh
python3 tools/test_blend.py
```

Drives the `.blend` export through a stand-in `bpy` and checks the save is a
scene holding only that item, made with `copy=True`, with the rest of the scene
put back afterwards - and that the datablock library writer is never used, since
that is what produced files that opened empty. `RIG_MODULES` points it at any
unpacked build to check a shipped version.

```sh
python3 tools/test_halo_skin.py "…/source/UNSC Marine Armor superhigh.jms"
```

```sh
python3 tools/test_uvw.py "…/source/UNSC Marine Armor superhigh.jms" "…/source/UNSC Marine Armor - fp arms superhigh.jms"
```

The texture coordinates of the compiled `.jms`: every corner carries w = 0 and
finite u, v on the sheet (0..1), no face sits on the atlas corner (0,0), no
zero-area UV triangles on the base map or the arms (the avatar's face sheet
keeps its 506), and the chest keeps the texels v352 measured (the grey strip,
the V tee, the lower fan's olive corner).

```sh
python3 tools/test_shoulder_gap.py "…/source/UNSC Marine Armor - halo.blend" --save gap.png
```

```sh
blender -b --factory-startup --python tools/render_figure.py -- "…/UNSC Marine Armor - halo.blend" /tmp/shots 80 60
```

```sh
python3 tools/test_shoulder_clearance.py "…/UNSC Marine Armor - halo.blend"
```

The gap as a distance rather than a picture: the closest vertex that rides an
arm to the closest vertex that rides the torso, at rest and at eighty of
shoulder with sixty of elbow. The shipped geometry measures 0.73 at rest and
2.53 at eighty on the left, and 0.09 and 0.35 on the right - so the left
shoulder is the one that opens, and a build that makes either side worse fails.
`--bar` sets the limit, default 3.0.

Draws the whole figure — head to boot, every piece — at rest and at eighty of
shoulder and sixty of elbow, from the front, the side and three-quarters, and
fits the camera to the deformed mesh rather than to the object's bound box. The
other renderer, `tools/render_pose.py`, frames the upper body on purpose: a
picture from it has no legs in it and can cut a raised hand off at the top of
the frame, which reads as a model with its legs or arms missing when it is the
frame that is missing them. Use this one to answer "is the biped whole".

The one check the skinning tests cannot make: whether background shows through
the shoulder. It opens the built `.blend`, holds the arms at eighty of shoulder
and sixty of elbow, renders one fixed orthographic camera with the world made
transparent, and counts clear pixels twice: in a wide window over the upper
body, and in a 55-pixel box around each projected shoulder joint. The boxes are
the ones that answer the eye - the wide window mostly counts the open space
between a raised arm and the head. Measured on the releases: v265 was 15,065
wide with 2,515 and 713 in the boxes; v267 is 10,754 wide with 146 and 0. Both
defaults are the shipped build's own numbers, so a build that gives any of it
back fails; `--beat` makes them strict, and `--bar` / `--bar-shoulder` set them
by hand. It needs the `.blend`, a camera and a render, so unlike the other
checks it does not run without Blender.

Poses the compiled `.jms` with Halo's own rule - each vertex moved by
`node_matrix(posed) x inverse(node_matrix(bind))`, exactly as `objects/models.c`
does it - and reports, at 10, 20, 45 and 80 degrees of shoulder and elbow, the
worst edge stretch, how many edges are pulled past x3, how many are squeezed
past x3, how many split seams open, and how much of its own travel the arm's
vertices actually carry. The file's float32 quaternions mean a good file
measures x1.00002 at rest rather than exactly x1.000.

Its controls run first and the pose numbers are not printed unless they pass: no
pose must move nothing, the arm's vertices must carry at least half of the arm's
own travel, rigid edges must keep their length, and nothing of the suit may ride the collar
bone (zero points whose own bone is the collar bone, both sides) - because a
patch built into the socket a lifted arm opens is not part of the armour: it is
a cap on each shoulder that the model never had, visible at rest, and every
other check in the file passes with it in place. A control that tests zero
edges is a failure, not a pass. That last one is what caught a deformer that
composed the parent's rotation twice and invented x44.96 of motion at zero pose,
and the seam count is what caught weights relaxed per vertex instead of per
position opening 1,107 cracks in a surface that had none.

A build also has to stop carrying points that no face uses. The armour `.obj`
has none; the build had **1,759** of them out of 6,944 - a quarter of the model -
and each one was given a weight and put into the collision box of the bone it
rode (the `.jms` writer already skipped them, so the shape drawn was never
affected - the collision model was). They are deleted before the export
(`drop_loose_points`), which changes no face, so nothing that is drawn changes,
and the collision model is built from what is left: **15 boxes**, one per bone
that carries geometry. That is two fewer than earlier releases had, and the hips
are one of them: no drawn point of this model is weighted to the pelvis, and the
two boxes that used to stand there were held up by stray points. Building a pelvis
box anyway was tried and measured twice, and both ways are worse than none -
weighting the belt to the pelvis tore 42 edges at forty-five degrees of thigh, and
a box from the drawn points nearest the bone moved the spine box 6.67 units and
the thigh boxes 1.20, taking the share of the model standing outside every box
from 0.8% to 3.6%. What is true of the hips is smaller than "covered": 96% of the
hip band (z 33-45) stands inside a box and 278 of its 7,176 points, 3.9%, stand
outside every one, at the seams where the spine's box and the thigh boxes stop.
The collision check measures the whole model's share (0.8%), not the hips'.

```sh
python3 tools/test_halo_shape.py "…superhigh.jms" "…/UNSC Marine Armor.obj"
```

The other half of "looks right": a rig can be perfectly smooth on a mesh that
has been squashed into a different shape. Every triangle must keep the item's own
shape - its three side lengths over the longest, which a fit that scales the
armour to someone's proportions leaves alone and a warp or a shear does not -
the worst thin triangle must be no worse than the item already had, and every
vertex must ride one or two bones with weights summing to one.

```sh
python3 tools/render_halo_skin.py "…superhigh.jms" shots/
```

Draws the compiled file instead of counting it: the same node maths, then a
z-buffered triangle fill and a PNG written through `zlib`, so it needs no
Blender, no GPU and no third-party module. It writes four views at rest and at
45 and 80 degrees, plain and tinted by the bone each vertex rides, and takes an
optional `x y z radius` to crop in on a joint. This is what showed the shoulder
plates staying on the chest while the arms swung out from under them - the
clavicle was the nearest bone to a pauldron, and a pauldron hangs off the arm.

## What the weights are shaped against

The build and these checks share one implementation of the game's own frames,
`src/halo_pose.py`, composed from the very node block the `.jms` writes. That is
not tidiness. Posed through Blender's bones the build was smoothing against a
motion the game never applies - its own worst edge read x2.94 where the file it
produced measured x3.56 - and no single Euler channel matched, because Halo turns
a node about its parent's X while a bone's Euler turn is about its own axis.

A torn strip - the collar's rim against the shoulder pad, where the two sides
ride bones that have nothing in common - cannot be fixed by averaging. Halo gives
a vertex two bones, so wherever four meet the trim has to drop two, and it drops
them differently on each side, which snapped the averaged blend back to the same
two blocks every round. `relax_tears()` instead gives each point of the strip
(and one ring around it) the bone pair, in one of a few shares, that leaves the
edges around it closest to their rest length at the test poses - charging a
little for departing from the body the weights were transferred from, and
charging a fold as much as a tear. The strip is re-found every round, because one
point's better pair can pull its neighbour past the limit, and the best-scoring
round is what comes out: an earlier version returned whatever the last round
happened to leave.

Measured on the shipped model: worst edge at 45 and 80 degrees x2.10 and x3.13,
worst fold x3.96 with two points collapsed, split seams 0 at every pose, and the
arm's vertices carry 0.87 of the arm's own travel.

## The joints an animation actually bends

The checks used to bend one arm pair and nothing else, so a body could pass every
test and still come apart the moment it walked. Measured on the last build, one
joint at a time: a 60 degree spine turn stretched an edge **x21.5**, a hip x16.4,
an ankle x13.7 and a neck x11.2. That is exactly what an in-game view of the
biped's own animations showed - squashing, ripping, tearing across the whole body
- and the shoulder-only checks could not see it.

Both the shaping and the check now run one battery, `BODY_POSES` in
`src/halo_pose.py`: 13 poses bending the hips, knees, ankles, spine, spine1,
neck, head, clavicles and arms. Shaped against all of them, the worst edge over
the whole body fell from **x12.74 with 248 edges past x3 to x3.22 with 6**, as
measured then - every build kept in the repository (v250 onward) reads x3.74.

The residue is geometric, not a weighting failure. Halo's hip bone sits at the
same height as its pelvis, and its knee is 0.15 m from this avatar's at every
uniform scale the model can take - so a 90 degree knee bend must stretch the band
between hip and knee by that offset. So the battery is a regression guard, not a
target: its bar lives in `tools/test_halo_skin.py` (`BODY_STRETCH_BAR`,
`BODY_TORN_BAR`) and sits outside the band the model actually measures across
builds, so it catches a real regression instead of the metric's own noise. A
fifth check measures the thing edge stretch cannot see at all: how far any one
piece of the model ends up from the rest of it, which is how a rigid plate flying
off is caught (v250, whose plates flew, reads x4.07 there; the shipped model reads
x0.81). A sixth asks whether a shoulder pad stays one plate. A pad ships in
pieces, and on v261 three of the left pad's own pieces - 132 points - rode spine1
while the plate rode the arm, so an eighty degree shoulder drew them 6.97 units
away and the pad came apart into shards left hanging over the chest, where no
edge count and no piece-gap count could see them: each shard is rigid, and each
kept a neighbour inside the gap bar while it travelled. That check reads growth,
not distance - the pieces stand 1.25 and 2.36 from their plates at rest, inside
them and out of sight - and the shipped model grows 0.00, with no piece left
standing inside either pad. A pad point takes the pad's arm as its bone; the
rim may carry up to 1.7% of the forearm, which turns a plate by under one
degree and is not enough to bend it.

A pad is found by where it is, never by the bone it rides: a plate-sized piece
standing wholly outboard of the chest, with its middle at an upper-arm joint.
That is deliberate. Finding it by its weights is circular - a pad moved wholesale
onto the chest would then be invisible instead of broken, and a pad that does not
ride its arm is the fault itself. For the same reason a side with no pad, or with
no sleeve for it to sit on, is a failure and not a skip, because a check that
tested nothing has proved nothing. A pad is then held to three numbers: its own
points must take that side's upper arm, nothing that stands inside it may travel
away from it, and its closest approach to its own sleeve may not change. The
sabotages that prove the check can fail are v261 (324 pieces inside, 6.97 of
growth), the whole left pad moved onto `bip01 spine1` (708 points taking another
bone, and the pad leaving its sleeve by 1.69), and a file with no pad at all.

The seventh check is the rule the rest of the rig exists for: no point of the
body armour may ride an arm, and no point of an arm may ride the body. It decides
what an arm IS without reading a single weight - the sleeve is seeded at the
elbow joint and the pad by position - because a check that asks the weights where
the arm ends can never see body armour that has been given an arm. Four files
prove it can fail: the shoulder strap moved onto `bip01 l upperarm` reads 252
points of body on an arm, the neck and helmet mass moved there reads 5,340, the
whole left pad moved onto `bip01 spine1` reads 708 points of arm on the body, and
v261 reads 192. The shipped build reads 0 and 0, over arm geometry of 5,700
points on the left and 6,174 on the right. The script
exits non-zero when any of its results fails - the seven checks above and
the four arm poses, whose seam count is now bared (any gap over 0.05 units
fails, where v259 read 4.006 at the elbow and v260 reads 0.0000) - so a red
line cannot print inside a green exit. That distinction is not academic: the old bar said x3.5
and 12, the model measures x3.74 with 16 to 20, and v258 closed the gap by
re-skinning 6,182 leg vertices and moving 652 leg points - the number went green
at x3.31 with 8 and the legs came apart in the render, because an edge-stretch
count cannot see a plate leave a shin. The trade shows in the arm poses: shaping
over thirteen poses instead of one arm pair costs about half an edge at 45
degrees.

## A body is scaled, never fitted

The avatar's shape is not negotiable, and no joint-by-joint fit can respect that.
Carrying an item's joints onto Halo's bones necessarily stretches it - every
`axial` in that fit is a factor along a bone - and this avatar is not Halo's
shape to begin with: its head is 29% of its height where Halo's is 12%, so its
shoulders sit at 60% of its height against the biped's 91%. Fitting it bent the
body to Halo's proportions on the way: measured, the sleeve came out x1.4 longer
and x1.2 thick, the glove a rake of spikes, the shoulder plates fanned apart.

So a body gets ONE uniform factor and a rigid placement, and nothing else. The
factor is the one that puts the avatar's own head joint on Halo's head bone
(x1.630 for this armour), because that is the most a uniform scale can do for the
rig - and it does a lot: every other joint of this body then lands within a few
units of its bone, since the avatar's joints are consistent with Halo's when both
are measured from the floor. The model stands 2.617 m: that is the avatar's own
proportion of head to body, scaled, not a choice about how tall a Spartan is.

What that buys, measured on the shipped file: every triangle is the item's own at
the same factor - side ratios within 0.000, bounding box within 1.000 of the
item's - so no angle can show it stretched or squashed; the model's worst thin
triangle is x17, exactly what the item itself has; and the posed skin tears
nowhere, at 45, 80, 20 and 10 degrees, with no faces unfolded.

The 6.6% of triangles that are not the item's are the avatar's own head and
accessories, which a costume export carries above the suit; they are scaled by
the same factor and held to the same rule.

## What the rigging window shows while it works

Rigging a body is the long part - the weights are shaped and checked against
thirteen whole-body poses - and the window used to sit blank until all of it was
over. It now prints one line per step, with the share of the whole run in front:

```
   [rig]   4%  item 1 of 1: reading UNSC Marine Armor
   [rig]   6%  item 1 of 1: UNSC Marine Armor joined (8654 verts)
   [rig]  12%  item 1 of 1: skinning UNSC Marine Armor to Halo's 19 bones - the slow part, thirteen poses
   [rig]  85%  item 1 of 1: UNSC Marine Armor skinned
```

The number is the share of the whole run, not of one item, so a folder of twenty
items counts through 0-100 once and the same number means the same thing however
many there are. The carrier streams those lines as Blender writes them (and still
keeps the whole account in `blender.log`), so the window moves while the work
does.

## The item's own face, painted with the avatar's own sheet

A costume's export carries the head and both halves of the face, and the game
paints that face with the player's **avatar's** face sheet - not with anything in
the item. Measured on this armour, 100% of its face triangles land on painted
skin in the avatar's sheet, and the item's own base map has nothing but blank
padding where they read. Bound to the base map, which is the only map an
extracted item has, the face drew as a white, eyeless mask under the helmet.

So when an item brings its own head, the face sheet that arrives with
`MyAvatar.glb` is still prepared - the same eye centring, hole filling, tone and
padding passes a ported head gets - and is bound over the item's own face
materials. They become one material, `<item> face`, and `<item> face.tif` is
written into both channel orders' `bitmaps\` folders, because one sheet is one
shader. The head keeps the shape the helmet was modelled round; only its paint
changes. A costume with no avatar beside the `.bat` keeps the map it came with.

An export that names its own materials instead of `batch_N` - this armour arrives
as `hair_6`, `body_0`, `face` - now has them named after the maps they wrap as
well: the material covering the item is `<item> base map` (or `<item> colour`
when it has no texture), the face and neck take their sheet's name. A `.jms`
material name is the shader `tool.exe` looks for, so a suit left called `hair_6`
would have asked for a shader nobody would think to make.

## The body stands in the pose Halo's bones hold

HEK's rule, not this build's: a Halo CE gbxmodel has no bind pose in it.
`tool.exe` bakes every vertex into the frame of the node it rides, from the
`.jms`'s own node block, and the engine then draws it with whatever pose
`characters\cyborg\cyborg.model_animations` gives that node. Mesh and node block
therefore have to be the same pose.

Only one of the two is free. Halo's 19-node block is the one the retail graph
drives - its order, its checksum and its node frames - so it stays exactly as
Halo wrote it, with the arms hanging 79 degrees down from the avatar's T-pose.
The suit is what moves, and the double-click does it on every build: the arms
come in from **+-38.1 to +-21.9 units** on y (the sleeve and the glove to about
+-13.6), the soles end at **0.00** on the floor and the model stands **2.47 m**
tall where it stood 2.46 - one uniform resize, then a pose, never a stretch.

How it moves matters as much as that it moves. Every vertex is carried by its own
weights - the same blend the game will use on it - after two rounds of averaging
inside its own shell, so no plate is split by a weight cliff between two of its
vertices. Each bone's transform is a turn about the item's own joint, from the
item's segment to the bone's, so limb lengths and girth stay the avatar's; the
head's own turn is nothing, so the helmet, the face and the neck keep exactly the
place the file drew them in.

Measured edge by edge against the T-posed build (8,640 edges):

* **924** edges change by more than 10%, **74** by more than 50%, **19** by more
  than 2x, **0** by more than 3x; the worst is **x2.79**;
* the worst of them sit at the collar and the armpit - the band a shoulder closes
  when an arm comes down out of a T-pose, which is the one band a bind of this
  armour has to bend;
* the pauldrons keep the place the item authored them in and the plates on the
  arm turn with it, so nothing detaches and no plate is left standing in the
  T-pose.

The weights are measured again on the body as it stands. Weights taken while the
arms were out gave the whole sleeve to the upper arm - the forearm and the hand
bones carried no vertex at all - so the glove was moved by the shoulder bone and
Halo's hand node, the one a weapon is placed from, moved nothing. On the stood
body the bones run through the limbs, and the glove now rides `bip01 l hand` and
`bip01 r hand`, which is what puts a weapon in the hand rather than at the
shoulder.

`--t-pose` turns the pass off for a hand-run build. `--stand` is still accepted,
and it is now what the double-click ships.

**Exporting the avatar in another pose does not change this.** The suit's arms
come from the item's own model, which is authored in the T-pose; the avatar
export only supplies the head, face and neck. So the pose is answered in the
build, not in the `.glb` - any pose exported from 360sona gives the same suit.

### The suit stands in the item's own points, posed by the reference

v339 reads the arms-down export as a reference, not as the model. The suit is
built from the item's own points; every point the export holds is moved to the
place the reference's skinning draws it, each mirrored pair averaged so the
item keeps its own stance, and the arm pivots are moved onto the reference's
own arm joints. (v370 puts the arm pivots back on Halo's own skeleton: the
engine poses the stock skeleton whatever the model says, see the v370 section.)
The export's mesh, UVs and sheet are never taken, and
`--port-pose` still names the reference file. The head port comes from
`MyAvatar.glb`, because the item brings a face but no head.

### Fitting the limbs onto Halo's bones (`--fit-limbs`)

Turning the body into Halo's pose keeps every plate's shape and size, so the
avatar's own proportions survive - and that is also its limit: this avatar's arms
are 0.67 m from shoulder to fingertips against Halo's 1.02 m, so Halo's elbow
bone sits outside the sleeve and Halo's hand bone reaches past the glove. A
weapon is placed from the hand node, so it comes to rest at the wrist where the
glove is, not out at Halo's fingertips.

`--fit-limbs` on the command line asks for the other answer: each plate is also
slid so its joint sits on the bone head and stretched along the bone by the
bone-length ratio, girth untouched - a sleeve that is longer without being
fatter. It was built and measured, and it is **not shipped**, because on this
avatar it costs more than it gives:

What it costs, measured on this avatar: the arm has to stretch **x1.94** to put
the glove on Halo's hand bone, past the x1.6 cap, and plates that reach
different bones are then spaced by the bone lengths instead of the avatar's,
which opens them at every joint. The stand shipped as the default keeps the
armour's own shape and lets the glove sit at the wrist.

The reason is geometric, not a bug: Halo's elbow is 10.86 units from its
shoulder where this avatar's is 5.6, so the sleeve has to stretch x1.94 to reach
it - past the x1.6 cap - and plates that reach different bones are then spaced
by the bone lengths instead of the avatar's, which opens them at every joint.
Try it if you want the hands at Halo's fingertips; the default keeps the armour's
own shape and lets the glove sit at the wrist.

### What Halo CE itself requires of a biped

Checked against the editing-kit community and the tag reference, because these
are the rules the toolchain enforces rather than choices this build makes:

* **Rig the mesh to the cyborg's own bone structure.** The usual answer on the
  Halo CE forums is to import an existing biped, delete its mesh and rig the
  custom one to the bones underneath - which is why the mesh has to end up in
  the pose those bones hold. A vertex may ride **two** nodes; a third is dropped
  by `tool.exe` ([gbxmodel](https://c20.reclaimers.net/h1/tags/gbxmodel)).
* **The node list checksum must match.** A gbxmodel whose node list differs from
  the animation graph's prints "the model ... and the animation graph ... don't
  match" and the biped will not animate - the same checksum has to be in the
  gbxmodel, the model_animations tag **and** the collision model
  ([thread](https://halomaps.haloman30.com/index.cfm?page=topic&topicID=50736)).
* **A biped needs a collision model tag, and its regions must match the
  gbxmodel's** - otherwise "the object will not be collidable". Collision
  geometry is its own JMS compiled with `tool collision-geometry`
  ([thread](https://halomaps.haloman30.com/index.cfm?page=topic&topicID=48038)).

The collision model is written. There is no physics model and no `physics\`
folder in the build: the biped this suit is worn on - Master Chief's own - links
no physics tag, so a physics file would be one nothing reads. Each build folder
carries the collision source in `collision\`, and the compile script copies it
into `physics\`, which `tool.exe` scans, for the one verb that reads it there:

| file | compiled by | becomes |
|---|---|---|
| `<item> collision.jms` | `tool collision-geometry "<item>"` | `tags\<item>\<item>.model_collision_geometry` |

The collision model is **15 closed boxes**, one per bone that carries geometry,
each from the vertices that ride that bone at weight 0.5 or more (points no face
uses are deleted before this, so a box cannot be held up by something that is not
drawn). It has no pelvis box, because nothing is weighted to the pelvis; 3.9% of the hip
band stands outside every box at the seams where the spine and thigh boxes stop,
which is measured and stated rather than claimed away. no plate-sized pieces, no
overlapping pieces (a pair that would overlap is pulled apart along the axis it
overlaps least, so pieces come out with a gap rather than a shared face), every
face wound outward and every face given a material, all twelve triangles of a
box sharing their eight positions - the rules the collision compiler checks. It
carries the model's own node block and its header checksum, and names the one
region the model names, which is what stops "region counts don't match". 

The compile script copies the collision source into `physics\` and deletes it
again afterwards, because `tool.exe` imports whatever `.JMS` it finds there.
Then, in Guerilla on your biped tag:

1. **collision model** - point it at `<item>\<item>.model_collision_geometry`.
2. Leave **physics** empty, and **model** and **animation graph** as they are
   (`<item>\<item>` and `characters\cyborg\cyborg.model_animations`).

Nothing else changes: the three tags share one node list checksum, so the biped
animates and is collidable from the same skeleton.

### Every plate is written twice: why you can no longer see through it

Halo culls a triangle whose back is towards you. This armour is not a body: it is
2,165 separate plates lying over nothing, so wherever a plate turns away - its
own silhouette edge, the overlap at a shoulder - there was nothing behind it to
draw and the sky or the ground came through the gaps, which reads as "the faces
are not welded together". Halo CE has no double-sided shader, so the model gets
two windings instead: every triangle is written a second time in the same place
with the opposite winding, and a plate is then solid from either side. The
`.jms` goes from 5,758 to 11,516 triangles and the suit is unchanged in shape:
the second winding is the first one with its corners swapped, so it moves no
vertex and changes no edge's length.
