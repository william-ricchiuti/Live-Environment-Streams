#!/usr/bin/env python3
"""
Probe stream URLs and record what was reachable from this machine.

Requires: curl on PATH (no Python packages).

What a run changes in streams.geojson:
  - A stream that answers correctly gets `last_verified` set to now (and `status: active`).
  - A stream that fails is NOT changed. `status` and `last_verified` stay as they were.
    Failures go to the report file only, for a person to review. One run from one place
    is not enough evidence that a feed is dead.

Outcomes in the report:
  ok                       answered correctly (HLS: 2xx and an #EXTM3U playlist; MJPEG/MP4: 2xx)
  failed                   the server answered, but with an error or a non-playlist body
  timeout                  no answer in time (after one retry with a longer timeout)
  unreachable_from_runner  timeout or connection error for a stream in a --regional country;
                           these feeds often time out outside Asia but play from there

Coverage: --shard I/N checks only the streams whose URL hashes to I (mod N). Shard
membership is stable, so running shards 0..N-1 covers every stream once. The CI workflow
picks the shard from the run number, so N consecutive runs cover the whole file.

Usage:
    python scripts/validate.py --dry-run                     # Plan for the whole file
    python scripts/validate.py --shard 3/14 --dry-run        # Plan for one shard
    python scripts/validate.py --shard 3/14                  # Probe one shard
    python scripts/validate.py --type mjpeg --limit 5        # Small sample of one type
    python scripts/validate.py --source vegvesen             # One source family
"""

import argparse
import json
import os
import subprocess
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_GEOJSON = Path(__file__).parent.parent / "streams.geojson"
DEFAULT_REGIONAL = "ID,TH"

# curl exit codes that mean "could not reach the server" rather than "server said no".
CURL_TIMEOUT = 28
CURL_UNREACHABLE = {5, 6, 7, CURL_TIMEOUT, 35, 52, 56}
USER_AGENT = "Live-Environment-Streams-validate/1.0"  # plain and honest, as PLAYBACK.md asks


def curl(url: str, timeout: int, want_body: bool) -> tuple[int, str, bytes]:
    """Run curl once. Returns (exit_code, http_code, first bytes of body)."""
    cmd = ["curl", "-s", "-L", "-A", USER_AGENT, "--max-time", str(timeout),
           "-w", "%{http_code}"]
    if want_body:
        # Playlists are small; cap the read so a misconfigured URL cannot stream forever.
        cmd += ["--max-filesize", "2000000", "-o", "-"]
    else:
        cmd += ["-o", os.devnull]
    try:
        res = subprocess.run(cmd + [url], capture_output=True, timeout=timeout + 5)
    except subprocess.TimeoutExpired:
        return CURL_TIMEOUT, "000", b""
    out = res.stdout
    return res.returncode, out[-3:].decode("ascii", "replace"), out[:-3]


def probe_once(url_type: str, url: str, timeout: int) -> tuple[str, str]:
    """Return (outcome, detail) where outcome is ok / failed / timeout / unreachable."""
    if url_type == "hls":
        code, http, body = curl(url, timeout, want_body=True)
        if code in CURL_UNREACHABLE and not http.startswith("2"):
            return ("timeout" if code == CURL_TIMEOUT else "unreachable"), f"curl exit {code}"
        if not http.startswith("2"):
            return "failed", f"HTTP {http}"
        if b"#EXTM3U" not in body[:1024]:
            return "failed", f"HTTP {http} but body is not an HLS playlist"
        return "ok", f"HTTP {http}"

    if url_type in ("mjpeg", "mp4"):
        code, http, _ = curl(url, timeout, want_body=False)
        # An MJPEG stream never ends, so curl stops at --max-time (exit 28) after a 2xx.
        if http.startswith("2"):
            return "ok", f"HTTP {http}"
        if code in CURL_UNREACHABLE:
            return ("timeout" if code == CURL_TIMEOUT else "unreachable"), f"curl exit {code}"
        return "failed", f"HTTP {http}"

    return "skipped", f"url_type {url_type!r} is not probed"


def probe(props: dict, timeout: int, regional: set[str]) -> tuple[str, str]:
    """Probe with one retry at double the timeout, and map regional misses."""
    url_type, url = props.get("url_type", ""), props.get("url", "")
    t = timeout if url_type == "hls" else min(timeout, 5)  # endless streams: 5 s is plenty
    outcome, detail = probe_once(url_type, url, t)
    if outcome in ("failed", "timeout", "unreachable"):
        outcome, detail = probe_once(url_type, url, t * 2)
    if outcome in ("timeout", "unreachable") and props.get("country_code") in regional:
        return "unreachable_from_runner", detail
    if outcome == "unreachable":
        return "timeout", detail
    return outcome, detail


def shard_of(url: str, count: int) -> int:
    return zlib.crc32(url.encode("utf-8")) % count


def parse_shard(text: str) -> tuple[int, int]:
    try:
        i, n = (int(x) for x in text.split("/"))
    except ValueError:
        raise argparse.ArgumentTypeError("use I/N, e.g. 3/14")
    if n < 1 or not 0 <= i < n:
        raise argparse.ArgumentTypeError("need 0 <= I < N")
    return i, n


def summary_markdown(meta: dict, counts: Counter, by_type: dict, problems: list) -> str:
    lines = [
        f"## Stream validation: {meta['scope']}",
        "",
        f"Checked {meta['checked']} of {meta['total']} streams on {meta['started']}.",
        "Failures below did not change `streams.geojson`; only `ok` streams were re-stamped.",
        "",
        "| Outcome | Count |",
        "|---|---|",
    ]
    lines += [f"| {k} | {v} |" for k, v in counts.most_common()]
    lines += ["", "| url_type | " + " | ".join(sorted(counts)) + " |",
              "|---|" + "---|" * len(counts)]
    for t, c in sorted(by_type.items()):
        lines.append(f"| {t} | " + " | ".join(str(c.get(k, 0)) for k in sorted(counts)) + " |")
    if problems:
        lines += ["", f"First {min(len(problems), 50)} non-ok streams:", ""]
        for p in problems[:50]:
            lines.append(f"- `{p['outcome']}` {p['country_code']} {p['source_family']}: "
                         f"{p['name']} ({p['detail']})")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Validate stream URLs")
    parser.add_argument("--input", type=Path, default=DEFAULT_GEOJSON,
                        help="GeoJSON file to read and update (default: streams.geojson)")
    parser.add_argument("--source", help="Only validate this source_family")
    parser.add_argument("--type", help="Only validate this url_type")
    parser.add_argument("--shard", type=parse_shard, metavar="I/N",
                        help="Only validate shard I of N (stable split by URL hash)")
    parser.add_argument("--limit", type=int, help="Max streams to validate (after filters)")
    parser.add_argument("--workers", type=int, default=8, help="Parallel probes (default 8)")
    parser.add_argument("--timeout", type=int, default=10, help="HLS timeout in seconds")
    parser.add_argument("--regional", default=DEFAULT_REGIONAL,
                        help="Country codes whose timeouts count as unreachable_from_runner "
                             f"(default {DEFAULT_REGIONAL}; empty string for none)")
    parser.add_argument("--report", type=Path, default=Path("validation-report.json"),
                        help="Where to write the per-stream report")
    parser.add_argument("--dry-run", action="store_true", help="Show plan without probing")
    args = parser.parse_args()

    regional = {c.strip().upper() for c in args.regional.split(",") if c.strip()}

    with open(args.input) as f:
        data = json.load(f)
    features = data["features"]

    targets = []
    for feat in features:
        p = feat["properties"]
        if args.source and p.get("source_family") != args.source:
            continue
        if args.type and p.get("url_type") != args.type:
            continue
        if args.shard and shard_of(p.get("url", ""), args.shard[1]) != args.shard[0]:
            continue
        targets.append(feat)
    if args.limit:
        targets = targets[:args.limit]

    scope = []
    if args.shard:
        scope.append(f"shard {args.shard[0]}/{args.shard[1]}")
    if args.type:
        scope.append(f"type {args.type}")
    if args.source:
        scope.append(f"source {args.source}")
    if args.limit:
        scope.append(f"limit {args.limit}")
    scope = ", ".join(scope) or "all streams"

    plan_types = Counter(t["properties"].get("url_type") for t in targets)
    plan_cc = Counter(t["properties"].get("country_code") for t in targets)
    print(f"Validating {len(targets)} of {len(features)} streams ({scope})")
    print(f"  by url_type: {dict(plan_types)}")
    print(f"  by country:  {dict(plan_cc)}")
    print(f"  regional (timeouts -> unreachable_from_runner): {sorted(regional) or 'none'}")

    if args.dry_run:
        for t in targets[:20]:
            p = t["properties"]
            print(f"  [{p['url_type']}] {p['source_family']}: {p['name']}")
        if len(targets) > 20:
            print(f"  ... and {len(targets) - 20} more")
        return

    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        results = list(pool.map(lambda f: probe(f["properties"], args.timeout, regional),
                                targets))

    counts, by_type, rows = Counter(), {}, []
    for feat, (outcome, detail) in zip(targets, results):
        p = feat["properties"]
        counts[outcome] += 1
        by_type.setdefault(p.get("url_type"), Counter())[outcome] += 1
        if outcome == "ok":
            p["status"] = "active"
            p["last_verified"] = started
        rows.append({
            "outcome": outcome, "detail": detail, "name": p.get("name"),
            "url": p.get("url"), "url_type": p.get("url_type"),
            "country_code": p.get("country_code"), "source_family": p.get("source_family"),
            "last_verified": p.get("last_verified"),
        })

    if counts["ok"]:
        with open(args.input, "w") as f:
            f.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")

    meta = {"scope": scope, "started": started, "checked": len(targets),
            "total": len(features), "regional": sorted(regional), "counts": dict(counts)}
    problems = [r for r in rows if r["outcome"] != "ok"]
    with open(args.report, "w") as f:
        json.dump({"meta": meta, "results": rows}, f, indent=2, ensure_ascii=False)
        f.write("\n")

    md = summary_markdown(meta, counts, by_type, problems)
    print("\n" + md)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(md)
    print(f"Report: {args.report}")
    print(f"Re-stamped {counts['ok']} streams in {args.input}; failures left unchanged.")


if __name__ == "__main__":
    main()
