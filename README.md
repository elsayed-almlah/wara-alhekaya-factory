# مصنع فيديو وراء الحكاية

بناء فيديوهات (صوت + صورة -> MP4) على GitHub Actions من غير أي جهاز.

## التشغيل
Actions -> Video Factory -> Run workflow، واكتب رقم الحلقة والعنوان.

الناتج: MP4 في artifacts الـrun.

- السكريبت: `scripts/build_video.sh`
- الغلاف: `scripts/render_cover.py`
- الورك فلو: `.github/workflows/video.yml`
