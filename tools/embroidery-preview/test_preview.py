import contextlib
import io
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from pyembroidery import EmbPattern

from make_example import create_examples
from preview import SVG, design_from_pattern, load_design, main, svg_preview


class PreviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)

    def test_roundtrip_pes_and_dst(self):
        create_examples(self.directory)
        for extension in (".pes", ".dst"):
            with self.subTest(extension=extension):
                suffix, pattern, design = load_design(self.directory / ("mountain" + extension))
                self.assertEqual(suffix, extension)
                self.assertEqual(design.size_mm, (25.5, 13))
                self.assertEqual(design.groups, 2)
                self.assertEqual(design.stitches, 17)
                svg = ET.fromstring(svg_preview("Mountain", suffix, pattern, design))
                self.assertEqual(svg.attrib["width"], "28.5mm")
                self.assertEqual(svg.attrib["height"], "16mm")
                self.assertEqual(len(svg.findall(f".//{{{SVG}}}polyline")), 2)
                desc = svg.find(f"{{{SVG}}}desc").text
                self.assertEqual("placeholders" in desc, extension == ".dst")

    def test_path_jumps_do_not_draw_and_do_not_expand_measurement(self):
        pattern = EmbPattern()
        pattern.move_abs(-1000, -1000)
        pattern.stitch_abs(0, 0)
        pattern.stitch_abs(20, 0)
        pattern.move_abs(80, 20)
        pattern.stitch_abs(80, 20)
        pattern.stitch_abs(90, 30)
        pattern.end()
        design = design_from_pattern(pattern)
        self.assertEqual(design.bounds, (0, 0, 90, 30))
        self.assertEqual(design.runs, [(0, [(0, 0), (20, 0)]), (0, [(80, 20), (90, 30)])])

    def test_single_point_named_like_markup(self):
        pattern = EmbPattern()
        pattern.stitch_abs(-25, 30)
        pattern.end()
        design = design_from_pattern(pattern)
        self.assertEqual(design.size_mm, (0, 0))
        svg = ET.fromstring(svg_preview("A<&>", ".dst", pattern, design))
        self.assertEqual(svg.find(f"{{{SVG}}}title").text, "A<&>")
        self.assertEqual(svg.find(f".//{{{SVG}}}circle").attrib["cx"], "-25")

    def test_no_normal_stitches(self):
        pattern = EmbPattern()
        pattern.move_abs(100, 50)
        pattern.end()
        with self.assertRaisesRegex(ValueError, "no normal stitches"):
            design_from_pattern(pattern)

    def test_rejects_bad_format(self):
        for name in ("bad.pes", "bad.dst", "bad.bin"):
            with self.subTest(name=name):
                bad = self.directory / name
                bad.write_bytes(b"not an embroidery file")
                with self.assertRaises(ValueError):
                    load_design(bad)

    def test_output_is_new_and_input_is_unchanged(self):
        create_examples(self.directory)
        src = self.directory / "mountain.pes"
        before = src.read_bytes()
        dest = self.directory / "mountain.preview.svg"
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            self.assertEqual(main([str(src)]), 0)
            content = dest.read_bytes()
            self.assertEqual(main([str(src)]), 2)
        self.assertEqual(dest.read_bytes(), content)
        self.assertEqual(src.read_bytes(), before)
        self.assertIn("25.5 × 13 mm", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
