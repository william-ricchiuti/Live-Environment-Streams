# Playing these streams reliably

What the production system behind [twitch.tv/rainsomewherelive](https://www.twitch.tv/rainsomewherelive)
learned from playing these cameras 24/7. The dataset tells you where a camera is; this page
tells you how to keep its picture flowing and how to tell a dead feed from a slow one.
Notes are dated where they describe an operator's behaviour, because operators change.

## HLS (`url_type: hls`)

**Don't use `-re` on a live input.** `-re` means "read at native frame rate" and gives ffmpeg
no catch-up allowance. A live camera already arrives in real time, and the startup cost
(connect, probe, first segment: 4–23 s on some highway cameras) is then carried for the
whole session. Use instead (ffmpeg ≥ 6.1):

```bash
ffmpeg -readrate 1.0 -readrate_initial_burst 30 \
       -reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5 \
       -i "<url>" ...
```

- `-readrate_initial_burst N` is not a startup budget. It lets ffmpeg read up to N seconds
  ahead of real time for the whole session. With 30 the reader is a segment or two ahead
  when the next segment fetch starts. With 5 it is not, and every fetch (2.7–6 s on the Thai
  highway hosts) empties the pipeline. We measured this: 5 starved a live encode within
  minutes; 30 runs for hours.
- Some cameras use long segments (10–27 s targets). Allow at least one full segment before
  you call a feed stalled.
- Test pacing with your real encode chain. A `-c copy` test reports the demuxer's cadence,
  not what an encoder downstream will see.
- ffmpeg's `speed=` is cumulative since start, not current. After one stall every run reads
  ~0.96x. Use a rolling window of `out_time` against wall time instead.

**Live or recording?** An `#EXT-X-ENDLIST` tag in the media playlist means a complete
recording, not a live feed. Every stream in this dataset was live when exported; the check
is cheap if you add your own sources.

## MJPEG (`url_type: mjpeg`)

MJPEG carries no timestamps. Stamp frames on arrival and don't pace the input:

```bash
ffmpeg -use_wallclock_as_timestamps 1 -fflags +genpts+discardcorrupt \
       -reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5 \
       -thread_queue_size 512 -i "<url>" ...
```

Operators serve two flavours: raw `mjpeg` and `multipart/x-mixed-replace` (`mpjpeg`). If
`-f mpjpeg` fails on a camera, drop the `-f` and let ffmpeg probe the format.

## Telling a dead feed from a slow one

- **The picture can stop while the connection stays open.** HTTP keeps answering, segments
  may keep arriving, but the frame stops changing. Watch frame progress (or a frame hash),
  not the socket. Production gives a new source 60 s to start, then drops it when its frame
  count has not moved for 45 s.
- **Freezes are normal at a low rate.** Across the pool, a few cameras freeze each day.
  Count freezes per camera before you blame a source.
- **Regional reachability.** Indonesian and Thai hosts are often slow or time out from North
  America and Europe while playing fine from elsewhere. A timeout from your location is not
  proof the camera is dead.

## Known operator behaviour

| Source | Behaviour | Since |
|---|---|---|
| `seattle_sdot` | Video edge answers HTTP 403 to every viewer after ~190 s (reproduced from two networks). Plan visits under ~3 min; it is the operator's limit, not a broken camera. | 2026-11 |
| `hessen_mobil` | The operator's website had a TLS error when we reviewed its terms; the streams themselves play. | 2026-11 |
| ALDOT (not listed) | Streams are FairPlay `SAMPLE-AES` encrypted; unplayable without a licence server. Dropped in 4.0.0. | 2026-11 |
| SkylineWebcams (not listed) | Blocks server access; page URLs need tokens that expire within hours. | 2026-06 |
| YouTube (not listed) | Server-side extraction is blocked by attestation (PO token / IP reputation), not by cookies. Logging in again does not fix it. | 2026-09 |
| Wowza per-session URLs | A `chunklist_w<digits>.m3u8` URL belongs to one viewer session and expires. Use the `playlist.m3u8` that issues it. The export drops per-session chunklists. | — |

## Picture quality

- **Night.** Many road cameras show a picture nobody can read at night: near-black frames,
  dark panoramas, headlight glare. Production keeps a list of such cameras and only airs them
  as a last resort when the sun is down. If your use needs a readable picture, check the sun
  elevation at the camera's coordinates before you rely on it.
- **Daylight at local night** means the feed is not live (a loop, a recording, or wrong
  coordinates). Compare picture brightness with the sun elevation at the camera.
- `resolution` is the probed size of the stream. It says nothing about focus, dirt on the
  lens or glare; sample a frame if picture quality matters.

## Being a good client

- California: Caltrans prohibits use "that risks degrading the availability of the CCTV streaming
  service". Don't pull many of its cameras at once.
- Keep one connection per camera. Don't reconnect in a loop to extend a session an operator
  limits (see Seattle above).
- Send a plain, honest User-Agent.
- Keep each feature's `attribution` when you show the picture.
