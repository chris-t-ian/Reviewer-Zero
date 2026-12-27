"""One check: can text alone, without any model, tell members from non-members?"""
import sys, glob, json, numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.metrics import roc_auc_score, roc_curve

def blind_check(member, nonmember, seed=0, boots=500):
    x = np.array(member + nonmember, dtype=object); y = np.r_[np.ones(len(member)), np.zeros(len(nonmember))]
    m = make_pipeline(TfidfVectorizer(sublinear_tf=True, min_df=2, max_features=50000, ngram_range=(1, 2)),
                      LogisticRegression(C=10, max_iter=500))
    s = cross_val_predict(m, x, y, cv=StratifiedKFold(5, shuffle=True, random_state=seed), method="decision_function")
    def tpr(yy, ss, f=.01):
        a, b, _ = roc_curve(yy, ss); return b[np.searchsorted(a, f, side="right") - 1]
    r = np.random.default_rng(seed); A = []; T = []
    for _ in range(boots):
        i = r.integers(0, len(y), len(y)); A.append(roc_auc_score(y[i], s[i])); T.append(tpr(y[i], s[i]))
    q = lambda v: [round(float(k), 3) for k in np.percentile(v, [2.5, 97.5])]
    lo = q(A)[0]
    return dict(n=len(y), auc=round(roc_auc_score(y, s), 3), auc_ci=q(A), tpr1=round(float(tpr(y, s)), 3), tpr1_ci=q(T),
                verdict="confounded" if lo > .5 else "no shift found")

def load(d, k, cap):
    fs = glob.glob(f"{d}/{k}/*.txt")
    if fs: t = [open(f, errors="ignore").read()[:4000] for f in sorted(fs)]
    else: t = [l for l in open(f"{d}/{k}.txt", errors="ignore").read().split("\n") if l.strip()]
    r = np.random.default_rng(0); r.shuffle(t); return t[:cap]

if __name__ == "__main__":
    R = "/tmp/data/Blind-MIA/data/"; out = {}
    for d in ["laion_mi", "multi_web", "gutenberg", "arxiv1m"]:
        a, b = load(R + d, "member", 3000), load(R + d, "nonmember", 3000)
        out[d] = blind_check(a, b); print(d, out[d], flush=True)
    a = load(R + "laion_mi", "member", 3000)
    # controls: a random split must pass, a leaked label must be caught
    fa = [blind_check(a[:], [], 0) if 0 else None]
    v = []
    for s in range(40):
        p = np.random.default_rng(s).permutation(2000); v.append(blind_check([a[i] for i in p[:1000]], [a[i] for i in p[1000:]], s, 200))
    print("random splits flagged:", sum(k["verdict"] == "confounded" for k in v), "of 40; mean AUC", np.mean([k["auc"] for k in v]).round(3))
    print("leaked:", blind_check([t + " zzmember" for t in a[:1000]], a[1000:2000]))
    b = load(R + "laion_mi", "nonmember", 3000)
    for mix in [0, .1, .25, .5, 1]:  # dose response: replace a share of clean non-members by shifted ones
        k = int(1000 * mix); print("shift share", mix, blind_check(a[:1000], b[:k] + a[1000:2000 - k]))
