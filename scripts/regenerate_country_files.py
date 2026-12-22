#!/usr/bin/env python3
"""
Rebuild per-country data/*.json files from streams.geojson.

Usage:
    python scripts/regenerate_country_files.py
"""

import json
import re
import shutil
import tempfile
from collections import defaultdict
from pathlib import Path

GEOJSON_PATH = Path(__file__).parent.parent / "streams.geojson"
DATA_DIR = Path(__file__).parent.parent / "data"


def main():
    with open(GEOJSON_PATH, encoding="utf-8") as f:
        data = json.load(f)

    # Group features by country code
    by_country = defaultdict(list)
    for feat in data["features"]:
        cc = feat["properties"].get("country_code")
        if not re.fullmatch(r"[A-Z]{2}", cc or ""):
            raise SystemExit(f"bad country_code {cc!r} on {feat['properties'].get('name')!r}; data/ not changed")
        by_country[cc].append(feat)

    # Build the new files beside data/, then swap, so a failure never leaves data/ empty
    new_dir = Path(tempfile.mkdtemp(prefix="data-new-", dir=DATA_DIR.parent))
    new_dir.chmod(0o755)
    for cc, features in sorted(by_country.items()):
        country_data = {
            "type": "FeatureCollection",
            "features": features
        }
        outpath = new_dir / f"{cc}.json"
        with open(outpath, "w", encoding="utf-8") as f:
            json.dump(country_data, f, indent=2, ensure_ascii=False)

    if DATA_DIR.exists():
        shutil.rmtree(DATA_DIR)
    new_dir.rename(DATA_DIR)

    print(f"Generated {len(by_country)} country files in data/")
    print(f"Total streams: {len(data['features'])}")

    # Print summary
    for cc, features in sorted(by_country.items(), key=lambda x: -len(x[1]))[:15]:
        print(f"  {cc}: {len(features)} streams")


if __name__ == "__main__":
    main()
