"""Candidate corrections (calibration rows at N0 only: top-21 per memory, query index)."""
import numpy as np
from scipy import stats
def conformal_upper(x, level):
    x = np.sort(x); n = x.size; k = int(np.ceil((n + 1) * (1 - level)))
    return np.inf if k > n else x[k - 1]
def alpha_m(alpha, m): return 1 - (1 - alpha) ** (1.0 / m)
def solve(f, alpha, lo, hi, it=60):
    for _ in range(it):
        mid = 0.5 * (lo + hi)
        if f(mid) > alpha: lo = mid
        else: hi = mid
    return 0.5 * (lo + hi)

class Cal:
    def __init__(s, top, q):
        s.top = top; s.n, s.r = top.shape; s.s1 = top[:, 0]
        _, s.inv = np.unique(q, return_inverse=True); s.cnt = np.bincount(s.inv)
        s.zr = top[:, -1]; s.sig = (top[:, :-1] - s.zr[:, None]).sum(1) / (s.r - 1)
        s.sig_q = s.qmean(s.sig)
        s.kappa = (top[:, 0] - top[:, 1]).sum() / s.sig.sum()   # pooled D1 / sigma-hat
        s.lo = s.zr.min() - 10 * s.sig.max(); s.hi = s.s1.max() + 80 * s.sig.max()
    def qmean(s, v): return (np.bincount(s.inv, v) / s.cnt)[s.inv]
    # per-row intensities
    def lam_exp(s, t): return s.r * np.exp(-(t - s.zr) / s.sig)
    def lam_loc(s, t, rp=5):
        b = s.kappa * s.sig_q; z = s.top[:, rp - 1]
        return (rp - 1) * np.exp(-(t - z) / b)
    def lam_loc_row(s, t, rp=5):
        b = s.kappa * s.sig; z = s.top[:, rp - 1]
        return (rp - 1) * np.exp(-(t - z) / b)
    def fit_xi(s, grid=np.round(np.arange(-0.40, 0.2001, 0.04), 3)):
        y = s.top[:, :-1] - s.zr[:, None]; best = (-np.inf, 0, None)
        lsg = np.log(s.sig)[:, None] + np.linspace(-1.0, 1.0, 41)[None, :]
        for xi in grid:
            sg = np.exp(lsg)[:, :, None]; z = 1 + xi * y[:, None, :] / sg
            if abs(xi) < 1e-9: ll = -y.shape[1] * np.log(sg[..., 0]) - (y[:, None, :] / sg).sum(-1)
            else: ll = -y.shape[1] * np.log(sg[..., 0]) - (1 + 1 / xi) * np.log(np.where(z > 0, z, 1)).sum(-1)
            ll = np.where((z > 0).all(-1), ll, -np.inf); tot = ll.max(1).sum()
            if tot > best[0]: best = (tot, xi, np.exp(lsg[np.arange(s.n), ll.argmax(1)]))
        s.xi, s.sig_gpd = best[1], best[2]; return s.xi
    def lam_gpd(s, t):
        z = 1 + s.xi * (t - s.zr) / s.sig_gpd
        v = np.where(z > 0, s.r * np.power(np.maximum(z, 1e-300), -1 / s.xi), 0.0) if abs(s.xi) > 1e-9 else s.r * np.exp(-(t - s.zr) / s.sig_gpd)
        return np.where(t < s.zr, s.r * np.exp(-(t - s.zr) / s.sig_gpd), v)
    def frr_mix(s, t, m, lam):
        L = lam(t); return 1 - np.mean(np.exp(-L - (m - 1) * s.qmean(L)))
    def frr_row(s, t, m, lam):
        return 1 - np.mean(np.exp(-m * lam(t)))

def ustat_frr(c, t, m):
    # per query: P(max over m distinct random haystacks <= t) = C(n_le, m)/C(H, m)
    le = np.bincount(c.inv, c.s1 <= t); H = c.cnt
    i = np.arange(m)[None, :]
    ratio = np.clip((le[:, None] - i) / (H[:, None] - i), 0, 1)
    return 1 - np.mean(np.prod(ratio, 1))

def all_methods(top, q, alpha, ms):
    c = Cal(top, q); out = {}
    t0 = conformal_upper(c.s1, alpha)
    gum = stats.gumbel_r.fit(c.s1); gev = stats.genextreme.fit(c.s1)
    big = c.n > 5000
    if not big: c.fit_xi()
    else: c.xi = np.nan
    beta_loc = c.kappa * np.median(c.sig)
    mixloc1 = solve(lambda t: c.frr_mix(t, 1, c.lam_loc), alpha, c.lo, c.hi)
    l3 = lambda tt: c.lam_loc(tt, 3)
    mix3_1 = solve(lambda t: c.frr_mix(t, 1, l3), alpha, c.lo, c.hi)
    rows_1 = solve(lambda t: c.frr_mix(t, 1, c.lam_loc_row), alpha, c.lo, c.hi)
    for m in ms:
        am = alpha_m(alpha, m)
        out[('UNC', m)] = t0
        out[('EBI-emp', m)] = conformal_upper(c.s1, am)
        out[('EBI-gumbel', m)] = stats.gumbel_r.ppf((1 - alpha) ** (1 / m), *gum)
        out[('EBI-gev', m)] = stats.genextreme.ppf((1 - alpha) ** (1 / m), *gev)
        out[('SHIFT-local', m)] = t0 + beta_loc * np.log(m)
        out[('MIX-exp21', m)] = solve(lambda t: c.frr_mix(t, m, c.lam_exp), alpha, c.lo, c.hi)
        if not big: out[('MIX-gpd21', m)] = solve(lambda t: c.frr_mix(t, m, c.lam_gpd), alpha, c.lo, c.hi)
        else: out[('USTAT', m)] = solve(lambda t: ustat_frr(c, t, m), alpha, c.lo, c.hi)
        ml = solve(lambda t: c.frr_mix(t, m, c.lam_loc), alpha, c.lo, c.hi)
        out[('MIX-local', m)] = ml
        out[('MIX-local3', m)] = solve(lambda t: c.frr_mix(t, m, lambda tt: c.lam_loc(tt, 3)), alpha, c.lo, c.hi)
        out[('ROW-local', m)] = solve(lambda t: c.frr_row(t, m, c.lam_loc), alpha, c.lo, c.hi)
        out[('ANCHOR-mixlocal', m)] = t0 + (ml - mixloc1)
        out[('ANCHOR-r3', m)] = t0 + (solve(lambda t: c.frr_mix(t, m, l3), alpha, c.lo, c.hi) - mix3_1)
        out[('ANCHOR-rowsig', m)] = t0 + (solve(lambda t: c.frr_mix(t, m, c.lam_loc_row), alpha, c.lo, c.hi) - rows_1)
    out['xi'] = c.xi; out['kappa'] = c.kappa; out['gev_shape'] = -gev[0]
    return out
