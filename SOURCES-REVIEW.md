# Source licence review (v4.0.0, 2026-11-03; corrected 2026-12-22 and 2026-12-25)

Which camera sources this dataset publishes, and why. The question for each
source: may its public stream URL, camera name and coordinates be listed in a
public GeoJSON file? This is a good-faith review of each operator's published
terms. It is not legal advice.

**Rule:** a source is published only if it is on the list below. `scripts/export_from_sqlite.py` enforces this with an
allowlist, so a source that is not on the list is never exported. Being listed doesn't
always mean that we could read the operator's terms: see the verdicts.

Verdicts:
- **Cleared:** an explicit open licence or public-domain statement.
- **Provisional:** a public-sector operator that publishes the feed for the
  public, where we found no reuse terms. That is not permission. If an operator
  objects, we remove it.
- **Provisional, not read:** the same, but we could not read the operator's own
  camera page, so terms may exist. `sources.json` gives the result and the date
  for every source (`terms_result`, `terms_checked`).
- **Excluded:** the terms forbid listing or redistribution, the content is
  commercial or re-hosted, or we could not clear it.

Counts are rows in the production pool on 2026-11-03.

**Correction, 2026-12-22:** v4.0.0 published `goakamai_hdot` (247 streams) and `cctv-salatiga`
(36 streams) with the note "no terms found". Both operators do publish terms, and both ask for
written permission. The two sources are now excluded and their rows removed.

## Published

| Family | Operator | Verdict | Licence / basis | Attribution | Terms read |
|---|---|---|---|---|---|
| `caltrans` (incl. district and OpenTrafficCamMap rows) | Caltrans | Cleared | Caltrans Conditions of Use: site information is public domain "in general", "unless otherwise indicated". The camera page also prohibits "usage that risks degrading the availability of the CCTV streaming service", and says that the files "are available for integration into your application" | Caltrans | https://dot.ca.gov/conditions-of-use, https://cwwp2.dot.ca.gov/closed-circuit-television-cameras.html |
| `iowa_dot` | Iowa DOT | Cleared | Open cameras dataset, CC BY 4.0, which includes the video URLs. The Iowa DOT website has separate, restrictive terms, and says that many GIS datasets are under Creative Commons | Iowa Department of Transportation, with the licence link | https://catalog.data.gov/dataset/cameras, https://iowadot.gov/policies-statements/terms-use, https://data.iowadot.gov/datasets/c4063f200a7b4da5826e2ac86c677cf5_0/about |
| `mdsha` | MDOT SHA (CHART) | Cleared | MD iMAP: free redistribution if the metadata entry is kept; derived data must credit the State. This covers locations and links. CHART's camera page says the live cameras are "for viewing current traffic conditions only", so it is no permission to record or rebroadcast | State of Maryland | https://catalog.data.gov/dataset/md-imap-maryland-traffic-cameras-traffic-cameras, https://chart.maryland.gov/TrafficCameras/GetTrafficCameras |
| `vegvesen_video` | Statens vegvesen | Cleared | NLOD (Norwegian Licence for Open Government Data), for the DATEX service that publishes the cameras. It needs registration, and its pages describe images, not video | The licence's default wording, with links to the licence and the dataset | https://www.vegvesen.no/en/fag/technology/open-data/a-selection-of-open-data/what-is-datex/, https://dataut.vegvesen.no/en/dataset/webkamera |
| `tdx_city_cctv` | Keelung City Government | Cleared (48 of 63) | Open Government Data License v1.0 (Taiwan), for the city's "CCTV static information" dataset. 48 of the 63 streams are in it and carry the licence's credit; the other 15 are provisional and say "licence not confirmed" | As the licence's Exhibit asks | https://data.gov.tw/en/datasets/59458 |
| `vdot` | Virginia DOT | Provisional, unclear | No terms on the 511 site; a [2001 VDOT policy](https://ops.fhwa.dot.gov/travelinfo/resources/datashare/app2vdot.htm) asks for VDOT credit. A US highways report says users of VDOT's video feeds "must first sign one of three different license agreements" and show the VDOT logo; a 2026 partner page also mentions user agreements and bars VDOT users from recording. We don't know whether these reach these public URLs, and could not open VDOT's own [terms of use](https://www.vdotdatasharing.org/TVDDocs/Terms_of_Use.html), which that report's appendix links | VDOT | https://511.vdot.virginia.gov/, https://ops.fhwa.dot.gov/publications/fhwahop19037/ch11.htm, https://rm3p.ritis.org/resources/ |
| `mndot` | MnDOT | Provisional | No camera-video terms found. The 511 data feeds have terms, which don't mention cameras. The website disclaimer allows links but not framing or implied endorsement | MnDOT | https://511mn.org, http://www.dot.state.mn.us/metro/developer.html |
| `seattle_sdot` | Seattle DOT | Provisional | City open-data camera layer, accuracy disclaimer only | City of Seattle DOT | https://data-seattlecitygis.opendata.arcgis.com/datasets/SeattleCityGIS::traffic-cameras |
| `ladotd_511` | Louisiana DOTD | Provisional | 511LA disclaimer covers only accuracy. Its camera API, which returns these URLs, needs a developer key and states no limits on use | Louisiana DOTD (511LA) | https://511la.org/about/disclaimer |
| `deldot` | DelDOT | Provisional | Policy page covers privacy only; no reuse terms found | DelDOT | https://deldot.gov/About/policy/index.shtml?dc=privacypolicy |
| `trafficvision` | Thailand Department of Highways | Provisional, not read | We could not read the camera site's terms | Department of Highways, Thailand | none |
| `hessen_mobil` (was mislabelled `autobahn_nrw`) | Hessen Mobil | Provisional, not read | We could not read the camera site's terms | Hessen Mobil | none |
| `cctv-jogjakota`, `atcs-palembang`, `atcs-pekanbaru`, `atcs-cianjur`, `cctv-magelang`, `atcs-bandung`, `cctv-kebumen`, `cctv-cirebon`, `atcs-tasikmalaya` | Transport offices (Dinas Perhubungan) of these nine Indonesian cities | Provisional | The front page of the city's camera portal shows no terms. Bandung, Cianjur, Kebumen and Tasikmalaya show a copyright notice | Dinas Perhubungan of the city | the nine portals |
| `atcs-denpasar`, `cctv-wonosobo`, `cctv-padang` | Transport offices of these three Indonesian cities | Provisional, not read | A search found no terms, but we could not read the camera portal. Denpasar's open-data portal lists its camera locations as public domain; that doesn't cover the streams | Dinas Perhubungan of the city | none |

Every published family has a fixed list of its own stream hosts in the export script. Rows
outside it are left out: 107 rows in all. That covers `atcs-surakarta` and
`cctv-banjarmasin` (privately hosted, 82 rows), Thai Highways rows relayed through
iticfoundation.org, a private Cianjur host, and bare IP addresses.

California positions were corrected with [OpenTrafficCamMap](https://github.com/AidanWelch/OpenTrafficCamMap)
(MIT, © 2020 AidanWelch), which copies the Caltrans camera list every day. Some Caltrans rows were
first found through that project too. The positions and names of 26 Shreveport cameras, and the names
of 178 Maryland cameras, come from its copy of 3 October 2023.

## Excluded

| Family | Rows | Reason | Terms read |
|---|---:|---|---|
| `opencctv` (incl. `opencctv-eame`) | 3,509 | Its terms forbid scraping and bulk download, and say the feeds stay the operators' property. Rows collected through it are not republished. The government feeds behind it (Korean city ITS, Indonesian, Brazilian, Thai) could come back once they are sourced from each agency directly. | https://opencctv.org/terms |
| `nysdot_511` (incl. `nysdot`, `nysdot_probe`) | 1,492 | 511NY releases its feeds only to developers who accept the NYSDOT Developers Access Agreement. We could not read that agreement, so this source is on hold until it is reviewed. | https://511ny.org/developers/resources |
| `goakamai_hdot` | 247 | The GoAkamai disclaimer: "You may not publish, display, distribute or commercially exploit any of its content without the express written permission of the Hawaii State Department of Transportation and the City and County of Honolulu Department of Transportation Services." It doesn't mention links to streams; we leave the source out rather than rely on that. Listed in v4.0.0 by mistake. | https://www.goakamai.org/disclaimer/ |
| `cctv-salatiga` | 36 | The city's CCTV portal: "Dilarang merekam, menyimpan, menyebarluaskan, atau memanfaatkan tayangan CCTV untuk kepentingan pribadi maupun komersial tanpa izin tertulis dari Pengelola CCTV" (no recording, storing, distributing or using the footage, for personal or commercial purposes, without written permission). It doesn't mention links to streams; we leave the source out rather than rely on that. Listed in v4.0.0 by mistake. | https://cctv.salatiga.go.id/ |
| `aldot` | 552 | The streams are now encrypted with FairPlay `SAMPLE-AES` DRM (checked 2026-11-03 from two networks). They cannot be played without a licence server, and DRM is an access control we should not route around. | n/a |
| `manual` | 247 | Collected through opencctv; mixed private hosts, including livecameras.gr, which forbids retransmitting its streams. | https://opencctv.org/terms |
| `itic` | 98 | A private non-profit that marks its material "all rights reserved" and states no open licence. | https://www.iticfoundation.org/open-data-sharing |
| `balticlivecam` | 56 | Copyright notice, no open licence, and its URLs carry access tokens. | https://www.balticlivecam.com |
| `worldviewstream` | 25 | Re-hosts other owners' streams and forbids redistribution for commercial purposes. | https://worldviewstream.com/terms-and-conditions |
| `novascotia_webcams` | 15 | Commercial operator that sells licences; non-commercial terms with strict credit rules. | https://www-origin.novascotiawebcams.com/copyright |
| `resortcams` | 11 | No use without AppNet's written consent. | https://www.resortcams.com |
| `camguide` | 10 | A private directory of commercial and private streams. | https://www.camguide.net/terms/ |
| `coastalwatch-au`, `maritime-nsw` | 14 | Coastalwatch/Surfline subscription cam network. | https://www.coastalwatch.com/terms |
| `ipcamlive` | 8 | Hosting service; we don't know what each camera owner allows. | https://www.ipcamlive.com/termsofservice |
| `paspro`, `bpjt_stale`, `wikaserangpanimbang` | 10 | Private Indonesian toll operators; no terms found. | none found |
| `osm_webcam_pages` | 6 | Small private sites; terms not checked. Two URLs also carry Wowza tokens. | none read |
| `brownrice` | 3 | Commercial host; owners' terms unknown. | https://www.brownrice.com |
| `wetmet-poconos` | 2 | Commercial; the URL carries a per-client `uid` key. | site unreachable |
| `pixels_guyana` | 2 | Private operator; no terms found. | none found |
| `wral` | 1 | Broadcaster; its notices forbid redistribution. | WRAL copyright notice |
| `skyrail` | 1 | Personal use only; robots and data extraction forbidden. | https://skyrail.com.au/terms-of-use/ |

## Retired families (dropped, not marked)

`skylinewebcams`, `skyline-youtube`, `youtube` (and the many `youtube-*` discovery
families) and `webcamera_pl` are gone from the dataset. SkylineWebcams has blocked
server access since June 2026 and its page URLs need expiring tokens. YouTube Live
can no longer be extracted server-side. webcamera.pl was retired for its licence
terms. None of these sources has a row in the validated production pool, so there is
nothing to mark `retired`. See CHANGELOG 4.0.0.

## URL rules (all families)

Even in a cleared family, a URL is dropped if any of these apply:
- it has any query string, fragment or `;` path parameter (no published URL needs one)
- its host is not one of the family's own hosts, or is a private name (`localhost`, `.local`, `.internal`, …)
- its path holds a token, signature or session id: any `=`, a `/token/` or `/bearer/` segment, a JWT, or a
  Wowza per-session `chunklist…_w…` or `media…_w…` name
- its host is known to issue expiring tokens (balticlivecam, SkylineWebcams, YouTube/googlevideo, wetmet)
- it has credentials in the URL, or its host is a bare IP address
