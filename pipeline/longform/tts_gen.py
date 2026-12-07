import sys, json, base64, urllib.request, time, os, wave
BASE=os.environ.get('BASE','/tmp/mmn')
key=open(os.environ.get('KEYFILE','/tmp/gemini_key')).read().strip()
s=json.load(open(os.path.join(BASE,'script.json'),encoding='utf-8'))['sentences']
os.makedirs(os.path.join(BASE,'tts'),exist_ok=True)
batches=[s[i*6:(i+1)*6] for i in range(10)]
def wav_from(pcm, sr=24000):
    p=os.path.join(BASE,'tmp.wav')
    with wave.open(p,'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm)
    return open(p,'rb').read()
def gen(text, model="gemini-3.8-flash-tts"):
    body={"contents":[{"parts":[{"text":text}]}],
      "generationConfig":{"responseModalities":["AUDIO"],
        "speechConfig":{"languageCode":"ar-EG","voiceConfig":{"prebuiltVoiceConfig":{"voiceName":"Charon"}}}}}
    url=f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    req=urllib.request.Request(url,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=180) as r: d=json.load(r)
    part=[p for p in d['candidates'][0]['content']['parts'] if 'inlineData' in p][0]['inlineData']
    raw=base64.b64decode(part['data']); mt=part.get('mimeType','')
    if 'wav' in mt or raw[:4]==b'RIFF': return raw, mt
    return wav_from(raw), mt
only=[int(x) for x in sys.argv[1:]] if len(sys.argv)>1 else list(range(1,11))
for i in only:
    out=os.path.join(BASE,'tts','b%02d.wav'%i)
    if os.path.exists(out) and os.path.getsize(out)>50000:
        print(i,'skip',flush=True); continue
    text=" ".join(batches[i-1])
    for attempt in range(2):
        try:
            raw,mt=gen(text)
            open(out,'wb').write(raw)
            print(i,'ok',len(raw),mt,flush=True); break
        except Exception as e:
            print(i,'err',attempt,str(e)[:160],flush=True); time.sleep(4)
