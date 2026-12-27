import sys, json, gzip, random, numpy as np, collections
sys.path.insert(0,"/tmp/slice"); import labels as Lb, labels2 as L2, re
from glob import glob; from concurrent.futures import ProcessPoolExecutor
def acts(a):
    f,want=a; o=collections.defaultdict(list)
    for l in gzip.open(f,"rt"):
        i=l.find('"index": "'); k=l[i+10:l.index('"',i+10)]
        if k in want:
            d=json.loads(l)
            if d["maxValue"]>0:
                j=d["maxValueTokenIndex"]; t=d["tokens"]; o[k].append((d["maxValue"],"".join(t[max(0,j-6):j]),t[j],"".join(t[j+1:j+7]),"".join(t).lower(),"".join(t[max(0,j-3):j+4]).lower()))
    return dict(o)
if __name__=="__main__":
    Lb.PAT=re.compile(r'["\u201c]([A-Za-z]{3,20})[.,]?["\u201d]')
    with ProcessPoolExecutor(4) as p:
        L={i:(w,d) for r in p.map(Lb.labels,glob("/tmp/data/np/explanations-*.gz")) for i,w,d in r if L2.P.match(d)}
        A={}
        for r in p.map(acts,[(f,set(L)) for f in glob("/tmp/data/np/activations-*.gz")]): A.update(r)
    out=[]
    for i,(w,d) in L.items():
        v=sorted(A.get(i,[]),reverse=True)
        if len(v)<20: continue
        m=v[0][0]; s=[(r[0]/m, w in r[5], w in r[4]) for r in v]
        g=lambda lo,hi:[h for a,h,_ in s if lo<=a<hi]
        st,wk=g(.5,2),g(0,.25)
        out.append(dict(i=int(i),l=d.strip(),w=w,s=[sum(st),len(st)],k=[sum(wk),len(wk)],any=sum(x for *_,x in s),n=len(s),
             ex=[[round(r[0]/m,2),r[1],r[2],r[3],int(w in r[5])] for r in v[::max(1,len(v)//8)]][:9]))
    out.sort(key=lambda r:r["i"]); json.dump(out,open("/tmp/slice/out.json","w"),ensure_ascii=False)
    print(len(out), "strong<.1:",sum(r["s"][0]/r["s"][1]<.1 for r in out),"word nowhere in any whole snippet:",sum(r["any"]==0 for r in out))
    for i in (16689,16588,1290,13109,10225,1856,17355,5988,9755):
        r=next(x for x in out if x["i"]==i); print(i,r["l"],r["s"],r["k"],r["any"],"/",r["n"]); [print("   ",e[0],repr(e[1]+"[["+e[2]+"]]"+e[3])) for e in r["ex"][:4]+r["ex"][-1:]]
    # hand-check sample: weak misses
    R=random.Random(11); print("--- weak misses to read by hand")
    for r in R.sample([r for r in out if r["k"][1]],30):
        e=[e for e in r["ex"] if e[0]<.25 and not e[4]]
        if e: print(r["w"],"|",repr(e[0][1]+"[["+e[0][2]+"]]"+e[0][3]))
