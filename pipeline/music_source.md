# الموسيقى
- المصدر: مولّدة بالكود في music.py (numpy فقط). مفيش ملف ولا لينك ولا رخصة.
- بتتولّد بطول الفيديو الحقيقي: python3 music.py <seconds> -> build/music.wav (48k stereo).
- المستوى: volume=0.16 على المزيكا، وبتنزل تحت الصوت بـ sidechaincompress
  (threshold=0.035 ratio=5 attack=15 release=380)، وبعدها loudnorm I=-16 TP=-1.5 LRA=11.
- النتيجة المقاسة: -16.4 LUFS.
