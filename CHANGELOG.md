# Changelog

## [4.1.0] - 2026-12-29

Stream count: 6,903 → 6,619. Sources: 26 → 24.

### Removed
- **283 streams whose operators ask for written permission:** `goakamai_hdot` (Hawaii, 247) and
  `cctv-salatiga` (Salatiga, Indonesia, 36). v4.0.0 listed both as "no terms found", which was
  wrong. The terms are quoted in `SOURCES-REVIEW.md`, and the export script now excludes both.

### Changed
- **Licence notes corrected.** The Taiwan link pointed to a railway dataset; it now points to
  Keelung City's camera dataset, and the credit follows the licence's own text for the 48 streams
  found there. The other 15 say "licence not confirmed". Iowa and
  Norway cite the page that carries the licence, and their credits now hold the links that the licences
  ask for. Seven Indonesian portals that could not be read before have been read: they show no terms.
  Maryland's camera page says that its live cameras are for viewing only. California is "public domain in general".
  Virginia is marked unclear, because VDOT has used agreements for its video feeds. Sources
  whose own page we could not read now say so instead of "no terms found".
- `sources.json` has `terms_result` and `terms_checked`, and `terms_url` is `null` where there is no
  terms page to link.
- `attribution` is described as a suggested credit, and the CC BY 4.0 scope is stated.
- `scripts/validate.py` is report only: it no longer writes `streams.geojson` (it used to mark
  failures `deprecated` and re-stamp `last_verified` on every probe, pass or fail). Results go
  to `validation-report.json`. HLS probes require an `#EXTM3U` playlist. MJPEG and MP4
  probes read a bounded amount (a JPEG frame or an `ftyp` box) and stop instead of waiting
  for the stream to end. No HTTP response at all (curl `000`) is classified before the HTTP
  status, so it counts as `unreachable_from_runner` for `ID`/`TH` feeds.
  A TLS certificate that fails verification (curl exit 51, 60, 83 or 91) is `failed` for
  every country, not a reachability problem.
  Timeouts for `ID`/`TH` feeds are recorded as `unreachable_from_runner`. New `--shard I/N`,
  `--workers`, `--regional`, `--report` and `--input` options.
- `scripts/test_validate.py`: offline tests of the probe outcomes against local mock servers;
  the workflow runs them before probing.
- `.github/workflows/validate.yml` checks one shard (all URL types) per manual run, has
  read-only permissions and uploads the report as an artifact instead of pushing to `main`.

- `display_name` for US cameras is always made from `name`. About 1,900 of the old labels had
  lost words or slashes ("N/O Kansas Ave" had become "N O Kansas Ave").
- The README is shorter and starts with a map. Maintainer notes are in the new `CONTRIBUTING.md`.

### Added
- `scripts/find_streams.py`: find cameras by place, name, source, type or resolution, as a table, JSON,
  GeoJSON, URLs or a playlist.
- `docs/map.svg`, drawn from the data by `scripts/make_map.py`.
- `scripts/test_dataset.py` and `scripts/test_export.py`, and `.github/workflows/test.yml`, which runs
  them and the checker's tests on every push to `main` and every pull request. No camera is contacted.
- `PLAYBACK.md`: how to play the streams reliably (live HLS and MJPEG ffmpeg flags, frozen
  versus slow feeds, night pictures) and known operator behaviour, from running the
  production pool 24/7. Linked from the README and `llms.txt`. No data changes.

### Fixed
- **28 Shreveport cameras had made-up positions and wrong names.** Streams named `shr-cam-…` were
  listed around Baton Rouge, Lake Charles, Lafayette and Hammond, more than 250 km away, and
  marked `exact`. For 13 of them the longitude had been made from the camera number. 26 now have the
  operator's own name and position, from OpenTrafficCamMap's copy of 2023-10-03 (later copies don't list
  them). The other two are in no list we found, so they keep a neutral name, the Shreveport city point
  and `coordinates_quality: city`.
- **198 Maryland names.** 197 cameras named only by a code ("Maryland 109001") now also have the
  operator's road name, from the same 2023 copy. One carried the name of a camera over 60 km away.
- **86 cameras change from `city` to `exact`.** They are views of one named junction, so the
  shared point is the junction. Nine change the other way: eight Indonesian cameras whose positions
  contradict another camera at the same place, and the one in California that the
  list puts off its road.
- **225 California cameras moved, almost all to the operator's position.** They were more than 200 m off (120 of
  them more than 5 km, the worst 168 km), mostly because a name had been matched to a town or
  county centre. 222 positions come from the Caltrans camera list, read through OpenTrafficCamMap's
  copy of 2026-12-21. Two cameras that are not in the list, and one that the list puts 34 km off
  its road, take the position of another camera at the same place.
- 156 California cameras change from `city` to `exact`, and so does the only `country_centroid` one,
  which was in the right place.
- **Scene labels.** Both `lake` cameras were road cameras matched on the name Lake Charles; they are
  now `traffic`. The 8 `landmark` cameras in Magelang and 45 other Indonesian cameras labelled
  `traffic` are named for a square, park, clinic, market or office; they are now `urban`. This was
  judged from the names, not the pictures.
- **Names.** Double spaces are gone from 24 names, and one missing bracket is back. One Seattle camera had another camera's name, and seven
  California names had the wrong county.
- **Two URLs held a raw space.** One is now percent-encoded. The other was a second copy of
  SR-132 Chrisman (California) and is gone.
- `scripts/corrections.json` holds these fixes, and the export script applies them, so the next
  export keeps them.
- `validate.py`: a malformed URL is `failed`, not a network problem; a filter that matches no stream
  and a `--limit` below 1 are errors; the documented `--source` example uses a real name.
  It asks at most two cameras per host at a time and doesn't repeat a refused request. A redirect to a
  dead server is no longer `failed`, a server that sends its headers slowly can't hold up the run, and
  the report can't overwrite the dataset.
- `export_from_sqlite.py`: an export with no streams stops instead of replacing the file; URLs with
  a token, signature or session id anywhere in the path, a backslash or a line break are rejected.
  Corrections still apply when only the scheme, host case or port of a URL changes, and unused ones
  are reported. One bad row no longer stops the export. `#`, `?` or `%` in the database's file name no
  longer defeats read-only mode.
- `regenerate_country_files.py` builds every new file before it touches `data/`, replaces each one
  whole, and refuses an empty input.
- Files are read and written as UTF-8 on every system.
- `PLAYBACK.md`: every command has a timeout; the MJPEG section covers an ffmpeg bug that makes
  recordings too fast; the notes on `-re`, `-reconnect` and frozen pictures are corrected.
- The README's code blocks run in the order they appear, and it says where the undated cameras are.

### Housekeeping
- `scripts/geocode_swc.py` is gone; its source was retired in 4.0.0.
- 2.0.0 removed 62 `wzmedia.dot.ca.gov` URLs that answered 403. 59 of them are back (one
  since 3.0.0, the rest since 4.0.0), after the production pipeline had validated them again.

## [4.0.0] - 2026-11-03

A fresh export of the production camera pool. Every listed source was checked against its
operator's terms. Stream count: 5,997 → 6,903. Every stream is `active` and has a direct URL.

### Changed
- **Regenerated from the production pool** with `scripts/export_from_sqlite.py`. The export takes
  the validated live-video and MJPEG cameras (13,072 rows) and applies the publication policy.
  It opens the database read-only.
- **Allowlist publication policy.** A source is exported only if it has a reviewed entry
  (`SOURCES-REVIEW.md` and `PUBLISHED_FAMILIES` in the script), and only from that
  source's own hosts. Published URLs carry no query string, fragment or path parameters. Any URL with a token, signature, auth, key, expiry, session or `uid`
  parameter, a Wowza per-session chunklist, a bearer path segment, credentials or a bare IP
  host is dropped.
- `sources.json` rebuilt: 26 families, with `license`, `attribution` and `terms_url` fields
  instead of the blanket `fair_use` label. Small producer-specific families are merged:
  `Caltrans_D01..D12` and `OpenTrafficCamMap` into `caltrans`; `ladot`, `ladot_probe` and
  `Louisiana_DOT` into `ladotd_511`; `vdotcameras` into `vdot`. `autobahn_nrw` is renamed
  `hessen_mobil`, because those streams come from Hessen Mobil, not NRW.
- `coordinates_quality`: `exact` unless the importer marked a fallback, or three or more
  cameras share one position (then `city`). Result: 6,453 exact, 449 city, 1 fallback.
- `scripts/validate.py` now probes `mjpeg` and `mp4` URLs. `scripts/stats.py` counts them as
  directly usable.

### Added
- More than 4,000 road-authority cameras: Caltrans (1,676), MnDOT (973), Iowa DOT (543),
  Seattle DOT (341), Louisiana DOTD (330), Hawaii DOT (247), Norway's Statens vegvesen video
  (106), Keelung/Taiwan TDX MJPEG (63) and 13 Indonesian city transport offices (623).
- `attribution` property on every feature: the credit each operator asks for.
- `url_type` values `mjpeg` and `mp4`.
- `SOURCES-REVIEW.md`: the licence/terms finding for every source, included or excluded.
- `LICENSE` (CC BY 4.0 for the data), `scripts/LICENSE` (MIT), and `CITATION.cff`.
- Direct-download (raw GitHub) URLs in the README and `llms.txt`.

### Removed
- **Retired families are dropped, not marked `status: retired`.** SkylineWebcams (1,684) has
  blocked server access since June 2026, and its URLs need tokens that expire within hours.
  YouTube (475, including `skyline-youtube` and the `youtube-*` discovery families) can no
  longer be extracted server-side. None of these has a validated row in the production
  pool, so nothing could truthfully be marked, and an entry nobody can play is noise for an
  agent filtering this file. `html_page` and `youtube` URL types are gone with them.
- **Sources whose terms forbid listing, or which could not be cleared** (details in
  `SOURCES-REVIEW.md`): opencctv (its terms forbid scraping; this removes the Korean, Turkish,
  Polish and other aggregator rows), 511NY/NYSDOT (needs a developer agreement we have not
  read), iTIC, balticlivecam, worldviewstream, Coastalwatch/maritime-nsw, resortcams,
  camguide, Nova Scotia Webcams, ipcamlive, brownrice, WRAL, Skyrail, wetmet and small
  private sites.
- **ALDOT (552)**: its streams are now FairPlay `SAMPLE-AES` encrypted and cannot be played
  without a licence server.
- webcamera_pl: retired for licence terms.
- Country coverage drops from 98 to 6 (US, ID, TH, NO, TW, DE), and scenic environments are
  gone. This is the cost of listing only cleared sources. Sources can come back as each one
  is cleared directly with its operator.

## [3.0.0] - 2026-06-12

### Changed
- **Full regeneration from the production database.** The dataset is now exported directly from the live RainAlways selector DB, inheriting its continuous validation state. Stream count: 5,172 → 5,997 across 98 countries.
- `status` is now meaningful: 4,226 streams marked `active` with real `last_verified` probe timestamps (previously all 5,172 were `unverified`).
- `quality_tier` now carries the production scoring tiers (`premium`/`high`/`standard`/`low`) instead of `unknown`.
- SkylineWebcams entries publish stable page URLs only — expiring-token HLS URLs removed entirely, including 173 with no known page URL (they were dead within hours of publication).
- `coordinates_quality` recomputed from geocoding confidence: country-centroid fallbacks down from 1,057 to 10.

### Added
- `resolution` field: probed `WxH` for 1,172 streams (717 confirmed 720p+).
- `active_count` per source family in `sources.json`.
- ~200 newly validated cameras in rain-prone, previously under-covered regions: Japan (now 129 streams), New Zealand, Iceland, Norway, Ireland, Scotland, SE Asia (Davao, Bangkok, Hanoi, Da Nang, KL, Singapore), Pacific Northwest, and BC Canada.
- 48 new source families (67 total), including vegvesen, balticlivecam, beachcam_meo, webcamera_pl, worldviewstream, camguide.

### Removed
- ~2,400 stale SkylineWebcams duplicates (expired-token URLs and page-URL duplicates of the same cameras).
- All dead, rejected, and quarantined streams — the dataset now contains only `active` and `unverified` entries.
- `http_image` URL type (static snapshot endpoints dropped; this is a live-video dataset).
- Source families: earthcam (paywalled), panama_canal, quebec511 (dead feeds).

## [2.0.0] - 2026-04-29

### Removed
- 62 Caltrans streams (`wzmedia.dot.ca.gov`) — confirmed returning 403, blacklisted in production
- 8 Indonesian toll road streams (5 source families: margaharjaya, waskitabumiwira, wikaserangpanimbang, serbaraja_toll, tangerangkab) — geo-blocked, unreachable from US/EU servers

### Added
- `url_type` field: `hls`, `youtube`, `html_page`, `http_image` — tells agents what kind of URL they're getting
- `coordinates_quality` field: `exact`, `city`, `country_centroid` — flags 1,057 streams with fake fallback coordinates
- `status` field: `active`, `unverified`, `deprecated` — all streams start as `unverified`
- `last_verified` field: ISO 8601 timestamp, null until validation pipeline runs
- `source_url_requires` field: `browser`, `token_refresh`, or null — flags streams needing special handling
- `sources.json`: per-source-family metadata (full name, license type, notes)
- `scripts/validate.py`: probe stream URLs and update status/last_verified
- `scripts/geocode_swc.py`: fix fallback coordinates using Nominatim geocoding
- `scripts/regenerate_country_files.py`: rebuild data/ from streams.geojson
- `scripts/stats.py`: print dataset statistics
- `.github/workflows/validate.yml`: weekly automated validation via GitHub Actions
- `CHANGELOG.md`: this file

### Changed
- `quality_tier` values reset — 2,106 HTML-page streams previously marked "premium" now marked "unknown"
- `display_name` enriched for DOT and autobahn sources (extracted locality from name field)
- README rewritten with data quality section, known limitations, contributing guide
- `llms.txt` rewritten with agent query patterns and data quality caveats
- Stream count: 5,242 → 5,172

## [1.0.0] - 2026-04-28

### Added
- Initial release with 5,242 streams across 80 countries
- GeoJSON schema with name, url, country_code, environment, source_family, quality_tier, scene_type
- Per-country data files in data/
- llms.txt for LLM/agent consumption
