import json, collections
def b2u():
    bs=list(range(33,127))+list(range(161,173))+list(range(174,256)); cs=bs[:]; n=0
    for b in range(256):
        if b not in bs: bs.append(b); cs.append(256+n); n+=1
    return {chr(c):b for b,c in zip(bs,cs)}
M=b2u()
def dec(s):
    try: b=bytes(M[c] if c in M else ord(c) for c in s)
    except ValueError: return s
    return b.decode("utf-8","ignore").replace("<|endoftext|>"," … ").replace("\n"," ")
R=json.load(open("out.json")); o=[]; C=collections.Counter()
for r in R:
    a=r["s"][0]/r["s"][1]; b=r["k"][0]/r["k"][1] if r["k"][1]>=3 else None
    v="wrong" if a<.1 else "top" if a>=.9 and b is not None and b<.5 else "holds" if a>=.9 and b is not None else "mixed"
    C[v]+=1
    o.append(dict(i=r["i"],l=r["l"],w=r["w"],v=v,s=r["s"],k=r["k"],n=r["n"],hit=r["any"],ex=[[e[0],dec(e[1]),dec(e[2]),dec(e[3]),e[4]] for e in r["ex"]]))
print(C)
open("/mnt/project-files/label-check/labels.json","w").write("[\n"+",\n".join(json.dumps(x,ensure_ascii=False,separators=(",",":")) for x in o)+"\n]")
