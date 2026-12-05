"""SIMULATED: joint pass rates (10x and 100x) of candidate tolerance bands; nh=5 runs."""
import numpy as np, pandas as pd
D = 'docs/research/amendment2/'
bands = [(0.03, 0.075), (0.025, 0.075), (0.025, 0.08), (0.025, 0.10), (0.02, 0.10)]
meths = ['ORACLE-dev', 'ANCHOR-mixlocal', 'MIX-local', 'MIX-local3', 'EBI-gev', 'UNC']
for tag in ['W1H_H', 'W2H_H', 'W0H_H', 'WEH_H', 'W1H_S', 'W2H_S', 'W0H_S']:
    df = pd.read_csv(D + f'sim2_{tag}_h5.csv')
    print(f'{tag} (reps {len(df)})')
    for m in meths:
        s = []
        for lo, hi in bands:
            ok = df[f'{m}|10'].between(lo, hi) & df[f'{m}|100'].between(lo, hi)
            s.append(f'[{lo},{hi}] {ok.mean():.2f}')
        up = (df[f'{m}|10'] <= 0.075) & (df[f'{m}|100'] <= 0.075)
        print(f'   {m:16s} ' + '  '.join(s) + f'  | upper-only <=0.075: {up.mean():.2f}')
