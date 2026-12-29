import contextlib, datetime, io, json, tempfile, unittest
import xml.etree.ElementTree as ET
from pathlib import Path
import shade, sun, tool

HERE = Path(__file__).resolve().parent
SQUARE = [(0, 0), (10, 0), (10, 10), (0, 10)]


class SunTest(unittest.TestCase):
    def test_against_reference_values(self):
        """Reference: pvlib 0.16.2, NREL SPA, without refraction."""
        for when, lat, lon, elevation, azimuth in (
                ("2048-09-22T05:43:00+00:00", -48.264, 125.076, 34.040, 319.330), ("2048-07-18T17:02:00+00:00", -57.670, -137.549, -4.483, 57.164),
                ("2013-05-24T07:14:00+00:00", -6.667, 54.573, 58.281, 29.599), ("2024-11-13T04:53:00+00:00", -53.611, -169.795, 16.000, 261.070),
                ("2000-02-19T01:47:00+00:00", -8.875, 94.421, 28.730, 98.391), ("2014-08-05T13:06:00+00:00", 25.850, -84.121, 25.692, 82.803)):
            e, a = sun.position(datetime.datetime.fromisoformat(when), lat, lon)
            self.assertAlmostEqual(e, elevation, delta=0.03)
            self.assertAlmostEqual(a, azimuth, delta=0.06)

    def test_sunrise_and_sunset(self):
        rise, noon, fall = sun.day(datetime.date(2026, 6, 21), 23.81, 90.41, 6)
        self.assertEqual([t.strftime("%H:%M") for t in (rise, noon, fall)], ["05:11", "12:00", "18:48"])

    def test_polar_day_and_night(self):
        self.assertEqual(sun.day(datetime.date(2026, 6, 21), 80, 0, 0)[::2], (None, None))
        self.assertEqual(sun.day(datetime.date(2026, 12, 21), 80, 0, 0)[::2], (None, None))

    def test_time_zone_is_required(self):
        with self.assertRaises(ValueError):
            sun.position(datetime.datetime(2026, 1, 1), 0, 0)


class ShadeTest(unittest.TestCase):
    def test_shadow_length_and_side(self):
        moved = shade.shadow({"points": SQUARE, "height": 5}, (45, 90), 0)[1]  # sun in the east, shadow to the west
        self.assertAlmostEqual(moved[0][0], -5)
        self.assertAlmostEqual(moved[0][1], 0)
        self.assertEqual(shade.shadow({"points": SQUARE, "height": 5}, (-1, 90), 0), [])

    def test_turned_plan(self):
        x, y = shade.direction(90, 90)  # plan north points east, so east is straight up on the plan
        self.assertAlmostEqual(x, 0)
        self.assertAlmostEqual(y, 1)

    def test_blocking(self):
        b = [{"points": SQUARE, "height": 10}]
        self.assertTrue(shade.blocked((-5, 5), 0, (60, 90), b, 0))    # 5 m away, top at 63 degrees
        self.assertFalse(shade.blocked((-5, 5), 0, (64, 90), b, 0))
        self.assertFalse(shade.blocked((-5, 5), 0, (60, 270), b, 0))
        self.assertTrue(shade.blocked((-5, 5), 0, (-1, 270), b, 0))

    def test_l_shaped_building(self):
        """The ray crosses the open corner first, then the wing."""
        l = [(0, 0), (20, 0), (20, 20), (15, 20), (15, 5), (0, 5)]
        self.assertAlmostEqual(shade.entry((5, 10), (1, 0), l), 10)
        self.assertIsNone(shade.entry((5, 10), (-1, 0), l))

    def test_overhang(self):
        w = {"x": 0, "y": 0, "facing": 180, "sill": 1, "width": 1, "height": 1, "overhang": {"depth": 0.5}}
        self.assertAlmostEqual(shade.sunlit(w, (45, 180), [], 0), 0.5)
        self.assertAlmostEqual(shade.overhang_depth(w, (45, 180)), 1.0)
        w["overhang"]["depth"] = 1.0
        self.assertAlmostEqual(shade.sunlit(w, (45, 180), [], 0), 0)
        self.assertEqual(shade.sunlit(w, (45, 0), [], 0), 0)       # sun behind the wall
        self.assertIsNone(shade.overhang_depth(w, (45, 0)))

    def test_neighbor_shades_part_of_a_window(self):
        w = {"x": 0, "y": 0, "facing": 180, "sill": 0, "width": 1, "height": 3}
        wall = [{"points": [(-20, -6), (20, -6), (20, -5), (-20, -5)], "height": 6}]
        self.assertAlmostEqual(shade.sunlit(w, (45, 180), wall, 0), 2 / 3)


class CommandTest(unittest.TestCase):
    def run_tool(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            return tool.main([str(a) for a in args]), out.getvalue()

    def test_example(self):
        site = HERE / "example.json"
        self.assertIn("sunrise 06:36, solar noon 11:56, sunset 17:16", self.run_tool("day", site, "2026-12-21")[1])
        self.assertIn("no direct sun", self.run_tool("overhang", site, "2026-04-15", "14:00")[1])
        with tempfile.TemporaryDirectory() as d:
            code, text = self.run_tool("windows", site, "--year", "2026", "--csv", Path(d, "w.csv"))
            self.assertEqual(code, 0, text)
            rows = [r.split(",") for r in Path(d, "w.csv").read_text().splitlines()]
            self.assertEqual(len(rows), 4)
            self.assertEqual(float(rows[1][6]), 0)                # the south window gets no direct sun in June
            self.assertLess(sum(map(float, rows[3][1:])), 700)    # the neighbor shades the east window
            self.assertEqual(self.run_tool("shadows", site, "2026-12-21", "-o", Path(d, "s.svg"))[0], 0)
            ET.parse(Path(d, "s.svg"))

    def test_open_east_and_west_windows_match(self):
        site = tool.read(HERE / "example.json")
        site.update(buildings=[], windows=[{"name": n, "x": 0, "y": 0, "facing": f, "sill": 1, "width": 1, "height": 1} for n, f in (("e", 90), ("w", 270))])
        t = tool.monthly(site, 2026)
        self.assertAlmostEqual(sum(t["e"]) / sum(t["w"]), 1, delta=0.02)

    def test_wrong_input(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "x.json")
            for change in ({"latitude": 95}, {"utc_offset": "6"}, {"buildings": [{"points": [[0, 0], [1, 1]], "height": 3}]}):
                p.write_text(json.dumps({"latitude": 0, "longitude": 0, "utc_offset": 0, **change}))
                self.assertEqual(self.run_tool("day", p, "2026-01-01")[0], 2)
            self.assertEqual(self.run_tool("day", Path(d, "none.json"), "2026-01-01")[0], 2)


if __name__ == "__main__":
    unittest.main()
