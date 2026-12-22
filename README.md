# Live Environment Streams

A curated GeoJSON dataset of public live camera streams, mostly from road authorities, in the US,
Indonesia, Thailand, Norway, Taiwan and Germany, with a guide for AI agents in
[`llms.txt`](llms.txt).
Originally created to power [twitch.tv/rainsomewherelive](https://www.twitch.tv/rainsomewherelive).

**6,619 streams · 6 countries · 24 sources · all public-sector operators, almost all traffic cameras · direct stream URLs (HLS, MJPEG, MP4) with no tokens or signatures**

**Data freshness:** exported 2026-11-03 from the production camera pool. Every stream was in
the validated pool on that date, but 1,308 of the 6,619 have no `last_verified` timestamp, and
the recorded timestamps range from 2026-01-25 to 2026-11-04 (UTC). Nearly all the missing ones are
in Virginia (1,052 of 1,174) and Maryland (254 of 404). See [Known limitations](#known-limitations).

Version 4.0.0 (2026-11-03) was a fresh export of the production camera pool; the corrections
made since are in [`CHANGELOG.md`](CHANGELOG.md). We looked for each operator's terms (see
[`SOURCES-REVIEW.md`](SOURCES-REVIEW.md)): 5 of the 24 sources have an explicit licence or
open-data terms. The other 19 are listed provisionally: for 6 we found no reuse terms, for 12 we
could not read the operator's own camera page, and Virginia is unclear. That is not permission:
check with the operator before you reuse the video. Only URLs with no tokens or signatures are
included. Not every URL plays from everywhere: Indonesian and Thai feeds often time out from North America or Europe, the 8 `mp4` entries are short clips the operator
refreshes rather than live streams, and Seattle DOT cuts viewers off after about 190 s (see
[`PLAYBACK.md`](PLAYBACK.md)). SkylineWebcams and YouTube are gone. See [`CHANGELOG.md`](CHANGELOG.md).

## Quick start (no clone needed)

```python
import json, urllib.request

URL = "https://raw.githubusercontent.com/william-ricchiuti/Live-Environment-Streams/main/streams.geojson"
streams = json.load(urllib.request.urlopen(URL))["features"]

# One country only (smaller download): https://raw.githubusercontent.com/william-ricchiuti/Live-Environment-Streams/main/data/NO.json
```

To pin a version, put a release tag newer than `v4.0.0`, or a commit hash, in the URL instead of
`main`. `v4.0.0` still lists the 283 Hawaii and Salatiga streams removed since (see [`CHANGELOG.md`](CHANGELOG.md)).

## Data quality

Not all streams are equal. The schema includes fields that tell you exactly what you're getting:

| Field | What it tells you |
|-------|-------------------|
| `url_type` | `hls` (m3u8 manifest), `mjpeg` (multipart JPEG stream) or `mp4` (short clip the operator refreshes) |
| `coordinates_quality` | Whether coordinates are camera-level (`exact`), city-level (`city`), or a country-level fallback (`country_centroid`; none in this release) |
| `status` | `active` = in the production pipeline's validated pool on the export date |
| `last_verified` | When the production pipeline last recorded a successful validation (may be months old; see Known limitations) |
| `resolution` | Probed video resolution where known (e.g. `1280x720`) |
| `source_url_requires` | Special handling needed; always `null` in this release |
| `attribution` | Suggested credit for the operator; some licences require it (see [Attribution](#attribution)). Keep it when you republish |

Unlike most webcam lists, `active` here is not a one-time HTTP 200 check. It means the camera is
in the validated pool of a production streaming system that plays these feeds 24/7.

**Recommended query for agent pipelines.** With `streams` loaded as in the quick start, this returns
direct video URLs with camera-level positions:

```python
usable = [
    f for f in streams
    if f["properties"]["status"] == "active"
    and f["properties"]["url_type"] == "hls"
    and f["properties"]["coordinates_quality"] == "exact"
]
# 6,262 streams; pass the URL straight to ffmpeg/ffprobe
# (Indonesian/Thai feeds often time out from North America or Europe)
```

To leave out cameras with no recent check, also require `last_verified` (an ISO date, so
`f["properties"]["last_verified"] and f["properties"]["last_verified"] >= "2026-08-05"` works).

Add `"mjpeg"` and `"mp4"` to the `url_type` filter if your pipeline handles them
(for MJPEG, `ffprobe -rw_timeout 15000000 -f mpjpeg <url>`).

**Before you build a player, read [`PLAYBACK.md`](PLAYBACK.md):** ffmpeg flags that keep live
HLS and MJPEG flowing, how to tell a frozen feed from a slow one, and known operator limits
(for example, Seattle DOT ends every viewer session after about 190 s).

## Usage

With `streams` loaded as in the quick start (or from a clone, with
`json.load(open("streams.geojson", encoding="utf-8"))["features"]`):

```python
import random

selected = random.choice(streams)
props = selected["properties"]
coords = selected["geometry"]["coordinates"]

print(f"Loading {props['name']} at {coords}")
print(f"URL: {props['url']} (type: {props['url_type']})")
print(f"Resolution: {props['resolution']} | Source: {props['source_family']}")
print(f"Credit: {props['attribution']}")
```

Filter by country or quality:

```python
# All streams for a specific country
no_streams = [f for f in streams if f["properties"]["country_code"] == "NO"]

# HD streams only
hd = [f for f in streams
      if f["properties"]["resolution"]
      and int(f["properties"]["resolution"].split("x")[1]) >= 720]
# 949 streams
```

## GeoJSON schema

Each `Feature` in `streams.geojson`:

```json
{
  "type": "Feature",
  "geometry": {
    "type": "Point",
    "coordinates": [7.939882, 58.141163]
  },
  "properties": {
    "name": "NO - Agder - Fidjane mot Kristiansand (E39)",
    "url": "https://kamera.vegvesen.no/public/1029002_1/manifest.m3u8",
    "display_name": "Agder, Norway",
    "country_code": "NO",
    "environment": "traffic",
    "source_family": "vegvesen_video",
    "quality_tier": "high",
    "scene_type": "traffic",
    "url_type": "hls",
    "resolution": "1024x576",
    "coordinates_quality": "exact",
    "status": "active",
    "last_verified": "2026-10-27T15:15:50+00:00",
    "source_url_requires": null,
    "attribution": "Statens vegvesen (NLOD)"
  }
}
```

### Property reference

| Property | Type | Description |
|----------|------|-------------|
| `name` | string | Descriptive camera name |
| `display_name` | string | Label for display. US: the camera name; elsewhere: the city or region |
| `url` | string | Stream URL (HLS manifest, MJPEG stream or MP4 clip) |
| `country_code` | string | ISO 3166-1 alpha-2 country code |
| `environment` | string | Scene category (see table below) |
| `source_family` | string | Data source identifier (see `sources.json`) |
| `quality_tier` | string | `premium`, `high`, `standard`, or `low` (production scoring tier) |
| `scene_type` | string | Granular scene label |
| `url_type` | string | `hls`, `mjpeg`, or `mp4` |
| `resolution` | string/null | Probed video resolution (`WxH`), where known |
| `coordinates_quality` | string | `exact`, `city`, or `country_centroid` |
| `status` | string | `active` |
| `last_verified` | string/null | ISO 8601 UTC timestamp of the last recorded validation |
| `source_url_requires` | null | Kept for compatibility; `null` for every stream in 4.0.0 |
| `attribution` | string | Suggested credit for the operator |

### Environment values

| Environment | Count | Description |
|-------------|------:|-------------|
| `traffic` | 6,566 | Road/highway cameras |
| `urban` | 53 | Indonesian city cameras named for a square, park, clinic, market or office, not a road (from the name; not a complete list) |

Scenic, coastal and mountain cameras from commercial networks were dropped in 4.0.0 because
their terms do not allow listing them (see `SOURCES-REVIEW.md`).

### URL types

| Type | Count | How to use |
|------|------:|------------|
| `hls` | 6,548 | Pass directly to ffmpeg/ffprobe |
| `mjpeg` | 63 | `ffmpeg -rw_timeout 15000000 -f mpjpeg -i <url>` |
| `mp4` | 8 | Short clips the operator replaces every few minutes; re-fetch to update |

### Coordinates quality

| Quality | Count | Accuracy |
|---------|------:|----------|
| `exact` | 6,326 | Camera-level position, not shared with two or more other cameras. California was checked against the Caltrans list (1,670 of 1,675 matched by URL, all within 200 m); other sources were not checked one by one |
| `city` | 293 | Three or more cameras share one position (interchange or city level), or only the town is known. Includes 28 Shreveport cameras placed on the city point because their own positions are not known |
| `country_centroid` | 0 | Fallback; do not use for geo-queries |

## Sources

| Source | Streams | Operator | Licence / basis |
|--------|--------:|----------|-----------------|
| caltrans | 1,675 | California DOT | Public domain in general |
| vdot | 1,174 | Virginia DOT | Public sector, unclear (see review) |
| mndot | 973 | Minnesota DOT | Public sector, no terms found |
| iowa_dot | 543 | Iowa DOT | CC BY 4.0 |
| mdsha | 404 | Maryland SHA (CHART) | MD iMAP open data |
| seattle_sdot | 341 | Seattle DOT | Public sector, no terms found |
| ladotd_511 | 330 | Louisiana DOTD | Public sector, no terms found |
| deldot | 260 | Delaware DOT | Public sector, no terms found |
| trafficvision | 155 | Thailand Department of Highways | Public sector, terms not read |
| vegvesen_video | 106 | Statens vegvesen (Norway) | NLOD |
| tdx_city_cctv | 63 | Keelung City, Taiwan | OGDL-Taiwan 1.0 (48 of 63 confirmed) |
| hessen_mobil | 8 | Hessen Mobil (Germany) | Public sector, terms not read |
| 12 Indonesian city families (`atcs-*`, `cctv-*`) | 587 | City transport offices | Public sector, no terms found (2) or not read (10) |

Full per-source metadata (licence, attribution, terms URL, what we found and when, counts) is in `sources.json`.
Why each source is in or out: `SOURCES-REVIEW.md`.

## Country coverage

| Country | Streams |
|---------|--------:|
| US | 5,700 |
| ID | 587 |
| TH | 155 |
| NO | 106 |
| TW | 63 |
| DE | 8 |

## Licence

- **Data** (`streams.geojson`, `data/`, `sources.json`): [CC BY 4.0](LICENSE). Credit
  "Live Environment Streams (William Ricchiuti)" **and** keep each stream's `attribution`
  field. Some upstream licences (NLOD, OGDL-Taiwan, CC BY 4.0, MD iMAP) require that operator credit.
  CC BY 4.0 covers what this project adds: the selection, structure and labels. Camera names,
  positions and URLs come from the operators, most of whom publish no reuse licence, and it
  grants no right to the video.
- **Scripts** (`scripts/`): [MIT](scripts/LICENSE).
- **Citation:** see [`CITATION.cff`](CITATION.cff), or use GitHub's "Cite this repository" button.

## Attribution

When you republish or display these streams, credit the operator given in each feature's
`attribution` field. Licences that require it:
- **Statens vegvesen:** NLOD. Cite Statens vegvesen as the source.
- **Keelung City Government (Taiwan):** Open Government Data License v1.0. Give the provider, year
  and dataset, the licence statement and its link, as the `attribution` field does for the 48
  streams found in the licensed dataset. The other 15 say "licence not confirmed".
- **Iowa DOT:** CC BY 4.0. Credit the Iowa Department of Transportation.
- **Maryland:** MD iMAP. Derived data must credit the State of Maryland.

The video belongs to its operators. This dataset lists where to find each public stream;
it does not grant any right to the footage.

## Directory structure

```
streams.geojson          # Master file (all 6,619 streams)
LICENSE                  # CC BY 4.0 (data); scripts/LICENSE is MIT
CITATION.cff             # How to cite the dataset
sources.json             # Per-source metadata (licence, attribution, terms URL, counts)
SOURCES-REVIEW.md        # Licence/terms finding for every source, included or excluded
PLAYBACK.md              # How to play the streams reliably; known operator behaviour
data/                    # Per-country GeoJSON subsets (e.g. data/US.json)
scripts/
  export_from_sqlite.py  # Build streams.geojson from a camera SQLite DB, with the publication policy
  validate.py            # Probe stream URLs and write a report; never changes the data
  regenerate_country_files.py  # Rebuild data/ from streams.geojson
  corrections.json       # Reviewed fixes to single rows, applied on export
  stats.py               # Print dataset statistics
  test_*.py              # Offline tests: published data, export script, stream checker
.github/workflows/
  test.yml               # Offline tests on every push and pull request
  validate.yml           # Manual-trigger validation, one shard per run, report as an artifact
```

### Validation workflow

`validate.yml` runs only when started by hand. Each run probes one fixed shard of about 1/14
of the streams (all URL types), so 14 runs cover the whole file once; it never probes all
6,619 in one run. It is report only: no stream is changed, whatever the outcome, so
`status` and `last_verified` keep meaning what the production pipeline recorded. Results go
to `validation-report.json`; Indonesian and Thai timeouts are recorded as
`unreachable_from_runner`, not as dead. Nothing is pushed: the report is uploaded as a
workflow artifact for review.

`ok` in the report means the server answered with the right kind of file. It does not prove that
live video plays: a finished recording or a frozen picture is also `ok`.

`test.yml` runs on every push to `main` and every pull request. It checks the published files, the
totals in this README, the export script and the checker, without contacting any camera.

## Known limitations

1. **Mostly traffic cameras, mostly the US.** Only sources on the review list are included: 5 of the 24
   have explicit licence or open-data terms, and 19 are public-sector feeds with no known reuse terms,
   listed provisionally (see 4). Scenic networks and the opencctv aggregator were dropped because
   their terms do not allow listing them, so Korea, Europe
   (apart from Norway and Hesse) and most scenic views are gone for now.
2. **Regional reachability.** Indonesian and Thai feeds are often slow or time out when
   fetched from North America or Europe, even though they play from the production server.
3. **`last_verified` can be old.** It is the last validation the production pipeline
   recorded. Cameras stay in the pool while they keep playing, and not every pass re-stamps
   the time. 1,308 streams have no recorded timestamp at all.
4. **Provisional clearances.** For four US DOTs and two Indonesian cities we found no reuse
   terms. For Thailand, Hesse and ten Indonesian cities we could not read the operator's own page.
   Virginia is unclear. None of this is permission. If an
   operator objects, open an issue and the source will be removed.

## Contributing

To add a new source:

1. Check the operator's terms and add a row to `SOURCES-REVIEW.md`. To export it, add the
   family, its attribution and its stream hosts to `PUBLISHED_FAMILIES` in
   `scripts/export_from_sqlite.py`.
2. Add streams to `streams.geojson` following the schema above. All fields are required,
   including `attribution` (`resolution` and `last_verified` may be `null`). Never add URLs with tokens or signatures.
   The next export rebuilds this file from the maintainer's database, so say in the pull request
   that the streams need importing there. To fix a single row, add it to `scripts/corrections.json` too.
3. Add source metadata to `sources.json`.
4. Run `python scripts/regenerate_country_files.py` to update `data/`.
5. Run `python scripts/stats.py` for the counts, and update the totals here and in `llms.txt`.
6. Run `python scripts/test_dataset.py`. It checks the files against each other and most of the
   totals in the docs. For a new country, add its box to `BOXES` there first.

<div align="center">
  <code>#dataset</code> <code>#computer-vision</code> <code>#live-weather</code> <code>#machine-learning</code> <code>#webcams</code>
  <code>#hls-streams</code> <code>#geojson</code> <code>#environment-monitoring</code>
  <code>#traffic-cameras</code> <code>#ai-agents</code> <code>#geospatial</code>
</div>
