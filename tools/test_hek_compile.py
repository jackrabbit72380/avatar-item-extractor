"""Compile a .jms with Halo's own tool.exe and check what it wrote.

This is the check the numbers in this project have never had: the extractor's
tests measure the mesh in Blender, but only tool.exe says whether Halo accepts
it. The model it writes is the one the game draws, so the tag's node list and
its markers are the rig, not a measurement of the rig.

It runs tool.exe under wine, which is how it was checked here: the tool is a
console program, so no display is needed. Everything it needs is copied into a
throwaway kit folder - tool.exe, the FBX SDK dll beside it, data\\<item>\\models
and an empty tags\\ - because tool.exe resolves every path against the folder it
runs in.

    python3 tools/test_hek_compile.py [model.jms]

Without a path it looks where a build leaves one, and skips if there is none.
It also skips when tool.exe or wine is not on this machine, so it is safe to
run anywhere.

What it asserts:

  * tool.exe imports the model and writes a .gbxmodel at all;
  * the tag carries Halo's own biped nodes, not renamed ones - an animation
    graph binds by name, so a renamed bone is a skeleton Halo cannot drive;
  * the tag carries the head and body markers a biped tag needs.

tool.exe asks for a shader type when a material has no shader tag, writes that
tag, and then abandons the import; a second pass over the same folder imports
it. The first run here answers "shader_model" and the second does the work,
which is also what the build script now retries.
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINE = os.environ.get("HEK_WINE") or shutil.which("wine") or os.path.expanduser(
    "~/tools/wine/bin/wine")
PREFIX = os.environ.get("WINEPREFIX") or os.path.expanduser("~/wineprefix11")

BIPED_NODES = [
    "bip01 pelvis", "bip01 spine", "bip01 spine1", "bip01 l thigh",
    "bip01 l calf", "bip01 l foot", "bip01 r thigh", "bip01 r calf",
    "bip01 r foot", "bip01 l clavicle", "bip01 l upperarm", "bip01 l forearm",
    "bip01 l hand", "bip01 r clavicle", "bip01 r upperarm", "bip01 r forearm",
    "bip01 r hand", "bip01 neck", "bip01 head",
]


def find_tool():
    for spot in (os.environ.get("HEK_TOOL"), os.path.join(ROOT, "tool.exe"),
                 os.path.expanduser("~/hek/tool.exe"),
                 os.path.expanduser("~/hek/kit/tool.exe")):
        if spot and os.path.isfile(spot):
            return spot
    return None


def writable_drive():
    """A folder wine can run a program from: the target of a drive letter."""
    devices = os.path.join(PREFIX, "dosdevices")
    for letter in "defghijklmnopqrstuvwxy":
        link = os.path.join(devices, letter + ":")
        if not os.path.islink(link):
            continue
        target = os.path.realpath(link)
        if os.path.isdir(target) and os.access(target, os.W_OK):
            return target
    fallback = os.path.expanduser("~/hek")
    os.makedirs(fallback, exist_ok=True)
    return fallback


def find_jms():
    if len(sys.argv) > 1:
        return sys.argv[1]
    for pattern in ("artifacts/build/**/models/*.jms",
                    "/tmp/*/extracted for hek users/*/data/*/models/*.jms"):
        hits = sorted(glob.glob(os.path.join(ROOT, pattern)
                                if not pattern.startswith("/") else pattern))
        if hits:
            return hits[-1]
    return None


def main():
    tool = find_tool()
    if not tool:
        print("skipped: no tool.exe here (set HEK_TOOL or put one at ./tool.exe)")
        return 0
    if not WINE or not os.path.isfile(WINE):
        print("skipped: no wine here (set HEK_WINE)")
        return 0
    jms = find_jms()
    if not jms or not os.path.isfile(jms):
        print("skipped: no .jms to compile (pass one as an argument)")
        return 0

    name = os.path.splitext(os.path.basename(jms))[0]
    name = " ".join(name.split()[:-1]) or name          # drop the LOD word
    # On a drive this prefix actually has. It maps no Z:, so /tmp and a plain
    # home folder are outside every drive, and wine answers a program there
    # with "Application could not be started ... File not found". The kit is
    # built on the first writable drive letter instead.
    work = tempfile.mkdtemp(prefix="hek-compile-", dir=writable_drive())
    try:
        kit = os.path.join(work, "kit")
        models = os.path.join(kit, "data", name, "models")
        os.makedirs(models)
        os.makedirs(os.path.join(kit, "tags"))
        shutil.copy2(tool, kit)
        for dll in ("libfbxsdk.dll", "strings.dll"):
            beside = os.path.join(os.path.dirname(tool), dll)
            if os.path.isfile(beside):
                shutil.copy2(beside, kit)
        shutil.copy2(jms, models)

        env = dict(os.environ)
        env["PATH"] = os.path.dirname(WINE) + os.pathsep + env.get("PATH", "")
        env.setdefault("WINEPREFIX", PREFIX)
        env["WINEDEBUG"] = "-all"
        libs = os.path.expanduser("~/libs/usr/lib/x86_64-linux-gnu")
        if os.path.isdir(libs):
            env["LD_LIBRARY_PATH"] = libs + os.pathsep + env.get("LD_LIBRARY_PATH", "")

        # wine is given the path to the copied tool, not a bare name: it looks
        # a bare name up through its own drive mapping, not the working folder.
        run = [WINE, os.path.join(kit, "tool.exe"), "model", name]
        answers = "".join("2\ny\n" for _ in range(40))
        first = subprocess.run(run, cwd=kit, env=env, input=answers, text=True,
                               capture_output=True, timeout=300)
        second = subprocess.run(run, cwd=kit, env=env, input="y\n" * 10, text=True,
                                capture_output=True, timeout=300)
        said = (first.stdout or "") + (first.stderr or "") + \
               (second.stdout or "") + (second.stderr or "")

        found = glob.glob(os.path.join(kit, "tags", "**", "*.gbxmodel"),
                          recursive=True)
        if not found:
            print("FAIL tool.exe wrote no .gbxmodel for %s" % os.path.basename(jms))
            for line in said.splitlines():
                if line.strip() and "fixme" not in line and "fontconfig" not in line.lower():
                    print("  tool said:", line.strip())
            return 1
        data = open(found[0], "rb").read()

        missing = [node for node in BIPED_NODES if node.encode() not in data]
        if missing:
            print("FAIL the tag does not carry Halo's biped nodes: %s"
                  % ", ".join(missing[:6]))
            return 1
        for marker in (b"head\x00", b"body\x00"):
            if marker not in data:
                print("FAIL the tag has no %s marker - a biped tag cannot use it"
                      % marker.rstrip(b"\x00").decode())
                return 1

        print("  PASS tool.exe compiled %s -> %s bytes" % (os.path.basename(jms), len(data)))
        print("  PASS the tag carries all %d of Halo's own biped nodes" % len(BIPED_NODES))
        print("  PASS the tag carries the head and body markers a biped needs")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
