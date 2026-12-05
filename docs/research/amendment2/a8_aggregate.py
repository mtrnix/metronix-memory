"""Aggregate SIMULATED results (sim2_*.csv)."""
import glob, re, numpy as np, pandas as pd
D = 'docs/research/amendment2/'
SIG = 0.02358  # READ: median per-row sigma-hat (cosine units), dev I-a N0
LO, HI = 0.03, 0.075
order = ['UNC', 'EBI-emp', 'EBI-gumbel', 'EBI-gev', 'MIX-exp21', 'MIX-gpd21', 'SHIFT-local', 'ROW-local', 'MIX-local', 'MIX-local3', 'ANCHOR-mixlocal', 'USTAT', 'ORACLE-dev', 'POPTAU']
for f in sorted(glob.glob(D + 'sim2_*_h*.csv')):
    df = pd.read_csv(f); tag = re.sub(r'.*sim2_|\.csv', '', f)
    if len(df) < 20: continue
    print(f'\n=== {tag}  reps={len(df)}  GEV-shape(pooled maxima) {df.gev_shape.mean():+.2f}  GPD-xi(top-21) {df.xi.mean():+.2f}  kappa {df.kappa.mean():.2f}')
    print('  oracle threshold rise (sigma-hat units / cosine): 10x %.2f / %.4f ; 100x %.2f / %.4f' % (
        (df['tstar|10'] - df['tstar|1']).mean(), (df['tstar|10'] - df['tstar|1']).mean() * SIG,
        (df['tstar|100'] - df['tstar|1']).mean(), (df['tstar|100'] - df['tstar|1']).mean() * SIG))
    print(f'  {"method":16s} | ' + ' | '.join(f'{m:>4}x: mean [q05,q95] inband' for m in [1, 10, 100]) + ' | both10&100 inband | dtau100(cos)')
    for meth in order:
        if f'{meth}|10' not in df: continue
        cells = []
        for m in [1, 10, 100]:
            v = df[f'{meth}|{m}']
            cells.append(f'{v.mean():.3f} [{v.quantile(.05):.3f},{v.quantile(.95):.3f}] {np.mean((v>=LO)&(v<=HI)):.2f}')
        both = np.mean((df[f'{meth}|10'].between(LO, HI)) & (df[f'{meth}|100'].between(LO, HI)))
        dt = df.get(f'dtau:{meth}|100')
        dts = '' if dt is None else f'{dt.replace([np.inf,-np.inf],np.nan).mean()*SIG:+.4f}'
        print(f'  {meth:16s} | ' + ' | '.join(cells) + f' | {both:.2f} | {dts}')
