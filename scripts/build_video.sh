#!/usr/bin/env bash
# بناء فيديو واحد: صوت edge-tts + صورة غلاف + ffmpeg -> MP4
set -euo pipefail
mkdir -p work out

EPISODE="${EPISODE:-test-001}"
EPISODE=$(printf "%s" "$EPISODE" | tr -c "A-Za-z0-9._-" "-")
TITLE="${TITLE:-اختبار مصنع الفيديو}"
VOICE="${VOICE:-ar-EG-SalmaNeural}"
TEXT="${TEXT:-مرحبا، ده اختبار مصنع الفيديو على جيت هب أكشنز. الحلقة ${EPISODE}. لو الصوت ده مسموع يبقى المصنع شغال.}"

echo "== episode: $EPISODE"
echo "== voice:   $VOICE"

echo "== 1) تحويل النص لصوت"
edge-tts --voice "$VOICE" --text "$TEXT" --write-media work/voice.mp3

DUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 work/voice.mp3)
echo "== audio duration: $DUR s"

echo "== 2) رسم الغلاف"
TITLE="$TITLE" EPISODE="$EPISODE" python3 scripts/render_cover.py work/cover.png

echo "== 3) تركيب الفيديو"
ffmpeg -y -hide_banner -loglevel error \
  -loop 1 -i work/cover.png -i work/voice.mp3 \
  -c:v libx264 -preset veryfast -tune stillimage -pix_fmt yuv420p -r 30 \
  -c:a aac -b:a 128k -shortest -movflags +faststart \
  "out/${EPISODE}.mp4"

echo "== 4) نتيجة"
ls -lh out
ffprobe -v error -show_entries stream=codec_type,codec_name,width,height \
  -show_entries format=duration,size,format_name \
  -of default=noprint_wrappers=1 "out/${EPISODE}.mp4"
