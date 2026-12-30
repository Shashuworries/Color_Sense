import csv
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import benchmark  # noqa: E402
import color_cli  # noqa: E402
import assistant  # noqa: E402
import hindi  # noqa: E402


class CliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.images = self.dir / "images"
        self.images.mkdir()

    def run_cli(self, *extra):
        out = self.dir / "out.csv"
        color_cli.main(["--input-dir", str(self.images), "--output", str(out), *extra])
        with out.open(newline="", encoding="utf-8") as handle:
            return list(csv.reader(handle))

    def response(self, image, name="x.png"):
        image.save(self.images / name)
        return color_cli.process(self.images / name)[0]

    def test_header_and_bad_files(self):
        (self.images / "bad.jpg").write_bytes(b"junk")
        (self.images / "notes.txt").write_text("ignore me")
        rows = self.run_cli()
        self.assertEqual(rows[0], ["image", "response", "time_taken_seconds"])
        self.assertEqual([r[0] for r in rows[1:]], ["bad.jpg"])
        self.assertEqual(rows[1][1], color_cli.UNREADABLE)

    def test_empty_folder(self):
        self.assertEqual(len(self.run_cli()), 1)

    def test_report_and_details(self):
        Image.new("RGB", (50, 50), (200, 30, 40)).save(self.images / "a<b>.png"
                                                       if sys.platform != "win32"
                                                       else self.images / "a.png")
        self.run_cli("--details", str(self.dir / "d.csv"), "--report", str(self.dir / "r.html"))
        self.assertIn("red", (self.dir / "d.csv").read_text())
        page = (self.dir / "r.html").read_text()
        self.assertIn("data:image/jpeg;base64,", page)
        self.assertNotIn("a<b>", page)

    def test_refuses_to_overwrite_an_image(self):
        Image.new("RGB", (5, 5)).save(self.images / "a.png")
        with self.assertRaises(SystemExit):
            color_cli.main(["--input-dir", str(self.images), "--output", str(self.images / "a.png")])

    def test_sixteen_bit_grey(self):
        image = Image.fromarray(np.full((60, 60), 32768, np.uint16))
        self.assertIn("grey", self.response(image))

    def test_odd_shapes_and_modes(self):
        for size in [(1, 1), (1, 3000), (3000, 1)]:
            self.assertIn("red", self.response(Image.new("RGB", size, (200, 30, 40))))
        for mode in ["L", "LA", "P", "RGBA", "CMYK", "1"]:
            name = "x.tif" if mode == "CMYK" else "x.png"
            self.assertNotEqual(self.response(Image.new(mode, (20, 20)), name), color_cli.UNREADABLE)

    def test_oversized_image_is_refused(self):
        self.assertEqual(self.response(Image.new("1", (8000, 7000))), color_cli.UNREADABLE)

    def test_dark_denim_is_navy_not_black(self):
        self.assertIn("navy blue", self.response(Image.new("RGB", (60, 60), (27, 37, 58))))
        self.assertIn("black", self.response(Image.new("RGB", (60, 60), (55, 55, 55))))

    def test_many_colours_message(self):
        colours = np.array([(200, 30, 40), (40, 150, 60), (30, 90, 200), (240, 215, 30),
                            (240, 130, 20), (120, 50, 150), (235, 235, 235), (128, 128, 128)],
                           np.uint8)
        picks = np.random.default_rng(0).integers(0, len(colours), (200, 200))
        self.assertTrue(self.response(Image.fromarray(colours[picks])).startswith("Many colours"))

    def test_pattern_hint(self):
        grid = ((np.indices((200, 200))[0] // 4 + np.indices((200, 200))[1] // 4) % 2)
        colours = np.array([(200, 30, 40), (235, 235, 235)], np.uint8)
        self.assertIn("patterned", self.response(Image.fromarray(colours[grid])))
        self.assertNotIn("patterned", self.response(Image.new("RGB", (200, 200), (200, 30, 40))))

    def test_exif_rotation_is_applied(self):
        exif = Image.Exif()
        exif[0x0112] = 6
        Image.new("RGB", (400, 200), (200, 30, 40)).save(self.images / "r.jpg", exif=exif)
        height, width = color_cli.load_rgb(self.images / "r.jpg").shape[:2]
        self.assertGreater(height, width)

    def test_white_card_removes_warm_light(self):
        Image.new("RGB", (100, 100), (235, 190, 130)).save(self.images / "x.png")
        gains = color_cli.white_gains(self.images / "x.png")
        self.assertIn("white", color_cli.process(self.images / "x.png", gains=gains)[0])
        Image.new("RGB", (100, 100), (200, 20, 20)).save(self.dir / "red.png")
        with self.assertRaises(ValueError):
            color_cli.white_gains(self.dir / "red.png")

    def test_demo_commands(self):
        Image.new("RGB", (50, 50), (200, 30, 40)).save(self.images / "a.png")
        out = io.StringIO()
        with mock.patch("builtins.input", side_effect=["color", "repeat", "quit"]), redirect_stdout(out):
            assistant.main(["--input-dir", str(self.images), "--mute"])
        self.assertEqual(out.getvalue().count("This looks red."), 2)

    def test_light_reading_separates_black_from_dark(self):
        rgb = np.zeros((50, 50, 3), np.uint8)
        self.assertEqual(color_cli.describe(rgb, scene=4.0), "This looks black.")
        self.assertEqual(color_cli.describe(rgb, scene=-8.0), color_cli.DARK_ROOM)
        self.assertEqual(color_cli.describe(rgb), color_cli.TOO_DARK)

    def test_hindi(self):
        for text in [*hindi.FIXED, "Mostly dark grey, with some light blue. It looks patterned.",
                     "Low light, so I may be wrong. Several colours: red, navy blue and pink.",
                     "Many colours, including red, brown and orange. There is glare, so try "
                     "tilting the item to check."]:
            self.assertNotRegex(hindi.to_hindi(text), "[A-Za-z]")

    def test_silence_falls_back_to_typing(self):
        Image.new("RGB", (50, 50), (200, 30, 40)).save(self.images / "a.png")
        out = io.StringIO()
        with mock.patch.object(assistant, "listen", return_value=("", 0)) as heard, \
                mock.patch("builtins.input", side_effect=["quit"]), redirect_stdout(out):
            assistant.main(["--input-dir", str(self.images), "--mute", "--listen"])
        self.assertEqual(heard.call_count, 3)
        self.assertIn("please type", out.getvalue())

    def test_colour_matching(self):
        self.assertTrue(benchmark.matches("blue", "This looks dark blue."))
        self.assertFalse(benchmark.matches("blue", "This looks navy blue."))
        self.assertTrue(benchmark.matches("navy blue", "This looks navy blue."))
        self.assertFalse(benchmark.matches("black", color_cli.TOO_DARK))


if __name__ == "__main__":
    unittest.main()
