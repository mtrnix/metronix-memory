"""SIMULATED main study. usage: a6_sim.py WORLD MODE REPS [NH_CAL]"""
import sys, time, numpy as np, pandas as pd
sys.path.insert(0, 'docs/research/amendment2')
from simcore2 import *
from methods2 import *
ALPHA = 0.05; MS = [1, 10, 100]; NS = dev_sizes()
world, mode, reps = sys.argv[1], sys.argv[2], int(sys.argv[3]); nh_cal = int(sys.argv[4]) if len(sys.argv) > 4 else 5
w = load_world(world); import zlib; rng = np.random.default_rng(zlib.crc32(" ".join(sys.argv[1:]).encode()))
def frr(tau, st, m):
    if not np.isfinite(tau): return 0.0
    return float(np.mean(-np.expm1(w.log_p_le(tau, st, m, mode))))
rec = []; t0 = time.time()
for rep in range(reps):
    cs = w.draw_set(rng, 199, nh_cal, NS); top = w.sample_top(rng, cs, mode)
    taus = all_methods(top, cs['q'], ALPHA, MS)
    ts = w.draw_set(rng, 301, 5, NS)
    row = dict(rep=rep, xi=taus['xi'], kappa=taus['kappa'], gev_shape=taus['gev_shape'])
    for m in MS:
        tstar = solve(lambda t: frr(t, ts, m), ALPHA, -60, 200, 50); row[f'tstar|{m}'] = tstar
        for key, tau in taus.items():
            if isinstance(key, tuple) and key[1] == m:
                row[f'{key[0]}|{m}'] = frr(tau, ts, m); row[f'dtau:{key[0]}|{m}'] = tau - tstar
        if nh_cal == 5:
            mx = w.sample_max_m(rng, cs, m, mode); tod = conformal_upper(mx, ALPHA)
            row[f'ORACLE-dev|{m}'] = frr(tod, ts, m); row[f'dtau:ORACLE-dev|{m}'] = tod - tstar
        # test-sampling noise only: population tau (from a big independent query sample) applied to this test set
    if rep == 0:
        big = w.draw_set(rng, 3000, 5, NS)
        tpop = {m: solve(lambda t: frr(t, big, m), ALPHA, -60, 200, 50) for m in MS}
        # pilot check: tau with N0 FRR 0.009 in the population, carried to 10x
        t009 = solve(lambda t: frr(t, big, 1), 0.009045, -60, 200, 50)
        pilot = frr(t009, big, 10); unc_pop = {m: frr(tpop[1], big, m) for m in MS}
    for m in MS: row[f'POPTAU|{m}'] = frr(tpop[m], ts, m)
    rec.append(row)
    if rep == 0: print(world, mode, 'rep0', round(time.time() - t0, 1), 's', flush=True)
SUF = sys.argv[5] if len(sys.argv) > 5 else ''
df = pd.DataFrame(rec); df.to_csv(f'docs/research/amendment2/sim2_{world}_{mode}_h{nh_cal}{SUF}.csv', index=False)
print(f'== {world} mode {mode} nh_cal {nh_cal} reps {reps}  ({time.time()-t0:.0f}s)')
print(f'population: pilot check (N0 FRR 0.009 -> 10x) = {pilot:.4f} [READ pilot 0.090]; UNC population FRR at 1/10/100x = ' + ', '.join(f'{unc_pop[m]:.3f}' for m in MS))
print(f'xi_hat(GPD top-21) mean {df.xi.mean():.3f}; kappa mean {df.kappa.mean():.3f}; GEV shape (xi) on pooled maxima mean {df.gev_shape.mean():.3f}')
cols = [c for c in df.columns if '|' in c and not c.startswith('dtau') and not c.startswith('tstar')]
for c in sorted(cols, key=lambda c: (int(c.split('|')[1]), c)):
    v = df[c]; d = df.get('dtau:' + c)
    dd = '' if d is None else f' | dtau {d.replace([np.inf,-np.inf],np.nan).mean():+.2f} sd {d.replace([np.inf,-np.inf],np.nan).std():.2f}'
    print(f'{c:22s} mean {v.mean():.4f} sd {v.std():.4f} q05 {v.quantile(.05):.4f} q50 {v.median():.4f} q95 {v.quantile(.95):.4f} P>.075 {np.mean(v>0.075):.2f} P<.025 {np.mean(v<0.025):.2f}{dd}')
