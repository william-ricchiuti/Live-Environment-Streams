#!/usr/bin/env python3
"""
Offline checks of the published files: streams.geojson, data/, sources.json,
scripts/corrections.json and the totals quoted in README.md and llms.txt.

    python scripts/test_dataset.py
"""

import json
import re
import sys
import unittest
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(Path(__file__).parent))
import export_from_sqlite as ex  # noqa: E402

KEYS = {"name", "url", "display_name", "country_code", "environment", "source_family", "quality_tier",
        "scene_type", "url_type", "resolution", "coordinates_quality", "status", "last_verified",
        "source_url_requires", "attribution"}
ENUMS = {"url_type": {"hls", "mjpeg", "mp4"}, "coordinates_quality": {"exact", "city", "country_centroid"},
         "status": {"active"}, "quality_tier": {"premium", "high", "standard", "low"},
         "environment": set(ex.ENVIRONMENT_MAP.values())}
# Rough country boxes (lat min, lat max, lng min, lng max): they catch swapped coordinates.
BOXES = {"US": (18, 72, -180, -66), "ID": (-11, 6.5, 95, 141.1), "TH": (5.5, 20.6, 97, 106),
         "NO": (57.5, 81, 4, 32), "TW": (21.8, 25.5, 119, 122.3), "DE": (47.2, 55.1, 5.8, 15.1)}

CORRECTIONS = ex.load_corrections()
FIXES = {ex.normalised_url_key(u): fix for u, fix in CORRECTIONS.items()}


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def problems(feature):
    p, c = feature["properties"], feature["geometry"]["coordinates"]
    if set(p) != KEYS:
        return [f"keys {sorted(set(p) ^ KEYS)}"]
    out = [f"{k}={p[k]!r}" for k, allowed in ENUMS.items() if p[k] not in allowed]
    family = p["source_family"]
    if family not in ex.PUBLISHED_FAMILIES:
        out.append(f"source_family {family!r} is not published")
    else:
        reason = ex.url_exclusion(p["url"], family)
        if reason:
            out.append(reason)
        fix = FIXES.get(ex.normalised_url_key(p["url"]), {})
        if p["attribution"] != fix.get("attribution", ex.PUBLISHED_FAMILIES[family][0]):
            out.append("attribution differs from the export script")
    if (p["url_type"] == "hls") != p["url"].endswith(".m3u8"):
        out.append(f"url_type={p['url_type']!r} for {p['url']}")
    if re.search(r"\s", p["url"]):
        out.append("whitespace in url")
    box = BOXES.get(p["country_code"])
    if not (box and len(c) == 2 and box[0] <= c[1] <= box[1] and box[2] <= c[0] <= box[3]):
        out.append(f"coordinates {c} are not in {p['country_code']}")
    if p["last_verified"] is not None:
        when = datetime.fromisoformat(p["last_verified"])
        if when.tzinfo is None or not datetime(2025, 1, 1, tzinfo=timezone.utc) <= when <= datetime.now(timezone.utc):
            out.append(f"last_verified={p['last_verified']!r}")
    if feature["type"] != "Feature" or feature["geometry"]["type"] != "Point":
        out.append("not a point feature")
    if not (p["name"] and p["display_name"]):
        out.append("empty name")
    if p["scene_type"] not in ex.ENVIRONMENT_MAP:
        out.append(f"scene_type={p['scene_type']!r}")
    return out


class DatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.features = json.loads(read("streams.geojson"))["features"]
        cls.props = [f["properties"] for f in cls.features]
        cls.sources = json.loads(read("sources.json"))

    def test_every_feature(self):
        bad = [(f["properties"].get("name"), problems(f)) for f in self.features if problems(f)]
        self.assertEqual(bad, [])

    def test_no_duplicate_urls(self):
        keys = Counter(ex.normalised_url_key(p["url"]) for p in self.props)
        self.assertEqual([k for k, n in keys.items() if n > 1], [])

    def test_exact_positions_are_not_shared_by_three(self):
        # Unless scripts/corrections.json says that they are views of one site.
        at = Counter(tuple(round(x, 4) for x in f["geometry"]["coordinates"]) for f in self.features)
        bad = [f["properties"]["name"] for f in self.features
               if f["properties"]["coordinates_quality"] == "exact"
               and FIXES.get(ex.normalised_url_key(f["properties"]["url"]), {}).get("coordinates_quality") != "exact"
               and at[tuple(round(x, 4) for x in f["geometry"]["coordinates"])] >= 3]
        self.assertEqual(bad, [])

    def test_shreveport_cameras_are_in_shreveport(self):
        # shr-cam-* rows once had positions made up from the camera number, 250+ km away.
        for f in self.features:
            if "/shr-cam-" in f["properties"]["url"]:
                lng, lat = f["geometry"]["coordinates"]
                self.assertTrue(32.3 < lat < 32.7 and -94.1 < lng < -93.5, f["properties"]["name"])

    def test_us_labels_follow_the_names(self):
        bad = [p["name"] for p in self.props
               if p["country_code"] == "US" and p["display_name"] != ex.us_label(p["name"])]
        self.assertEqual(bad, [], "display_name must be us_label(name)")

    def test_sources_json(self):
        counts = Counter(p["source_family"] for p in self.props)
        self.assertEqual({k: v["stream_count"] for k, v in self.sources.items()}, dict(counts))
        self.assertEqual(set(self.sources), set(ex.PUBLISHED_FAMILIES))
        for family, meta in self.sources.items():
            self.assertEqual(meta["attribution"], ex.PUBLISHED_FAMILIES[family][0], family)

    def test_country_files(self):
        want = {}
        for f in self.features:
            want.setdefault(f["properties"]["country_code"], []).append(f)
        got = {p.stem: json.loads(p.read_text(encoding="utf-8"))["features"]
               for p in (ROOT / "data").glob("*.json")}
        self.assertEqual(sorted(got), sorted(want))
        for cc in want:
            self.assertTrue(got[cc] == want[cc], f"data/{cc}.json: run regenerate_country_files.py")

    def test_corrections_are_applied(self):
        by_key = {ex.normalised_url_key(f["properties"]["url"]): f for f in self.features}
        for url, fix in CORRECTIONS.items():
            key = ex.normalised_url_key(url)
            if "drop" in fix:
                self.assertNotIn(key, by_key)
                continue
            f = by_key.get(key)
            if f is None:
                continue  # the camera has left the pool since
            if "position" in fix:
                self.assertEqual(f["geometry"]["coordinates"], fix["position"], url)
            for key in ("name", "scene_type", "coordinates_quality", "attribution"):
                if key in fix:
                    self.assertEqual(f["properties"][key], fix[key], url)

    def test_version_is_the_same_everywhere(self):
        version, date = re.search(r"(?m)^## \[(\d+\.\d+\.\d+)\] - (\S+)$", read("CHANGELOG.md")).groups()
        citation = read("CITATION.cff")
        self.assertIn(f"\nversion: {version}\ndate-released: {date}\n", citation)
        for name in ("README.md", "llms.txt"):
            self.assertIn(f"`v{version}`", read(name), name)

    def test_totals_in_the_docs(self):
        def count(test):
            return f"{sum(1 for p in self.props if test(p)):,}"
        total = f"{len(self.props):,}"
        exact_hls = count(lambda p: p["url_type"] == "hls" and p["coordinates_quality"] == "exact")
        hd = count(lambda p: p["resolution"] and int(p["resolution"].split("x")[1]) >= 720)
        undated = count(lambda p: p["last_verified"] is None)
        head = f"**{total} streams · {len({p['country_code'] for p in self.props})} countries"
        readme, llms = read("README.md"), read("llms.txt")

        def says(name, text, *phrases):
            missing = [x for x in phrases if x not in text]
            self.assertEqual(missing, [], f"{name} doesn't say this")
        fresh = [p for p in self.props if (p["last_verified"] or "") >= "2026-08-05"]
        recent = sum(1 for p in fresh if p["url_type"] == "hls" and p["coordinates_quality"] == "exact")
        coded = count(lambda p: re.fullmatch(r"Maryland \w+", p["name"]))
        permits = {k for k, v in self.sources.items() if v["terms_result"] == "permits"}
        licensed = count(lambda p: p["source_family"] in permits and "not confirmed" not in p["attribution"])
        results = Counter(v["terms_result"] for v in self.sources.values())
        says("README.md", readme, f"{total} public live camera streams", f"{head} · {len(self.sources)} sources", f"# {exact_hls} streams",
             f"# {hd} streams", f"# {recent:,} streams", f"{undated} of the {total} have no",
             f"{len(fresh):,} streams were checked", f"{coded} Maryland cameras have only a code",
             f"`null` ({count(lambda p: p['resolution'] is None)} streams)",
             f"{len(permits)} of the {len(self.sources)} sources ({licensed} streams)")
        says("llms.txt", llms, head, f"# {exact_hls} streams", f"all {total} streams",
             f"{hd} streams are 720p+", f"null for {undated} streams", f"{len(fresh):,} streams have a time",
             f"{len(permits)} of the {len(self.sources)} sources",
             *(f"`{k}` ({n})" for k, n in results.items() if k != "permits"))
        says("SOURCES-REVIEW.md", read("SOURCES-REVIEW.md"), *(f"`{family}`" for family in self.sources))
        says("CONTRIBUTING.md", read("CONTRIBUTING.md"), f"All {total} streams")
        for key in ("country_code", "environment", "url_type", "coordinates_quality", "source_family"):
            for value, n in Counter(p[key] for p in self.props).items():
                if value.startswith(("atcs-", "cctv-")):
                    continue  # one combined row
                self.assertRegex(readme, rf"(?m)^\| `?{re.escape(value)}`? \| {n:,} \|", f"{key} table")
                if key == "source_family":
                    self.assertRegex(llms, rf"(?m)^\| {re.escape(value)} \| [^|]+ \| {n:,} \|", "llms.txt table")
        cities = {k: v["stream_count"] for k, v in self.sources.items() if k.startswith(("atcs-", "cctv-"))}
        self.assertRegex(readme, rf"\| {len(cities)} Indonesian city families .* \| {sum(cities.values()):,} \|")


if __name__ == "__main__":
    unittest.main()
