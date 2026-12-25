# Contributing

The most useful help is a correction or a new source. An issue is enough: say which camera (its URL)
and what is wrong, or link the operator's camera page and its terms of use.

## Correct one camera

`streams.geojson` is rebuilt from the maintainer's database, so an edit there is lost on the next export.
Add the fix to `scripts/corrections.json` instead, with a `reason` and where you found the right value.
Make the same change in `streams.geojson`. For a US camera's `name`, change its `display_name` too: the name
without the leading `US - `, plus `, USA` (`us_label()` in the export script gives the exact form). Then run:

```bash
python3 scripts/regenerate_country_files.py   # rebuild data/
python3 scripts/make_map.py                   # redraw docs/map.svg
python3 scripts/test_dataset.py               # check the data, data/ and the main totals
```

## Add a source

1. Read the operator's terms, and add a row to `SOURCES-REVIEW.md` with the link and the words that
   matter.
2. Add the source, its credit and its stream hosts to `PUBLISHED_FAMILIES` in
   `scripts/export_from_sqlite.py`, and its details to `sources.json`.
3. Add the streams to `streams.geojson`. Every property is required; `resolution` and `last_verified`
   may be `null`. Never add a URL with a token or signature. Say in the pull request that the streams
   need importing into the database.
4. For a new country, add its box to `BOXES` in `scripts/test_dataset.py` and its name to `COUNTRIES` in
   `scripts/make_map.py`.
5. Run the three commands above, then `python3 scripts/stats.py`, and update the totals in `README.md`
   and `llms.txt`. The test names most of the wrong ones, one table row per run. Check the country lists by
   hand.

## Files

| File | What it is |
|---|---|
| `streams.geojson` | All 6,619 streams |
| `data/` | The same rows, one file per country |
| `sources.json` | Details of each source: terms, credit, counts |
| `SOURCES-REVIEW.md` | Why each source is in or out |
| `PLAYBACK.md` | How to play the streams reliably |
| `llms.txt` | Short guide for AI agents |
| `docs/map.svg` | The map in the README, drawn by `scripts/make_map.py` |
| `scripts/find_streams.py` | Find cameras by place, name or type |
| `scripts/export_from_sqlite.py` | Builds `streams.geojson` from the camera database |
| `scripts/corrections.json` | Reviewed fixes to single rows, applied on export |
| `scripts/regenerate_country_files.py` | Rebuilds `data/` |
| `scripts/stats.py` | Prints the totals |
| `scripts/validate.py` | Probes streams and writes a report; never changes the data |
| `scripts/test_*.py` | Offline tests |

## Check whether streams answer

```bash
python3 scripts/validate.py --source seattle_sdot --limit 5
```

It asks each camera for its playlist or first frame, at most two cameras per host at a time, and writes
`validation-report.json`. `ok` means that the server answered with the right kind of file. A frozen
picture or a finished recording is also `ok`. Timeouts from Indonesia and Thailand are recorded as
`unreachable_from_runner`, because those cameras often don't answer from other continents.

On GitHub, `validate.yml` does the same for about 1/14 of the list each time it is started by hand, and
attaches the report to the run. `test.yml` runs the offline tests on every push to `main` and every pull
request, without contacting a camera.
