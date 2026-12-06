"""Synthetic timing only: no data read, no model. tau_hat cost at real calibration size."""
import time
import numpy as np
from research.abstention.amendment2.estimator import Calibration, tau_hat, frr_hat, guard_report

rng = np.random.default_rng(1)
NQ, R, N0, K = 199, 197, 490, 28
mu = 0.04 * rng.standard_normal((NQ, 1))
w = 0.035 * rng.standard_normal((NQ, R))
top = np.empty((NQ * R, K))
for q in range(NQ):
    x = 0.04 * rng.standard_normal((R, N0)) + 0.55 + mu[q] + w[q][:, None]
    top[q * R:(q + 1) * R] = -np.sort(-x, axis=1)[:, :K]
ids = np.repeat(np.array([f"q{q:03d}" for q in range(NQ)]), R)
cal = Calibration(query_id=ids, n0=np.full(NQ * R, N0, dtype=np.int64), top=top)
qs = cal.questions
draws = rng.integers(0, NQ, size=(6, NQ))
t0 = time.perf_counter()
for d in draws[:3]:
    c = np.bincount(d, minlength=NQ)
    wts = {q: int(n) for q, n in zip(qs, c) if n}
    t1 = tau_hat(cal, 1, 0.05, wts)
t_m1 = (time.perf_counter() - t0) / 3
t0 = time.perf_counter()
for d in draws[:3]:
    c = np.bincount(d, minlength=NQ)
    wts = {q: int(n) for q, n in zip(qs, c) if n}
    for m in (3, 10, 30, 100):
        tau_hat(cal, m, 0.05, wts)
t_m = (time.perf_counter() - t0) / 3
t0 = time.perf_counter()
for d in draws[:3]:
    c = np.bincount(d, minlength=NQ)
    wts = {q: int(n) for q, n in zip(qs, c) if n}
    t1 = tau_hat(cal, 1, 0.05, wts)
    for m in (3, 10, 30, 100):
        frr_hat(cal, t1, m, wts)
t_f5 = (time.perf_counter() - t0) / 3
t0 = time.perf_counter()
guard_report(cal, [(t1, m) for m in (3, 10, 30, 100)])
t_g = time.perf_counter() - t0
print(f"tau_1 per resample {t_m1:.3f}s; four tau_m per resample {t_m:.3f}s; F5 (tau_1 + 4 frr_hat) {t_f5:.3f}s; guard {t_g:.3f}s")
print(f"procedure 2000 x 2 alphas: {2000*2*t_m/60:.1f} min per scorer; F5 2000 x 2 alphas: {2000*2*t_f5/60:.1f} min")
