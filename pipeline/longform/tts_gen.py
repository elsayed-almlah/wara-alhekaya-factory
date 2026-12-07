import sys, json, base64, urllib.request, time, os, wave
import os
key=open(os.environ.get('KEYFILE','/tmp/gemini_key')).read().strip()
s=json.load(open('/tmp/dsh/script_fixed.json'))['sentences']
os.makedirs('/tmp/dsh/tts',exist_ok=True)
batches=[s[i*6:(i+1)*6] for i in range(10)]
def wav_from(pcm, sr=24000):
    p='/tmp/dsh/tmp.wav'
    with wave.open(p,'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm)
    return open(p,'rb').read()
def gen(text, model="gemini-3.8-flash-tts"):
    body={"contents":[{"parts":[{"text":text}]}],
      "generationConfig":{"responseModalities":["AUDIO"],
        "speechConfig":{"languageCode":"ar-EG","voiceConfig":{"prebuiltVoiceConfig":{"voiceName":"Charon"}}}}}
    url=f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    req=urllib.request.Request(url,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=120) as r: d=json.load(r)
    part=[p for p in d['candidates'][0]['content']['parts'] if 'inlineData' in p][0]['inlineData']
    raw=base64.b64decode(part['data']); mt=part.get('mimeType','')
    if 'wav' in mt or raw[:4]==b'RIFF': return raw, mt
    return wav_from(raw), mt
only=[int(x) for x in sys.argv[1:]] if len(sys.argv)>1 else list(range(1,11))
for i in only:
    out=f'/tmp/dsh/tts/b{i:02d}.wav'
    if os.path.exists(out) and os.path.getsize(out)>50000:
        print(i,'skip',flush=True); continue
    text=" ".join(batches[i-1])
    for attempt in range(3):
        try:
            data,mt=gen(text); open(out,'wb').write(data); print(i,'ok',len(data),mt,flush=True); break
        except Exception as e:
            body=getattr(e,'read',lambda:b'')()
            print(i,'fail',str(e)[:60],body[:120],flush=True); time.sleep(20+attempt*20)
    time.sleep(8)
