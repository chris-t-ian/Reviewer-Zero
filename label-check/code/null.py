"""Same blind check, but judged against splits known to be random instead of a bootstrap interval."""
import sys, warnings, numpy as np; warnings.filterwarnings("ignore")
sys.path.insert(0, "/tmp/slice")
from concurrent.futures import ProcessPoolExecutor
from blind import load
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import RidgeClassifier
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.metrics import roc_auc_score
def auc(X, y, s): 
    return roc_auc_score(y, cross_val_predict(RidgeClassifier(alpha=1.0), X, y, cv=StratifiedKFold(5, shuffle=True, random_state=s), method="decision_function"))
def job(d):
    R = "/tmp/data/Blind-MIA/data/"; a, b = load(R+d, "member", 1000), load(R+d, "nonmember", 1000)
    X = TfidfVectorizer(sublinear_tf=True, min_df=2, max_features=20000).fit_transform(a + b); y = np.r_[np.ones(len(a)), np.zeros(len(b))]
    g = np.random.default_rng(0); null = np.array([auc(X, g.permutation(y), k) for k in range(200)])
    t = np.quantile(null[:100], .95); real = auc(X, y, 0)
    return f"{d:10s} n={len(y)} real AUC {real:.3f} | random labels mean {null.mean():.3f} sd {null.std():.3f} | p={(1+(null>=real).sum())/201:.3f} | false alarms on 100 held-out random splits: {(null[100:]>t).sum()}"
if __name__ == "__main__":
    with ProcessPoolExecutor(4) as p:
        for r in p.map(job, ["laion_mi", "multi_web", "gutenberg", "arxiv1m"]): print(r, flush=True)
