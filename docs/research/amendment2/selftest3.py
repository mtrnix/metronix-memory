"""Edge cases of the specified variant."""
import sys, numpy as np
sys.path.insert(0, ".")
import shape_variant as sv, invariant as iv
base = np.linspace(0.80, 0.60, 21)
rows = np.vstack([
    base,                                              # ordinary
    np.r_[0.9, np.full(20, 0.6)],                      # ranks 2..21 tied -> invalid
    np.r_[base[1], base[1:]],                          # s(1) == s(2) -> R = 0
    np.r_[2.0, base[1:]],                              # s(1) far above -> beyond endpoint at small gamma
    np.r_[base[:3], np.full(18, base[3])],             # ties inside ranks 4..21 incl. s(21)
])
delta, m, valid = sv.normalise(rows)
print("valid:", valid)
for gamma in (1.0, 5.0, 1e4, np.inf):
    v, ll = sv.fit_endpoint(delta[valid], gamma)
    r = np.full(rows.shape[0], np.nan); r[valid] = sv.statistic(delta[valid], m[valid], v)
    print("gamma", gamma, "v_hat", np.round(v, 3), "R", np.round(r, 3))
w, mm, ok = iv.invariants(rows)
print("marginal finite on valid rows:", np.isfinite(iv.marginal_loglik(iv.shape_sum(w[ok]), w[ok], 5.0)))
t = sv.conformal_threshold(np.array([np.nan] * 10 + list(np.arange(990.0)) + [np.inf] * 5))
print("conformal with 10 NaN, 5 inf, n=1005: m =", int(np.floor(0.05 * 1006)), "t_hat =", t,
      "fires =", int((np.nan_to_num(np.array([np.nan]*10 + list(np.arange(990.0)) + [np.inf]*5), nan=-np.inf) > t).sum()))
print("conformal with 60 inf of 995:", sv.conformal_threshold(np.r_[np.arange(935.0), np.full(60, np.inf)]))
