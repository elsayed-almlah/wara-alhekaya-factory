import json,subprocess,os
tl=json.load(open('build/timeline.json'))
def d(f):
    try: return float(subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f],capture_output=True,text=True).stdout.strip() or 0)
    except: return 0
w=[tl['intro']]+[s['dur'] for s in tl['scenes']]+[tl['endcard']]
bad=[]
for i,x in enumerate(w):
    f='build/clips/c%02d.mp4'%i
    if not os.path.exists(f): continue
    g=d(f)
    if abs(g-x)>0.2: bad.append((f,round(x,2),round(g,2)))
for f,_,_ in bad: os.remove(f)
print('removed',len(bad),bad[:5])
print('clips',len([f for f in os.listdir('build/clips')]),'of',len(w))
