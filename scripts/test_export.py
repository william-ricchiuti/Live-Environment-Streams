#!/usr/bin/env python3
"""
Offline tests for export_from_sqlite.py, on a small made-up database.

    python scripts/test_export.py
"""

import contextlib
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import export_from_sqlite as ex  # noqa: E402

COLUMNS = ("url", "title", "display_name", "lat", "lng", "country_code", "source", "category",
           "scene_type", "width", "height", "last_validated", "quality_tier", "source_kind",
           "geolocation_confidence", "quarantine_until", "status")
MNDOT = "https://video.dot.state.mn.us/public/{}.stream/playlist.m3u8"


def row(url, **kw):
    base = dict(url=url, title="US - Minnesota - Test", display_name="Minnesota Test, USA", lat=45.0,
                lng=-93.0, country_code="US", source="mndot", category="traffic", scene_type="traffic",
                width=1280, height=720, last_validated="2026-11-01 10:00:00", quality_tier="high",
                source_kind="video", geolocation_confidence=0.9, quarantine_until=None,
                status="validated")
    base.update(kw)
    return tuple(base[c] for c in COLUMNS)


class ExportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = self.dir / "streams.db"

    def write(self, *rows):
        conn = sqlite3.connect(self.db)
        conn.execute(f"CREATE TABLE streams ({', '.join(COLUMNS)})")
        conn.executemany(f"INSERT INTO streams VALUES ({', '.join('?' * len(COLUMNS))})", rows)
        conn.commit()
        conn.close()

    def build(self, *rows, corrections=None):
        self.write(*rows)
        data, _, excluded = ex.build(self.db, 0, corrections or {})
        return {f["properties"]["url"]: f for f in data["features"]}, dict(excluded)

    def test_good_row(self):
        out, excluded = self.build(row(MNDOT.format("a")))
        p = out[MNDOT.format("a")]["properties"]
        self.assertEqual(excluded, {})
        self.assertEqual((p["url_type"], p["resolution"], p["coordinates_quality"], p["last_verified"]),
                         ("hls", "1280x720", "exact", "2026-11-01T10:00:00+00:00"))

    def test_policy(self):
        u = MNDOT.format("x")
        out, excluded = self.build(
            row(u + "?token=SECRET"),
            row("https://video.dot.state.mn.us/token=SECRET/playlist.m3u8"),
            row("https://evil-video.dot.state.mn.us.example.com/a.m3u8"),
            row("https://user:pw@video.dot.state.mn.us/a.m3u8"),
            row("https://cdn3.wowza.com/a.m3u8", source="goakamai_hdot"),
            row("https://restreamer.salatiga.go.id/a.m3u8", source="salatiga"),
            row("https://example.org/a.m3u8", source="never-seen"),
            row(u, status="rejected"))
        self.assertEqual(out, {})
        self.assertEqual(excluded, {
            "query_param": 1, "session_or_bearer_path": 1, "host_not_in_family": 1,
            "credentials_in_url": 1, "licence:goakamai_hdot": 1, "licence:cctv-salatiga": 1,
            "not_reviewed:never-seen": 1})

    def test_session_paths_and_malformed_urls(self):
        base = "https://video.dot.state.mn.us/public/"
        paths = ("access_token=S/a.m3u8", "token/S/a.m3u8", "bearer/S/a.m3u8", "st=1~exp=2~hmac=3/a.m3u8",
                 "hdnts=S/a.m3u8", "%74oken=S/a.m3u8", "a.m3u8,sid=S", "a/chunklist_w123.m3u8",
                 "a/chunklist_b800_w123.m3u8", "a/media_w123.m3u8", "eyJhbGciOiJIUzI1/a.m3u8")
        out, excluded = self.build(*(row(base + p) for p in paths))
        self.assertEqual((out, excluded), ({}, {"session_or_bearer_path": len(paths)}))
        for url, why in (("https://evil.example\\.video.dot.state.mn.us/a", "malformed_url"),
                         ("https://video.dot.state.mn.us:x/a", "malformed_url"),
                         ("https://[bad/a", "malformed_url"), (base + "a\nb", "malformed_url"),
                         (base + "a.jpg", "not_hls_mjpeg_or_mp4"),
                         (base + "a;jsessionid=S", "fragment_or_path_params"),
                         ("https://evilvideo.dot.state.mn.us/a", "host_not_in_family"),
                         ("rtsp://video.dot.state.mn.us/a", "non_http_url")):
            self.assertEqual(ex.url_exclusion(url, "mndot"), why, url)

    def test_row_state(self):
        u = [MNDOT.format(i) for i in range(9)]
        out, excluded = self.build(
            row(u[0], quarantine_until=5), row(u[1], quarantine_until="soon"), row(u[2], quarantine_until="nan"),
            row(u[3], source_kind="image"), row(u[4], lat=0, lng=0), row(u[5], last_validated="20261101"),
            row(u[6], last_validated="inf"), row(u[7], geolocation_confidence="high"),
            row(u[8], last_validated=1793527200000, geolocation_confidence=0.3, source_kind="mjpeg"))
        self.assertEqual(excluded, {"currently_quarantined": 3, "bad_coordinates": 1,
                                    "unparseable_last_validated": 2, "bad_number": 1})
        self.assertEqual(list(out), [u[8]])
        p = out[u[8]]["properties"]
        self.assertEqual((p["last_verified"], p["coordinates_quality"], p["url_type"]),
                         ("2026-11-01T10:00:00+00:00", "country_centroid", "mjpeg"))

    def test_corrections_survive_a_changed_scheme_host_case_or_port(self):
        a = MNDOT.format("a")
        fixes = {a: {"drop": "x"}, MNDOT.format("b"): {"name": "Fixed", "coordinates_quality": "city"}}
        out, excluded = self.build(
            row(a.replace("https", "http")), row(a.replace("video", "VIDEO")), row(a.replace(".us/", ".us:443/")),
            row(MNDOT.format("b")), row(MNDOT.format("b").replace("https", "http")), corrections=fixes)
        self.assertEqual(excluded, {"dropped_by_correction": 3, "duplicate_url": 1})
        p = out[MNDOT.format("b")]["properties"]
        self.assertEqual((p["name"], p["coordinates_quality"]), ("Fixed", "city"))

    def test_missing_database(self):
        argv = ["x", "--db", str(self.db), "--out", str(self.dir / "o.geojson")]
        with mock.patch.object(sys, "argv", argv), self.assertRaises(SystemExit) as stop:
            ex.main()
        self.assertIn("cannot read", stop.exception.code)
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_bad_corrections_file(self):
        for extra in ('"postion": [1, 2]', '"position": [45, -93]'):
            path = self.dir / "c.json"
            path.write_text('{"corrections": [{"url": "https://a.b/c", %s}]}' % extra)
            with self.assertRaises(ValueError):
                ex.load_corrections(path)

    def test_main_writes_the_file_and_never_the_database(self):
        self.db = self.dir / "cams #1?.db"
        self.write(row(MNDOT.format("b"), title="B \u00e5"), row(MNDOT.format("a"), title="A"))
        before, out = self.db.read_bytes(), self.dir / "streams.geojson"
        with mock.patch.object(sys, "argv", ["x", "--db", str(self.db), "--out", str(out)]), \
                contextlib.redirect_stderr(io.StringIO()):
            ex.main()
        raw = out.read_bytes()
        self.assertNotIn(b"\r\n", raw)
        self.assertEqual([f["properties"]["name"] for f in json.loads(raw.decode("utf-8"))["features"]],
                         ["A", "B \u00e5"])
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), [self.db.name, "streams.geojson"])

    def test_duplicates_and_spaces(self):
        out, excluded = self.build(row(MNDOT.format("a")), row(MNDOT.format("a").replace("https", "http")),
                                   row(MNDOT.format(" b")))
        self.assertEqual(excluded, {"duplicate_url": 1})
        self.assertIn(MNDOT.format("%20b"), out)

    def test_corrections(self):
        a, b, c, d = (MNDOT.format(x) for x in "abcd")
        out, excluded = self.build(row(a), row(b), row(c), row(d, lat=46), corrections={
            a: {"position": [-94.5, 46.5], "name": "US - Minnesota - Moved", "scene_type": "urban",
                "attribution": "Someone else"},
            d: {"drop": "duplicate"}})
        self.assertEqual(excluded, {"dropped_by_correction": 1})
        self.assertEqual(out[a]["geometry"]["coordinates"], [-94.5, 46.5])
        p = out[a]["properties"]
        self.assertEqual((p["name"], p["display_name"], p["environment"], p["coordinates_quality"]),
                         ("US - Minnesota - Moved", "Minnesota Moved, USA", "urban", "exact"))
        self.assertEqual(p["attribution"], "Someone else")
        # b and c stay on the shared point, so they stay at town level after a has moved.
        self.assertEqual({out[x]["properties"]["coordinates_quality"] for x in (b, c)}, {"city"})

    def test_blank_title_falls_back_to_the_label(self):
        out, _ = self.build(row(MNDOT.format("a"), title="  ", display_name="Real  name"))
        self.assertEqual(out[MNDOT.format("a")]["properties"]["name"], "Real name")

    def test_us_label(self):
        self.assertEqual(ex.us_label("US - Delaware - US 13 @ I-295"), "Delaware US 13 @ I-295, USA")
        self.assertEqual(ex.us_label("Virginia I-66 / MM 46.9"), "Virginia I-66 / MM 46.9, USA")

    def test_empty_export_keeps_the_old_file(self):
        self.write()
        out = self.dir / "streams.geojson"
        out.write_text("old")
        with mock.patch.object(sys, "argv", ["x", "--db", str(self.db), "--out", str(out)]), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stop:
            ex.main()
        self.assertNotIn(stop.exception.code, (0, None))
        self.assertEqual(out.read_text(), "old")


if __name__ == "__main__":
    unittest.main()
