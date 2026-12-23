"""Say why a surface draws white, from the tags that are actually on disk.

Usage: py -3 check_shaders.py [output-folder] [kit-folder]

tool.exe matches a .jms material name against the *name* of a shader tag
anywhere under tags\\, and a material nothing answers is not an error: Tool
writes an empty shader under that name and bakes the reference into the model,
and an empty shader has no base map, so the surface draws white. That white
surface is never the texture and never the mesh - the .jms names the material,
the faces ride a node, the UVs cover the sheet and the sheet compiles. It is one
of three things, and this says which:

  * no shader_model tag answers the material's name (or one answers only
    under another shader type, or with a different spelling);
  * the tag answers but has no base map set in it, or its base map names a
    bitmap tag that is not there;
  * the tags are right but the model tag or the .map was built before them.

Nothing here writes anything.
"""
import os
import re
import sys

SHADER_MODEL = "shader_model"


def find_kit(out):
    """The folder holding tool.exe: saved beside the output, or one near it."""
    saved = os.path.join(out, "hek_path.txt")
    if os.path.exists(saved):
        kit = read_text(saved).strip()
        if kit and os.path.exists(os.path.join(kit, "tool.exe")):
            return kit
    bases = [out, os.path.dirname(out), os.path.dirname(os.path.dirname(out))]
    for base in bases:
        if os.path.exists(os.path.join(base, "tool.exe")):
            return base
    for base in bases:
        try:
            names = sorted(os.listdir(base))
        except OSError:
            continue
        for name in names:
            path = os.path.join(base, name)
            if os.path.isdir(path) and os.path.exists(os.path.join(path, "tool.exe")):
                return path
    return None


def read_text(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def wanted(out):
    """(item, material name, bitmap tag) for every shader the build asks for."""
    rows = []
    path = os.path.join(out, "shaders to make.txt")
    if not os.path.exists(path):
        return rows
    for line in read_text(path).splitlines():
        parts = [part.strip() for part in line.split("|")]
        if len(parts) == 3 and parts[0] and parts[1]:
            rows.append(tuple(parts))
    return rows


def shader_tags(tags):
    """Every shader tag under tags\\, by lower-case name: [(type, path)]."""
    found = {}
    for root, folders, files in os.walk(tags):
        folders[:] = [name for name in folders if not name.startswith(".")]
        for name in files:
            if ".shader_" not in name.lower():
                continue
            stem, _, kind = name.rpartition(".")
            found.setdefault(stem.lower(), []).append(
                (kind.lower(), os.path.join(root, name)))
    for entries in found.values():
        # The order tool.exe finds them in: the folders under tags\ in
        # alphabetical order, and the first tag with the name is the one it
        # bakes into the model.
        entries.sort(key=lambda entry: entry[1].lower())
    return found


def bitmap_tags(tags):
    """Every bitmap under tags\\, by lower-case file name: {name: [path, ...]}.

    The same rule as a shader: the name is what is looked up, and the folder a
    player keeps it in - Halo's ``characters\\<name>\\bitmaps``, their own
    ``<name>\\characters\\...``, a mod folder - is theirs to choose.
    """
    found = {}
    for root, folders, files in os.walk(tags):
        folders[:] = [name for name in folders if not name.startswith(".")]
        for name in files:
            if not name.lower().endswith(".bitmap"):
                continue
            found.setdefault(name[: -len(".bitmap")].lower(), []).append(
                os.path.join(root, name))
    return found


def model_tags(tags):
    """Every model tag under tags\\, by lower-case name: {name: [path, ...]}.

    A tag path is not one folder deep. Halo's own live in tagged folders -
    ``characters\\cyborg\\cyborg.gbxmodel`` - so a model compiled into
    ``tags\\characters\\<item>\\`` is a model that exists, and looking only in
    ``tags\\<item>\\`` calls it missing. That mistake is the one that made a
    build say "nothing was compiled, on purpose" over a good model.
    """
    found = {}
    for root, folders, files in os.walk(tags):
        folders[:] = [name for name in folders if not name.startswith(".")]
        for name in files:
            if not name.lower().endswith(".gbxmodel"):
                continue
            found.setdefault(name[: -len(".gbxmodel")].lower(), []).append(
                os.path.join(root, name))
    return found


def paths_in(path):
    """Printable runs in a binary tag that look like tag paths in it."""
    with open(path, "rb") as handle:
        data = handle.read()
    seen = []
    # A tag path is a 256-byte field, and a user's own prefix makes it long:
    # "jackrabbit72380\characters\UNSC Marine Armor\bitmaps\UNSC Marine Armor face"
    # is 72 characters, so a 64-character read cut the tail off and called a base
    # map that is there missing. Read the field, not the first line of it.
    for run in re.findall(rb"[\x20-\x7e]{4,255}", data):
        text = run.decode("latin-1").strip()
        if "\\" not in text and "/" not in text:
            continue
        for ext in (".shader_model", ".bitmap", ".gbxmodel"):
            if text.lower().endswith(ext):
                text = text[: -len(ext)]
        text = text.strip("\\ ")
        if text and text not in seen:
            seen.append(text)
    return seen


def newest(folder, suffix, deep=True):
    """The newest file with that suffix under folder, or None."""
    best = None
    if not os.path.isdir(folder):
        return None
    if deep:
        walker = ((root, name) for root, _, files in os.walk(folder) for name in files)
    else:
        walker = ((folder, name) for name in os.listdir(folder))
    for root, name in walker:
        if not name.lower().endswith(suffix):
            continue
        path = os.path.join(root, name)
        try:
            stamp = os.path.getmtime(path)
        except OSError:
            continue
        if best is None or stamp > best[0]:
            best = (stamp, path)
    return best


def when(stamp):
    import time
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(stamp))


def main():
    out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.getcwd())
    rows = wanted(out)
    print("output : %s" % out)
    if not rows:
        print()
        print("There is no \"shaders to make.txt\" in that folder, so there is no")
        print("build to check. Run the extractor first - it writes that list.")
        return 2
    kit = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else find_kit(out)
    if not kit or not os.path.isdir(os.path.join(kit, "tags")):
        print()
        print("No editing kit found: no tool.exe beside the output, one folder up or")
        print("down, and nothing in hek_path.txt. Give the kit's folder as the second")
        print("argument - the one holding tool.exe, data\\ and tags\\:")
        print("  py -3 \"%s\" \"%s\" \"C:\\path\\to\\HCEEK\""
              % (os.path.basename(__file__), out))
        return 2
    tags = os.path.join(kit, "tags")
    print("kit    : %s" % kit)
    print("tags   : %s" % tags)

    found = shader_tags(tags)
    bitmaps = bitmap_tags(tags)
    print()
    print("%d shader tag(s) under tags\\" % sum(len(v) for v in found.values()))
    print("Names are looked up the way tool.exe looks them up: by name, in every")
    print("folder - tags\\, tags\\characters\\<item>\\, tags\\<your folder>\\...")

    worst = 0
    used = {}
    chosen = {}
    items = sorted({row[0] for row in rows})
    for item, name, bitmap in rows:
        print()
        print("material \"%s\"" % name)
        entries = found.get(name.lower()) or []
        models_here = [path for kind, path in entries if kind == SHADER_MODEL]
        model = models_here[0] if models_here else None
        if len(models_here) > 1:
            print("  %d shader_model tags carry this name; tool.exe takes the first"
                  " folder in alphabetical order:" % len(models_here))
            for path in models_here:
                print("    %s%s" % (path, "  <- used" if path == model else "  (ignored)"))
        if entries and model is not None and entries[0][1] != model:
            worst = max(worst, 2)
            print("  tool.exe takes the first tag of this name in alphabetical folder")
            print("  order, and that is %s (%s) - not a shader_model."
                  % (entries[0][1], entries[0][0]))
            print("  Delete or rename that tag so the shader_model is the one found.")
        if model is None:
            worst = max(worst, 2)
            if entries:
                print("  NO shader_model answers it. A tag of that name exists, but as")
                for kind, path in entries:
                    print("    %s  (%s)" % (path, kind))
                print("  the model needs a shader_model, so this surface draws white.")
            else:
                print("  NO shader_model tag of that name exists, so this surface draws")
                print("  white whatever its texture is. Names are matched exactly - the")
                print("  spaces and the capitals - so a tag called \"%s\" or" % name.split()[-1])
                print("  \"%s\" does not answer it." % name.capitalize())
                near = [key for key in found
                        if key.endswith(name.split()[-1].lower())]
                if near:
                    print("  Tags with a similar name that ARE here:")
                    for key in sorted(near)[:8]:
                        for kind, path in found[key]:
                            print("    %s  (%s)" % (path, kind))
            continue
        print("  tag: %s" % model)
        rel_model = os.path.relpath(model, tags)
        rel_win = rel_model.replace(os.sep, "\\").lower()
        if "\\fp\\shaders\\" in ("\\" + rel_win):
            worst = max(worst, 2)
            print("  ... and it sits in the fp folder's shader folder. The fp folder has")
            print("  no shader folder in this build: H1A Tool writes an empty tag there")
            print("  when a name is missing, and fp sorts before shaders, so tool.exe")
            print("  bakes this path into the gbxmodel instead of the real tag. Run the")
            print("  compile script again: it moves every tag out of tags\\<item>\\")
            print("  fp\\shaders\\ into tags\\<item>\\shaders\\ and removes that folder by")
            print("  itself, then compiles the models against the tags\\<item>\\shaders\\")
            print("  tag - the fp arms read the same shaders folder as the body.")
        rel_stem = os.path.splitext(rel_model)[0] if os.path.splitext(rel_model)[1] else rel_model
        chosen[name.lower()] = rel_stem.replace(os.sep, "\\").lower()
        # The name inside the tag file and the spelling of its file both answer
        # to the material - but tool.exe looks the shader up by the material
        # name as the .jms spells it, so a tag saved in capitals is a tag of a
        # different name to a kit that compares the spelling. Renaming the file
        # is the whole fix: same folder, same contents, lower case.
        on_disk = os.path.basename(model)
        if on_disk.lower().endswith(".shader_model"):
            on_disk = on_disk[: -len(".shader_model")]
        if on_disk != name:
            worst = max(worst, 2)
            print("  ... but its name on disk is %r, and the model asks for %r."
                  % (on_disk, name))
            print("  tool.exe finds a shader by the material name exactly as the .jms")
            print("  spells it, so a tag named in capitals can leave the model with the")
            print("  empty shader - the white surface. Rename it to")
            print("  %s.shader_model (same folder, same contents) and" % name)
            print("  compile the model again, then rebuild the map.")
        used.setdefault(item, []).append(model)
        paths = paths_in(model)
        leaf = bitmap.rsplit("\\", 1)[-1].lower()
        maps = [path for path in paths
                if "bitmaps" in path.lower() or leaf in path.lower()]
        if not maps:
            worst = max(worst, 2)
            print("  ... and it holds NO bitmap at all: it is the empty shader Tool")
            print("  wrote when the name was missing. Delete it, make the real one with")
            print("  base map = %s, and compile the model again." % bitmap)
        else:
            for path in maps[:4]:
                bitmap_tag = os.path.join(tags, path.replace("\\", os.sep) + ".bitmap")
                if os.path.exists(bitmap_tag):
                    print("  base map: %s  (there)" % path)
                    continue
                # A shader's base map is a tag PATH: the engine reads it from
                # tags\ exactly, so a bitmap of that name in the player's own
                # folder is not this tag's base map - the reference has to name
                # the folder the file is really in.
                leaf = path.rsplit("\\", 1)[-1].lower()
                found_elsewhere = bitmaps.get(leaf) or []
                worst = max(worst, 2)
                if found_elsewhere:
                    print("  base map: %s  (not at that path)" % path)
                    print("  a bitmap of that name is here: %s" % found_elsewhere[0])
                    print("  a base map is a tag path, so set it to that path - or"
                          " move the bitmap to tags\\%s." % path)
                else:
                    print("  base map: %s  (MISSING - no %s.bitmap anywhere under"
                          " tags\\)" % (path, path.rsplit("\\", 1)[-1]))
                    print("  a base map that is not there draws white, so this is it.")

    # What the compiled model tags actually point at. A gbxmodel carries the
    # shader path tool.exe baked when it compiled the model, and the game reads
    # that path - not the tag the material answers to today. H1A Tool creates a
    # missing shader inside a shaders\ folder next to the model tag it is
    # compiling, so the first-person arms (tags\<item>\fp\) can leave a
    # reference inside tags\<item>\fp\shaders\: a folder this build does not
    # ship, and one that outranks tags\<item>\shaders\ alphabetically too.
    shader_keys = {}
    for entries in found.values():
        for kind, path in entries:
            rel = os.path.relpath(path, tags)
            stem_rel = os.path.splitext(rel)[0] if os.path.splitext(rel)[1] else rel
            shader_keys[stem_rel.replace(os.sep, "\\").lower()] = path
    names_lower = sorted({row[1].lower() for row in rows})
    model_refs = []
    for root, folders, files in os.walk(tags):
        folders[:] = [name for name in folders if not name.startswith(".")]
        for name in files:
            if not name.lower().endswith(".gbxmodel"):
                continue
            path = os.path.join(root, name)
            refs = []
            for text in paths_in(path):
                low = text.lower()
                if "\\" not in text and "/" not in text:
                    continue
                if not any(material in low for material in names_lower):
                    continue
                if text not in refs:
                    refs.append(text)
            if refs:
                model_refs.append((path, refs))
    if model_refs:
        print()
        print("gbxmodel shader references:")
    for path, refs in model_refs:
        print("  %s" % path)
        for ref in refs:
            key = ref.replace("/", "\\").lower()
            target = shader_keys.get(key)
            print("    -> %s" % ref)
            material = next((m for m in names_lower if m in key), None)
            expected = chosen.get(material) if material else None
            if target is None:
                worst = max(worst, 2)
                print("       MISSING: tags\\%s.shader_model does not exist, so that" % ref)
                print("       surface draws white. Put the shader tag there (or compile")
                print("       the models again so they bake the tag that is there).")
            if "\\fp\\shaders\\" in ("\\" + key):
                worst = max(worst, 2)
                print("       IN THE FP FOLDER: tags\\%s sits inside" % ref)
                print("       the fp folder's shader folder, and the fp folder has no shader")
                print("       folder in this build. H1A Tool writes an empty tag there when a")
                print("       name is missing, and fp sorts before shaders, so tool.exe")
                print("       bakes it into the model instead of the real tag. Run the compile")
                print("       script again: it moves every tag out of tags\\<item>\\fp\\")
                print("       shaders\\ into tags\\<item>\\shaders\\, removes that folder and")
                print("       compiles the models against tags\\<item>\\shaders\\, then")
                print("       rebuild the map.")
            elif target is not None and expected and key != expected:
                worst = max(worst, 1)
                print("       a different copy than the one tool.exe finds now")
                print("       (tags\\%s.shader_model)." % expected)
                print("       Compile the models again so they bake the current tag.")

    # The two things that are right but out of date, which no amount of making
    # tags fixes: a model tag compiled before the shaders existed still carries
    # the empty reference, and a .map built before them still carries the pixels
    # and the references of that moment.
    print()
    models = model_tags(tags)
    for item in items:
        entries = models.get(item.lower()) or []
        if not entries:
            print("model  : no %s.gbxmodel anywhere under tags\\ - it has not been"
                  % item)
            print("         compiled, so the game draws the model it was built with.")
            continue
        # The newest copy: a kit can hold the same name twice, and the one the
        # compile wrote last is the one the tags folder now answers with.
        model_tag = max(entries, key=os.path.getmtime)
        print("model  : %s" % model_tag)
        # Only the tags that answer this build's own materials: the tags\ folder
        # holds every stock shader in the game, and their dates say nothing
        # about when this item's tags were made.
        stamps = []
        for path in used.get(item, []):
            try:
                stamps.append(os.path.getmtime(path))
            except OSError:
                pass
        newest_shader = max(stamps) if stamps else 0
        if newest_shader and os.path.getmtime(model_tag) < newest_shader:
            worst = max(worst, 1)
            print("         built %s, before a shader tag made at %s"
                  % (when(os.path.getmtime(model_tag)), when(newest_shader)))
            print("         Compile the model again: it baked the shader reference of that")
            print("         moment, and an empty one stays empty however the tag looks now.")
    built_map = newest(os.path.join(kit, "maps"), ".map")
    if built_map:
        print("map    : %s" % built_map[1])
        print("         built %s - the tag references and the bitmap pixels are packed"
              % when(built_map[0]))
        print("         at that moment, so rebuild the map after the tags are right.")

    print()
    if worst >= 2:
        print("VERDICT: a surface draws white because of a shader tag problem above.")
    elif worst == 1:
        print("VERDICT: the tags look right - the model tag or the map is older than")
        print("         them. Recompile the model, then rebuild the map.")
    else:
        print("VERDICT: every material answers a shader_model with a base map, and the")
        print("         model tag is newer than them. If the surface is still white,")
        print("         the .map is stale: rebuild it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
