"""SIMULATED: fit heterogeneity variance components per world to READ dev targets."""
import sys, json, numpy as np
sys.path.insert(0, 'docs/research/amendment2')
from simcore import *
NS = dev_sizes()
T = dict(s1_between=0.0435/0.02358, s1_within=0.0384/0.02358, ls_between=0.154, ls_within=0.326)
def sim_stats(w, rng, reps):
    acc = []
    for _ in range(reps):
        lq, sq = w.draw_queries(rng, 199); dl, ds = w.draw_hay(rng, (199, 5))
        L = lq[:, None] + dl; S = w.c * np.exp(sq[:, None] + ds)
        top = w.sample_top(rng, L, S, rng.choice(NS, size=(199, 5)))
        acc.append(row_stats(top, np.repeat(np.arange(199), 5)))
    return {k: np.mean([a[k] for a in acc]) for k in acc[0]}
def calibrate(w, rng, hay=True, iters=6):
    reps = 2 if w.kind == 'session' else 6
    for it in range(iters):
        w.c = 1.0
        st = sim_stats(w, rng, 1); w.c = 1.0 / st['med_sig']
        st = sim_stats(w, rng, reps)
        # additive variance updates (units: sigma-hat for locations, log for scales)
        w.sd_loc_q = np.sqrt(max(w.sd_loc_q**2 + (T['s1_between']**2 - st['s1_between']**2), 0.01))
        w.sd_lsc_q = np.sqrt(max(w.sd_lsc_q**2 + (T['ls_between']**2 - st['ls_between']**2), 0.0))
        if hay:
            w.sd_loc_h = np.sqrt(max(w.sd_loc_h**2 + (T['s1_within']**2 - st['s1_within']**2), 0.0))
            w.sd_lsc_h = np.sqrt(max(w.sd_lsc_h**2 + (T['ls_within']**2 - st['ls_within']**2), 0.0))
    st = sim_stats(w, rng, reps * 2)
    return st
rng = np.random.default_rng(12)
worlds = [World('W0H','iid',beta=2.0,sd_loc_q=1.6,sd_lsc_q=0.1,sd_loc_h=1.2,sd_lsc_h=0.2),
          World('W1H','iid',beta=3.5,sd_loc_q=1.6,sd_lsc_q=0.1,sd_loc_h=1.2,sd_lsc_h=0.2),
          World("W2H","session",s=1.5,sd_loc_q=1.6,sd_lsc_q=0.1,sd_loc_h=1.0,sd_lsc_h=0.2)]
# session-only candidates (no haystack effect): heavier session effects
for s_, df in [(1.0, 3), (1.3, 4), (0.8, 2.5)]:
    worlds.append(World(f'W3S_s{s_}_t{df}','session',s=s_,eta_df=df,sd_loc_q=1.6,sd_lsc_q=0.1))
out = {}
for w in worlds:
    hay = not w.name.startswith('W3S')
    st = calibrate(w, rng, hay=hay, iters=5 if w.kind=='iid' else 3)
    keys = ['s1_between','s1_within','ls_between','ls_within','gap05','gap10','gap20','D1']
    print(f'{w.name:16s} params loc_q={w.sd_loc_q:.2f} lsc_q={w.sd_lsc_q:.3f} loc_h={w.sd_loc_h:.2f} lsc_h={w.sd_lsc_h:.3f} c={w.c:.3f} |',
          ' '.join(f'{k}={st[k]:.3f}' for k in keys), flush=True)
    out[w.name] = dict(kind=w.kind, beta=w.beta, s=w.s, eta_df=w.eta_df, sd_loc_q=w.sd_loc_q, sd_lsc_q=w.sd_lsc_q,
                       sd_loc_h=w.sd_loc_h, sd_lsc_h=w.sd_lsc_h, c=w.c, stats=st)
print('TARGET s1_between=1.845 s1_within=1.628 ls_between=0.154 ls_within=0.326 gap05=0.009 gap10=0.020 gap20=0.068 D1=0.581')
json.dump(out, open('docs/research/amendment2/worlds.json','w'), indent=1, default=float)
