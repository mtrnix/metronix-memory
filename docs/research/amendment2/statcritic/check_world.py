import numpy as np, world as W
for k in "ABS":
    sb, sw = W.fit(k)
    t1 = W.tau_at(0.05, 1, sb, sw)
    out = [f"world {k}: sb={sb:.3f} sw={sw:.3f} ICC={sb**2/(sb**2+sw**2+W.varM):.3f}"]
    for m in (10, 100):
        am = 1 - 0.95 ** (1 / m); tm = W.tau_at(am, 1, sb, sw); to = W.tau_at(0.05, m, sb, sw)
        out.append(f"m={m}: uncorrected {W.frr(t1,m,sb,sw):.4f} sidak(pop) {W.frr(tm,m,sb,sw):.4f} oracle-t minus sidak-t {to-tm:+.3f}")
    t9 = W.tau_at(0.009, 1, sb, sw); out.append(f"pilot point 0.009 -> 10x {W.frr(t9,10.0111,sb,sw):.4f}")
    # Monte Carlo check of the split sampler vs the analytic population FRR (P = 87,631)
    rng = np.random.default_rng(1)
    b, s10, s100 = W.sample_split(rng, 20000, 5, 87631, sb, sw)
    tm10 = W.tau_at(1 - 0.95 ** 0.1, 1, sb, sw); tm100 = W.tau_at(1 - 0.95 ** 0.01, 1, sb, sw)
    out.append(f"MC check: N0@t1 {np.mean(b>t1):.4f} (0.05); 10x@sidak {np.mean(s10>tm10):.4f} vs {W.frr(tm10,10,sb,sw):.4f}; 100x@sidak {np.mean(s100>tm100):.4f} vs {W.frr(tm100,100,sb,sw):.4f}")
    q = np.arange(20000)
    f = (s100 > tm100).astype(float); c = np.corrcoef(f[:, 0], f[:, 1])[0, 1]
    f10 = (s10 > tm10).astype(float); c10 = np.corrcoef(f10[:, 0], f10[:, 1])[0, 1]
    out.append(f"within-query fire corr: 10x {c10:.3f}, 100x {c:.3f}")
    print("\n  ".join(out))
