"""Shared simulation core (SIMULATED). Worlds = heterogeneous null score models
calibrated to READ statistics of dev I-a N0 rows (research/abstention/results/step2/rows.csv.gz)."""
import numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore')
from scipy import stats, special

ROWS = 'research/abstention/results/step2/rows.csv.gz'
R_TOP = 21
SESSION = 10
ALPHA = 0.05

def dev_sizes():
    d = pd.read_csv(ROWS, usecols=['category', 'size', 'items'])
    return d[(d.category == 'I-a') & (d['size'] == 'N0')]['items'].to_numpy()

class World:
    """x = L_qh + S_qh * Z.  L_qh = loc_q + d_qh ; S_qh = c*exp(lsc_q + e_qh).
    kind 'iid': Z i.i.d. gennorm(beta).  kind 'session': Z = s*eta_session + eps, eps~N(0,1)."""
    def __init__(self, name, kind, beta=2.0, s=0.0, sd_loc_q=0.0, sd_lsc_q=0.0,
                 sd_loc_h=0.0, sd_lsc_h=0.0, c=1.0, mean_loc=0.0, eta_df=None):
        self.__dict__.update(locals()); del self.__dict__['self']
        if kind == 'session':
            if eta_df is None:
                self.eta = np.linspace(-9, 14, 3001); w = stats.norm.pdf(self.eta)
            else:
                self.eta = np.linspace(-40, 80, 12001); w = stats.t.pdf(self.eta, eta_df)
            self.w_eta = w / w.sum()
            ug = np.linspace(-12, 80, 18401)
            uu = ug[:, None] - self.s * self.eta
            one_minus_g = (-np.expm1(SESSION * special.log_ndtr(uu)) * self.w_eta).sum(-1)
            self._ug = ug; self._lsf = np.log(np.maximum(one_minus_g, 1e-300))
        # haystack-effect quadrature for pool sessions
        gd = np.linspace(-4.5, 4.5, 31); gw = stats.norm.pdf(gd); gw /= gw.sum()
        self.hd = gd; self.hw = gw
        from scipy.optimize import brentq
        self.z0 = 0.0
        self.z0 = brentq(lambda u: self.log_cdf_max(np.array(u), 490) - np.log(0.5), -5, 60)

    def _eta(self, rng, shape):
        return rng.standard_normal(shape) if self.eta_df is None else rng.standard_t(self.eta_df, shape)

    # ---- per-item standardized tail ----
    def log_sf_item(self, u):
        if self.kind == 'iid':
            return stats.gennorm.logsf(u, self.beta)
        raise ValueError

    def log_cdf_max(self, u, n):
        """log P(max of n standardized items <= u) (n may be array, broadcast)."""
        u = np.asarray(u, float)
        if self.kind == 'iid':
            sf = np.exp(stats.gennorm.logsf(u, self.beta))
            return n * np.log1p(-np.minimum(sf, 1 - 1e-300))
        # session world: sessions of SESSION items, P(session max<=u)=E_eta[Phi(u-s eta)^SESSION]
        lsf = np.interp(u, self._ug, self._lsf)
        return (n / SESSION) * np.log1p(-np.minimum(np.exp(lsf), 1 - 1e-16))

    # ---- draw query / haystack effects ----
    def draw_queries(self, rng, nq):
        return (self.mean_loc + self.sd_loc_q * rng.standard_normal(nq),
                self.sd_lsc_q * rng.standard_normal(nq))

    def draw_hay(self, rng, shape):
        return self.sd_loc_h * rng.standard_normal(shape), self.sd_lsc_h * rng.standard_normal(shape)

    # ---- sample top-R scores of memories ----
    def sample_top(self, rng, L, S, N, r=R_TOP):
        L = np.asarray(L, float).ravel(); S = np.asarray(S, float).ravel(); N = np.asarray(N).ravel()
        T = L.size
        if self.kind == 'iid':
            E = rng.exponential(size=(T, r)); Sm = np.cumsum(E, 1)
            G = rng.gamma(N[:, None] + 1 - r) + Sm[:, [-1]]
            p = Sm / G
            Z = stats.gennorm.isf(p, self.beta)
            return L[:, None] + S[:, None] * (Z - self.z0)
        out = np.empty((T, r))
        for t in range(T):
            ns = int(np.ceil(N[t] / SESSION))
            z = (self.s * self._eta(rng, (ns, 1)) + rng.standard_normal((ns, SESSION))).ravel()[:N[t]]
            out[t] = L[t] + S[t] * (-np.sort(-np.partition(z, -r)[-r:]) - self.z0)
        return out

    def sample_max(self, rng, L, S, N):
        L = np.asarray(L, float).ravel(); S = np.asarray(S, float).ravel(); N = np.asarray(N).ravel()
        if self.kind == 'iid':
            V = rng.random(L.size)
            p = -np.expm1(np.log(V) / N)
            return L + S * (stats.gennorm.isf(p, self.beta) - self.z0)
        # session world: max over ns sessions; session max by inversion on a grid
        out = np.empty(L.size)
        for t in range(L.size):
            ns = int(np.ceil(N[t] / SESSION))
            z = (self.s * self._eta(rng, (ns, 1)) + rng.standard_normal((ns, SESSION))).max()
            out[t] = L[t] + S[t] * (z - self.z0)
        return out

    # ---- exact conditional P(max <= tau) at growth factor m ----
    def log_p_le(self, tau, L, S, N, m, lq, sq):
        """Memory = target haystack (L,S,N items) + (m-1)*N items of pool sessions whose
        haystack effects are random around the query's (lq, sq)."""
        own = self.log_cdf_max((tau - L) / S + self.z0, N)
        if m == 1:
            return own
        extra = (m - 1) * N
        if self.sd_loc_h == 0 and self.sd_lsc_h == 0:
            return own + self.log_cdf_max((tau - lq) / (self.c * np.exp(sq)) + self.z0, extra)
        # average per-session probability over haystack effects (2-D grid)
        dl = self.sd_loc_h * self.hd; ds = self.sd_lsc_h * self.hd
        Lg = lq[..., None, None] + dl[:, None]
        Sg = self.c * np.exp(sq[..., None, None] + ds[None, :])
        tau_ = np.asarray(tau, float); tg = tau_[..., None, None] if tau_.ndim else tau_
        u = (tg - Lg) / Sg + self.z0
        one_sess = self.log_cdf_max(u, SESSION)
        q = -np.expm1(one_sess)
        W = self.hw[:, None] * self.hw[None, :]
        qbar = (q * W).sum((-2, -1))
        return own + (extra / SESSION) * np.log1p(-qbar)

def row_stats(top, qid):
    """Same statistics as a1_describe.py, in sigma-hat units."""
    r = top.shape[1]
    sig = (top[:, :r-1] - top[:, [r-1]]).sum(1) / (r - 1)
    mu = top[:, r-1] + sig * np.log(r)
    df = pd.DataFrame(dict(q=qid, s1=top[:, 0], mu=mu, ls=np.log(sig)))
    med = np.median(sig)
    res = {}
    for col in ['s1', 'mu', 'ls']:
        g = df.groupby('q')[col]; within = g.var(ddof=1).mean(); n = g.size().mean()
        between = g.mean().var(ddof=1) - within / n
        sc = 1.0 if col == 'ls' else med
        res[col + '_between'] = np.sqrt(max(between, 0)) / sc
        res[col + '_within'] = np.sqrt(within) / sc
    D = np.arange(1, r) * (top[:, :r-1] - top[:, 1:r]); k = r - 1
    Rk = D[:, 0] / D[:, 1:].mean(1); p = (1 + Rk / (k - 1)) ** (-(k - 1))
    res.update(gap05=np.mean(p <= .05), gap10=np.mean(p <= .10), gap20=np.mean(p <= .20),
               D1=D[:, 0].mean() / D[:, 1:].mean(), med_sig=med)
    return res
