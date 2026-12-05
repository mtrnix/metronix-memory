"""READ-derived: crossed variance components of s01 for dev I-a N0 rows (query x foreign haystack).
Input: research/abstention/results/step2/rows.csv.gz (development rows only, committed)."""
import numpy as np, pandas as pd, statsmodels.formula.api as smf, warnings
warnings.filterwarnings("ignore")
d = pd.read_csv('research/abstention/results/step2/rows.csv.gz')
for size in ('N0', '10x'):
    a = d[(d.category == 'I-a') & (d['size'] == size)].copy()
    a['g'] = 1
    print(size, 'rows', len(a), 'queries', a.query_id.nunique(), 'haystacks', a.haystack_id.nunique(),
          'rows per haystack min/med/max', a.groupby('haystack_id').size().agg(['min', 'median', 'max']).tolist())
    m = smf.mixedlm('s01 ~ 1', a, groups='g', re_formula='0',
                    vc_formula={'q': '0 + C(query_id)', 'h': '0 + C(haystack_id)'}).fit(reml=True)
    names = m.model.exog_vc.names; vc = dict(zip(names, m.vcomp)); print("  vc order", names); vq, vh = vc["q"], vc["h"]; ve = m.scale
    print(f'  sd query {np.sqrt(vq):.4f}  sd haystack main {np.sqrt(vh):.4f}  sd residual {np.sqrt(ve):.4f}  '
          f'share haystack {vh/(vq+vh+ve):.3f}')
