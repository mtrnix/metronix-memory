"""SIMULATED population check of the READ pilot drift (tau with N0 FRR 0.009 carried to 10x: READ 0.090),
under three growth assumptions. Also READ-derived cluster-bootstrap CI of the pilot 10x number."""
import sys, numpy as np, pandas as pd
sys.path.insert(0, 'docs/research/amendment2')
from simcore2 import *
from methods2 import solve
NS = dev_sizes(); rng = np.random.default_rng(5)
for name in ['W1H', 'W2H', 'W0H']:
    w = load_world(name); big = w.draw_set(rng, 3000, 5, NS)
    def frr(t, m, how):
        if how == 'H': lp = w.log_p_le(t, big, m, 'H')
        elif how == 'S': lp = w.log_p_le(t, big, m, 'S')
        else:  # own-haystack growth: Prop 3 premise per row
            lp = m * (big['N'] / SESSION) * w.sess_logcdf((t - big['L']) / big['S'] + w.z0)
        return float(np.mean(-np.expm1(lp)))
    out = []
    for how in ['own', 'H', 'S']:
        t = solve(lambda x: frr(x, 1, how), 0.009045, -60, 200, 50)
        out.append(f'{how}: {frr(t, 10, how):.4f}')
    print(name, 'N0 FRR 0.009 -> 10x FRR |', ' | '.join(out), '| homogeneous ceiling 0.0869')
# READ-derived: cluster bootstrap CI of the pilot's 10x top-score FRR at tau=0.7561113018440864 (dev I-a)
d = pd.read_csv(ROWS); a = d[(d.category == 'I-a') & (d['size'] == '10x')]
f = (a.s01 > 0.7561113018440864).groupby(a.query_id).agg(['sum', 'size'])
s, n = f['sum'].to_numpy(), f['size'].to_numpy(); rb = np.random.default_rng(1)
bs = [s[i].sum() / n[i].sum() for i in (rb.integers(0, len(s), len(s)) for _ in range(2000))]
print('READ-derived pilot 10x FRR %.4f, cluster-bootstrap 95%% [%.4f, %.4f], queries with any 10x fire: %d of %d' % (s.sum() / n.sum(), *np.percentile(bs, [2.5, 97.5]), (s > 0).sum(), len(s)))
a0 = d[(d.category == 'I-a') & (d['size'] == 'N0')]
f0 = (a0.s01 > 0.7561113018440864).groupby(a0.query_id).sum()
print('READ-derived N0 fires %d rows in %d queries' % (f0.sum(), (f0 > 0).sum()))
