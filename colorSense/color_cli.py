#!/usr/bin/env python3
"""Offline colour announcer: a folder of images in, a CSV of spoken responses out."""
import argparse
import base64
import csv
import html
import io
import sys
import time
import warnings
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms, ImageOps

try:  # optional HEIC/HEIF support
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff", ".gif", ".heic", ".heif"}
SIZE = 200            # analysis resolution (long side)
MAX_PIXELS = 50_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS  # Pillow's own bomb guard, same limit
UNREADABLE = "Sorry, I could not read this image. Please take the photo again."
TOO_DARK = "It is either black or too dark to tell. Please add more light and try again."
TOO_BRIGHT = "The picture is washed out. It may be white. Try again away from direct light."
UNSURE = "I cannot find a clear colour. Move the item closer to the camera and try again."
DARK_ROOM = "It is too dark to see the colour. Please add more light and try again."
# Camera brightness value (APEX). Starting thresholds, to be tuned on more photos.
LIT_SCENE = 1.0       # at or above: the light was fine, so a dark frame is a black item
DARK_SCENE = -3.0     # at or below: the room itself was dark
PATTERN_EDGES = 0.18  # share of neighbouring pixels that differ in colour family
MIXED = "I cannot pick one main colour. This may be a multicoloured item. Try moving it closer."

FAMILIES = ["black", "white", "grey", "red", "maroon", "pink", "orange", "brown",
            "beige", "yellow", "olive", "green", "teal", "blue", "navy blue", "purple"]
ID = {name: i for i, name in enumerate(FAMILIES)}


def load_rgb(path):
    """Decode, downscale, fix EXIF rotation, convert to sRGB, flatten transparency."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with Image.open(path) as im:
            if im.width * im.height > MAX_PIXELS:
                raise ValueError("image too large")
            im.draft("RGB", (SIZE * 2, SIZE * 2))   # cheap reduced-size JPEG decode
            icc = im.info.get("icc_profile")
            im.load()                                # raises on truncated files
            if im.mode == "I" or im.mode.startswith("I;16"):   # 16-bit: scale, do not clip
                wide = np.asarray(im, dtype=np.float32) / 257.0
                im = Image.fromarray(np.clip(wide, 0, 255).astype(np.uint8))
            im.thumbnail((SIZE, SIZE), Image.Resampling.BILINEAR)
            im = ImageOps.exif_transpose(im)        # rotate the small copy to save memory
            if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
                rgba = im.convert("RGBA")
                im = Image.new("RGB", rgba.size, (128, 128, 128))
                im.paste(rgba, mask=rgba.getchannel("A"))
            if icc and im.mode in ("RGB", "CMYK"):
                try:                                 # e.g. Display P3 phone photos
                    im = ImageCms.profileToProfile(
                        im, ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                        ImageCms.createProfile("sRGB"), outputMode="RGB")
                except (ImageCms.PyCMSError, OSError, ValueError):
                    pass
            return np.asarray(im.convert("RGB"), dtype=np.uint8)


def scene_brightness(path):
    """How bright the camera found the scene, from EXIF. None if the file does not say."""
    try:
        with Image.open(path) as im:
            exif = im.getexif().get_ifd(0x8769)
        value = exif.get(0x9203)                      # BrightnessValue
        if value is None:                             # else work it out from the exposure
            seconds, f_number, iso = (float(exif[t]) for t in (0x829A, 0x829D, 0x8827))
            value = np.log2(f_number ** 2 / seconds) - np.log2(iso / 3.125)
        value = float(value)
        return value if np.isfinite(value) else None
    except Exception:          # missing or damaged metadata is not an error
        return None


def white_gains(path):
    """Per-channel correction measured from a photo of white paper under the current light."""
    rgb = load_rgb(path).astype(np.float32)
    height, width = rgb.shape[:2]
    mid = rgb[height // 4:height - height // 4 or 1, width // 4:width - width // 4 or 1]
    card = np.median(mid.reshape(-1, 3), axis=0)
    if card.max() < 80 or card.min() >= 250 or card.max() > 2.5 * card.min():
        raise ValueError("not a usable white card: fill the frame with evenly lit white paper")
    linear = (card / 255.0) ** 2.2
    return linear.mean() / linear


def balance(rgb, gains):
    linear = (rgb.astype(np.float32) / 255.0) ** 2.2 * gains
    return np.round(np.clip(linear, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)


def rgb_to_lab(rgb):
    c = rgb.astype(np.float32) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([[0.4124, 0.3576, 0.1805],
                  [0.2126, 0.7152, 0.0722],
                  [0.0193, 0.1192, 0.9505]], dtype=np.float32)
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883], dtype=np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16,
                     500 * (f[..., 0] - f[..., 1]),
                     200 * (f[..., 1] - f[..., 2])], axis=-1)


def classify(lab):
    """Give every pixel a colour-family id using lightness, chroma and hue."""
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    C = np.hypot(a, b)
    h = np.degrees(np.arctan2(b, a)) % 360
    out = np.full(L.shape, ID["grey"], dtype=np.uint8)

    def put(mask, name):
        out[mask] = ID[name]

    def band(lo, hi):
        return (h >= lo) & (h < hi)

    red = (h >= 350) | (h < 48)
    put(red, "red")
    put(red & (L < 30), "maroon")
    put(((h >= 340) | (h < 20)) & (L > 55), "pink")
    put(band(20, 48) & (L > 68), "pink")
    put(band(48, 82), "orange")
    put(band(48, 82) & (L < 55), "brown")
    put(band(48, 82) & (L >= 55) & (C < 38), "beige")
    put(band(82, 112), "yellow")
    put(band(82, 112) & (L < 62), "olive")
    put(band(82, 112) & (L >= 62) & (C < 30), "beige")
    put(band(112, 175), "green")
    put(band(175, 225), "teal")
    put(band(225, 312), "blue")
    put(band(225, 312) & (L < 28), "navy blue")
    put(band(312, 350), "purple")
    put(band(312, 350) & (L > 62), "pink")
    put((h >= 340) & (h < 350) & (L <= 55), "purple")

    neutral = C < np.where(L > 80, 9, 11)
    put(neutral, "grey")
    put(neutral & (L > 76), "white")
    put((L < 20) & (C < 22), "black")
    put(neutral & (L < 24), "black")
    put(L < 7, "black")
    # dark denim: little light but clearly blue, so navy rather than black
    put((L >= 7) & (L < 28) & (b < -9) & band(225, 312), "navy blue")
    return out


def pixel_weights(lab):
    """Favour the centre, and down-weight whatever matches the colour of the border."""
    height, width = lab.shape[:2]
    y = np.linspace(-1, 1, height, dtype=np.float32)[:, None]
    x = np.linspace(-1, 1, width, dtype=np.float32)[None, :]
    weight = np.exp(-(x * x + y * y) / (2 * 0.45 ** 2))

    k = max(1, min(height, width) // 12)
    ring = np.concatenate([lab[:k].reshape(-1, 3), lab[-k:].reshape(-1, 3),
                           lab[:, :k].reshape(-1, 3), lab[:, -k:].reshape(-1, 3)])
    background = np.linalg.norm(lab - np.median(ring, axis=0), axis=-1) < 14
    # Only suppress if something different really does occupy the middle.
    if weight[~background].sum() > 0.25 * weight.sum():
        weight = np.where(background, weight * 0.15, weight)
    return weight


def shade(name, L):
    if name in ("black", "white", "navy blue", "maroon", "beige", "brown", "olive"):
        return name
    if L < 36:
        return f"dark {name}"
    if L > (68 if name != "yellow" else 101):
        return f"light {name}"
    return name


def is_patterned(labels):
    """True when the colour label changes often between neighbours in the middle of the frame."""
    height, width = labels.shape
    mid = labels[height // 4:height - height // 4, width // 4:width - width // 4]
    if min(mid.shape) < 20:
        return False
    changes = (mid[:, 1:] != mid[:, :-1]).mean() + (mid[1:] != mid[:-1]).mean()
    return changes / 2 > PATTERN_EDGES


def describe(rgb, details=None, scene=None):
    """Return the spoken sentence. If a dict is passed, fill it with colour shares."""
    lab = rgb_to_lab(rgb)
    L = lab[..., 0]
    clipped = rgb.min(axis=-1) >= 250

    # Brightest channel, not L*: a well-lit saturated blue has low L* but is not dim.
    brightness = np.percentile(rgb.max(axis=-1), 95)
    if brightness < 50:
        if scene is not None and scene >= LIT_SCENE:
            return "This looks black."
        if scene is not None and scene <= DARK_SCENE:
            return DARK_ROOM
        return TOO_DARK
    if clipped.mean() > 0.85:
        return TOO_BRIGHT

    weight = pixel_weights(lab)
    total = float(weight.sum())
    if total <= 0:
        return UNSURE
    glare = float(weight[clipped].sum()) / total
    if 0.02 < glare < 0.7:          # ignore specular highlights
        weight = np.where(clipped, 0, weight)

    labels = classify(lab)
    share = np.bincount(labels.ravel(), weights=weight.ravel(), minlength=len(FAMILIES))
    if share.sum() <= 0:
        return UNSURE
    share /= share.sum()
    order = [int(i) for i in np.argsort(share)[::-1]]

    def name_of(i):
        # Only pixels that counted (not ignored highlights) decide light or dark.
        used = (labels == i) & (weight > 0)
        return shade(FAMILIES[i], float(np.median(L[used]))) if used.any() else FAMILIES[i]

    if details is not None:
        details.update({FAMILIES[i]: float(share[i]) for i in order if share[i] >= 0.01})

    first, second, third = order[:3]
    if share[first] >= 0.75:
        text = f"This looks {name_of(first)}."
    elif share[first] >= 0.45 and share[second] >= 0.15:
        text = f"Mostly {name_of(first)}, with some {name_of(second)}."
    elif share[first] >= 0.45:
        text = f"This looks mostly {name_of(first)}."
    else:
        main = [name_of(i) for i in order[:3] if share[i] >= 0.12]
        if len(main) >= 2 and share[[first, second, third]].sum() >= 0.55:
            text = f"Several colours: {', '.join(main[:-1])} and {main[-1]}."
        else:
            vivid = [FAMILIES[i] for i in order if share[i] >= 0.07
                     and FAMILIES[i] not in ("black", "white", "grey", "beige")][:3]
            if len(vivid) < 2 or sum(share[ID[n]] for n in vivid) < 0.25:
                return MIXED
            text = f"Many colours, including {', '.join(vivid[:-1])} and {vivid[-1]}."

    if is_patterned(labels) and not text.startswith("Many"):
        text += " It looks patterned."
    if glare > 0.12:
        return f"{text} There is glare, so try tilting the item to check."
    if brightness < 100:
        return f"Low light, so I may be wrong. {text}"
    return text


def process(path, details=None, gains=None):
    start = time.perf_counter()
    try:
        rgb = load_rgb(path)
        if gains is not None:
            rgb = balance(rgb, gains)
        response = describe(rgb, details, scene_brightness(path))
    except Exception as error:  # one bad file must never stop the batch
        print(f"warning: {path.name!r}: {type(error).__name__}: {error}", file=sys.stderr)
        response = UNREADABLE
    return response, time.perf_counter() - start


def thumbnail_tag(path):
    try:
        buffer = io.BytesIO()
        Image.fromarray(load_rgb(path)).save(buffer, "JPEG", quality=80)
    except Exception:
        return "<em>unreadable</em>"
    data = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f'<img src="data:image/jpeg;base64,{data}" alt="">'


def write_report(path, rows):
    """Self-contained HTML test sheet: photo, response, time and colour shares."""
    body = []
    for image, response, seconds, shares in rows:
        mix = ", ".join(f"{k} {v:.0%}" for k, v in shares.items()) or "-"
        body.append(f"<tr><td>{thumbnail_tag(image)}<br>{html.escape(image.name)}</td>"
                    f"<td>{html.escape(response)}</td><td>{seconds:.4f}</td>"
                    f"<td>{html.escape(mix)}</td></tr>")
    path.write_text(
        '<!doctype html><meta charset="utf-8"><title>Colour test report</title>'
        "<style>body{font-family:sans-serif;margin:24px}table{border-collapse:collapse}"
        "td,th{border:1px solid #ccc;padding:8px;text-align:left}img{max-width:160px}</style>"
        f"<h1>Colour test report ({len(rows)} images)</h1><table><tr><th>Image</th>"
        "<th>Response</th><th>Seconds</th><th>Colour shares</th></tr>"
        + "".join(body) + "</table>", encoding="utf-8", errors="backslashreplace")


def open_csv(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    return path.open("w", newline="", encoding="utf-8", errors="backslashreplace")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Offline colour descriptions for a folder of images.")
    parser.add_argument("--input-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--details", type=Path, help="extra CSV with colour percentages")
    parser.add_argument("--report", type=Path, help="extra HTML report with thumbnails")
    parser.add_argument("--white-card", type=Path,
                        help="photo of white paper under the same light, to correct its colour")
    args = parser.parse_args(argv)
    gains = None
    if args.white_card:
        try:
            gains = white_gains(args.white_card)
        except Exception as error:
            parser.error(f"white card: {error}")
    if not args.input_dir.is_dir():
        parser.error(f"not a folder: {args.input_dir}")
    outputs = [p.resolve() for p in (args.output, args.details, args.report) if p]
    if len(outputs) != len(set(outputs)):
        parser.error("--output, --details and --report must be different files")

    try:
        images = sorted(p for p in args.input_dir.iterdir()
                        if p.is_file() and not p.name.startswith(".")
                        and p.suffix.lower() in EXTENSIONS)
        if set(outputs) & {p.resolve() for p in images}:
            parser.error("an output path would overwrite an input image")
        rows = []
        with open_csv(args.output) as handle:
            writer = csv.writer(handle)
            writer.writerow(["image", "response", "time_taken_seconds"])
            for image in images:
                shares = {}
                response, seconds = process(image, shares, gains)
                writer.writerow([image.name, response, f"{seconds:.4f}"])
                rows.append((image, response, seconds, shares))
        if args.details:
            with open_csv(args.details) as handle:
                writer = csv.writer(handle)
                writer.writerow(["image", "colour", "share"])
                for image, _, _, shares in rows:
                    writer.writerows([image.name, k, f"{v:.3f}"] for k, v in shares.items())
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            write_report(args.report, rows)
    except OSError as error:
        parser.error(f"file error: {error}")
    if not images:
        print("warning: no supported images found", file=sys.stderr)
    print(f"Processed {len(images)} image(s) -> {args.output}")


if __name__ == "__main__":
    main()
