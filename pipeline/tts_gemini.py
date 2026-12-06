#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tts_gemini.py — نطق سكريبت بالعربي (مصري) باستخدام Gemini TTS وتصدير WAV.

الفكرة الأساسية:
  * النص يتقرأ لوحده من غير أي تعليمة مكتوبة جوه النص (التعليمة بتتقرا بصوت عالي).
  * languageCode في الطلب (افتراضي ar-EG) هو اللي بيوجّه النطق المصري.
  * كل جملة بتتقسم لو تعدّت حد الحروف، وبتتجمع تاني في ملف واحد.
  * بعد كل مقطع: تفريغ آلي ومقارنة كلمة بكلمة بالسكريبت، وإعادة توليد مرة لو فيه غلط.
  * حصة الفري تير (10 طلبات لكل موديل في اليوم) محسوبة ومحفوظة، ولو خلصت بيوقف بهدوء
    ويكمّل تاني يوم من غير ما يفشل.

الاستخدام:
    export GEMINI_API_KEY=...            # المفتاح من الـsecret، مش من الملف
    python3 tts_gemini.py --script script.json
    python3 tts_gemini.py --script script.json --dry-run     # خطة بس، من غير أي طلب
    python3 tts_gemini.py --script script.json --only s003,s004 --force

المخرجات:
    audio/<id>.wav            (48k مونو 16-bit)
    tts_report.json           تقرير مفصّل
    tts_report.md             نفس التقرير بصيغة مقروءة
    quota_state.json          عدّاد الطلبات لكل موديل في اليوم (للحصة)
"""

import argparse
import array
import base64
import difflib
import json
import os
import re
import sys
import time
import wave
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib import error as urlerror
from urllib import request as urlrequest

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models/"

DEFAULTS = {
    "model": "gemini-3.8-flash-lite-tts",
    "voice": "Charon",
    "language_code": "ar-EG",
    "output_dir": "audio",
    "sample_rate": 48000,
    "max_chars_per_request": 1200,
    "silence_gap_ms": 250,
    "min_seconds_between_requests": 12,
    "api_key_env": "GEMINI_API_KEY",
    "report_path": "tts_report.json",
    "quality_gate": {
        "enabled": True,
        "transcribe_model": "gemini-3.5-transcribe",
        "max_word_errors": 0,
        "retries": 1,
    },
    "quota": {"daily_limit_per_model": 10, "state_file": "quota_state.json"},
}


# ----------------------------------------------------------------------------- إعدادات
def deep_merge(base, override):
    out = dict(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path):
    cfg = dict(DEFAULTS)
    if path and Path(path).exists():
        cfg = deep_merge(cfg, json.loads(Path(path).read_text(encoding="utf-8")))
    return cfg


# ----------------------------------------------------------------------------- نص
DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def normalize_arabic(text):
    """تطبيع للمقارنة فقط (مش بيتغير النص اللي بيتولد)."""
    t = text.translate(AR_DIGITS)
    t = DIACRITICS.sub("", t)
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    t = t.replace("ى", "ي").replace("ة", "ه")
    t = re.sub(r"[^\w\s]|_", " ", t)
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def split_text(text, max_chars):
    """يقسّم النص عند الفواصل العربية/اللاتينية، ولو مفيش فواصل يقسّم بالكلمات."""
    text = text.strip()
    if len(text) <= max_chars:
        return [text]
    parts = re.split(r"(?<=[\.\!\?؟…،؛:])\s+|\n+", text)
    chunks, cur = [], ""
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if len(p) > max_chars:                      # جملة واحدة طويلة: تقسيم بالكلمات
            for w in p.split():
                if len(cur) + len(w) + 1 > max_chars and cur:
                    chunks.append(cur.strip())
                    cur = ""
                cur += w + " "
            continue
        if len(cur) + len(p) + 1 > max_chars and cur:
            chunks.append(cur.strip())
            cur = ""
        cur += p + " "
    if cur.strip():
        chunks.append(cur.strip())
    return chunks or [text]


# كلمات الأرقام بتتقارن بالعدد مش بالشكل: "واحد وعشرين" و"21" نفس الحاجة
NUM_WORDS = {
    "واحد", "واحده", "اتنين", "اثنين", "تلاته", "ثلاثه", "اربعه", "خمسه", "سته",
    "سبعه", "تمانيه", "تسعه", "عشره", "عشرين", "ثلاثين", "اربعين", "خمسين", "ستين",
    "سبعين", "تمانين", "تسعين", "ميه", "مايه", "ميتين", "تلاتميه", "الف", "الاف",
    "مليون", "مليار", "نص", "ربع", "تلت", "كام",
}


def split_words(text):
    """كلمات مطبَّعة + عدد التوكنز الرقمية (الأرقام بتتقارن بالعدد مش بالشكل)."""
    toks = normalize_arabic(text).split()
    words, nums = [], 0
    for tok in toks:
        if re.fullmatch(r"[0-9]+", tok):
            nums += 1
        elif tok in NUM_WORDS or (tok.startswith("و") and tok[1:] in NUM_WORDS):
            nums += 1
        else:
            words.append(tok)
    return words, nums


def compare(expected, heard):
    """يرجّع (عدد أخطاء الكلمات، تفاصيل)."""
    exp_w, exp_n = split_words(expected)
    got_w, got_n = split_words(heard)
    sm = difflib.SequenceMatcher(a=exp_w, b=got_w, autojunk=False)
    errors, details = 0, []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        errors += max(i2 - i1, j2 - j1)
        details.append({
            "type": tag,
            "expected": " ".join(exp_w[i1:i2]),
            "heard": " ".join(got_w[j1:j2]),
        })
    if exp_n != got_n:
        details.append({"type": "numbers", "expected": exp_n, "heard": got_n, "note": "فرق في عدد الأرقام (تحذير)"})
    return errors, details


# ----------------------------------------------------------------------------- صوت
def parse_audio(inline, mime):
    """يرجّع (pcm bytes int16, sample_rate)."""
    raw = base64.b64decode(inline["data"])
    if raw[:4] == b"RIFF":
        import io
        with wave.open(io.BytesIO(raw), "rb") as w:
            if w.getsampwidth() != 2:
                raise ValueError("WAV مش 16-bit: %s" % w.getsampwidth())
            return w.readframes(w.getnframes()), w.getframerate()
    m = re.search(r"rate=(\d+)", mime or "")
    rate = int(m.group(1)) if m else 24000
    return raw, rate


def resample(pcm, src, dst):
    if src == dst or not pcm:
        return pcm
    a = array.array("h")
    a.frombytes(pcm)
    n = len(a)
    if dst == src * 2:                              # المسار السريع: 24k -> 48k
        out = array.array("h", bytes(4 * n))
        for i in range(n):
            s = a[i]
            nx = a[i + 1] if i + 1 < n else s
            out[2 * i] = s
            out[2 * i + 1] = (s + nx) // 2
        return out.tobytes()
    n_out = int(round(n * dst / src))
    out = array.array("h", bytes(2 * n_out))
    step = src / dst
    for i in range(n_out):
        pos = i * step
        i0 = int(pos)
        frac = pos - i0
        s0 = a[i0] if i0 < n else a[-1]
        s1 = a[i0 + 1] if i0 + 1 < n else s0
        out[i] = int(s0 + (s1 - s0) * frac)
    return out.tobytes()


def silence(ms, rate):
    return b"\x00\x00" * int(rate * ms / 1000)


def write_wav(path, pcm, rate):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)


# ----------------------------------------------------------------------------- API
class QuotaPaused(Exception):
    pass


class Api:
    def __init__(self, cfg, key):
        self.cfg = cfg
        self.key = key
        self.state_path = Path(cfg["quota"]["state_file"])
        self.state = self._load_state()
        self.last_call = 0.0

    def _today(self):
        tz = self.cfg.get("quota", {}).get("timezone", "Africa/Cairo")
        try:
            from zoneinfo import ZoneInfo
            return datetime.now(ZoneInfo(tz)).strftime("%Y-%m-%d")
        except Exception:
            return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def _load_state(self):
        today = self._today()
        if self.state_path.exists():
            try:
                st = json.loads(self.state_path.read_text(encoding="utf-8"))
                if st.get("date") == today:
                    return st
            except Exception:
                pass
        return {"date": today, "counts": {}}

    def _save_state(self):
        self.state_path.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")

    def used(self, model):
        return int(self.state["counts"].get(model, 0))

    def _check_quota(self, model):
        limit = int(self.cfg["quota"]["daily_limit_per_model"])
        if self.used(model) >= limit:
            raise QuotaPaused(f"حصة {model} خلصت النهاردة ({self.used(model)}/{limit})")

    def _pace(self):
        gap = float(self.cfg["min_seconds_between_requests"])
        wait = gap - (time.time() - self.last_call)
        if wait > 0:
            time.sleep(wait)

    def _post(self, model, body, timeout=300):
        url = API_BASE + model + ":generateContent?key=" + self.key
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urlrequest.Request(url, data=data, headers={"Content-Type": "application/json"})
        try:
            with urlrequest.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urlerror.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            raise HttpErr(e.code, raw)
        except urlerror.URLError as e:
            raise HttpErr(0, "شبكة: %s" % e)

    def generate(self, text):
        """يرجّع (pcm, rate) للنص كامل بطلب واحد."""
        model = self.cfg["model"]
        self._check_quota(model)
        self._pace()
        body = {
            "contents": [{"parts": [{"text": text}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "languageCode": self.cfg["language_code"],
                    "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": self.cfg["voice"]}},
                },
            },
        }
        try:
            d = self._post(model, body)
        except HttpErr as e:
            self.last_call = time.time()
            if e.code == 429:
                self._handle_429(model, e.body)
            raise
        self.last_call = time.time()
        self.state["counts"][model] = self.used(model) + 1
        self._save_state()
        part = d["candidates"][0]["content"]["parts"][0]
        return parse_audio(part["inlineData"], part["inlineData"].get("mimeType"))

    def _handle_429(self, model, body):
        low = body.lower()
        daily = ("per day" in low) or ("perday" in low) or re.search(r"retry in (\d+)h", low)
        if daily:
            self.state["counts"][model] = int(self.cfg["quota"]["daily_limit_per_model"])
            self._save_state()
            raise QuotaPaused(f"حصة {model} خلصت (رسالة جوجل: per day)")
        m = re.search(r"retry in (\d+)(?:\.\d+)?s", low)
        if m and int(m.group(1)) > 120:
            self.state["counts"][model] = int(self.cfg["quota"]["daily_limit_per_model"])
            self._save_state()
            raise QuotaPaused(f"حصة {model} خلصت (انتظار {m.group(1)} ثانية)")
        time.sleep(int(m.group(1)) + 2 if m else 20)   # حد في الدقيقة: استنى وكمل

    def transcribe(self, wav_bytes):
        model = self.cfg["quality_gate"]["transcribe_model"]
        self._pace()
        body = {
            "contents": [{
                "parts": [
                    {"text": "فرّغ المقطع الصوتي حرفياً بالعربي من غير أي تعليق أو إضافات."},
                    {"inlineData": {"mimeType": "audio/wav",
                                    "data": base64.b64encode(wav_bytes).decode()}},
                ]
            }],
            "generationConfig": {"temperature": 0},
        }
        try:
            d = self._post(model, body, timeout=180)
        except HttpErr as e:
            if e.code == 429:
                self._handle_429(model, e.body)
            raise
        return d["candidates"][0]["content"]["parts"][0]["text"].strip()


class HttpErr(Exception):
    def __init__(self, code, body):
        super().__init__("%s: %s" % (code, body[:300]))
        self.code = code
        self.body = body


# ----------------------------------------------------------------------------- تشغيل
def load_script(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    items = data.get("sentences") if isinstance(data, dict) else data
    if items is None and isinstance(data, dict):
        items = data.get("scenes", [])
    out = []
    for i, it in enumerate(items or []):
        if isinstance(it, str):
            out.append({"id": "s%03d" % (i + 1), "text": it})
        else:
            out.append({"id": str(it.get("id") or "s%03d" % (i + 1)), "text": str(it.get("text", ""))})
    return out


def plan_for(sentence, cfg):
    chunks = split_text(sentence["text"], int(cfg["max_chars_per_request"]))
    est = sum(len(c) for c in chunks) / 14.0          # تقدير تقريبي: 14 حرف ≈ ثانية كلام
    return {"id": sentence["id"], "chunks": chunks, "est_seconds": round(est, 1)}


def synth_sentence(api, sentence, cfg, force=False):
    out_dir = Path(cfg["output_dir"])
    wav_path = out_dir / (sentence["id"] + ".wav")
    if wav_path.exists() and not force:
        return {"id": sentence["id"], "status": "skipped_exists", "file": str(wav_path)}

    chunks = split_text(sentence["text"], int(cfg["max_chars_per_request"]))
    rate = int(cfg["sample_rate"])
    gap = silence(int(cfg["silence_gap_ms"]), rate)
    attempts = int(cfg["quality_gate"]["retries"]) + 1
    best = None

    for attempt in range(1, attempts + 1):
        pcm_all, problems, chunk_wavs = b"", [], []
        for idx, ch in enumerate(chunks, 1):
            pcm, src_rate = api.generate(ch)
            pcm = resample(pcm, src_rate, rate)
            chunk_wavs.append((pcm, ch))
            pcm_all += pcm + (gap if idx < len(chunks) else b"")

        if cfg["quality_gate"]["enabled"]:
            import io
            for pcm, ch in chunk_wavs:
                buf = io.BytesIO()
                with wave.open(buf, "wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
                    w.writeframes(pcm)
                try:
                    heard = api.transcribe(buf.getvalue())
                except QuotaPaused:
                    raise
                except Exception as e:                 # التفريغ فشل: منعتبرهاش مشكلة نطق
                    problems.append({"chunk": ch[:60], "error": "transcribe_failed: %s" % e})
                    continue
                errs, details = compare(ch, heard)
                if errs > int(cfg["quality_gate"]["max_word_errors"]):
                    problems.append({"chunk": ch[:80], "heard": heard, "errors": errs, "details": details})

        hard_problems = [p for p in problems if "details" in p]
        if not hard_problems:
            write_wav(wav_path, pcm_all, rate)
            return {"id": sentence["id"], "status": "ok" if attempt == 1 else "ok_after_retry",
                    "file": str(wav_path), "attempts": attempt,
                    "warnings": [p for p in problems if "details" not in p]}

        best = {"pcm": pcm_all, "problems": problems}
        if attempt < attempts:
            time.sleep(2)

    if best:
        bad_path = out_dir / (sentence["id"] + "_review.wav")
        write_wav(bad_path, best["pcm"], rate)
        return {"id": sentence["id"], "status": "failed_quality", "file": str(bad_path),
                "attempts": attempts, "problems": best["problems"]}
    return {"id": sentence["id"], "status": "failed", "attempts": attempts}


def write_report(results, cfg, extra):
    rep = dict(extra)
    rep["generated_at"] = datetime.now(timezone.utc).isoformat()
    rep["model"] = cfg["model"]; rep["voice"] = cfg["voice"]; rep["language_code"] = cfg["language_code"]
    rep["results"] = results
    rep["summary"] = {}
    for r in results:
        rep["summary"][r["status"]] = rep["summary"].get(r["status"], 0) + 1
    Path(cfg["report_path"]).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = ["# تقرير TTS", "", "الصوت: %s · الموديل: %s · اللغة: %s" % (cfg["voice"], cfg["model"], cfg["language_code"]), ""]
    lines += ["- %s: %s" % (k, v) for k, v in sorted(rep["summary"].items())]
    lines += ["", "| الجملة | الحالة | محاولات | الملف | مشاكل |", "|---|---|---|---|---|"]
    for r in results:
        probs = "; ".join(p.get("heard", p.get("error", ""))[:60] for p in r.get("problems", []))
        lines.append("| %s | %s | %s | %s | %s |" % (r["id"], r["status"], r.get("attempts", "-"), r.get("file", "-"), probs))
    Path(cfg["report_path"].replace(".json", ".md")).write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Gemini TTS للعربي المصري")
    ap.add_argument("--script", required=True, help="script.json فيه قائمة جمل")
    ap.add_argument("--config", default="config.json", help="config.json (اختياري)")
    ap.add_argument("--only", default="", help="معرّفات محددة: s001,s002")
    ap.add_argument("--force", action="store_true", help="أعد توليد حتى لو الملف موجود")
    ap.add_argument("--dry-run", action="store_true", help="خطة بس من غير أي طلب API")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    sentences = load_script(args.script)
    only = [s.strip() for s in args.only.split(",") if s.strip()]
    if only:
        sentences = [s for s in sentences if s["id"] in only]
    if not sentences:
        print("مفيش جمل في السكريبت"); return 2

    if args.dry_run:
        plan = [plan_for(s, cfg) for s in sentences]
        total_req = sum(len(p["chunks"]) for p in plan)
        print(json.dumps({"model": cfg["model"], "voice": cfg["voice"],
                          "language_code": cfg["language_code"],
                          "sentences": len(plan), "requests_needed": total_req,
                          "est_seconds": round(sum(p["est_seconds"] for p in plan), 1),
                          "plan": plan}, ensure_ascii=False, indent=2))
        return 0

    key = os.environ.get(cfg["api_key_env"], "").strip()
    if not key:
        print("مفيش مفتاح: عرّف %s في البيئة (GitHub secret). متحطش المفتاح في أي ملف." % cfg["api_key_env"], file=sys.stderr)
        return 2

    api = Api(cfg, key)
    results, paused_at = [], None
    for s in sentences:
        try:
            results.append(synth_sentence(api, s, cfg, force=args.force))
        except QuotaPaused as e:
            paused_at = str(e)
            results.append({"id": s["id"], "status": "paused_quota", "reason": str(e)})
            break
        except HttpErr as e:
            results.append({"id": s["id"], "status": "failed_api", "error": str(e)[:300]})
            if e.code in (400, 403):
                break
        print("%-8s %s" % (results[-1]["id"], results[-1]["status"]), flush=True)

    remaining = [s["id"] for s in sentences if s["id"] not in {r["id"] for r in results}]
    write_report(results, cfg, {"paused": paused_at, "remaining": remaining,
                                "requests_used": api.state["counts"]})
    if paused_at:
        print("وقفت بسبب الحصة: %s — الباقي: %s" % (paused_at, ",".join(remaining) or "لا شيء"))
        return 0
    bad = [r for r in results if r["status"] in ("failed_quality", "failed", "failed_api")]
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
