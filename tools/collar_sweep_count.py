"""Count the magenta collar pixels in a collar_sweep.py picture.

Usage:
    python3 tools/collar_sweep_count.py /tmp/sweep

Prints one line per picture: how many pixels of the collar are visible, and
what share of the figure's own pixels that is.
"""
import os
import sys

from PIL import Image


def count(path):
    image = Image.open(path).convert("RGBA")
    shown = 0
    collar = 0
    for r, g, b, a in list(image.getdata()):
        if a > 8:
            shown += 1
        if a > 8 and r > 180 and b > 120 and b > g and g < 190:
            collar += 1
    return collar, shown


def main(argv):
    folder = argv[0]
    rows = []
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".png"):
            continue
        collar, shown = count(os.path.join(folder, name))
        rows.append((name, collar, shown))
    for name, collar, shown in rows:
        share = 100.0 * collar / shown if shown else 0.0
        print("%-14s collar visible %6d px of %6d  (%.2f%%)"
              % (name.replace(".png", ""), collar, shown, share))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
