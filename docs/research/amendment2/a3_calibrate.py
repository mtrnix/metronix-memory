"""SIMULATED: pick heterogeneity parameters per world so simulated dev-like I-a N0 rows
reproduce READ targets (a1_describe.py). Units: within-row exp-tail scale sigma-hat."""
import sys, numpy as np
sys.path.insert(0, 'docs/research/amendment2')
from simcore import *
NS = dev_sizes()
TARGET = dict(s1_between=0.0435/0.02358, s1_within=0.0384/0.02358, mu_between=0.0452/0.02358,
              mu_within=0.0379/0.02358, ls_between=0.154, ls_within=0.326, gap05=0.009, gap10=0.020, gap20=0.068, D1=0.581)
def sim_stats(w, rng, reps=4):
    acc = []
    for _ in range(reps):
        lq, sq = w.draw_queries(rng, 199)
        dl, ds = w.draw_hay(rng, (199, 5))
        L = lq[:, None] + dl; S = w.c * np.exp(sq[:, None] + ds)
        N = rng.choice(NS, size=(199, 5))
        top = w.sample_top(rng, L, S, N)
        acc.append(row_stats(top, np.repeat(np.arange(199), 5)))
    return {k: np.mean([a[k] for a in acc]) for k in acc[0]}
def show(name, st):
    keys = ['s1_between','s1_within','mu_between','mu_within','ls_between','ls_within','gap05','gap10','gap20','D1']
    print(f'{name:34s}', ' '.join(f'{k}={st[k]:.3f}' for k in keys))
show('TARGET (READ)', TARGET)
rng = np.random.default_rng(11)
cands = {
 'W0 gauss iid, no hay':      World('W0','iid',beta=2.0,sd_loc_q=1.9,sd_lsc_q=0.15),
 'W1 gennorm3.5 iid, no hay': World('W1','iid',beta=3.5,sd_loc_q=1.9,sd_lsc_q=0.15),
 'W2 gauss+sess1.5, no hay':  World('W2','session',s=1.5,sd_loc_q=1.9,sd_lsc_q=0.15),
}
for nm, w in cands.items():
    # set c so that median sigma-hat = 1 unit (stats are in sigma-hat units so c only rescales)
    st = sim_stats(w, rng, reps=1); w.c = 1.0 / st['med_sig']
    w.sd_loc_q *= 1.0
    st = sim_stats(w, rng, reps=2 if w.kind=='session' else 6)
    show(nm, st)
