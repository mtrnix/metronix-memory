#!/bin/zsh
cd .
D=docs/research/amendment2
for cfg in "W1H H 200" "W2H H 200" "W0H H 200" "W1H S 200" "W2H S 200" "W0H S 200" "WEH H 120" "W1H H 40 194" "W1H S 40 194"; do
  set -- ${=cfg}
  .venv/bin/python $D/a6_sim.py $@ > $D/log_${1}_${2}_${4:-5}.txt 2>&1 &
done
wait
echo ALLDONE
