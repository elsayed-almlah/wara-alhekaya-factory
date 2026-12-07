# STATE - read this first

Last updated: 2026-12-07 11:15 Cairo (by the episode task agent, before it expired).

## Channel
وراء الحكاية. Long video 20:00 Cairo daily, reels 14:00 / 17:00 / 20:00 Cairo daily.
Publish without asking; no day may pass without a release. Everything free, no payments.

## Approved topic queue (5, in order)
1 توت عنخ آمون - done · 2 دنشواي - done · 3 تمثالا ممنون - done
4 الحاكم بأمر الله - in progress (long video for 10/12) · 5 شجرة الدر - next

## URGENT first action on 08/12 morning
Upload the three memnon reels that hit the daily cap on 07/12. They are already in
this repo at `tmp/mmn/`: `r1.mp4` (0:47), `r2.mp4` (0:47), `r3.mp4` (0:38), plus
`thumb.jpg` and `yt_reels.json`. Schedule them 09/12 at 14:00 / 17:00 / 20:00 Cairo.
Do not delete `tmp/mmn/` until they are uploaded.

## الحاكم بأمر الله episode - build state
Working dir `/tmp/hak` (on the build box, not in the repo). Inputs are committed here:
`pipeline/hak/script.json` (60 sentences), `images.md` (45 images), `en.json` (60 EN lines).
Done: 45 images downloaded to `img/`, 10 TTS batches, `split.py` -> 60 trimmed sentences
(597.5 s), `build_long.py trim scenes clips concat narration subs mix` - 47 clips,
`build/video_raw.mp4` 593.6 s, `build/subs.ass` (81 lines), `build/mix.wav`.
Remaining (from `/tmp/hak`):
1. `python3 chunk_enc.py I TOTAL` for I = 0..N-1, TOTAL = `total` in `build/timeline.json`
   (597.47) - roughly 8 chunks, ~75 s each.
2. stitch the chunks with `build/ch/list.txt` and mux `build/mix.wav` -> `build/delivery.mp4`
   (exact ffmpeg lines are in `pipeline/longform/README.md` step 8).
3. thumbnail 1280x720 from a landscape image of the actual subject (al-Hakim mosque),
   gold Noto Kufi Arabic title.
4. `yt_long.json` / `yt_reels.json` (title, description with chapters + Commons credits,
   tags). Take the credits from the `source` and `license` columns of `pipeline/hak/images.md`;
   add the artist with one Commons API call per file if it is missing.
5. Upload + schedule the long video for 10/12 20:00 Cairo, reels 14:00 / 17:00 / 20:00.

## Hard-won facts
- Gemini TTS: model `gemini-3.8-flash-tts`, voice Charon, `ar-EG`, 10 batches of 6
  sentences, keys `/tmp/gemini_key` (project 3) and `/tmp/gemini_key2` (project 2),
  10 requests/day each. Test a key with one tiny request before a long run.
- GitHub token `/tmp/gh_token` is `public_repo` only. Workflow files must be edited in
  the browser UI, not through the API.
- Wikimedia: descriptive User-Agent + 3 s pace (fetch2.py). Browser UAs get 429.
- YouTube: browser uploads cap at 26,214,400 bytes; split into `tmp/<slug>/` parts and
  re-assemble in the page from raw.githubusercontent.com. The channel also has a daily
  upload cap of ~9-10 videos.
- ASS colours are BGR; Arabic needs Spacing 0; gold is `&H005EB6D9`.
- Long encodes must be sliced per call: a detached background process is killed when the
  shell call returns.
