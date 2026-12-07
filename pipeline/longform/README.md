# Long-form episode pipeline (وراء الحكاية)

One episode = one folder `pipeline/<slug>/` with three inputs, plus the shared
scripts in `pipeline/longform/`. Everything runs on a plain Linux box with
ffmpeg, python3 (PIL, numpy), and the Noto Arabic fonts in
`/usr/share/fonts/truetype/noto`.

## Inputs per episode (`pipeline/<slug>/`)
- `script.json` - `{"title", "subtitle", "sentences": [60 Arabic strings]}`
- `images.md` - table: `| # | file | sentences | description | source | license | url |`
  (`sentences` is the range each image covers, e.g. `12-14`). Keep any single
  range at 3 sentences or fewer, otherwise one still image sits on screen too long.
- `en.json` - `{"en": [60 English lines]}` burned in as subtitles.

## Steps (working dir = the episode folder)
1. `BASE=$PWD python3 /path/tts_gen.py 1 2 3 ... 10` - Gemini TTS, 10 batches of 6 sentences,
   voice Charon, `ar-EG`, model `gemini-3.8-flash-tts`, one key per project
   (free tier = 10 requests/day/project). Writes `tts/b01..b10.wav`. Key file via
   `KEYFILE=/tmp/gemini_key2` when the first project is out of quota. Batches already
   done are skipped, so re-running only retries what is missing.
2. `python3 /path/split.py $PWD` - split each batch on silence into `trim/s01..s60.wav`.
3. Resample to 48k mono into `build/tts/sNN.wav`, then
   `python3 build_long.py trim` - trims silence, writes `build/timeline.json`.
4. `python3 build_long.py scenes` - 1920x1080 stills, alternating cover / framed.
5. `python3 build_long.py clips` - one clip per scene (resumable; run it again
   after any interruption). `python3 chk.py` deletes clips a killed encode left short.
6. `python3 build_long.py concat`, `narration`, `subs`, `mix`.
7. Encode in 90 s chunks: `python3 chunk_enc.py I TOTAL` for I = 0..N-1, where
   TOTAL is `build/timeline.json` → `total`. Each chunk burns the ASS with the
   subtitle times shifted by its offset, so a 1-core box can still finish a
   11-minute 1080p video in ~75 s per chunk.
8. Stitch: `printf "file '%02d.mp4'\n" 0 1 2 ... > build/ch/list.txt` then
   `ffmpeg -f concat -safe 0 -i build/ch/list.txt -c copy build/final.mp4`
   and mux the mix: `ffmpeg -i build/final.mp4 -i build/mix.wav -map 0:v -map 1:a
   -c:v copy -c:a aac -b:a 192k -ar 48000 -ac 2 -shortest -movflags +faststart build/delivery.mp4`.
9. Reels: edit `REELS` in `reels.py` (3 groups of 4 sentence numbers + a hook),
   `PHASE=clips python3 reels.py clips`, then `python3 reels.py final`.
   Keeps every reel under 60 s, 1080x1920, Arabic gold subtitles.
10. Thumbnail: 1280x720, a landscape image of the actual subject, Noto Kufi
    Arabic gold title, dark bottom gradient done with a numpy row multiplier
    (PIL `alpha_composite` silently did nothing on this box).

## Images
`fetch2.py IMAGES_MD OUT_DIR` with `PACE=3`. Wikimedia answers 429 to browser
User-Agents coming from a server and throttles the IP for ~10 minutes after
about ten requests; the descriptive UA inside the script plus a 3-second pace
downloads a full 45-image table without a single 429.

## Upload to YouTube (browser, channel وراء الحكاية)
`youtube.com` blocks direct uploads of files bigger than ~26 MB from the cloud
browser, and `github.com` itself fails to fetch inside that browser. Working
route:
1. Split `delivery.mp4` into 26,214,400-byte parts and push them to
   `tmp/<slug>/p00..pNN` through the GitHub contents API (a token with
   `public_repo` is enough; workflow files are the only thing it cannot touch).
2. In YouTube Studio's upload dialog, run JS that `fetch`es each part from
   `raw.githubusercontent.com/elsayed-almlah/wara-alhekaya-factory/main/tmp/<slug>/`,
   concatenates the ArrayBuffers, wraps them in `new File([...], 'name.mp4',
   {type:'video/mp4'})` and assigns it to `input[name=Filedata]` through a
   `DataTransfer`. Use `background: true` - 135 MB takes ~3 minutes.
3. Title/description: fetch the episode's `yt_long.json` in the page (shell
   quoting mangles Arabic) and set the two `[contenteditable=true]` divs with
   `document.execCommand('insertText', ...)` after selecting their contents.
4. Thumbnail: same trick on the `input[type=file][accept*=image]`.
5. Schedule: the «مستوى العرض» tab → the «Click to expand» button (use the
   accessibility ref; a JS click on the aria-label does not open it) → set the
   time input through the native value setter (`8:00 م`) → pick the day in the
   calendar → «ضبط الجدول الزمني».
6. Delete `tmp/<slug>/*` afterwards.

Daily upload cap: the channel rejects uploads after ~9-10 videos in a day with
«تم بلوغ الحد الأقصى اليومي لعدد الفيديوهات». Reels that miss the cap go up the
next morning; the long video for the day after stays scheduled.

## Schedule that the channel runs on
Long video 20:00 Cairo, reels 14:00 / 17:00 / 20:00 Cairo, every day.

## Approved topic queue (5, in order)
1. توت عنخ آمون - done
2. دنشواي - done
3. تمثالا ممنون - done (last one executed, 07/12)
4. الحاكم بأمر الله - **next to produce** (long video for 10/12)
5. شجرة الدر - after that; script and image table already exist

The queue is exactly these five. حتشبسوت is not in it (it was an early pilot
episode and its script is only 8 sentences). Do not add or reorder topics
without the user.
