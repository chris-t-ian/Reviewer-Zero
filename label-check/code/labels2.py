"""Only labels that are nothing but 'mentions of the word X'. Bins by activation relative to the feature's maximum."""
import re, random, json, sys, numpy as np
sys.path.insert(0, "/tmp/slice"); import labels as Lb
from glob import glob; from concurrent.futures import ProcessPoolExecutor
P = re.compile(r'^\s*(?:(?:mentions|instances|occurrences|references|uses)\s+(?:of|to)\s+)?(?:the\s+)?(?:specific\s+)?(?:word|term|name)\s+["\u201c]([A-Za-z]{3,20})[.,]?["\u201d]\s*(?:in the text)?\.?\s*$', re.I)
if __name__ == "__main__":
    Lb.PAT = re.compile(r'["\u201c]([A-Za-z]{3,20})[.,]?["\u201d]')
    with ProcessPoolExecutor(4) as p:
        L = {i: (w, d) for r in p.map(Lb.labels, glob("/tmp/data/np/explanations-*.gz")) for i, w, d in r if P.match(d)}
        A = {}
        for r in p.map(Lb.acts, [(f, set(L)) for f in glob("/tmp/data/np/activations-*.gz")]): A.update(r)
    F = [i for i in L if len(A.get(i, [])) >= 20]; print("purely literal labels:", len(F))
    B = [(.5, 1.01), (.25, .5), (0, .25)]
    def share(i, w, lo, hi):
        m = max(r[0] for r in A[i]); v = [w in r[1] for r in A[i] if lo <= r[0]/m < hi]; return np.mean(v) if len(v) >= 3 else None
    for lo, hi in B:
        s = [x for i in F if (x := share(i, L[i][0], lo, hi)) is not None]; g = np.random.default_rng(0)
        ci = np.percentile([np.mean(g.choice(s, len(s))) for _ in range(1000)], [2.5, 97.5])
        print(f"activation {lo:.2f}-{min(hi,1):.2f} of max: {np.mean(s):.2f} [{ci[0]:.2f}, {ci[1]:.2f}] over {len(s)} features")
    ws = [L[i][0] for i in F]; random.Random(0).shuffle(ws)
    print("shuffled labels:", round(np.mean([np.mean([w in r[1] for r in A[i]]) for i, w in zip(F, ws)]), 3))
    T = [(share(i, L[i][0], .5, 1.01), share(i, L[i][0], 0, .25), i) for i in F]; T = [t for t in T if None not in t]
    print("strong>=.9:", sum(a >= .9 for a, b, i in T), "| of those, weak<.5:", sum(a >= .9 and b < .5 for a, b, i in T), "| strong<.1:", sum(a < .1 for a, b, i in T), "of", len(T))
    R = random.Random(5)
    for a, b, i in R.sample([t for t in T if t[0] >= .9 and t[1] < .5], 12) + [t for t in T if t[0] < .1][:12]:
        v = sorted(A[i], reverse=True); print(i, L[i][1].strip()[:60], round(a, 2), round(b, 2), [(r[2], round(r[0]/v[0][0], 2)) for r in v[::max(1, len(v)//7)]])
