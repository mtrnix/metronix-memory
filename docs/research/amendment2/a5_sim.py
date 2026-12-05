"""SIMULATED main study: calibrate on 199 dev-like queries x H haystacks at N0, evaluate the
realised (conditional) FRR on 301 new queries x 5 target haystacks at m*N0."""
import sys, json, time, numpy as np
sys.path.insert(0, 'docs/research/amendment2')
from simcore import *
from methods import *
ALPHA = 0.05; MS = [1, 10, 100]
NS = dev_sizes()
W = json.load(open('docs/research/amendment2/worlds.json'))
def make_world(name):
    p = W[name]
    return World(name, p['kind'], beta=p['beta'], s=p['s'], eta_df=p['eta_df'], sd_loc_q=p['sd_loc_q'],
                 sd_lsc_q=p['sd_lsc_q'], sd_loc_h=p['sd_loc_h'], sd_lsc_h=p['sd_lsc_h'], c=p['c'])

def draw_set(w, rng, nq, nh):
    lq, sq = w.draw_queries(rng, nq); dl, ds = w.draw_hay(rng, (nq, nh))
    L = (lq[:, None] + dl).ravel(); S = (w.c * np.exp(sq[:, None] + ds)).ravel()
    N = rng.choice(NS, size=nq * nh)
    return dict(L=L, S=S, N=N, lq=np.repeat(lq, nh), sq=np.repeat(sq, nh), q=np.repeat(np.arange(nq), nh))

def true_frr(w, tau, ts, m):
    if not np.isfinite(tau): return 0.0
    lp = w.log_p_le(tau, ts['L'], ts['S'], ts['N'], m, ts['lq'], ts['sq'])
    return float(np.mean(-np.expm1(lp)))

def sample_max_m(w, rng, ts, m):
    """Inverse-cdf draw of the max of a memory grown to m*N0 (own haystack + pool mixture)."""
    U = np.log(rng.random(ts['L'].size))
    lo = np.full(U.size, -50.0); hi = np.full(U.size, 200.0)
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        lp = w.log_p_le(mid, ts['L'], ts['S'], ts['N'], m, ts['lq'], ts['sq'])
        big = lp > U; hi = np.where(big, mid, hi); lo = np.where(big, lo, mid)
    return 0.5 * (lo + hi)

def oracle_tau(w, ts, m, alpha=ALPHA):
    f = lambda t: true_frr(w, t, ts, m)
    return solve_tau(f, alpha, -50, 200)

def run(world, reps, nh_cal=5, seed=0, nq_cal=199, nq_test=301, nh_test=5, do_oracle_dev=True):
    w = make_world(world); rng = np.random.default_rng(seed)
    rec = []
    t_start = time.time()
    for rep in range(reps):
        cs = draw_set(w, rng, nq_cal, nh_cal)
        top = w.sample_top(rng, cs['L'], cs['S'], cs['N'])
        taus = all_methods(top, cs['q'], ALPHA, MS)
        ts = draw_set(w, rng, nq_test, nh_test)
        row = dict(rep=rep, xi=taus['xi'])
        for m in MS:
            tstar = oracle_tau(w, ts, m)
            row[f'tstar_{m}'] = tstar
            for key, tau in taus.items():
                if isinstance(key, tuple) and key[1] == m:
                    row[f'{key[0]}|{m}'] = true_frr(w, tau, ts, m)
                    row[f'dtau:{key[0]}|{m}'] = tau - tstar
            if do_oracle_dev:
                # dev null maxima at size m (labels at every size), conformal at alpha
                cs_m = dict(cs); mx = sample_max_m(w, rng, cs_m, m)
                tod = conformal_upper(mx, ALPHA)
                row[f'ORACLE-dev|{m}'] = true_frr(w, tod, ts, m); row[f'dtau:ORACLE-dev|{m}'] = tod - tstar
        # pilot check: tau set to N0 FRR 0.009 on the calibration rows, carried to 10x (READ: 0.009 -> 0.090)
        t009 = solve_tau(lambda t: true_frr(w, t, cs, 1), 0.009045, -50, 200)
        row['pilot_check_10x'] = true_frr(w, t009, cs, 10)
        rec.append(row)
        if rep == 0: print(world, 'first rep', round(time.time() - t_start, 1), 's', flush=True)
    return rec

if __name__ == '__main__':
    import pandas as pd
    world = sys.argv[1]; reps = int(sys.argv[2]); nh = int(sys.argv[3]) if len(sys.argv) > 3 else 5
    rec = run(world, reps, nh_cal=nh, seed=hash((world, nh)) % 2**32, do_oracle_dev=(nh == 5))
    df = pd.DataFrame(rec)
    df.to_csv(f'docs/research/amendment2/sim_{world}_h{nh}.csv', index=False)
    cols = [c for c in df.columns if '|' in c and not c.startswith('dtau')]
    print(world, 'nh', nh, 'reps', reps, 'xi_hat mean', round(df.xi.mean(), 3), 'pilot_check_10x mean', round(df.pilot_check_10x.mean(), 4))
    for c in sorted(cols, key=lambda c: (int(c.split('|')[1]), c)):
        v = df[c]; d = df['dtau:' + c]
        print(f'{c:22s} FRR mean {v.mean():.4f} sd {v.std():.4f} q05 {v.quantile(.05):.4f} q95 {v.quantile(.95):.4f} P(>0.075) {np.mean(v>0.075):.2f} | dtau mean {d.replace([np.inf,-np.inf],np.nan).mean():+.2f}')
