#!/usr/bin/env python3
"""
Offline tests for export_from_sqlite.py, on a small made-up database.

    python scripts/test_export.py
"""

import contextlib
import io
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

    def test_us_label(self):
        self.assertEqual(ex.us_label("US - Delaware - US 13 @ I-295", "Delaware US 13 @, USA"),
                         "Delaware US 13 @ I-295, USA")
        self.assertEqual(ex.us_label("Virginia I-66 / MM 46.9", "Virginia I-66 MM 46.9, USA"),
                         "Virginia I-66 MM 46.9, USA")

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
