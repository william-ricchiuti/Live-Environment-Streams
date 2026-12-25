#!/usr/bin/env python3
"""
Probe stream URLs and report what was reachable from this machine.

Requires: curl on PATH (for HLS). No Python packages.

This script never changes streams.geojson. `status` and `last_verified` keep meaning what
the production pipeline recorded; a check from one machine (pass or fail) is not that.
Every result goes to the report file only, for a person to review.

Outcomes in the report:
  ok                       answered correctly: HLS 2xx with an #EXTM3U playlist; MJPEG 2xx
                           with a JPEG frame in the first bytes; MP4 2xx with an `ftyp` box.
                           It does not prove that live video plays: a finished recording, a
                           frozen picture or a playlist with missing segments is also `ok`
  failed                   the server sent an HTTP response, but an error, an empty body or
                           the wrong content (e.g. Iowa DOT's 204 for a camera that is off)
  timeout                  no HTTP response in time (after one retry with a longer timeout)
  unreachable              no HTTP response: DNS, refused, reset, TLS handshake or garbled
                           reply. A TLS certificate that fails verification is `failed`,
                           and so is a malformed URL.
  unreachable_from_runner  timeout or unreachable for a stream in a --regional country;
                           these feeds often time out outside Asia but play from there.
                           A real HTTP response (e.g. 404) from them is still `failed`.

Coverage: --shard I/N checks only the streams whose URL hashes to I (mod N). Shard
membership is stable, so running shards 0..N-1 covers every stream once. The CI workflow
picks the shard from the run number, so N consecutive runs cover the whole file.

Usage:
    python scripts/validate.py --dry-run                     # Plan for the whole file
    python scripts/validate.py --shard 3/14 --dry-run        # Plan for one shard
    python scripts/validate.py --shard 3/14                  # Probe one shard
    python scripts/validate.py --type mjpeg --limit 5        # Small sample of one type
    python scripts/validate.py --source vegvesen_video       # One source family
"""

import argparse
import http.client
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_GEOJSON = Path(__file__).parent.parent / "streams.geojson"
DEFAULT_REGIONAL = "ID,TH"

# curl exit codes that mean "could not reach the server" rather than "server said no".
CURL_TIMEOUT = 28
# curl exits where the server answered but its TLS certificate failed verification:
# 51 peer certificate / hostname not OK, 60 unknown or self-signed CA, 83 issuer check,
# 91 bad certificate status (OCSP). A server-side fault, not a reachability problem.
# (58 and 77 are about our own client cert / CA bundle, so they are not listed.)
CURL_CERT_ERRORS = {51, 60, 83, 91}
PER_HOST = 2  # simultaneous probes per server
USER_AGENT = "Live-Environment-Streams-validate/1.0"  # plain and honest, as PLAYBACK.md asks


def curl(url: str, timeout: int, want_body: bool) -> tuple[int, str, bytes]:
    """Run curl once. Returns (exit_code, http_code, first bytes of body)."""
    cmd = ["curl", "-q", "-g", "-s", "-L", "-A", USER_AGENT, "--max-time", str(timeout),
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


def no_response(curl_exit: int) -> str:
    return "timeout" if curl_exit == CURL_TIMEOUT else "unreachable"


def probe_hls(url: str, timeout: int) -> tuple[str, str]:
    code, http, body = curl(url, timeout, want_body=True)
    # curl prints 000 when no HTTP response arrived at all, whatever its exit code
    # (timeout, refused, TLS failure, garbled reply). Classify that before HTTP status.
    if code in CURL_CERT_ERRORS:
        return "failed", f"TLS certificate error (curl exit {code})"
    # After a redirect curl reports the 3xx even when the redirect target never answered.
    if http == "000" or not http.isdigit() or (code and http.startswith("3") and code != 47):
        return no_response(code), f"no HTTP response (curl exit {code})"
    if not http.startswith("2"):
        return "failed", f"HTTP {http}"
    if not body:
        return "failed", f"HTTP {http} with empty body"
    if not body.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"#EXTM3U"):
        return "failed", f"HTTP {http} but body is not an HLS playlist"
    return "ok", f"HTTP {http}"


STREAM_READ_LIMIT = 256 * 1024  # stop after this many bytes even without a marker


def _cut(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def _with_deadline(base):
    """The socket timeout restarts at every byte; this ends the connection for good."""
    class Conn(base):
        def connect(self):
            super().connect()
            t = threading.Timer(self.timeout + 1, _cut, [self.sock])
            t.daemon = True
            t.start()
    return Conn


class _HTTP(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_with_deadline(http.client.HTTPConnection), req)


class _HTTPS(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_with_deadline(http.client.HTTPSConnection), req)


OPENER = urllib.request.build_opener(_HTTP, _HTTPS)


def probe_stream(url_type: str, url: str, timeout: int) -> tuple[str, str]:
    """MJPEG/MP4: read a bounded amount and stop. Never waits for an endless stream to end."""
    deadline = time.monotonic() + timeout
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        resp = OPENER.open(req, timeout=timeout)
        if time.monotonic() > deadline + 0.5:  # cut off by _with_deadline
            resp.close()
            return "timeout", "headers did not finish in time"
    except urllib.error.HTTPError as e:
        return "failed", f"HTTP {e.code}"
    except (socket.timeout, TimeoutError) as e:
        return "timeout", f"no HTTP response ({e})"
    except ssl.SSLCertVerificationError as e:
        return "failed", f"TLS certificate error ({e.verify_message or e})"
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLCertVerificationError):
            return "failed", f"TLS certificate error ({e.reason.verify_message or e.reason})"
        if isinstance(e.reason, (socket.timeout, TimeoutError)):
            return "timeout", f"no HTTP response ({e.reason})"
        return "unreachable", f"no HTTP response ({e.reason})"
    except (OSError, ValueError, http.client.HTTPException) as e:  # reset, garbled reply
        if time.monotonic() > deadline + 0.5:
            return "timeout", "headers did not finish in time"
        return "unreachable", f"no HTTP response ({type(e).__name__}: {e})"

    with resp:
        status = resp.status
        if not 200 <= status < 300:
            return "failed", f"HTTP {status}"
        buf = b""
        try:
            while len(buf) < STREAM_READ_LIMIT and time.monotonic() < deadline:
                chunk = resp.read1(16384)
                if not chunk:
                    break
                buf += chunk
                if url_type == "mjpeg" and b"\xff\xd8" in buf:
                    return "ok", f"HTTP {status}, JPEG frame after {len(buf)} bytes"
                if url_type == "mp4" and len(buf) >= 12:
                    break
        except (OSError, http.client.HTTPException):  # incl. socket timeouts
            pass  # judge what arrived before the stall

    if url_type == "mp4":
        if b"ftyp" in buf[:64]:
            return "ok", f"HTTP {status}, MP4 header"
        what = "no bytes" if not buf else "no MP4 ftyp box in the first bytes"
        return "failed", f"HTTP {status} but {what} within {timeout}s"
    what = "no bytes" if not buf else f"{len(buf)} bytes without a JPEG frame"
    return "failed", f"HTTP {status} but {what} within {timeout}s"


def malformed(url: str) -> bool:
    try:
        parts = urllib.parse.urlsplit(url)
        parts.port  # raises ValueError on a bad port
    except ValueError:
        return True
    return (parts.scheme not in ("http", "https") or not parts.hostname or not url.isascii()
            or bool(re.search(r"[\s\x00-\x1f\x7f]", url)))


def probe_once(url_type: str, url: str, timeout: int) -> tuple[str, str]:
    """Return (outcome, detail): ok / failed / timeout / unreachable / skipped."""
    if malformed(url):  # curl and urllib would send no request at all
        return "failed", "malformed URL"
    if url_type == "hls":
        return probe_hls(url, timeout)
    if url_type in ("mjpeg", "mp4"):
        return probe_stream(url_type, url, timeout)
    return "skipped", f"url_type {url_type!r} is not probed"


def probe(props: dict, timeout: int, regional: set[str], stop=None) -> tuple[str, str]:
    """Probe with one retry at double the timeout, and map regional no-response cases."""
    url_type, url = props.get("url_type", ""), props.get("url", "")
    outcome, detail = probe_once(url_type, url, timeout)
    # A 4xx is an answer (403, 404, 429 ...): asking again at once only adds load.
    # Ctrl-C also kills curl, which looks like a network failure: don't retry after it.
    if (outcome in ("failed", "timeout", "unreachable") and not detail.startswith("HTTP 4")
            and not (stop and stop.is_set())):
        outcome, detail = probe_once(url_type, url, timeout * 2)
    if outcome in ("timeout", "unreachable") and props.get("country_code") in regional:
        return "unreachable_from_runner", detail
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


def positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("use a whole number")
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def summary_markdown(meta: dict, counts: Counter, by_type: dict, problems: list) -> str:
    lines = [
        f"## Stream validation: {meta['scope']}",
        "",
        f"Checked {meta['checked']} of {meta['total']} streams on {meta['started']}.",
        "Report only: `streams.geojson` was not changed, whatever the outcome.",
        "",
        "| Outcome | Count |",
        "|---|---|",
    ]
    lines += [f"| {k} | {v} |" for k, v in counts.most_common()]
    lines += ["", "| url_type | " + " | ".join(sorted(counts)) + " |",
              "|---|" + "---|" * len(counts)]
    for t, c in sorted(by_type.items(), key=lambda x: str(x[0])):
        lines.append(f"| {t} | " + " | ".join(str(c.get(k, 0)) for k in sorted(counts)) + " |")
    if problems:
        lines += ["", f"First {min(len(problems), 50)} non-ok streams:", ""]
        for p in problems[:50]:
            lines.append(f"- `{p['outcome']}` {p['country_code']} {p['source_family']}: "
                         f"{p['name']} ({p['detail']})")
    return "\n".join(lines) + "\n"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Validate stream URLs")
    parser.add_argument("--input", type=Path, default=DEFAULT_GEOJSON,
                        help="GeoJSON file to read (default: streams.geojson); never written")
    parser.add_argument("--source", help="Only validate this source_family")
    parser.add_argument("--type", help="Only validate this url_type")
    parser.add_argument("--shard", type=parse_shard, metavar="I/N",
                        help="Only validate shard I of N (stable split by URL hash)")
    parser.add_argument("--limit", type=positive_int, help="Max streams to validate (after filters)")
    parser.add_argument("--workers", type=positive_int, default=8, help="Parallel probes (default 8)")
    parser.add_argument("--timeout", type=positive_int, default=10, help="Per-probe timeout in seconds (retry uses double)")
    parser.add_argument("--regional", default=DEFAULT_REGIONAL,
                        help="Country codes whose timeouts count as unreachable_from_runner "
                             f"(default {DEFAULT_REGIONAL}; empty string for none)")
    parser.add_argument("--report", type=Path, default=Path("validation-report.json"),
                        help="Where to write the per-stream report")
    parser.add_argument("--dry-run", action="store_true", help="Show plan without probing")
    args = parser.parse_args()

    if args.report.resolve() == args.input.resolve():
        parser.error("--report must not be the input file")
    if not args.report.resolve().parent.is_dir():
        parser.error(f"no such directory: {args.report.parent}")

    regional = {c.strip().upper() for c in args.regional.split(",") if c.strip()}

    with open(args.input, encoding="utf-8") as f:
        data = json.load(f)
    features = data["features"]

    targets = []
    for feat in features:
        p = feat["properties"]
        if args.source and p.get("source_family") != args.source:
            continue
        if args.type and p.get("url_type") != args.type:
            continue
        targets.append(feat)
    if not targets:
        parser.error("no stream matches these filters (source names are the keys of sources.json)")
    if args.shard:  # a small source can have empty shards; that is not an error
        targets = [t for t in targets
                   if shard_of(t["properties"].get("url", ""), args.shard[1]) == args.shard[0]]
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

    # One slot per server, however its address is written (letter case, default port).
    hosts = [re.sub(r"^\w+://([^/?#]*).*", r"\1", t["properties"].get("url") or "").lower() for t in targets]
    hosts = [re.sub(r":(80|443)$", "", h) for h in hosts]
    slots = {h: threading.Semaphore(PER_HOST) for h in hosts}
    seen, order = Counter(), []  # round-robin over hosts, so workers rarely wait for a slot
    for h, t in zip(hosts, targets):
        order.append((seen[h], len(order), h, t))
        seen[h] += 1
    order.sort(key=lambda x: x[:2])
    targets = [x[3] for x in order]

    stop = threading.Event()

    def polite(item):
        with slots[item[2]]:
            if stop.is_set():
                return "skipped", "interrupted"
            return probe(item[3]["properties"], args.timeout, regional, stop)

    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        try:
            results = list(pool.map(polite, order))
        except KeyboardInterrupt:
            stop.set()  # queued probes return at once; those in flight finish
            raise

    counts, by_type, rows = Counter(), {}, []
    for feat, (outcome, detail) in zip(targets, results):
        p = feat["properties"]
        counts[outcome] += 1
        by_type.setdefault(p.get("url_type"), Counter())[outcome] += 1
        rows.append({
            "outcome": outcome, "detail": detail, "name": p.get("name"),
            "url": p.get("url"), "url_type": p.get("url_type"),
            "country_code": p.get("country_code"), "source_family": p.get("source_family"),
            "last_verified": p.get("last_verified"),
        })

    meta = {"scope": scope, "started": started, "checked": len(targets),
            "total": len(features), "regional": sorted(regional), "counts": dict(counts)}
    problems = [r for r in rows if r["outcome"] != "ok"]
    with open(args.report, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "results": rows}, f, indent=2, ensure_ascii=False)
        f.write("\n")

    md = summary_markdown(meta, counts, by_type, problems)
    print("\n" + md)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(md)
    print(f"Report: {args.report}")
    print(f"{args.input} was not changed.")


if __name__ == "__main__":
    main()
