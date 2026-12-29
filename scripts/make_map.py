#!/usr/bin/env python3
"""
Draw docs/map.svg, a picture of where the cameras in streams.geojson are.

There is no basemap: every dot is one or more cameras. The same data always gives the
same bytes, so the picture can be checked in CI.

Usage:
    python scripts/make_map.py            # write docs/map.svg, print the count per panel
    python scripts/make_map.py --check    # exit 1 if docs/map.svg is out of date
"""

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent.parent
GEOJSON_PATH = ROOT / "streams.geojson"
SVG_PATH = ROOT / "docs" / "map.svg"

WIDTH, HEIGHT = 800, 738
FONT = "system-ui,-apple-system,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif"
CELL = 0.6           # dots closer than this many units are drawn as one bigger dot
GROUND, INK, DIM = "#0c0f16", "#f3ead9", "#a9a498"
HEADLIGHT, AMBER, TAILLIGHT = "#fff3d6", "#ffb347", "#ff4d3d"

COUNTRIES = {"US": "United States", "ID": "Indonesia", "NO": "Norway", "TH": "Thailand",
             "TW": "Taiwan", "DE": "Germany"}

# Country, title, map area (left, top, width, height), degrees shown (west, east, south, north),
# scale bar in km. The degrees are fitted into the area without stretching.
PANELS = [
    ("US", None, (30, 50, 740, 380), (-124.6, -74.6, 28.6, 48.4), 500),
    ("ID", "Indonesia", (30, 530, 262, 148), (99.9, 115.8, -9.2, 1.0), 500),
    ("NO", "Norway", (330, 530, 130, 148), (4.4, 31.2, 57.7, 71.2), 500),
    ("TH", "Thailand", (498, 530, 78, 148), (97.3, 105.8, 5.6, 20.5), 200),
    ("TW", "Taiwan", (614, 530, 156, 148), (121.67, 121.81, 25.07, 25.165), 5),
]

# Labels on the map: panel, name, source_family to count or None, degrees (lon, lat), text-anchor.
LABELS = [
    ("US", "Seattle", "seattle_sdot", (-121.3, 47.3), "start"),
    ("US", "California", "caltrans", (-118.4, 37.6), "start"),
    ("US", "Minnesota", "mndot", (-91.2, 45.2), "start"),
    ("US", "Iowa", "iowa_dot", (-89.6, 41.7), "start"),
    ("US", "Louisiana", "ladotd_511", (-88.9, 30.3), "start"),
    ("US", "Virginia", "vdot", (-78.9, 35.3), "middle"),
    ("US", "Maryland", "mdsha", (-79.8, 39.3), "end"),
    ("US", "Delaware", "deldot", (-74.6, 40.5), "end"),
    ("ID", "Sumatra", None, (102.9, -0.3), "start"),
    ("ID", "Java", None, (109.6, -5.6), "middle"),
    ("ID", "Bali", None, (115.2, -7.3), "middle"),
    ("TW", "Keelung", None, (121.808, 25.089), "end"),
]


def num(x):
    """At most one decimal, without a trailing .0."""
    return f"{x:.1f}".removesuffix(".0")


def projection(area, box):
    """Equirectangular, with longitude scaled by the cosine of the middle latitude."""
    left, top, width, height = area
    west, east, south, north = box
    squeeze = math.cos(math.radians((south + north) / 2))
    scale = min(width / ((east - west) * squeeze), height / (north - south))
    x0 = left + (width - (east - west) * squeeze * scale) / 2
    y0 = top + (height - (north - south) * scale) / 2
    return (lambda lon, lat: (x0 + (lon - west) * squeeze * scale, y0 + (north - lat) * scale)), scale


def text(x, y, body, size, fill=INK, anchor="start", weight=400, halo=False):
    if halo:  # drawn twice, outline first: not every renderer knows paint-order
        return (text(x, y, body, size, GROUND, anchor, weight)
                .replace(">", f' stroke="{GROUND}" stroke-width="4" stroke-linejoin="round" aria-hidden="true">', 1)
                + text(x, y, body, size, fill, anchor, weight))
    out = f'<text x="{num(x)}" y="{num(y)}" font-size="{size}" fill="{fill}"'
    if anchor != "start":
        out += f' text-anchor="{anchor}"'
    if weight != 400:
        out += f' font-weight="{weight}"'
    return out + f">{body}</text>"


def dots(cameras, project):
    """Glow and core circles for one panel, as two lists of SVG lines."""
    cells = Counter()
    for lon, lat, exact in cameras:
        x, y = project(lon, lat)
        cells[(round(x / CELL), round(y / CELL), exact)] += 1
    glow, core = {True: [], False: []}, {True: [], False: []}
    for (cx, cy, exact), n in sorted(cells.items()):
        at = f'<circle cx="{num(cx * CELL)}" cy="{num(cy * CELL)}"'
        size = math.log2(n)
        glow[exact].append(f'{at} r="{num(3.6 + 1.3 * size)}"/>')
        core[exact].append(f'{at} r="{num(0.7 + 0.35 * size)}"/>')
    return glow, core


def scale_bar(area, scale, km):
    length = km / 111.195 * scale
    x, y = area[0], area[1] + area[3] + 16
    return [f'<path d="M{num(x)} {num(y - 4)}v4h{num(length)}v-4" fill="none" stroke="{DIM}"/>',
            text(x + length + 6, y + 1, f"{km} km", 15, DIM)]


def sign(x, y, total, countries):
    """The totals, on a green highway sign in the empty part of the US panel."""
    return [
        f'<path d="M{x + 45} {y + 90}v36M{x + 175} {y + 90}v36" stroke="#4b505a" stroke-width="5"/>',
        f'<rect x="{x}" y="{y}" width="220" height="92" rx="9" fill="#0b5a3c"/>',
        f'<rect x="{x + 4}" y="{y + 4}" width="212" height="84" rx="6" fill="none" stroke="#f4f7f2" stroke-width="2"/>',
        text(x + 110, y + 46, f"{total:,}", 36, "#f4f7f2", "middle", 700),
        text(x + 110, y + 71, f"cameras · {countries} countries", 17, "#f4f7f2", "middle", 600)]


def draw(features):
    """The SVG text, and lines about what is in each panel."""
    by_country = {}
    for f in features:
        p = f["properties"]
        lon, lat = f["geometry"]["coordinates"][:2]
        by_country.setdefault(p["country_code"], []).append((lon, lat, p["coordinates_quality"] == "exact"))
    families = Counter(f["properties"]["source_family"] for f in features)
    exact = sum(1 for cameras in by_country.values() for c in cameras if c[2])

    glow, core, over, report, missing = {True: [], False: []}, {True: [], False: []}, [], [], []
    for cc, title, area, box, km in PANELS:
        cameras = by_country.get(cc, [])
        west, east, south, north = box
        inside = [c for c in cameras if west <= c[0] <= east and south <= c[1] <= north]
        outside = len(cameras) - len(inside)
        report.append(f"{cc}: {len(inside):,} in the panel" + (f", {outside:,} outside it" if outside else ""))
        if outside:
            missing.append(f"{COUNTRIES[cc]} {outside:,} outside the panel")
        project, scale = projection(area, box)
        for target, part in zip((glow, core), dots(inside, project)):
            for key in target:
                target[key] += part[key]
        over += scale_bar(area, scale, km)
        if title:
            over += [text(area[0], area[1] - 36, title, 20, INK, weight=600),
                     text(area[0], area[1] - 14, f"{len(cameras):,}", 20, AMBER, weight=600)]
        else:
            over.append(text(area[0], 42, f'United States <tspan fill="{AMBER}">{len(cameras):,}</tspan>',
                             22, weight=600))
        for panel, name, family, (lon, lat), anchor in LABELS:
            if panel != cc:
                continue
            x, y = project(lon, lat)
            if family:
                name += f' <tspan fill="{AMBER}">{families[family]:,}</tspan>'
            over.append(text(x, y, name, 17 if family else 15, INK if family else DIM, anchor, 600, halo=True))
    shown = {panel[0] for panel in PANELS}
    for cc in sorted(set(by_country) - shown):
        report.append(f"{cc}: {len(by_country[cc]):,}, no panel")
        missing.append(f"{COUNTRIES.get(cc, cc)} {len(by_country[cc]):,}")

    counts = ", ".join(f"{COUNTRIES.get(cc, cc)} {len(v):,}"
                       for cc, v in sorted(by_country.items(), key=lambda kv: (-len(kv[1]), kv[0])))
    desc = (f"Dots on a dark ground, one or more cameras each, with no coastlines or borders. {counts}. "
            f"White dots: camera-level position ({exact:,}). Red dots: approximate position "
            f"({len(features) - exact:,}). The panels have different scales.")
    if missing:
        desc += f" Not drawn: {'; '.join(missing)}."

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
        f'aria-labelledby="t d" font-family="{FONT}">',
        f'<title id="t">Map of {len(features):,} public live cameras in {len(by_country)} countries</title>',
        f'<desc id="d">{desc}</desc>',
        f'<rect width="{WIDTH}" height="{HEIGHT}" rx="14" fill="{GROUND}"/>',
        "<defs>",
        *(f'<radialGradient id="{key}"><stop stop-color="{colour}" stop-opacity="{opacity}"/>'
          f'<stop offset="1" stop-color="{colour}" stop-opacity="0"/></radialGradient>'
          for key, colour, opacity in (("amber", AMBER, 0.4), ("red", TAILLIGHT, 0.7))),
        "</defs>",
        # The centre line of a road divides the US from the smaller panels.
        '<path d="M30 468H770" stroke="#e0a526" stroke-width="3" stroke-dasharray="26 16" opacity="0.75"/>']
    for fill, circles in [("url(#amber)", glow[True]), ("url(#red)", glow[False]),
                          (HEADLIGHT, core[True]), (TAILLIGHT, core[False])]:
        out += [f'<g fill="{fill}">', *circles, "</g>"]
    out += sign(214, 106, len(features), len(by_country))
    out += over
    y = HEIGHT - 13
    out += [f'<circle cx="35" cy="{y - 5}" r="4" fill="{HEADLIGHT}"/>', text(46, y, "exact position", 16, DIM),
            f'<circle cx="179" cy="{y - 5}" r="4" fill="{TAILLIGHT}"/>',
            text(190, y, "approximate position", 16, DIM)]
    if missing:
        out.append(text(770, y, f"Not drawn: {'; '.join(missing)}", 16, DIM, "end"))
    out.append("</svg>")
    return "\n".join(out) + "\n", report


def main():
    parser = argparse.ArgumentParser(description="Draw docs/map.svg from streams.geojson.")
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 if docs/map.svg is out of date")
    args = parser.parse_args()
    with open(GEOJSON_PATH, encoding="utf-8") as f:
        svg, report = draw(json.load(f)["features"])
    print("\n".join(report))
    data = svg.encode("utf-8")
    if args.check:
        if not SVG_PATH.exists() or SVG_PATH.read_bytes() != data:
            print("docs/map.svg is out of date: run python scripts/make_map.py", file=sys.stderr)
            return 1
        print("docs/map.svg is up to date")
        return 0
    SVG_PATH.parent.mkdir(exist_ok=True)
    SVG_PATH.write_bytes(data)
    print(f"Wrote docs/map.svg ({len(data) / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
