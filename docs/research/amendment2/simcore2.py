"""SIMULATED. Faster core with two null-memory protocols:
  mode 'H' (pilot protocol): N0 memory = one foreign haystack (own haystack effect d_qh),
           growth = pool sessions, each from a random haystack (mixture over haystack effects).
  mode 'S' (session-sampled null memory): N0 memory and growth are both pool sessions.
Scores x = L + S*(Z - z0); L = loc_q + d, S = c*exp(lsc_q + e); d~N(0,sd_loc_h^2), e~N(0,sd_lsc_h^2)."""
import numpy as np, pandas as pd, json, warnings
from scipy import stats, special
from scipy.optimize import brentq
from numpy.polynomial.hermite_e import hermegauss
warnings.filterwarnings('ignore')
ROWS = 'research/abstention/results/step2/rows.csv.gz'
SESSION = 10; R_TOP = 21

def dev_sizes():
    d = pd.read_csv(ROWS, usecols=['category', 'size', 'items'])
    return d[(d.category == 'I-a') & (d['size'] == 'N0')]['items'].to_numpy()

class World2:
    def __init__(self, name, kind, beta=2.0, s=0.0, eta_df=None, sd_loc_q=0., sd_lsc_q=0., sd_loc_h=0., sd_lsc_h=0., c=1.0, **kw):
        self.name, self.kind, self.beta, self.s = name, kind, beta, s
        self.sd_loc_q, self.sd_lsc_q, self.sd_loc_h, self.sd_lsc_h, self.c = sd_loc_q, sd_lsc_q, sd_loc_h, sd_lsc_h, c
        if kind == 'session':
            eta = np.linspace(-9, 14, 3001); w = stats.norm.pdf(eta); w /= w.sum()
            ug = np.linspace(-12, 80, 18401)
            omg = (-np.expm1(SESSION * special.log_ndtr(ug[:, None] - s * eta)) * w).sum(-1)
            self._ug, self._lsf = ug, np.log(np.maximum(omg, 1e-300))
        if kind == 'iid':
            ug = np.linspace(-12, 80, 36801)
            lsf1 = stats.gennorm.logsf(ug, beta)
            self._ug, self._lsf = ug, np.log(-np.expm1(SESSION * np.log1p(-np.minimum(np.exp(lsf1), 1 - 1e-16))))
        xd, wd = hermegauss(24); wd = wd / wd.sum()
        xe, we = hermegauss(8); we = we / we.sum()
        self.qd = (xd[:, None] * sd_loc_h, xe[None, :] * sd_lsc_h, wd[:, None] * we[None, :])
        self.z0 = 0.0
        self.z0 = brentq(lambda u: self.sess_logcdf(np.array(u)) * 49 - np.log(0.5), -5, 80)

    def sess_logsf(self, u):
        """log P(max of one session of SESSION standardized items > u)."""
        return np.interp(u, self._ug, self._lsf)

    def sess_logcdf(self, u):
        return np.log1p(-np.minimum(np.exp(self.sess_logsf(u)), 1 - 1e-16))

    def mix_sess_logcdf(self, tau, lq, sq):
        """log E_{d,e} P(session max <= tau) for queries (lq, sq); tau broadcast with lq."""
        dd, ee, ww = self.qd
        tau = np.asarray(tau, float); lq = np.asarray(lq, float); sq = np.asarray(sq, float)
        u = (tau[..., None, None] - lq[..., None, None] - dd) / (self.c * np.exp(sq[..., None, None] + ee)) + self.z0
        p_exc = (np.exp(self.sess_logsf(u)) * ww).sum((-2, -1))
        return np.log1p(-np.minimum(p_exc, 1 - 1e-16))

    def log_p_le(self, tau, st, m, mode, per_row_tau=False):
        n_sess = st['N'] / SESSION
        if mode == 'S':
            if per_row_tau:
                g = self.mix_sess_logcdf(tau, st['lq'], st['sq'])
            else:
                g = np.repeat(self.mix_sess_logcdf(np.full(st['nq'], tau), st['lq'][::st['nh']], st['sq'][::st['nh']]), st['nh'])
            return m * n_sess * g
        own = n_sess * self.sess_logcdf((np.asarray(tau) - st['L']) / st['S'] + self.z0)
        if m == 1:
            return own
        if per_row_tau:
            g = self.mix_sess_logcdf(tau, st['lq'], st['sq'])
        else:
            g = np.repeat(self.mix_sess_logcdf(np.full(st['nq'], tau), st['lq'][::st['nh']], st['sq'][::st['nh']]), st['nh'])
        return own + (m - 1) * n_sess * g

    # ---------- sampling ----------
    def draw_set(self, rng, nq, nh, NS):
        lq = self.sd_loc_q * rng.standard_normal(nq); sq = self.sd_lsc_q * rng.standard_normal(nq)
        d = self.sd_loc_h * rng.standard_normal((nq, nh)); e = self.sd_lsc_h * rng.standard_normal((nq, nh))
        return dict(L=(lq[:, None] + d).ravel(), S=(self.c * np.exp(sq[:, None] + e)).ravel(),
                    N=rng.choice(NS, size=nq * nh), lq=np.repeat(lq, nh), sq=np.repeat(sq, nh),
                    q=np.repeat(np.arange(nq), nh), nq=nq, nh=nh)

    def _items(self, rng, T, ns):
        if self.kind == 'iid':
            return stats.gennorm.rvs(self.beta, size=(T, ns, SESSION), random_state=rng)
        return self.s * rng.standard_normal((T, ns, 1)) + rng.standard_normal((T, ns, SESSION))

    def sample_top(self, rng, st, mode, r=R_TOP, chunk=2000):
        T = st['N'].size; out = np.empty((T, r)); ns_max = int(np.ceil(st['N'].max() / SESSION))
        for a in range(0, T, chunk):
            b = min(T, a + chunk); t = b - a
            Z = self._items(rng, t, ns_max)
            if mode == 'H':
                X = st['L'][a:b, None, None] + st['S'][a:b, None, None] * (Z - self.z0)
            else:
                d = self.sd_loc_h * rng.standard_normal((t, ns_max, 1)); e = self.sd_lsc_h * rng.standard_normal((t, ns_max, 1))
                X = st['lq'][a:b, None, None] + d + self.c * np.exp(st['sq'][a:b, None, None] + e) * (Z - self.z0)
            X = X.reshape(t, -1)
            idx = np.arange(X.shape[1])[None, :]
            X = np.where(idx < st['N'][a:b, None], X, -np.inf)
            part = -np.partition(-X, r - 1, axis=1)[:, :r]
            out[a:b] = -np.sort(-part, 1)
        return out

    def sample_max_m(self, rng, st, m, mode):
        U = np.log(rng.random(st['N'].size)); lo = np.full(U.size, -60.0); hi = np.full(U.size, 200.0)
        for _ in range(55):
            mid = 0.5 * (lo + hi); lp = self.log_p_le(mid, st, m, mode, per_row_tau=True)
            big = lp > U; hi = np.where(big, mid, hi); lo = np.where(big, lo, mid)
        return 0.5 * (lo + hi)

def load_world(name, path='docs/research/amendment2/worlds.json'):
    p = json.load(open(path))[name]
    return World2(name, **{k: v for k, v in p.items() if k != 'stats'})
