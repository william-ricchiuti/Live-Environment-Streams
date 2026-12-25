#!/usr/bin/env python3
"""
Find cameras in streams.geojson. Offline: no camera is contacted.

Usage:
    python scripts/find_streams.py --near 29.95,-90.07                 # the 10 nearest (lat,lon)
    python scripts/find_streams.py --near -7.8,110.4 --radius 25 --limit 0
    python scripts/find_streams.py --country US --text "I-10" --min-height 720 --limit 0 --format m3u > i10.m3u

Exit code: 0 with matches, 1 with none, 2 on bad usage.
"""

import argparse
import json
import math
import os
import re
import sys
from pathlib import Path

GEOJSON_PATH = Path(__file__).parent.parent / "streams.geojson"
EARTH_KM = 6371.0088
NAME_WIDTH = 46


def load(path=GEOJSON_PATH):
    """The list of features in a GeoJSON file laid out like streams.geojson."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or not isinstance(data.get("features"), list):
        raise ValueError("not a GeoJSON FeatureCollection")
    return data["features"]


def distance_km(lat1, lon1, lat2, lon2):
    """Great-circle distance (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * EARTH_KM * math.asin(min(1.0, math.sqrt(a)))


def height(feature):
    """Video height from "WxH", or None where the resolution is unknown."""
    m = re.fullmatch(r"\d+x(\d+)", feature["properties"].get("resolution") or "")
    return int(m.group(1)) if m else None


def find(features, near=None, radius=None, country=None, source=None, url_type=None,
         scene=None, min_height=None, text=None, exact=False):
    """
    List of (distance in km, feature) for the features that pass every filter given.
    With near=(lat, lon) the nearest come first; without it the distance is None and
    the order is the file's.
    """
    want = {"country_code": country, "source_family": source, "url_type": url_type, "scene_type": scene}
    want = {k: v.lower() for k, v in want.items() if v is not None}
    # A number must end where the text ends: I-10 is not I-105.
    words = None if text is None else re.compile(re.escape(text) + r"(?!\d)" * text[-1:].isdigit(), re.I)
    found = []
    for f in features:
        p = f["properties"]
        if any((p.get(k) or "").lower() != v for k, v in want.items()):
            continue
        if words is not None and not words.search(p.get("name") or ""):
            continue
        if exact and p.get("coordinates_quality") != "exact":
            continue
        if min_height is not None and (height(f) or 0) < min_height:
            continue
        km = None
        if near is not None:
            lon, lat = f["geometry"]["coordinates"][:2]
            km = distance_km(near[0], near[1], lat, lon)
            if radius is not None and km > radius:
                continue
        found.append((km, f))
    if near is not None:
        found.sort(key=lambda m: (m[0], m[1]["properties"]["url"]))
    return found


def one_line(text):
    """Text with line breaks and other control characters turned into single spaces."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+", " ", text or "").strip()


def is_approximate(feature):
    return feature["properties"].get("coordinates_quality") != "exact"


def as_table(matches):
    near = any(km is not None for km, _ in matches)
    lines = [f"{'km':>9}  " * near + f"{'name':<{NAME_WIDTH}}  {'type':<5}  url"]
    for km, f in matches:
        p = f["properties"]
        name = one_line(p["name"])
        if len(name) > NAME_WIDTH:
            name = "…" + name[1 - NAME_WIDTH:]  # the end is the specific part: road and junction
        dist = f"{'~' * is_approximate(f)}{km:,.1f}" if near else ""
        lines.append(f"{dist:>9}  " * near + f"{name:<{NAME_WIDTH}}  {p['url_type']:<5}  {one_line(p['url'])}")
    return "\n".join(lines)


def with_distance(properties, km):
    return dict(properties) if km is None else {**properties, "distance_km": round(km, 3)}


def as_json(matches):
    rows = []
    for km, f in matches:
        lon, lat = f["geometry"]["coordinates"][:2]
        rows.append({**with_distance(f["properties"], km), "latitude": lat, "longitude": lon})
    return json.dumps(rows, indent=2, ensure_ascii=False)


def as_geojson(matches):
    features = [{**f, "properties": with_distance(f["properties"], km)} for km, f in matches]
    return json.dumps({"type": "FeatureCollection", "features": features}, indent=2, ensure_ascii=False)


def as_urls(matches):
    return "\n".join(one_line(f["properties"]["url"]) for _, f in matches)


def as_m3u(matches):
    lines = ["#EXTM3U"]
    for _, f in matches:
        lines += [f"#EXTINF:-1,{one_line(f['properties']['name'])}", one_line(f["properties"]["url"])]
    return "\n".join(lines)


FORMATS = {"table": as_table, "json": as_json, "geojson": as_geojson, "urls": as_urls, "m3u": as_m3u}


def lat_lon(value):
    try:
        lat, lon = (float(x) for x in value.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is not LAT,LON, for example 29.95,-90.07")
    if not -90 <= lat <= 90:
        raise argparse.ArgumentTypeError(f"latitude {lat:g} is not between -90 and 90 (the order is LAT,LON)")
    if not -180 <= lon <= 180:
        raise argparse.ArgumentTypeError(f"longitude {lon:g} is not between -180 and 180")
    return lat, lon


def kilometres(value):
    try:
        km = float(value)
    except ValueError:
        km = math.nan
    if not 0 <= km < math.inf:
        raise argparse.ArgumentTypeError(f"{value!r} is not a distance in km")
    return km


def whole_number(value):
    if not re.fullmatch(r"[0-9]+", value):
        raise argparse.ArgumentTypeError(f"{value!r} is not a whole number, 0 or more")
    return int(value)


def join_near(argv):
    """argparse reads the -7.8,110.4 in "--near -7.8,110.4" as an option, so make it --near=-7.8,110.4."""
    out = []
    for arg in argv:
        if out and out[-1] == "--near" and re.match(r"-[\d.]", arg):
            out[-1] = f"--near={arg}"
        else:
            out.append(arg)
    return out


def parse_args(argv):
    parser = argparse.ArgumentParser(
        allow_abbrev=False, description="Find cameras in streams.geojson. No camera is contacted.",
        epilog="Exit code: 0 with matches, 1 with none, 2 on bad usage.")
    parser.add_argument("--near", type=lat_lon, metavar="LAT,LON",
                        help="nearest first; latitude comes first, e.g. 29.95,-90.07 or -7.8,110.4")
    parser.add_argument("--radius", type=kilometres, metavar="KM", help="with --near: only this close")
    parser.add_argument("--limit", type=whole_number, default=10, metavar="N",
                        help="most results to print (default 10, 0 = all)")
    parser.add_argument("--country", metavar="CC", help="country_code, e.g. US")
    parser.add_argument("--source", metavar="NAME", help="source_family, e.g. caltrans (see sources.json)")
    parser.add_argument("--type", choices=["hls", "mjpeg", "mp4"], help="url_type")
    parser.add_argument("--scene", metavar="NAME", help="scene_type, e.g. traffic, highway or urban")
    parser.add_argument("--min-height", type=whole_number, metavar="PX",
                        help="video height, e.g. 720; streams with unknown resolution are left out")
    parser.add_argument("--text", metavar="TEXT", help='in the camera name, any case; "I-10" does not match I-105')
    parser.add_argument("--exact", action="store_true",
                        help="only camera-level positions (coordinates_quality is exact)")
    parser.add_argument("--format", choices=sorted(FORMATS), default="table",
                        help="default table; json and geojson keep each operator's attribution")
    parser.add_argument("--file", type=Path, default=GEOJSON_PATH, metavar="PATH",
                        help="another file with the same fields, e.g. data/NO.json")
    args = parser.parse_args(join_near(argv))
    if args.radius is not None and args.near is None:
        parser.error("--radius needs --near")
    return args


def note(text):
    print(text, file=sys.stderr)


def run(args):
    try:
        features = load(args.file)
    except (OSError, ValueError) as e:
        note(f"cannot read {args.file}: {e}")
        return 2

    filters = dict(near=args.near, radius=args.radius, country=args.country, source=args.source,
                   url_type=args.type, scene=args.scene, text=args.text, exact=args.exact)
    matches = find(features, min_height=args.min_height, **filters)
    if args.min_height:
        unknown = sum(1 for _, f in find(features, **filters) if height(f) is None)
        if unknown:
            note(f"{unknown:,} otherwise matching streams left out: resolution unknown")
    if not matches:
        note("no matching streams")
        return 1

    shown = matches[:args.limit or None]
    print(FORMATS[args.format](shown), flush=True)
    if len(shown) < len(matches):
        note(f"{len(shown):,} of {len(matches):,} matches shown (--limit 0 for all)")
    if args.format == "table" and args.near and any(is_approximate(f) for _, f in shown):
        note("~ approximate: not the camera's own position")
    return 0


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")  # names are not all ASCII
    try:
        return run(args)
    except BrokenPipeError:  # | head
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0


if __name__ == "__main__":
    sys.exit(main())
