# Live Environment Streams

6,619 public live camera streams in one GeoJSON file, each with a position, a direct video URL, the
operator's credit and, where recorded, the date it was last checked. Almost all are traffic
cameras run by road authorities and city transport offices.

![Map of the cameras: 5,700 in eight US states, 587 in Indonesia, 155 in Thailand, 106 in Norway, 63 in Keelung, Taiwan. The 8 in Germany are not drawn.](docs/map.svg)

**6,619 streams · 6 countries · 24 sources · HLS, MJPEG and MP4 · no API key, no tokens in the URLs**

Use it to find a camera near a place, to collect test video for computer vision, or to give an
AI agent something live to look at ([`llms.txt`](llms.txt) is the short version for agents). The
cameras come from the list that feeds
[twitch.tv/rainsomewherelive](https://www.twitch.tv/rainsomewherelive), a 24/7 stream.

We looked for every operator's terms (five could not be read), only sources on the reviewed list can be
exported, and offline tests check the data on every push.

**Know before you use it**

- **Coverage:** 5,700 streams are in the US, in eight states. The rest are in Indonesia,
  Thailand, Norway, Taiwan and Germany.
- **Freshness:** exported on 2026-11-03, with no checks recorded since. 3,104 streams were checked on
  or after 2026-08-05, and 1,308 of the 6,619 have no recorded check date. Expect some to be offline.
- **Permission:** 5 of the 24 sources (2,776 streams) publish a licence or open-data terms. The
  other 19 don't, or we couldn't confirm what they allow. Being listed here gives you no right to the
  video: see [Licence and credit](#licence-and-credit).

## Quick start

Python 3, nothing to install:

```python
import json, random, urllib.request

URL = "https://raw.githubusercontent.com/william-ricchiuti/Live-Environment-Streams/main/streams.geojson"
streams = json.load(urllib.request.urlopen(URL))["features"]

for cam in random.sample(streams, 3):
    p = cam["properties"]
    lon, lat = cam["geometry"]["coordinates"]
    print(p["name"], lat, lon, p["url"])
```

That file is 5.8 MB. For one country, use `data/<code>.json` in its place, for example
[`data/NO.json`](data/NO.json) (US, ID, TH, NO, TW, DE). To pin a version, put its tag (`v4.1.0`) in the
URL instead of `main`. Don't pin `v4.0.0`: it still lists 283 streams that have been removed since.

Save one picture from a camera (needs ffmpeg):

```bash
ffmpeg -rw_timeout 15000000 -i "<url>" -frames:v 1 frame.jpg
```

## Find a camera

From a clone, with no packages and no network:

```bash
python3 scripts/find_streams.py --near 29.95,-90.07              # the 10 nearest (latitude,longitude)
python3 scripts/find_streams.py --near 47.6,-122.33 --radius 5 --limit 0
python3 scripts/find_streams.py --country US --text "I-10" --min-height 720 --limit 0 --format m3u > i10.m3u
```

It prints a table, JSON, GeoJSON, plain URLs or a playlist for VLC and similar players. `--help`
lists every filter.

## Filter in Python

With `streams` loaded as above, this keeps the live HLS feeds that have a camera-level position:

```python
usable = [
    f for f in streams
    if f["properties"]["url_type"] == "hls"
    and f["properties"]["coordinates_quality"] == "exact"
]
# 6,358 streams
```

Keep only cameras checked in the three months before the export:

```python
recent = [f for f in usable if (f["properties"]["last_verified"] or "") >= "2026-08-05"]
# 2,982 streams
```

HD only:

```python
hd = [f for f in streams
      if f["properties"]["resolution"]
      and int(f["properties"]["resolution"].split("x")[1]) >= 720]
# 949 streams
```

**Before you build a player, read [PLAYBACK.md](PLAYBACK.md).** It has ffmpeg settings that keep the
picture moving, ways to tell a frozen camera from a slow one, and limits set by some operators.

## What is in each row

```json
{
  "type": "Feature",
  "geometry": {
    "type": "Point",
    "coordinates": [-93.26979, 44.95557]
  },
  "properties": {
    "name": "US - Minnesota - I-35W NB @ 26th St",
    "url": "https://video.dot.state.mn.us/public/C624.stream/playlist.m3u8",
    "display_name": "Minnesota I-35W NB @ 26th St, USA",
    "country_code": "US",
    "environment": "traffic",
    "source_family": "mndot",
    "quality_tier": "standard",
    "scene_type": "traffic",
    "url_type": "hls",
    "resolution": "720x480",
    "coordinates_quality": "exact",
    "status": "active",
    "last_verified": "2026-10-21T07:12:13+00:00",
    "source_url_requires": null,
    "attribution": "MnDOT (Minnesota Department of Transportation)"
  }
}
```

| Property | What it tells you |
|----------|-------------------|
| `name` | The camera's name, usually its road and junction. 31 Maryland cameras have only a code |
| `display_name` | A label to show people. US: the camera name. Norway and Taiwan: the region or city. Indonesia: the city's camera system, sometimes with the camera name. Thailand: the camera code. Germany: the country |
| `url` | The stream itself |
| `url_type` | `hls`, `mjpeg` or `mp4` (see below) |
| `country_code` | ISO 3166-1 alpha-2 |
| `coordinates_quality` | `exact`, `city` or `country_centroid` (see below) |
| `last_verified` | When the Twitch stream's system last recorded that the camera passed its check, in UTC, or `null`. Many cameras share one time, because passes are often recorded in batches |
| `resolution` | Measured video size, such as `1280x720`, or `null` (1,689 streams) |
| `attribution` | Credit for the operator. Keep it when you republish |
| `source_family` | Which source it came from: a key in [`sources.json`](sources.json) |
| `environment`, `scene_type` | What the camera looks at. They are the same except for 17 cameras whose `scene_type` is `highway` |
| `quality_tier` | The Twitch stream's own priority: `premium`, `high`, `standard` or `low`. It is not picture quality; use `resolution` for that |
| `status` | Always `active`: the camera was in use on the export date. It doesn't mean that it was checked that day |
| `source_url_requires` | Always `null`; kept so that older code doesn't break |

| `url_type` | Count | How to use |
|------|------:|------------|
| `hls` | 6,548 | Give the URL to ffmpeg, VLC or an HLS player |
| `mjpeg` | 63 | Works with ffmpeg; see [PLAYBACK.md](PLAYBACK.md) for the settings |
| `mp4` | 8 | Short clips that the operator replaces every few minutes, not live video |

| `coordinates_quality` | Count | Meaning |
|---------|------:|----------|
| `exact` | 6,429 | The camera's own position, or the junction that several views share |
| `city` | 190 | Approximate: only the town is known, or the operator's data contradicts itself |
| `country_centroid` | 0 | Country only; none at present |

| `environment` | Count | Meaning |
|-------------|------:|-------------|
| `traffic` | 6,566 | Roads and highways |
| `urban` | 53 | Indonesian cameras named for a square, park, clinic, market or office. Judged from the name, and not a complete list |

## Sources

| Country | Streams |
|---------|--------:|
| US | 5,700 |
| ID | 587 |
| TH | 155 |
| NO | 106 |
| TW | 63 |
| DE | 8 |

| Source | Streams | Operator | Terms |
|--------|--------:|----------|-------|
| caltrans | 1,675 | California DOT | Public domain in general |
| vdot | 1,174 | Virginia DOT | Unclear |
| mndot | 973 | Minnesota DOT | None found |
| iowa_dot | 543 | Iowa DOT | CC BY 4.0 |
| mdsha | 404 | Maryland SHA | Open data, for locations and links |
| seattle_sdot | 341 | Seattle DOT | None found |
| ladotd_511 | 330 | Louisiana DOTD | None found |
| deldot | 260 | Delaware DOT | None found |
| trafficvision | 155 | Thailand Dept. of Highways | Not read |
| vegvesen_video | 106 | Statens vegvesen, Norway | NLOD |
| tdx_city_cctv | 63 | Keelung City, Taiwan | OGDL 1.0 for 48 of the 63 |
| hessen_mobil | 8 | Hessen Mobil, Germany | Not read |
| 12 Indonesian city families (`atcs-*`, `cctv-*`) | 587 | City transport offices | None found (9) or not read (3) |

[SOURCES-REVIEW.md](SOURCES-REVIEW.md) says why each source is in or out, with quotes and links.
Scenic, coastal and mountain camera networks are out: their terms forbid it, we could not confirm
permission, or their URLs need access tokens.

## Licence and credit

- **The data** is [CC BY 4.0](LICENSE). Credit "Live Environment Streams (William Ricchiuti)" **and**
  keep each stream's `attribution`. The licence covers what this project adds: the selection,
  structure and labels. Camera names, positions and URLs come from the operators, most of whom publish
  no reuse licence.
- **The video** belongs to its operators, and nothing here grants a right to it. The licences and
  open-data terms of the five sources that have them cover data; none of them mentions live footage.
  Two camera pages add rules of their own: California forbids use that could degrade its streaming
  service, and Maryland says that its live cameras are for viewing current traffic only. Ask the
  operator before you record or rebroadcast.
- **The scripts** are [MIT](scripts/LICENSE).
- **To cite it,** use [CITATION.cff](CITATION.cff) or GitHub's "Cite this repository" button.

Norway, Iowa, Maryland and Keelung City require the credit that `attribution` holds. 15 of the 63
Keelung streams are not in the city's licensed dataset, and theirs says "licence not confirmed".

If you run one of these cameras and want it removed, open an issue and it will be.

## Known limits

- **Reach:** Indonesian and Thai cameras often time out from North America and Europe. Seattle ends
  every viewing session after about 190 seconds.
- **Age:** the recorded check dates run from 2026-01-25 to 2026-11-04 (UTC). Nearly all the missing ones
  are in Virginia (1,052 of 1,174) and Maryland (254 of 404).
- **Positions:** 1,670 of the 1,675 California cameras were matched to the operator's list by URL. 26 cameras in Shreveport,
  Louisiana, are placed from a 2023 copy of theirs. Other sources were tested for contradictions,
  not camera by camera.
- **Likely duplicates:** 25 cameras in Pekanbaru, Indonesia, seem to be listed twice under different
  URLs, and so do two in Shreveport.
- **Browsers:** 18 cameras in Cirebon, Indonesia, are plain `http`, so a page served over `https` can't
  show them directly.

## How it is built

An export script reads the camera database and publishes only sources on a reviewed list, only from
each operator's own hosts, and never a URL with a token. Reviewed corrections are applied on every
export. Offline tests check the data, the scripts, the map and the main totals on this page on every push. A
separate checker probes streams when it is started by hand.

[CONTRIBUTING.md](CONTRIBUTING.md) explains the files, the checker, and how to add or correct a camera.
Changes are in [CHANGELOG.md](CHANGELOG.md).
