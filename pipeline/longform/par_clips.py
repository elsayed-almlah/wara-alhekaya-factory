import json,os,sys,concurrent.futures as cf
import build_long as B
tl=json.load(open("build/timeline.json"))
jobs=[("build/scenes/intro.jpg",tl["intro"],"build/clips/c00.mp4","zoom_in","none")]
for i,s in enumerate(tl["scenes"]):
    jobs.append(("build/scenes/sc%02d.jpg"%(i+1),s["dur"],"build/clips/c%02d.mp4"%(i+1),"zoom_in" if i%2==0 else "zoom_out",["none","left","none","right"][i%4]))
jobs.append(("build/scenes/endcard.jpg",tl["endcard"],"build/clips/c%02d.mp4"%(len(tl["scenes"])+1),"zoom_in","none"))
a=int(sys.argv[1]); b=int(sys.argv[2])
todo=[j for j in jobs[a:b] if not (os.path.exists(j[2]) and os.path.getsize(j[2])>10000)]
os.makedirs("build/clips",exist_ok=True)
with cf.ThreadPoolExecutor(max_workers=4) as ex:
    for f in cf.as_completed([ex.submit(B._clip,*j) for j in todo]): f.result()
print("done",a,b,"rendered",len(todo))
