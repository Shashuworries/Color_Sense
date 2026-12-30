#!/usr/bin/env python3
"""Regenerate README images from real runs. Needs matplotlib (not needed by the CLI)."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import benchmark
import color_cli

OUT = ROOT / "docs" / "img"
INK, ACCENT = "#14213d", "#2a6fdb"


def font(size, bold=False):
    return ImageFont.truetype(font_manager.findfont(
        "DejaVu Sans:bold" if bold else "DejaVu Sans"), size)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(OUT / name, dpi=150)
    plt.close(fig)


def logo():
    im = Image.new("RGB", (1200, 300), INK)
    d = ImageDraw.Draw(im)
    for i, colour in enumerate(["#e63946", "#f4a100", "#f5d000", "#2a9d43", "#2a6fdb", "#7b2cbf"]):
        d.pieslice([50, 40, 270, 260], i * 60 - 90, i * 60 - 30, fill=colour)
    d.ellipse([115, 105, 205, 195], fill=INK)
    d.text((320, 75), "ColourSense", font=font(92, True), fill="white")
    d.text((325, 200), "Offline spoken colour descriptions", font=font(36), fill="#c9d4ea")
    im.save(OUT / "logo.png")


def pipeline():
    steps = ["Decode\nand rotate", "Exposure\ncheck", "Centre\nweighting",
             "Glare\nfilter", "CIELAB\nlabels", "Spoken\nsentence"]
    fig, ax = plt.subplots(figsize=(11, 1.8))
    ax.axis("off")
    ax.set_xlim(0, len(steps))
    ax.set_ylim(0, 1)
    for i, step in enumerate(steps):
        ax.text(i + 0.45, 0.5, step, ha="center", va="center", color="white", fontsize=12,
                bbox=dict(boxstyle="round,pad=0.8", fc=ACCENT if i < 5 else INK, ec="none"))
        if i < len(steps) - 1:
            ax.annotate("", xy=(i + 1.02, 0.5), xytext=(i + 0.88, 0.5),
                        arrowprops=dict(arrowstyle="->", color=INK))
    save(fig, "pipeline.png")


def latency(temp):
    rng = np.random.default_rng(1)
    sizes = [(640, 480), (1600, 1200), (2592, 1944), (4000, 3000), (6000, 4000)]
    labels, medians = [], []
    for w, h in sizes:
        path = temp / "t.jpg"
        data = rng.integers(0, 256, (h // 8, w // 8, 3), dtype=np.uint8)   # textured image
        Image.fromarray(data).resize((w, h)).save(path, quality=90)
        medians.append(float(np.median([color_cli.process(path)[1] for _ in range(7)])) * 1000)
        labels.append(f"{w * h / 1e6:.1f} MP")
    fig, ax = plt.subplots(figsize=(8, 3.8))
    bars = ax.bar(labels, medians, color=ACCENT)
    ax.bar_label(bars, fmt="%.0f ms")
    ax.set_title("Median time per image by resolution (JPEG, 7 runs)")
    ax.set_ylabel("milliseconds")
    ax.margins(y=0.15)
    save(fig, "latency.png")
    print("latency_ms", dict(zip(labels, (round(m) for m in medians))))


def results(temp):
    folder = temp / "images"
    folder.mkdir()
    expected = benchmark.make_samples(folder)
    rows = {}
    for path in sorted(folder.iterdir()):
        shares = {}
        rows[path.name] = (color_cli.process(path, shares)[0], shares)
    passed = sum(benchmark.matches(expected[n], r) for n, (r, _) in rows.items())

    fig, ax = plt.subplots(figsize=(7, 2.6))
    ax.barh([""], [passed], color="#2a9d43", label=f"matched ({passed})")
    ax.barh([""], [len(rows) - passed], left=[passed], color="#e63946",
            label=f"did not match ({len(rows) - passed})")
    ax.set_title(f"Generated test cases ({len(rows)}), not real photos")
    ax.legend(loc="upper center", ncol=2, bbox_to_anchor=(0.5, -0.35), frameon=False)
    save(fig, "outcomes.png")

    names = ["stripes.png", "object_on_table.jpg", "off_centre_object.jpg", "glare.jpg"]
    fig, axes = plt.subplots(1, 4, figsize=(11, 3))
    colours = {"red": "#d62828", "blue": "#2a6fdb", "white": "#e9ecef", "green": "#2a9d43",
               "grey": "#8d99ae", "beige": "#ddc9a3"}
    for ax, name in zip(axes, names):
        shares = rows[name][1]
        ax.bar(list(shares), [v * 100 for v in shares.values()], edgecolor=INK,
               color=[colours.get(k, "#777777") for k in shares])
        ax.set_title(name, fontsize=10)
        ax.set_ylim(0, 105)
    axes[0].set_ylabel("weighted share (%)")
    save(fig, "shares.png")

    names = ["object_on_table.jpg", "stripes.png", "glare.jpg",
             "dim_red.jpg", "off_centre_object.jpg", "white_under_warm_bulb.jpg"]
    sheet = Image.new("RGB", (1500, 900), "white")
    d = ImageDraw.Draw(sheet)
    for i, name in enumerate(names):
        x, y = (i % 3) * 500, (i // 3) * 450
        thumb = Image.open(folder / name).convert("RGB")
        thumb.thumbnail((460, 300))
        sheet.paste(thumb, (x + 20, y + 20))
        ok = benchmark.matches(expected[name], rows[name][0])
        d.text((x + 20, y + 335), "PASS" if ok else "FAIL", font=font(24, True),
               fill="#1b7f37" if ok else "#c1121f")
        line, lines = "", []
        for word in rows[name][0].split():
            if d.textlength(f"{line} {word}".strip(), font=font(20)) > 460:
                lines.append(line)
                line = word
            else:
                line = f"{line} {word}".strip()
        for n, text in enumerate(lines + [line]):
            d.text((x + 20, y + 367 + n * 26), text, font=font(20), fill=INK)
    sheet.save(OUT / "gallery.png")

    samples = ROOT / "sample_images"
    shutil.rmtree(samples, ignore_errors=True)
    samples.mkdir()
    for name in names + ["corrupt.jpg"]:
        shutil.copy(folder / name, samples / name)
    subprocess.run([sys.executable, str(ROOT / "color_cli.py"), "--input-dir", str(samples),
                    "--output", str(ROOT / "sample_results.csv")], check=True)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        logo()
        pipeline()
        latency(Path(tmp))
        results(Path(tmp))
