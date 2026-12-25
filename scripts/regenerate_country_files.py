#!/usr/bin/env python3
"""
Rebuild per-country data/*.json files from streams.geojson.

Usage:
    python scripts/regenerate_country_files.py
"""

import argparse
import json
import re
import tempfile
from collections import defaultdict
from pathlib import Path

GEOJSON_PATH = Path(__file__).parent.parent / "streams.geojson"
DATA_DIR = Path(__file__).parent.parent / "data"


def write_files(by_country, folder):
    for cc, features in sorted(by_country.items()):
        country_data = {
            "type": "FeatureCollection",
            "features": features
        }
        outpath = folder / f"{cc}.json"
        with open(outpath, "w", encoding="utf-8", newline="\n") as f:
            json.dump(country_data, f, indent=2, ensure_ascii=False)


def main():
    argparse.ArgumentParser(description="Rebuild data/*.json from streams.geojson.").parse_args()
    with open(GEOJSON_PATH, encoding="utf-8") as f:
        data = json.load(f)

    # Group features by country code
    by_country = defaultdict(list)
    for feat in data["features"]:
        cc = feat["properties"].get("country_code")
        if not re.fullmatch(r"[A-Z]{2}", cc or ""):
            raise SystemExit(f"bad country_code {cc!r} on {feat['properties'].get('name')!r}; data/ not changed")
        by_country[cc].append(feat)

    if not by_country:
        raise SystemExit(f"no streams in {GEOJSON_PATH}; data/ not changed")

    # Build all the new files first, on the same disk, then rename them in one by one: a file
    # in data/ is always whole, old or new.
    with tempfile.TemporaryDirectory(dir=DATA_DIR.parent) as tmp:
        write_files(by_country, Path(tmp))
        DATA_DIR.mkdir(exist_ok=True)
        for path in sorted(Path(tmp).iterdir()):
            path.replace(DATA_DIR / path.name)
    for path in DATA_DIR.glob("*.json"):
        if path.stem not in by_country:
            path.unlink()

    print(f"Generated {len(by_country)} country files in data/")
    print(f"Total streams: {len(data['features'])}")

    # Print summary
    for cc, features in sorted(by_country.items(), key=lambda x: -len(x[1]))[:15]:
        print(f"  {cc}: {len(features)} streams")


if __name__ == "__main__":
    main()
