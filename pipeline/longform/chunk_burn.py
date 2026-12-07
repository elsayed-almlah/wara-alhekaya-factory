import json,os,re,subprocess,concurrent.futures as cf
FONTS=[l.split("=",1)[1].strip() for l in open("build_long.py",encoding="utf-8") if l.startswith("FONTS")][0]
FONTS=FONTS.strip('"')
tl=json.load(open("build/timeline.json")); total=tl["total"]
lines=open("build/subs.ass",encoding="utf-8").read().split("\n")
hdr=[];ev=[]
for l in lines:
    (ev if l.startswith("Dialogue:") else hdr).append(l)
def t2s(t):
    h,m,s=t.split(":"); return int(h)*3600+int(m)*60+float(s)
def s2t(x):
    h=int(x//3600); m=int((x%3600)//60); s=x%60
    return "%d:%02d:%05.2f"%(h,m,s)
N=6; L=total/N
os.makedirs("build/burn",exist_ok=True)
def do(k):
    T=k*L; end=total if k==N-1 else T+L
    out=[]
    for e in ev:
        p=e.split(",",9)
        if len(p)<10: continue
        a,b=t2s(p[1]),t2s(p[2])
        if b<=T or a>=end: continue
        p[1]=s2t(max(0,a-T)); p[2]=s2t(min(end,b)-T)
        out.append(",".join(p))
    body="\n".join(hdr+out)
    ap="build/burn/s%d.ass"%k
    open(ap,"w",encoding="utf-8").write(body)
    fade=""
    if k==N-1: fade=",fade=t=out:st=%.2f:d=1.0"%(total-1.0-T)
    cmd=["ffmpeg","-y","-v","error","-ss","%.3f"%T,"-t","%.3f"%(end-T),"-i","build/video_raw.mp4",
         "-vf","ass=%s:fontsdir=%s%s"%(ap,FONTS,fade),
         "-c:v","libx264","-crf","21","-preset","veryfast","-threads","3","-pix_fmt","yuv420p","-an",
         "build/burn/p%d.mp4"%k]
    subprocess.run(cmd,check=True)
    return k
with cf.ThreadPoolExecutor(max_workers=2) as ex:
    for f in cf.as_completed([ex.submit(do,k) for k in range(N)]): print("chunk",f.result(),flush=True)
print("burned")
