#!/usr/bin/env python3
"""
Export streams.geojson from a RainAlways-style SQLite camera database.

Reads a local SQLite file strictly read-only (``mode=ro``), selects the
``status='validated'`` live-video and MJPEG rows, applies the publication
policy below (no token/signed URLs, no sources whose terms forbid listing,
no retired families), applies the reviewed fixes in ``corrections.json`` and
writes the repository's GeoJSON schema.

Usage:
    python scripts/export_from_sqlite.py --db path/to/streams.db --out streams.geojson
    python scripts/export_from_sqlite.py --db streams.db --out -      # GeoJSON to stdout

Exclusion counts (never URLs) are printed to stderr.
Standard library only.
"""

import argparse
import ipaddress
import json
import re
import sqlite3
import sys
import urllib.parse
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Publication policy
# ---------------------------------------------------------------------------

# Families that are retired from the dataset (see CHANGELOG 4.0.0).
RETIRED_FAMILIES = {
    "skylinewebcams": "retired: IP-blocked since 2026-06, page URLs need expiring tokens",
    "skyline-youtube": "retired: YouTube server-side extraction blocked",
    "youtube": "retired: YouTube server-side extraction blocked",
    "webcamera_pl": "retired: licence terms forbid redistribution",
}

# Families left out because their terms forbid listing/redistribution or could
# not be cleared. One line per family; details in SOURCES-REVIEW.md.
LICENCE_EXCLUDED_FAMILIES = {
    "opencctv": "aggregator terms forbid scraping/bulk download",
    "manual": "harvested via opencctv; mixed private hosts",
    "paspro": "private toll operator, terms not found",
    "bpjt_stale": "private toll operator hosts, terms not found",
    "wikaserangpanimbang": "private toll operator, terms not found",
    "nysdot_511": "feed access needs the NYSDOT Developers Access Agreement (not reviewed)",
    "itic": "private non-profit, all rights reserved",
    "camguide": "directory of commercial/private streams",
    "brownrice": "commercial host, owners' terms unknown",
    "ipcamlive": "commercial host, owners' terms unknown",
    "osm_webcam_pages": "small private sites, terms not checked",
    "pixels_guyana": "private operator, no terms found",
    "worldviewstream": "re-hosts third-party streams, forbids commercial redistribution",
    "coastalwatch-au": "commercial subscription network",
    "maritime-nsw": "served from Coastalwatch infrastructure",
    "resortcams": "no use without written consent",
    "novascotia_webcams": "commercial, licences sold, non-commercial terms",
    "wral": "broadcaster, redistribution forbidden",
    "skyrail": "personal use only, no data extraction",
    "balticlivecam": "copyright notice, no open licence; token URLs",
    "wetmet-poconos": "commercial; per-client uid parameter",
    "goakamai_hdot": "no republishing without written permission from Hawaii DOT and Honolulu DTS",
    "cctv-salatiga": "no recording, distribution or use of the footage without written permission",
    "aldot": "streams now FairPlay SAMPLE-AES encrypted (checked 2026-11-03)",
}

# The allowlist: every published family, the credit it asks for, and the
# host suffixes its streams may use. A family not listed here is never
# exported, and a row whose host is not one of its family's hosts is dropped.
PUBLISHED_FAMILIES = {
    "caltrans": ("Caltrans (California Department of Transportation)", ("wzmedia.dot.ca.gov",)),
    "vdot": ("VDOT (Virginia Department of Transportation)", ("vdotcameras.com",)),
    "mndot": ("MnDOT (Minnesota Department of Transportation)", ("video.dot.state.mn.us",)),
    "iowa_dot": ("Iowa Department of Transportation (CC BY 4.0, "
                 "https://creativecommons.org/licenses/by/4.0/)", ("iowadot.gov",)),
    "mdsha": ("State of Maryland (MDOT SHA CHART)", ("sha.maryland.gov",)),
    "seattle_sdot": ("City of Seattle Department of Transportation", ("61e0c5d388c2e.streamlock.net",)),
    "ladotd_511": ("Louisiana DOTD (511LA)", ("dotd.la.gov",)),
    "deldot": ("DelDOT (Delaware Department of Transportation)", ("deldot.gov",)),
    # The licence's own default wording, with the two links it asks for.
    "vegvesen_video": (
        "Contains data under the Norwegian licence for Open Government data (NLOD) distributed by "
        "Statens vegvesen (Norwegian Public Roads Administration). "
        "Licence: https://data.norge.no/nlod/en/2.0 "
        "Source: https://dataut.vegvesen.no/en/dataset/webkamera",
        ("kamera.vegvesen.no",)),
    # Credit in the form that the licence's Exhibit asks for. Rows that are not in the licensed
    # dataset have their own credit in corrections.json.
    "tdx_city_cctv": (
        "Department of Transportation, Keelung City Government, 2024, CCTV static information. "
        "The Open Data is made available to the public under the Open Government Data License, "
        "User can make use of it when complying to the condition and obligation of its terms. "
        "Open Government Data License: https://data.gov.tw/license",
        ("cctv.klcg.gov.tw",)),
    "trafficvision": ("Department of Highways, Thailand", ("highwaytraffic.go.th",)),
    "hessen_mobil": ("Hessen Mobil", ("verkehrsservice.hessen.de",)),
    "atcs-bandung": ("Dinas Perhubungan Bandung (Indonesia)", ("bandung.go.id",)),
    "atcs-cianjur": ("Dinas Perhubungan Cianjur (Indonesia)", ("cianjurkab.go.id",)),
    "atcs-denpasar": ("Dinas Perhubungan Denpasar (Indonesia)", ("denpasarkota.go.id",)),
    "atcs-palembang": ("Dinas Perhubungan Palembang (Indonesia)", ("palembang.go.id",)),
    "atcs-pekanbaru": ("Dinas Perhubungan Pekanbaru (Indonesia)", ("pekanbaru.go.id",)),
    "atcs-tasikmalaya": ("Dinas Perhubungan Tasikmalaya (Indonesia)", ("tasikmalayakota.go.id",)),
    "cctv-cirebon": ("Dinas Perhubungan Cirebon (Indonesia)", ("cirebonkota.go.id",)),
    "cctv-jogjakota": ("Dinas Perhubungan Kota Yogyakarta (Indonesia)", ("jogjakota.go.id",)),
    "cctv-kebumen": ("Dinas Perhubungan Kebumen (Indonesia)", ("kebumenkab.go.id",)),
    "cctv-magelang": ("Dinas Perhubungan Magelang (Indonesia)", ("magelangkota.go.id",)),
    "cctv-padang": ("Dinas Perhubungan Padang (Indonesia)", ("padang.go.id",)),
    "cctv-wonosobo": ("Dinas Perhubungan Wonosobo (Indonesia)", ("wonosobokab.go.id",)),
}

# Hosts whose stream URLs carry expiring or per-session credentials.
TOKEN_HOST_SUFFIXES = (
    "balticlivecam.com",
    "skylinewebcams.com",
    "youtube.com",
    "youtu.be",
    "googlevideo.com",
    "wetmet.net",
)

# Query parameters allowed in a published URL. Everything else (tokens,
# signatures, session ids, unknown keys) drops the URL.
SAFE_QUERY_KEYS = frozenset()

PRIVATE_HOST_SUFFIXES = (".local", ".internal", ".lan", ".home", ".localdomain", ".localhost")

# Path fragments that indicate session-bound or credential-bearing URLs
# (Wowza per-session chunklists, bearer path segments, JWTs, /token=.../ segments).
# Matched against the percent-decoded path. No published URL has "=" in its path, so any
# key=value segment is refused, whatever the key is called.
AUTH_PATH_RE = re.compile(
    r"(/(chunklist|media)(_[^/]*)?_w\d+|/(bearer|token)/|/eyJ[A-Za-z0-9_-]{10,}|/\(S\(|[=?;#])", re.IGNORECASE)
# Browsers read "\\" as "/" and drop tabs and newlines, so the host checked here would not be
# the host they open.
MALFORMED_URL_RE = re.compile(r"[\s\\\x00-\x20\x7f\ufffd#]")

# Producer-specific family names folded into one published family.
FAMILY_ALIASES = {
    "nysdot": "nysdot_511",
    "nysdot_probe": "nysdot_511",
    "ladot": "ladotd_511",
    "ladot_probe": "ladotd_511",
    "Louisiana_DOT": "ladotd_511",
    "vdotcameras": "vdot",
    "iticfoundation": "itic",
    "salatiga": "cctv-salatiga",
    "camguide-ipcamlive": "camguide",
    "brownrice-visitdebeaches": "brownrice",
    "src2-p4-tourism-fiji-samoa": "ipcamlive",
    "src2-p1-osm-choco-amazon": "pixels_guyana",
    "opencctv-eame": "opencctv",
    "OpenTrafficCamMap": "caltrans",
    # Rows labelled autobahn_nrw are Hessen Mobil clips.
    "autobahn_nrw": "hessen_mobil",
}
CALTRANS_DISTRICT_RE = re.compile(r"^Caltrans_D\d+$")

# Production scene/category labels -> published environment.
ENVIRONMENT_MAP = {
    "traffic": "traffic", "highway": "traffic",
    "city": "urban", "urban": "urban", "street": "urban", "webcam": "urban",
    "urban_panorama": "urban",
    "beach": "coastal", "waterfront": "coastal", "pier": "coastal",
    "coastal": "coastal", "boardwalk": "coastal",
    "harbor": "harbor", "marina": "marina",
    "river": "waterway", "water": "waterway", "waterfall": "waterway",
    "lake": "lake",
    "mountain": "mountain", "ski": "mountain",
    "nature": "nature",
    "landmark": "landmark",
    "airport": "transport",
}

# Reviewed fixes to single rows, matched by stream URL. They live here and not only in
# streams.geojson, so that the next export keeps them even if the database still has the
# old value. Keys: position [lng, lat], coordinates_quality, name, scene_type,
# attribution, drop (reason).
CORRECTIONS_PATH = Path(__file__).with_name("corrections.json")
CORRECTION_KEYS = {"url", "position", "coordinates_quality", "name", "scene_type", "attribution",
                   "drop", "source", "reason", "note"}

QUERY = """
    SELECT url, title, display_name, lat, lng, country_code, source,
           category, scene_type, width, height, last_validated, quality_tier,
           source_kind, geolocation_confidence, quarantine_until
    FROM streams
    WHERE status = 'validated' AND source_kind IN ('video', 'mjpeg')
    ORDER BY url, source
"""


def canonical_family(source):
    source = (source or "").strip() or "unknown"
    if CALTRANS_DISTRICT_RE.match(source):
        return "caltrans"
    return FAMILY_ALIASES.get(source, source)


def host_matches(host, suffixes):
    return any(host == s or host.endswith("." + s) for s in suffixes)


def url_exclusion(url, family):
    """Return a reason string if the URL must not be published, else None."""
    if MALFORMED_URL_RE.search(url):
        return "malformed_url"
    try:
        parts = urllib.parse.urlsplit(url)
        parts.port  # raises ValueError if it is not a number
    except ValueError:
        return "malformed_url"
    if parts.scheme not in ("http", "https"):
        return "non_http_url"
    if parts.username or parts.password:
        return "credentials_in_url"
    if parts.fragment or ";" in parts.path:
        return "fragment_or_path_params"
    host = (parts.hostname or "").lower()
    try:
        ipaddress.ip_address(host)
        return "bare_ip_host"
    except ValueError:
        pass
    if "." not in host or host.endswith(PRIVATE_HOST_SUFFIXES) or re.fullmatch(r"[0-9a-fx.]+", host):
        return "private_host"
    if host_matches(host, TOKEN_HOST_SUFFIXES):
        return "token_host"
    if not host_matches(host, PUBLISHED_FAMILIES[family][1]):
        return "host_not_in_family"
    for key, _ in urllib.parse.parse_qsl(parts.query, keep_blank_values=True):
        if key.lower() not in SAFE_QUERY_KEYS:
            return "query_param"
    if AUTH_PATH_RE.search(urllib.parse.unquote(parts.path)):
        return "session_or_bearer_path"
    if re.search(r"\.(jpe?g|png|gif|webp|mpd|webm|html?)$", parts.path, re.IGNORECASE):
        return "not_hls_mjpeg_or_mp4"
    return None


def url_type(url, source_kind):
    if source_kind == "mjpeg":
        return "mjpeg"
    parts = urllib.parse.urlsplit(url)
    path = parts.path.lower()
    query = parts.query.lower()
    if ".m3u8" in path:
        return "hls"
    if path.endswith(".mp4") or "format=mp4" in query:
        return "mp4"
    return "hls"


def iso_utc(value):
    """ISO 8601 UTC string, None for an empty value, ValueError if unparseable."""
    if value in (None, "", 0):
        return None
    try:
        epoch = float(value)
    except (TypeError, ValueError):
        epoch = None
    if epoch is not None:
        if epoch > 1e12:  # milliseconds
            epoch /= 1000.0
        if not 1e9 < epoch < 1e10:  # e.g. "20261101" is a date, not 20 million seconds
            raise ValueError("not a Unix time")
        return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat(timespec="seconds")
    # Python 3.9 and 3.10 read only 3 or 6 decimals.
    value = re.sub(r"\.(\d+)", lambda m: "." + m[1][:6].ljust(6, "0"), str(value).strip())
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def normalised_url_key(url):
    """Duplicate-detection key: lower-case host, default ports dropped."""
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    port = parts.port
    if port and not ((parts.scheme == "https" and port == 443) or (parts.scheme == "http" and port == 80)):
        host = f"{host}:{port}"
    return (host, parts.path, parts.query)


def us_label(name):
    """US cameras are labelled by name. The database's own short labels lose words and slashes
    ("N/O Kansas Ave" became "N O Kansas Ave"), so they are not used."""
    return re.sub(r"^US - ([^-]+?) - ", r"\1 ", name) + ", USA"


def coordinates_quality(confidence, shared_count):
    """Camera-level unless the position is shared by several cameras or the
    importer marked it as a fallback."""
    confidence = 0.5 if confidence is None else float(confidence)
    if confidence < 0.45:
        return "country_centroid"
    return "exact" if shared_count < 3 else "city"


def load_corrections(path=CORRECTIONS_PATH):
    """{url: correction} from corrections.json."""
    entries = json.loads(Path(path).read_text(encoding="utf-8"))["corrections"]
    by_url = {e["url"]: e for e in entries}
    for e in entries:
        lng, lat = e.get("position", (0, 0))
        if set(e) - CORRECTION_KEYS or not (-90 <= lat <= 90 and -180 <= lng <= 180):
            raise ValueError(f"{path}: unknown key or bad position for {e['url']}")
    if len({normalised_url_key(u) for u in by_url}) != len(entries):
        raise ValueError(f"{path}: two corrections for the same url")
    return by_url


def build(db_path, now_epoch, corrections=None):
    corrections = load_corrections() if corrections is None else corrections
    # Matched like duplicates are, so a fix still applies when only the scheme, the case of the
    # host or a default port changes.
    corrections = {normalised_url_key(u): fix for u, fix in corrections.items()}
    # as_uri() escapes "?", "#" and "%", which would otherwise cut off mode=ro.
    conn = sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True)
    conn.text_factory = lambda b: b.decode("utf-8", "replace")
    try:
        rows = conn.execute(QUERY).fetchall()
    finally:
        conn.close()

    # Of an http/https pair, keep https.
    rows.sort(key=lambda r: not str(r[0] or "").strip().lower().startswith("https:"))
    excluded = Counter()
    used = set()
    candidates = []
    seen_urls = set()
    for (url, title, display_name, lat, lng, cc, source, category, scene_type,
         width, height, last_validated, tier, source_kind, geo_conf, quarantine_until) in rows:
        url = (url or "").strip().replace(" ", "%20")
        family = canonical_family(source)
        if family in RETIRED_FAMILIES:
            excluded["retired_family"] += 1
            continue
        if family in LICENCE_EXCLUDED_FAMILIES:
            excluded[f"licence:{family}"] += 1
            continue
        if family not in PUBLISHED_FAMILIES:
            # Allowlist: a family nobody has reviewed is never published.
            excluded[f"not_reviewed:{family}"] += 1
            continue
        reason = url_exclusion(url, family)
        if reason:
            excluded[reason] += 1
            continue
        key = normalised_url_key(url)
        if key in corrections:
            used.add(key)
            if "drop" in corrections[key]:
                excluded["dropped_by_correction"] += 1
                continue
        try:
            quarantined = bool(quarantine_until) and not float(quarantine_until) <= now_epoch
        except (TypeError, ValueError):
            quarantined = True  # unreadable state fails closed
        if quarantined:
            excluded["currently_quarantined"] += 1
            continue
        try:
            last_verified = iso_utc(last_validated)
        except (TypeError, ValueError, OverflowError, OSError):
            excluded["unparseable_last_validated"] += 1
            continue
        try:
            lat, lng = float(lat), float(lng)
        except (TypeError, ValueError):
            excluded["no_coordinates"] += 1
            continue
        if not (-90 <= lat <= 90 and -180 <= lng <= 180) or (lat == 0 and lng == 0):
            excluded["bad_coordinates"] += 1
            continue
        try:
            width, height = (int(float(x)) if x else None for x in (width, height))
            geo_conf = None if geo_conf is None else float(geo_conf)
        except (TypeError, ValueError, OverflowError):
            excluded["bad_number"] += 1
            continue
        if key in seen_urls:
            excluded["duplicate_url"] += 1
            continue
        seen_urls.add(key)
        candidates.append((url, title, display_name, lat, lng, cc, family, category,
                           scene_type, width, height, last_verified, tier,
                           source_kind, geo_conf))

    # Count shared positions before the corrections: a camera left behind on a town centre is
    # still at town level after its neighbours have moved to their own positions.
    shared = Counter((round(c[3], 4), round(c[4], 4)) for c in candidates)
    final = Counter()
    for c in candidates:
        lng, lat = corrections.get(normalised_url_key(c[0]), {}).get("position", (c[4], c[3]))
        final[round(lat, 4), round(lng, 4)] += 1
    features = []
    for (url, title, display_name, lat, lng, cc, family, category, scene_type,
         width, height, last_verified, tier, source_kind, geo_conf) in candidates:
        fix = corrections.get(normalised_url_key(url), {})
        if "position" in fix:
            lng, lat = fix["position"]
            quality = coordinates_quality(None, final[round(lat, 4), round(lng, 4)])
        else:
            quality = coordinates_quality(geo_conf, max(shared[round(lat, 4), round(lng, 4)],
                                                        final[round(lat, 4), round(lng, 4)]))
        quality = fix.get("coordinates_quality", quality)
        if "scene_type" in fix:
            scene_type = category = fix["scene_type"]
        if "name" in fix:
            title, display_name = fix["name"], None
        scene = (scene_type or category or "").strip().lower() or "traffic"
        environment = ENVIRONMENT_MAP.get(scene) or ENVIRONMENT_MAP.get(
            (category or "").strip().lower(), "urban")
        name = " ".join((title or "").split()) or " ".join((display_name or "").split()) or family
        if family == "hessen_mobil":
            name = name.replace("Germany - NRW - ", "Germany - Hessen - ")
        country = (cc or "").strip().upper() or "XX"
        label = " ".join((display_name or "").split())
        if country == "US":
            label = us_label(name)
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [round(lng, 6), round(lat, 6)]},
            "properties": {
                "name": name,
                "url": url,
                "display_name": label or name,
                "country_code": country,
                "environment": environment,
                "source_family": family,
                "quality_tier": (tier or "standard").strip().lower(),
                "scene_type": scene,
                "url_type": url_type(url, source_kind),
                "resolution": f"{int(width)}x{int(height)}" if width and height else None,
                "coordinates_quality": quality,
                "status": "active",
                "last_verified": last_verified,
                "source_url_requires": None,
                "attribution": fix.get("attribution", PUBLISHED_FAMILIES[family][0]),
            },
        })

    features.sort(key=lambda f: (f["properties"]["country_code"],
                                 f["properties"]["source_family"],
                                 f["properties"]["name"], f["properties"]["url"]))
    unused = len(corrections) - len(used)
    if unused:
        print(f"warning: {unused} corrections matched no row", file=sys.stderr)
    return {"type": "FeatureCollection", "features": features}, len(rows), excluded


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--db", required=True, help="Path to a local SQLite file (opened read-only)")
    parser.add_argument("--out", required=True, help="Output GeoJSON path, or - for stdout")
    args = parser.parse_args()

    now = datetime.now(timezone.utc).timestamp()
    try:
        data, total, excluded = build(args.db, now)
    except sqlite3.Error as err:
        sys.exit(f"cannot read {args.db}: {err}; {args.out} not written")
    if not data["features"]:
        sys.exit(f"no stream passed the policy ({total} rows read); {args.out} not written")

    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if args.out == "-":
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
        sys.stdout.write(text)
    else:
        out = Path(args.out).resolve()  # follow a symlink instead of replacing it
        tmp = out.with_name(out.name + ".tmp")
        try:
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            tmp.replace(out)
        finally:
            if tmp.exists():
                tmp.unlink()

    print(f"rows selected: {total}", file=sys.stderr)
    print(f"features written: {len(data['features'])}", file=sys.stderr)
    for reason, count in sorted(excluded.items(), key=lambda kv: -kv[1]):
        print(f"excluded {reason}: {count}", file=sys.stderr)


if __name__ == "__main__":
    main()
