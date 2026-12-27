"""Does the best single SAE feature beat simple baselines at detecting a known concept? Fixed code, held-out texts."""
import numpy as np, json, warnings, pyarrow.parquet as pq; warnings.filterwarnings("ignore")
from safetensors.numpy import load_file; from tokenizers import Tokenizer
from sklearn.linear_model import RidgeClassifierCV; from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import roc_auc_score; from scipy.stats import rankdata
W = load_file("gpt2.safetensors"); S = load_file("sae.safetensors"); T = Tokenizer.from_file("tok.json")
def ln(x, p): m = x.mean(-1, keepdims=True); return (x-m)/np.sqrt(((x-m)**2).mean(-1, keepdims=True)+1e-5)*W[p+".weight"]+W[p+".bias"]
def gelu(x): from scipy.special import erf; return x*.5*(1+erf(x/np.sqrt(2)))
def gelu_new(x): return .5*x*(1+np.tanh(np.sqrt(2/np.pi)*(x+.044715*x**3)))
def resid(ids, L=8):
    x = W["wte.weight"][ids]+W["wpe.weight"][:len(ids)]; n = len(ids); mask = np.triu(np.full((n, n), -1e9, "f4"), 1)
    for b in range(L):
        p = f"h.{b}."; q = ln(x, p+"ln_1")@W[p+"attn.c_attn.weight"]+W[p+"attn.c_attn.bias"]
        Q, K, V = (a.reshape(n, 12, 64).transpose(1, 0, 2) for a in np.split(q, 3, -1))
        a = Q@K.transpose(0, 2, 1)/8+mask; a = np.exp(a-a.max(-1, keepdims=True)); a /= a.sum(-1, keepdims=True)
        x = x+(a@V).transpose(1, 0, 2).reshape(n, 768)@W[p+"attn.c_proj.weight"]+W[p+"attn.c_proj.bias"]
        x = x+gelu_new(ln(x, p+"ln_2")@W[p+"mlp.c_fc.weight"]+W[p+"mlp.c_fc.bias"])@W[p+"mlp.c_proj.weight"]+W[p+"mlp.c_proj.bias"]
    return (x-x.mean(-1, keepdims=True)).astype("f4")   # the SAE was trained on mean-centred residuals
feats = lambda x: np.maximum((x-S["b_dec"])@S["W_enc"]+S["b_enc"], 0)
def run(t, n=64): return resid([50256]+T.encode(t).ids[:n])[1:]
# sanity: reconstruction, sparsity, and does the feature labelled 'Fukushima' fire on 'anc'?
x = np.concatenate([run(t) for t in ["The Vancouver Sun reported on Lancaster and its harbour yesterday.", "The Fukushima plant in Japan was shut down after the earthquake and tsunami."]*1])
f = feats(x); r = f@S["W_dec"]+S["b_dec"]; print("explained variance %.2f, active features per token %.0f" % (1-((x-r)**2).sum()/((x-x.mean(0))**2).sum(), (f > 0).sum(1).mean()))
for t in ["The Vancouver Sun wrote about it", "She moved to Lancaster last year", "The Fukushima plant was shut down"]:
    e = T.encode(t); a = feats(run(t))[:, 16689]; print(repr(t), [(T.decode([i]), round(float(v), 1)) for i, v in zip(e.ids, a) if v > 0])
d = pq.read_table("ag.parquet").to_pydict(); g = np.random.default_rng(0); ix = g.permutation(len(d["text"]))[:2000]
tx = [d["text"][i] for i in ix]; y = np.array([d["label"][i] for i in ix]); R = g.standard_normal((768, 24576)).astype("f4")
def one(t): x = run(t); return x.mean(0), feats(x).mean(0), np.maximum((x-S["b_dec"])@R/27.7, 0).mean(0)
from multiprocessing import get_context
with get_context("fork").Pool(4) as p: D, F, N = map(np.array, zip(*p.imap(one, tx, chunksize=25)))
tr, te = np.arange(1000), np.arange(1000, 2000)
B = TfidfVectorizer(sublinear_tf=True, min_df=2).fit(tx[:1000]).transform(tx)
def aucs(M, z): n1 = z.sum(); rk = rankdata(M, axis=0); return (rk[z].sum(0)-n1*(n1+1)/2)/(n1*(~z).sum())
def best(M, z): a = aucs(M[tr], z[tr]); j = int(np.argmax(np.abs(a-.5))); return j, M[te][:, j]*np.sign(a[j]-.5)
def fit(M, z): return RidgeClassifierCV(alphas=np.logspace(-1, 5, 13)).fit(M[tr], z[tr]).decision_function(M[te])
out = {}
for c, name in enumerate(["world", "sports", "business", "scitech"]):
    z = y == c; j, s = best(F, z); _, rn = best(N, z); dm = D[te]@(D[tr][z[tr]].mean(0)-D[tr][~z[tr]].mean(0))
    sh = z.copy(); sh[tr] = g.permutation(z[tr]); L = dict(sae=s, random=rn, mean_diff=dm, dense=fit(D, z), words=fit(B, z), shuffled=fit(D, sh))
    b = g.integers(0, 1000, (500, 1000)); u = {k: roc_auc_score(z[te], v) for k, v in L.items()}
    diff = [roc_auc_score(z[te][i], L["dense"][i])-roc_auc_score(z[te][i], s[i]) for i in b]
    out[name] = dict(feature=j, **{k: round(float(v), 3) for k, v in u.items()}, dense_minus_sae=[round(float(q), 3) for q in np.percentile(diff, [2.5, 97.5])]); print(name, out[name], flush=True)
json.dump(out, open("probe.json", "w"))
