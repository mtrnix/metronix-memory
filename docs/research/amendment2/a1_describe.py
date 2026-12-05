"""Describe dev I-a N0 rows: heterogeneity of the top-score tail (READ-derived).
Reads only research/abstention/results/step2/rows.csv.gz, I-a at N0."""
import numpy as np, pandas as pd
from scipy import stats
P='research/abstention/results/step2/rows.csv.gz'
d=pd.read_csv(P)
a=d[(d.category=='I-a')&(d['size']=='N0')].copy()
S=a[[f's{i:02d}' for i in range(1,22)]].to_numpy()
N=a['items'].to_numpy()
print('rows',len(a),'queries',a.query_id.nunique(),'items range',N.min(),np.median(N),N.max())
r=21
z=S
sig=(z[:,:r-1]-z[:,[r-1]]).sum(1)/(r-1)   # conditional-unbiased exp scale per row
mu=z[:,r-1]+sig*np.log(r)                 # Gumbel location of the N0 max (Lambda=1), exp model
a['sig']=sig; a['mu']=mu; a['s1']=z[:,0]
print('s01: mean %.4f sd %.4f min %.4f max %.4f'%(z[:,0].mean(),z[:,0].std(),z[:,0].min(),z[:,0].max()))
print('sigma_hat per row: median %.4f IQR %.4f-%.4f'%tuple(np.percentile(sig,[50,25,75])))
# one-way ANOVA on s01, mu, log sig by query
for col in ['s1','mu']:
    g=a.groupby('query_id')[col]
    within=g.var(ddof=1).mean(); n=g.size().mean()
    between=g.mean().var(ddof=1)-within/n
    print(f'{col}: between-query SD {np.sqrt(max(between,0)):.4f}, within-query(between-haystack+noise) SD {np.sqrt(within):.4f}')
a['lsig']=np.log(sig)
g=a.groupby('query_id')['lsig']; within=g.var(ddof=1).mean(); between=g.mean().var(ddof=1)-within/5
print(f'log sigma: between-query SD {np.sqrt(max(between,0)):.3f}, within SD {np.sqrt(within):.3f} (sampling SD of log sigma_hat with r-1=20 exceedances ~ {1/np.sqrt(20):.3f})')
print('median sigma', np.median(sig))
# normalized spacings profile
D=np.arange(1,21)*(z[:,:20]-z[:,1:21])
prof=D.mean(0)/D[:,1:].mean()
print('mean D_i / mean(D_2..D_20):',np.round(prof,3))
# gap-test FRR reproduce
R=D[:,0]/D[:,1:].mean(1); p=(1+R/19)**(-19)
print('gap FRR a=.05 %.4f .10 %.4f .20 %.4f'%((p<=.05).mean(),(p<=.1).mean(),(p<=.2).mean()))
# s01 spread in units of within-query tail scale
print('between-query SD of mu / median sigma: %.2f'%(np.sqrt(a.groupby('query_id').mu.mean().var(ddof=1))/np.median(sig)))
a[['query_id','haystack_id','items','s1','sig','mu']].to_csv('docs/research/amendment2/ia_n0_tailfits.csv',index=False)
