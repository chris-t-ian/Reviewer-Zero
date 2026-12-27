"""Label check: does a feature labelled 'the word X' fire on X, from strongest to weakest activation?"""
import gzip, json, re, sys, collections, random
from concurrent.futures import ProcessPoolExecutor
from glob import glob
PAT = re.compile(r'(?:the )?(?:word|term|name|token|prefix|suffix|phrase)s?,? ["\u201c]([^"\u201d]{2,30}?)[.,]?["\u201d]')
def labels(f):
    o = []
    for l in gzip.open(f, "rt"):
        d = json.loads(l); m = PAT.search(d["description"] or "")
        if m and d["typeName"] == "oai_token-act-pair": o.append((d["index"], m.group(1).lower().strip(), d["description"]))
    return o
def acts(a):
    f, want = a; o = collections.defaultdict(list)
    for l in gzip.open(f, "rt"):
        i = l.find('"index": "'); k = l[i+10:l.index('"', i+10)]
        if k not in want: continue
        d = json.loads(l)
        if d["maxValue"] > 0:
            j = d["maxValueTokenIndex"]; t = d["tokens"]
            o[k].append((d["maxValue"], "".join(t[max(0, j-3):j+4]).lower(), t[j]))
    return dict(o)
if __name__ == "__main__":
    with ProcessPoolExecutor(4) as p:
        L = [x for r in p.map(labels, glob("/tmp/data/np/explanations-*.gz")) for x in r]
        want = {i for i, _, _ in L}; A = {}
        for r in p.map(acts, [(f, want) for f in glob("/tmp/data/np/activations-*.gz")]): A.update(r)
    D = {}
    for i, w, desc in L:
        if len(A.get(i, [])) >= 20: D.setdefault(i, (w, desc))
    print("labels naming a word:", len({i for i,_,_ in L}), "with >=20 firing snippets:", len(D))
    hit = lambda w, r: w in r[1]
    rows = []
    for i, (w, desc) in D.items():
        v = sorted(A[i], reverse=True); n = len(v); t = n // 3
        rows.append((i, desc, [sum(hit(w, r) for r in q) / len(q) for q in (v[:t], v[t:2*t], v[2*t:])], v))
    m = lambda k: sum(r[2][k] for r in rows) / len(rows)
    print("share of firing snippets containing the word: top %.2f mid %.2f low %.2f" % (m(0), m(1), m(2)))
    ws = [w for w, _ in D.values()]; random.Random(0).shuffle(ws)
    print("control, shuffled labels: %.3f" % (sum(sum(hit(w, r) for r in A[i]) / len(A[i]) for i, w in zip(D, ws)) / len(D)))
    c = lambda f: sum(map(f, rows))
    print("never hit in any snippet:", c(lambda r: sum(r[2]) == 0), "| top>=.8 and low<.5:", c(lambda r: r[2][0] >= .8 and r[2][2] < .5), "| all thirds>=.8:", c(lambda r: min(r[2]) >= .8), "of", len(rows))
    R = random.Random(3)
    for name, f in [("never", lambda r: sum(r[2]) == 0), ("fades", lambda r: r[2][0] >= .8 and r[2][2] < .5)]:
        for r in R.sample([r for r in rows if f(r)], 8): print(name, r[0], "|", r[1][:90], "|", [round(x, 2) for x in r[2]], [x[2] for x in r[3][::max(1, len(r[3])//9)]])
    json.dump([(r[0], r[1], r[2]) for r in rows], open("/tmp/slice/labels.json", "w"))
