"""SIMULATED: (1) growth by sampling without replacement from one finite pool;
(2) session clustering; (3) deduplication bookkeeping (closed form)."""
import numpy as np
from scipy import special, optimize, integrate

rng = np.random.default_rng(3)
ALPHA = 0.05
# (1) finite pool ---------------------------------------------------------------
P, N0 = 87_631, 490
print("(1) finite pool, homogeneous null, Sidak tau_m; per-item exceedance p chosen so that 1-(1-p)^(m*N0) = alpha")
for m in (10, 100):
    n_add = (m - 1) * N0
    p = -np.expm1(np.log1p(-ALPHA) / (m * N0))
    T = 4_000_000
    K = rng.binomial(P, p, T)                         # pool items above tau (pool drawn iid)
    hay = rng.random(T) < -np.expm1(N0 * np.log1p(-p))
    inc = rng.hypergeometric(K, P - K, n_add)
    fire = hay | (inc > 0)
    f = n_add / P
    print(f"  m={m:3d}: f=n_add/P={f:.3f}; E[K]={P*p:.4f}; marginal FRR MC {fire.mean():.4f} "
          f"(se {np.sqrt(fire.mean()*(1-fire.mean())/T):.4f}) vs iid formula {ALPHA:.4f}")
    for k in (0, 1, 2):
        sel = K == k
        if sel.any():
            print(f"     pool with K={k}: share {sel.mean():.4f}, FRR given pool {fire[sel].mean():.4f}")
    # with-replacement-from-fixed-pool approximation, averaged over K
    wr = 1 - np.mean(hay.mean() * 0 + (1 - K / P) ** n_add)
    print(f"     'iid from the fixed empirical pool' approximation (pool part only): {wr:.4f}; "
          f"without-replacement (pool part only): {np.mean(inc > 0):.4f}")

# (2) session clustering ----------------------------------------------------------
print("\n(2) sessions of L=10 items, item = u_session + e, corr rho within session; S0 = 49 sessions")
def b_session(t, rho, L):
    s = np.sqrt(1 - rho)
    f = lambda u: np.exp(L * special.log_ndtr((t - u) / s)) * np.exp(-u * u / (2 * rho)) / np.sqrt(2 * np.pi * rho)
    return integrate.quad(f, -12 * np.sqrt(rho), 12 * np.sqrt(rho) + t, limit=200)[0]
S0, L = 49, 10
for rho in (0.0001, 0.5):
    for m in (10, 100):
        am = 1 - (1 - ALPHA) ** (1 / m)
        t = optimize.brentq(lambda t: 1 - b_session(t, rho, L) ** S0 - am, 0, 9)
        # Monte Carlo: memory of m*S0 sessions, chunked
        trials, fires = 20_000, 0
        nS = m * S0
        for c in range(0, trials, 500):
            u = np.sqrt(rho) * rng.standard_normal((500, nS))
            e_max = -special.ndtri(-np.expm1(np.log(rng.random((500, nS))) / L))   # max of L normals
            smax = u + np.sqrt(1 - rho) * e_max
            fires += int(np.sum(smax.max(axis=1) > t))
        fr = fires / trials
        print(f"  rho={rho:.4f} m={m:3d}: Sidak tau={t:.4f}; MC FRR {fr:.4f} (se {np.sqrt(fr*(1-fr)/trials):.4f}) vs alpha {ALPHA}")
# session-length mismatch: haystack sessions L0=10, pool sessions L1=12, grow to 10x / 100x ITEMS
print("  length mismatch (haystack L=10, pool L=12), rho=0.5, growth counted in items:")
rho = 0.5
t1 = optimize.brentq(lambda t: 1 - b_session(t, rho, 10) ** S0 - ALPHA, 0, 9)
b10, b12 = b_session(t1, rho, 10), b_session(t1, rho, 12)
for m in (10, 100):
    add_sessions = (m - 1) * S0 * 10 / 12
    fr = 1 - b10 ** S0 * b12 ** add_sessions
    print(f"    m={m}: FRR {fr:.4f} vs items-based ceiling {1-(1-ALPHA)**m:.4f} "
          f"(session-count ratio {(S0+add_sessions)/S0:.2f})")

# (3) deduplication bookkeeping -------------------------------------------------------
print("\n(3) dedup: raw draws R; generic texts (G distinct, never above tau) take share g of draws;")
print("    distinct D(R) = (1-g)R + G(1-(1-1/G)^(gR)); growth targets D = m*D0; tail-relevant draws scale with R")
for g, G in ((0.02, 50), (0.05, 200), (0.10, 500)):
    D = lambda R: (1 - g) * R + G * (1 - (1 - 1 / G) ** (g * R))
    R0 = optimize.brentq(lambda R: D(R) - 490, 1, 10_000)
    out = []
    for m in (10, 100):
        Rm = optimize.brentq(lambda R: D(R) - m * 490, R0, 1e7)
        me = Rm / R0
        out.append(f"m={m}: m_eff={me:.3f}, uncorrected FRR {1-(1-ALPHA)**me:.4f} vs {1-(1-ALPHA)**m:.4f}; "
                   f"Sidak FRR {1-(1-ALPHA)**(me/m):.4f}")
    print(f"  g={g}, G={G}: " + " | ".join(out))
