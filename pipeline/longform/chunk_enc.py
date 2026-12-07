import sys,re,os,subprocess,json
CH=90.0
def shift(src,dst,off):
    out=[];keep=0
    for ln in open(src,encoding='utf-8-sig'):
        if ln.startswith('Dialogue:'):
            p=ln.split(',',9)
            def t2s(x):
                h,m,s=x.split(':');return int(h)*3600+int(m)*60+float(s)
            def s2t(v):
                if v<0: v=0
                h=int(v//3600);m=int((v%3600)//60);s=v-h*3600-m*60
                return '%d:%02d:%05.2f'%(h,m,s)
            a=t2s(p[1])-off;b=t2s(p[2])-off
            if b<=0: continue
            p[1]=s2t(a);p[2]=s2t(b)
            out.append(','.join(p));keep+=1
        else: out.append(ln.rstrip('\n'))
    open(dst,'w',encoding='utf-8').write("\n".join(out)+"\n")
    return keep
i=int(sys.argv[1]); total=float(sys.argv[2])
start=i*CH; dur=min(CH,total-start)
os.makedirs('build/ch',exist_ok=True)
shift('build/subs.ass','build/ch/s%d.ass'%i,start)
vf="ass=build/ch/s%d.ass"%i
if start+dur>=total-0.05: vf+=",fade=t=out:st=%.2f:d=1.0"%(dur-1.0)
out='build/ch/%02d.mp4'%i
r=subprocess.run(['ffmpeg','-y','-v','error','-ss','%.3f'%start,'-t','%.3f'%dur,'-i','build/video_raw.mp4','-vf',vf,'-c:v','libx264','-crf','24','-preset','veryfast','-pix_fmt','yuv420p','-an',out])
print('chunk',i,'start %.1f dur %.1f'%(start,dur),'rc',r.returncode, os.path.getsize(out) if os.path.exists(out) else 0)
