import numpy as np
src = open("sim_devlike.py").read().split("sb = optimize.brentq")[0]
exec(src)
for s in [0.3,0.4,0.5,0.6,0.7,0.8,1.0,1.2,1.5,2.0]:
    w = sw_of(s)
    print(s, round(w,4), round(ratio(0.05, s, w),4), " ratio with sw=0:", round(ratio(0.05, s, 0.0),4))
