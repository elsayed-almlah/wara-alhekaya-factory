import os, re, time, urllib.request
md=open('/downloads/images-bca9e37d.md',encoding='utf-8').read()
rows=[]
for line in md.splitlines():
    if line.startswith('|') and 'http' in line:
        c=[x.strip() for x in line.strip('|').split('|')]
        if len(c)>=7 and c[0].isdigit(): rows.append((c[1],c[6]))
UA={'User-Agent':'WaraAlHekayaFactory/1.0 (educational video)'}
os.makedirs('/tmp/dsh/img',exist_ok=True)
ok=skip=fail=0
for name,url in rows:
    p='/tmp/dsh/img/'+name
    if os.path.exists(p) and os.path.getsize(p)>20000: skip+=1; continue
    got=False
    for a in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=40) as f:
                d=f.read()
            if len(d)<5000: raise Exception('small')
            open(p,'wb').write(d); ok+=1; got=True; break
        except Exception as e:
            time.sleep(4+a*4)
    if not got: fail+=1
    time.sleep(1.2)
print('ok',ok,'skip',skip,'fail',fail)
