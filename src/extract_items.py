#!/usr/bin/env python3
"""Extract retail Xbox 360 avatar items into a catalogue and per-item files.

Carried inside Extract-AvatarItem-v26.bat together with the two reader modules
it needs, which are written beside this script on first run. Written in plain
ASCII on purpose: the batch file copies these bytes verbatim.

You do not tell it where the items are. It reads one folder - the one the batch
file passes as --root, which is the folder the .bat sits in - and nothing else.
No Downloads, no Desktop, no Documents. Put the items beside the .bat and run it.

A "source" is a folder holding closet_index.tsv (the retail layout: index,
<guid>.bin, icons/) or one holding .bin / .asset item files. A single item file
also works as an explicit argument. Pass --root to search somewhere else, or a
path to skip discovery entirely.

An item asset is a `STRB` container. Block 3 is the model, and in retail assets
that block is LZX-framed inside the container, where the editor's own asset
pack stores its blocks plain. So the model is:

    blocks = strb_blocks(data)
    payload = block 3
    batches = read_model(decompress(payload))

which yields, per batch: vertices, u16 triangle indices, UV sets, material
records, per-vertex joints and weights, shader ids, and the item's bounds.

Usage:
    python extract_items.py                  # find everything, extract it
    python extract_items.py <folder-or-file> # that one source
    python extract_items.py --root D:\\dump --root D:\\more

Options:
    --out DIR        where to write (default: extracted)
    --obj            also write each parsed model as <out>/<id>.obj
    --only ID|NAME   extract only matching ids or names (repeatable)
    --limit N        stop after N items
    --no-icons       do not copy icons
    --root DIR       search this folder instead of the default list (repeatable)
    --mesh-dir DIR   where the reader modules go (default: beside this script)

Writes:
    <out>/catalogue.json     one record per item: name, masks, blocks, geometry
    <out>/<id>.png           copied from icons/<id>.png or a loose icon.png
    <out>/<id>.obj           with --obj

Exit status: 0 something parsed, 3 sources found but nothing parsed, 4 nothing
found. Requires Python 3.8+. No third-party packages.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import zlib

INDEX = "closet_index.tsv"
ITEM_EXTENSIONS = (".bin", ".asset")
# A container is either a bare STRB block or an Xbox package; wxPirs names
# packages by GUID with no extension at all, so the name cannot be trusted.
CONTAINER_MAGIC = (b"STRB", b"CON ", b"LIVE", b"PIRS")
SKIP_DIRS = {"node_modules", "__pycache__", ".git", "vendor", "extracted",
             "$RECYCLE.BIN", "System Volume Information"}
MAX_DEPTH = 3

def load_mesh(explicit_dir=None):
    """Import avatar_mesh.py, written out of this file beside the script."""
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = []
    if explicit_dir:
        candidates.append(explicit_dir)
    candidates += [os.path.join(here, "vendor"), here]
    for path in candidates:
        path = os.path.abspath(path)
        if os.path.exists(os.path.join(path, "avatar_mesh.py")):
            sys.path.insert(0, path)
            try:
                import avatar_mesh
                return avatar_mesh
            except ImportError as exc:
                sys.path.pop(0)
                raise SystemExit("avatar_mesh.py in %s could not be imported: %s"
                                 % (path, exc))
    raise SystemExit(
        "avatar_mesh.py not found beside this script. Run the .bat again from a "
        "simple path such as C:\\Tools, or pass --mesh-dir.")


# ---------------------------------------------------------------- discovery

def default_roots():
    """Where it runs from, and nothing else. The .bat passes --root explicitly."""
    roots = [os.getcwd()]
    # keep the originals (with ~ expanded) but drop duplicates and repeats of
    # a parent already listed, so the report does not print the same tree twice
    seen = []
    for root in roots:
        root = os.path.abspath(root)
        if not os.path.isdir(root):
            continue
        if any(root == other or root.startswith(other + os.sep) for other in seen):
            continue
        seen.append(root)
    return seen


def is_container(path):
    """True for a .bin, or any file whose first four bytes are a container."""
    if os.path.splitext(path)[1].lower() in ITEM_EXTENSIONS:
        return True
    try:
        with open(path, "rb") as handle:
            return handle.read(4) in CONTAINER_MAGIC
    except OSError:
        return False


def is_source(folder, files):
    if INDEX in files:
        return True
    return any(is_container(os.path.join(folder, name)) for name in files)


def find_sources(roots):
    """Every folder under the roots that holds items. Bounded and skippable."""
    found = []
    for root in roots:
        if not os.path.isdir(root):
            continue
        base_depth = os.path.abspath(root).rstrip(os.sep).count(os.sep)
        for current, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs
                             if not d.startswith(".") and d not in SKIP_DIRS)
            depth = current.rstrip(os.sep).count(os.sep) - base_depth
            if depth >= MAX_DEPTH:
                dirs[:] = []
            if is_source(current, files):
                found.append(current)
                dirs[:] = []
    unique = []
    for path in found:
        if path not in unique:
            unique.append(path)
    return unique


# ------------------------------------------------------------------- the index

def read_index(folder):
    """id -> (categories, bodies, name) from closet_index.tsv.

    Four tab-separated columns: the item GUID, the category bitmask, the body
    mask, the name. Column two restates the GUID's first four bytes, which is
    where the LIVE service kept the categories; column three is
    `avatarBodyType`, where 3 means male+female and 1/2 mean one body each.
    """
    path = os.path.join(folder, INDEX)
    entries = {}
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 4:
                continue
            item, cats, bodies, name = parts[0], parts[1], parts[2], parts[3]
            try:
                categories = int(cats, 16)
                body_mask = int(bodies, 10)
            except ValueError:
                continue
            entries[item] = (categories, body_mask, name)
    return entries


def guid_categories(item_id):
    """The category bitmask lives in the GUID's first four bytes."""
    match = re.match(r"^([0-9a-fA-F]{8})-", item_id)
    return int(match.group(1), 16) if match else None


def asset_rank(name):
    """Order for loose item files: the newer revision of the same item first.

    A folder holding both copies of one item is normal - asset.bin and
    asset_v2.bin are the same item in two formats. Plain sorting puts
    "asset.bin" first ('.' sorts before '_'), which reads the older revision and
    then discards the newer one as a duplicate, so the rank is explicit.
    """
    low = name.lower()
    if low == "asset_v2.bin":
        return 0
    if low == "asset.bin":
        return 1
    return 2


# A container is delivered as a folder named after it, holding one of these.
# The file name is the format, not the item, so it cannot name the output.
GENERIC_ASSET_NAMES = {"asset", "asset_v2", "avatarasset", "avatar_item",
                       "avataritem", "content", "package"}


def looks_like_container_name(name):
    """A GUID in any of the spellings a dump or a package uses."""
    bare = name.replace("-", "").replace("_", "").strip()
    return len(bare) == 32 and all(char in "0123456789abcdefABCDEF" for char in bare)


def fallback_names():
    """extracted1, extracted2, ... for items nothing else names."""
    number = 0
    while True:
        number += 1
        yield "extracted%d" % number


UNNAMED = "extracted"


def unnamed_name(used):
    """The name of an item no title names: "extracted", then "extracted 2", ...

    A container's GUID is not a name, so an item it titles nothing is called
    extracted rather than 00000FFC3972.... The number only appears when a run
    holds more than one such item, so two never share a name; a loose bin keeps
    its own extracted1, extracted2 numbering, which is why the first one here
    has no number at all.
    """
    if UNNAMED not in used:
        return UNNAMED
    number = 1
    while True:
        number += 1
        name = "%s %d" % (UNNAMED, number)
        if name.lower() not in used:
            return name


def item_id_for(path, unnamed=None):
    """What a loose file is called, in the order the evidence arrives.

    A package is named after the container: its own file name is the item's
    GUID, and its Title is read from inside it. Loose bins are named after the
    folder they arrived in when that folder is the container's name. Failing
    both - plain asset.bin or asset_v2.bin in a folder with no item name -
    the file name says what format the bytes are and nothing about the item, so
    it cannot name anything: the item becomes extracted1, extracted2 and so on,
    in the order they are found. Every item in a run keeps a name of its own.
    """
    base = os.path.splitext(os.path.basename(path))[0]
    if base.lower() not in GENERIC_ASSET_NAMES:
        return base
    folder = os.path.basename(os.path.dirname(os.path.abspath(path)))
    if looks_like_container_name(folder):
        return folder
    if unnamed is None:
        return base
    return next(unnamed)


def collect(source, unnamed=None):
    """Everything to extract from one source: (id, categories, bodies, name, path)."""
    entries = []
    if os.path.isfile(source):
        item_id = item_id_for(source, unnamed)
        return [(item_id, guid_categories(item_id), None, "", source)]

    if os.path.exists(os.path.join(source, INDEX)):
        for item_id, (cats, bodies, name) in sorted(read_index(source).items()):
            entries.append((item_id, cats, bodies, name,
                            os.path.join(source, item_id + ".bin")))
        return entries

    names = sorted(os.listdir(source), key=lambda entry: (asset_rank(entry), entry))
    lowered = {name.lower() for name in names}
    if "asset_v2.bin" in lowered and "asset.bin" in lowered:
        # One item in two formats, not two items. The newer revision is the item;
        # the older copy is the same part with less in it. Their models can
        # differ by a few bytes, so comparing model bytes does not identify
        # them - the name does, and it is the same item either way.
        names = [name for name in names if name.lower() != "asset.bin"]
    for name in names:
        if not is_container(os.path.join(source, name)):
            continue
        path = os.path.join(source, name)
        item_id = item_id_for(path, unnamed)
        entries.append((item_id, guid_categories(item_id), None, "", path))
    return entries


def describe_source(source):
    """A one-line account of what a source will give us."""
    if os.path.isfile(source):
        return "1 file, %d bytes" % os.path.getsize(source)
    if os.path.exists(os.path.join(source, INDEX)):
        return "%d items in the index" % len(read_index(source))
    count = sum(1 for name in os.listdir(source)
                if is_container(os.path.join(source, name)))
    return "%d item files" % count


# ------------------------------------------------------------------ the item

# What a .bin or .asset that is not an avatar item says back to the user.
NOT_AVATAR = "Error: this container does not contain Avatar Item Content. Please try another."


# An Xbox 360 package - what an avatar item downloads as - is a STFS file. Its
# Title is in the header, which is where wxPirs reads "Title : ..." from.
STFS_MAGIC = (b"CON ", b"LIVE", b"PIRS")
STFS_DISPLAY_NAME = 0x411   # 12 locales of 0x80 bytes, UTF-16BE: the Title
STFS_TITLE_NAME = 0x1691    # 0x80 bytes, UTF-16BE
STFS_HEADER = STFS_TITLE_NAME + 0x80


def utf16be(raw):
    """A NUL-terminated UTF-16BE field as text."""
    end = 0
    while end + 1 < len(raw) and raw[end:end + 2] != b"\x00\x00":
        end += 2
    return raw[:end].decode("utf-16-be", "replace").strip()


def package_title(path):
    """The Title the package shows in wxPirs, or None if it is not a package."""
    try:
        with open(path, "rb") as handle:
            head = handle.read(STFS_HEADER)
    except OSError:
        return None
    if head[:4] not in STFS_MAGIC:
        return None
    for offset in (STFS_DISPLAY_NAME, STFS_TITLE_NAME):
        if len(head) >= offset + 0x80:
            title = utf16be(head[offset:offset + 0x80])
            if title:
                return title
    return None


def _stfs_listing(data, tables):
    """The package's files, read through its file table. tables = copies of
    each hash table (2 for a writable CON, 1 for LIVE/PIRS)."""
    if len(data) < 0x400:
        return None
    header_size = struct.unpack_from(">I", data, 0x340)[0]
    base = (header_size + 0xFFF) & ~0xFFF
    desc = 0x379
    if desc + 8 > len(data):
        return None
    count = struct.unpack_from("<H", data, desc + 3)[0]
    first = int.from_bytes(data[desc + 5:desc + 8], "little")
    if not count or count > 0x100:
        return None

    def offset_of(block):
        # A hash table sits before every 170 data blocks and is not counted in
        # the block numbering, so step over one per table copy.
        return base + (block + (block // 0xAA) * tables) * 0x1000

    listing = bytearray()
    for index in range(count):
        start = offset_of(first + index)
        chunk = data[start:start + 0x1000]
        if len(chunk) < 0x1000:
            return None
        listing += chunk

    files = {}
    for index in range(len(listing) // 0x40):
        entry = listing[index * 0x40:(index + 1) * 0x40]
        flags = entry[0x28]
        name_len = flags & 0x3F
        if not name_len or name_len > 0x28:
            continue
        if flags & 0x80:
            continue                      # a folder
        name = entry[:name_len].decode("ascii", "replace")
        size = struct.unpack_from(">I", entry, 0x34)[0]
        start = int.from_bytes(entry[0x2F:0x32], "little")
        if not size or size > 0x4000000:
            continue
        body = bytearray()
        for step in range((size + 0xFFF) // 0x1000):
            at = offset_of(start + step)
            body += data[at:at + 0x1000]
        files[name] = bytes(body[:size])
    return files or None


def pick_asset(files):
    """The item asset inside a package, whatever the package calls it."""
    lowered = {name.lower(): name for name in files}
    for wanted in ("asset_v2.bin", "asset.bin"):
        if wanted in lowered:
            return files[lowered[wanted]]
    for name in sorted(files):
        if name.lower().endswith((".bin", ".asset")):
            return files[name]
    return None


def stfs_files(data):
    """name -> bytes for an STFS package, or None when nothing reads cleanly."""
    if len(data) < 0x400 or data[:4] not in STFS_MAGIC:
        return None
    fallback = None
    for tables in (1, 2):
        files = _stfs_listing(data, tables)
        if not files:
            continue
        asset = pick_asset(files)
        if asset is not None and asset[:4] in (b"STRB", b"YTGR"):
            return files
        fallback = fallback or files
    return fallback


def strb_extent(data, start):
    """Where the STRB container beginning at start ends, or None.

    The block walk stops at the first header that does not make sense, so the
    bytes after the container - other files, padding - are left out. Without
    the exact end the parser sees those bytes as a broken block.
    """
    head = data[start:start + 30]
    if len(head) < 26 or head[:4] != b"STRB":
        return None
    has_alignment = head[4] != 0
    order = "little" if head[5] else "big"
    id_size, size_size = head[22], head[23]
    if not (1 <= id_size <= 8 and 1 <= size_size <= 8):
        return None
    align_to = head[26] if has_alignment else 1
    if not align_to:
        return None

    def align(value):
        return (value + align_to - 1) & ~(align_to - 1)

    header_size = align(id_size + 2 * size_size)
    if not header_size:
        return None
    offset = start + align(30 if has_alignment else 26)
    end = offset
    while offset + header_size <= len(data):
        chunk = data[offset:offset + header_size]
        ident = int.from_bytes(chunk[:id_size], order)
        count = int.from_bytes(chunk[id_size:id_size + size_size], order)
        entry = int.from_bytes(chunk[id_size + size_size:id_size + 2 * size_size], order)
        total = count * entry
        offset += header_size
        if not ident and not count and not entry:
            break
        if offset + total > len(data):
            break
        offset += align(total)
        end = offset
    return end if end > start + 26 else None


def package_texture(files):
    """A texture kept as its own file in the package, when the asset has none."""
    for name in sorted(files or {}):
        body = files[name]
        if len(body) >= 33 and struct.unpack_from("<H", body, 1)[0] == 0x1A20:
            return body
    return None


def package_png(data):
    """The first PNG inside a package: the item's icon."""
    at = data.find(b"\x89PNG\r\n\x1a\n")
    if at == -1:
        return None
    end = data.find(b"IEND", at)
    if end == -1:
        return None
    return data[at:end + 8]


def stfs_scan(data):
    """Candidate assets taken from the package's own bytes.

    The file table can be missing or its blocks can fail to line up, but the
    asset is a STRB block sitting in the data area either way. Hand back each
    STRB container found; the caller keeps the first that parses.
    """
    at = data.find(b"STRB")
    found = 0
    while at != -1 and found < 64:
        found += 1
        end = strb_extent(data, at)
        if end:
            yield data[at:end]
        at = data.find(b"STRB", at + 4)


def choose_asset(mesh, data, package):
    """The asset to draw from a package: the newest revision it holds.

    A marketplace package holds the same item more than once - asset.bin and
    asset_v2.bin, and sometimes further copies loose in the data area. The newer
    revision is the one carrying the versioned metadata block (id 8); failing
    that, the one with the larger model; failing that, the later, larger copy.

    Every candidate is parsed before it is chosen, so a truncated or corrupt
    copy cannot win on position alone, and the caller gets facts rather than
    guesses about which one it picked.
    """
    candidates = []
    seen = set()

    def add(label, body):
        digest = hashlib.sha1(body).hexdigest()
        if digest in seen:
            return
        seen.add(digest)
        candidates.append((label, body))

    for name in sorted(package or {}):
        body = package[name]
        if body[:4] in (b"STRB", b"YTGR"):
            add(name, body)
    for index, body in enumerate(stfs_scan(data)):
        add("container %d" % index, body)

    best = None
    for label, body in candidates:
        try:
            facts, batches = summarise(mesh, body)
        except Exception:
            continue
        if not facts.get("avatar") or not batches:
            continue
        ids = {block["id"] for block in facts["blocks"]}
        model = max((block["size"] for block in facts["blocks"]
                     if block["id"] == 3), default=0)
        score = (8 in ids, model, len(body), "v2" in label.lower())
        if best is None or score > best[0]:
            best = (score, label, facts, batches)
    if best is None:
        return None
    return best[2], best[3], best[1]


def package_listing(files):
    """What a package holds, for the console when nothing in it parses."""
    if not files:
        return []
    return ["%s (%d bytes)" % (name, len(files[name])) for name in sorted(files)]


def item_title(name, path, item_id):
    """The item's title, and where it came from.

    A closet already carries the title. A loose item does not, so look for the
    package it came out of: first the item itself, then the packages beside it,
    then one folder up. Nothing else is a title. A folder name and a stray file
    beside the item are not what the item is called, and taking them as one
    renamed people's items for a name they could not see the source of.
    """
    if name:
        return name, "closet"
    # The item may itself be a package: its Title is inside it, not beside it.
    try:
        if os.path.isfile(path) and os.path.getsize(path) >= STFS_HEADER:
            with open(path, "rb") as handle:
                if handle.read(4) in STFS_MAGIC:
                    title = package_title(path)
                    if title:
                        return title, "package %s" % os.path.basename(path)
    except OSError:
        pass
    folder = os.path.dirname(os.path.abspath(path))
    folder_name = os.path.basename(folder).lower()
    for depth, parent in ((0, folder), (1, os.path.dirname(folder))):
        try:
            entries = sorted(os.listdir(parent))
        except OSError:
            continue
        for entry in entries:
            candidate = os.path.join(parent, entry)
            try:
                if not os.path.isfile(candidate) or os.path.getsize(candidate) < STFS_HEADER:
                    continue
            except OSError:
                continue
            # Package names are the item's GUID: 00000FFC3972... against the
            # closet's 00000ffc-3972-..., so compare without dashes.
            stem = os.path.splitext(entry)[0].replace("-", "").lower()
            if depth and stem not in (item_id.replace("-", "").lower(),
                                      folder_name.replace("-", "")):
                continue
            title = package_title(candidate)
            if title:
                return title, "package %s" % entry
    return None, None


def safe_folder(title):
    """A Windows-safe folder name made from a title."""
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title or "")
    text = re.sub(r"\s+", " ", text).strip(" .")
    return text[:80].rstrip(" .")


# ------------------------------------------------------------------- layout

# The output is laid out for the person opening it, not for the extractor. A
# Max user wants the model and its textures; a Blender user wants the rigs and
# the same textures; a HEK user wants data\<item>\bitmaps, models and animations,
# build into, in both channel orders. Nobody should have to sort through
# another program's files to find their own.
MAX_DIR = "extracted for max users"
BLENDER_DIR = "extracted for blender users"
HEK_DIR = "extracted for hek users"

# The HEK reads a model's sources from data\<name>\ and its own subfolders:
# bitmaps\ for the .tif files tool.exe compiles, models\ for the .jms, and
# animations\ for animation data. tags\ is where tool.exe writes what it builds,
# at the HEK root - not inside data\ - so nothing here creates a tags folder.
LAYOUT = (MAX_DIR, BLENDER_DIR)
HEK_KINDS = ("bitmaps", "models", "animations")


def mask_orders(name):
    """Which Halo builds a bitmap is for: pc, xbox, or both."""
    low = name.lower()
    if re.search(r" (tint mask|decal map)\.(png|tga|tif)$", low):
        # A texture the item itself binds, so both builds get the .tif.
        return ("pc", "xbox")
    if "multipurpose" in low:
        # One mask, in the order the HEK reads, and both trees are complete
        # folders for tool.exe, so both get it.
        return ("pc", "xbox")
    if "change colour" in low or "base map" in low:
        return ("pc", "xbox")
    # The item's own colour image, and the per-part ones the .mtl names when a
    # model's batches differ ("<stem> colour 99331A.png"). Both are textures
    # the model binds, not the palette card, which has no space in its name.
    if re.search(r" colour( [0-9a-f]{6})?\.(png|tga|tif)$", low):
        return ("pc", "xbox")
    return ()


PLAIN_SUFFIX = ""

# Which team-colour mask the build gets. "item" is the item's own tint mask;
# where the item states none, the mask is worked out from the base map, because
# only the multiplayer version uses team colour and a black mask there is a suit
# that never changes colour. The other values author a mask the item does not
# have, and report.txt says so.
TINT_MODE = "item"
# The detail map: Halo's fine-grain layer, multiplied in where the multipurpose
# map's RED channel (Guerilla's "detail mask", labelled alpha because the Xbox
# kept it there) is white. None means no detail map, "derived" builds one from
# the base map, anything else is a path to a .png.
DETAIL_MODE = None
DETAIL_MASK = None
# The other two channels of the same bitmap: blue is the specular/reflection
# mask (a cube map shines through it) and green is self-illumination. Halo's
# armour has both; an avatar item's slots carry neither as a mask this build
# can read, so they are authored or derived, and report.txt says which.
SHINE_MODE = None
GLOW_MASK = None


def plain_build(stem):
    """The item's folder: one build, the one that takes the team colour.

    There used to be four builds per item - sp, sp-decals, mp, mp-decals - and
    the sp pair was what most players opened first, which meant a suit that never
    changed colour. Only the multiplayer version uses team colour, so there is
    one build now, in data\\<item>\\, with the team-colour mask in its
    multipurpose map and any decal blended into the base map. Extraction and
    rigging both write here, so the name has to match in both.
    """
    return stem + PLAIN_SUFFIX


def hek_folders(stem):
    r"""data\<item>\<kind> for both builds, the tree tool.exe reads."""
    return [HEK_DIR + "/%s/data/%s/%s" % (order, plain_build(stem), kind)
            for order in ("pc", "xbox") for kind in HEK_KINDS]


def stem_for(name, stems):
    """Which item a file belongs to: the longest item name it starts with."""
    best = ""
    for stem in stems:
        if name.startswith(stem) and len(stem) > len(best):
            best = stem
    return best or (stems[0] if stems else os.path.splitext(name)[0])


def organise(out, stems):
    r"""Sort each item's files into max\, blender\ and hek\pc|xbox\data\<item>\.

    Runs once, after every file is written, so the shape is the same whether
    Blender ran or not. A file with one home is moved; a bitmap that two people
    need is copied, so no reader has to go looking inside another program's
    folder. Anything this does not name - the icon, the colour card, the hex
    list, report.txt, catalogue.json - stays in the item's own folder, where it
    describes the item rather than belonging to a program.
    """
    folders = list(LAYOUT)
    for stem in stems:
        folders.extend(hek_folders(stem))
    for folder in folders:
        os.makedirs(os.path.join(out, *folder.split("/")), exist_ok=True)
    for name in sorted(os.listdir(out)):
        source = os.path.join(out, name)
        if not os.path.isfile(source):
            continue
        low = name.lower()
        extension = low.rsplit(".", 1)[-1] if "." in low else ""
        stem = stem_for(name, stems)
        owner = max((each for each in stems if name.startswith(each)),
                    key=len, default="")
        homes = []
        if extension in ("obj", "mtl"):
            homes = [MAX_DIR]
        elif extension in ("blend", "fbx", "glb"):
            homes = [BLENDER_DIR]
        elif extension == "jms":
            homes = [HEK_DIR + "/pc/data/%s/models" % plain_build(stem)]
        elif extension in ("png", "tga", "tif"):
            orders = mask_orders(name)
            if orders:
                if extension in ("png", "tga"):
                    homes = [MAX_DIR, BLENDER_DIR]
                else:
                    # .tif is what tool.exe compiles, so it belongs in the
                    # item's own bitmaps\ folder, not beside the model.
                    homes = [HEK_DIR + "/%s/data/%s/bitmaps"
                             % (order, plain_build(stem)) for order in orders]
            elif owner and not re.match(r"colour_\d+\.(png|tga|tif)$", low):
                # Every other sheet this item's build binds: the avatar's face,
                # its body and its accessories. They are as much a part of what
                # the model draws as its base map - a head with no face texture
                # is a blank head in Max - so they go where the base map goes
                # instead of being left in the item's own folder beside the
                # report, where neither program looks. The swatch cards
                # (colour_00.png) are not textures and stay: they describe the
                # item's palette, not what it is drawn with.
                if extension in ("png", "tga"):
                    homes = [MAX_DIR, BLENDER_DIR]
                else:
                    homes = [HEK_DIR + "/%s/data/%s/bitmaps"
                             % (order, plain_build(stem))
                             for order in ("pc", "xbox")]
        if not homes:
            continue
        for home in homes[:-1]:
            shutil.copyfile(source, os.path.join(out, *home.split("/"), name))
        shutil.move(source, os.path.join(out, *homes[-1].split("/"), name))


def titled_out(out, records):
    """The run's folder: named after the one item's title when there is one.

    One item, one folder called what the item is called - the package's Title,
    or the closet's name. Several items keep the plain output folder, because
    there is no single title to give it.
    """
    if len(records) != 1:
        return out
    folder = safe_folder(records[0].get("title") or "")
    if not folder:
        return out
    target = os.path.join(os.path.dirname(os.path.abspath(out)), folder)
    if os.path.abspath(target) == os.path.abspath(out):
        return out
    try:
        if os.path.isdir(target):
            for name in os.listdir(out):
                shutil.move(os.path.join(out, name), os.path.join(target, name))
            os.rmdir(out)
        else:
            shutil.move(out, target)
    except OSError:
        return out
    return target


def icon_candidates(path, item_id):
    """Where an item's picture may sit, best first.

    A closet keeps them in icons\\<id>.png. Loose folders, which are often an
    extract of one item, keep a single icon.png beside the .bin files.
    """
    folder = os.path.dirname(path)
    return [os.path.join(folder, "icons", item_id + ".png"),
            os.path.join(folder, "icon.png")]


def item_icon(path, item_id, package, data):
    """The item's own picture, wherever it is kept.

    A closet item keeps it as a file beside the .bin, a package keeps it as an
    entry, and a package with no readable file table keeps it as a PNG in its
    bytes. Whichever is found first is the item's icon - and, for an item that
    states no colour, the only colour it has.
    """
    for icon_source in icon_candidates(path, item_id):
        if os.path.exists(icon_source):
            with open(icon_source, "rb") as handle:
                return handle.read()
    for name in sorted(package or {}):
        if name.lower().endswith(".png"):
            return package[name]
    if data[:4] in STFS_MAGIC:
        return package_png(data)
    return None


def model_facts(batches):
    """The geometry summary written into the catalogue."""
    points = [point for batch in batches for point in batch["vertices"]]
    bounds = [
        [round(min(p[axis] for p in points), 4), round(max(p[axis] for p in points), 4)]
        for axis in range(3)
    ]
    return {
        "parses": True,
        "batches": len(batches),
        "vertices": len(points),
        "triangles": sum(len(batch["indices"]) // 3 for batch in batches),
        "uv_sets": max((len(uv) for batch in batches for uv in batch["uvs"]), default=0),
        "textures": max((sum(1 for record in batch.get("materials") or []
                              if record.get("kind") == "texture")
                         for batch in batches), default=0),
        "shader_ids": [batch["shader_id"] for batch in batches],
        # Item space, y up: feet sit at y = 0 and the head tops out near 1.6.
        "bounds": bounds,
    }


def extra_uv_sets(batches):
    """Every UV set past the first, in the vertex order the OBJ writes them.

    An OBJ holds one texture coordinate per corner, so only the set the item
    binds its first texture slot to can go in the file itself. The others are
    carried here instead, one flat list per set, so the Blender file can have
    them as real layers rather than losing them. Items with a single set - most
    of them - carry nothing extra.
    """
    count = max((len(pair) for batch in batches for pair in batch.get("uvs") or []),
                default=0)
    sets = []
    for index in range(1, count):
        pairs = []
        for batch in batches:
            uvs = batch.get("uvs") or []
            for position in range(len(batch.get("vertices") or [])):
                pair = uvs[position] if position < len(uvs) else None
                if pair is not None and index < len(pair):
                    pairs.append([round(pair[index][0], 5), round(pair[index][1], 5)])
                else:
                    pairs.append([0.0, 0.0])
        sets.append(pairs)
    return sets


def bare_model(mesh, data, facts):
    """A model block on its own, with no STRB container wrapped around it.

    Some extracts keep only block 3 - the LZX chain that holds the mesh - as
    asset.bin. It is the same bytes a container carries, so it parses the same
    way once the chain is decompressed.
    """
    try:
        inner = mesh.decompress(data)
        batches = mesh.read_model(inner)
    except mesh.Malformed:
        return None
    if not batches:
        return None
    facts["avatar"] = True
    facts["bare"] = True
    facts["fingerprint"] = hashlib.sha1(inner).hexdigest()
    facts["model"] = model_facts(batches)
    return batches


def wrapped(path):
    """True when the file is a Y TGR/STRB container, judged by its first bytes."""
    try:
        with open(path, "rb") as handle:
            return handle.read(4) in (b"YTGR", b"STRB")
    except OSError:
        return False


def texture_facts(entry):
    """One decoded slot, in the shape the rest of the extractor expects."""
    return {"width": entry["width"], "height": entry["height"],
            "format": entry["format"], "endian": entry.get("endian"),
            "frames": entry.get("frames"), "pixels": len(entry["data"]),
            "slot": entry.get("slot"), "uv_set": entry.get("uv_set"),
            "rgba": entry["rgba"]}


def mask_from_texture(texture, size, channel=0):
    """A mask byte a texel out of one channel of a texture, nearest neighbour.

    An item states the mask in one of two places: a small tint map painted red,
    or a full map whose alpha is the mask - the channel Halo CE reads. Whichever
    it is, the mask is that channel resampled to the size being written.
    """
    width = texture.get("width") or 0
    height = texture.get("height") or 0
    rgba = texture.get("rgba") or b""
    if width <= 0 or height <= 0 or len(rgba) < width * height * 4:
        return None
    out = bytearray(size * size)
    for y in range(size):
        source_row = min(height - 1, y * height // size) * width * 4
        target = y * size
        for x in range(size):
            out[target + x] = rgba[source_row + min(width - 1,
                                                    x * width // size) * 4 + channel]
    return bytes(out)


def mask_channel(texture):
    """Which channel of a texture carries a colour-change mask: 3, 0 or None.

    An item says it one of two ways: a tint map painted red, or a multipurpose
    map whose alpha is the mask - the channel the shader reads. Alpha is tried
    first for that reason, then red. A channel that never changes says nothing,
    and one lit on a handful of texels is a stray mark rather than a mask, so
    both are passed over: a blank slot must not become a mask that tints
    nothing, which looks exactly like a broken texture.
    """
    width = texture.get("width") or 0
    height = texture.get("height") or 0
    rgba = texture.get("rgba") or b""
    count = width * height
    if count <= 0 or len(rgba) < count * 4:
        return None
    for channel in (3, 0):
        values = rgba[channel::4]
        if max(values) - min(values) < 8:
            continue
        if sum(1 for value in values if value >= 128) * 200 < count:
            continue
        return channel
    return None


def mask_reach(batches, texture, channel, uv_set):
    """The share of the item's triangles whose centre lands on the mask at all.

    Which UV set a mask belongs to is a question the bytes answer: one painted
    for a set covers the item in it, and one read in the wrong set falls mostly
    on texels nobody painted. The Marine armour's mask covers 72% of its body in
    set 0 and 11% in set 2, which is how it comes out that the mask is painted
    in the base map's layout whatever the material's field says - zoom in on the
    two images and the mask's shapes trace the base map's panels exactly.
    """
    width = texture.get("width") or 0
    height = texture.get("height") or 0
    rgba = texture.get("rgba") or b""
    if width <= 0 or height <= 0 or len(rgba) < width * height * 4:
        return 0.0
    hits = total = 0
    for batch in batches or []:
        uvs = batch.get("uvs") or []
        indices = batch.get("indices") or []
        if not uvs or not indices:
            continue
        for step in range(0, len(indices) - 2, 3):
            corners = indices[step:step + 3]
            if max(corners) >= len(uvs):
                continue
            total += 1
            if any(uv_set >= len(uvs[i]) for i in corners):
                continue
            u = sum(uvs[i][uv_set][0] for i in corners) / 3.0
            v = sum(uvs[i][uv_set][1] for i in corners) / 3.0
            sx = int((u % 1.0) * width) % width
            sy = int((v % 1.0) * height) % height
            if rgba[(sy * width + sx) * 4 + channel]:
                hits += 1
    return hits / float(total) if total else 0.0


def mask_bytes(mesh, batches, texture, channel, size, base_uv_set, own_uv_set=None):
    """The mask at `size`, in the base map's UV set, which is where it is read.

    The shader samples the multipurpose map in the base map's set. If the mask's
    pixels cover the item there, they are already in that layout and are just
    resampled. If they instead cover it in the set their material names - far
    more of the body lands on painted texels in that set - the mask really is
    painted elsewhere and is carried across the geometry so it still lands where
    the base map shows it.
    """
    if texture is None:
        return None
    if own_uv_set is None:
        own_uv_set = texture.get("uv_set")
    if (own_uv_set is not None and base_uv_set is not None
            and own_uv_set != base_uv_set):
        here = mask_reach(batches, texture, channel, base_uv_set)
        there = mask_reach(batches, texture, channel, own_uv_set)
        if there > here * 1.5:
            return mesh.bake_mask(batches, texture, channel, size,
                                  own_uv_set, base_uv_set)
    return mask_from_texture(texture, size, channel)


def decal_uv_set(batches, texture, base_uv_set):
    """Which UV set the decal's own pixels are painted in.

    The same question as the tint mask's, answered the same way - by where the
    pixels actually cover the item. A material record names the set it means to
    sample, but the Marine armour's decal is painted in the base map's layout:
    read in the set its record names it falls on 9% of the body's triangles,
    against 34% in the base map's own set, and the artwork smears across the
    panels instead of tracing them. Whichever set puts more of the item on
    painted texels is the one the artist used.
    """
    if texture is None:
        return base_uv_set
    own = texture.get("uv_set")
    if own is None or base_uv_set is None or own == base_uv_set:
        return own if own is not None else base_uv_set
    here = mask_reach(batches, texture, 3, base_uv_set)
    there = mask_reach(batches, texture, 3, own)
    return own if there > here else base_uv_set


def decal_layer(mesh, batches, decal, size, base_uv_set):
    """The decal at `size` x `size`, in the base map's UV set, as RGBA.

    Painted in the base map's own layout, it is resampled where it lies; painted
    in another set, it is carried across the geometry the way bake_mask carries a
    mask, so the artwork lands on the parts the base map shows.
    """
    width = decal.get("width") or 0
    height = decal.get("height") or 0
    rgba = decal.get("rgba") or b""
    if width <= 0 or height <= 0 or len(rgba) < width * height * 4:
        return None, 0
    painted = decal_uv_set(batches, decal, base_uv_set)
    if painted is not None and base_uv_set is not None and painted != base_uv_set:
        return mesh.bake_colour(batches, decal, size, painted, base_uv_set)
    out = bytearray(size * size * 4)
    for y in range(size):
        source_row = min(height - 1, y * height // size) * width * 4
        for x in range(size):
            at = source_row + min(width - 1, x * width // size) * 4
            target = (y * size + x) * 4
            out[target:target + 4] = rgba[at:at + 4]
    return bytes(out), sum(1 for value in out[3::4] if value)


def decal_overlay(base_rgba, base_width, base_height, decal_rgba, size):
    """The base map with the decal blended over it, and how much it changed.

    The avatar reads an item's decal as

        colour = base * (1 - alpha) + decal.rgb * alpha

    - the decal's own red, green and blue by its own alpha, over whatever the
    tinted base came to. Both readers of this format that handle the decal do it
    that way: open-avatar-lib's avatar_bake.c (`mix3(out, t[ITEM_DECAL],
    t[ITEM_DECAL][3])`) and All-Stars Avatar's avatar_compose.py
    (`col * (1 - a) + rgb * a`). An item whose decal alpha is zero everywhere
    therefore leaves the base untouched, which is what makes this safe to write
    for every item that has a decal at all.

    Halo CE's shader_model has one colour layer, so a decal can only reach the
    game blended into the base map like this - it cannot be layered at run time.
    """
    out = bytearray(base_rgba[:base_width * base_height * 4])
    changed = 0
    for y in range(base_height):
        source_row = min(size - 1, y * size // base_height) * size * 4
        for x in range(base_width):
            at = (y * base_width + x) * 4
            decal_at = source_row + min(size - 1, x * size // base_width) * 4
            alpha = decal_rgba[decal_at + 3]
            if not alpha:
                continue
            for channel in range(3):
                over = decal_rgba[decal_at + channel]
                under = out[at + channel]
                value = (under * (255 - alpha) + over * alpha + 127) // 255
                if value != under:
                    out[at + channel] = value
            if alpha:
                changed += 1
            out[at + 3] = 255
    return bytes(out), changed


def texture_flat(texture):
    """A texture holding one value in every channel: an unused slot.

    The Marine armour declares a 32x32 tint mask with one texel at 1 and the
    rest at 0 - a blank slot, not a mask - and a slot written out anyway is one
    more black image that looks like a broken build.
    """
    rgba = (texture or {}).get("rgba") or b""
    if not rgba:
        return True
    return all(max(rgba[channel::4]) - min(rgba[channel::4]) < 8
               for channel in (0, 1, 2, 3))


def mask_source(texture):
    """The item's tint mask, when it states one - never its decal.

    A material's parameter id 2 is the tint mask and id 3 is a decal: artwork
    blended over the base map by its own alpha, a tee's logo. No item says a
    decal is tintable, and the Marine armour's decal alpha covers two thirds of
    its canvas as a soft blend - reading that as a colour-change mask painted
    most of the suit in team colour on no evidence at all. A tint slot that is
    blank says the item is untinted, which is a fact about the item: its colours
    come from the player's description at run time, not from its textures.
    """
    if not texture or texture_flat(texture):
        return None
    return texture


def item_tint(facts):
    """The item's tint mask, or None. Its decal is never consulted."""
    return mask_source((facts or {}).get("tint_texture"))


def tint_channel(texture):
    """Which channel carries the amount: alpha, or red when alpha is flat."""
    rgba = (texture or {}).get("rgba") or b""
    if not rgba:
        return 3
    values = rgba[3::4]
    return 3 if max(values) - min(values) >= 8 else 0


def tint_amount(texture, size):
    """A team-colour amount a texel, from a tint mask with a flat alpha.

    An item reads its tint mask as lerp(base, red*C1 + green*C2 + blue*C3,
    alpha): red, green and blue are which of the player's three custom colours a
    texel takes, alpha how much of it shows. When the alpha is one value across
    the slot, the item marked whole regions by colour instead, so every texel
    with any weight takes the team colour.
    """
    width = (texture or {}).get("width") or 0
    height = (texture or {}).get("height") or 0
    rgba = (texture or {}).get("rgba") or b""
    if width <= 0 or height <= 0 or len(rgba) < width * height * 4:
        return None
    out = bytearray(size * size)
    for y in range(size):
        source_row = min(height - 1, y * height // size) * width * 4
        target = y * size
        for x in range(size):
            at = source_row + min(width - 1, x * width // size) * 4
            if rgba[at] or rgba[at + 1] or rgba[at + 2]:
                out[target + x] = 255
    return bytes(out)


def mask_from_coverage(texture, size):
    """A mask byte a texel: 255 where the item's own picture is not empty.

    When an item carries a painted texture and no tint mask, the picture's own
    coverage - anywhere it is not transparent and not black - is the only mask
    its bytes support. That is the painted islands, not a guess about them.
    """
    width = texture.get("width") or 0
    height = texture.get("height") or 0
    rgba = texture.get("rgba") or b""
    if width <= 0 or height <= 0 or len(rgba) < width * height * 4:
        return None
    out = bytearray(size * size)
    for y in range(size):
        source_row = min(height - 1, y * height // size) * width * 4
        target = y * size
        for x in range(size):
            at = source_row + min(width - 1, x * width // size) * 4
            if (rgba[at + 3] >= 8 or rgba[at] >= 8 or rgba[at + 1] >= 8
                    or rgba[at + 2] >= 8):
                out[target + x] = 255
    return bytes(out)


def derived_amount(texture, size, armour=1.0, cloth=0.32,
                   warm_gap=8.0, warm_span=22.0, dark=0.22, bright=0.40,
                   radius=2):
    """How much of the team colour each texel takes, when the item states none.

    An avatar colours an item's armour plates with the player's colour and
    leaves cloth close to what it was drawn as. The Marine armour has no tint
    mask to say where, so the base map itself is the only evidence left - and
    brightness alone does not separate the two: the tan suit is stored at
    (123, 109, 88), lighter than the plates but not light, so a threshold on
    luminance tints the suit almost as hard as the armour. What does separate
    them is hue as well: cloth is warm, with red well above blue (35 there
    against 11 on the plates), and the plates are dark near-neutral olive.
    warmth x brightness is the cloth share, and a small blur keeps the weave's
    own shadows from being read as plate. All of it is *derived*, not stated by
    the item, which is why report.txt says so.

    `armour` and `cloth` are the two amounts, `warm_gap` and `warm_span` the
    red-minus-blue range the warmth ramps over, `dark` and `bright` the
    luminance range it multiplies, and `radius` the blur in source texels. A
    colour change is `lerp(base, base * colour, amount)`, so 1.0 is the team
    colour fully and 0.32 is a tint of it.
    """
    width = texture.get("width") or 0
    height = texture.get("height") or 0
    rgba = texture.get("rgba") or b""
    if width <= 0 or height <= 0 or len(rgba) < width * height * 4:
        return None

    def clamp01(value):
        return 0.0 if value < 0.0 else 1.0 if value > 1.0 else value

    share = [0.0] * (width * height)
    for i in range(width * height):
        at = i * 4
        warm = clamp01((rgba[at] - rgba[at + 2] - warm_gap) / warm_span)
        lit = (rgba[at] * 299 + rgba[at + 1] * 587 + rgba[at + 2] * 114) / 255000.0
        share[i] = warm * clamp01((lit - dark) / (bright - dark))

    for horizontal in (True, False):
        if radius <= 0:
            break
        blurred = [0.0] * (width * height)
        for y in range(height):
            for x in range(width):
                total, count = 0.0, 0
                for step in range(-radius, radius + 1):
                    nx, ny = (x + step, y) if horizontal else (x, y + step)
                    if 0 <= nx < width and 0 <= ny < height:
                        total += share[ny * width + nx]
                        count += 1
                blurred[y * width + x] = total / count
        share = blurred

    out = bytearray(size * size)
    for y in range(size):
        row = min(height - 1, y * height // size) * width
        target = y * size
        for x in range(size):
            amount = armour + (cloth - armour) * share[row + min(width - 1, x * width // size)]
            out[target + x] = max(0, min(255, int(round(amount * 255))))
    return bytes(out)


def mask_from_image(path, size):
    """An authored mask image's red channel, sampled onto a size x size grid.

    Masking in an image editor is the only way to say something the item does
    not: white where the team colour shows, black where it does not. Red is the
    channel because the change-colour map is written that way too, so a mask
    saved from one of this tool's own masks needs no conversion.
    """
    try:
        with open(path, "rb") as handle:
            picture = read_png(handle.read())
    except (IOError, OSError):
        return None
    if not picture:
        return None
    rgba, width, height = picture
    out = bytearray(size * size)
    for y in range(size):
        row = min(height - 1, y * height // size) * width
        target = y * size
        for x in range(size):
            out[target + x] = rgba[(row + min(width - 1, x * width // size)) * 4]
    return bytes(out)


def stretch(mask, size, target):
    """A size x size mask resampled onto target x target, nearest texel."""
    if size == target:
        return mask
    out = bytearray(target * target)
    for y in range(target):
        row = min(size - 1, y * size // target) * size
        at = y * target
        for x in range(target):
            out[at + x] = mask[row + min(size - 1, x * size // target)]
    return bytes(out)


def detail_image(path, size):
    """An authored detail bitmap as RGBA on a size x size grid."""
    try:
        with open(path, "rb") as handle:
            picture = read_png(handle.read())
    except (IOError, OSError):
        return None
    if not picture:
        return None
    rgba, width, height = picture
    out = bytearray(size * size * 4)
    for y in range(size):
        row = min(height - 1, y * height // size) * width
        at = y * size * 4
        for x in range(size):
            corner = (row + min(width - 1, x * width // size)) * 4
            out[at + x * 4:at + x * 4 + 4] = rgba[corner:corner + 4]
    return bytes(out), width, height


def derived_detail(picture, size):
    """A detail map and its mask, derived from the item's own base map.

    Halo's detail map is a tiling fine-detail layer. There is no such layer in
    an avatar item, so this is a rule rather than art: the base map's luminance
    against a blurred copy of itself, centred on mid grey, which is the cloth
    weave and panel grain the map already carries. The mask is the texels the
    item actually paints, so the detail lands on the model and not on padding.
    """
    rgba, width, height = picture["rgba"], picture["width"], picture["height"]
    luma = [(rgba[i * 4] * 299 + rgba[i * 4 + 1] * 587 + rgba[i * 4 + 2] * 114) // 1000
            for i in range(width * height)]
    radius = max(1, min(width, height) // 64)
    art = bytearray(size * size * 4)
    mask = bytearray(size * size)
    for y in range(size):
        source_y = min(height - 1, y * height // size)
        for x in range(size):
            source_x = min(width - 1, x * width // size)
            total, count = 0, 0
            for step_y in range(-radius, radius + 1):
                row = min(height - 1, max(0, source_y + step_y)) * width
                for step_x in range(-radius, radius + 1):
                    total += luma[row + min(width - 1, max(0, source_x + step_x))]
                    count += 1
            blur = total // count
            value = max(0, min(255, 128 + (luma[source_y * width + source_x] - blur) * 3))
            at = (y * size + x) * 4
            art[at:at + 4] = bytes((value, value, value, 255))
            mask[y * size + x] = 255 if rgba[(source_y * width + source_x) * 4 + 3] > 8 else 0
    return bytes(art), bytes(mask)


def flat_map(texture):
    """True when a base map is one colour all over, give or take a shade.

    An armour item's paint is usually exactly that - the UNSC Marine Armor body
    map is 256x256 of one flat colour - because the multiplayer version whitens
    it so the team colour shows. A rule that only looks at colour therefore has
    nothing to separate, and the whole map is one material.
    """
    rgba = texture["rgba"]
    lums = [(rgba[at] * 299 + rgba[at + 1] * 587 + rgba[at + 2] * 114) / 255000.0
            for at in range(0, len(rgba), 4)]
    return bool(lums) and (max(lums) - min(lums)) < 0.02


def derived_shine(texture, size):
    """A specular mask from the base map: the green metal plate reflects.

    Halo's armour reflects a cube map through the multipurpose map's blue
    channel, and the Chief's own shader does the same - cubemapped specularity -
    so this is the mask that decides where the reflection sits. On his armour
    that is the green metal: the plates. Three things are refused because a
    reflection on them is wrong:

      * the black parts (luma under about 0.10) - under-suit and joints, which
        are meant to stay black;
      * skin, which is light and warm with red well above green;
      * cloth, which is warm in the same way.

    The split is red against green: the plate is green or olive, so green sits
    at or above red (74, 73, 49 is olive; 74, 90, 60 is the Chief's green),
    while skin (215, 170, 113) and tan cloth (123, 109, 88) have red 14 or more
    above green. The second test is luminance, so bright paint stays matte and
    the black under-suit stays black. A rule read off the paint, not a mask the
    item shipped, and report.txt says so.
    """
    rgba, width, height = texture["rgba"], texture["width"], texture["height"]
    if flat_map(texture):
        # One flat colour is one material: the whole body is plate, so it all
        # reflects - unless that colour is black, which stays black.
        at = 0
        lit = (rgba[0] * 299 + rgba[1] * 587 + rgba[2] * 114) / 255000.0
        return bytes([255 if lit >= 0.10 else 0]) * (size * size)
    out = bytearray(size * size)
    for y in range(size):
        source_y = min(height - 1, y * height // size)
        row = source_y * width
        for x in range(size):
            at = (row + min(width - 1, x * width // size)) * 4
            red, green, blue = rgba[at], rgba[at + 1], rgba[at + 2]
            lit = (red * 299 + green * 587 + blue * 114) / 255000.0
            # Nothing below 0.10 (black under-suit), full from 0.16 to 0.34,
            # gone by 0.46 (bright paint and light green). The Chief's own
            # plate sits at 0.32, so the top of the range cannot start there.
            low = min(1.0, max(0.0, (lit - 0.10) / 0.06))
            high = min(1.0, max(0.0, (0.46 - lit) / 0.12))
            # Green against red: plate is at or above red, everything warm is
            # 14 or more below it, so 10-4 takes the shine to nothing.
            green_metal = min(1.0, max(0.0, (10 - (red - green)) / 6.0))
            out[y * size + x] = int(round(255 * low * high * green_metal))
    return bytes(out)


def packed_multipurpose(detail, tint, size, glow=None, shine=None):
    """The four masks in one bitmap, in Halo CE / Gearbox order.

    red detail, green self-illumination, blue specular, alpha colour change.
    A channel stays zero when nothing supplied it: this writes what it is given
    rather than inventing a shine or a light.
    """
    packed = bytearray(size * size * 4)
    if detail:
        packed[0::4] = detail
    if glow:
        packed[1::4] = glow
    if shine:
        packed[2::4] = shine
    if tint:
        packed[3::4] = tint
    return bytes(packed)


def team_colour_base(rgba, width, height, tint, size):
    """The base map with the team colour's texels taken to white.

    Halo CE multiplies the base map by the change colour, so the team colour
    only comes through clean where the map is white - a green suit gives a green
    team colour. White mask, white texel; black mask, untouched; grey, the two
    mixed by the mask's amount. Alpha is kept: it is the shader's transparency.
    """
    out = bytearray(len(rgba))
    for y in range(height):
        row = min(size - 1, y * size // height) * size
        for x in range(width):
            at = (y * width + x) * 4
            amount = tint[row + min(size - 1, x * size // width)]
            for channel in range(3):
                value = rgba[at + channel]
                out[at + channel] = value + ((255 - value) * amount) // 255
            out[at + 3] = rgba[at + 3]
    return bytes(out)


def authored_tint(choice, picture, png_size, small_size, mesh=None, batches=None):
    """A team-colour mask someone asked for, never one presented as the item's.

    The item's own answer is the default and it is black for an item with a
    blank tint slot: no colour table, no colour change. These are the ways to
    say otherwise, and report.txt names whichever was used.
    """
    def coverage(size):
        """Where the item is painted: its base map's own texels, or its UVs."""
        if picture:
            return mask_from_coverage(picture, size)
        if mesh is not None and batches is not None:
            painted, any_painted = mesh.uv_coverage(batches, size)
            return painted if any_painted else None
        return None

    if choice == "full":
        big = coverage(png_size)
        small = coverage(small_size)
        source = ("authored (--tint full): every texel the base map paints takes"
                  " the team colour. The item states none of its own - blank tint"
                  " slot, no colour table - so this is a choice, not its data")
    elif choice == "derived":
        big = derived_amount(picture, png_size) if picture else coverage(png_size)
        small = derived_amount(picture, small_size) if picture else coverage(small_size)
        source = ("authored (--tint derived): dark near-neutral armour takes the"
                  " team colour fully, warm tan cloth about a third. A rule, not"
                  " the item's data, which is blank")
    else:
        big = mask_from_image(choice, png_size)
        small = mask_from_image(choice, small_size)
        source = ("authored from %s, read as its red channel: white takes the"
                  " team colour. The item states no colour change of its own"
                  % os.path.basename(choice))
    if big is None or small is None:
        big = bytes(png_size * png_size)
        small = bytes(small_size * small_size)
        source = ("none - %s could not be read as a mask, so nothing tints"
                  % choice)
    return big, small, source


def texture_from_model(mesh, batches):
    """The base map out of the model block's own texture table.

    The model names its slots (texture_count) and every slot carries a 33-byte
    header saying its own size, format and pixel count. Nothing here is guessed:
    the file states which slot is the base map and how big it is. A slot whose
    flags say empty is skipped, and a table of nothing but empty slots means the
    item genuinely has no base map.
    """
    for batch in batches or []:
        for entry in batch.get("textures") or []:
            if not entry or entry.get("empty") or not entry.get("data"):
                continue
            width = entry.get("width") or 0
            height = entry.get("height") or 0
            if width <= 0 or height <= 0:
                continue
            if entry.get("format") not in (0x12, 0x14):
                continue
            return {
                "width": width,
                "height": height,
                "format": entry["format"],
                "endian": entry.get("endian"),
                "frames": entry.get("frames"),
                "pixels": len(entry["data"]),
                "rgba": mesh.decode_dxt_bytes(entry["data"], width, height,
                                              entry["format"] == 0x14,
                                              swap=entry.get("endian") == 1),
            }
    return None


def slot_textures(mesh, batches):
    """Textures from the model's own table, keyed by the role a material binds.

    A material names the slot each of its textures comes from, and the role is
    the material's id: 1 the base colour, 2 the tint mask, 3 a decal, 4 a
    reflection map. Reading the table by role is what lets an item's own tint
    mask become the colour-change mask instead of one being invented.
    """
    by_role = {}
    for batch in batches or []:
        table = batch.get("textures") or []
        for record in batch.get("materials") or []:
            if record.get("kind") != "texture":
                continue
            slot = record.get("texture")
            role = record.get("id")
            if role in by_role or slot is None or not 0 <= slot < len(table):
                continue
            entry = table[slot]
            if not entry or entry.get("empty") or not entry.get("data"):
                continue
            width = entry.get("width") or 0
            height = entry.get("height") or 0
            if width <= 0 or height <= 0 or entry.get("format") not in (0x12, 0x14):
                continue
            decoded = dict(entry)
            decoded["slot"] = slot
            decoded["role"] = role
            decoded["uv_set"] = record.get("uv_set")
            decoded["rgba"] = mesh.decode_dxt_bytes(
                entry["data"], width, height, entry["format"] == 0x14,
                swap=entry.get("endian") == 1)
            by_role[role] = decoded
    return by_role


def summarise(mesh, data):
    """Read one item: block table plus geometry, or the reason it failed."""
    facts = {"bytes": len(data), "blocks": [], "model": {"parses": False},
             "avatar": False}
    try:
        blocks = mesh.strb_blocks(data)
    except mesh.Malformed as exc:
        # Not a container: it may still be the bare model block itself.
        batches = bare_model(mesh, data, facts)
        if batches is None:
            facts["model"]["error"] = NOT_AVATAR
            facts["container_error"] = str(exc)
        return facts, batches
    # The first bytes of each block go into the catalogue: when a texture or a
    # colour table is not found, this is the evidence of what the container
    # actually holds, rather than a guess about it.
    facts["blocks"] = [{"id": block[0], "size": block[1],
                        "name": mesh.BLOCK_NAMES.get(block[0], "unknown"),
                        "head": block[3][:8].hex()} for block in blocks]
    # The payloads themselves, so a block this tool does not decode can still be
    # handed over. Nothing is thrown away for being unrecognised.
    facts["block_data"] = [(block[0], block[3], block[1]) for block in blocks]
    facts["avatar"] = True
    # Block 7 is the item's own colour table: the choosable colours a
    # multiplayer item is tinted with. Every table in the container is kept,
    # so an item holding more than one gets colour_00.png, colour_01.png, ...
    for ident, _count, _entry, body in blocks:
        if ident != 7:
            continue
        table = mesh.colour_table(body)
        if table is None:
            # Retail blocks are LZX-framed; the editor's pack keeps them plain.
            try:
                table = mesh.colour_table(mesh.decompress(body))
            except (mesh.Malformed, ValueError, IndexError, mesh.lzx.LzxError):
                table = None
        if table:
            facts.setdefault("colours", []).append(table)
    # The item's own texture: a 33-byte header that starts 0x1A20, then DXT
    # pixels. Retail blocks are LZX-framed and the editor's pack keeps them
    # plain, so each block is tried as it stands and then decompressed. Block 2
    # is where it usually lives, but not always - so every block is checked.
    block_texture = None
    block_texture_id = None
    for block in blocks:
        ident, body = block[0], block[3]
        # The block as it stands, and the block unpacked if it is an LZX chain.
        # Any block can fail to be a chain; that is not an error, it just is not
        # the texture.
        blobs = [body]
        try:
            blobs.append(mesh.decompress(body))
        except (mesh.Malformed, ValueError, IndexError, mesh.lzx.LzxError):
            pass
        for blob in blobs:
            if not blob or len(blob) < 33:
                continue
            # A magic in the middle of vertex data is not a header, so every
            # candidate is tested and the first one that actually parses wins -
            # stopping at the first magic abandons the real header behind it.
            candidates = [0] if struct.unpack_from("<H", blob, 1)[0] == 0x1A20 else []
            for at in range(1, len(blob) - 33):
                if blob[at] == 0x20 and blob[at + 1] == 0x1A:
                    candidates.append(at - 1)
                    if len(candidates) > 64:
                        break
            for start in candidates:
                texture = mesh.texture_from_block(blob[start:])
                if texture:
                    block_texture = texture
                    block_texture_id = ident
                    facts["texture_offset"] = start
                    break
            if block_texture:
                break
        if block_texture:
            break

    payload = next((block[3] for block in blocks if block[0] == 3), None)
    if payload is None:
        # An avatar container, but it holds no item model - not an item either.
        facts["model"]["error"] = NOT_AVATAR
        return facts, None

    # Retail blocks are LZX-framed inside the STRB; the editor's pack stores
    # its blocks plain, so this step is what makes a retail item readable.
    try:
        inner = mesh.decompress(payload)
        batches = mesh.read_model(inner)
    except mesh.Malformed as exc:
        facts["model"]["error"] = str(exc)
        return facts, None
    if not batches:
        facts["model"]["error"] = "no triangle batches"
        return facts, None

    facts["fingerprint"] = hashlib.sha1(inner).hexdigest()
    facts["model"] = model_facts(batches)

    # The model's own texture table is authoritative: it is the item saying which
    # slots it has, how big they are and whether they hold anything. A table of
    # empty slots means there is no base map, and no scan of the block's bytes
    # can turn that into one. Only a model with no table at all falls back to the
    # block scan.
    table = [entry for batch in batches for entry in (batch.get("textures") or [])]
    facts["texture_slots"] = [{"empty": bool(entry.get("empty")),
                               "width": entry.get("width"),
                               "height": entry.get("height"),
                               "format": entry.get("format")}
                              for entry in table]
    # Reading the table by role, not by "first slot with pixels": an item's tint
    # mask (role 2) is exactly the data Halo's colour-change channel holds, and
    # treating it as the base map loses it.
    roles = slot_textures(mesh, batches)
    facts["texture_roles"] = [{"role": role, "slot": entry["slot"],
                               "width": entry["width"], "height": entry["height"],
                               "format": entry["format"]}
                              for role, entry in sorted(roles.items())]
    base = roles.get(1)
    if base:
        facts["texture"] = texture_facts(base)
        facts["texture_block"] = 3
        facts["texture_source"] = "its own base colour texture, slot %d" % base["slot"]
        if 2 in roles:
            facts["tint_texture"] = texture_facts(roles[2])
        if 3 in roles:
            facts["decal_texture"] = texture_facts(roles[3])
    else:
        from_table = texture_from_model(mesh, batches)
        if from_table:
            facts["texture"] = from_table
            facts["texture_block"] = 3
            facts["texture_source"] = "the model's own texture table"
        elif block_texture:
            # The table can be all empty slots on an item that still carries its
            # texture in a block of its own - the armour does. A table of empty
            # slots says "nothing in the table", not "nothing in the item".
            facts["texture"] = block_texture
            facts["texture_block"] = block_texture_id
            facts["texture_source"] = "block %s" % block_texture_id
    return facts, batches


def wanted(item_id, name, needles):
    if not needles:
        return True
    haystack = (item_id + " " + (name or "")).lower()
    return any(needle.lower() in haystack for needle in needles)


# --------------------------------------------------------------------- images

# Writing the base map in the three formats people ask for, with no library: a
# PNG through zlib, an uncompressed TGA, and a baseline RGB+alpha TIFF.

def write_png(path, rgba, width, height):
    """8-bit RGBA PNG, one filtered row at a time."""
    raw = bytearray()
    stride = width * 4
    for row in range(height):
        raw.append(0)
        raw += rgba[row * stride:(row + 1) * stride]

    def chunk(tag, body):
        return (struct.pack(">I", len(body)) + tag + body
                + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF))

    data = (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))
    with open(path, "wb") as handle:
        handle.write(data)


# The colour of an item that states none, and a picture reader for the one colour
# every item does ship: its own icon.

CLAY = (204, 204, 204)


def read_png(data):
    """A PNG's pixels as 8-bit RGBA, for the item's own icon.

    Icons are 8-bit PNGs, but not all of them are RGBA: a palette icon or a grey
    one is widened here so a caller only ever sees one layout. Returns
    (rgba, width, height), or None for bytes that are not a PNG this reader
    understands - a broken icon is not worth failing an item over.
    """
    if not data or data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    pos, idat, palette, transparency = 8, bytearray(), b"", b""
    width = height = depth = colour = None
    while pos + 8 <= len(data):
        size = struct.unpack_from(">I", data, pos)[0]
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + size]
        if tag == b"IHDR":
            width, height = struct.unpack_from(">II", body, 0)
            depth, colour = body[8], body[9]
            if body[12]:          # interlaced
                return None
        elif tag == b"PLTE":
            palette = body
        elif tag == b"tRNS":
            transparency = body
        elif tag == b"IDAT":
            idat += body
        elif tag == b"IEND":
            break
        pos += 12 + size
    if not width or not height or depth != 8 or colour not in (0, 2, 3, 4, 6):
        return None
    try:
        raw = zlib.decompress(bytes(idat))
    except zlib.error:
        return None
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[colour]
    stride = width * channels
    if len(raw) < (stride + 1) * height:
        return None
    out = bytearray(width * height * 4)
    previous = bytearray(stride)
    at = 0
    for row in range(height):
        kind = raw[at]
        at += 1
        line = bytearray(raw[at:at + stride])
        at += stride
        if kind == 1:
            for x in range(channels, stride):
                line[x] = (line[x] + line[x - channels]) & 0xFF
        elif kind == 2:
            for x in range(stride):
                line[x] = (line[x] + previous[x]) & 0xFF
        elif kind == 3:
            for x in range(stride):
                left = line[x - channels] if x >= channels else 0
                line[x] = (line[x] + ((left + previous[x]) >> 1)) & 0xFF
        elif kind == 4:
            for x in range(stride):
                left = line[x - channels] if x >= channels else 0
                up = previous[x]
                corner = previous[x - channels] if x >= channels else 0
                guess = left + up - corner
                pa, pb, pc = abs(guess - left), abs(guess - up), abs(guess - corner)
                best = left if (pa <= pb and pa <= pc) else (up if pb <= pc else corner)
                line[x] = (line[x] + best) & 0xFF
        elif kind != 0:
            return None
        previous = line
        base = row * width * 4
        for x in range(width):
            if colour == 6:
                r, g, b, a = line[x * 4:x * 4 + 4]
            elif colour == 2:
                r, g, b = line[x * 3:x * 3 + 3]
                a = 255
            elif colour == 0:
                r = g = b = line[x]
                a = 255
            elif colour == 4:
                r = g = b = line[x * 2]
                a = line[x * 2 + 1]
            else:
                index = line[x]
                if palette is None or index * 3 + 2 >= len(palette):
                    return None
                r, g, b = palette[index * 3:index * 3 + 3]
                a = transparency[index] if index < len(transparency) else 255
            out[base + x * 4:base + x * 4 + 4] = bytes((r, g, b, a))
    return bytes(out), width, height


def icon_colour(pixels):
    """The colour the item's own icon is drawn in.

    An item that states no colour still ships a picture of itself - the closet
    thumbnail it was chosen by - and that picture is the only colour it has. The
    page it sits on is transparent or white and its outline is near-black, and
    neither says what the item looks like, so those do not vote; what is left is
    averaged. None when nothing is left, or when the picture is too small to
    average anything sensible.
    """
    if not pixels:
        return None
    rgba = pixels[0]
    total = [0, 0, 0]
    count = 0
    for at in range(0, len(rgba), 4):
        r, g, b, a = rgba[at], rgba[at + 1], rgba[at + 2], rgba[at + 3]
        if a < 128:
            continue
        if r > 240 and g > 240 and b > 240:
            continue
        if r < 24 and g < 24 and b < 24:
            continue
        total[0] += r
        total[1] += g
        total[2] += b
        count += 1
    if count < 16:
        return None
    return tuple(int(round(channel / float(count))) for channel in total)


def write_swatches(path, colours, cell=40, gap=5):
    """The palette as chips, three across: the page the editor itself draws."""
    columns = min(3, len(colours)) or 1
    rows = (len(colours) + columns - 1) // columns
    width = columns * cell + (columns + 1) * gap
    height = rows * cell + (rows + 1) * gap
    canvas = bytearray(b"\x2a\x2a\x2e\xff" * (width * height))
    for index, colour in enumerate(colours):
        row, column = divmod(index, columns)
        x0 = gap + column * (cell + gap)
        y0 = gap + row * (cell + gap)
        pixel = bytes((colour[0], colour[1], colour[2], 255))
        for y in range(y0, y0 + cell):
            start = (y * width + x0) * 4
            canvas[start:start + cell * 4] = pixel * cell
    write_png(path, bytes(canvas), width, height)


def table_colours(table):
    """The colours a table offers, palette first and base colours otherwise."""
    return table["colours"] or [rgb for rgb, alpha in table["bases"] if alpha]


def swatch_colours(table):
    """The chips to draw: the base colour, then every swatch the table offers.

    A full table is one base colour and up to nine choosable swatches, so the
    base belongs on the sheet too - it is the colour the item is drawn in.
    """
    palette = table["colours"]
    bases = [rgb for rgb, alpha in table["bases"] if alpha]
    if palette:
        return bases[:1] + list(palette)
    return bases


def hex_and_float(rgb):
    """A colour the way the table reads it: hex, then the 0..1 triples."""
    return "#%02X%02X%02X  %.4f %.4f %.4f" % (rgb[0], rgb[1], rgb[2],
                                             rgb[0] / 255.0, rgb[1] / 255.0,
                                             rgb[2] / 255.0)


def write_colours(path, title, source, tables):
    """The colour tables as text: every colour as hex, in the order stored."""
    lines = ["%s - colours" % title, ""]
    if tables:
        lines.append("source : %s, STRB block 7 (CustomColorTable)" % source)
        lines.append("tables : %d" % len(tables))
    else:
        lines.append("source : %s, no CustomColorTable (block 7)" % source)
        lines.append("")
        lines.append("No colour table in this container, so there is no palette to")
        lines.append("draw: this item's colours are baked into its own art (SP).")
    for index, table in enumerate(tables):
        palette = table["colours"]
        bases = [rgb for rgb, alpha in table["bases"] if alpha]
        lines.append("")
        if palette:
            lines.append("table %d: base + %d swatch%s"
                         % (index, len(palette), "" if len(palette) == 1 else "es"))
        else:
            lines.append("table %d: no swatches - the base colour only" % index)
        if bases:
            lines.append("base    %s" % hex_and_float(bases[0]))
        for number, rgb in enumerate(palette, 1):
            lines.append("swatch%d %s" % (number, hex_and_float(rgb)))
    lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def batch_colour(batch):
    """The batch's own surface colour, when the item states one.

    A material record of kind "vector" is a float4 parameter, and a non-zero one
    is the part's colour. Most items leave them zero, which means the part has no
    colour of its own and takes the item's.
    """
    for material in batch.get("materials") or []:
        if material.get("kind") != "vector" or not material.get("value"):
            continue
        value = [float(channel) for channel in material["value"][:3]]
        if not any(value):
            continue
        if any(channel != channel for channel in value):   # NaN
            continue
        return tuple(max(0.0, min(1.0, channel)) for channel in value)
    return None


def item_colour(tables, fallback=None):
    """The item's own colour: its table, else its icon, else clay.

    The base entry of a colour table is what the item is drawn in. Failing a
    table, the item still ships a picture of itself, and that picture's own
    colour is the next best thing to the colour it was drawn in - it is the only
    colour the file carries. Failing both, #CCCCCC says plainly that nothing is
    stated rather than inventing a colour.
    """
    for table in tables or []:
        for rgb, _alpha in table.get("bases") or []:
            return tuple(rgb)
        colours = table_colours(table)
        if colours:
            return tuple(colours[0])
    if fallback:
        return tuple(fallback)
    return CLAY


def repair_sternum_plate(batches, texture, uv_set):
    """Paint the chest's sternum plate as the one panel its geometry draws.

    Measured on this armour: the export's atlas leaves the plate on the flat
    grey it pads with, crossed by the steel and olive edges of the islands
    beside it. Sampled there, the plate reads as a lopsided grey insert torn
    across the chest, although its own geometry is a clean shield. The plate
    is a closed island in that layout - every triangle whose three coordinates
    sit inside u 0.749..0.773, v 0.545..0.620 belongs to it, and nothing else
    samples that box. Fill the island with the grey its own texels already
    carry, and bleed it three texels, so the plate reads as the panel it is
    drawn as. Only the island is written; every other texel stays as the
    export drew it.
    """
    width = texture.get("width") or 0
    height = texture.get("height") or 0
    pixels = texture.get("rgba") or b""
    if width <= 0 or height <= 0 or len(pixels) < width * height * 4:
        return None
    box = (0.7485, 0.7735, 0.5445, 0.6207)
    inside = bytearray(width * height)

    def barycentric(px, py, corners):
        (ax, ay), (bx, by), (cx, cy) = corners
        area = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(area) < 1e-12:
            return None
        one = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / area
        two = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / area
        return one, two, 1.0 - one - two

    for batch in batches:
        uvs = batch.get("uvs") or []
        indices = batch.get("indices") or []
        for step in range(0, len(indices) - 2, 3):
            corners = indices[step:step + 3]
            if max(corners) >= len(uvs):
                continue
            if any(uv_set >= len(uvs[index]) for index in corners):
                continue
            pairs = [uvs[index][uv_set] for index in corners]
            if any(not (box[0] <= u <= box[1] and box[2] <= v <= box[3])
                   for u, v in pairs):
                continue
            corners = [(u * (width - 1), v * (height - 1)) for u, v in pairs]
            left = max(0, int(min(x for x, _ in corners)))
            right = min(width - 1, int(max(x for x, _ in corners)) + 1)
            top = max(0, int(min(y for _, y in corners)))
            bottom = min(height - 1, int(max(y for _, y in corners)) + 1)
            for y in range(top, bottom + 1):
                for x in range(left, right + 1):
                    weights = barycentric(x + 0.5, y + 0.5, corners)
                    if weights is None or min(weights) < 0.0:
                        continue
                    inside[y * width + x] = 1
    covered = sum(inside)
    if not covered:
        return None

    channels = [[], [], []]
    for y in range(height):
        row = y * width * 4
        for x in range(width):
            at = row + x * 4
            if inside[y * width + x]:
                for channel in range(3):
                    channels[channel].append(pixels[at + channel])
    grey = tuple(sorted(channel)[len(channel) // 2] for channel in channels)

    # Bleed the fill three texels into the padding, so a bilinear sample at
    # the island's edge reads paint instead of the grey beside it.
    for _ in range(3):
        grow = set()
        for y in range(height):
            row = y * width
            for x in range(width):
                if not inside[row + x]:
                    continue
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < width and 0 <= ny < height:
                        if not inside[ny * width + nx]:
                            grow.add(ny * width + nx)
        for at in grow:
            inside[at] = 1

    written = bytearray(pixels)
    for y in range(height):
        for x in range(width):
            if inside[y * width + x]:
                at = (y * width + x) * 4
                written[at:at + 4] = bytes(grey) + b"\xff"
    texture["rgba"] = bytes(written)
    return {"texels": sum(inside), "grey": grey}


def export_paint(batches, texture, path):
    r"""Take the avatar export's own coordinates and sheet for the item it holds.

    The item's container and the avatar's own export carry the same mesh -
    measured on this armour, both hold 5,294 points, in the same order and the
    same metres, agreeing to 4 microns - but not the same picture of it. The
    container's base map is the 256x128 sheet its own UV set was drawn for;
    the export repacks that paint into a 1004x912 atlas and rewrites every
    point's coordinates for it. Sampled with one layout while the other is on
    screen, the same plate lands on a different panel, so the model is right
    and reads wrong - which is what "the UVW map does not match the export" is.

    So when the export holds this item's mesh, its coordinates replace the set
    the base colour names and its atlas replaces the base map. Everything
    downstream is written from that one set: the .obj's vt, the .blend's
    layers, the .jms, and every mask, because the masks are resampled into the
    set the base map samples. The mesh itself is not touched - the item's own
    geometry stays exactly as the container drew it.

    Points are matched in order and checked by position, because a mesh that
    only looks like the item's is worse than none: an export of a different
    body would put its paint on this one. Returns what was taken, or None when
    the export carries no mesh of this item.
    """
    if not texture:
        return None
    try:
        import glb_model
    except ImportError:
        return None
    model = glb_model.read(path)
    points = []
    for batch in batches:
        points.extend(tuple(vertex) for vertex in batch["vertices"])
    total = len(points)
    if not total:
        return None

    def same(one, other):
        return all(abs(one[axis] - other[axis]) < 1e-3 for axis in range(3))

    found = None
    for entry in model.get("meshes") or []:
        positions = entry.get("positions") or []
        coords = entry.get("uvs") or []
        if len(positions) != total or len(coords) != total:
            continue
        if entry.get("image") is None or entry["image"] >= len(model["images"]):
            continue
        if not all(same(here, there) for here, there in zip(points, positions)):
            continue
        found = entry
        break
    if found is None:
        return None

    uv_set = texture.get("uv_set") or 0
    at = 0
    for batch in batches:
        count = len(batch["vertices"])
        uvs = batch.get("uvs") or []
        # One entry per point, and one coordinate per set inside it - the layout
        # the reader writes and the .obj reader indexes.
        for index in range(count):
            entry = list(uvs[index]) if index < len(uvs) else []
            while len(entry) <= uv_set:
                entry.append((0.0, 0.0))
            entry[uv_set] = tuple(found["uvs"][at + index])
            uvs[index] = entry
        batch["uvs"] = uvs
        at += count

    image = model["images"][found["image"]]
    rgba, width, height = glb_model.decode_png(image["data"])
    wide = glb_model.bitmap_side(width)
    tall = glb_model.bitmap_side(height)
    pixels, wide, tall = glb_model.stretch_bitmap(rgba, width, height, wide, tall)
    texture["rgba"] = pixels
    texture["width"] = wide
    texture["height"] = tall
    texture["format_label"] = "RGBA repacked by the avatar export"
    plate = repair_sternum_plate(batches, texture, uv_set)
    us = [pair[0] for pair in found["uvs"]]
    vs = [pair[1] for pair in found["uvs"]]
    return {"file": os.path.basename(path), "points": total, "uv_set": uv_set,
            "source": (width, height), "atlas": (wide, tall),
            "range": (min(us), max(us), min(vs), max(vs)), "plate": plate}


def write_report(path, stem, source, size, facts, batches, texture, tables):
    """What the container actually held, written before any Blender runs.

    This is the extractor's own account: the blocks and their sizes, the mesh
    counts, the texture slots the model declares, and whether a base map or a
    colour table was found. It is written whether or not Blender is installed,
    so a run without it still says what was in the file.
    """
    lines = [stem, ""]
    lines.append("source:    %s ({:,} bytes)".format(size) % source)
    if facts.get("asset_from"):
        lines.append("asset:     %s - the newest revision in the package"
                     % facts["asset_from"])
    blocks = facts.get("blocks") or []
    lines.append("blocks:    %d" % len(blocks))
    for block in blocks:
        lines.append("           id %-3s %-22s %9s bytes  starts %s"
                     % (block["id"], block.get("name", ""), block["size"],
                        block.get("head", "")))
    if not blocks:
        lines.append("           (no STRB container: read as a bare model)")
    for block in facts.get("unread") or []:
        lines.append("           block %-2d %s, %d bytes - %s"
                     % (block["block"], block["name"], block["bytes"], block["why"]))
    meta = facts.get("metadata")
    if meta:
        described = "%s, %s (%s %s), subcategory %s" % (
            meta["gender"], meta["asset_type"], meta["component"],
            meta["component_mask"], meta["subcategory"])
        if meta.get("version") is not None:
            described += ", %s skeleton, metadata version %d" % (
                meta["skeleton"], meta["version"])
        lines.append("metadata:  %s" % described)
    shape = facts.get("shape")
    if shape:
        lines.append("shape:     hides %d %s triangle(s), %d vertex override(s)"
                     % (shape["triangles"], shape["target"],
                        shape["vertex_overrides"]))
    skeleton = facts.get("skeleton")
    if skeleton:
        lines.append("skeleton:  %d bones, %d root(s)"
                     % (skeleton["bones"], skeleton["roots"]))

    model = facts.get("model") or {}
    if model.get("parses"):
        lines.append("mesh:      %d verts, %d tris, %d batch(es), %d uv set(s)"
                     % (model.get("vertices") or 0, model.get("triangles") or 0,
                        model.get("batches") or 0, model.get("uv_sets") or 0))
    else:
        lines.append("mesh:      did not parse (%s)"
                     % (model.get("error") or "unknown"))
    lines.append("texture slots declared: %d" % (model.get("textures") or 0))
    for index, slot in enumerate(facts.get("texture_slots") or []):
        kind = ("DXT5" if slot.get("format") == 0x14 else
                "DXT1" if slot.get("format") == 0x12 else
                "format 0x%02X" % (slot.get("format") or 0))
        lines.append("           slot %d: %sx%s %s%s"
                     % (index, slot.get("width"), slot.get("height"), kind,
                        "  (empty)" if slot.get("empty") else ""))

    if texture:
        lines.append("base map:  %dx%d %s from %s, written as .png, .tga and .tif"
                     % (texture["width"], texture["height"],
                        texture.get("format_label")
                        or ("DXT5" if texture["format"] == 0x14 else "DXT1"),
                        facts.get("texture_source")
                        or "block %s" % facts.get("texture_block")))
        painted = facts.get("export_paint")
        if painted:
            lines.append("uvs:       %d point(s) read %s's own layout, u %.4f..%.4f"
                         " v %.4f..%.4f - the sheet and the coordinates are one"
                         " picture, not the container's"
                         % ((painted["points"], painted["file"]) + painted["range"]))
            if painted.get("plate"):
                lines.append("plate:     the sternum inset filled with its own grey"
                             " %d,%d,%d over %d texel(s)"
                             % (painted["plate"]["grey"]
                                + (painted["plate"]["texels"],)))
    else:
        lines.append("base map:  none - the item carries no texture")
        lines.append("           its colour is written as %s colour.png/.tga/.tif"
                     % stem)
    for entry in sorted((facts.get("slot_images") or {}).values(),
                        key=lambda item: item.get("slot") or 0):
        if entry.get("blank"):
            lines.append("slot %s:    %sx%s %s - blank: every channel is one value,"
                         " so there is nothing to write"
                         % (entry["slot"], entry["width"], entry["height"],
                            entry["name"]))
        else:
            lines.append("slot %s:    %sx%s %s (material id %s), written as"
                         " %s %s.png/.tga/.tif"
                         % (entry["slot"], entry["width"], entry["height"],
                            entry["name"], entry["role"], stem, entry["name"]))
    overlay = facts.get("decal_overlay")
    if overlay:
        lines.append("decal:     material id 3 (table slot %s) blended by its own"
                     " alpha onto a copy of the base map - %s base map +"
                     " decal.png/.tga/.tif; the item's own %s base map.png/.tga/.tif"
                     " is left as it came"
                     % (overlay.get("slot"), stem, stem))
        lines.append("           %d of %d texels changed; read in UV set %s, the base"
                     " map's layout, because that is where its artwork traces the"
                     " panels"
                     % (overlay.get("changed"), overlay.get("texels"),
                        overlay.get("uv_set")))
        lines.append("           Halo CE's shader_model has one colour layer, so the"
                     " game can only show the decal from the blended map: bind"
                     " %s base map + decal in the shader to get it, or %s base map"
                     " for the item without it. Both are in the bitmaps folder,"
                     " beside the decal's own slot image"
                     % (stem, stem))
    elif facts.get("export_paint") and facts.get("decal_texture"):
        lines.append("decal:     not blended - the export's atlas is the finished"
                     " colour the avatar")
        lines.append("           draws, with this slot already composed into it. The"
                     " slot's art is painted")
        lines.append("           in the container's own 256x128 layout, which the"
                     " export's coordinates no")
        lines.append("           longer name, so binding a blend would move it onto"
                     " other panels. Bind")
        lines.append("           %s base map; the slot image is written beside it"
                     " for reference only." % stem)
    lines.append("change colour: %s change colour.png/.tga/.tif - white takes the"
                 " team colour; this is the alpha channel of the multipurpose map."
                 " Only the multiplayer version uses team colour, and there is one"
                 " build, so this mask is what the shader reads in game. All three"
                 " formats show the mask in colour as well, so it can be looked at"
                 % stem)
    map_size = 0
    if facts.get("texture"):
        map_size = min(int(facts["texture"].get("width") or 0),
                       int(facts["texture"].get("height") or 0))
    lines.append("multipurpose: %s multipurpose.png/.tga/.tif - Halo CE order:"
                 " red detail, green self-illumination, blue specular,"
                 " alpha colour change. The .png and .tga show the mask in colour"
                 " too; the .tif keeps it in alpha alone. Written at %d x %d, the"
                 " base map's own size, so every mask texel sits on the texel it"
                 " masks" % (stem, map_size or 256, map_size or 256))
    detail_map = facts.get("detail_map") or {}
    if detail_map.get("tif"):
        lines.append("detail:    %s - %s, written at %d"
                     % (detail_map["tif"], detail_map.get("source") or "authored",
                        detail_map.get("size") or 0))
        lines.append("           Guerilla: shader_model -> detail map = %s detail;"
                     " detail mask = multipurpose map alpha, which in Halo PC and"
                     " Custom Edition is really the RED channel whatever the label"
                     " says; detail map scale 1-4 (4 is the tightest grain). The"
                     " 'detail after reflection' flag is inverted in H1X - leave it"
                     " off unless the detail disappears behind the shine"
                     % stem)
        lines.append("           the red channel of %s multipurpose is the mask:"
                     " %s" % (stem, detail_map.get("mask_source")))
    elif detail_map.get("source"):
        lines.append("detail:    %s" % detail_map["source"])
    shine = facts.get("shine") or {}
    if shine.get("source"):
        lines.append("specular:  %s" % shine["source"])
        lines.append("           Guerilla: shader_model -> reflection type = cube"
                     " map, and the SAME cube map the stock cyborg (Master"
                     " Chief) armour shader uses, in its SP and in its MP"
                     " version - the stock model ships it as \"cyborg"
                     " reflection armor\", with a separate cube map for the"
                     " visor. Copy the reference out of the cyborg armour"
                     " shader_model in your own tags. The multipurpose map's"
                     " BLUE channel is the mask that shows it%s"
                     % ("" if shine.get("mask") else " - it is empty here, so no"
                        " shine is painted and nothing reflects"))
    glow = facts.get("glow") or {}
    if glow.get("source"):
        lines.append("glow:      %s" % glow["source"])
        lines.append("           Guerilla: the multipurpose map's GREEN channel is"
                     " the self-illumination mask; white lights up in the dark"
                     " without a light source")
    else:
        lines.append("glow:      none - nothing on this armour lights up. An avatar")
        lines.append("           item carries no self-illumination map, so the")
        lines.append("           multipurpose map's GREEN channel stays empty and no")
        lines.append("           lights are invented. No lamp is painted, so there is")
        lines.append("           nothing for the shader to light up.")
    team = facts.get("team_colour_base") or {}
    if team.get("tif"):
        lines.append("team colour: %s - the item's base map with the tinted texels"
                     " taken to white (%.0f%% of the map), because Halo CE"
                     " MULTIPLIES the base map by the change colour: point the"
                     " multiplayer shader's base map here and the team colour is"
                     " the colour, not the colour times the suit"
                     % (team["tif"], (team.get("white") or 0) * 100))
        lines.append("           reflection: for the armour's shine set shader_model"
                     " -> reflection type = cube map and give it a cube map (the HEK"
                     " ships them under tags\\characters\\..., e.g. the Elite's"
                     " 'cubemap blue tone'); the multipurpose BLUE channel masks"
                     " where it shows, and it is zero here because the item states"
                     " no shine")
    if facts.get("mask_source"):
        lines.append("mask source: %s" % facts["mask_source"])
    if facts.get("mask_coverage") is not None:
        if facts["mask_coverage"]:
            lines.append("mask coverage: %.0f%% of the canvas is white - the rest"
                         " keeps the colour the item was drawn in"
                         % (facts["mask_coverage"] * 100))
        else:
            lines.append("mask coverage: none - nothing takes the team colour")
    lines.append("")
    lines.append("The folder is laid out for the program you open it in:")
    lines.append("  %s\\  %s.obj and .mtl, with every texture as .png and .tga"
                 % (MAX_DIR, stem))
    lines.append("  %s\\  the rigs (.blend, and .fbx/.glb), with the same"
                 " textures" % BLENDER_DIR)
    lines.append("  %s\\pc\\data\\%s\\  bitmaps\\ the .tif files"
                 " tool.exe compiles, in" % (HEK_DIR, stem))
    lines.append("            Halo CE's channel order; models\\ the .jms;"
                 " animations\\ for animation data")
    lines.append("  %s\\xbox\\data\\%s\\  the same tree in the original"
                 " Xbox channel order" % (HEK_DIR, stem))
    lines.append("            tool.exe writes what it builds into tags\\ at the"
                 " HEK root, so none is shipped here")
    lines.append("")
    lines.append("multipurpose channels - the model shader packs four greyscale masks")
    lines.append("into one bitmap, and which channel holds which depends on the")
    lines.append("platform you are building for:")
    lines.append("")
    lines.append("  channel   Xbox                  Halo CE / HEK")
    lines.append("  red       specular/reflection   detail mask")
    lines.append("  green     self-illumination     self-illumination")
    lines.append("  blue      color change          specular")
    lines.append("  alpha     detail                color change")
    lines.append("")
    lines.append("  There is one multipurpose map, in the Halo CE / HEK order,")
    lines.append("  because there is one build. Colour change comes from the item's")
    lines.append("  tint mask (a material's")
    lines.append("  parameter id 2): its alpha is how much takes a colour, its red,")
    lines.append("  green and blue which of the player's three - the avatar reads")
    lines.append("  lerp(base, red*C1 + green*C2 + blue*C3, alpha). A blank tint mask")
    lines.append("  means the item states no team colour, so the multiplayer build")
    lines.append("  tints the whole item and the single-player map masks nothing.")
    lines.append("  The decal (id 3) is artwork blended over the base map by its")
    lines.append("  alpha, never a mask. Detail, specular and self-illumination")
    lines.append("  start empty, because an item does not say which parts are shiny,")
    lines.append("  glow or take a detail map, and none is invented: the shine above")
    lines.append("  comes from the colour rule, and detail and glow only from a")
    lines.append("  picture supplied with the build.")
    lines.append("")
    lines.append("  The .png and .tga show the colour change in colour as well as in its")
    lines.append("  channel, so they can be looked at. The .tif in bitmaps\\ is the file")
    lines.append("  tool.exe compiles: it carries the masks in their channels and nowhere")
    lines.append("  else, so a viewer that ignores alpha draws it black. That black is")
    lines.append("  where the data is, not an empty mask - open the .png beside it.")
    lines.append("")
    lines.append("Both builds are ready; which one the item was is not recorded in")
    lines.append("the file, so pick the one you are making:")
    lines.append("  fixed colour : base map only (the colour image above). The item")
    lines.append("                 keeps the colour it was drawn in.")
    lines.append("  team colour  : the same base map, with the multipurpose map in the")
    lines.append("                 shader's multipurpose slot. Its alpha marks what takes")
    lines.append("                 the player's colour.")

    if tables:
        for index, table in enumerate(tables):
            swatches = table.get("colours") or []
            base = [rgb for rgb, alpha in table["bases"] if alpha][:1]
            lines.append("colour table %d: base %s, %d swatch(es)%s"
                         % (index,
                            " ".join("#%02X%02X%02X" % tuple(rgb) for rgb in base)
                            or "none",
                            len(swatches),
                            (" - " + " ".join("#%02X%02X%02X" % tuple(rgb)
                                             for rgb in swatches))
                            if swatches else ""))
    else:
        lines.append("colour table: none in this file (no block 7)")
        icon = facts.get("icon_colour")
        if texture:
            lines.append("item colour:  its own base map, above - no colour table to")
            lines.append("              pick a colour from")
        elif icon:
            lines.append("item colour:  #%02X%02X%02X, the colour its own icon is"
                         % tuple(icon))
            lines.append("              drawn in (the file states no colour)")
        else:
            lines.append("item colour:  clay (no colour in the file)")

    for index, batch in enumerate(batches or []):
        lines.append("")
        lines.append("part %d" % index)
        lines.append("  shader %s" % batch.get("shader_id"))
        for record in batch.get("materials") or []:
            if record.get("kind") == "texture":
                lines.append("  texture %s bound to uv%s"
                             % (record.get("texture"), record.get("uv_set") or 0))
    lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def write_tga(path, rgba, width, height):
    """Uncompressed 32-bit TGA, BGRA, top-left origin."""
    body = bytearray(rgba)
    body[0::4], body[2::4] = body[2::4], body[0::4]
    header = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, width, height, 32, 0x28)
    with open(path, "wb") as handle:
        handle.write(header + bytes(body))


def tiff_bytes(rgba, width, height):
    """Baseline little-endian TIFF, 8 bits per channel, RGBA, one strip."""
    entries = [
        (256, 4, [width]),            # ImageWidth
        (257, 4, [height]),           # ImageLength
        (258, 3, [8, 8, 8, 8]),       # BitsPerSample
        (259, 3, [1]),                # Compression: none
        (262, 3, [2]),                # Photometric: RGB
        (273, 4, [0]),                # StripOffsets, filled in below
        (277, 3, [4]),                # SamplesPerPixel
        (278, 4, [height]),           # RowsPerStrip
        (279, 4, [len(rgba)]),        # StripByteCounts
        (284, 3, [1]),                # PlanarConfiguration: chunky
        (338, 3, [2]),                # ExtraSamples: unassociated alpha
    ]
    width_bytes = {3: 2, 4: 4}
    ifd_size = 2 + 12 * len(entries) + 4
    overflow_at = 8 + ifd_size
    overflow = bytearray()
    table = bytearray()
    for tag, kind, values in entries:
        blob = b"".join(struct.pack("<H" if kind == 3 else "<I", value) for value in values)
        if len(blob) <= 4:
            payload = blob + b"\x00" * (4 - len(blob))
        else:
            payload = struct.pack("<I", overflow_at + len(overflow))
            overflow += blob
        table += struct.pack("<HHI", tag, kind, len(values)) + payload
    pixels_at = overflow_at + len(overflow)
    # The strip offset is the one value only known once everything else is placed.
    table = bytearray(table)
    for index, (tag, kind, values) in enumerate(entries):
        if tag == 273:
            at = index * 12 + 8
            table[at:at + 4] = struct.pack("<I", pixels_at)
    return (b"II*\x00" + struct.pack("<I", 8)
            + struct.pack("<H", len(entries)) + bytes(table) + struct.pack("<I", 0)
            + bytes(overflow) + rgba)


def write_tiff(path, rgba, width, height):
    """The same TIFF, written to a file.

    The writer is separate from the path because the rigging pass runs inside
    Blender, where Pillow is not installed: it asks for the bytes and puts them
    beside the build itself.
    """
    with open(path, "wb") as handle:
        handle.write(tiff_bytes(rgba, width, height))


# --------------------------------------------------------------------- output

def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Extract avatar items. With no source argument it finds "
                    "them itself and extracts everything it finds.")
    parser.add_argument("source", nargs="?", default=None,
                        help="optional: one folder or one item file to use instead")
    parser.add_argument("out", nargs="?", default=None, help="output folder (default: extracted)")
    parser.add_argument("--out", dest="out_option", default=None, help="output folder")
    parser.add_argument("--obj", action="store_true", help="write each model as .obj")
    parser.add_argument("--only", action="append", default=[], metavar="ID|NAME",
                        help="extract only ids or names containing this (repeatable)")
    parser.add_argument("--limit", type=int, default=0, help="stop after N items")
    parser.add_argument("--no-icons", action="store_true", help="do not copy icons")
    parser.add_argument("--root", action="append", default=[], help="search here (repeatable)")
    parser.add_argument("--mesh-dir", help="directory for the reader modules")
    parser.add_argument("--tint", default=None, metavar="MODE",
                        help="the mp team-colour mask: item (default: the item's"
                             " own mask, and a blank slot means nothing tints),"
                             " full, derived, or a black-and-white PNG to author one")
    parser.add_argument("--detail", default=None, metavar="MODE",
                        help="the detail map: 'derived' from the item's own base map,"
                             " or a .png of your own; written as <item> detail and"
                             " masked by the multipurpose map's red channel")
    parser.add_argument("--shine", default=None, metavar="MODE",
                        help="the specular/reflection mask (multipurpose blue):"
                             " 'derived' from the base map, a .png, or 'off'")
    parser.add_argument("--glow", default=None, metavar="PNG",
                        help="the self-illumination mask (multipurpose green):"
                             " a .png, white = lights up")
    parser.add_argument("--detail-mask", dest="detail_mask", default=None,
                        metavar="PNG",
                        help="where that detail shows: white = detail. Default is the"
                             " texels the item paints (or the detail art's own coverage)")
    parser.add_argument("--export", default=None, metavar="GLB",
                        help="an avatar export (MyAvatar.glb): the mesh it carries"
                             " keeps that file's own coordinates and sheet. Found"
                             " beside the items when not given")
    args = parser.parse_args(argv)
    if args.export is None:
        # The export is how the item looks in the avatar's own file, and a
        # .bat run has it beside the items already (the rigging pass reads the
        # same file for the head). Found, not assumed: a run with no export
        # extracts exactly what the container holds, as every version before it.
        folders = list(args.root)
        if args.source:
            folders.append(args.source if os.path.isdir(args.source)
                           else os.path.dirname(os.path.abspath(args.source)))
        for folder in folders:
            if not folder or not os.path.isdir(folder):
                continue
            for name in ("MyAvatar_arms_down.glb", "MyAvatar.glb"):
                candidate = os.path.join(folder, name)
                if os.path.exists(candidate):
                    args.export = candidate
                    print("the avatar's own export is beside the items (%s), so the"
                          " item it carries keeps that export's coordinates and"
                          " sheet" % name)
                    break
            if args.export:
                break
    global TINT_MODE, DETAIL_MODE, DETAIL_MASK, SHINE_MODE, GLOW_MASK
    if args.tint is not None:
        TINT_MODE = args.tint
    if args.detail is not None:
        DETAIL_MODE = args.detail
    if args.detail_mask is not None:
        DETAIL_MASK = args.detail_mask
    if args.shine is not None:
        SHINE_MODE = None if args.shine.strip().lower() in ("off", "none") else args.shine
    if args.glow is not None:
        GLOW_MASK = args.glow

    out = args.out_option or args.out or "extracted"

    if args.source:
        sources = [args.source]
        searched = []
    else:
        # A Windows folder ending in \ hands "...folder\" through as
        # ...folder" because the backslash escapes the closing quote, so a
        # stray quote can arrive here. Drop it rather than searching nowhere.
        searched = []
        seen = set()
        for root in (args.root or default_roots()):
            root = os.path.abspath(str(root).strip().strip('"'))
            key = os.path.normcase(root)
            if key not in seen:
                seen.add(key)
                searched.append(root)
        print("Looking for avatar items in:")
        for root in searched:
            print("  %s%s" % (root, "" if os.path.isdir(root) else "  (no such folder)"))
        sources = find_sources(searched)
        if not sources:
            print("")
            print("Nothing found. That folder holds no closet_index.tsv and no")
            print(".bin/.asset item files.")
            print("Put the items in that folder and run again.")
            for root in searched:
                if not os.path.isdir(root):
                    continue
                try:
                    names = sorted(n for n in os.listdir(root)
                                   if os.path.isfile(os.path.join(root, n)))
                except OSError:
                    continue
                if names:
                    print("")
                    print("It does hold these files, though:")
                    for name in names[:12]:
                        print("    %s" % name)
            return 4
        print("")
        print("Found %d item source%s:" % (len(sources), "" if len(sources) == 1 else "s"))
        for source in sources:
            print("  %s  (%s)" % (source, describe_source(source)))
        print("")

    mesh = load_mesh(args.mesh_dir)
    # Everything goes straight into the one folder: no items\, no icons\.
    items_dir = icons_dir = out
    os.makedirs(out, exist_ok=True)

    records = []
    failures = []
    not_avatar = 0
    seen_ids = set()
    seen_models = set()
    used_stems = set()
    parsed = icons = obj_files = skipped = textures = colour_tables = 0

    # The numbering runs across the whole run, so two unnamed items in two
    # different folders cannot both become extracted1.
    unnamed = fallback_names()
    for source in sources:
        entries = collect(source, unnamed)
        if not entries:
            print("  %s holds nothing to extract, skipping" % source)
            continue
        # Containers first. When a folder holds both a wrapped item and the
        # bare model block it contains (asset_v2.bin and asset.bin), the
        # wrapped one is the richer record and wins; the bare copy is skipped.
        entries = sorted(entries, key=lambda entry: 0 if wrapped(entry[4]) else 1)
        for item_id, categories, bodies, name, path in entries:
            if not wanted(item_id, name, args.only):
                continue
            if args.limit and len(records) >= args.limit:
                break
            if item_id in seen_ids:
                skipped += 1
                continue
            seen_ids.add(item_id)

            if not os.path.exists(path):
                failures.append((item_id, "no %s" % os.path.basename(path)))
                continue
            with open(path, "rb") as handle:
                data = handle.read()

            package = None
            facts, batches = summarise(mesh, data)
            # An avatar item downloads as an Xbox 360 package: the container is
            # not the file, it is inside it, as asset.bin or asset_v2.bin.
            if not facts.get("avatar") and data[:4] in STFS_MAGIC:
                package = stfs_files(data)
                # Both revisions are in there; take the newer one, and take it
                # from the package's bytes as well as its file table, because a
                # dump's table does not always line up with its data area.
                chosen = choose_asset(mesh, data, package)
                if chosen is not None:
                    facts, batches, from_asset = chosen
                    facts["bytes"] = len(data)
                    facts["package"] = True
                    facts["asset_from"] = from_asset
                else:
                    asset = pick_asset(package or {})
                    facts["package_listing"] = package_listing(package)
                    facts["package_head"] = asset[:12].hex(" ") if asset else ""
            if package and not facts.get("texture"):
                raw = package_texture(package)
                if raw:
                    texture = mesh.texture_from_block(raw)
                    if texture:
                        facts["texture"] = texture

            # One model, one .obj: the same bytes under a second name (a bare
            # asset.bin next to asset_v2.bin) must not be written twice.
            fingerprint = facts.get("fingerprint")
            if fingerprint:
                # Two formats of one item sit in the same folder (asset.bin and
                # asset_v2.bin) and must not be written twice. Two items in
                # different folders can hold the same model and still be two
                # items - two colour variants of one garment do exactly that -
                # so the folder is part of what is compared. Comparing the model
                # bytes alone dropped the second item without a word.
                key = (os.path.abspath(source), fingerprint)
                if key in seen_models:
                    skipped += 1
                    continue
                seen_models.add(key)
            # Block 7 is the CustomColorTable. Whether the item it belongs to
            # was a team-colour item is not written anywhere in the file: a table
            # can hold a full palette or a single placeholder entry, and the
            # marketplace sold items both ways. So nothing here decides it. What
            # the item holds is recorded, and every item gets the texture for a
            # fixed colour and the mask for a team colour; the person building
            # the map picks.
            block_ids = {block["id"] for block in facts["blocks"]}
            swatch_count = sum(len(table.get("colours") or [])
                               for table in (facts.get("colours") or []))
            title, title_source = item_title(name, path, item_id)
            # One name for every file the item writes: its title. Nothing else
            # names it - not the folder it arrived in, not a file left beside
            # it - because a name whose source cannot be seen is a rename. A
            # container's GUID is not a name either, so an item no title names
            # is called extracted, numbered only when the run holds more than
            # one such item.
            if title:
                stem = safe_folder(title)
            elif looks_like_container_name(item_id or ""):
                stem = unnamed_name({name.lower() for name in used_stems})
            else:
                stem = item_id
            stem = stem or item_id
            if stem.lower() in used_stems:
                stem = item_id
            if stem.lower() in used_stems:
                stem = "%s %s" % (item_id, len(used_stems) + 1)
            used_stems.add(stem.lower())
            record = {
                "id": item_id,
                "name": name or "",
                "title": title,
                "title_source": title_source,
                # The one name every file and folder for this item uses: its
                # title, or extractedN when the container titles nothing.
                "stem": stem,
                "categories": categories,
                "bodies": bodies,
                "file": os.path.basename(path),
                "source": os.path.dirname(path) or ".",
                "bytes": facts["bytes"],
                "blocks": facts["blocks"],
                "avatar_content": facts["avatar"],
                "bare_model": facts.get("bare", False),
                "colour_table": {"present": 7 in block_ids,
                                 "swatches": swatch_count},
                "model": facts["model"],
                "icon": None,
                "obj": None,
                "mtl": None,
                "texture": None,
            }

            # The icon is read before anything is written: a textureless item's
            # own picture is the only colour it has, and the base map further
            # down is painted from it.
            icon_png = None if args.no_icons else item_icon(
                path, item_id, package, data)
            facts["icon_colour"] = icon_colour(read_png(icon_png))

            # The export's own coordinates and sheet, before the .obj is written
            # and before any mask is resampled: the model, its paint and the
            # masks that sit on it then all read one layout. The item's own
            # geometry is not touched - only the coordinates its points carry.
            if batches and facts.get("texture") and args.export:
                painted = export_paint(batches, facts["texture"], args.export)
                if painted:
                    facts["export_paint"] = painted
                    facts["texture_source"] = (
                        "%s, the atlas the export itself binds (%dx%d),"
                        " written %dx%d"
                        % ((painted["file"],) + painted["source"]
                           + painted["atlas"]))
                    print("  %s: %s carries this item's mesh point for point, so"
                          " its %d coordinate(s) and sheet are the export's own"
                          " - u %.4f..%.4f v %.4f..%.4f"
                          % ((item_id, painted["file"], painted["points"])
                             + painted["range"]))

            if batches:
                parsed += 1
                if args.obj:
                    target = os.path.join(items_dir, stem + ".obj")
                    # Retail items are already y-up: feet at y = 0, head near 1.6.
                    material = stem + ".mtl"
                    # The material always names an image. Importers drop a bare
                    # Kd often enough that a colour carried only in the .mtl goes
                    # missing, so an item with no texture gets its own colour as
                    # an image instead - which is also Halo CE's bitmap source.
                    map_name = ("%s base map.png" % stem if facts.get("texture")
                                else "%s colour.png" % stem)
                    # Taken before write_obj, which regroups the UVs in place into
                    # one list per set - read afterwards, this indexes the wrong
                    # thing and carries the wrong coordinates.
                    extra_uv = extra_uv_sets(batches)
                    # One colour per batch. Armour, skin and gear are separate
                    # batches, so a model whose parts differ keeps them apart
                    # instead of arriving as a single flat colour.
                    fallback = item_colour(facts.get("colours") or [],
                                           facts.get("icon_colour"))
                    batch_colours = []
                    for batch in batches:
                        own = batch_colour(batch)
                        batch_colours.append(
                            tuple(int(round(channel * 255.0)) for channel in own)
                            if own else fallback)
                    unique = []
                    for rgb in batch_colours:
                        if rgb not in unique:
                            unique.append(rgb)
                    maps = None
                    if len(unique) > 1:
                        # Distinct parts, distinct colours: each needs its own
                        # flat image, because one map_Kd paints them all alike.
                        maps = []
                        for rgb in batch_colours:
                            name = ("%s colour %02X%02X%02X.png"
                                    % (stem, rgb[0], rgb[1], rgb[2]))
                            image_path = os.path.join(items_dir, name)
                            if not os.path.exists(image_path):
                                write_png(image_path,
                                          (bytes(rgb) + b"\xff") * (64 * 64), 64, 64)
                            maps.append(name)
                        record["part_colours"] = ["#%02X%02X%02X" % rgb
                                                  for rgb in batch_colours]
                    mesh.write_obj(target, batches, up_axis="y", material=material)
                    mesh.write_mtl(os.path.join(items_dir, material), batches,
                                   map_name=map_name, colours=batch_colours, maps=maps)
                    record["obj"] = "%s.obj" % stem
                    record["mtl"] = "%s" % material
                    obj_files += 1
                    # An OBJ cannot hold a second UV set; the Blender file can,
                    # so the extra sets travel beside it rather than being lost.
                    if extra_uv:
                        record["uv_sets"] = extra_uv
            else:
                reason = facts["model"].get("error", "unknown")
                if reason == NOT_AVATAR:
                    not_avatar += 1
                failures.append((item_id, reason))
                print("  %s: blocks %s"
                      % (item_id, " ".join(str(b["id"]) for b in facts["blocks"]) or "none"))
                if facts.get("package_listing"):
                    print("  %s is a package holding: %s"
                          % (item_id, ", ".join(facts["package_listing"])))
                elif facts.get("package_head"):
                    print("  %s: package read, its asset starts %s"
                          % (item_id, facts["package_head"]))

            if icon_png:
                with open(os.path.join(icons_dir, stem + ".png"), "wb") as handle:
                    handle.write(icon_png)
                record["icon"] = "%s.png" % stem
                icons += 1

            texture = facts.get("texture")
            if texture:
                base = os.path.join(out, "%s base map" % stem)
                write_png(base + ".png", texture["rgba"], texture["width"], texture["height"])
                write_tga(base + ".tga", texture["rgba"], texture["width"], texture["height"])
                write_tiff(base + ".tif", texture["rgba"], texture["width"], texture["height"])
                record["texture"] = {
                    "png": "%s base map.png" % stem,
                    "tga": "%s base map.tga" % stem,
                    "tif": "%s base map.tif" % stem,
                    "width": texture["width"],
                    "height": texture["height"],
                    "format": (texture.get("format_label")
                               or ("DXT5" if texture["format"] == 0x14
                                   else "DXT1")),
                    "bytes": texture["pixels"],
                    "block": facts.get("texture_block"),
                }
                textures += 1
            elif facts["blocks"]:
                print("  %s: blocks %s, no texture in any of them"
                      % (item_id, " ".join(str(b["id"]) for b in facts["blocks"])))
                for block in facts["blocks"]:
                    print("      id %-4s %8s bytes, starts %s"
                          % (block["id"], block["size"], block.get("head", "")))

            if not texture:
                # No pixels anywhere in the item - which is every garment: they
                # declare texture slots and ship none. Its own colour is written
                # as a real image so the material survives import, and so Halo CE
                # has a .tif to build a bitmap from. Flat, 64x64, the same colour
                # in all three formats.
                rgb = item_colour(facts.get("colours") or [],
                                  facts.get("icon_colour"))
                rgba = (bytes(rgb) + b"\xff") * (64 * 64)
                flat = os.path.join(out, "%s colour" % stem)
                write_png(flat + ".png", rgba, 64, 64)
                write_tga(flat + ".tga", rgba, 64, 64)
                write_tiff(flat + ".tif", rgba, 64, 64)
                record["colour_image"] = {
                    "png": "%s colour.png" % stem,
                    "tga": "%s colour.tga" % stem,
                    "tif": "%s colour.tif" % stem,
                    "hex": "#%02X%02X%02X" % tuple(rgb),
                    "source": ("the item's own icon" if facts.get("icon_colour")
                               and not (facts.get("colours") or [])
                               else "the item's colour table"
                               if facts.get("colours") else "no colour in the file"),
                }

            # The item's other slots are textures in their own right - the tint
            # mask and the decal map - and the only way to tell a real mask from
            # a blank slot is to look at the texture it came out of. Each one is
            # written in its own colours and alpha. A slot that is one flat value
            # everywhere is blank (the Marine's 32x32 tint slot is) and is named
            # in the report instead of becoming another black image.
            slot_images = {}
            for role, key, label in ((2, "tint_texture", "tint mask"),
                                     (3, "decal_texture", "decal map")):
                slot_texture = facts.get(key)
                if not slot_texture:
                    continue
                rgba = slot_texture["rgba"]
                # A slot whose channels vary by less than 8 is blank in the way
                # that matters: a 32x32 tint map with one texel at 1 and the rest
                # at 0 is not a mask, and writing it makes another black image.
                entry = {"role": role, "slot": slot_texture.get("slot"),
                         "name": label, "width": slot_texture["width"],
                         "height": slot_texture["height"],
                         "blank": texture_flat(slot_texture)}
                if not entry["blank"]:
                    # Named after the slot the material binds it as, not its
                    # index in the texture table: the same texture is "material
                    # id 3" to the shader and "table slot 2" to the table, and
                    # a file called "slot 2 decal map" read as though id 2 were
                    # the decal. The report carries both numbers.
                    name = "%s %s" % (stem, label)
                    base_name = os.path.join(out, name)
                    write_png(base_name + ".png", rgba, entry["width"], entry["height"])
                    write_tga(base_name + ".tga", rgba, entry["width"], entry["height"])
                    write_tiff(base_name + ".tif", rgba, entry["width"], entry["height"])
                    entry["png"] = name + ".png"
                    entry["tga"] = name + ".tga"
                    entry["tif"] = name + ".tif"
                slot_images[key] = entry
            facts["slot_images"] = slot_images

            # Halo's model shader packs four greyscale masks into one bitmap.
            # The Gearbox port - Halo PC, Custom Edition, and the HEK that
            # builds their bitmaps - keeps them in this order, which is not the
            # order the original Xbox used:
            #
            #            red      green             blue      alpha
            #   Halo CE  detail   self-illumination specular  colour change
            #   Xbox     specular self-illumination colour... detail
            #
            # Colour change is the team colour, and only the item's tint mask
            # says which parts take it - see the block below. Shiny and glowing
            # parts are equally unstated, so specular and self-illumination are
            # zero - matte and unlit - rather than invented.
            # The shader samples these in the base map's texture space, so a mask
            # that is carried in from another UV set follows the geometry and
            # lands on the bases the item painted.
            # Every mask is written at the size of the base map it masks: one
            # mask texel per base-map texel, the same layout at the same
            # resolution, so the mask and the map it belongs to can be put side
            # by side and read against each other. Fixed sizes were wrong twice
            # over - a 1024 PNG and a 256 .tga/.tif beside a map that is neither
            # - so nothing in the mask lined up with the texture it describes,
            # and a mask that does not line up is not a mask anybody can check.
            # With no base map there is nothing to match, so it falls back to
            # 256.
            picture = facts.get("texture")
            map_size = 0
            if picture:
                map_size = min(int(picture.get("width") or 0),
                               int(picture.get("height") or 0))
            png_size = small_size = map_size or 256
            # The decal is part of the item's look, and Halo CE's shader_model
            # has one colour layer: at run time there is nothing to blend with,
            # so the blend has to be a picture - decal.rgb by decal.a, the rule
            # both readers of this format use. It goes onto a COPY of the base
            # map, and the item's own map is left exactly as it came: the two
            # files are written in all three formats and carried into every
            # folder, so the plain suit and the suit with its decal sit side by
            # side wherever the item is opened, and the shader is pointed at
            # whichever of them is wanted.
            # Which UV set it is read in is answered by its pixels, the same way
            # the tint mask's is (decal_uv_set): the Marine's decal is painted
            # in the base map's layout whatever its material record says.
            decal = facts.get("decal_texture")
            overlay = None
            # The export's atlas is the finished colour the avatar draws, with
            # the item's second slot already composed into it. The slot's own
            # art is painted in the container's 256x128 layout, which the
            # export's coordinates no longer name: blending it again would land
            # its panels on other panels (measured on v343: 68.2% of the sheet
            # changed, and the chest and neck read wrong). So when the export
            # paint is taken, the atlas is bound as it comes and no blend is
            # written.
            if (picture and decal and not texture_flat(decal)
                    and not facts.get("export_paint")):
                size = max(picture["width"], picture["height"])
                layer, lit = decal_layer(mesh, batches, decal, size,
                                         picture.get("uv_set"))
                if layer and lit:
                    blended, changed = decal_overlay(
                        picture["rgba"], picture["width"], picture["height"],
                        layer, size)
                    name = os.path.join(out, "%s base map + decal" % stem)
                    write_png(name + ".png", blended, picture["width"],
                              picture["height"])
                    write_tga(name + ".tga", blended, picture["width"],
                              picture["height"])
                    write_tiff(name + ".tif", blended, picture["width"],
                               picture["height"])
                    overlay = {
                        "png": "%s base map + decal.png" % stem,
                        "tga": "%s base map + decal.tga" % stem,
                        "tif": "%s base map + decal.tif" % stem,
                        "width": picture["width"],
                        "height": picture["height"],
                        "slot": decal.get("slot"),
                        "uv_set": decal_uv_set(batches, decal,
                                               picture.get("uv_set")),
                        "base_uv_set": picture.get("uv_set"),
                        "changed": changed,
                        "texels": picture["width"] * picture["height"],
                    }
            facts["decal_overlay"] = overlay
            # A team colour comes from the item's tint mask and from nowhere
            # else. The mask is the material's parameter id 2, read as
            # lerp(base, red*C1 + green*C2 + blue*C3, alpha): red, green and blue
            # pick which of the player's three custom colours a texel takes, and
            # alpha is how much of it shows. Id 3 is a decal - artwork blended
            # over the base map by its own alpha, a tee's logo - and no item says
            # a decal is tintable. The Marine armour's tint slot is a blank
            # 32x32, so it states no team colour at all: its colours come from
            # the player's description at run time, which a Halo CE bitmap cannot
            # hold, and tinting the suit from the decal was a guess.
            tint_texture = item_tint(facts)
            if TINT_MODE != "item":
                big, small, source = authored_tint(TINT_MODE, picture, png_size,
                                                   small_size, mesh, batches)
            elif tint_texture:
                channel = tint_channel(tint_texture)
                base_uv_set = (picture or {}).get("uv_set")
                if channel == 3:
                    # The item's own amount, carried into the space the shader
                    # samples it in - not derived from geometry.
                    big = mask_bytes(mesh, batches, tint_texture, 3, png_size,
                                     base_uv_set)
                    small = mask_bytes(mesh, batches, tint_texture, 3, small_size,
                                       base_uv_set)
                    source = ("the item's own tint mask, slot %s, %dx%d, alpha - the"
                              " amount that takes a colour; its red, green and blue"
                              " pick which of the player's three"
                              % (tint_texture.get("slot"), tint_texture["width"],
                                 tint_texture["height"]))
                    own_uv_set = tint_texture.get("uv_set")
                    if (own_uv_set is not None and base_uv_set is not None
                            and own_uv_set != base_uv_set):
                        here = mask_reach(batches, tint_texture, 3, base_uv_set)
                        there = mask_reach(batches, tint_texture, 3, own_uv_set)
                        if there > here * 1.5:
                            source += (", carried from UV set %d into UV set %d, the"
                                       " set the base map samples"
                                       % (own_uv_set, base_uv_set))
                        else:
                            source += (", read in UV set %d, the set the base map"
                                       " samples: its pixels cover %d%% of the body"
                                       " there against %d%% in its own set %d"
                                       % (base_uv_set, round(here * 100),
                                          round(there * 100), own_uv_set))
                else:
                    # A flat alpha: the item marked whole regions with a colour
                    # weight instead, so every marked texel tints.
                    big = tint_amount(tint_texture, png_size)
                    small = tint_amount(tint_texture, small_size)
                    source = ("the item's own tint mask, slot %s, %dx%d: its alpha"
                              " is flat, so every texel with any colour weight"
                              " takes the team colour"
                              % (tint_texture.get("slot"), tint_texture["width"],
                                 tint_texture["height"]))
            else:
                # The item says nothing tints: its tint slot is blank and it
                # carries no colour table. Nothing is invented to fill that in -
                # a mask is what the item states, and a guess about which texels
                # should take a colour is still a guess. An authored mask (a
                # black-and-white PNG, --tint full or derived) is the only way
                # one appears.
                big = bytes(png_size * png_size)
                small = bytes(small_size * small_size)
                source = ("none - the item states no colour change: it has no tint"
                          " mask and no colour table, so its mask is empty and"
                          " nothing tints (a tint mask image, --tint full or --tint"
                          " derived authors one)")
            painted = sum(1 for value in big if value)
            if not painted and TINT_MODE == "item" and "states no colour change" not in source:
                # A tint slot can hold a decoy that paints nothing. Say what the
                # bytes come to, rather than where they were read from.
                source = ("none - the item states no colour change: the mask its"
                          " own slot carries is empty, so nothing tints (a tint"
                          " mask image, --tint full or --tint derived authors"
                          " one)")
            facts["mask_source"] = source
            facts["mask_coverage"] = round(painted / float(png_size * png_size), 4)

            def mask_with(channel, size, data, show=False):
                """One mask byte a texel in `channel`, the others zero.

                When the mask lives in alpha, `show` also paints it into red,
                green and blue so a viewer that draws colour and ignores alpha
                shows the mask rather than a black square. Alpha keeps it either
                way; the channel the shader reads is never moved.
                """
                packed = bytearray(size * size * 4)
                packed[channel::4] = data
                if show and channel == 3:
                    for index in (0, 1, 2):
                        packed[index::4] = data
                return bytes(packed)

            def write_mask(path_base, channel, tif_show=False):
                """The mask in every format: .png and .tga show it, the .tif is
                the file tool.exe compiles and carries the channel alone."""
                write_png(path_base + ".png",
                          mask_with(channel, png_size, big, True),
                          png_size, png_size)
                write_tga(path_base + ".tga",
                          mask_with(channel, small_size, small, True),
                          small_size, small_size)
                write_tiff(path_base + ".tif",
                           mask_with(channel, small_size, small, tif_show),
                           small_size, small_size)

            mask = os.path.join(out, "%s change colour" % stem)
            # This one is a reference mask, not the bitmap the shader samples
            # (the multipurpose map is), so all three formats show it.
            write_mask(mask, 3, tif_show=True)
            record["change_colour"] = {
                "png": "%s change colour.png" % stem,
                "tga": "%s change colour.tga" % stem,
                "tif": "%s change colour.tif" % stem,
                "channel": "alpha of the multipurpose map on Halo CE, "
                           "blue on the original Xbox",
                "meaning": "white = takes the team colour",
                "png_size": png_size,
                "tga_tif_size": small_size,
                "source": source,
                "coverage": round(painted / float(png_size * png_size), 3),
            }
            # The detail map, and the red channel that shows it. Halo CE's
            # detail mask is the multipurpose map's RED channel: Guerilla labels
            # that slot "alpha" because the Xbox kept the detail mask there, and
            # the label was never corrected for the port. A detail map with
            # nothing painted in red is invisible however the shader is set.
            detail_art = None
            detail_mask_small = None
            detail_note = None
            if DETAIL_MODE:
                if DETAIL_MODE == "derived" and picture:
                    art, derived_mask = derived_detail(picture, small_size)
                    detail_art = art
                    detail_mask_small = (mask_from_image(DETAIL_MASK, small_size)
                                         if DETAIL_MASK else derived_mask)
                    detail_note = ("derived from the item's own base map - its"
                                   " luminance against a blurred copy of itself, on"
                                   " the texels the item paints: a rule, not art"
                                   " the item shipped")
                elif DETAIL_MODE != "derived":
                    got = detail_image(DETAIL_MODE, small_size)
                    if got:
                        detail_art = got[0]
                        detail_mask_small = (mask_from_image(DETAIL_MASK, small_size)
                                             if DETAIL_MASK else
                                             (mask_from_coverage(picture, small_size)
                                              if picture else
                                              bytes([255]) * (small_size * small_size)))
                        detail_note = ("authored from %s" % os.path.basename(DETAIL_MODE))
                if detail_art is None:
                    detail_note = ("none - %s could not be read as a detail map, so"
                                   " the shader gets no detail" % DETAIL_MODE)
            if detail_art:
                name = os.path.join(out, "%s detail" % stem)
                write_png(name + ".png", detail_art, small_size, small_size)
                write_tga(name + ".tga", detail_art, small_size, small_size)
                write_tiff(name + ".tif", detail_art, small_size, small_size)
            facts["detail_map"] = record["detail_map"] = {
                "png": "%s detail.png" % stem if detail_art else None,
                "tga": "%s detail.tga" % stem if detail_art else None,
                "tif": "%s detail.tif" % stem if detail_art else None,
                "size": small_size,
                "mask": "multipurpose map red channel (Halo CE / Gearbox order)",
                "mask_source": ("authored from %s" % os.path.basename(DETAIL_MASK)
                                if DETAIL_MASK else
                                "the item's painted texels" if DETAIL_MODE == "derived"
                                else "the detail art's own coverage"),
                "source": detail_note,
            }

            # The other two channels. Blue is the specular/reflection mask - the
            # armour's shine, with a cube map showing through it - and green is
            # self-illumination, the lights. Halo's armour has both; nothing the
            # build reads out of an avatar item's slots is either as a mask, so
            # they are authored or derived and the report says which.
            shine_small = None
            glow_small = None
            shine_note = None
            glow_note = None
            if SHINE_MODE:
                if SHINE_MODE == "derived" and picture:
                    items_flat = flat_map(picture)
                    shine_small = derived_shine(picture, small_size)
                    if items_flat:
                        shine_note = ("derived from the base map: it is one flat"
                                      " colour, so the whole body is plate and"
                                      " reflects - a rule, not the item's own"
                                      " data")
                    else:
                        shine_note = ("derived from the base map: the green metal"
                                      " plate reflects - the black parts, skin"
                                      " and cloth do not - a rule, not the"
                                      " item's own data")
                else:
                    shine_small = mask_from_image(SHINE_MODE, small_size)
                    shine_note = ("authored from %s" % os.path.basename(SHINE_MODE)
                                  if shine_small else
                                  "none - %s could not be read" % SHINE_MODE)
            if GLOW_MASK:
                glow_small = mask_from_image(GLOW_MASK, small_size)
                glow_note = ("authored from %s: white lights up"
                             % os.path.basename(GLOW_MASK) if glow_small else
                             "none - %s could not be read" % GLOW_MASK)
            for suffix, data, what in (("specular", shine_small, shine_note),
                                       ("self-illumination", glow_small, glow_note)):
                if not data:
                    continue
                name = os.path.join(out, "%s %s" % (stem, suffix))
                shown = bytearray(len(data) * 4)
                shown[0::4] = data
                shown[1::4] = data
                shown[2::4] = data
                shown[3::4] = bytes([255]) * len(data)
                write_png(name + ".png", bytes(shown), small_size, small_size)
                write_tga(name + ".tga", bytes(shown), small_size, small_size)
                write_tiff(name + ".tif", bytes(shown), small_size, small_size)
            facts["shine"] = {"mask": bool(shine_small), "source": shine_note}
            facts["glow"] = {"mask": bool(glow_small), "source": glow_note}

            multipurpose = os.path.join(out, "%s multipurpose" % stem)
            if detail_mask_small is None and shine_small is None and glow_small is None:
                write_mask(multipurpose, 3)
            else:
                big_detail = (stretch(detail_mask_small, small_size, png_size)
                              if detail_mask_small else None)
                big_shine = (stretch(shine_small, small_size, png_size)
                             if shine_small else None)
                big_glow = (stretch(glow_small, small_size, png_size)
                            if glow_small else None)
                write_png(multipurpose + ".png",
                          packed_multipurpose(big_detail, big, png_size,
                                              big_glow, big_shine),
                          png_size, png_size)
                packed = packed_multipurpose(detail_mask_small, small, small_size,
                                             glow_small, shine_small)
                write_tga(multipurpose + ".tga", packed, small_size, small_size)
                write_tiff(multipurpose + ".tif", packed, small_size, small_size)
            record["multipurpose"] = {
                "png": "%s multipurpose.png" % stem,
                "tga": "%s multipurpose.tga" % stem,
                "tif": "%s multipurpose.tif" % stem,
                "channels": "Halo CE: red detail, green self-illumination, "
                            "blue specular, alpha colour change",
                "xbox_order": "red specular, green self-illumination, "
                              "blue colour change, alpha detail",
                "png_size": png_size,
                "tga_tif_size": small_size,
                "painted": ("the item's own UV layout, with the detail mask in red"
                            if detail_mask_small is not None
                            else "the item's own UV layout"),
                "coverage": round(painted / float(png_size * png_size), 3),
            }
            # The multiplayer base map. Halo CE multiplies the base map by the
            # change colour, so the team colour can only come through clean where
            # the map is white. The masked texels are taken to white (grey mask,
            # partial mixture) and the rest is left exactly as the item painted
            # it: same model, same shader, a map whose tinted areas are the
            # player's colour instead of the colour times the suit.
            if painted and picture:
                team = team_colour_base(picture["rgba"], picture["width"],
                                        picture["height"], small, small_size)
                name = os.path.join(out, "%s base map (team colour)" % stem)
                write_png(name + ".png", team, picture["width"], picture["height"])
                write_tga(name + ".tga", team, picture["width"], picture["height"])
                write_tiff(name + ".tif", team, picture["width"], picture["height"])
                facts["team_colour_base"] = record["team_colour_base"] = {
                    "png": "%s base map (team colour).png" % stem,
                    "tga": "%s base map (team colour).tga" % stem,
                    "tif": "%s base map (team colour).tif" % stem,
                    "white": round(painted / float(png_size * png_size), 3),
                    "why": ("Halo CE multiplies the base map by the change colour,"
                            " so the tinted texels are taken to white: the team"
                            " colour is then the colour, not the colour times"
                            " the suit's own paint"),
                }
            record["slot_textures"] = facts.get("slot_images") or {}

            # Every item says what its colours are: a chip card and a hex list
            # when the container carries a table, and a note when it does not.
            tables = facts.get("colours") or []
            sheets = []
            for index, table in enumerate(tables):
                colours = table_colours(table)
                if not colours:
                    continue
                name = "colour_%02d.png" % index
                write_swatches(os.path.join(out, name), swatch_colours(table))
                sheets.append(name)
            text_name = "%s_colours.txt" % stem
            write_colours(os.path.join(out, text_name), stem,
                          os.path.basename(path), tables)
            record["colours"] = {
                "png": sheets,
                "txt": text_name,
                "tables": [
                    {"count": table["count"],
                     "palette": bool(table["colours"]),
                     "hex": ["#%02X%02X%02X" % tuple(rgb)
                             for rgb in swatch_colours(table)]}
                    for table in tables],
            }
            colour_tables += len(tables)

            # Every block is read. The model and the colour table become files;
            # the metadata and shape blocks become facts, in the report and the
            # catalogue; a block this build does not know is named there with
            # its size. None of them is dumped as a file - a bag of raw bytes is
            # not something anyone opening the item can use, and it was never
            # anything but a copy of bytes the container still has.
            for ident, body, _count in facts.get("block_data") or []:
                if ident in (3, 7):
                    continue
                why = "no reader for this block"
                try:
                    if ident in (6, 8):
                        facts["metadata"] = mesh.read_metadata(
                            body, versioned=(ident == 8))
                        record["metadata"] = facts["metadata"]
                        continue
                    if ident == 4:
                        facts["shape"] = mesh.read_shape_overrides(body)
                        record["shape"] = facts["shape"]
                        continue
                    if ident == 5:
                        facts["skeleton"] = mesh.read_skeleton(body)
                        record["skeleton"] = facts["skeleton"]
                        continue
                except Exception as exc:
                    why = str(exc)
                facts.setdefault("unread", []).append(
                    {"block": ident,
                     "name": mesh.BLOCK_NAMES.get(ident, "unknown"),
                     "bytes": len(body), "why": why})

            write_report(os.path.join(out, "report.txt"), stem,
                         os.path.basename(path), facts.get("bytes") or 0,
                         facts, batches, texture, tables)
            records.append(record)
            if len(records) % 500 == 0:
                print("  %d items..." % len(records))

    # One pass at the end: every file exists by now, so the item's folder can be
    # sorted for the program the person opening it uses, and the catalogue can
    # say where each file actually is.
    # data\<item>\ is named from the item's stem, the same name its .obj, its
    # bitmaps and the rigging pass's models\ and animations\ folders use. It is
    # not the id: an item whose title comes from its package has a hex GUID for
    # an id, and naming the bitmap folders by that put a second data\<GUID>\
    # beside the item's own, splitting one item across two folders.
    organise(out, [record["stem"] for record in records if record.get("stem")])
    for record in records:
        for key in ("obj", "mtl"):
            if record.get(key):
                record[key] = MAX_DIR + "/" + record[key]
        for key in ("multipurpose", "change_colour"):
            paths = record.get(key)
            if not isinstance(paths, dict):
                continue
            for kind in ("png", "tga"):
                if paths.get(kind):
                    paths[kind] = MAX_DIR + "/" + paths[kind]
            tif = paths.get("tif")
            if tif:
                orders = mask_orders(tif)
                paths["tif"] = HEK_DIR + "/%s/data/%s" % (orders[0], tif)
                for order in orders[1:]:
                    paths["tif_%s" % order] = HEK_DIR + "/%s/data/%s" % (order, tif)
        for image in (record.get("slot_textures") or {}).values():
            if not isinstance(image, dict):
                continue
            for kind in ("png", "tga"):
                if image.get(kind):
                    image[kind] = MAX_DIR + "/" + image[kind]
            tif = image.get("tif")
            if tif:
                orders = mask_orders(tif)
                image["tif"] = HEK_DIR + "/%s/data/%s" % (orders[0], tif)
                for order in orders[1:]:
                    image["tif_%s" % order] = HEK_DIR + "/%s/data/%s" % (order, tif)

    out = titled_out(out, records)
    catalogue = {
        "searched": searched,
        "sources": [os.path.abspath(source) for source in sources],
        "items": records,
    }
    target = os.path.join(out, "catalogue.json")
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(catalogue, handle, indent=1)

    print("")
    print("%d items written to %s" % (len(records), target))
    print("  folder: %s" % os.path.abspath(out))
    print("  %d models parse, %d icons copied, %d .obj files, %d base maps, "
          "%d colour tables" % (parsed, icons, obj_files, textures, colour_tables))
    if skipped:
        print("  %d duplicates skipped (same id or same model)" % skipped)
    swatches = sum(record.get("colour_table", {}).get("swatches", 0)
                   for record in records)
    if records:
        print("  colour tables are not classified: every item gets a texture for")
        print("  a fixed colour and a mask for a team colour, %d swatch(es) found"
              % swatches)
    if failures:
        print("  %d did not parse:" % len(failures))
        for item_id, reason in failures[:10]:
            print("    %s  %s" % (item_id, reason))
        if len(failures) > 10:
            print("    ... and %d more" % (len(failures) - 10))
    if not parsed and failures and not_avatar == len(failures):
        print("")
        print(NOT_AVATAR)
    # The .bat asks where the files ended up, so it can rig them there.
    state = globals().get("__state__")
    if isinstance(state, dict):
        state["out"] = os.path.abspath(out)
    return 0 if parsed else 3


if __name__ == "__main__":
    sys.exit(main())
