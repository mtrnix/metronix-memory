"""Numerical check of the PROOFS.md Section 5 remark on growth by pool items (PROPOSAL 8.2.2).

(a) Counterexample to the upper bound 1-(1-alpha)^m: half the haystacks never fire, half have
    a_h = F_h(tau)^N0 = 1 - 2 alpha. Exact pool-mixture FRR vs the homogeneous bound.
(b) Jensen direction: growth by whole sessions with independent haystack effects fires no more
    often than growth by independent pool items. Monte Carlo with exact per-haystack CDFs.
Run from the repository root: .venv/bin/python -I docs/research/amendment2/review1/proofs_remark_check.py
"""
import numpy as np

ALPHA, N0 = 0.05, 490
print("(a) two-type pool, exact")
for m in (3, 10, 30, 100):
    a_fire = 1 - 2 * ALPHA                      # a_h for the firing type
    f_fire = a_fire ** (1 / N0)                 # F_h(tau) for that type
    fbar = 0.5 * (1.0 + f_fire)                 # pool CDF at tau
    mean_a = 0.5 * (1.0 + a_fire)               # = 1 - alpha
    frr_pool = 1 - mean_a * fbar ** ((m - 1) * N0)
    bound = 1 - (1 - ALPHA) ** m
    print(f"  m={m:3d}  pool FRR {frr_pool:.6f}  homogeneous bound {bound:.6f}  exceeds {frr_pool > bound}")

print("(b) sessions vs independent pool items, exact expectations")
# Haystack effects: a_h = F_h(tau)^N0 drawn once for 200 pool haystacks (mean about 0.95).
# Sessions of S items from one haystack, haystacks picked independently and uniformly:
#   E[prod] = (E_h F_h^S)^(n/S); independent pool items: (E_h F_h)^n. Base haystack independent.
rng = np.random.default_rng(20261206)
a_h = rng.choice([1.0, 0.9], size=200)
f_h = a_h ** (1 / N0)
mean_a = a_h.mean()
print(f"  mean a_h {mean_a:.4f} (N0 FRR {1 - mean_a:.4f})")
for S in (10, 50):
    for m in (3, 10, 30, 100):
        n_add = (m - 1) * N0
        frr_sessions = 1 - mean_a * np.mean(f_h ** S) ** (n_add / S)
        frr_items = 1 - mean_a * np.mean(f_h) ** n_add
        bound = 1 - mean_a ** m
        print(f"  S={S:2d} m={m:3d}  sessions {frr_sessions:.6f}  independent items "
              f"{frr_items:.6f}  sessions <= items {frr_sessions <= frr_items}  "
              f"items above 1-(E a)^m {frr_items > bound}")
