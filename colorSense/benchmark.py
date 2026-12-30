#!/usr/bin/env python3
"""Run the CLI and report latency, peak memory and (optionally) accuracy.

  python benchmark.py                      # generated smoke-test images
  python benchmark.py --input-dir photos --expected expected.csv
expected.csv has columns image,expected where expected is a colour word, e.g. "red".
"""
import argparse
import csv
import re
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent


def make_samples(folder):
    """Synthetic cases. Returns {file name: text the response must contain}."""
    rng = np.random.default_rng(0)
    expected = {}

    def save(name, image, want, **kwargs):
        image.save(folder / name, **kwargs)
        expected[name] = want

    def noisy(colour, size=(1600, 1200)):
        base = np.array(colour, np.int16) + rng.integers(-6, 7, (size[1], size[0], 1))
        return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))

    for name, colour in {"red": (200, 30, 40), "green": (40, 150, 60), "blue": (30, 90, 200),
                         "yellow": (240, 215, 30), "orange": (240, 130, 20), "pink": (240, 150, 180),
                         "purple": (120, 50, 150), "brown": (120, 75, 40), "grey": (128, 128, 128),
                         "white": (235, 235, 235), "navy blue": (20, 30, 90)}.items():
        save(f"solid_{name.split()[0]}.jpg", noisy(colour), name)

    scene = noisy((190, 190, 185))
    ImageDraw.Draw(scene).rectangle([500, 350, 1100, 850], fill=(200, 30, 40))
    save("object_on_table.jpg", scene, "red")

    stripes = noisy((235, 235, 235))
    draw = ImageDraw.Draw(stripes)
    for x in range(0, 1600, 200):
        draw.rectangle([x, 0, x + 99, 1200], fill=(30, 90, 200))
    save("stripes.png", stripes, "blue")

    glare = noisy((40, 150, 60))
    ImageDraw.Draw(glare).ellipse([550, 350, 1050, 850], fill=(255, 255, 255))
    save("glare.jpg", glare, "glare")

    exif = Image.Exif()
    exif[0x0112] = 6
    save("exif_rotated.jpg", noisy((30, 90, 200)), "blue", exif=exif)

    clear = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
    ImageDraw.Draw(clear).rectangle([80, 80, 320, 320], fill=(200, 30, 40, 255))
    save("transparent.png", clear, "red")

    save("dark.jpg", noisy((8, 8, 10)), "too dark")
    save("overexposed.jpg", Image.new("RGB", (800, 600), (255, 255, 255)), "washed out")

    (folder / "corrupt.jpg").write_bytes(b"not an image")
    (folder / "empty.png").write_bytes(b"")
    good = (folder / "solid_red.jpg").read_bytes()
    (folder / "truncated.jpg").write_bytes(good[: len(good) // 2])
    # Harder cases
    save("dim_red.jpg", noisy((80, 12, 16)), "red")
    save("black_item_lit_bg.jpg", noisy((22, 22, 24)), "black")
    save("large_12mp.jpg", noisy((40, 150, 60), (4000, 3000)), "green")
    side = noisy((190, 190, 185))
    ImageDraw.Draw(side).rectangle([50, 300, 500, 900], fill=(200, 30, 40))
    save("off_centre_object.jpg", side, "red")
    save("white_under_warm_bulb.jpg", noisy((235, 190, 130)), "white")

    for name in ("corrupt.jpg", "empty.png", "truncated.jpg"):
        expected[name] = "could not read"
    return expected


# Runs the CLI in a child process that reports its own peak memory. VmHWM is used on
# Linux because ru_maxrss can include memory inherited from this (larger) parent.
CHILD = """
import runpy, sys
script = sys.argv[1]; sys.argv = sys.argv[1:]
runpy.run_path(script, run_name="__main__")
try:
    line = next(l for l in open("/proc/self/status") if l.startswith("VmHWM"))
    mb = int(line.split()[1]) / 1024
except (OSError, StopIteration):
    try:
        import resource
        mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1048576 if sys.platform == "darwin" else 1024)
    except ImportError:
        mb = 0
print("PEAK_MB", mb)
"""


def matches(want, response):
    """Colour words must match as whole phrases: 'blue' accepts 'dark blue', not 'navy blue'."""
    want, response = want.strip().lower(), response.lower()
    families = ["navy blue", "black", "white", "grey", "red", "maroon", "pink", "orange",
                "brown", "beige", "yellow", "olive", "green", "teal", "blue", "purple"]
    phrases = sorted([f"{s} {f}" for s in ("light", "dark") for f in families] + families,
                     key=len, reverse=True)
    if want not in phrases:            # e.g. "too dark", "could not read"
        return want in response
    found = re.findall(r"\b(" + "|".join(phrases) + r")\b", response)
    if "too dark to tell" in response:  # an apology is not a colour answer
        return False
    return any(f == want or f in (f"light {want}", f"dark {want}") for f in found)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input-dir", type=Path)
    parser.add_argument("--expected", type=Path)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        folder, expected = args.input_dir, {}
        if folder is None:
            folder = temp / "images"
            folder.mkdir()
            expected = make_samples(folder)
        if args.expected:
            with args.expected.open(newline="", encoding="utf-8-sig") as handle:
                expected = {r["image"]: r["expected"] for r in csv.DictReader(handle)}

        out = temp / "results.csv"
        start = time.perf_counter()
        child = subprocess.run(
            [sys.executable, "-c", CHILD, str(HERE / "color_cli.py"), "--input-dir", str(folder),
             "--output", str(out)], check=True, capture_output=True, text=True)
        peak = float(child.stdout.rsplit("PEAK_MB", 1)[1])
        wall = time.perf_counter() - start
        with out.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))

    if not rows:
        sys.exit("No images found.")
    passed = checked = 0
    for row in rows:
        want = expected.get(row["image"])
        mark = ""
        if want:
            ok = matches(want, row["response"])
            checked += 1
            passed += ok
            mark = "PASS" if ok else f"FAIL (wanted '{want}')"
        print(f"{row['image']:24} {float(row['time_taken_seconds']):.4f}s  {row['response']}  {mark}")

    times = sorted(float(r["time_taken_seconds"]) for r in rows)
    print(f"\nimages: {len(rows)}   median: {statistics.median(times):.4f}s   "
          f"p95: {times[int(0.95 * (len(times) - 1))]:.4f}s   max: {times[-1]:.4f}s")
    print(f"total wall time incl. startup: {wall:.2f}s")
    print(f"peak memory (RSS): {peak:.0f} MB" if peak else "peak memory: not available on this OS")
    if checked:
        print(f"expected-word matches: {passed}/{checked}")


if __name__ == "__main__":
    main()
