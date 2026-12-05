"""Candidate Proposition-3 corrections. All take calibration rows at N0 only:
top (n x 21) scores per memory, qidx (query index per row). alpha target FRR at m*N0."""
import numpy as np
from scipy import stats, optimize
R_TOP = 21

def conformal_upper(x, level):
    """Smallest t with #(x > t) <= level*(n+1) - 1 ... split-conformal: the ceil((n+1)(1-level))-th smallest.
    Returns +inf if undefined (never fire)."""
    x = np.sort(x); n = x.size; k = int(np.ceil((n + 1) * (1 - level)))
    return np.inf if k > n else x[k - 1]

def alpha_m(alpha, m):
    return 1 - (1 - alpha) ** (1.0 / m)

def solve_tau(frr_fn, alpha, lo, hi, iters=70):
    # frr_fn decreasing in tau
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        if frr_fn(mid) > alpha: lo = mid
        else: hi = mid
    return 0.5 * (lo + hi)

class Calib:
    def __init__(self, top, qidx):
        self.top = top; self.q = np.asarray(qidx); self.n = top.shape[0]
        r = top.shape[1]; self.r = r
        self.s1 = top[:, 0]; self.zr = top[:, r - 1]
        self.exc = top[:, :r - 1] - self.zr[:, None]
        self.sig = self.exc.sum(1) / (r - 1)
        uq, inv = np.unique(self.q, return_inverse=True); self.inv = inv; self.nq = uq.size
        cnt = np.bincount(inv); self.cnt = cnt
        self.sig_q = (np.bincount(inv, self.sig) / cnt)[inv]
        self.lo = self.zr.min() - 5 * self.sig.max(); self.hi = self.s1.max() + 60 * self.sig.max()
        self._xi = None

    # --- per-row tail intensity (expected # null items above tau in this memory) ---
    def lam_exp(self, tau, sig=None):
        sig = self.sig if sig is None else sig
        return self.r * np.exp(-(tau - self.zr) / sig)

    def fit_xi(self, grid=np.round(np.arange(-0.40, 0.2001, 0.02), 4)):
        """Common GPD shape across rows, per-row scale profiled out (exceedances over z_r)."""
        y = self.exc[:, :-0 or None]  # r-1 exceedances, last one is 0? no: exc excludes z_r itself
        y = self.exc  # shape n x (r-1), all >= 0
        best = (-np.inf, 0.0)
        lsg = np.log(self.sig)[:, None] + np.linspace(-1.2, 1.2, 61)[None, :]
        for xi in grid:
            sg = np.exp(lsg)[:, :, None]
            z = 1 + xi * y[:, None, :] / sg
            ok = (z > 0).all(-1)
            if abs(xi) < 1e-8:
                ll = -np.log(sg[..., 0]) * y.shape[1] - (y[:, None, :] / sg).sum(-1)
            else:
                ll = -np.log(sg[..., 0]) * y.shape[1] - (1 + 1 / xi) * np.log(np.where(z > 0, z, 1)).sum(-1)
            ll = np.where(ok, ll, -np.inf)
            tot = ll.max(1).sum()
            if tot > best[0]:
                best = (tot, xi, np.exp(lsg[np.arange(self.n), ll.argmax(1)]))
        self._xi = best[1]; self._sig_gpd = best[2]
        return self._xi

    def lam_gpd(self, tau):
        xi = self._xi; sg = self._sig_gpd
        if abs(xi) < 1e-8:
            return self.lam_exp(tau, sg)
        z = 1 + xi * (tau - self.zr) / sg
        out = np.where(z > 0, self.r * np.power(np.maximum(z, 1e-300), -1 / xi), 0.0)
        return np.where(tau < self.zr, self.r * np.exp(-(tau - self.zr) / sg), out)

    def qmean(self, v):
        return (np.bincount(self.inv, v) / self.cnt)[self.inv]

    # --- FRR predictors ---
    def frr_row(self, tau, m, lam):          # haystack-union style: own tail for all m*N0 items
        return 1 - np.mean(np.exp(-m * lam(tau)))
    def frr_mix(self, tau, m, lam):          # own memory + growth from the query's haystack-mixture
        L = lam(tau); return 1 - np.mean(np.exp(-L - (m - 1) * self.qmean(L)))
    def frr_pool(self, tau, m, lam):         # own memory + growth from the all-query mixture
        L = lam(tau); return 1 - np.mean(np.exp(-L - (m - 1) * L.mean()))

def all_methods(top, qidx, alpha, ms, want=None):
    c = Calib(top, qidx)
    out = {}
    s1 = c.s1
    t0 = conformal_upper(s1, alpha)
    gum = stats.gumbel_r.fit(s1)
    try:
        gev = stats.genextreme.fit(s1)
    except Exception:
        gev = None
    xi = c.fit_xi()
    lamE = c.lam_exp
    lamEq = lambda t: c.lam_exp(t, c.sig_q)
    lamG = c.lam_gpd
    tmix1 = solve_tau(lambda t: c.frr_mix(t, 1, lamE), alpha, c.lo, c.hi)
    for m in ms:
        am = alpha_m(alpha, m)
        out[('UNC', m)] = t0
        out[('EBI-emp', m)] = conformal_upper(s1, am)
        out[('EBI-gumbel', m)] = stats.gumbel_r.ppf((1 - alpha) ** (1 / m), *gum)
        out[('EBI-gev', m)] = stats.genextreme.ppf((1 - alpha) ** (1 / m), *gev) if gev is not None else np.nan
        out[('ROW-exp', m)] = solve_tau(lambda t: c.frr_row(t, m, lamE), alpha, c.lo, c.hi)
        out[('MIX-exp', m)] = tm = solve_tau(lambda t: c.frr_mix(t, m, lamE), alpha, c.lo, c.hi)
        out[('MIX-exp-qsig', m)] = solve_tau(lambda t: c.frr_mix(t, m, lamEq), alpha, c.lo, c.hi)
        out[('POOL-exp', m)] = solve_tau(lambda t: c.frr_pool(t, m, lamE), alpha, c.lo, c.hi)
        out[('MIX-gpd', m)] = solve_tau(lambda t: c.frr_mix(t, m, lamG), alpha, c.lo, c.hi)
        out[('ANCHOR-mix', m)] = t0 + (tm - tmix1)
    out['xi'] = xi
    out['_calib'] = c
    return out
