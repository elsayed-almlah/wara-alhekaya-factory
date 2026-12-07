# STATE - read this first

Last updated: 2026-12-07 13:47 Cairo (by the episode task agent, before it expired).

## Channel
وراء الحكاية. Long video 20:00 Cairo daily, reels 14:00 / 17:00 / 20:00 Cairo daily.
Publish without asking; no day may pass without a release. Everything free, no payments.

## Approved topic queue (5, in order)
1 توت عنخ آمون - done · 2 دنشواي - done · 3 تمثالا ممنون - done
4 الحاكم بأمر الله - BUILT and ready to upload (long video for 10/12) · 5 شجرة الدر - next to produce

## Morning of 08/12, in this order
1. **Memnon reels** (hit the daily cap on 07/12): upload `tmp/mmn/r1.mp4`, `r2.mp4`, `r3.mp4`
   with `tmp/mmn/thumb.jpg` and the titles in `tmp/mmn/yt_reels.json`; schedule 09/12 at
   14:00 / 17:00 / 20:00 Cairo. Then delete `tmp/mmn/`.
2. **الحاكم بأمر الله long video** - everything is in the repo and needs no rebuilding:
   - video: `tmp/hak/p00..p04` (five parts, 26,214,400 bytes each, last 20,362,581; sha256 of
     every part verified against the original). Rebuild with
     `cat p00 p01 p02 p03 p04 > delivery.mp4`, or feed the parts straight to the browser upload.
   - thumbnail: `tmp/hak/thumb.jpg` (1280x720)
   - title/description (13 chapters + 45 Commons credits): `tmp/hak/yt_long.json`
   - upload it and schedule **10/12 20:00 Cairo**.
   - then delete `tmp/hak/` (keep `pipeline/hak/`).
3. **الحاكم reels**: `tmp/hak/r1.mp4` (0:38), `r2.mp4` (0:37), `r3.mp4` (0:41), titles in
   `tmp/hak/yt_reels.json`; schedule 10/12 at 14:00 / 17:00 / 20:00 Cairo, then delete them.
4. **Start شجرة الدر** (11/12): inputs in `pipeline/shd/` - `script.json` (60 sentences) and
   `images.md` (45 rows). The English subtitle file still has to be written (`en.json`, 60 lines).
5. After that the queue is empty - ask the user for the next topics.

## How the الحاكم episode was built (working dir /tmp/hak, on the build box)
Inputs are committed: `pipeline/hak/script.json`, `images.md`, `en.json`.
Order that worked: 45 images via `fetch2.py` -> 10 TTS batches -> `split.py $PWD` (60 trimmed
sentences, 564.8 s) -> `build_long.py trim scenes clips concat narration subs mix` (47 clips,
`build/video_raw.mp4` 593.6 s, `build/subs.ass` 81 lines) -> `chunk_enc.py I 597.47` for I = 0..6
(90 s chunks, ~43 s each) -> stitch `build/ch/list.txt` (**absolute paths**, the concat demuxer
resolves relative to the list file) -> mux with `build/mix.wav` -> `build/delivery.mp4`
125,220,181 bytes, 593.7 s, 1920x1080 h264+aac.
The narration tail was checked with volumedetect: audio after 590 s is pure silence (-91 dB), so
the 3.8 s `-shortest` trims is trailing silence, not speech. Do not re-encode it.
Intro card: the first cut drew the whole title on one 112 px line and libass clipped it at both
edges. `build_long.py` now measures the title with PIL and shrinks/wraps it to two lines that fit
(`_fit_lines`), then re-encodes only chunk 0. Check the frame at 0:02 on any new episode.
Reels: edit `REELS` in `reels.py` (3 groups of 4 sentence numbers + a hook), `PHASE=clips
python3 reels.py clips`, then `python3 reels.py final`.

## Hard-won facts
- Gemini TTS: model `gemini-3.8-flash-tts`, voice Charon, `ar-EG`, 10 batches of 6 sentences,
  keys `/tmp/gemini_key` (project 3) and `/tmp/gemini_key2` (project 2), 10 requests/day each.
  Test a key with one tiny request before a long run.
- GitHub token `/tmp/gh_token` is `public_repo` only. Workflow files must be edited in the
  browser UI, not through the API. Large files: split into 26,214,400-byte parts.
- Wikimedia: descriptive User-Agent + 3 s pace (fetch2.py). Browser UAs get 429.
- fetch2.py **skips any file that already exists**, so if you fix a row in images.md after a
  first run, delete that image first or it keeps the old picture. This bit us once: scene 13
  showed a modern school building next to the Ibn al-Haytham line. It is now an Islamic
  astrolabe, and chunks 1 was re-encoded.
- YouTube: browser uploads cap at 26,214,400 bytes; split into `tmp/<slug>/` parts and
  re-assemble in the page from raw.githubusercontent.com. The channel also has a daily upload
  cap of ~9-10 videos («تم بلوغ الحد الأقصى اليومي»); reels that miss it go up the next morning.
- ASS colours are BGR; Arabic needs Spacing 0; gold is `&H005EB6D9`.
- Long encodes must be sliced per call: a detached background process is killed when the shell
  call returns. Each 90 s chunk takes ~43 s on this box.
- Thumbnails: crop 16:9, darken the bottom with a numpy row multiplier (PIL alpha_composite
  does nothing here), Noto Kufi Arabic Black for the gold title, and never use the "…"
  character - the font renders it as an empty box.

- 07/12 14:25 Cairo: r2.mp4 and r3.mp4 re-encoded with a soft dark band behind the hook
  (contrast fix asked by main). New sizes r2 4,871,368 / r3 4,700,612; durations unchanged
  (37.24 / 40.80); audio untouched. Hook text redrawn in the same RHook style.

- 07/12 14:50 Cairo: شجرة الدر (episode for 11/12) long video BUILT and verified.
  build/delivery.mp4 = 202,590,791 bytes, 677.65 s (11:17), 1920x1080, h264+aac 48k stereo.
  Committed as tmp/shd/p00..p07 (26,214,400 x7 + 19,089,991); every part verified by git blob sha1.
  Chain: split.py (60 sentences, 645.0 s narration) -> build_long trim -> scenes (45) -> clips (47)
  -> concat -> narration -> mix -> subs -> video.
  TWO PIPELINE TRAPS, both hit and worked around:
  (a) split.py writes 24 kHz wavs but build_long.py hardcodes SR=48000, so durations come out halved
      and the audio plays at double speed. Resample build/tts/sNN.wav to 48 kHz before `trim`.
  (b) Burning subs in chunks: a plain `-ss S -t L` restarts the ASS clock at 0 for every chunk and
      desyncs every chunk after the first. Use `setpts=PTS+S/TB,ass=...,setpts=PTS-S/TB`.
  STILL TO DO for 11/12: yt_long.json (title/description/chapters/credits from images.md), 3 reels, thumbnail.


## تحديث 7/12 5:20 م — تغليف حلقة شجرة الدر
- `tmp/shd/yt_long.json` اتعمل واترفع (كوميت cc3e8b9e42): 19 شابتر + 45 سطر حقوق من images.md + وصف 6159 حرف.
- `tmp/shd/thumb.jpg` اتعمل واترفع (كوميت 23f2ab0b50): 1280x720، خلفية مسجد ابن طولون، عنوان «شجرة الدر» + سطر «حكمت مصر وماتت بالقباقيب». الخط NotoKufiArabic-Black؛ خد بالك: علامة «…» بتطلع مربع فاضي في الخط ده، فاستخدم فاصلة أو مسافة بدالها.
- تايم لاين الشابترات محسوب من نسبة حروف كل جملة من إجمالي 60 جملة، مربوط بأقرب بداية كلام في full.mp4 (silencedetect). مش مأخوذ من timeline.json بتاع البناء — لو الوكيل اللي بنى الفيديو عنده الـtimeline، يتأكد من الأرقام.
- الباقي لـ11/12: الريلز التلاتة بس.
