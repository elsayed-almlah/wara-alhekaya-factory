import json, wave, os, sys
import numpy as np
BASE = sys.argv[1] if len(sys.argv) > 1 else "."
SR=24000; BD=os.path.join(BASE,"tts"); OUT=os.path.join(BASE,"trim")
sent=json.load(open(os.path.join(BASE,"script.json"),encoding="utf-8"))["sentences"]
os.makedirs(OUT,exist_ok=True)
def rd(p):
    with wave.open(p) as w:
        a=np.frombuffer(w.readframes(w.getnframes()),dtype=np.int16).astype(np.float32)/32768
        assert w.getframerate()==SR and w.getnchannels()==1
    return a
def wr(p,a):
    with wave.open(p,"wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(a,-1,1)*32767).astype(np.int16).tobytes())
def sils(a,thr=-40.0,minlen=0.22):
    win=int(0.02*SR); n=len(a)//win
    db=20*np.log10(np.sqrt((a[:n*win].reshape(n,win)**2).mean(1))+1e-9)
    sil=db<thr; out=[]; i=0
    while i<n:
        if sil[i]:
            j=i
            while j<n and sil[j]: j+=1
            if (j-i)*0.02>=minlen: out.append((i*0.02,(j-i)*0.02))
            i=j
        else: i+=1
    return out
idx=0; report=[]; total=0.0
for b in range(10):
    texts=sent[b*6:(b+1)*6]
    a=rd(f"{BD}/b{b+1:02d}.wav"); dur=len(a)/SR
    gaps=[g for g in sils(a) if g[0]>0.20 and g[0]+g[1]<dur-0.20]
    chars=np.array([len(t) for t in texts],dtype=float)
    exp=np.cumsum(chars)[:-1]/chars.sum()*dur
    cuts=[]; prev=0.6; resid=[]
    for e in exp:
        cand=[g for g in gaps if abs(g[0]+g[1]/2-e)<=3.5 and g[0]+g[1]/2>prev+1.0]
        c=min(cand,key=lambda g: abs(g[0]+g[1]/2-e)-1.2*g[1]) if cand else e
        c=c[0]+c[1]/2 if cand else c
        cuts.append(c); resid.append(round(c-e,2)); prev=c
    bounds=[0.0]+cuts+[dur]
    durs=[]
    for k,t in enumerate(texts):
        s=bounds[k]; e=bounds[k+1]
        seg=a[int(max(0,s-0.04)*SR):int(min(dur,e+0.04)*SR)].copy()
        win=int(0.01*SR); m=len(seg)//win
        if m>3:
            db=20*np.log10(np.sqrt((seg[:m*win].reshape(m,win)**2).mean(1))+1e-9)
            nz=np.where(db>-45)[0]
            if len(nz): seg=seg[max(0,int((nz[0]-3)*win)):int(min(len(seg),(nz[-1]+4)*win))]
        f=int(0.012*SR)
        if len(seg)>2*f:
            seg[:f]*=np.linspace(0,1,f); seg[-f:]*=np.linspace(1,0,f)
        idx+=1; d=len(seg)/SR; total+=d; durs.append(round(d,1))
        wr(f"{OUT}/s{idx:02d}.wav",seg)
    report.append((b+1,round(dur,1),durs))
for r in report: print(r)
print("sentences",idx,"total %.2fs"%total)
