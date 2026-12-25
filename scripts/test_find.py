#!/usr/bin/env python3
"""
Offline tests of find_streams.py.

    python scripts/test_find.py
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import find_streams as fs  # noqa: E402

SCRIPT = Path(fs.__file__).resolve()


def camera(name, lat, lon, **props):
    base = {"name": name, "url": f"https://example.org/{len(name)}/{lat},{lon}.m3u8", "country_code": "US",
            "source_family": "caltrans", "scene_type": "traffic", "url_type": "hls", "resolution": None,
            "coordinates_quality": "exact", "attribution": "Operator"}
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": {**base, **props}}


CAMERAS = [
    camera("I-10 at Canal", 29.95, -90.07, resolution="1280x720", source_family="ladotd_511"),
    camera("i-10 at\nCrown Point\r\nhttps://bad.example/", 29.96, -90.08, resolution="320x240"),
    camera("Simpang Tugu Yogyakarta", -7.7829, 110.3671, country_code="ID", coordinates_quality="city",
           scene_type="urban", attribution="Dishub Yogyakarta"),
    camera("Tromsø – E8", 69.65, 18.96, country_code="NO", url_type="mjpeg", resolution="1920x1080"),
]


def names(matches):
    return [f["properties"]["name"][:9] for _, f in matches]


class TextTests(unittest.TestCase):
    def test_a_number_ends_where_the_text_ends(self):
        roads = [camera(n, 1, 1) for n in ("I-10: Olympic", "I-105 : (844)", "South of I-10")]
        self.assertEqual(len(fs.find(roads, text="i-10")), 2)
        self.assertEqual(len(fs.find(roads, text="I-1")), 0)
        self.assertEqual(len(fs.find(roads, text="")), 3)
        self.assertEqual(len(fs.find(roads, text="(844")), 1)


class DistanceTests(unittest.TestCase):
    def test_known_distances(self):
        degree = 6371.0088 * 3.141592653589793 / 180
        self.assertAlmostEqual(fs.distance_km(0, 0, 0, 1), degree, places=6)
        self.assertAlmostEqual(fs.distance_km(89, 0, 90, 123), degree, places=6)
        self.assertAlmostEqual(fs.distance_km(0, 0, 0, 180), degree * 180, places=6)
        self.assertEqual(fs.distance_km(29.95, -90.07, 29.95, -90.07), 0)
        # New York JFK to London Heathrow is 5,540 km, Los Angeles to San Francisco 543 km.
        self.assertAlmostEqual(fs.distance_km(40.6398, -73.7789, 51.4775, -0.4614), 5540, delta=5)
        self.assertAlmostEqual(fs.distance_km(33.9425, -118.4081, 37.6190, -122.3749), 543, delta=2)

    def test_antimeridian(self):
        self.assertAlmostEqual(fs.distance_km(0, 179.5, 0, -179.5), fs.distance_km(0, 0, 0, 1), places=6)
        across = [camera("far", 0, 170), camera("near", 0, -179.9)]
        self.assertEqual(names(fs.find(across, near=(0, 179.9))), ["near", "far"])


class FindTests(unittest.TestCase):
    def test_nearest_first_and_radius(self):
        self.assertEqual(names(fs.find(CAMERAS, near=(-7.8, 110.4)))[0], "Simpang T")
        self.assertEqual(names(fs.find(CAMERAS, near=(29.95, -90.07), radius=5)), ["I-10 at C", "i-10 at\nC"])

    def test_filters(self):
        for filters, want in [
                ({}, 4), ({"country": "us"}, 2), ({"source": "ladotd_511"}, 1), ({"url_type": "mjpeg"}, 1),
                ({"scene": "urban"}, 1), ({"min_height": 720}, 2), ({"min_height": 0}, 4), ({"text": "I-10"}, 2),
                ({"exact": True}, 3), ({"country": "US", "min_height": 720}, 1), ({"country": "XX"}, 0)]:
            self.assertEqual(len(fs.find(CAMERAS, **filters)), want, filters)

    def test_without_near_the_file_order_is_kept(self):
        self.assertEqual([f for _, f in fs.find(CAMERAS)], CAMERAS)

    def test_published_file(self):
        features = fs.load()
        found = fs.find(features, near=(29.95, -90.07), radius=20)
        self.assertTrue(found)
        self.assertEqual({f["properties"]["source_family"] for _, f in found}, {"ladotd_511"})


class CommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.path = Path(cls.tmp.name) / "cameras.geojson"
        cls.path.write_text(json.dumps({"type": "FeatureCollection", "features": CAMERAS}), encoding="utf-8")

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = fs.main(["--file", str(self.path), *args])
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def test_table(self):
        code, out, err = self.run_main("--near", "-7.8,110.4", "--limit", "2")
        rows = out.splitlines()
        self.assertEqual((code, len(rows)), (0, 3))
        self.assertRegex(rows[1], r"^ +~4\.\d  Simpang Tugu Yogyakarta +hls +https://\S+$")
        self.assertNotIn("~", rows[2])
        self.assertIn("2 of 4 matches", err)
        self.assertIn("approximate", err)
        self.assertEqual(self.run_main("--near=-7.8,110.4", "--limit", "2")[1], out)

    def test_json_keeps_attribution(self):
        rows = json.loads(self.run_main("--format", "json", "--country", "ID", "--near", "-7.8,110.4")[1])
        self.assertEqual((rows[0]["attribution"], rows[0]["latitude"]), ("Dishub Yogyakarta", -7.7829))
        self.assertAlmostEqual(rows[0]["distance_km"], 4.1, delta=0.1)

    def test_geojson_is_the_same_layout(self):
        data = json.loads(self.run_main("--format", "geojson", "--limit", "0")[1])
        self.assertEqual(data, {"type": "FeatureCollection", "features": CAMERAS})

    def test_urls(self):
        out = self.run_main("--format", "urls", "--text", "i-10")[1]
        self.assertEqual(out.splitlines(), [f["properties"]["url"] for f in CAMERAS[:2]])

    def test_m3u_line_breaks_in_names(self):
        lines = self.run_main("--format", "m3u", "--country", "US")[1].split("\n")
        self.assertEqual(lines[0], "#EXTM3U")
        self.assertEqual(lines[3], "#EXTINF:-1,i-10 at Crown Point https://bad.example/")
        self.assertEqual(lines[4:], [CAMERAS[1]["properties"]["url"], ""])

    def test_unknown_resolution_is_mentioned(self):
        code, _, err = self.run_main("--min-height", "720")
        self.assertEqual(code, 0)
        self.assertIn("1 otherwise matching streams left out: resolution unknown", err)

    def test_nothing_found(self):
        code, out, err = self.run_main("--text", "no such road")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("no matching streams", err)

    def test_bad_usage(self):
        for args, message in [
                (["--near", "95,10"], "latitude 95"), (["--near", "-90.07,-190"], "latitude -90.07"),
                (["--near", "10,181"], "longitude 181"), (["--near", "nan,0"], "latitude nan"),
                (["--near", "here"], "is not LAT,LON"), (["--near", "1,2,3"], "is not LAT,LON"),
                (["--radius", "5"], "--radius needs --near"), (["--near", "1,2", "--radius", "nan"], "distance"),
                (["--limit", "-1"], "whole number"), (["--min-height", "720p"], "whole number"),
                (["--type", "rtsp"], "invalid choice"), (["--file", "/no/such/file"], "cannot read")]:
            code, out, err = self.run_main(*args)
            self.assertEqual((code, out), (2, ""), args)
            self.assertIn(message, err)

    def test_ascii_terminal(self):
        run = subprocess.run([sys.executable, str(SCRIPT), "--file", str(self.path), "--country", "NO"],
                             capture_output=True, env={**os.environ, "PYTHONIOENCODING": "ascii"})
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Tromsø – E8", run.stdout.decode("utf-8"))

    @unittest.skipIf(os.name == "nt", "POSIX pipes")
    def test_closed_pipe_is_quiet(self):
        proc = subprocess.Popen([sys.executable, str(SCRIPT), "--limit", "0", "--format", "json"],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        proc.stdout.readline()
        proc.stdout.close()
        err = proc.stderr.read()
        proc.stderr.close()
        self.assertEqual((proc.wait(), err), (0, b""))


if __name__ == "__main__":
    unittest.main()
