"""SIMULATED: D-profile and gap-test FRR at N=490, k=20, for candidate null shapes,
to compare with the READ dev profile (a1_describe.py)."""
import numpy as np
from scipy import stats
rng=np.random.default_rng(7)
N=490; T=20000; k=20
def topk_from_isf(isf,T,N,r=21):
    E=rng.exponential(size=(T,r)); S=np.cumsum(E,1); G=rng.gamma(N+1-r,size=(T,1))+S[:,[-1]]
    p=S/G  # upper-tail probs of the top r
    return isf(p)
def report(name,z):
    D=np.arange(1,21)*(z[:,:20]-z[:,1:21]); prof=D.mean(0)/D[:,1:].mean()
    R=D[:,0]/D[:,1:].mean(1); p=(1+R/19)**(-19)
    print(f'{name:28s} gapFRR .05 {np.mean(p<=.05):.4f} .10 {np.mean(p<=.1):.4f} .20 {np.mean(p<=.2):.4f} | D1 {prof[0]:.2f} D2 {prof[1]:.2f} D5 {prof[4]:.2f} D10 {prof[9]:.2f} D20 {prof[19]:.2f}')
report('gaussian',topk_from_isf(stats.norm.isf,T,N))
for b in [2.5,3,4,6]:
    report(f'gennorm beta={b}',topk_from_isf(lambda p: stats.gennorm.isf(p,b),T,N))
for d in [16,32,64,384]:
    # cosine of random directions in d dims: x=2B-1, B~Beta((d-1)/2,(d-1)/2)
    a=(d-1)/2
    report(f'cosine d={d}',topk_from_isf(lambda p: 2*stats.beta.isf(p,a,a)-1,T,N))
# Gaussian with session clustering: 49 sessions x 10 turns, session shift sd s (in within sd units)
for s in [0.5,1.0,2.0]:
    Z=rng.standard_normal((4000,49,10))+s*rng.standard_normal((4000,49,1))
    Z=Z.reshape(4000,-1); z=-np.sort(-Z,1)[:,:21]
    report(f'gauss+session sd {s}',z)
print('READ dev I-a N0: gapFRR .05 0.0090 .10 0.0201 .20 0.0683 | D1 0.58 D2 0.77 D5 0.86 D10 1.08 D20 1.11')
