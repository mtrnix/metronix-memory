import sys, numpy as np
sys.path.insert(0, ".")
import invariant as iv
from scipy import integrate
sys.path.insert(0, ".")
from research.abstention.stats import gap_test
from sim_common import null_rows
rng = np.random.default_rng(3)
top = null_rows("power g=5", np.full(400, 5.0), np.full(400, 500), rng)
w, m, valid = iv.invariants(top)
a = iv.shape_sum(w)
# quadrature accuracy vs scipy.quad
for gamma in (1.0, 5.0, 200.0, 5000.0):
    ll = iv.marginal_loglik(a[:3], w[:3], gamma)
    ref = []
    for i in range(3):
        f = lambda u: u**18 * (1-u)**(2*gamma-1) * np.prod((1-u*w[i])**(gamma-1))
        val, _ = integrate.quad(f, 0, 1, points=[min(0.999, 20/(gamma*5))], limit=500, epsabs=0)
        from scipy.special import gammaln
        ref.append(gammaln(21) + 19*np.log(gamma) + np.log(val))
    print(gamma, np.round(ll, 6), np.round(ref, 6))
print("gamma 1e6 vs inf:", np.round(iv.marginal_loglik(a[:3], w[:3], 1e6), 4), np.round(iv.marginal_loglik(a[:3], w[:3], np.inf), 4))
p_inf = iv.conditional_p(a, w, m, np.inf)
print("plain p vs committed:", np.max(np.abs(p_inf - gap_test(top).p_value)))
print("p at gamma 1e6 vs plain, max abs:", np.max(np.abs(iv.conditional_p(a, w, m, 1e6) - p_inf)))
# exactness under exact model with true gamma: uniform p
big = null_rows("power g=5", np.full(20000, 5.0), rng.integers(418, 602, 20000), rng)
w, m, _ = iv.invariants(big); a = iv.shape_sum(w)
p = iv.conditional_p(a, w, m, 5.0)
print("power g=5, true gamma: P(p<=.05)=%.4f P(p<=.01)=%.4f P(p<=.2)=%.4f" % ((p<=.05).mean(), (p<=.01).mean(), (p<=.2).mean()))
big = null_rows("exponential", None, rng.integers(418, 602, 20000), rng)
w, m, _ = iv.invariants(big); a = iv.shape_sum(w)
for g in (np.inf, 1000.0, 30.0):
    p = iv.conditional_p(a, w, m, g)
    print("exponential, gamma", g, "P(p<=.05)=%.4f" % (p<=.05).mean())
