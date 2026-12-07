import json,os,subprocess,sys,concurrent.futures as cf
import numpy as np, wave
SR=48000
FONTS="/usr/share/fonts/truetype/noto"
tl=json.load(open("build/timeline.json"))
S=json.load(open("script.json",encoding="utf-8"))["sentences"]
segs={s["i"]:s for s in tl["segments"]}
def img_for(i):
    for sc in tl["scenes"]:
        if sc["a"]<=i<=sc["b"]: return sc["img"]
    return tl["scenes"][-1]["img"]
REELS={"r1":{"s":[3,4,5,6],"hook":"حجر كان بيغني"},
       "r2":{"s":[13,14,15,16],"hook":"الصوت اللي سمعوه"},
       "r3":{"s":[25,26,27,28],"hook":"الإمبراطور اللي خنق الصوت"}}
GAP=0.30
def run(c): subprocess.run(c,check=True)
def build(rid):
    R=REELS[rid]; ss=R["s"]; d=f"build/reels/{rid}"; os.makedirs(d,exist_ok=True)
    # runs of same image
    runs=[]; 
    for i in ss:
        im=img_for(i); du=segs[i]["dur"]+GAP
        if runs and runs[-1][0]==im: runs[-1][1]+=du
        else: runs.append([im,du])
    # audio
    parts=[]; 
    for i in ss:
        parts.append(f"build/trim/s{i:02d}.wav")
    alist=os.path.join(d,"a.txt")
    with open(alist,"w") as f:
        for p in parts: f.write("file '%s'\n"%(os.path.abspath(p)))
    run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",alist,
         "-af","apad=pad_dur=%.2f,aresample=48000"%GAP,"-ac","1","-c:a","pcm_s16le",os.path.join(d,"voice.wav")])
    with wave.open(os.path.join(d,"voice.wav")) as w: vd=w.getnframes()/w.getframerate()
    # clips
    jobs=[]
    t=0.0
    for k,(im,du) in enumerate(runs):
        du=min(du,vd-t) if k==len(runs)-1 else du
        out=os.path.join(d,"v%02d.mp4"%k)
        vf=("split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=28:3,eq=brightness=-0.12[bg];"
            "[b]scale=1080:-1[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,"
            "zoompan=z='min(1.0+0.0009*on,1.10)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30,"
            "format=yuv420p")
        jobs.append((f"img/{im}",du,out,vf))
        t+=du
    def mk(j):
        src,du,out,vf=j
        if os.path.exists(out) and os.path.getsize(out)>50000: return
        N=int(round(du*30))
        vf=vf.replace("d=1:","d=%d:"%N)
        run(["ffmpeg","-y","-v","error","-i",src,"-vf",vf,"-frames:v",str(N),
             "-c:v","libx264","-crf","21","-preset","veryfast","-threads","2","-r","30","-an",out])
    with cf.ThreadPoolExecutor(max_workers=2) as ex:
        for f in cf.as_completed([ex.submit(mk,j) for j in jobs]): f.result()
    cl=os.path.join(d,"c.txt")
    with open(cl,"w") as f:
        for k in range(len(runs)): f.write("file 'v%02d.mp4'\n"%k)
    run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",cl,"-c","copy",os.path.join(d,"video_raw.mp4")])
    print(rid,"clips done",len(runs),"runs","audio %.2f"%vd,flush=True)
    if os.environ.get("PHASE")=="clips": return
    # subs
    def t2(x):
        h=int(x//3600); m=int((x%3600)//60); s=x%60
        return "%d:%02d:%05.2f"%(h,m,s)
    ev=[]; t=0.0
    for i in ss:
        du=segs[i]["dur"]
        ev.append("Dialogue: 0,%s,%s,RSub,,0,0,0,,{\\fad(100,100)}%s"%(t2(t),t2(t+du+GAP),S[i-1]))
        t+=du+GAP
    hdr="""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: RSub,Noto Kufi Arabic,62,&H005EB6D9,&H000000FF,&H00040C14,&H90000000,0,0,0,0,100,100,0,0,1,4.0,2.6,2,70,70,300,1
Style: RHook,Noto Kufi Arabic,86,&H00FFFFFF,&H000000FF,&H00040C14,&H90000000,0,0,0,0,100,100,0,0,1,5.0,3.2,8,60,60,250,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:03.20,RHook,,0,0,0,,{\\fad(200,300)}%s
"""%R["hook"]
    ap=os.path.join(d,"subs.ass"); open(ap,"w",encoding="utf-8").write(hdr+"\n".join(ev)+"\n")
    out=os.path.join(d,rid+".mp4")
    run(["ffmpeg","-y","-v","error","-i",os.path.join(d,"video_raw.mp4"),"-i",os.path.join(d,"voice.wav"),
         "-vf","ass=%s:fontsdir=%s"%(ap,FONTS),"-c:v","libx264","-crf","21","-preset","veryfast","-threads","2",
         "-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-ar","48000","-ac","2","-t","%.3f"%vd,"-movflags","+faststart",out])
    print(rid,"runs",len(runs),"audio %.2f"%vd,"out %.2f"%float(subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",out],capture_output=True,text=True).stdout.strip()))
if __name__=="__main__":
    phase=sys.argv[1]; rids=sys.argv[2:] or list(REELS)
    for rid in rids: build(rid)
