import sys
import numpy as np
src = open("sim_devlike.py").read().split('print("\\nPopulation predictions')[0]
sys.argv = ["x", sys.argv[1]]
exec(src)
for a0 in (0.009, 0.05):
    t = tau_at(a0, 1, sb, sw)
    print(f"branch {sys.argv[1]} alpha0={a0}: model FRR 10x {frr(t, 10, sb, sw):.4f} (ceiling {1-(1-a0)**10:.4f}), "
          f"100x {frr(t, 100, sb, sw):.4f} (ceiling {1-(1-a0)**100:.4f})")
